"""Synthetic receipt tracking over adb reverse TLS. No desktop input or browser access."""
from pathlib import Path
import secrets
import signal
from tempfile import TemporaryDirectory
from threading import Event

from yaa_lite.remote.home import tls_context
from yaa_lite.remote.mobile import MobileServer
from yaa_lite.security.manager import SecurityManager


DRAFT = {"text": "Draft • مسودة", "frame_id": "synthetic", "chatgpt": True}


class ReceiptServer(MobileServer):
    def _enqueue(self, request_id, fingerprint, task):
        if task != ("desktop_text", dict(DRAFT, action="text", guard_window=True)):
            return 400, {"error": "unexpected_fixture_input"}
        return super()._enqueue(request_id, fingerprint, task)


class SyntheticHandler:
    server: ReceiptServer

    def __init__(self):
        self.calls = 0

    def capabilities(self):
        return dict.fromkeys((
            "desktop", "files", "computer_ai", "task_status", "task_queue", "task_queue_read",
            "dictation", "window_control", "live_audio_preview",
        ), False) | {"desktop_text": True}

    def check_desktop(self):
        # MobileServer checks this before the fixture restricts the queued task.
        pass

    def desktop_text(self, data):
        # Only the server's serial desktop worker can dispatch this synthetic action.
        self.calls += 1
        self.server.publish(f"receipt-{self.calls}")
        return {"state": "verified" if self.calls == 1 else "failed"}


def create_server(root: Path) -> tuple[ReceiptServer, str]:
    security = SecurityManager(root)
    security.setup(secrets.token_urlsafe(32))
    context, fingerprint = tls_context(security)
    handler = SyntheticHandler()
    handler.server = ReceiptServer(
        "E" * 43, handler, root / "inbox", port=0, bind="127.0.0.1", tls_context=context,
    )
    return handler.server, fingerprint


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
