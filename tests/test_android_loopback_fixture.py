import hashlib
import http.client
import json
import ssl
from threading import Thread

import pytest

from scripts import android_loopback_fixture as fixture
from yaa_lite.remote.home import CERT_FILE


@pytest.fixture
def request_fixture(tmp_path):
    security = fixture.SecurityManager(tmp_path)
    security.setup('isolated test fixture')
    context, pin = fixture.tls_context(security)
    client = ssl.create_default_context(cafile=str(tmp_path / CERT_FILE))
    client.check_hostname = False  # Home pairing uses a pinned leaf certificate.
    with fixture.LoopbackServer(('127.0.0.1', 0), fixture.Handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True, do_handshake_on_connect=False)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def get(path, authorized=True):
            connection = http.client.HTTPSConnection('127.0.0.1', server.server_port, context=client, timeout=5)
            try:
                connection.connect()
                assert hashlib.sha256(connection.sock.getpeercert(True)).hexdigest() == pin
                headers = {'Authorization': 'Bearer ' + 'A' * 43} if authorized else {}
                connection.request('GET', path, headers=headers)
                response = connection.getresponse()
                return response.status, json.loads(response.read())
            finally:
                connection.close()

        try:
            yield get
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_only_synthetic_events_replay_on_epoch_change(request_fixture):
    get = request_fixture
    assert get('/v1/events?after=0', False)[0] == 401
    status, initial = get('/v1/events?after=0')
    assert status == 200 and initial['events'] == [fixture.EVENT]
    assert get('/v1/events?after=503')[0] == 503
    assert get('/v1/events?after=1')[1]['events'] == []
    assert get('/v1/events?after=1&epoch=previous')[1]['events'] == [fixture.EVENT]
    assert get('/v1/events?after=-1')[0] == 400
    assert not any(get('/v1/capabilities')[1].values())
