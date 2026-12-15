"""TLS ZIP receipt fixture for adb reverse CI. Never extract or execute uploads."""
import hashlib
from pathlib import Path
import secrets
import signal
from tempfile import TemporaryDirectory
from threading import Event

from yaa_lite.remote.home import tls_context
from yaa_lite.remote.mobile import MobileServer
from yaa_lite.security.manager import SecurityManager


class ZipServer(MobileServer):
    """The real transport validates ZIPs before submitting a document job."""

    def _enqueue(self, request_id, fingerprint, task):
        if task[0] != "document":
            return 400, {"error": "unexpected_fixture_input"}
        return super()._enqueue(request_id, fingerprint, task)


class SyntheticHandler:
    server: ZipServer

    def capabilities(self):
        return dict.fromkeys((
            "desktop", "files", "computer_ai", "task_status", "task_queue", "task_queue_read",
            "dictation", "desktop_text", "window_control", "live_audio_preview",
        ), False)

    def document(self, path: Path, caption: str):
        try:
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
        finally:
            path.unlink(missing_ok=True)
        self.server.publish("sha256:" + digest)


def create_server(root: Path) -> tuple[ZipServer, str]:
    security = SecurityManager(root)
    security.setup(secrets.token_urlsafe(32))
    context, fingerprint = tls_context(security)
    handler = SyntheticHandler()
    handler.server = ZipServer(
        "C" * 43, handler, root / "inbox", port=0, bind="127.0.0.1", tls_context=context,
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
