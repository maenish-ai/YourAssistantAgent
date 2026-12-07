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
    root_fd = os.open(root, os.O_RDONLY | directory_flag)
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


def _read_portable_no_follow(root: Path, parts: tuple[str, ...], maximum_bytes: int) -> bytes:
    candidate = root
    try:
        for index, part in enumerate(parts):
            candidate = candidate / part
            info = candidate.lstat()
            if stat.S_ISLNK(info.st_mode) or _is_reparse_point(info):
                raise BackendRegistryError("Backend implementation path must not contain symlinks or reparse points.")
            if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
                raise BackendRegistryError("Backend implementation parent component is not a directory.")
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(root):
            raise BackendRegistryError("Backend implementation path escapes its trusted package root.")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(resolved, flags)
        try:
            content, _info = _read_bounded_fd(fd, maximum_bytes=maximum_bytes)
            after_path = resolved.lstat()
            if stat.S_ISLNK(after_path.st_mode) or _is_reparse_point(after_path):
                raise BackendRegistryError("Backend implementation path changed to a link during measurement.")
            return content
        finally:
            os.close(fd)
    except BackendRegistryError:
        raise
    except OSError as exc:
        raise BackendRegistryError("Backend implementation path could not be opened safely.") from exc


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
        root = Path(package_root).resolve(strict=True)
        root_info = root.stat()
        if not stat.S_ISDIR(root_info.st_mode) or _is_reparse_point(root_info):
            raise BackendRegistryError("Backend package root must be a trusted directory.")
    except BackendRegistryError:
        raise
    except OSError as exc:
        raise BackendRegistryError("Backend package root is unavailable.") from exc

    if os.name == "posix":
        content = _read_posix_no_follow(root, parts, maximum_bytes)
    else:
        content = _read_portable_no_follow(root, parts, maximum_bytes)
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
