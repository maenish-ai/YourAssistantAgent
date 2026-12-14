"""Portable backups must carry only the sanitized profile database."""
import io
import sqlite3
import zipfile
from contextlib import closing

import pytest

from yaa_lite.backup import crypto_backup
from yaa_lite.storage.encrypted_sqlite import encrypt_database_snapshot


@pytest.mark.parametrize('shared', [False, True])
def test_database_staging_excluded_from_backup_and_legacy_restore(tmp_path, monkeypatch, shared):
    data = tmp_path / 'data'
    config = data if shared else tmp_path / 'config'
    config.mkdir()
    (data / 'attachments').mkdir(parents=True)
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: data)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: config)
    key = b'k' * 32
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('CREATE TABLE local_searches(phrase TEXT)')
        db.execute("INSERT INTO local_searches VALUES('private-query-token')")
        db.commit()
        encrypted = encrypt_database_snapshot(key, db.serialize())
    (data / 'assistant.sqlite3').write_bytes(encrypted)
    staged = '.yaa-db-unused.tmp'
    alias = '.YAA-DB-Other.TmP'
    (data / staged).write_bytes(encrypted)
    (config / alias).write_bytes(encrypted)
    (data / 'attachments' / staged).write_bytes(b'user document')

    payload = crypto_backup._zip_payload(key=key)
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert archive.read('data/attachments/' + staged) == b'user document'
        assert b'private-query-token' not in archive.read('data/assistant.sqlite3')
        for name in archive.namelist():
            assert encrypted not in archive.read(name)
    assert (data / staged).read_bytes() == encrypted

    target = tmp_path / 'restored'
    settings = target if shared else tmp_path / 'restored-config'
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: target)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: settings)
    legacy = io.BytesIO(payload)
    with zipfile.ZipFile(legacy, 'a') as archive:
        archive.writestr('data/' + staged, encrypted)
        archive.writestr('config/' + alias, encrypted)
    crypto_backup._restore_plain(legacy.getvalue(), key)
    assert not (target / staged).exists()
    assert not (settings / alias).exists()
    assert (target / 'assistant.sqlite3').exists()
    assert (target / 'attachments' / staged).read_bytes() == b'user document'
