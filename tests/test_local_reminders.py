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
        assert row['coalesced'] == 2
        assert resumed.acknowledge(token, row['pending'])
        assert not resumed.acknowledge(token, row['pending'])
    finally:
        db.close()
    db = ChatDB(path, memory_security=security)
    try:
        restored = Reminders(db, store.clock)
        assert restored.poll() == 0
        assert restored.poll(details=True)[0]['coalesced'] == 2
        now[0] = START + 4*DAY
        row, = restored.poll(details=True)
        assert (row['consumed'], row['coalesced'], row['pending']) == (5, 3, START + 4*DAY)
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


def test_concurrent_catchup_counts_each_missed_slot_once(schedule):
    store, now = schedule
    store.create('daily', FIRST, period=DAY, budget=8)
    now[0] = START + 4*DAY
    with ThreadPoolExecutor(max_workers=4) as workers:
        rows = list(workers.map(lambda _: store.poll(details=True)[0], range(8)))
    assert all((row['consumed'], row['coalesced'], row['pending']) == (5, 4, now[0]) for row in rows)
    now[0] += 4*DAY
    row, = store.poll(details=True)
    assert (row['consumed'], row['coalesced'], row['pending']) == (8, 4, None)


def test_pause_resume_skips_paused_slots_and_delete(schedule):
    store, now = schedule
    token = store.create('weekly', FIRST, period=DAY*7, budget=4)
    assert store.pause(token, True)
    now[0] = START + 8*DAY
    assert store.poll() == 0 and store.pause(token, False)
    assert store.poll() == 0
    now[0] = START + 14*DAY
    assert store.poll() == 1
    assert store.poll(details=True)[0]['coalesced'] == 0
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


@pytest.mark.parametrize('report', [False, True])
def test_reminder_window(schedule, report):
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
        if report:
            window.mode.current(1)
        window.body.insert(0, 'test reminder')
        window.start.delete(0, 'end')
        window.start.insert(0, FIRST.isoformat())
        window.act('add')
        assert 'Next' in window.listing.get(0)
        now[0] = START
        window.act('refresh')
        assert 'Due' in window.listing.get(0)
        window.listing.selection_set(0)
        window.describe()
        assert ('Enabled rules 0' in window.info.cget('text')) == report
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


def add_rule(store):
    from yaa_lite.agent.legacy_smart import SmartPlan
    return store.db.add_rule(SmartPlan(name='private rule', command_text='private command',
                                      source_page_url='https://example.invalid/private',
                                      run_once_at='2030-02-01T03:00:00'))


def test_report_snapshot_is_atomic_and_excludes_reports(schedule):
    store, now = schedule
    token = store.create('summary', FIRST, period=DAY, budget=4, mode='report')
    store.create('second', FIRST, mode='report')
    store.create('silent', FIRST, badge=False)
    rule = add_rule(store)
    now[0] = START + 60
    assert store.poll() == 2
    rows = [row for row in store.poll(details=True) if row['mode'] == 'report']
    assert len(rows) == 2
    for row in rows:
        assert row['due_reminders'] == row['enabled_rules'] == 1
        assert row['disabled_rules'] == 0 and 'private' not in str(row)
        assert row['sampled_at'] == now[0] and row['pending'] == START
    store.db.set_rule_enabled(rule, False)
    assert next(r for r in store.poll(details=True) if r['id'] == token)['enabled_rules'] == 1
    now[0] += 2*DAY
    row = next(r for r in store.poll(details=True) if r['id'] == token)
    assert row['pending'] == START + 2*DAY and row['sampled_at'] == now[0]
    assert (row['enabled_rules'], row['disabled_rules'], row['due_reminders']) == (0, 1, 0)
    assert not store.acknowledge(token, START)


def test_changes_survive_restart_skip_unchanged_and_delete(schedule):
    store, now = schedule
    token = store.create('alert', FIRST, period=DAY, budget=5, mode='changes')
    now[0] = START
    assert store.poll() == 0
    db = store.db
    db.close()
    reopened = ChatDB(db.path, memory_security=store.security)
    try:
        resumed = Reminders(reopened, store.clock)
        now[0] += DAY
        assert resumed.poll() == 0
        rule = add_rule(resumed)
        now[0] += DAY
        assert resumed.poll() == 1
        now[0] += DAY
        assert resumed.poll(details=True)[0]['pending'] == START + 2*DAY
        assert resumed.acknowledge(token, START + 2*DAY)
        reopened.set_rule_enabled(rule, False)
        now[0] += DAY
        assert resumed.poll() == 1
        assert resumed.delete(token)
        with reopened._connect() as con:
            assert not con.execute('SELECT * FROM local_schedule_reports').fetchall()
    finally:
        reopened.close()


def test_changes_reset_baseline_on_pause_and_clear_on_expiry(schedule):
    store, now = schedule
    token = store.create('changes', FIRST, period=DAY, budget=4, mode='changes')
    now[0] = START
    assert store.poll() == 0
    assert store.pause(token, True)
    add_rule(store)
    assert store.poll(details=True)[0]['sampled_at'] is None
    assert store.pause(token, False)
    now[0] += DAY
    assert store.poll() == 0
    assert store.poll(details=True)[0]['enabled_rules'] == 1
    now[0] += 3*DAY
    assert store.poll(details=True)[0]['enabled_rules'] is None


@pytest.mark.parametrize('mode', ['changes', 'external', None])
def test_invalid_report_modes(schedule, mode):
    store, _ = schedule
    with pytest.raises(ValueError):
        store.create('bad', FIRST, mode=mode)


def test_no_report_queries_without_opt_in(schedule, monkeypatch):
    store, now = schedule
    monkeypatch.setattr(store, '_counts', lambda _: pytest.fail('unexpected report access'))
    store.create('ordinary', FIRST)
    now[0] = START
    assert store.poll() == 1


def test_watch_file_change_loss_and_return(schedule, tmp_path):
    store, now = schedule
    path = tmp_path / 'ملف.txt'
    path.write_text('original')
    token = store.create('check', FIRST, period=DAY, budget=5, mode='file', file=path, confirmed=True)
    now[0] = START
    assert store.poll() == 0
    path.write_text('updated text')
    assert store.poll() == 0
    now[0] += DAY
    assert store.poll() == 1
    row, = store.poll(details=True)
    assert row['event'] == 'changed' and row['path'] == str(path)
    assert store.acknowledge(token, row['pending'])
    path.unlink()
    now[0] += DAY
    assert store.poll(details=True)[0]['event'] == 'unavailable'
    assert store.acknowledge(token, now[0])
    now[0] += DAY
    assert store.poll() == 0
    path.write_text('back')
    now[0] += DAY
    assert store.poll(details=True)[0]['event'] == 'restored'
    now[0] += DAY
    assert store.poll(details=True)[0]['path'] is None


@pytest.mark.parametrize('confirmed', [False, 1, None])
def test_no_file_probe_without_confirmation(schedule, tmp_path, monkeypatch, confirmed):
    store, _ = schedule
    monkeypatch.setattr('yaa_lite.storage.file_watch.snapshot', lambda _: pytest.fail('unexpected probe'))
    with pytest.raises(ValueError):
        store.create('test', FIRST, mode='file', file=tmp_path / 'x', confirmed=confirmed)


def test_no_follow_or_folder_watch(schedule, tmp_path):
    store, _ = schedule
    with pytest.raises(ValueError):
        store.create('test', FIRST, mode='file', file=tmp_path, confirmed=True)
    path = tmp_path / 'target'
    path.touch()
    link = tmp_path / 'alias'
    try:
        link.symlink_to(path)
    except OSError:
        pytest.skip('Link creation unavailable')
    with pytest.raises(ValueError):
        store.create('test', FIRST, mode='file', file=link, confirmed=True)
    assert store.poll(details=True) == []


def test_watch_pause_delete_and_restart(schedule, tmp_path, monkeypatch):
    store, now = schedule
    path = tmp_path / 'private-watch-name.txt'
    path.touch()
    token = store.create('check', FIRST, period=DAY, budget=4, mode='file', file=path, confirmed=True)
    db = store.db
    db.close()
    assert path.name.encode() not in db.path.read_bytes()
    db = ChatDB(db.path, memory_security=store.security)
    try:
        store = Reminders(db, store.clock)
        path.write_text('new')
        now[0] = START + DAY
        assert store.poll() == 1
        assert store.pause(token, True)
        monkeypatch.setattr('yaa_lite.storage.file_watch.snapshot', lambda _: pytest.fail('unexpected probe'))
        now[0] += DAY
        assert store.poll() == 0
        assert store.delete(token)
        now[0] += DAY
        assert store.poll(details=True) == []
        with db._connect() as con:
            assert not con.execute('SELECT * FROM local_file_watches').fetchall()
    finally:
        db.close()


@pytest.mark.parametrize('approve', [True, False])
def test_file_confirmation_in_window(schedule, tmp_path, monkeypatch, approve):
    import tkinter as tk
    from yaa_lite.ui.reminders import ReminderWindow

    store, now = schedule
    path = tmp_path / 'chosen.txt'
    path.touch()
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk unavailable')
    root.t = lambda ar, en: en
    prompts = []
    monkeypatch.setattr('tkinter.filedialog.askopenfilename', lambda **kwargs: str(path))
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda title, msg, **kw: prompts.append(msg) or approve)
    try:
        window = ReminderWindow(root, store, lambda: None)
        window.mode.current(3)
        window.body.insert(0, 'check file')
        window.start.delete(0, 'end')
        window.start.insert(0, FIRST.isoformat())
        window.act('add')
        assert len(prompts) == 1 and str(path) in prompts[0]
        if not approve:
            assert not store.poll(details=True)
            return
        path.write_text('test')
        now[0] = START
        window.act('refresh')
        window.listing.selection_set(0)
        window.describe()
        assert 'modification time changed' in window.info.cget('text')
    finally:
        root.destroy()


def test_search_after_restart_and_expiry(schedule, tmp_path):
    store, now = schedule
    path = tmp_path / 'source.md'
    path.write_text('سطر\nمعلومة سرية\n' + 'معلومة\n' * 12, encoding='utf-8')
    token = store.create('index', FIRST, mode='search', file=path, phrase='معلومة',
                         confirmed=True, period=DAY, budget=3)
    db = store.db
    db.close()
    assert 'معلومة'.encode() not in db.path.read_bytes()
    db = ChatDB(db.path, memory_security=store.security)
    try:
        resumed = Reminders(db, store.clock)
        now[0] = START + DAY + 10
        row, = resumed.poll(details=True)
        assert row['matched'] == 13 and 'سرية' not in str(row)
        assert row['line_numbers'] == ', '.join(map(str, range(2, 12)))
        assert row['checked_at'] == now[0] and row['pending'] == START + DAY
        assert resumed.acknowledge(token, row['pending'])
        path.write_text('none', encoding='utf-8')
        assert resumed.poll() == 0
        now[0] += DAY
        assert resumed.poll(details=True)[0]['matched'] == 0
        now[0] += DAY
        assert resumed.poll(details=True)[0]['phrase'] is None
    finally:
        db.close()


@pytest.mark.parametrize('case', ['replacement', 'large', 'binary', 'encoding', 'missing'])
def test_unsafe_search_result_is_not_zero(schedule, tmp_path, case):
    store, now = schedule
    path = tmp_path / 'file.txt'
    path.write_text('data')
    store.create('check', FIRST, mode='search', file=path, phrase='data', confirmed=True)
    if case == 'replacement':
        path.rename(tmp_path / 'old.txt')
        path.write_text('data')
    elif case == 'missing':
        path.unlink()
    else:
        path.write_bytes({'large': b'x'*262145, 'encoding': b'\xff', 'binary': b'\0'}[case])
    now[0] = START
    row, = store.poll(details=True)
    assert row['pending'] == START and row['matched'] is None and row['digest'] is None


def test_search_scope_and_pause(schedule, tmp_path, monkeypatch):
    store, now = schedule
    file = tmp_path / 'file.txt'
    file.write_text('text')
    with pytest.raises(ValueError):
        store.create('test', FIRST, file=file, mode='search', phrase='text')
    with pytest.raises(ValueError):
        store.create('test', FIRST, file=file, mode='file', phrase='text', confirmed=True)
    token = store.create('test', FIRST, file=file, mode='search', phrase='text', confirmed=True)
    assert store.pause(token, True)
    monkeypatch.setattr('yaa_lite.storage.scheduled_search.sample', lambda *a: pytest.fail('unexpected search'))
    now[0] = START
    assert store.poll() == 0
    assert store.delete(token) and store.poll(details=True) == []


def test_search_batch_limit_preserves_deferred_schedules(schedule, tmp_path):
    store, now = schedule
    path = tmp_path / 'data.csv'
    path.write_text('NAME,number')
    for number in range(5):
        store.create(str(number), FIRST, mode='search', file=path, confirmed=True, phrase='name',
                     period=DAY, budget=3)
    now[0] = START + 2*DAY
    rows = store.poll(details=True)
    assert sorted((r['consumed'], r['coalesced']) for r in rows) == [(0, 0)] + [(3, 2)] * 4
    assert store.poll() == 5
    assert all(r['coalesced'] == 2 for r in store.poll(details=True))
    assert all(r['matched'] == 1 for r in store.poll(details=True))


@pytest.mark.parametrize('approve', [True, False])
def test_search_review_window(schedule, tmp_path, monkeypatch, approve):
    import tkinter as tk
    from yaa_lite.ui.reminders import ReminderWindow

    store, now = schedule
    path = tmp_path / 'source.txt'
    path.write_text('one\nTwo private words')
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk unavailable')
    root.t = lambda ar, en: en
    prompts = []
    monkeypatch.setattr('tkinter.filedialog.askopenfilename', lambda **kw: str(path))
    monkeypatch.setattr('tkinter.simpledialog.askstring', lambda *a, **kw: 'two')
    monkeypatch.setattr('tkinter.messagebox.askyesno', lambda title, msg, **kw: prompts.append(msg) or approve)
    try:
        window = ReminderWindow(root, store, lambda: None)
        window.mode.current(4)
        window.body.insert(0, 'check')
        window.start.delete(0, 'end')
        window.start.insert(0, FIRST.isoformat())
        window.act('add')
        assert str(path) in prompts[0] and 'two' in prompts[0] and 'scheduled local reads' in prompts[0]
        if not approve:
            assert store.poll(details=True) == []
            return
        now[0] = START
        window.act('refresh')
        window.listing.selection_set(0)
        window.describe()
        info = window.info.cget('text')
        assert 'First line numbers 2' in info and 'private words' not in info
    finally:
        root.destroy()


@pytest.mark.parametrize('legacy', [False, True])
def test_portable_backup_never_transfers_file_access(schedule, tmp_path, monkeypatch, legacy):
    import io
    import zipfile
    from yaa_lite.backup import crypto_backup

    store, now = schedule
    path = tmp_path / 'private-source-name.txt'
    path.write_text('private-query-token')
    options = dict(file=path, confirmed=True, period=DAY, budget=3)
    search = store.create('search label', FIRST, mode='search', phrase='private-query-token', **options)
    watch = store.create('watch label', FIRST, mode='file', **options)
    ordinary = store.create('ordinary', FIRST)
    path.write_text('private-query-token and additional text')
    now[0] = START
    assert store.poll() == 3
    key = store.security.master_key()
    if legacy:
        with store.db._connect() as con:
            snapshot = con.serialize()
        assert b'private-query-token' in snapshot
    else:
        snapshot = crypto_backup._assistant_database_snapshot(store.db.path, key)
        assert b'private-query-token' not in snapshot
        assert b'private-source-name.txt' not in snapshot
    assert store.poll() == 3
    assert any(r['phrase'] == 'private-query-token' for r in store.poll(details=True))

    target = tmp_path / 'target'
    target.mkdir()
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: target)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: target)
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, 'w') as archive:
        archive.writestr('data/assistant.sqlite3', snapshot)
        archive.writestr('config/security.json', b'{}')
    crypto_backup._restore_plain(archive_bytes.getvalue(), key)
    monkeypatch.setattr('yaa_lite.storage.file_watch.snapshot', lambda _: pytest.fail('unexpected probe'))
    monkeypatch.setattr('yaa_lite.storage.scheduled_search.sample', lambda *a: pytest.fail('unexpected read'))
    restored_db = ChatDB(target / 'assistant.sqlite3', memory_security=store.security)
    try:
        restored = Reminders(restored_db, store.clock)
        rows = {row['id']: row for row in restored.poll(details=True)}
        assert rows[ordinary]['pending'] == START
        assert restored.poll() == 1
        for token in (search, watch):
            row = rows[token]
            assert row['paused'] and row['pending'] is None
            assert not row['path'] and not row['search_path'] and not row['phrase']
            assert not restored.pause(token, False)
        now[0] += DAY
        assert restored.poll() == 0
        assert restored.delete(search) and restored.delete(watch)
    finally:
        restored_db.close()


def test_upgrade_preserves_unread_without_guessing_skipped_history(schedule):
    store, now = schedule
    with store.db._connect() as con:
        con.execute("""CREATE TABLE local_reminders(
            id TEXT PRIMARY KEY, body TEXT NOT NULL, first_at INTEGER NOT NULL,
            offset_minutes INTEGER NOT NULL, period INTEGER NOT NULL,
            budget INTEGER NOT NULL, expires INTEGER NOT NULL,
            badge INTEGER NOT NULL, paused INTEGER DEFAULT 0,
            consumed INTEGER DEFAULT 0, pending INTEGER)""")
        con.execute("INSERT INTO local_reminders VALUES('old','Legacy',?,180,?,6,?,1,0,3,?)",
                    (START, DAY, START + 6 * DAY, START + 2 * DAY))
    now[0] = START + 2 * DAY
    row, = store.poll(details=True)
    assert row['pending'] == now[0] and row['coalesced'] == 0
    now[0] += 2 * DAY
    for _ in range(2):
        row, = store.poll(details=True)
        assert row['pending'] == now[0] and row['coalesced'] == 1
