import sqlite3
from contextlib import closing

import pytest

from yaa_lite.security.manager import SecurityManager, SecurityError
from yaa_lite.storage.db import ChatDB


def test_legacy_chat_migration_and_search(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    legacy = ChatDB(path)
    sid = legacy.create_session('hammer', 'sensitive title', 'sensitive category')
    legacy.add_message('user', 'sensitive body', 'hammer', sid)
    legacy.add_message('assistant', 'second body', 'hammer', sid)
    legacy.add_message('user', 'legacy unsourced', 'hammer')
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db = ChatDB(path, memory_security=security)
    assert db.get_session(sid)['title'] == 'sensitive title'
    assert db.list_sessions()[0]['category'] == 'sensitive category'
    assert db.recent_messages('hammer', session_id=sid) == [
        {'role': 'user', 'content': 'sensitive body'}, {'role': 'assistant', 'content': 'second body'}]
    assert db.recent_messages('hammer')[-1]['content'] == 'legacy unsourced'
    assert [r['id'] for r in db.search_sessions('sensitive body')] == [sid]
    assert [r['id'] for r in db.search_sessions('sensitive title')] == [sid]
    assert [r['id'] for r in db.global_search('sensitive title') if r['type'] == 'chat'] == [sid]
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(path, security.master_key())) as raw:
        assert raw.execute('SELECT typeof(title),typeof(category) FROM sessions').fetchall() == [('blob','blob')]
        assert raw.execute('SELECT DISTINCT typeof(content) FROM messages').fetchall() == [('blob',)]
    for value in (b'sensitive title', b'sensitive category', b'sensitive body', b'legacy unsourced'):
        assert value not in path.read_bytes()
    assert ChatDB(path, memory_security=security).get_session(sid)['title'] == 'sensitive title'


def test_new_protected_chat_requires_matching_key(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db = ChatDB(path, memory_security=security)
    sid = db.create_session('hammer')
    db.rename_session_from_first_message(sid, 'protected title')
    db.update_session(sid, category='private category', pinned=True)
    db.add_message('user', 'protected message', 'hammer', sid)
    assert db.get_session(sid)['title'] == 'protected title'
    assert db.get_session(sid)['category'] == 'private category'
    assert db.get_session(sid)['pinned'] == 1
    with pytest.raises(SecurityError):
        ChatDB(path)
    wrong = SecurityManager(tmp_path / 'wrong')
    wrong.setup('another password')
    with pytest.raises(SecurityError):
        ChatDB(path, memory_security=wrong)
    assert db.recent_messages('hammer')[0]['content'] == 'protected message'


def test_message_and_title_ciphertexts_are_bound_to_identity(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db = ChatDB(path, memory_security=security)
    first = db.create_session('hammer', 'first title')
    second = db.create_session('hammer', 'second title')
    db.add_message('user', 'first body', 'hammer', first)
    db.add_message('user', 'second body', 'hammer', second)
    with db._lock, db._connect() as raw:
        title = raw.execute('SELECT title FROM sessions WHERE id=?', (first,)).fetchone()[0]
        raw.execute('UPDATE sessions SET title=? WHERE id=?', (title,second))
        blob = raw.execute('SELECT content FROM messages WHERE session_id=?', (first,)).fetchone()[0]
        raw.execute('UPDATE messages SET content=? WHERE session_id=?', (blob,second))
        raw.execute("UPDATE messages SET role='assistant' WHERE session_id=?", (first,))
    assert db.get_session(second) is None
    assert db.recent_messages('hammer') == []
    assert db.search_sessions('second title') == []


def test_protected_chat_backup_round_trip(tmp_path, monkeypatch):
    from yaa_lite.backup import crypto_backup
    source = tmp_path / 'source'
    source.mkdir()
    security = SecurityManager(source)
    recovery = security.setup('synthetic password')
    db = ChatDB(source / 'assistant.sqlite3', memory_security=security)
    sid = db.create_session('hammer', 'protected chat')
    db.add_message('user', 'encrypted transcript', 'hammer', sid)
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: source)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: source)
    backup = crypto_backup.create_backup_with_security(tmp_path / 'profile.yaa-backup', security)
    destination = tmp_path / 'destination'
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: destination)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: destination)
    crypto_backup.restore_backup_with_secret(backup, recovery, use_recovery=True)
    restored_security = SecurityManager(destination)
    restored_security.unlock_with_recovery(recovery)
    restored = ChatDB(destination / 'assistant.sqlite3', memory_security=restored_security)
    assert restored.get_session(sid)['title'] == 'protected chat'
    assert restored.recent_messages('hammer')[0]['content'] == 'encrypted transcript'


def test_activity_and_task_event_details_are_migrated_and_encrypted(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    legacy = ChatDB(path)
    legacy.add_activity('old', 'old private log detail')
    legacy.add_task_event(None, 'old', 'old private task detail')
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db = ChatDB(path, memory_security=security)
    db.add_activity('new', 'new private log detail')
    db.add_task_event(None, 'new', 'new private task detail')
    assert [r['detail'] for r in db.recent_activity()] == ['new private log detail', 'old private log detail']
    with pytest.raises(SecurityError):
        ChatDB(path)
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(path, security.master_key())) as raw:
        for table in ('activity', 'task_events'):
            assert raw.execute(f'SELECT typeof(detail) FROM {table}').fetchall() == [('blob',), ('blob',)]
    assert b'private log detail' not in path.read_bytes()
    assert b'private task detail' not in path.read_bytes()


def test_attaching_security_migrates_open_profile_and_rejects_wrong_key(tmp_path):
    db = ChatDB(tmp_path / 'assistant.sqlite3')
    sid = db.create_session('hammer', 'legacy title')
    db.add_message('user', 'legacy message', 'hammer', sid)
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db.attach_security(security)
    assert db.get_session(sid)['title'] == 'legacy title'
    assert db.recent_messages('hammer')[0]['content'] == 'legacy message'
    wrong = SecurityManager(tmp_path / 'wrong')
    wrong.setup('another password')
    with pytest.raises(SecurityError, match='does not match'):
        db.attach_security(wrong)
    assert db.recent_messages('hammer')[0]['content'] == 'legacy message'
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(db.path, security.master_key())) as raw:
        assert raw.execute('SELECT typeof(content) FROM messages').fetchone()[0] == 'blob'


def test_migration_failure_rolls_back_sensitive_fields_and_key_marker(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    db = ChatDB(path)
    sid = db.create_session('hammer', 'legacy title')
    db.add_message('user', 'legacy message', 'hammer', sid)
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute('UPDATE messages SET content=?', (b'invalid legacy blob',))
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    with pytest.raises(SecurityError, match='Unrecognized legacy message content'):
        db.attach_security(security)
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute('SELECT title FROM sessions').fetchone()[0] == 'legacy title'
        assert raw.execute('SELECT count(*) FROM owner_note_security').fetchone()[0] == 0
    assert db.get_session(sid)['title'] == 'legacy title'
    with pytest.raises(sqlite3.OperationalError, match='readonly'):
        db.add_message('user', 'must not persist in plaintext', 'hammer', sid)
