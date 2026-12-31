"""The local commands share one private data directory and a process lock."""
from contextlib import contextmanager
import os
from pathlib import Path


def directory():
    if os.name == "nt":
        # Use the local user profile, never a shared working directory.
        root = Path(os.environ["LOCALAPPDATA"]) / "MaenishDemand"
        if not root.is_absolute() or root.drive.startswith("\\\\"):
            raise SystemExit("يلزم مجلد محلي لحساب ويندوز")
    else:
        os.umask(0o077)
        root = Path.home() / ".local/share/maenish-demand"
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or (os.name=="nt" and root.is_junction()):
        raise SystemExit("مجلد النتائج رابط غير مسموح")
    if os.name!="nt" and (root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077):
        raise SystemExit("يلزم مجلد خاص بالمالك")
    return root


@contextmanager
def exclusive(root):
    with (root / "worker.lock").open("a+b") as lock:
        try:
            if os.name=="nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("تأكد من عدم وجود مهمة أخرى ومن صلاحية مجلد النتائج") from exc
        try:
            yield
        finally:
            if os.name=="nt":
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
