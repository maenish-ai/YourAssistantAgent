from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from yaa_lite.security.manager import SecurityManager, SecurityError
from yaa_lite.storage.db import ChatDB
from yaa_lite.storage.reminders import Reminders

FIRST = datetime(2030, 1, 1, 12, tzinfo=timezone(timedelta(hours=3)))
START = int(FIRST.timestamp())
DAY = 86400


@pytest.fixture
def schedule(tmp_path):
    security = SecurityManager(tmp_path / 'keys')
    security.setup('synthetic password')
    db = ChatDB(tmp_path / 'notes.db', memory_security=security)
    now = [START - 60]
    yield Reminders(db, lambda: now[0]), now
    db.close()


def test_encrypted_restart_coalesces_and_ack_survives(schedule):
    store, now = schedule
    token = store.create('synthetic private reminder', FIRST, period=DAY, budget=5)
    assert store.poll() == 0
    path, security = store.db.path, store.security
    store.db.close()
    assert b'synthetic private reminder' not in path.read_bytes()
    with pytest.raises(SecurityError):
        store.poll()
    now[0] = START + 2*DAY + 60
    db = ChatDB(path, memory_security=security)
    try:
        resumed = Reminders(db, store.clock)
        assert resumed.poll() == resumed.poll() == 1
        row, = resumed.poll(details=True)
        assert row['consumed'] == 3 and row['pending'] == START + 2*DAY
        assert row['offset_minutes'] == 180
        assert resumed.acknowledge(token, row['pending'])
        assert not resumed.acknowledge(token, row['pending'])
    finally:
        db.close()
    db = ChatDB(path, memory_security=security)
    try:
        assert Reminders(db, store.clock).poll() == 0
    finally:
        db.close()


def test_concurrent_poll_and_stale_ack(schedule):
    store, now = schedule
    token = store.create('daily', FIRST, period=DAY, budget=2)
    now[0] = START
    with ThreadPoolExecutor(max_workers=4) as workers:
        assert list(workers.map(lambda _: store.poll(), range(6))) == [1]*6
    now[0] += DAY
    assert store.poll() == 1
    assert not store.acknowledge(token, START)
    assert store.acknowledge(token, START + DAY)
    now[0] -= DAY
    assert store.poll() == 0


def test_pause_resume_skips_paused_slots_and_delete(schedule):
    store, now = schedule
    token = store.create('weekly', FIRST, period=DAY*7, budget=4)
    assert store.pause(token, True)
    now[0] = START + 8*DAY
    assert store.poll() == 0 and store.pause(token, False)
    assert store.poll() == 0
    now[0] = START + 14*DAY
    assert store.poll() == 1
    assert store.delete(token) and store.poll(details=True) == []


def test_silent_pending_and_expiry(schedule):
    store, now = schedule
    store.create('silent', FIRST, badge=False)
    now[0] = START
    assert store.poll() == 0
    assert store.poll(details=True)[0]['pending'] == START
    now[0] += DAY
    assert store.poll(details=True)[0]['pending'] is None


@pytest.mark.parametrize('options', [dict(budget=2), dict(period=60), dict(budget=True),
                                     dict(grace_hours=0), dict(badge=1)])
def test_invalid_options(schedule, options):
    store, _ = schedule
    with pytest.raises(ValueError):
        store.create('example', FIRST, **options)


def test_plain_database_and_naive_time_fail_closed(tmp_path, schedule):
    db = ChatDB(tmp_path / 'plain.db')
    try:
        with pytest.raises(SecurityError):
            Reminders(db).poll()
    finally:
        db.close()
    store, _ = schedule
    with pytest.raises(ValueError):
        store.create('example', FIRST.replace(tzinfo=None))


def test_reminder_window(schedule):
    import tkinter as tk
    from yaa_lite.ui.reminders import ReminderWindow

    store, now = schedule
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk unavailable')
    root.t = lambda ar, en: en
    try:
        window = ReminderWindow(root, store, lambda: None)
        window.body.insert(0, 'test reminder')
        window.start.delete(0, 'end')
        window.start.insert(0, FIRST.isoformat())
        window.act('add')
        assert 'Next' in window.listing.get(0)
        now[0] = START
        window.act('refresh')
        assert 'Due' in window.listing.get(0)
        window.listing.selection_set(0)
        window.act('read')
        assert 'Done' in window.listing.get(0)
    finally:
        root.destroy()


def test_missed_expired_occurrence_stays_expired_after_clock_rollback(schedule):
    store, now = schedule
    store.create('missed', FIRST)
    now[0] = START + DAY
    assert store.poll() == 0
    now[0] = START
    assert store.poll() == 0


def test_old_reminder_controller_invalid_after_new_unlock(schedule):
    store, now = schedule
    store.create('private', FIRST)
    now[0] = START
    store.security.unlock_with_password('synthetic password')
    with pytest.raises(SecurityError):
        store.poll(details=True)
