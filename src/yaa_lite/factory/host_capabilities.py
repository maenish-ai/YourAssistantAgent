"""Read-only host preflight for the future isolated build-worker backends.

The probe never launches a build or changes Windows features. It reports host
prerequisites only. A passing host probe is not sandbox acceptance: the
built-in backend registry is empty and no VM runtime is implemented.
"""
from __future__ import annotations

import ctypes
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
from dataclasses import dataclass

from .backend_registry import BUILTIN_BACKEND_REGISTRY

MIN_WORKER_HOST_CPUS = 4
MIN_WORKER_HOST_AVAILABLE_MEMORY_BYTES = 8 * 1024 * 1024 * 1024
_WINDOWS_HYPERV_EDITIONS_WIN10 = frozenset({"Professional", "Enterprise"})
_WINDOWS_HYPERV_EDITIONS_WIN11 = frozenset({"Professional", "Enterprise", "Education"})
_WINDOWS_BUILD = re.compile(r"^[0-9]{1,10}$")
_LINUX_MEM_AVAILABLE = re.compile(r"^MemAvailable:\s+([0-9]+)\s+kB$", re.MULTILINE)


@dataclass(frozen=True)
class HostCapabilitySnapshot:
    platform_id: str
    architecture: str
    os_release: str
    os_build: int | None
    windows_edition_id: str | None
    windows_hyperv_edition_supported: bool | None
    virtualization_firmware_enabled: bool | None
    slat_supported: bool | None
    hyperv_feature_enabled: bool | None
    hypervisor_present: bool | None
    kvm_device_available: bool | None
    is_wsl: bool
    cpu_count: int
    available_memory_bytes: int | None

    def __post_init__(self) -> None:
        if not isinstance(self.platform_id, str) or not self.platform_id or len(self.platform_id) > 32:
            raise ValueError("Host platform identifier is invalid.")
        if not isinstance(self.architecture, str) or len(self.architecture) > 64:
            raise ValueError("Host architecture is invalid.")
        if not isinstance(self.os_release, str) or len(self.os_release) > 160:
            raise ValueError("Host OS release is invalid.")
        if self.os_build is not None and (type(self.os_build) is not int or self.os_build < 0):
            raise ValueError("Host OS build is invalid.")
        if self.windows_edition_id is not None and not isinstance(self.windows_edition_id, str):
            raise ValueError("Windows edition identifier is invalid.")
        for value in (
            self.windows_hyperv_edition_supported, self.virtualization_firmware_enabled,
            self.slat_supported, self.hyperv_feature_enabled, self.hypervisor_present,
            self.kvm_device_available,
        ):
            if value is not None and type(value) is not bool:
                raise ValueError("Host capability flags must be boolean or unknown.")
        if type(self.is_wsl) is not bool or type(self.cpu_count) is not int or not 0 <= self.cpu_count <= 4096:
            raise ValueError("Host CPU or WSL facts are invalid.")
        if (self.available_memory_bytes is not None
                and (type(self.available_memory_bytes) is not int or self.available_memory_bytes < 0)):
            raise ValueError("Host available-memory measurement is invalid.")


@dataclass(frozen=True)
class SandboxCapabilityDecision:
    status: str
    candidate_backend_id: str | None
    host_candidate_ready: bool
    backend_registered: bool
    sandbox_available: bool
    reason_codes: tuple[str, ...]


def _read_windows_edition() -> tuple[str | None, int | None]:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion",
            0,
            winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0),
        ) as key:
            edition = winreg.QueryValueEx(key, "EditionID")[0]
            build_raw = winreg.QueryValueEx(key, "CurrentBuildNumber")[0]
        if not isinstance(edition, str) or not edition or not isinstance(build_raw, str):
            return None, None
        if not _WINDOWS_BUILD.fullmatch(build_raw):
            return edition, None
        return edition, int(build_raw)
    except (ImportError, OSError, ValueError, TypeError):
        return None, None


def _windows_processor_feature(feature_id: int) -> bool | None:
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        query = kernel32.IsProcessorFeaturePresent
        query.argtypes = [ctypes.c_uint32]
        query.restype = ctypes.c_int
        # A zero result means either unsupported or not detectable by the HAL;
        # both cases fail the host preflight closed.
        return bool(query(feature_id))
    except (AttributeError, OSError, TypeError):
        return None


def _windows_memory_available() -> int | None:
    class _MemoryStatusEx(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        query = kernel32.GlobalMemoryStatusEx
        query.argtypes = [ctypes.POINTER(_MemoryStatusEx)]
        query.restype = ctypes.c_int
        if not query(ctypes.byref(status)):
            return None
        return int(status.ullAvailPhys)
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def _windows_system_directory() -> Path | None:
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        query = kernel32.GetWindowsDirectoryW
        query.argtypes = [ctypes.POINTER(ctypes.c_wchar), ctypes.c_uint]
        query.restype = ctypes.c_uint
        buffer = ctypes.create_unicode_buffer(32768)
        length = query(buffer, len(buffer))
        if length == 0 or length >= len(buffer):
            return None
        return Path(buffer.value)
    except (AttributeError, OSError, TypeError, ValueError):
        return None


def _query_windows_hyperv_state() -> tuple[bool | None, bool | None]:
    """Read Hyper-V feature/hypervisor state using one fixed, read-only query."""
    system_root = _windows_system_directory()
    if system_root is None:
        return None, None
    powershell = system_root / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    try:
        executable_info = powershell.lstat()
        if (not stat.S_ISREG(executable_info.st_mode)
                or getattr(executable_info, "st_file_attributes", 0) & 0x400):
            return None, None
    except OSError:
        return None, None
    script = (
        "$ErrorActionPreference='Stop'; "
        "$f=Get-WindowsOptionalFeature -Online -FeatureName Microsoft-Hyper-V-All -ErrorAction Stop; "
        "$c=Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction Stop; "
        "[Console]::WriteLine((@{feature_state=[string]$f.State;hypervisor_present=[bool]$c.HypervisorPresent}|ConvertTo-Json -Compress))"
    )
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        result = subprocess.run(
            [str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="strict",
            timeout=8,
            check=False,
            shell=False,
            creationflags=creationflags,
        )
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None, None
    if result.returncode != 0 or len(result.stdout) > 2048:
        return None, None
    try:
        payload = json.loads(result.stdout.strip())
    except (json.JSONDecodeError, TypeError, ValueError):
        return None, None
    if (not isinstance(payload, dict) or set(payload) != {"feature_state", "hypervisor_present"}
            or not isinstance(payload["feature_state"], str)
            or type(payload["hypervisor_present"]) is not bool):
        return None, None
    return payload["feature_state"].casefold() == "enabled", payload["hypervisor_present"]


def _probe_windows() -> HostCapabilitySnapshot:
    edition, build = _read_windows_edition()
    if build is None:
        edition_supported = None
    elif build < 10240:
        edition_supported = False
    elif build >= 22000:
        edition_supported = edition in _WINDOWS_HYPERV_EDITIONS_WIN11
    else:
        edition_supported = edition in _WINDOWS_HYPERV_EDITIONS_WIN10
    hyperv_enabled, hypervisor_present = _query_windows_hyperv_state()
    return HostCapabilitySnapshot(
        platform_id="windows",
        architecture=platform.machine().casefold(),
        os_release=platform.release(),
        os_build=build,
        windows_edition_id=edition,
        windows_hyperv_edition_supported=edition_supported,
        virtualization_firmware_enabled=_windows_processor_feature(21),
        slat_supported=_windows_processor_feature(20),
        hyperv_feature_enabled=hyperv_enabled,
        hypervisor_present=hypervisor_present,
        kvm_device_available=None,
        is_wsl=False,
        cpu_count=os.cpu_count() or 0,
        available_memory_bytes=_windows_memory_available(),
    )


def _read_linux_available_memory() -> int | None:
    try:
        content = Path("/proc/meminfo").read_text(encoding="ascii")
    except (OSError, UnicodeError):
        return None
    match = _LINUX_MEM_AVAILABLE.search(content)
    return None if match is None else int(match.group(1)) * 1024


def _linux_kvm_device_available() -> bool:
    device = Path("/dev/kvm")
    try:
        info = device.lstat()
        return stat.S_ISCHR(info.st_mode) and os.access(device, os.R_OK | os.W_OK)
    except OSError:
        return False


def _probe_linux() -> HostCapabilitySnapshot:
    try:
        release_text = Path("/proc/sys/kernel/osrelease").read_text(encoding="utf-8", errors="strict")
    except (OSError, UnicodeError):
        release_text = platform.release()
    is_wsl = "microsoft" in release_text.casefold() or bool(os.environ.get("WSL_INTEROP"))
    return HostCapabilitySnapshot(
        platform_id="linux",
        architecture=platform.machine().casefold(),
        os_release=release_text.strip()[:160],
        os_build=None,
        windows_edition_id=None,
        windows_hyperv_edition_supported=None,
        virtualization_firmware_enabled=None,
        slat_supported=None,
        hyperv_feature_enabled=None,
        hypervisor_present=None,
        kvm_device_available=_linux_kvm_device_available(),
        is_wsl=is_wsl,
        cpu_count=os.cpu_count() or 0,
        available_memory_bytes=_read_linux_available_memory(),
    )


def probe_host_capabilities() -> HostCapabilitySnapshot:
    """Collect read-only OS facts; never enables features or launches project code."""
    system = platform.system().casefold()
    if system == "windows":
        return _probe_windows()
    if system == "linux":
        return _probe_linux()
    return HostCapabilitySnapshot(
        platform_id=system or "unsupported",
        architecture=platform.machine().casefold(),
        os_release=platform.release(),
        os_build=None,
        windows_edition_id=None,
        windows_hyperv_edition_supported=None,
        virtualization_firmware_enabled=None,
        slat_supported=None,
        hyperv_feature_enabled=None,
        hypervisor_present=None,
        kvm_device_available=None,
        is_wsl=False,
        cpu_count=os.cpu_count() or 0,
        available_memory_bytes=None,
    )


def evaluate_host_capabilities(
    snapshot: HostCapabilitySnapshot,
    *,
    registered_backend_ids: set[str] | frozenset[str] | None = None,
) -> SandboxCapabilityDecision:
    """Evaluate host prerequisites separately from backend/security acceptance."""
    if not isinstance(snapshot, HostCapabilitySnapshot):
        raise TypeError("A host capability snapshot is required.")
    if registered_backend_ids is None:
        registered = frozenset(BUILTIN_BACKEND_REGISTRY)
    else:
        if (not isinstance(registered_backend_ids, (set, frozenset))
                or any(not isinstance(item, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", item)
                       for item in registered_backend_ids)):
            raise ValueError("Registered backend identifiers are invalid.")
        registered = frozenset(registered_backend_ids)
    reasons: list[str] = []
    candidate: str | None = None

    if snapshot.platform_id == "windows":
        candidate = "hyperv-windows"
        if snapshot.architecture not in {"amd64", "x86_64", "arm64", "aarch64"}:
            reasons.append("unsupported_windows_architecture")
        if snapshot.windows_hyperv_edition_supported is not True:
            reasons.append("unsupported_or_unknown_windows_edition")
        if snapshot.virtualization_firmware_enabled is not True:
            reasons.append("virtualization_firmware_not_confirmed")
        if snapshot.slat_supported is not True:
            reasons.append("slat_not_confirmed")
        if snapshot.hyperv_feature_enabled is not True:
            reasons.append("hyperv_feature_not_enabled_or_unknown")
        if snapshot.hypervisor_present is not True:
            reasons.append("hypervisor_not_running_or_unknown")
    elif snapshot.platform_id == "linux":
        candidate = "kvm-linux"
        if snapshot.is_wsl:
            reasons.append("wsl_is_not_an_accepted_worker_host")
        if snapshot.kvm_device_available is not True:
            reasons.append("kvm_device_unavailable_or_inaccessible")
        if snapshot.architecture not in {"x86_64", "amd64", "aarch64", "arm64"}:
            reasons.append("unsupported_linux_architecture")
    else:
        reasons.append("unsupported_host_platform")

    if snapshot.cpu_count < MIN_WORKER_HOST_CPUS:
        reasons.append("insufficient_host_cpu_capacity")
    if (snapshot.available_memory_bytes is None
            or snapshot.available_memory_bytes < MIN_WORKER_HOST_AVAILABLE_MEMORY_BYTES):
        reasons.append("insufficient_or_unknown_available_memory")

    host_ready = not reasons
    backend_registered = candidate in registered if candidate is not None else False
    if not backend_registered:
        reasons.append("no_independently_reviewed_backend_registered")
    # Host facts alone never make a sandbox available. A real backend, its
    # measured runtime controls and independent review are separate gates.
    reasons.append("runtime_backend_not_implemented_or_accepted")
    return SandboxCapabilityDecision(
        status="sandbox_unavailable",
        candidate_backend_id=candidate,
        host_candidate_ready=host_ready,
        backend_registered=backend_registered,
        sandbox_available=False,
        reason_codes=tuple(sorted(set(reasons))),
    )


def probe_sandbox_availability() -> tuple[HostCapabilitySnapshot, SandboxCapabilityDecision]:
    snapshot = probe_host_capabilities()
    return snapshot, evaluate_host_capabilities(snapshot)
