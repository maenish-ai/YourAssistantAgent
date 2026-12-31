"""Offline Windows smoke test of both pinned models after setup."""
import ctypes
from ctypes import wintypes
import io
import os
from PIL import Image
import content_filter
import scene_check


def peak_mib():
    # PROCESS_MEMORY_COUNTERS in psapi.h
    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD),
                    ("peak", ctypes.c_size_t), ("rest", ctypes.c_size_t * 7)]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    get_process = ctypes.windll.kernel32.GetCurrentProcess
    get_process.restype = wintypes.HANDLE
    read = ctypes.windll.psapi.GetProcessMemoryInfo
    read.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    read.restype = wintypes.BOOL
    if not read(get_process(), ctypes.byref(counters), counters.cb) or not counters.peak:
        raise ctypes.WinError()
    return counters.peak / (1024 * 1024)


def check():
    data = io.BytesIO()
    Image.new("RGB", (512, 512), "teal").save(data, format="PNG")
    content_filter.session()
    scene_check.session()
    # Classification is immaterial for a solid test swatch. Inference errors
    # still fail the job, including missing files after snapshot cleanup.
    try:
        content_filter.check(data.getvalue())
    except content_filter.Rejected:
        pass
    try:
        scene_check.check(data.getvalue(), "boat")
    except scene_check.Mismatch:
        pass
    if os.name == "nt":
        print(f"Windows model process peak working set {peak_mib():.1f} MiB")


if __name__ == "__main__":
    check()
