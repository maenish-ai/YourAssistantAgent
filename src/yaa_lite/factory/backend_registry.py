"""Code-owned, fail-closed registry and measured source preflight for F3.

The built-in registry is intentionally empty until a real worker has passed
independent review. This module measures source bytes; it does not load a
backend, prove the identity of already-loaded code, measure a VM image, or
authorize execution. A production broker must bind the measured bytes to the
exact code it loads and independently measure the worker image/runtime.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import stat
from types import MappingProxyType
from typing import Mapping

from .backend_attestation import (
    BackendApprovalPolicy,
    BackendAttestationError,
    BackendReviewKey,
    VerifiedBackendAttestation,
    _validate_policy,
    verify_signed_backend_attestation,
)
from .backend_review_anchor import (
    BackendReviewEpochState,
    MonotonicBackendReviewAnchor,
    accept_backend_review_attestation,
)

MAX_BACKEND_IMPLEMENTATION_BYTES = 16 * 1024 * 1024
_BACKEND_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_KEY_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_PATH_COMPONENT = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")
_WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class BackendRegistryError(RuntimeError):
    """A backend is not code-registered or its measured source is not approved."""


@dataclass(frozen=True)
class BackendImplementationMeasurement:
    relative_path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class BackendRegistryEntry:
    """Immutable source-controlled approval metadata for one reviewed worker."""
    policy: BackendApprovalPolicy
    implementation_relative_path: str
    trusted_review_keys: Mapping[str, BackendReviewKey]
    revoked_key_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not isinstance(self.policy, BackendApprovalPolicy):
            raise BackendRegistryError("Backend registry policy is required.")
        _validate_policy(self.policy)
        _validate_relative_path(self.implementation_relative_path)
        if not isinstance(self.trusted_review_keys, Mapping):
            raise BackendRegistryError("Backend registry review keys must be a mapping.")
        copied_keys = dict(self.trusted_review_keys)
        if not copied_keys:
            raise BackendRegistryError("Backend registry must pin at least one review key.")
        for key_id, record in copied_keys.items():
            if (not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id)
                    or not isinstance(record, BackendReviewKey) or record.key_id != key_id):
                raise BackendRegistryError("Backend registry contains an invalid review-key record.")
        if not isinstance(self.revoked_key_ids, frozenset) or any(
            not isinstance(item, str) or not _KEY_ID.fullmatch(item) for item in self.revoked_key_ids
        ):
            raise BackendRegistryError("Backend registry revoked-key set is invalid.")
        if set(copied_keys).intersection(self.revoked_key_ids):
            raise BackendRegistryError("Backend registry cannot activate and revoke the same review key.")
        object.__setattr__(self, "trusted_review_keys", MappingProxyType(copied_keys))


@dataclass(frozen=True)
class RegisteredBackendApproval:
    """Measured source plus signed review evidence; explicitly not an execution token."""
    measurement: BackendImplementationMeasurement
    attestation: VerifiedBackendAttestation


@dataclass(frozen=True)
class AnchoredBackendApproval:
    """Registry approval plus independent review-epoch acceptance; not runtime proof."""
    approval: RegisteredBackendApproval
    anchor_state: BackendReviewEpochState


def _validate_relative_path(relative_path: object) -> tuple[str, ...]:
    if (not isinstance(relative_path, str) or not relative_path or len(relative_path) > 240
            or relative_path.startswith("/") or "\\" in relative_path or ":" in relative_path):
        raise BackendRegistryError("Backend implementation path must be a bounded relative POSIX path.")
    parts = relative_path.split("/")
    if not 1 <= len(parts) <= 8:
        raise BackendRegistryError("Backend implementation path depth is invalid.")
    for part in parts:
        if (not _PATH_COMPONENT.fullmatch(part) or part in {".", ".."}
                or part.endswith((".", " "))):
            raise BackendRegistryError("Backend implementation path contains an unsafe component.")
        stem = part.split(".", 1)[0].upper()
        if stem in _WINDOWS_RESERVED:
            raise BackendRegistryError("Backend implementation path uses a reserved Windows name.")
    return tuple(parts)


def _is_reparse_point(info: os.stat_result) -> bool:
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & _FILE_ATTRIBUTE_REPARSE_POINT)


def _same_file_snapshot(before: os.stat_result, after: os.stat_result) -> bool:
    return all(
        getattr(before, field, None) == getattr(after, field, None)
        for field in ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns")
    )


def _read_bounded_fd(fd: int, *, maximum_bytes: int) -> tuple[bytes, os.stat_result]:
    before = os.fstat(fd)
    if not stat.S_ISREG(before.st_mode) or _is_reparse_point(before):
        raise BackendRegistryError("Backend implementation must be a regular non-reparse file.")
    if before.st_size < 0 or before.st_size > maximum_bytes:
        raise BackendRegistryError("Backend implementation exceeds the configured size limit.")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = os.read(fd, min(64 * 1024, maximum_bytes + 1 - total))
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total > maximum_bytes:
            raise BackendRegistryError("Backend implementation exceeds the configured size limit.")
    after = os.fstat(fd)
    if not _same_file_snapshot(before, after) or total != before.st_size:
        raise BackendRegistryError("Backend implementation changed while it was being measured.")
    return b"".join(chunks), after


def _read_posix_no_follow(root: Path, parts: tuple[str, ...], maximum_bytes: int) -> bytes:
    directory_flag = getattr(os, "O_DIRECTORY", 0)
    no_follow_flag = getattr(os, "O_NOFOLLOW", 0)
    if not directory_flag or not no_follow_flag or os.open not in getattr(os, "supports_dir_fd", set()):
        raise BackendRegistryError("This platform cannot provide no-follow directory traversal for backend measurement.")
    root_fd = os.open(root, os.O_RDONLY | directory_flag | no_follow_flag)
    opened_dirs = [root_fd]
    file_fd = None
    try:
        parent_fd = root_fd
        for part in parts[:-1]:
            child_fd = os.open(
                part, os.O_RDONLY | directory_flag | no_follow_flag, dir_fd=parent_fd
            )
            opened_dirs.append(child_fd)
            parent_fd = child_fd
        file_fd = os.open(parts[-1], os.O_RDONLY | no_follow_flag, dir_fd=parent_fd)
        content, _info = _read_bounded_fd(file_fd, maximum_bytes=maximum_bytes)
        return content
    except OSError as exc:
        raise BackendRegistryError("Backend implementation path could not be opened without following links.") from exc
    finally:
        if file_fd is not None:
            os.close(file_fd)
        for descriptor in reversed(opened_dirs):
            os.close(descriptor)


def _read_windows_no_follow(root: Path, parts: tuple[str, ...], maximum_bytes: int) -> bytes:
    """Open a top-level package file without following a final reparse point.

    Windows does not expose dir_fd/O_NOFOLLOW through os.open. Use CreateFileW
    with FILE_FLAG_OPEN_REPARSE_POINT and deny write/delete sharing while the
    file is measured. Nested paths fail closed until a handle-relative NT open
    implementation is available.
    """
    if len(parts) != 1:
        raise BackendRegistryError("Windows backend measurement currently supports top-level files only.")
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        class _FileTime(ctypes.Structure):
            _fields_ = [("low", wintypes.DWORD), ("high", wintypes.DWORD)]

        class _ByHandleFileInformation(ctypes.Structure):
            _fields_ = [
                ("attributes", wintypes.DWORD),
                ("creation_time", _FileTime),
                ("last_access_time", _FileTime),
                ("last_write_time", _FileTime),
                ("volume_serial", wintypes.DWORD),
                ("size_high", wintypes.DWORD),
                ("size_low", wintypes.DWORD),
                ("link_count", wintypes.DWORD),
                ("file_index_high", wintypes.DWORD),
                ("file_index_low", wintypes.DWORD),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        create_file = kernel32.CreateFileW
        create_file.argtypes = [
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
        ]
        create_file.restype = wintypes.HANDLE
        get_info = kernel32.GetFileInformationByHandle
        get_info.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ByHandleFileInformation)]
        get_info.restype = wintypes.BOOL
        get_type = kernel32.GetFileType
        get_type.argtypes = [wintypes.HANDLE]
        get_type.restype = wintypes.DWORD
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = [wintypes.HANDLE]
        close_handle.restype = wintypes.BOOL

        invalid_handle = ctypes.c_void_p(-1).value
        generic_read = 0x80000000
        share_read_only = 0x00000001
        open_existing = 3
        open_reparse_point = 0x00200000
        sequential_scan = 0x08000000
        attribute_directory = 0x00000010
        attribute_device = 0x00000040
        attribute_reparse_point = _FILE_ATTRIBUTE_REPARSE_POINT
        file_type_disk = 1

        candidate = root / parts[0]
        path_text = str(candidate.absolute())
        if path_text.startswith("\\\\"):
            path_text = "\\\\?\\UNC\\" + path_text.lstrip("\\")
        elif not path_text.startswith("\\\\?\\"):
            path_text = "\\\\?\\" + path_text

        def _open_handle():
            handle = create_file(
                path_text, generic_read, share_read_only, None, open_existing,
                open_reparse_point | sequential_scan, None,
            )
            value = handle if isinstance(handle, int) else handle.value
            if value is None or value == invalid_handle:
                raise OSError(ctypes.get_last_error(), "CreateFileW failed")
            return value

        def _identity(handle_value: int) -> tuple[int, int, int, int, int]:
            info = _ByHandleFileInformation()
            if not get_info(handle_value, ctypes.byref(info)):
                raise OSError(ctypes.get_last_error(), "GetFileInformationByHandle failed")
            if get_type(handle_value) != file_type_disk:
                raise BackendRegistryError("Backend implementation is not a regular disk file.")
            if info.attributes & (attribute_reparse_point | attribute_directory | attribute_device):
                raise BackendRegistryError("Backend implementation must not be a reparse point, directory or device.")
            if info.link_count != 1:
                raise BackendRegistryError("Backend implementation hard links are not accepted on Windows.")
            size = (info.size_high << 32) | info.size_low
            if size > maximum_bytes:
                raise BackendRegistryError("Backend implementation exceeds the configured size limit.")
            file_index = (info.file_index_high << 32) | info.file_index_low
            last_write = (info.last_write_time.high << 32) | info.last_write_time.low
            return info.volume_serial, file_index, size, last_write, info.attributes

        first_handle = _open_handle()
        first_fd = None
        second_handle = None
        try:
            before_identity = _identity(first_handle)
            first_fd = msvcrt.open_osfhandle(
                first_handle, os.O_RDONLY | os.O_BINARY | getattr(os, "O_NOINHERIT", 0)
            )
            first_handle = None
            content, _stat_info = _read_bounded_fd(first_fd, maximum_bytes=maximum_bytes)
            current_handle = msvcrt.get_osfhandle(first_fd)
            after_identity = _identity(current_handle)
            if after_identity != before_identity or len(content) != before_identity[2]:
                raise BackendRegistryError("Backend implementation changed while it was being measured.")
            second_handle = _open_handle()
            path_identity = _identity(second_handle)
            if path_identity != before_identity:
                raise BackendRegistryError("Backend implementation path changed during measurement.")
            return content
        finally:
            if first_fd is not None:
                os.close(first_fd)
            if second_handle is not None:
                close_handle(second_handle)
            if first_handle is not None:
                close_handle(first_handle)
    except BackendRegistryError:
        raise
    except (AttributeError, OSError, TypeError, ValueError) as exc:
        raise BackendRegistryError("Backend implementation path could not be opened safely on Windows.") from exc

def measure_backend_implementation(
    package_root: Path,
    relative_path: str,
    *,
    maximum_bytes: int = MAX_BACKEND_IMPLEMENTATION_BYTES,
) -> BackendImplementationMeasurement:
    """Hash bounded source bytes without following path links; never executes code."""
    parts = _validate_relative_path(relative_path)
    if type(maximum_bytes) is not int or not 1 <= maximum_bytes <= MAX_BACKEND_IMPLEMENTATION_BYTES:
        raise BackendRegistryError("Backend implementation size limit is invalid.")
    try:
        root_candidate = Path(package_root)
        root_link_info = root_candidate.lstat()
        if stat.S_ISLNK(root_link_info.st_mode) or _is_reparse_point(root_link_info) or not stat.S_ISDIR(root_link_info.st_mode):
            raise BackendRegistryError("Backend package root must be a trusted non-reparse directory.")
        root = root_candidate.resolve(strict=True)
        root_info = root.stat()
        if not stat.S_ISDIR(root_info.st_mode) or _is_reparse_point(root_info):
            raise BackendRegistryError("Backend package root must be a trusted directory.")
    except BackendRegistryError:
        raise
    except OSError as exc:
        raise BackendRegistryError("Backend package root is unavailable.") from exc

    if os.name == "posix":
        content = _read_posix_no_follow(root, parts, maximum_bytes)
    elif os.name == "nt":
        content = _read_windows_no_follow(root, parts, maximum_bytes)
    else:
        raise BackendRegistryError("Race-resistant no-follow source measurement is not supported on this platform.")
    return BackendImplementationMeasurement(
        relative_path=relative_path,
        sha256=hashlib.sha256(content).hexdigest(),
        size_bytes=len(content),
    )


def _verify_registry_entry(
    backend_id: str,
    entry: BackendRegistryEntry,
    raw_attestation: bytes | str,
    *,
    package_root: Path,
    now=None,
) -> RegisteredBackendApproval:
    if not isinstance(backend_id, str) or not _BACKEND_ID.fullmatch(backend_id):
        raise BackendRegistryError("Backend registry identity is invalid.")
    if not isinstance(entry, BackendRegistryEntry) or entry.policy.backend_id != backend_id:
        raise BackendRegistryError("Backend is not registered under the requested identity.")
    measurement = measure_backend_implementation(package_root, entry.implementation_relative_path)
    if measurement.sha256 != entry.policy.implementation_sha256:
        raise BackendRegistryError("Measured backend implementation digest does not match the code-owned registry.")
    try:
        attestation = verify_signed_backend_attestation(
            raw_attestation,
            entry.trusted_review_keys,
            approval_policy=entry.policy,
            revoked_key_ids=entry.revoked_key_ids,
            now=now,
        )
    except BackendAttestationError as exc:
        raise BackendRegistryError("Backend review attestation did not pass registry verification.") from exc
    return RegisteredBackendApproval(measurement=measurement, attestation=attestation)


# No worker has completed independent F3 review. Keep this code-owned registry
# empty; never load registry entries from a project/profile, environment or
# model-generated configuration.
BUILTIN_BACKEND_REGISTRY: Mapping[str, BackendRegistryEntry] = MappingProxyType({})


def verify_builtin_backend_attestation(
    backend_id: str,
    raw_attestation: bytes | str,
    *,
    now=None,
) -> RegisteredBackendApproval:
    """Verify only a compiled-in backend registration; currently always fails closed."""
    if not isinstance(backend_id, str) or not _BACKEND_ID.fullmatch(backend_id):
        raise BackendRegistryError("Backend registry identity is invalid.")
    entry = BUILTIN_BACKEND_REGISTRY.get(backend_id)
    if entry is None:
        raise BackendRegistryError("No independently reviewed build backend is registered; execution remains unavailable.")
    return _verify_registry_entry(
        backend_id,
        entry,
        raw_attestation,
        package_root=Path(__file__).resolve().parent,
        now=now,
    )


def verify_and_accept_builtin_backend_attestation(
    backend_id: str,
    raw_attestation: bytes | str,
    *,
    anchor: MonotonicBackendReviewAnchor,
    now=None,
) -> AnchoredBackendApproval:
    """Verify a compiled-in registration and accept its epoch through an external CAS anchor."""
    approval = verify_builtin_backend_attestation(backend_id, raw_attestation, now=now)
    anchor_state = accept_backend_review_attestation(approval.attestation, anchor=anchor)
    return AnchoredBackendApproval(approval=approval, anchor_state=anchor_state)
