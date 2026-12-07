"""Native Windows no-overwrite quarantine publication for authenticated ZIP output.

The writer is deliberately narrow: it opens an existing local fixed-volume
quarantine directory through no-reparse directory handles, requires an
owner-only DACL, writes only inert archive bytes to an exclusive pending file,
flushes and hashes the file, and atomically renames it without replacement.
It never extracts or executes worker output.
"""
from __future__ import annotations

import ctypes
import hashlib
import ntpath
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .worker_artifact_publisher import (
    PublishedWorkerArtifact,
    WorkerArtifactPublishError,
    _artifact_id,
)
from .worker_run_anchor import (
    WorkerRunAnchorError,
    WorkerRunReceiptAnchor,
    begin_worker_output_publication,
    mark_worker_output_published,
)

_INVALID_COMPONENT_CHARS = set('<>"|?*:')
_RESERVED_COMPONENTS = {
    "CON", "PRN", "AUX", "NUL", "CLOCK$", "CONIN$", "CONOUT$",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
    *(f"COM{i}" for i in "¹²³"),
    *(f"LPT{i}" for i in "¹²³"),
}
_DRIVE = re.compile(r"^[A-Za-z]:$")


def _parse_windows_quarantine_root(root: object) -> tuple[str, tuple[str, ...]]:
    """Return a canonical local-drive path and its components; reject device paths."""
    try:
        raw = os.fspath(root)
    except TypeError as exc:
        raise ValueError("Quarantine root must be a Windows filesystem path.") from exc
    if not isinstance(raw, str) or not raw or "\x00" in raw or len(raw) > 32600:
        raise ValueError("Quarantine root must be a bounded absolute Windows path.")
    raw = raw.replace("/", "\\")
    if raw.startswith(("\\\\", "\\\\?\\", "\\\\.\\", "\\??\\")):
        raise ValueError("UNC and device namespace quarantine paths are not accepted.")
    drive, tail = ntpath.splitdrive(raw)
    if not _DRIVE.fullmatch(drive) or not tail.startswith("\\"):
        raise ValueError("Quarantine root must be an absolute local-drive path.")
    if tail == "\\":
        parts: tuple[str, ...] = ()
    else:
        remainder = tail[1:]
        if remainder.endswith("\\"):
            remainder = remainder[:-1]
        raw_parts = remainder.split("\\")
        if not raw_parts or any(not part for part in raw_parts):
            raise ValueError("Quarantine root contains an empty path component.")
        for part in raw_parts:
            stem = part.split(".", 1)[0].rstrip(" .").upper()
            if (part in {".", ".."} or part.endswith((".", " "))
                    or any(ord(char) < 32 or char in _INVALID_COMPONENT_CHARS for char in part)
                    or stem in _RESERVED_COMPONENTS):
                raise ValueError("Quarantine root contains an unsafe Windows path component.")
        parts = tuple(raw_parts)
    canonical = "\\\\?\\" + drive.upper() + "\\" + "\\".join(parts)
    if not parts:
        canonical = "\\\\?\\" + drive.upper() + "\\"
    return canonical, parts


@dataclass
class _WindowsContext:
    api: Any
    root_path: str
    handles: list[int]
    root_handle: int
    user_sid_buffer: Any
    user_sid: int
    system_sid: int
    volume_serial: int

    def close(self) -> None:
        for handle in reversed(self.handles):
            if handle:
                self.api.kernel32.CloseHandle(handle)
        self.handles.clear()
        if self.system_sid:
            self.api.kernel32.LocalFree(self.system_sid)
            self.system_sid = 0


def _load_windows_api() -> Any:
    if os.name != "nt":
        raise RuntimeError("The native quarantine publisher is available only on Windows.")
    from ctypes import wintypes
    from types import SimpleNamespace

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

    class _SidAndAttributes(ctypes.Structure):
        _fields_ = [("sid", ctypes.c_void_p), ("attributes", wintypes.DWORD)]

    class _TokenUser(ctypes.Structure):
        _fields_ = [("user", _SidAndAttributes)]

    class _AclSizeInformation(ctypes.Structure):
        _fields_ = [
            ("ace_count", wintypes.DWORD),
            ("acl_bytes_in_use", wintypes.DWORD),
            ("acl_bytes_free", wintypes.DWORD),
        ]

    class _AceHeader(ctypes.Structure):
        _fields_ = [
            ("ace_type", wintypes.BYTE),
            ("ace_flags", wintypes.BYTE),
            ("ace_size", wintypes.WORD),
        ]

    class _SecurityAttributes(ctypes.Structure):
        _fields_ = [
            ("length", wintypes.DWORD),
            ("security_descriptor", ctypes.c_void_p),
            ("inherit_handle", wintypes.BOOL),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)

    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(_SecurityAttributes), wintypes.DWORD,
        wintypes.DWORD, wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CreateDirectoryW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(_SecurityAttributes)]
    kernel32.CreateDirectoryW.restype = wintypes.BOOL
    kernel32.GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(_ByHandleFileInformation),
    ]
    kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    kernel32.GetFileType.argtypes = [wintypes.HANDLE]
    kernel32.GetFileType.restype = wintypes.DWORD
    kernel32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    kernel32.GetDriveTypeW.restype = wintypes.UINT
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetFileInformationByHandle.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
    ]
    kernel32.SetFileInformationByHandle.restype = wintypes.BOOL
    kernel32.ReadFile.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    kernel32.ReadFile.restype = wintypes.BOOL
    kernel32.WriteFile.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
    ]
    kernel32.WriteFile.restype = wintypes.BOOL
    kernel32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
    kernel32.FlushFileBuffers.restype = wintypes.BOOL
    kernel32.SetFilePointerEx.argtypes = [
        wintypes.HANDLE, ctypes.c_longlong, ctypes.POINTER(ctypes.c_longlong), wintypes.DWORD,
    ]
    kernel32.SetFilePointerEx.restype = wintypes.BOOL
    kernel32.MoveFileExW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    kernel32.MoveFileExW.restype = wintypes.BOOL

    advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi32.OpenProcessToken.restype = wintypes.BOOL
    advapi32.GetTokenInformation.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetTokenInformation.restype = wintypes.BOOL
    advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL
    advapi32.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.ConvertStringSidToSidW.restype = wintypes.BOOL
    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW.restype = wintypes.BOOL
    advapi32.GetSecurityInfo.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.GetSecurityInfo.restype = wintypes.DWORD
    advapi32.GetSecurityDescriptorControl.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(wintypes.WORD), ctypes.POINTER(wintypes.DWORD),
    ]
    advapi32.GetSecurityDescriptorControl.restype = wintypes.BOOL
    advapi32.GetAclInformation.argtypes = [
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
    ]
    advapi32.GetAclInformation.restype = wintypes.BOOL
    advapi32.GetAce.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p)]
    advapi32.GetAce.restype = wintypes.BOOL
    advapi32.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    advapi32.EqualSid.restype = wintypes.BOOL

    return SimpleNamespace(
        kernel32=kernel32,
        advapi32=advapi32,
        wintypes=wintypes,
        ByHandleFileInformation=_ByHandleFileInformation,
        TokenUser=_TokenUser,
        AclSizeInformation=_AclSizeInformation,
        AceHeader=_AceHeader,
        SecurityAttributes=_SecurityAttributes,
    )


def _last_error(api: Any, message: str) -> OSError:
    code = ctypes.get_last_error()
    return OSError(code, f"{message} (WinError {code})")


def _handle_value(handle: Any) -> int:
    if isinstance(handle, int):
        return handle
    value = ctypes.cast(handle, ctypes.c_void_p).value
    return int(value or 0)


def _current_user_sid(api: Any) -> tuple[Any, int]:
    token = api.wintypes.HANDLE()
    if not api.advapi32.OpenProcessToken(api.kernel32.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        raise _last_error(api, "OpenProcessToken failed")
    try:
        required = api.wintypes.DWORD()
        api.advapi32.GetTokenInformation(token, 1, None, 0, ctypes.byref(required))
        if not required.value or required.value > 65536:
            raise WorkerArtifactPublishError("Current Windows user SID size is invalid.")
        buffer = ctypes.create_string_buffer(required.value)
        if not api.advapi32.GetTokenInformation(
            token, 1, ctypes.cast(buffer, ctypes.c_void_p), required.value, ctypes.byref(required)
        ):
            raise _last_error(api, "GetTokenInformation(TokenUser) failed")
        token_user = ctypes.cast(buffer, ctypes.POINTER(api.TokenUser)).contents
        if not token_user.user.sid:
            raise WorkerArtifactPublishError("Current Windows access token has no user SID.")
        return buffer, int(token_user.user.sid)
    finally:
        api.kernel32.CloseHandle(token)


def _open_windows_quarantine_root(root: object, api: Any | None = None) -> _WindowsContext:
    """Open every local path component without following reparse points."""
    try:
        root_path, parts = _parse_windows_quarantine_root(root)
    except ValueError as exc:
        raise WorkerArtifactPublishError(str(exc)) from exc
    api = api or _load_windows_api()
    if api.kernel32.GetDriveTypeW(root_path[4:7]) != 3:  # DRIVE_FIXED only
        raise WorkerArtifactPublishError("Quarantine root must be on a local fixed drive.")

    user_buffer, user_sid = _current_user_sid(api)
    system_sid_ptr = ctypes.c_void_p()
    if not api.advapi32.ConvertStringSidToSidW("S-1-5-18", ctypes.byref(system_sid_ptr)):
        raise _last_error(api, "Could not resolve the LocalSystem SID")
    system_sid = int(system_sid_ptr.value or 0)
    if not system_sid:
        raise WorkerArtifactPublishError("LocalSystem SID could not be resolved.")

    handles: list[int] = []
    current = root_path[:7]
    try:
        drive_root = api.kernel32.CreateFileW(
            current, 0x00000080 | 0x00020000 | 0x00000001 | 0x00000020,
            0x00000001 | 0x00000002, None, 3, 0x02000000 | 0x00200000, None,
        )
        drive_handle = _handle_value(drive_root)
        if not drive_handle or drive_handle == ctypes.c_void_p(-1).value:
            raise _last_error(api, "Could not open the local drive root")
        handles.append(drive_handle)
        drive_info = _file_info(api, drive_handle, directory=True)
        volume_serial = drive_info[0]

        for index, component in enumerate(parts):
            current = ntpath.join(current, component)
            access = 0x00000080 | 0x00020000 | 0x00000001 | 0x00000020
            if index == len(parts) - 1:
                access |= 0x00000002 | 0x00000040  # FILE_ADD_FILE | FILE_DELETE_CHILD
            opened = api.kernel32.CreateFileW(
                current, access, 0x00000001 | 0x00000002, None, 3,
                0x02000000 | 0x00200000, None,
            )
            handle = _handle_value(opened)
            if not handle or handle == ctypes.c_void_p(-1).value:
                raise _last_error(api, "Could not open a quarantine path component without following reparse points")
            handles.append(handle)
            info = _file_info(api, handle, directory=True)
            if info[0] != volume_serial:
                raise WorkerArtifactPublishError("Quarantine root crosses a volume or mount boundary.")

        root_handle = handles[-1]
        if not parts:
            root_handle = handles[-1]
        _check_owner_only_acl(api, root_handle, user_sid, system_sid, "Quarantine root")
        return _WindowsContext(
            api=api, root_path=root_path, handles=handles, root_handle=root_handle,
            user_sid_buffer=user_buffer, user_sid=user_sid, system_sid=system_sid,
            volume_serial=volume_serial,
        )
    except Exception:
        for handle in reversed(handles):
            api.kernel32.CloseHandle(handle)
        if system_sid:
            api.kernel32.LocalFree(system_sid)
        raise


def _file_info(api: Any, handle: int, *, directory: bool = False) -> tuple[int, int, int, int, int, int]:
    info = api.ByHandleFileInformation()
    if not api.kernel32.GetFileInformationByHandle(handle, ctypes.byref(info)):
        raise _last_error(api, "GetFileInformationByHandle failed")
    if api.kernel32.GetFileType(handle) != 1:  # FILE_TYPE_DISK
        raise WorkerArtifactPublishError("Quarantine entry is not a disk filesystem object.")
    attributes = int(info.attributes)
    if attributes & (0x00000400 | 0x00000040):  # REPARSE_POINT | DEVICE
        raise WorkerArtifactPublishError("Quarantine entry is a reparse point or device.")
    is_directory = bool(attributes & 0x00000010)
    if is_directory != directory:
        raise WorkerArtifactPublishError("Quarantine entry has an unexpected file type.")
    size = (int(info.size_high) << 32) | int(info.size_low)
    file_index = (int(info.file_index_high) << 32) | int(info.file_index_low)
    last_write = (int(info.last_write_time.high) << 32) | int(info.last_write_time.low)
    return int(info.volume_serial), file_index, size, int(info.link_count), last_write, attributes


def _check_owner_only_acl(api: Any, handle: int, user_sid: int, system_sid: int, label: str) -> None:
    owner = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    result = api.advapi32.GetSecurityInfo(
        handle, 1, 0x00000001 | 0x00000004,
        ctypes.byref(owner), None, ctypes.byref(dacl), None, ctypes.byref(descriptor),
    )
    if result != 0:
        raise OSError(result, f"GetSecurityInfo failed for {label} (WinError {result})")
    try:
        if not owner.value or not api.advapi32.EqualSid(owner, user_sid):
            raise WorkerArtifactPublishError(f"{label} must be owned by the current Windows user.")
        if not dacl.value:
            raise WorkerArtifactPublishError(f"{label} must have a non-null restrictive DACL.")
        control = api.wintypes.WORD()
        revision = api.wintypes.DWORD()
        if not api.advapi32.GetSecurityDescriptorControl(
            descriptor, ctypes.byref(control), ctypes.byref(revision)
        ) or not (control.value & 0x1000):  # SE_DACL_PROTECTED
            raise WorkerArtifactPublishError(f"{label} DACL must be protected from inherited permissions.")
        acl_info = api.AclSizeInformation()
        if not api.advapi32.GetAclInformation(
            dacl, ctypes.byref(acl_info), ctypes.sizeof(acl_info), 2
        ):
            raise _last_error(api, f"Could not inspect the {label} DACL")
        if int(acl_info.ace_count) > 16:
            raise WorkerArtifactPublishError(f"{label} DACL contains too many entries.")
        user_mask = 0
        for index in range(int(acl_info.ace_count)):
            ace = ctypes.c_void_p()
            if not api.advapi32.GetAce(dacl, index, ctypes.byref(ace)) or not ace.value:
                raise _last_error(api, f"Could not inspect a {label} DACL entry")
            header = ctypes.cast(ace, ctypes.POINTER(api.AceHeader)).contents
            if header.ace_type != 0 or header.ace_size < 8 or header.ace_flags != 0:
                raise WorkerArtifactPublishError(f"{label} DACL contains an unsupported, inherited or deny ACE.")
            mask = ctypes.cast(ace.value + 4, ctypes.POINTER(api.wintypes.DWORD)).contents.value
            sid = ctypes.c_void_p(ace.value + 8)
            if api.advapi32.EqualSid(sid, user_sid):
                user_mask |= int(mask)
            elif api.advapi32.EqualSid(sid, system_sid):
                continue
            else:
                raise WorkerArtifactPublishError(f"{label} DACL grants access to an unexpected principal.")
        if not (user_mask & 0x001F01FF == 0x001F01FF or user_mask & 0x10000000):
            raise WorkerArtifactPublishError(f"{label} DACL does not grant the owner the required full access.")
    finally:
        if descriptor.value:
            api.kernel32.LocalFree(descriptor)


def _owner_only_security_attributes(ctx: _WindowsContext) -> tuple[Any, Any]:
    api = ctx.api
    sid_text = api.wintypes.LPWSTR()
    if not api.advapi32.ConvertSidToStringSidW(ctx.user_sid, ctypes.byref(sid_text)):
        raise _last_error(api, "Could not format the current user SID")
    try:
        sddl = f"O:{sid_text.value}D:P(A;;FA;;;{sid_text.value})(A;;FA;;;SY)"
    finally:
        api.kernel32.LocalFree(sid_text)
    descriptor = ctypes.c_void_p()
    if not api.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl, 1, ctypes.byref(descriptor), None
    ):
        raise _last_error(api, "Could not create an owner-only file security descriptor")
    attributes = api.SecurityAttributes()
    attributes.length = ctypes.sizeof(attributes)
    attributes.security_descriptor = descriptor
    attributes.inherit_handle = False
    return descriptor, attributes


def _open_file(api: Any, path: str, *, access: int, share: int, creation: int, security: Any = None) -> int | None:
    handle = api.kernel32.CreateFileW(
        path, access, share, security, creation,
        0x00200000 | 0x08000000 | 0x80000000, None,
    )
    value = _handle_value(handle)
    if value and value != ctypes.c_void_p(-1).value:
        return value
    error = ctypes.get_last_error()
    if creation == 3 and error in {2, 3}:
        return None
    raise OSError(error, f"CreateFileW failed for a quarantine artifact (WinError {error})")


def _hash_file_handle(api: Any, handle: int, expected_size: int, expected_sha256: str) -> bool:
    before = _file_info(api, handle)
    if before[2] != expected_size or before[3] != 1:
        return False
    if not api.kernel32.SetFilePointerEx(handle, 0, None, 0):
        raise _last_error(api, "Could not rewind a quarantine artifact")
    digest = hashlib.sha256()
    total = 0
    buffer = ctypes.create_string_buffer(1024 * 1024)
    while True:
        read = api.wintypes.DWORD()
        if not api.kernel32.ReadFile(handle, buffer, len(buffer), ctypes.byref(read), None):
            raise _last_error(api, "Could not read a quarantine artifact")
        if not read.value:
            break
        total += int(read.value)
        if total > expected_size:
            return False
        digest.update(buffer.raw[:read.value])
    after = _file_info(api, handle)
    return (
        total == expected_size
        and digest.hexdigest() == expected_sha256
        and after[:5] == before[:5]
        and after[3] == 1
    )


def _verify_artifact_handle(ctx: _WindowsContext, handle: int, size: int, digest: str, label: str) -> tuple[int, int, int, int, int, int]:
    info = _file_info(ctx.api, handle)
    if info[0] != ctx.volume_serial or info[3] != 1:
        raise WorkerArtifactPublishError(f"{label} is not a single-link file on the quarantine volume.")
    _check_owner_only_acl(ctx.api, handle, ctx.user_sid, ctx.system_sid, label)
    if not _hash_file_handle(ctx.api, handle, size, digest):
        raise WorkerArtifactPublishError(f"{label} does not match the authenticated archive bytes.")
    return info


def _write_archive(ctx: _WindowsContext, handle: int, archive: bytes, expected_sha256: str) -> None:
    api = ctx.api
    offset = 0
    while offset < len(archive):
        block = archive[offset:offset + 1024 * 1024]
        buffer = ctypes.create_string_buffer(block, len(block))
        written = api.wintypes.DWORD()
        if not api.kernel32.WriteFile(handle, buffer, len(block), ctypes.byref(written), None):
            raise _last_error(api, "Could not write the pending quarantine artifact")
        if not written.value:
            raise WorkerArtifactPublishError("Quarantine write made no forward progress.")
        offset += int(written.value)
    if not api.kernel32.FlushFileBuffers(handle):
        raise _last_error(api, "Could not flush the pending quarantine artifact")
    if not _hash_file_handle(api, handle, len(archive), expected_sha256):
        raise WorkerArtifactPublishError("Pending quarantine artifact failed SHA-256 verification.")


def _mark_delete_on_close(ctx: _WindowsContext, handle: int) -> None:
    class _DispositionInfo(ctypes.Structure):
        _fields_ = [("delete_file", ctx.api.wintypes.BOOL)]

    info = _DispositionInfo(True)
    if not ctx.api.kernel32.SetFileInformationByHandle(
        handle, 4, ctypes.byref(info), ctypes.sizeof(info)
    ):
        raise _last_error(ctx.api, "Could not remove a newly-created incomplete pending artifact")


def _open_or_create_pending(
    ctx: _WindowsContext, pending_path: str, archive: bytes, expected_sha256: str,
) -> tuple[int, bool]:
    api = ctx.api
    access = 0x80000000 | 0x40000000 | 0x00010000 | 0x00020000 | 0x00000080
    share = 0x00000001 | 0x00000004  # readers and our atomic rename; never writers
    descriptor, security = _owner_only_security_attributes(ctx)
    try:
        try:
            handle = _open_file(api, pending_path, access=access, share=share, creation=1, security=ctypes.byref(security))
            created = True
        except OSError as exc:
            # CREATE_NEW reports ERROR_FILE_EXISTS or ERROR_ALREADY_EXISTS when
            # a previous attempt left the deterministic pending path behind.
            code = getattr(exc, "winerror", None) or getattr(exc, "errno", None)
            if code not in {80, 183}:
                raise
            handle = _open_file(api, pending_path, access=access, share=share, creation=3)
            if handle is None:
                raise WorkerArtifactPublishError("Pending quarantine file disappeared during recovery.")
            created = False
    finally:
        if descriptor:
            api.kernel32.LocalFree(descriptor)

    try:
        if created:
            info = _file_info(api, handle)
            if info[0] != ctx.volume_serial or info[3] != 1:
                raise WorkerArtifactPublishError("New pending quarantine file has an unexpected identity or link count.")
            _check_owner_only_acl(api, handle, ctx.user_sid, ctx.system_sid, "Pending quarantine artifact")
            _write_archive(ctx, handle, archive, expected_sha256)
            _verify_artifact_handle(ctx, handle, len(archive), expected_sha256, "Pending quarantine artifact")
        else:
            _verify_artifact_handle(ctx, handle, len(archive), expected_sha256, "Pending quarantine artifact")
        return handle, created
    except Exception:
        if created:
            try:
                _mark_delete_on_close(ctx, handle)
            except Exception:
                pass
        api.kernel32.CloseHandle(handle)
        raise


def _open_final(ctx: _WindowsContext, final_path: str, size: int, digest: str) -> tuple[int, tuple[int, int, int, int, int, int]] | None:
    handle = _open_file(
        ctx.api, final_path,
        access=0x80000000 | 0x00020000 | 0x00000080,
        share=0x00000001,
        creation=3,
    )
    if handle is None:
        return None
    try:
        identity = _verify_artifact_handle(ctx, handle, size, digest, "Final quarantine artifact")
        return handle, identity
    except Exception:
        ctx.api.kernel32.CloseHandle(handle)
        raise


def publish_windows_authenticated_worker_output(
    output: Any,
    archive: bytes,
    *,
    quarantine_root: str | os.PathLike[str],
    anchor: WorkerRunReceiptAnchor,
    artifact_id: str,
):
    """Publish exact authenticated bytes through native Windows handles."""
    if artifact_id != _artifact_id(output):
        raise WorkerArtifactPublishError("Artifact identifier does not match the verified worker output.")
    expected_size = output.output.archive_size_bytes
    expected_digest = output.output.archive_sha256
    if (not isinstance(archive, bytes) or len(archive) != expected_size
            or hashlib.sha256(archive).hexdigest() != expected_digest):
        raise WorkerArtifactPublishError("Worker archive bytes do not match the authenticated output receipt.")
    final_name = artifact_id + ".zip"
    pending_name = f".pending-{artifact_id}.part"
    ctx = _open_windows_quarantine_root(quarantine_root)
    try:
        try:
            state = begin_worker_output_publication(output, anchor=anchor, artifact_id=artifact_id)
        except WorkerRunAnchorError as exc:
            raise WorkerArtifactPublishError("Independent publication anchor is unavailable or inconsistent.") from exc

        final_path = ntpath.join(ctx.root_path, final_name)
        pending_path = ntpath.join(ctx.root_path, pending_name)
        existing_final = _open_final(ctx, final_path, expected_size, expected_digest)
        if existing_final is not None:
            final_handle, final_identity = existing_final
            try:
                pending_check = _open_file(
                    ctx.api, pending_path,
                    access=0x80000000 | 0x00020000 | 0x00000080,
                    share=0x00000001 | 0x00000004,
                    creation=3,
                )
                if pending_check is not None:
                    try:
                        pending_identity = _verify_artifact_handle(
                            ctx, pending_check, expected_size, expected_digest, "Pending quarantine artifact"
                        )
                        if pending_identity[:2] != final_identity[:2]:
                            raise WorkerArtifactPublishError("A separate pending file conflicts with the final quarantine artifact.")
                    finally:
                        ctx.api.kernel32.CloseHandle(pending_check)
                    raise WorkerArtifactPublishError("Unexpected pending path remains after atomic Windows publication.")
                if state.phase == "published":
                    return PublishedWorkerArtifact(
                        artifact_id, Path(quarantine_root) / final_name, expected_digest,
                        expected_size, state, False,
                    )
                try:
                    final_state = mark_worker_output_published(
                        output, anchor=anchor, artifact_id=artifact_id, actual_sha256=expected_digest
                    )
                except WorkerRunAnchorError as exc:
                    raise WorkerArtifactPublishError("Final artifact is verified but publication-anchor completion needs reconciliation.") from exc
                return PublishedWorkerArtifact(
                    artifact_id, Path(quarantine_root) / final_name, expected_digest,
                    expected_size, final_state, False,
                )
            finally:
                ctx.api.kernel32.CloseHandle(final_handle)

        if state.phase == "published":
            raise WorkerArtifactPublishError("Anchor says artifact is published but exact final bytes are absent or changed.")

        pending_handle, newly_created = _open_or_create_pending(ctx, pending_path, archive, expected_digest)
        try:
            pending_identity = _verify_artifact_handle(
                ctx, pending_handle, expected_size, expected_digest, "Pending quarantine artifact"
            )
            moved = ctx.api.kernel32.MoveFileExW(pending_path, final_path, 0x00000008)  # MOVEFILE_WRITE_THROUGH; no replace
            move_error = 0 if moved else ctypes.get_last_error()
        finally:
            ctx.api.kernel32.CloseHandle(pending_handle)
        if not moved:
            recovered = _open_final(ctx, final_path, expected_size, expected_digest)
            if recovered is None:
                raise OSError(move_error, f"Atomic no-overwrite Windows publication failed (WinError {move_error})")
            final_handle, final_identity = recovered
            try:
                if final_identity[:2] != pending_identity[:2]:
                    raise WorkerArtifactPublishError("A conflicting final quarantine artifact already exists; it was not overwritten.")
            finally:
                ctx.api.kernel32.CloseHandle(final_handle)
            newly_written = False
        else:
            newly_written = newly_created

        final_result = _open_final(ctx, final_path, expected_size, expected_digest)
        if final_result is None:
            raise WorkerArtifactPublishError("Windows quarantine rename completed without a verifiable final artifact.")
        final_handle, final_identity = final_result
        try:
            if final_identity[:2] != pending_identity[:2]:
                raise WorkerArtifactPublishError("Final quarantine artifact identity changed during publication.")
        finally:
            ctx.api.kernel32.CloseHandle(final_handle)

        try:
            final_state = mark_worker_output_published(
                output, anchor=anchor, artifact_id=artifact_id, actual_sha256=expected_digest
            )
        except WorkerRunAnchorError as exc:
            raise WorkerArtifactPublishError("Artifact is quarantined but publication-anchor completion needs reconciliation.") from exc
        return PublishedWorkerArtifact(
            artifact_id, Path(quarantine_root) / final_name, expected_digest,
            expected_size, final_state, newly_written,
        )
    finally:
        ctx.close()
