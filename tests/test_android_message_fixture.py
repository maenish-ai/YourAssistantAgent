import hashlib
import http.client
import json
import ssl
import time

from scripts.android_message_fixture import REQUEST_TEXT, REPLY_TEXT, create_server
from yaa_lite.remote.home import CERT_FILE


def test_authenticated_message_and_repeated_request_share_one_job(tmp_path):
    server, fingerprint = create_server(tmp_path)
    client = ssl.create_default_context(cafile=str(tmp_path / CERT_FILE))
    client.check_hostname = False  # The synthetic computer uses an explicit certificate pin.

    def request(path, message=None, authorized=True):
        conn = http.client.HTTPSConnection('127.0.0.1', server.port, context=client, timeout=5)
        try:
            conn.connect()
            assert hashlib.sha256(conn.sock.getpeercert(True)).hexdigest() == fingerprint
            headers = {'Authorization': 'Bearer ' + 'B' * 43} if authorized else {}
            if message is None:
                conn.request('GET', path, headers=headers)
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
        assert request('/v1/messages', REQUEST_TEXT, False)[0] == 401
        assert request('/v1/messages', 'unexpected')[0] == 400
        assert not any(request('/v1/capabilities')[1].values())
        status, first = request('/v1/messages', REQUEST_TEXT)
        assert status == 202
        status, repeat = request('/v1/messages', REQUEST_TEXT)
        assert status == 202 and repeat['duplicate'] and repeat['job_id'] == first['job_id']
        deadline = time.monotonic() + 5
        while True:
            status, page = request('/v1/events?after=0')
            assert status == 200
            if page['events'] or time.monotonic() >= deadline:
                break
            time.sleep(0.05)
        event, = page['events']
        assert event['text'] == REPLY_TEXT and event['id'] == page['cursor'] == 1
        assert request('/v1/events?after=1')[1]['events'] == []
    finally:
        server.stop()
