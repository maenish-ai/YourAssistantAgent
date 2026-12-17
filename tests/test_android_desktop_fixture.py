import hashlib
import http.client
import json
import ssl
import time

import pytest

from scripts.android_desktop_fixture import create_server
from yaa_lite.remote.home import CERT_FILE


@pytest.fixture
def request_fixture(tmp_path):
    server, pin = create_server(tmp_path)
    context = ssl.create_default_context(cafile=str(tmp_path / CERT_FILE))
    context.check_hostname = False  # Match the Android pinned-leaf trust model.
    assert server.start()

    def request(path, data=None, request_id='transport_01', authorized=True):
        conn = http.client.HTTPSConnection('127.0.0.1', server.port, context=context, timeout=5)
        try:
            conn.connect()
            assert hashlib.sha256(conn.sock.getpeercert(True)).hexdigest() == pin
            headers = {'Authorization': 'Bearer ' + 'E' * 43} if authorized else {}
            if data is None:
                conn.request('GET', path, headers=headers)
            else:
                headers.update({'Content-Type': 'application/json', 'X-Request-ID': request_id})
                conn.request('POST', path, json.dumps(data, ensure_ascii=False).encode(), headers)
            response = conn.getresponse()
            return response.status, json.loads(response.read())
        finally:
            conn.close()

    try:
        yield request
    finally:
        server.stop()


def terminal_state(request, operation):
    deadline = time.monotonic() + 5
    while True:
        status, result = request('/v1/desktop/text?id=' + operation)
        assert status == 200
        if result['state'] not in ('queued', 'working'):
            return result['state']
        assert time.monotonic() < deadline
        time.sleep(0.05)


def test_receipt_survives_transport_retry_without_reexecuting(request_fixture):
    request = request_fixture
    route = '/v1/desktop/text'
    first = dict(operation_id='operation_01', text='Draft • مسودة', frame_id='synthetic', chatgpt=True)
    assert request(route, first, authorized=False)[0] == 401
    for change in (dict(text='different'), dict(frame_id='other'), dict(chatgpt=False)):
        assert request(route, dict(first, **change))[0] == 400
    assert request('/v1/desktop/input', {'action': 'click'})[0] == 400
    assert request('/v1/events?after=0')[1]['events'] == []
    assert terminal_state(request, first['operation_id']) == 'unknown'

    status, accepted = request(route, first)
    assert status == 202 and accepted == {'job_id': 'desktop_text_operation_01'}
    assert terminal_state(request, first['operation_id']) == 'verified'
    assert request(route, first, 'transport_02') == (202, dict(accepted, duplicate=True))

    second = dict(first, operation_id='operation_02')
    assert request(route, second, 'transport_03') == (202, {'job_id': 'desktop_text_operation_02'})
    assert terminal_state(request, second['operation_id']) == 'failed'
    assert terminal_state(request, first['operation_id']) == 'verified'
    status, page = request('/v1/events?after=0')
    assert status == 200 and page['cursor'] == 2
    assert [(event['type'], event['text']) for event in page['events']] == [
        ('message', 'receipt-1'), ('message', 'receipt-2')]
    assert request('/v1/events?after=2')[1]['events'] == []
