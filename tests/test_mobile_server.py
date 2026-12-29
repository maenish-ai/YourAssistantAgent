"""Exercise the real Android companion HTTP boundary without accounts/network."""
from io import BytesIO
from contextlib import closing
import json
import os
import queue
import socket
import stat
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zipfile

import pytest

from yaa_lite.remote.mobile import MAX_UPLOAD_BYTES, MobileServer, MobileServerError

TOKEN = 'A' * 43


class Assistant:
    def __init__(self):
        self.calls = queue.Queue()
        self.closed = False

    def text(self, text):
        self.calls.put(('text', text))

    def document(self, path, caption):
        self.calls.put(('document', path))

    def callback(self, callback):
        self.calls.put(('callback', callback))

    def stop_desktop_task(self):
        self.calls.put(('stop', None))

    def close(self):
        self.closed = True


@pytest.fixture
def companion(tmp_path):
    handler = Assistant()
    server = MobileServer(TOKEN, handler, tmp_path / 'inbox', port=0)
    assert server.start()
    yield server, handler
    server.stop()


def request(server, path, data=None, *, headers=None, raw=None, token=TOKEN, request_id='request_1234'):
    head = {'Authorization': 'Bearer ' + token}
    if data is not None:
        raw = json.dumps(data, ensure_ascii=False).encode()
        head.update({'Content-Type': 'application/json', 'X-Request-ID': request_id})
    if headers:
        head.update(headers)
    req = Request(f'http://127.0.0.1:{server.port}' + path, data=raw, headers=head)
    try:
        response = urlopen(req, timeout=3)
    except HTTPError as error:
        response = error
    with response:
        return response.code, json.load(response), dict(response.headers)


def make_zip():
    stream = BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('src/example.py', 'print("hello")')
    return stream.getvalue()


def test_bound_to_loopback_and_no_tasks_until_requested(companion):
    server, handler = companion
    assert server._server.server_address[0] == '127.0.0.1'
    assert handler.calls.empty()
    assert 'waiting' in server.status_text()
    status, body, _ = request(server, '/v1/events?after=0')
    assert status == 200 and body['events'] == []
    assert 'connected' in server.status_text()


def test_auth_and_origin_are_required_for_every_endpoint(companion):
    server, handler = companion
    for path, data in [('/v1/events', None), ('/v1/messages', {'text': 'publish'})]:
        status, body, headers = request(server, path, data, token='wrong')
        assert status == 401
        assert TOKEN not in json.dumps(body)
        assert 'Access-Control-Allow-Origin' not in headers
    assert request(server, '/v1/events', headers={'Origin': 'https://evil.test'})[0] == 403
    assert handler.calls.empty()


def test_messages_new_chat_and_callback_are_serialized(companion):
    server, handler = companion
    assert request(server, '/v1/messages', {'text': 'مرحبا'}, request_id='message_001')[0] == 202
    assert request(server, '/v1/new-chat', {}, request_id='newchat_001')[0] == 202
    assert request(server, '/v1/approvals', {'token': 'opaque_nonce_123', 'approve': False}, request_id='cancel_001')[0] == 202
    assert [handler.calls.get(timeout=2) for _ in range(3)] == [
        ('text', 'مرحبا'), ('text', '/new'), ('callback', 'cancel:opaque_nonce_123')]
    assert request(server, '/v1/approvals', {'token': 'opaque_nonce_123', 'approve': True}, request_id='approve_001')[0] == 202
    assert handler.calls.get(timeout=2) == ('callback', 'approve:opaque_nonce_123')


def test_duplicate_request_returns_same_job_and_conflict_rejected(companion):
    server, handler = companion
    first = request(server, '/v1/messages', {'text': 'prepare ZIP'})
    retry = request(server, '/v1/messages', {'text': 'prepare ZIP'})
    assert first[0] == retry[0] == 202
    assert first[1]['job_id'] == retry[1]['job_id']
    assert retry[1]['duplicate']
    assert handler.calls.get(timeout=2) == ('text', 'prepare ZIP')
    assert handler.calls.empty()
    assert request(server, '/v1/messages', {'text': 'other instruction'})[0] == 409


def test_event_polling_is_replayable_and_buttons_have_opaque_token(companion):
    server, _ = companion
    expiry = time.time() + 120
    server.send_message(0, 'First')
    server.send_message(0, 'Review these files', {'inline_keyboard': [[
        {'text': 'Approve', 'callback_data': 'approve:opaque_nonce_123'},
        {'text': 'Cancel', 'callback_data': 'cancel:opaque_nonce_123'},
    ]], 'expires_at': expiry})
    result = request(server, '/v1/events?after=0')[1]
    assert result == request(server, '/v1/events?after=0')[1]
    assert result['cursor'] == 2
    assert result['events'][1]['token'] == 'opaque_nonce_123'
    assert result['events'][1]['expires_at'] == expiry
    assert result['events'][1]['type'] == 'approval'
    assert TOKEN not in json.dumps(result)
    assert request(server, '/v1/events?after=2')[1]['events'] == []
    assert request(server, '/v1/events?after=999')[1]['reset']


def test_uploaded_zip_has_random_confined_name_and_duplicates_cleaned(companion):
    server, handler = companion
    payload = make_zip()
    headers = {'Content-Type': 'application/zip', 'X-Request-ID': 'upload_001', 'X-Filename': '../../evil.zip'}
    assert request(server, '/v1/uploads', raw=payload, headers=headers)[0] == 202
    kind, path = handler.calls.get(timeout=2)
    assert kind == 'document'
    assert path.parent == server.inbox
    assert path.name != 'evil.zip'
    assert path.read_bytes() == payload
    if os.name != 'nt':
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert request(server, '/v1/uploads', raw=payload, headers=headers)[1]['duplicate']
    assert list(server.inbox.iterdir()) == [path]
    assert handler.calls.empty()


def test_invalid_payload_and_oversized_upload_are_rejected(companion):
    server, handler = companion
    assert request(server, '/v1/messages', {'text': ''})[0] == 400
    assert request(server, '/v1/messages', {'text': 'x' * 6001})[0] == 400
    assert request(server, '/v1/approvals', {'token': 'opaque_nonce_123', 'approve': 'yes'})[0] == 400
    assert request(server, '/v1/new-chat', {'execute': True})[0] == 400
    assert request(server, '/v1/messages', {'text': 'x'}, request_id='')[0] == 400
    assert request(server, '/v1/uploads', raw=b'not a zip', headers={
        'Content-Type': 'application/zip', 'X-Request-ID': 'upload_bad1'})[0] == 400
    assert not list(server.inbox.iterdir())
    assert request(server, '/v1/uploads', raw=b'x', headers={
        'Content-Type': 'application/zip', 'Content-Length': str(MAX_UPLOAD_BYTES + 1),
        'X-Request-ID': 'upload_big1'})[0] == 413
    assert request(server, '/v1/events?after=bad')[0] == 400
    assert handler.calls.empty()


def test_stopping_invalidates_handler_and_discards_queued_tasks(tmp_path):
    class Blocking(Assistant):
        def __init__(self):
            super().__init__()
            self.started = threading.Event()
            self.release = threading.Event()
        def text(self, text):
            self.started.set()
            self.release.wait(3)
            self.calls.put(('text', text))

    handler = Blocking()
    server = MobileServer(TOKEN, handler, tmp_path, port=0)
    server.start()
    assert request(server, '/v1/messages', {'text': 'running'}, request_id='running_01')[0] == 202
    assert handler.started.wait(2)
    assert request(server, '/v1/messages', {'text': 'queued'}, request_id='queued_001')[0] == 202
    server.stop()
    handler.release.set()
    server._worker.join(timeout=2)
    assert handler.closed
    assert handler.calls.get(timeout=1) == ('text', 'running')
    assert handler.calls.empty()
    assert server.publish('late event') == {}
    assert 'stopped' in server.status_text()


def test_queue_backpressure_does_not_cache_unaccepted_request(tmp_path):
    class Blocking(Assistant):
        def text(self, text):
            started.set()
            release.wait(3)
    started, release = threading.Event(), threading.Event()
    server = MobileServer(TOKEN, Blocking(), tmp_path, port=0)
    server.start()
    try:
        assert request(server, '/v1/messages', {'text': 'running'}, request_id='running_01')[0] == 202
        assert started.wait(2)
        for index in range(16):
            assert request(server, '/v1/messages', {'text': str(index)}, request_id=f'queued_{index:03}')[0] == 202
        assert request(server, '/v1/messages', {'text': 'overflow'}, request_id='overflow_01')[0] == 429
        assert 'overflow_01' not in server._requests
    finally:
        release.set()
        server.stop()


def test_weak_token_is_not_accepted(tmp_path):
    with pytest.raises(MobileServerError):
        MobileServer('short', Assistant(), tmp_path)


def test_events_paginate_by_utf8_byte_limit(companion):
    server, _ = companion
    from yaa_lite.remote.mobile import MAX_EVENTS_RESPONSE_BYTES
    for index in range(12):
        server.publish('ش' * 60000 + str(index))
    first = request(server, '/v1/events?after=0')[1]
    assert 0 < len(first['events']) < 12
    assert len(json.dumps(first, ensure_ascii=False).encode('utf-8')) <= MAX_EVENTS_RESPONSE_BYTES
    assert first['cursor'] == first['events'][-1]['id']
    assert first['has_more'] is True
    second = request(server, '/v1/events?after=' + str(first['cursor']))[1]
    assert second['events'][0]['id'] == first['cursor'] + 1
    assert second['has_more'] is False
    assert first['events'] + second['events'] == list(server._events)


def test_clear_approval_is_replayed_to_phone(companion):
    server, _ = companion
    server.publish('Review', approval_token='opaque_nonce_123')
    server.publish('', clear_approval=True)
    events = request(server, '/v1/events?after=0')[1]['events']
    assert events[0]['text'] == 'Review' and 'token' not in events[0]
    assert events[-1]['clear_approval'] is True
    assert events[-1]['type'] == 'message'
    assert events[-1]['text'] == ''


def test_stop_is_immediate_and_deduplicated_while_job_worker_is_busy(companion):
    server, handler = companion
    started = threading.Event()
    release = threading.Event()

    def busy_task(text):
        started.set()
        release.wait(timeout=3)

    handler.text = busy_task
    assert request(server, '/v1/messages', {'text': 'do work'}, request_id='working_123')[0] == 202
    try:
        assert started.wait(timeout=2)
        first = request(server, '/v1/desktop/stop', {})
        retry = request(server, '/v1/desktop/stop', {})
        assert first[0] == retry[0] == 202
        assert retry[1] == {'job_id': first[1]['job_id'], 'duplicate': True}
        assert request(server, '/v1/messages', {'text': 'different action'})[0] == 409
        assert handler.calls.get_nowait() == ('stop', None)
        assert handler.calls.empty()
    finally:
        release.set()


def test_tracked_desktop_text_deduplicates_after_reconnect_and_reports_result(companion):
    server, handler = companion
    handler.check_desktop = lambda: None
    started, release = threading.Event(), threading.Event()
    writes = []

    def insert(data):
        writes.append(data['text'])
        started.set()
        release.wait(timeout=4)
        return {'state': 'verified'}

    handler.desktop_text = insert
    path = '/v1/desktop/text'
    data = {'operation_id': 'test_operation_1', 'frame_id': 'selected', 'text': 'نص عربي', 'chatgpt': True}
    try:
        first = request(server, path, data, request_id='transport_01')
        assert first[0] == 202 and started.wait(timeout=2)
        assert request(server, path + '?id=test_operation_1')[1] == {'state': 'working'}
        retry = request(server, path, data, request_id='transport_02')
        assert retry[1] == {'job_id': first[1]['job_id'], 'duplicate': True}
        assert request(server, path, dict(data, text='changed'), request_id='transport_03')[0] == 409
    finally:
        release.set()
    server._jobs.join()
    assert request(server, path + '?id=test_operation_1')[1] == {'state': 'verified'}
    assert request(server, path + '?id=unknown_job')[1] == {'state': 'unknown'}
    assert writes == ['نص عربي']


def test_desktop_text_receipt_prevents_duplicate_write_after_server_restarts(tmp_path):
    class DesktopHandler(Assistant):
        def check_desktop(self):
            pass

        def desktop_text(self, data):
            self.calls.put(data['text'])
            return {'state': 'verified'}

    handler = DesktopHandler()
    first = MobileServer(TOKEN, handler, tmp_path/'inbox', port=0)
    first.start()
    receipt_path = first._desktop_receipts.path
    payload = dict(operation_id='persistent_draft_1', frame_id='known', text='مسودة عربية', chatgpt=True)
    try:
        assert request(first, '/v1/desktop/text', payload)[0] == 202
        first._jobs.join()
        assert handler.calls.get_nowait() == 'مسودة عربية'
    finally:
        first.stop()

    next_handler = DesktopHandler()
    restarted = MobileServer(TOKEN, next_handler, tmp_path/'inbox', port=0)
    restarted.start()
    try:
        assert request(restarted, '/v1/desktop/text?id=persistent_draft_1')[1] == {'state': 'verified'}
        retry = request(restarted, '/v1/desktop/text', payload)
        assert retry[0] == 202 and retry[1]['duplicate']
        assert request(restarted, '/v1/desktop/text', dict(payload, text='different'))[0] == 409
        assert next_handler.calls.empty()
    finally:
        restarted.stop()
    from yaa_lite.storage.encrypted_sqlite import DATABASE_MAGIC
    assert receipt_path.read_bytes().startswith(DATABASE_MAGIC)
    assert 'مسودة عربية'.encode() not in receipt_path.read_bytes()


def test_interrupted_receipt_is_unknown_and_cannot_be_reserved_again(tmp_path):
    from yaa_lite.remote.desktop_receipts import DesktopTextReceipts

    path = tmp_path / 'receipts.sqlite3'
    first = DesktopTextReceipts(path, TOKEN)
    assert first.reserve('operation', 'fingerprint') == 'new'
    from yaa_lite.storage.encrypted_sqlite import DATABASE_MAGIC
    assert first.path.read_bytes().startswith(DATABASE_MAGIC)
    assert b'fingerprint' not in first.path.read_bytes()
    reopened = DesktopTextReceipts(path, TOKEN)
    assert reopened.lookup('operation') == {'state': 'unknown'}
    assert reopened.reserve('operation', 'fingerprint') == 'duplicate'
    assert reopened.reserve('operation', 'different') == 'conflict'
    assert DesktopTextReceipts(path, 'B' * 43).reserve('operation', 'fingerprint') == 'new'


def test_graceful_shutdown_marks_queued_desktop_write_cancelled_without_replay(tmp_path):
    started, release = threading.Event(), threading.Event()

    class DesktopHandler(Assistant):
        def check_desktop(self):
            pass

        def text(self, value):
            started.set()
            release.wait(5)

        def desktop_text(self, data):
            self.calls.put(data['text'])
            return {'state': 'verified'}

    handler = DesktopHandler()
    first = MobileServer(TOKEN, handler, tmp_path / 'inbox', port=0)
    first.start()
    payload = dict(operation_id='queued_draft_1', frame_id='known', text='مسودة', chatgpt=True)
    try:
        assert request(first, '/v1/messages', {'text': 'hold queue'})[0] == 202
        assert started.wait(2)
        assert request(first, '/v1/desktop/text', payload, request_id='queued_transport_01')[0] == 202
        first.stop()
    finally:
        release.set()
    first._worker.join(timeout=2)
    assert first._worker is not None and not first._worker.is_alive()
    assert first._desktop_receipts is None
    restarted = MobileServer(TOKEN, handler, tmp_path / 'inbox', port=0)
    restarted.start()
    try:
        assert request(restarted, '/v1/desktop/text?id=queued_draft_1')[1] == {'state': 'cancelled'}
        retry = request(restarted, '/v1/desktop/text', payload)
        assert retry[0] == 202 and retry[1]['duplicate']
        assert handler.calls.empty()
    finally:
        restarted.stop()


def test_completed_text_receipt_survives_late_updates_after_reconnect(tmp_path):
    from yaa_lite.remote.desktop_receipts import DesktopTextReceipts

    path = tmp_path / 'receipts.sqlite3'
    first = DesktopTextReceipts(path, TOKEN)
    assert first.reserve('operation', 'fingerprint') == 'new'
    first.finish('operation', 'cancelled')
    reopened = DesktopTextReceipts(path, TOKEN)
    reopened.finish('operation', 'verified')
    reopened.finish('operation', 'unknown')
    assert reopened.lookup('operation') == {'state': 'cancelled'}
    assert reopened.reserve('operation', 'fingerprint') == 'duplicate'


def test_legacy_plaintext_desktop_receipts_are_migrated_and_removed(tmp_path):
    import hashlib
    import hmac
    import sqlite3
    from yaa_lite.remote.desktop_receipts import DesktopTextReceipts
    from yaa_lite.storage.encrypted_sqlite import DATABASE_MAGIC

    legacy = tmp_path / 'desktop-receipts.sqlite3'
    token = TOKEN.encode('utf-8')
    scope = hmac.digest(token, b'yaa-desktop-receipts-v1', hashlib.sha256)
    fingerprint = hmac.digest(token, b'old-fingerprint', hashlib.sha256)
    with closing(sqlite3.connect(legacy)) as db, db:
        db.execute('CREATE TABLE desktop_text_receipts(scope BLOB NOT NULL, operation_id TEXT NOT NULL, fingerprint BLOB NOT NULL, state TEXT NOT NULL, PRIMARY KEY(scope,operation_id))')
        db.execute('INSERT INTO desktop_text_receipts VALUES(?,?,?,?)', (scope, 'old-operation', fingerprint, 'unknown'))
    receipts = DesktopTextReceipts(legacy, TOKEN)
    assert receipts.lookup('old-operation') == {'state': 'unknown'}
    assert receipts.path.read_bytes().startswith(DATABASE_MAGIC)
    assert not legacy.exists()


def test_failed_start_releases_receipts_and_allows_retry(tmp_path):
    handler = Assistant()
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen(1)
        server = MobileServer(TOKEN, handler, tmp_path / "inbox", port=occupied.getsockname()[1])
        with pytest.raises(MobileServerError):
            server.start()

    assert server._server is None
    assert server._desktop_receipts is None
    server.port = 0
    try:
        assert server.start()
        assert server._desktop_receipts is not None
    finally:
        server.stop()


def test_chat_draft_preview_requires_pairing_and_desktop_access(companion):
    server, handler = companion
    calls = []
    handler.check_desktop = lambda: calls.append('checked')
    handler.prepare_chatgpt_draft = lambda: {'draft_ready': True, 'frame_id': 'bound'}
    path = '/v1/desktop?draft=chatgpt'
    assert request(server, path, token='wrong')[0] in (401, 403)
    assert not calls
    status, data, _ = request(server, path)
    assert status == 200 and data == {'draft_ready': True, 'frame_id': 'bound'}
    assert calls == ['checked']


def test_replaced_preview_is_inert_even_before_replay_reaches_last_page(companion):
    server, _ = companion
    server.publish('Old preview', approval_token='old_approval_nonce')
    for i in range(105):
        server.publish(str(i))
    server.publish('Current preview', approval_token='new_approval_nonce')
    first = request(server, '/v1/events?after=0')[1]
    assert first['has_more'] and first['events'][0]['text'] == 'Old preview'
    assert 'old_approval_nonce' not in json.dumps(first)
    last = request(server, '/v1/events?after=' + str(first['cursor']))[1]
    assert last['events'][-1]['token'] == 'new_approval_nonce'


def test_replay_retires_expired_approval_without_losing_preview(companion, monkeypatch):
    server, _ = companion
    now = time.time()
    server.publish('Review', approval_token='expiring_nonce_123', expires_at=now + 90)
    assert 'token' in server._snapshot(0)['events'][0]
    monkeypatch.setattr('yaa_lite.remote.mobile.time.time', lambda: now + 91)
    assert 'token' not in server._snapshot(0)['events'][0]
    monkeypatch.setattr('yaa_lite.remote.mobile.time.time', lambda: now)
    assert 'token' not in server._snapshot(0)['events'][0]
    assert server._snapshot(0)['events'][0]['text'] == 'Review'
    assert 'token' not in server.publish('Expired', approval_token='already_expired_1', expires_at=0)
    with pytest.raises(MobileServerError):
        server.publish('Invalid', approval_token='invalid_expiry_1', expires_at=float('nan'))
