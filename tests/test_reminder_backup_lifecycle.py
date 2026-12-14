"""Portable encrypted backups must preserve scheduler progress across profile restarts."""
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from yaa_lite.backup import crypto_backup
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.db import ChatDB
from yaa_lite.storage.reminders import Reminders


FIRST = datetime(2030, 1, 1, 12, tzinfo=timezone(timedelta(hours=3)))
START = int(FIRST.timestamp())
DAY = 86400
PASSWORD = 'synthetic reminder password'
LABEL = 'private recurring reminder'


@pytest.fixture
def portable(tmp_path, monkeypatch):
    source = tmp_path / 'source'
    source.mkdir()
    security = SecurityManager(source)
    recovery = security.setup(PASSWORD)
    now = [START - 60]
    with closing(ChatDB(source / 'assistant.sqlite3', memory_security=security)) as db:
        store = Reminders(db, lambda: now[0])
        due = store.create(LABEL, FIRST, period=DAY, budget=8)
        read = store.create('already acknowledged', FIRST, period=DAY, budget=8)
        paused = store.create('on hold', FIRST, period=DAY, budget=8)
        now[0] = START + 2 * DAY
        assert store.poll() == 3
        assert store.acknowledge(read, now[0])
        assert store.pause(paused, True)
        monkeypatch.setattr(crypto_backup, 'data_dir', lambda: source)
        monkeypatch.setattr(crypto_backup, 'config_dir', lambda: source)
        archive = crypto_backup.create_backup_with_security(tmp_path / 'profile.yaa-backup', security)
    assert LABEL.encode() not in archive.read_bytes()
    target = tmp_path / 'restored'
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: target)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: target)
    crypto_backup.restore_backup_with_secret(archive, recovery, use_recovery=True)
    path = target / 'assistant.sqlite3'
    assert LABEL.encode() not in path.read_bytes()

    @contextmanager
    def reopen(day):
        restored = SecurityManager(target)
        restored.unlock_with_password(PASSWORD)
        with closing(ChatDB(path, memory_security=restored)) as db:
            yield Reminders(db, lambda: START + day * DAY)

    return reopen, due, read, paused


def test_restore_and_reopen_preserve_unread_and_skip_paused_slots(portable):
    reopen, due, read, paused = portable
    with reopen(2) as store:
        rows = {row['id']: row for row in store.poll(details=True)}
        assert set(rows) == {due, read, paused}
        assert rows[due]['body'] == LABEL and rows[due]['offset_minutes'] == 180
        assert rows[due]['pending'] == START + 2 * DAY
        assert rows[read]['pending'] is None
        assert rows[paused]['paused'] and rows[paused]['pending'] is None
        assert all(r['coalesced'] == 2 and r['consumed'] == 3 for r in rows.values())
        assert store.poll() == 1
        assert store.acknowledge(due, START + 2 * DAY)
    with reopen(2) as store:
        assert store.poll() == 0
    with reopen(5) as store:
        assert store.poll() == 2
        assert not store.acknowledge(due, START + 2 * DAY)
        assert store.pause(paused, False)
        rows = {row['id']: row for row in store.poll(details=True)}
        assert rows[paused]['pending'] is None and rows[paused]['coalesced'] == 2
        for token in (due, read):
            assert rows[token]['pending'] == START + 5 * DAY
            assert rows[token]['coalesced'] == 4
        assert all(r['consumed'] == 6 for r in rows.values())
    with reopen(6) as store:
        assert store.poll() == 3
        rows = {row['id']: row for row in store.poll(details=True)}
        assert rows[paused]['pending'] == START + 6 * DAY
        assert rows[paused]['coalesced'] == 2


def test_restore_at_expiry_cannot_replay_after_clock_rollback(portable):
    reopen, due, read, paused = portable
    for day in (8, 4):
        with reopen(day) as store:
            assert store.poll() == 0
            rows = {row['id']: row for row in store.poll(details=True)}
            assert set(rows) == {due, read, paused}
            assert all(r['expires'] == START + 8 * DAY and r['pending'] is None for r in rows.values())
            assert all(r['coalesced'] == 2 and r['consumed'] == r['budget'] == 8 for r in rows.values())
            assert not store.acknowledge(due, START + 2 * DAY)
