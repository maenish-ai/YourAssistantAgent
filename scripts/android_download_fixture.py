"""Read-only synthetic file share for the Android adb reverse TLS test."""
import hashlib
from pathlib import Path
import secrets
import signal
from tempfile import TemporaryDirectory
from threading import Event, local

from yaa_lite.remote.files import RemoteFiles
from yaa_lite.remote.home import tls_context
from yaa_lite.remote.mobile import MobileServer
from yaa_lite.security.manager import SecurityManager


NAME = "تقرير + notes.txt"
CONTENT = "Hello • مرحبا\n".encode("utf-8") * 8192


class DownloadServer(MobileServer):
    def _enqueue(self, request_id, fingerprint, task):
        return 403, {"error": "read_only_fixture"}


class DownloadFiles(RemoteFiles):
    def __init__(self, share):
        super().__init__(share)
        self.request = local()

    def resolve(self, relative="", *, file=False):
        # A dedicated alias exercises a real short HTTPS response. Each request
        # runs on its own thread so normal downloads remain independent.
        if file and relative == "interrupted.bin":
            if not hasattr(self.request, "remaining"):
                self.request.remaining = 1
            relative = NAME
        return super().resolve(relative, file=file)

    def listing(self, relative=""):
        return {**super().listing(relative), "can_upload": False}


class SyntheticHandler:
    def __init__(self, share):
        self.files = DownloadFiles(share)

    def record_phone_receipt(self, nonce, digest, size):
        return (nonce == 'a' * 48 and digest == hashlib.sha256(CONTENT).hexdigest()
                and size == len(CONTENT))

    def check_desktop(self):
        state = self.files.request
        if hasattr(state, "remaining"):
            if not state.remaining:
                raise PermissionError("Synthetic sharing revoked")
            state.remaining -= 1

    def capabilities(self):
        return dict.fromkeys((
            "desktop", "computer_ai", "task_status", "task_queue", "task_queue_read",
            "dictation", "desktop_text", "window_control", "live_audio_preview",
        ), False) | {"files": True}


def create_server(root: Path) -> tuple[DownloadServer, str]:
    share = root / "download"
    share.mkdir()
    (share / NAME).write_bytes(CONTENT)
    security = SecurityManager(root)
    security.setup(secrets.token_urlsafe(32))
    context, fingerprint = tls_context(security)
    server = DownloadServer(
        "F" * 43, SyntheticHandler(share), root / "inbox", port=0,
        bind="127.0.0.1", tls_context=context,
    )
    return server, fingerprint


def main():
    stopped = Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stopped.set())
    with TemporaryDirectory() as directory:
        server, fingerprint = create_server(Path(directory))
        server.start()
        try:
            print(server.port, fingerprint, flush=True)
            stopped.wait()
        finally:
            server.stop()


if __name__ == "__main__":
    main()
