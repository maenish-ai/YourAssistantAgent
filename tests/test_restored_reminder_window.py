from contextlib import closing
from datetime import datetime, timezone
import tkinter as tk
from tkinter import ttk

import pytest

from yaa_lite.backup import crypto_backup
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.db import ChatDB
from yaa_lite.storage.reminders import Reminders
from yaa_lite.ui.reminders import ReminderWindow


def test_restored_window_requires_new_file_selection(tmp_path, monkeypatch):
    profile = tmp_path / 'source'
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: profile / 'config')
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: profile / 'data')
    password = 'synthetic reminder password'
    security = SecurityManager(profile / 'config')
    security.setup(password)
    path = tmp_path / 'private-file.txt'
    path.write_text('sensitive-query')
    first = datetime(2030, 1, 1, tzinfo=timezone.utc)
    with closing(ChatDB(profile / 'data/assistant.sqlite3', memory_security=security)) as db:
        source = Reminders(db, lambda: first.timestamp() - 60)
        source.create('ordinary', first)
        options = dict(file=path, confirmed=True, period=86400, budget=3)
        source.create('watch', first, mode='file', **options)
        source.create('search', first, mode='search', phrase='sensitive-query', **options)
        archive = crypto_backup.create_backup_with_security(tmp_path / 'profile.yaa-backup', security)

    def forbidden(*args, **kwargs):
        pytest.fail('Restored schedule attempted file access')

    monkeypatch.setattr('yaa_lite.storage.file_watch.snapshot', forbidden)
    monkeypatch.setattr('yaa_lite.storage.scheduled_search.sample', forbidden)
    profile = tmp_path / 'target'
    crypto_backup.restore_backup_with_secret(archive, password)
    restored = SecurityManager(profile / 'config')
    restored.unlock_with_password(password)
    with closing(ChatDB(profile / 'data/assistant.sqlite3', memory_security=restored)) as db:
        store = Reminders(db, first.timestamp)
        try:
            root = tk.Tk()
        except tk.TclError:
            pytest.skip('Tk display unavailable')
        try:
            root.t = lambda ar, en: en
            window = ReminderWindow(root, store, lambda: None)
            root.update_idletasks()
            buttons = {button.cget('text'): button for frame in window.winfo_children()
                       for button in frame.winfo_children() if isinstance(button, ttk.Button)}

            def select(label):
                index, = [i for i, row in enumerate(window.rows) if row['body'] == label]
                window.listing.selection_clear(0, 'end')
                window.listing.selection_set(index)
                return window.listing.get(index)

            for label in ('watch', 'search'):
                assert select(label).startswith('Paused')
                buttons['Resume'].invoke()
                text = window.info.cget('text')
                assert 'File access was not transferred' in text
                assert path.name not in text and 'sensitive-query' not in text
                buttons['Refresh'].invoke()
                assert select(label).startswith('Paused')
            assert select('ordinary').startswith('Due')
            assert store.poll() == 1
            buttons['Acknowledge'].invoke()
            assert store.poll() == 0
            assert select('ordinary').startswith('Done')
            # Simulate locking the profile without first closing its windows.
            monkeypatch.setattr(restored, '_master_key', None)
            assert not restored.unlocked
            window.monitor()
            assert not window.winfo_exists()
        finally:
            root.destroy()


def test_live_restore_invalidates_old_actions_and_sidebar_reopens(tmp_path, monkeypatch):
    from datetime import timedelta
    from yaa_lite.security.manager import SecurityError
    from yaa_lite.ui.reminders import install_reminders

    profile = tmp_path / 'live'
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: profile)
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: profile)
    security = SecurityManager(profile)
    recovery = security.setup('test live restore password')
    with closing(ChatDB(profile / 'assistant.sqlite3', memory_security=security)) as db:
        try:
            root = tk.Tk()
        except tk.TclError:
            pytest.skip('Tk display unavailable')
        try:
            root.t = lambda ar, en: en
            root.db = db
            original = Reminders(db)
            first = datetime.now(timezone.utc) + timedelta(days=1)
            token = original.create('before', first)
            archive = crypto_backup.create_backup_with_security(tmp_path / 'live.yaa-backup', security)
            original.create('after', first)
            button = install_reminders(root, root)
            button.invoke()
            window, = [w for w in root.winfo_children() if isinstance(w, ReminderWindow)]
            assert len(window.rows) == 2
            crypto_backup.restore_backup_with_secret(archive, recovery, use_recovery=True)
            assert not original.active() and not window.store.active()
            with pytest.raises(SecurityError):
                original.delete(token)
            with pytest.raises(SecurityError):
                window.store.create('stale confirmation', first)
            window.monitor()
            assert not window.winfo_exists()
            button.invoke()
            fresh, = [w for w in root.winfo_children() if isinstance(w, ReminderWindow)]
            assert fresh.store.active()
            assert [row['body'] for row in fresh.rows] == ['before']
            assert fresh.store.delete(token)
        finally:
            root.destroy()
