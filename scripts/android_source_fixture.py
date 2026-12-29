"""Disposable loopback-only source delivery fixture for the Android emulator."""
import os
from pathlib import Path
import secrets
import signal
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace

from yaa_lite.config import Settings
from yaa_lite.remote.home import tls_context
from yaa_lite.remote.mobile import MobileServer
from yaa_lite.remote.service import RemoteAssistant
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.db import ChatDB


class SourceServer(MobileServer):
    def _enqueue(self, request_id, fingerprint, task):
        kind, value = task
        if kind != 'callback' and task not in (
            ('text', 'أنشئ مشروع بايثون باسم mobile_demo'),
            ('text', '/source_status mobile_demo'),
        ):
            return 403, {'error': 'fixture_only'}
        return super()._enqueue(request_id, fingerprint, task)


def create_server(root):
    share = root / 'share'
    share.mkdir()
    security = SecurityManager(root)
    security.setup(secrets.token_urlsafe(32))
    context, fingerprint = tls_context(security)
    assistant = RemoteAssistant(
        ChatDB(root / 'chat.db'), Settings(remote_desktop_enabled=True, remote_files_root=str(share)),
        None, SimpleNamespace(), lambda text, **kw: server.publish(text, **kw),
        root / 'state', controller=SimpleNamespace())
    # Expose only the transport operations under test. No desktop or other tools.
    handler = SimpleNamespace(
        text=assistant.text, callback=assistant.callback, files=assistant.files,
        record_phone_receipt=assistant.record_phone_receipt, check_desktop=assistant.check_desktop,
        capabilities=lambda: {'desktop': False, 'files': True}, close=assistant.close)
    server = SourceServer('G' * 43, handler, root / 'inbox', port=0,
                          bind='127.0.0.1', tls_context=context)
    return server, fingerprint


def main():
    stopped = Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stopped.set())
    with TemporaryDirectory() as directory:
        os.environ['XDG_DATA_HOME'] = directory
        server, fingerprint = create_server(Path(directory))
        server.start()
        try:
            print(server.port, fingerprint, flush=True)
            stopped.wait()
        finally:
            server.stop()


if __name__ == '__main__':
    main()
