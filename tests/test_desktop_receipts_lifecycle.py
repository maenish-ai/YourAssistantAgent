from contextlib import closing

import pytest

from yaa_lite.remote.desktop_receipts import DesktopTextReceipts
from yaa_lite.security.manager import SecurityError
from yaa_lite.storage import encrypted_sqlite


TOKEN = 'A' * 43


def test_retry_after_initial_persist_failure_while_error_is_retained(tmp_path, monkeypatch):
    path = tmp_path / 'desktop-receipts.sqlite3'

    def fail_write(*args):
        raise OSError('interrupted write')

    with monkeypatch.context() as patch:
        patch.setattr(encrypted_sqlite, '_atomic_write', fail_write)
        with pytest.raises(SecurityError, match='persist') as failure:
            DesktopTextReceipts(path, TOKEN)

    # A logged traceback may keep the failed constructor alive throughout the retry.
    assert failure.value.__traceback__ is not None
    with closing(DesktopTextReceipts(path, TOKEN)) as retried:
        assert retried.reserve('first', 'fingerprint') == 'new'
    with closing(DesktopTextReceipts(path, TOKEN)) as reopened:
        assert reopened.reserve('first', 'fingerprint') == 'duplicate'


def test_failed_legacy_migration_releases_only_failed_open(tmp_path):
    path = tmp_path / 'desktop-receipts.sqlite3'
    with closing(DesktopTextReceipts(path, TOKEN)) as active:
        assert active.reserve('existing', 'fingerprint') == 'new'
        store = active._store
        path.write_bytes(b'invalid legacy database')
        with pytest.raises(SecurityError, match='migrate') as failure:
            DesktopTextReceipts(path, TOKEN)
        assert path.read_bytes() == b'invalid legacy database'
        assert active.reserve('existing', 'fingerprint') == 'duplicate'
        active.finish('existing', 'verified')

    assert failure.value.__traceback__ is not None
    assert store.connection is None and store._process_lock is None
    path.rename(tmp_path / 'legacy-damaged.sqlite3')
    with closing(DesktopTextReceipts(path, TOKEN)) as reopened:
        assert reopened.lookup('existing') == {'state': 'verified'}
        assert reopened.reserve('existing', 'different') == 'conflict'
