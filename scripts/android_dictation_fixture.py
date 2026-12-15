"""TLS receipt for one synthetic silent audio sample. No recording or transcription."""
import hashlib
from pathlib import Path
import secrets
import signal
from tempfile import TemporaryDirectory
from threading import Event

from yaa_lite.remote.home import tls_context
from yaa_lite.remote.mobile import MobileServer
from yaa_lite.security.manager import SecurityManager


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


SAMPLE_DIGEST = digest(Path(__file__).resolve().parents[1] / "android/app/src/androidTest/assets/silence.m4a")


class DictationServer(MobileServer):
    """Queue only the repository’s synthetic sample on the real audio worker."""

    def _enqueue(self, request_id, fingerprint, task):
        if task[0] != "dictation" or digest(task[1][0]) != SAMPLE_DIGEST:
            return 400, {"error": "unexpected_fixture_input"}
        return super()._enqueue(request_id, fingerprint, task)


class SyntheticHandler:
    server: DictationServer

    def capabilities(self):
        return dict.fromkeys((
            "desktop", "files", "computer_ai", "task_status", "task_queue", "task_queue_read",
            "desktop_text", "window_control", "live_audio_preview",
        ), False) | {"dictation": True}

    def dictation(self, path: Path, identifier: str):
        try:
            receipt = digest(path)
        finally:
            path.unlink(missing_ok=True)
        if receipt == SAMPLE_DIGEST:
            self.server.publish("", dictation_id=identifier, dictation_text="sha256:" + receipt)


def create_server(root: Path) -> tuple[DictationServer, str]:
    security = SecurityManager(root)
    security.setup(secrets.token_urlsafe(32))
    context, fingerprint = tls_context(security)
    handler = SyntheticHandler()
    handler.server = DictationServer(
        "D" * 43, handler, root / "inbox", port=0, bind="127.0.0.1", tls_context=context,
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
