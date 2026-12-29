import hashlib
import http.client
import json
import secrets
import ssl

from scripts.android_source_fixture import create_server
from yaa_lite.remote.home import CERT_FILE


def test_disposable_source_service(tmp_path, monkeypatch):
    private = tmp_path / 'private'
    private.mkdir()
    monkeypatch.setattr('yaa_lite.remote.service.data_dir', lambda: private)
    server, pin = create_server(tmp_path)
    context = ssl.create_default_context(cafile=str(tmp_path / CERT_FILE))
    context.check_hostname = False
    assert server.start()

    def call(path, body=None, expected=200):
        conn = http.client.HTTPSConnection('127.0.0.1', server.port, context=context, timeout=5)
        try:
            conn.connect()
            assert hashlib.sha256(conn.sock.getpeercert(True)).hexdigest() == pin
            headers = {'Authorization': 'Bearer ' + 'G' * 43, 'Content-Type': 'application/json',
                       'X-Request-ID': secrets.token_urlsafe(16)}
            conn.request('POST' if body else 'GET', path, json.dumps(body) if body else None, headers)
            response = conn.getresponse()
            assert response.status == expected
            return response.read()
        finally:
            conn.close()

    def last():
        server._jobs.join()
        return json.loads(call('/v1/events'))['events'][-1]

    try:
        call('/v1/messages', {'text': '/source_zip forbidden'}, 403)
        call('/v1/messages', {'text': 'أنشئ مشروع بايثون باسم mobile_demo'}, 202)
        original = last()
        call('/v1/approvals', {'token': original['token'], 'approve': False}, 202)
        assert last()['clear_approval']
        assert original['token'].encode() not in call('/v1/events')
        call('/v1/messages', {'text': 'أنشئ مشروع بايثون باسم mobile_demo'}, 202)
        preview = last()
        assert preview['token'] != original['token']
        call('/v1/approvals', {'token': original['token'], 'approve': True}, 202)
        assert last() == preview
        assert not list((tmp_path / 'share').iterdir())
        call('/v1/approvals', {'token': preview['token'], 'approve': True}, 202)
        event = last()
        assert preview['token'].encode() not in call('/v1/events')
        data = call('/v1/files/download?path=mobile_demo-source.zip')
        digest = hashlib.sha256(data).hexdigest()
        assert digest in preview['text'] and digest == event['source_sha256']
        result = call('/v1/source-receipt', {'nonce': event['source_receipt'], 'size': len(data), 'sha256': digest})
        assert json.loads(result)['recorded']
        call('/v1/messages', {'text': '/source_status mobile_demo'}, 202)
        assert 'أبلغ الهاتف' in last()['text']
    finally:
        server.stop()
