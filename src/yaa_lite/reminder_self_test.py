"""Standalone packaged reminder check. Run before starting the application."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from secrets import token_urlsafe
from tempfile import TemporaryDirectory
from threading import RLock

from .backup import crypto_backup
from .security.manager import SecurityManager
from .storage.db import ChatDB
from .storage.encrypted_sqlite import is_encrypted_database
from .storage.reminders import Reminders


_backup_lock = RLock()


@contextmanager
def _backup_profile(profile):
    """Limit the backup module's directory overrides to one isolated operation."""
    with _backup_lock:
        previous = crypto_backup.data_dir, crypto_backup.config_dir
        try:
            crypto_backup.data_dir = lambda: profile / 'data'
            crypto_backup.config_dir = lambda: profile / 'config'
            yield
        finally:
            crypto_backup.data_dir, crypto_backup.config_dir = previous


def run() -> None:
    password = token_urlsafe(32)
    first = datetime(2030, 1, 1, tzinfo=timezone.utc)
    due = int(first.timestamp())
    with TemporaryDirectory(prefix='yaa-reminders-') as directory:
        root = Path(directory)
        source, target = root / 'source', root / 'restored'
        sample = root / 'sample.txt'
        sample.write_text('synthetic', encoding='utf-8')
        security = SecurityManager(source / 'config')
        security.setup(password)
        with closing(ChatDB(source / 'data/assistant.sqlite3', memory_security=security)) as db:
            store = Reminders(db, lambda: due - 60)
            ordinary = store.create('ordinary', first)
            watch = store.create('watch', first, mode='file', confirmed=True, file=sample,
                                 period=86400, budget=3)
            if Reminders(db, first.timestamp).poll() != 1:
                raise RuntimeError('Expected a pending reminder before backup')
            with _backup_profile(source):
                archive = crypto_backup.create_backup_with_security(root / 'test.yaa-backup', security)

        with _backup_profile(target):
            crypto_backup.restore_backup_with_secret(archive, password)

        database = target / 'data/assistant.sqlite3'
        for _ in range(2):  # Check both initial restoration and a fresh unlock after closing.
            if not is_encrypted_database(database):
                raise RuntimeError('Restored reminder database is not encrypted')
            restored = SecurityManager(target / 'config')
            restored.unlock_with_password(password)
            with closing(ChatDB(database, memory_security=restored)) as db:
                store = Reminders(db, first.timestamp)
                rows = {row['id']: row for row in store.poll(details=True)}
                if (set(rows) != {ordinary, watch} or rows[ordinary]['pending'] != due
                        or rows[ordinary]['mode'] != 'reminder' or store.poll() != 1):
                    raise RuntimeError('Pending reminder lost during restore')
                row = rows[watch]
                if (row['mode'] != 'file' or not row['paused'] or row['path'] is not None
                        or row['pending'] is not None or store.pause(watch, False)):
                    raise RuntimeError('File access survived reminder restore')
