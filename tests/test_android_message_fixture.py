from io import BytesIO
import hashlib
import http.client
import json
import ssl
import time
import zipfile

import pytest

from scripts.android_zip_fixture import create_server as create_zip_server

from scripts.android_message_fixture import REQUEST_TEXT, REPLY_TEXT, create_server
from yaa_lite.remote.home import CERT_FILE


@pytest.mark.parametrize('kind', ['message', 'zip'])
def test_authenticated_delivery_and_repeated_request_share_one_job(tmp_path, kind):
    if kind == 'zip':
        stream = BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr('example.txt', 'ملف عربي • Desktop')
        payload = stream.getvalue()
        expected = 'sha256:' + hashlib.sha256(payload).hexdigest()
        factory, token, endpoint = create_zip_server, 'C', '/v1/uploads'
        invalid = b'not an archive'
    else:
        factory, token, endpoint = create_server, 'B', '/v1/messages'
        payload, expected, invalid = REQUEST_TEXT, REPLY_TEXT, 'unexpected'
    server, fingerprint = factory(tmp_path)
    client = ssl.create_default_context(cafile=str(tmp_path / CERT_FILE))
    client.check_hostname = False  # The synthetic computer uses an explicit certificate pin.

    def request(path, message=None, authorized=True):
        conn = http.client.HTTPSConnection('127.0.0.1', server.port, context=client, timeout=5)
        try:
            conn.connect()
            assert hashlib.sha256(conn.sock.getpeercert(True)).hexdigest() == fingerprint
            headers = {'Authorization': 'Bearer ' + token * 43} if authorized else {}
            if message is None:
                conn.request('GET', path, headers=headers)
            elif isinstance(message, bytes):
                headers.update({'Content-Type': 'application/zip', 'X-Request-ID': 'test_zip_123'})
                conn.request('POST', path, message, headers)
            else:
                body = json.dumps({'text': message}, ensure_ascii=False).encode('utf-8')
                headers.update({'Content-Type': 'application/json', 'X-Request-ID': 'test_message_123'})
                conn.request('POST', path, body, headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    assert server.start()
    try:
        assert request(endpoint, payload, False)[0] == 401
        assert request(endpoint, invalid)[0] == 400
        assert not any(request('/v1/capabilities')[1].values())
        status, first = request(endpoint, payload)
        assert status == 202
        status, repeat = request(endpoint, payload)
        assert status == 202 and repeat['duplicate'] and repeat['job_id'] == first['job_id']
        deadline = time.monotonic() + 5
        while True:
            status, page = request('/v1/events?after=0')
            assert status == 200
            if page['events'] or time.monotonic() >= deadline:
                break
            time.sleep(0.05)
        event, = page['events']
        assert event['text'] == expected and event['id'] == page['cursor'] == 1
        assert request('/v1/events?after=1')[1]['events'] == []
    finally:
        server.stop()
