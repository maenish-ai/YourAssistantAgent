"""A changing file must not produce a complete Content-Length response."""
from http.client import HTTPConnection, IncompleteRead
import os
import socketserver
from types import SimpleNamespace

import pytest

from yaa_lite.remote.files import RemoteFiles
from yaa_lite.remote.mobile import MobileServer


TOKEN = 'D' * 43
FIRST = b'a' * 65536
PAYLOAD = FIRST + b'second block'


@pytest.fixture
def download(tmp_path):
    shared = tmp_path / 'shared'
    shared.mkdir()
    source = shared / 'data.bin'
    source.write_bytes(PAYLOAD)
    handler = SimpleNamespace(files=RemoteFiles(shared), check_desktop=lambda: None, close=lambda: None)
    server = MobileServer(TOKEN, handler, tmp_path / 'inbox', port=0)
    server.start()
    try:
        def request():
            connection = HTTPConnection('127.0.0.1', server.port, timeout=5)
            try:
                connection.request('GET', '/v1/files/download?path=data.bin',
                                   headers={'Authorization': 'Bearer ' + TOKEN})
                with connection.getresponse() as response:
                    return response.status, response.read()
            finally:
                connection.close()

        yield source, request, server
    finally:
        server.stop()


@pytest.mark.parametrize('change', ['append', 'rewrite', 'replace'])
def test_mutation_after_first_block_does_not_complete(download, change, monkeypatch):
    if change == 'replace' and os.name == 'nt':
        pytest.skip('Windows disallows replacement while the original path is open')
    source, request, _ = download
    original = source.stat()
    write = socketserver._SocketWriter.write
    changed = []

    def deliver(stream, block):
        count = write(stream, block)
        # Run on the server thread between its two reads, independent of timing.
        if block == FIRST and not changed:
            if change == 'replace':
                other = source.with_name('replacement')
                other.write_bytes(b'x' * len(PAYLOAD))
                os.utime(other, ns=(original.st_atime_ns, original.st_mtime_ns))
                other.replace(source)
            elif change == 'rewrite':
                source.write_bytes(b'y' * len(PAYLOAD))
                os.utime(source, ns=(original.st_atime_ns, original.st_mtime_ns + 10_000_000_000))
            else:
                with source.open('ab') as target:
                    target.write(b'extra')
            changed.append(change)
        return count

    monkeypatch.setattr(socketserver._SocketWriter, 'write', deliver)
    with pytest.raises(IncompleteRead) as interrupted:
        request()
    assert changed == [change]
    assert interrupted.value.partial == FIRST
    assert request() == (200, source.read_bytes())


def test_direct_download_preserves_complete_and_empty_files_and_cap(download, monkeypatch):
    source, request, _ = download
    assert request() == (200, PAYLOAD)
    monkeypatch.setattr('yaa_lite.remote.files.MAX_TRANSFER', len(PAYLOAD) - 1)
    assert request()[0] == 413
    source.write_bytes(b'')
    assert request() == (200, b'')


@pytest.mark.parametrize('reason', ['disabled', 'stopping'])
def test_download_stops_between_blocks_when_access_ends(download, monkeypatch, reason):
    source, request, server = download
    source.write_bytes(FIRST + b'b' * 65536 + b'last')
    write = socketserver._SocketWriter.write

    def disabled():
        raise RuntimeError('File transfer disabled')

    def deliver(stream, block):
        count = write(stream, block)
        if block == FIRST:
            if reason == 'stopping':
                server._stopping.set()
            else:
                monkeypatch.setattr(server.handler, 'check_desktop', disabled)
        return count

    monkeypatch.setattr(socketserver._SocketWriter, 'write', deliver)
    with pytest.raises(IncompleteRead) as interrupted:
        request()
    assert interrupted.value.partial == FIRST
