import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from yaa_lite.agent.semantic_memory import SemanticMemoryError, rank_semantic_notes


@pytest.fixture
def provider(monkeypatch):
    requests = []
    replies = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            requests.append((self.path, payload))
            status, body = replies.pop(0)
            self.send_response(status)
            if status == 302:
                self.send_header('Location', 'http://example.invalid/')
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    monkeypatch.setenv('YAA_LOCAL_EMBEDDING_PORT', str(server.server_port))
    monkeypatch.setenv('YAA_LOCAL_EMBEDDING_MODEL', 'test-model')
    monkeypatch.setenv('HTTP_PROXY', 'http://example.invalid:1')
    monkeypatch.setenv('NO_PROXY', '')
    try:
        yield requests, replies
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_local_embedding_ranking_sends_only_active_bounded_notes(provider):
    requests, replies = provider
    replies.append((200, {'data': [{'index': 2, 'embedding': [0, 1]},
                                  {'index': 0, 'embedding': [1, 0]},
                                  {'index': 1, 'embedding': [1, 0.1]}]}))
    notes = [{'id': 1, 'content': 'موعد الجامعة'}, {'id': 2, 'content': 'unrelated'},
             {'id': 3, 'content': 'hidden', 'enabled': 0}]
    assert [n['id'] for n in rank_semantic_notes('university appointment', notes)] == [1]
    assert requests == [('/v1/embeddings', {'model': 'test-model', 'input': ['university appointment', 'موعد الجامعة', 'unrelated']})]


@pytest.mark.parametrize('status,body', [(302, {}), (200, {'data': []}),
    (200, {'data': [{'index': 0, 'embedding': [0, 0]}, {'index': 1, 'embedding': [1, 1]}]}),
    (200, {'data': [{'index': 0, 'embedding': [1, 0]}, {'index': 1, 'embedding': [1]}]}),
    (200, {'data': [{'index': 0, 'embedding': [1, 0]}, {'index': 0, 'embedding': [1, 0]}]})])
def test_invalid_local_response_fails_closed(provider, status, body):
    requests, replies = provider
    replies.append((status, body))
    with pytest.raises(SemanticMemoryError):
        rank_semantic_notes('query', [{'id': 1, 'content': 'note'}])
    assert len(requests) == 1


def test_no_provider_or_visible_notes(monkeypatch):
    monkeypatch.delenv('YAA_LOCAL_EMBEDDING_MODEL', raising=False)
    assert rank_semantic_notes('query', [{'content': 'disabled', 'enabled': 0}]) == []
    with pytest.raises(SemanticMemoryError):
        rank_semantic_notes('query', [{'content': 'active'}])



@pytest.mark.parametrize('enabled', ['0', 'false', 0.0, 2, None, [], {}])
def test_noncanonical_consent_flags_never_reach_the_embedding_provider(provider, enabled):
    requests, _ = provider
    notes = [{'id': 99, 'content': 'private disabled note', 'enabled': enabled}]

    assert rank_semantic_notes('find this note', notes) == []
    assert requests == []


def test_boolean_true_is_a_canonical_enabled_consent_flag(provider):
    requests, replies = provider
    replies.append((200, {'data': [{'index': 0, 'embedding': [1, 0]},
                                  {'index': 1, 'embedding': [1, 0]}]}))
    notes = [{'id': 1, 'content': 'enabled note', 'enabled': True}]

    assert [row['id'] for row in rank_semantic_notes('find enabled note', notes)] == [1]
    assert len(requests) == 1
