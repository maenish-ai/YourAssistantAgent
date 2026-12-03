import sqlite3
from contextlib import closing

import pytest

from yaa_lite.agent.legacy_smart import SmartPlan
from yaa_lite.security.manager import SecurityError, SecurityManager
from yaa_lite.storage.db import ChatDB


def _plan(name='synthetic schedule'):
    return SmartPlan(name=name, command_text='synthetic private instruction',
                     source_page_url='https://example.invalid/private-source',
                     weekdays=[1, 3], run_once_at='2025-01-01T12:00:00',
                     group_keyword='synthetic private group',
                     post_urls=['https://example.invalid/private-post'],
                     selected_groups=[{'id': 7, 'name': 'synthetic selected group'}],
                     approval_snapshot=True)


def test_rule_migration_and_key_gating(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    legacy = ChatDB(path)
    rid = legacy.add_rule(_plan())
    expected = legacy.get_rule(rid)
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db = ChatDB(path, memory_security=security)
    assert db.get_rule(rid) == expected
    assert db.list_rules() == [expected]
    assert db.due_rules('2025-01-02T00:00:00') == [expected]
    assert [row['id'] for row in db.global_search('private instruction') if row['type'] == 'task'] == [rid]
    from yaa_lite.storage.encrypted_sqlite import open_database_snapshot
    with closing(open_database_snapshot(path, security.master_key())) as raw:
        fields = ','.join(f'typeof({field})' for field in db._RULE_CONTENT_FIELDS)
        assert raw.execute(f'SELECT {fields} FROM smart_rules').fetchone() == ('blob',) * 7
        raw.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
    assert b'synthetic private instruction' not in path.read_bytes()
    assert b'private-source' not in path.read_bytes()
    with pytest.raises(SecurityError):
        ChatDB(path)
    wrong = SecurityManager(tmp_path / 'wrong')
    wrong.setup('different password')
    with pytest.raises(SecurityError):
        ChatDB(path, memory_security=wrong)
    reopened = ChatDB(path, memory_security=security)
    second = reopened.add_rule(_plan('second schedule'))
    assert reopened.get_rule(second)['name'] == 'second schedule'
    reopened.advance_rule(second)
    assert reopened.get_rule(second)['enabled'] == 0
    assert [row['id'] for row in reopened.due_rules('2025-01-02T00:00:00')] == [rid]


def test_corrupt_rule_is_never_returned_as_due(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db = ChatDB(path, memory_security=security)
    first = db.add_rule(_plan('first schedule'))
    second = db.add_rule(_plan('second schedule'))
    with db._lock, db._connect() as raw:
        blob = raw.execute('SELECT command_text FROM smart_rules WHERE id=?', (first,)).fetchone()[0]
        raw.execute('UPDATE smart_rules SET command_text=? WHERE id=?', (blob, second))
        raw.execute('UPDATE smart_rules SET selected_groups=? WHERE id=?', (blob, first))
    assert db.list_rules() == []
    assert db.due_rules('2025-01-02T00:00:00') == []
    assert db.get_rule(first) is None


def test_rule_migration_failure_rolls_back(tmp_path):
    path = tmp_path / 'assistant.sqlite3'
    db = ChatDB(path)
    rid = db.add_rule(_plan())
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute('UPDATE smart_rules SET command_text=? WHERE id=?', (b'bad legacy content', rid))
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    with pytest.raises(SecurityError, match='Unrecognized legacy rule content'):
        db.attach_security(security)
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute('SELECT count(*) FROM owner_note_security').fetchone()[0] == 0
        assert raw.execute('SELECT name FROM smart_rules').fetchone()[0] == 'synthetic schedule'


def test_encrypted_rule_survives_portable_backup(tmp_path, monkeypatch):
    from yaa_lite.backup import crypto_backup
    source = tmp_path / 'source'
    source.mkdir()
    security = SecurityManager(source)
    recovery = security.setup('synthetic password')
    db = ChatDB(source / 'assistant.sqlite3', memory_security=security)
    rid = db.add_rule(_plan())
    expected = db.get_rule(rid)
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: source)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: source)
    backup = crypto_backup.create_backup_with_security(tmp_path / 'profile.yaa-backup', security)
    target = tmp_path / 'target'
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: target)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: target)
    crypto_backup.restore_backup_with_secret(backup, recovery, use_recovery=True)
    restored = SecurityManager(target)
    restored.unlock_with_recovery(recovery)
    assert ChatDB(target / 'assistant.sqlite3', memory_security=restored).get_rule(rid) == expected
