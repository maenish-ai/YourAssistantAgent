import hashlib
import http.client
import json
import ssl
from urllib.parse import quote_plus

import pytest

from scripts.android_download_fixture import create_server
from yaa_lite.remote.home import CERT_FILE


@pytest.fixture
def request_fixture(tmp_path):
    server, pin = create_server(tmp_path)
    context = ssl.create_default_context(cafile=str(tmp_path / CERT_FILE))
    context.check_hostname = False  # The Android client pins the leaf certificate.
    assert server.start()

    def request(path, authorized=True, upload=None):
        conn = http.client.HTTPSConnection('127.0.0.1', server.port, context=context, timeout=5)
        try:
            conn.connect()
            assert hashlib.sha256(conn.sock.getpeercert(True)).hexdigest() == pin
            headers = {'Authorization': 'Bearer ' + 'F' * 43} if authorized else {}
            if isinstance(upload, dict):
                headers.update({'Content-Type': 'application/json', 'X-Request-ID': 'receipt_test_123'})
                conn.request('POST', path, json.dumps(upload), headers)
            elif upload is None:
                conn.request('GET', path, headers=headers)
            else:
                headers.update({'Content-Type': 'application/octet-stream', 'X-Request-ID': 'synthetic_01'})
                conn.request('POST', path, upload, headers)
            response = conn.getresponse()
            return response.status, response.headers, response.read()
        finally:
            conn.close()

    try:
        yield request
    finally:
        server.stop()


def test_unicode_name_and_streamed_bytes(request_fixture):
    request = request_fixture
    name = 'تقرير + notes.txt'
    expected = ('Hello • مرحبا\n' * 8192).encode('utf-8')
    status, _, listing = request('/v1/files?path=')
    assert status == 200
    folder = json.loads(listing)
    assert folder['path'] == '' and not folder['can_upload']
    entry, = folder['entries']
    assert entry == dict(name=name, path=name, directory=False, size=len(expected))

    path = '/v1/files/download?path=' + quote_plus(entry['path'])
    assert request(path, authorized=False)[0] == 401
    status, headers, data = request(path)
    assert status == 200
    assert headers['Content-Type'] == 'application/octet-stream'
    assert headers['Cache-Control'] == 'no-store'
    assert int(headers['Content-Length']) == len(expected) > 2 * 65536
    assert data == expected


def test_missing_file_and_private_profile_are_unavailable(request_fixture):
    for name in ('missing.txt', '../' + CERT_FILE):
        status, headers, body = request_fixture('/v1/files/download?path=' + quote_plus(name))
        assert status == 400
        assert headers.get_content_type() == 'application/json'
        assert set(json.loads(body)) == {'error'}


def test_download_fixture_rejects_upload(request_fixture):
    status, _, body = request_fixture('/v1/files/upload?folder=&name=extra.txt', upload=b'synthetic')
    assert status == 403 and json.loads(body)['error'] == 'read_only_fixture'
    assert len(json.loads(request_fixture('/v1/files?path=')[2])['entries']) == 1


def test_interrupted_tls_download_stops_after_first_block_and_allows_retry(request_fixture):
    from scripts.android_download_fixture import CONTENT, NAME

    prefix = '/v1/files/download?path='
    with pytest.raises(http.client.IncompleteRead) as error:
        request_fixture(prefix + 'interrupted.bin')
    assert error.value.partial == CONTENT[:65536]
    assert request_fixture(prefix + quote_plus(NAME))[2] == CONTENT


def test_pinned_receipt_requires_auth_and_returns_android_post_id(request_fixture):
    from scripts.android_download_fixture import CONTENT

    payload = dict(nonce='a' * 48, size=len(CONTENT), sha256=hashlib.sha256(CONTENT).hexdigest())
    path = '/v1/source-receipt'
    assert request_fixture(path, authorized=False, upload=payload)[0] == 401
    assert request_fixture(path, upload=dict(payload, size=1))[0] == 409
    status, _, body = request_fixture(path, upload=payload)
    assert status == 200
    assert json.loads(body) == {'recorded': True, 'job_id': 'receipt_test_123'}
