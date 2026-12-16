"""Exercise the mobile API across an abrupt exit of an isolated test process."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import subprocess
import sys
import threading

import pytest

from yaa_lite.remote.mobile import MobileServer
from yaa_lite.storage.encrypted_sqlite import is_encrypted_database


TOKEN = 'R' * 43
OPERATION = 'restart_draft_0001'
BODY = {'text': 'مسودة تجريبية', 'frame_id': 'test', 'chatgpt': True, 'operation_id': OPERATION}


class DraftSink:
    def __init__(self, block=False):
        self.block = block
        self.entered = threading.Event()
        self.calls = []

    def check_desktop(self):
        pass

    def desktop_text(self, data):
        self.calls.append(data['text'])
        self.entered.set()
        if self.block:
            # The test process exits while the effect is still unacknowledged.
            threading.Event().wait(60)
        return {'state': 'verified'}

    def close(self):
        pass


def request(server, payload=None, request_id='original_transport'):
    connection = HTTPConnection('127.0.0.1', server.port, timeout=8)
    headers = {'Authorization': 'Bearer ' + TOKEN}
    try:
        if payload is None:
            connection.request('GET', '/v1/desktop/text?id=' + OPERATION, headers=headers)
        else:
            headers.update({'X-Request-ID': request_id, 'Content-Type': 'application/json'})
            connection.request('POST', '/v1/desktop/text', json.dumps(payload).encode(), headers)
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def interrupted_process(inbox, state):
    sink = DraftSink(block=state == 'unknown')
    server = MobileServer(TOKEN, sink, inbox, port=0)
    server.start()
    if request(server, BODY)[0] != 202 or not sink.entered.wait(8):
        raise RuntimeError('Initial operation did not reach the test sink')
    if not sink.block:
        server._jobs.join()
    expected = 'working' if sink.block else 'verified'
    if request(server) != (200, {'state': expected}) or sink.calls != [BODY['text']]:
        raise RuntimeError('Did not reach the intended interruption point')
    os._exit(73)  # Deliberately skip cleanup and all SQLite close hooks in this child.


@pytest.mark.parametrize('state', ['unknown', 'verified'])
def test_replay_after_process_loss(tmp_path, state):
    inbox = tmp_path / 'inbox'
    env = os.environ.copy()
    env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1] / 'src')
    child = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(inbox), state],
                           cwd=tmp_path, env=env, timeout=35, check=False)
    assert child.returncode == 73
    receipt, = tmp_path.glob('desktop-receipts-*.sqlite3')
    assert is_encrypted_database(receipt)
    assert OPERATION.encode() not in receipt.read_bytes()
    sink = DraftSink()
    server = MobileServer(TOKEN, sink, inbox, port=0)
    server.start()
    try:
        assert request(server) == (200, {'state': state})
        code, result = request(server, BODY, 'retry_transport')
        assert code == 202 and result['duplicate'] is True
        assert request(server, dict(BODY, text='changed'), 'changed_transport')[0] == 409
        assert request(server) == (200, {'state': state})
        # A distinct request must still work after recovery.
        fresh = dict(BODY, operation_id='another_operation', text='new draft')
        assert request(server, fresh, 'new_transport')[0] == 202
        assert sink.entered.wait(5)
        assert sink.calls == ['new draft']
    finally:
        server.stop()


if __name__ == '__main__':
    interrupted_process(Path(sys.argv[1]), sys.argv[2])
