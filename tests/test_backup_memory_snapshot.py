import io
import sqlite3
import zipfile
from contextlib import closing

from yaa_lite.backup import crypto_backup
from yaa_lite.storage.db import ChatDB


def test_encrypted_backup_snapshots_wal_and_excludes_invalid_memory(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    config = tmp_path / "config"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: config)
    database = data / "assistant.sqlite3"
    db = ChatDB(database)
    public = db.create_session("hammer")
    private = db.create_session("hammer")
    db.update_session(private, is_private=True)
    with closing(sqlite3.connect(database)) as live:
        live.execute("PRAGMA wal_autocheckpoint=0")
        live.execute(
            "INSERT INTO memory_items(kind,content,source_session_id) VALUES('owner_note',?,?)",
            ("deleted from wal example", public),
        )
        live.commit()
        live.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        live.execute("DELETE FROM memory_items")
        live.executemany(
            "INSERT INTO memory_items(kind,content,source_session_id) VALUES('owner_note',?,?)",
            [("current public example", public), ("legacy private example", private),
             ("legacy orphan example", private + 1), ("standing unsourced example", None)],
        )
        live.commit()
        assert b"deleted from wal example" in database.read_bytes()

        backup = crypto_backup.create_backup_with_key(tmp_path / "snapshot.yaa-backup", b"K" * 32)
        with zipfile.ZipFile(io.BytesIO(crypto_backup._decrypt_plain(backup, b"K" * 32))) as archive:
            assert not any(name.endswith(("-wal", "-shm")) for name in archive.namelist())
            contents = archive.read("data/assistant.sqlite3")

        assert live.execute("SELECT COUNT(*) FROM memory_items").fetchone()[0] == 4
        assert b"legacy private example" not in contents
        assert b"legacy orphan example" not in contents
        assert b"deleted from wal example" not in contents
        restored = tmp_path / "restored.sqlite3"
        restored.write_bytes(contents)
        with closing(sqlite3.connect(restored)) as connection:
            assert [row[0] for row in connection.execute("SELECT content FROM memory_items ORDER BY id")] == [
                "current public example", "standing unsourced example",
            ]


def test_restore_streams_to_destinations_after_preflight(tmp_path, monkeypatch):
    import tempfile

    data, config = tmp_path / "data", tmp_path / "config"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: config)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data/assistant.sqlite3", b"synthetic database")
        output.writestr("config/settings.json", b'{"synthetic":true}')

    def reject_temporary_directory(*args, **kwargs):
        raise AssertionError("restore must not extract a second plaintext copy")

    monkeypatch.setattr(tempfile, "TemporaryDirectory", reject_temporary_directory)
    crypto_backup._restore_plain(archive.getvalue())
    assert (data / "assistant.sqlite3").read_bytes() == b"synthetic database"
    assert (config / "settings.json").read_bytes() == b'{"synthetic":true}'


def test_restore_checks_archive_crc_before_changing_existing_files(tmp_path, monkeypatch):
    import pytest

    data, config = tmp_path / "data", tmp_path / "config"
    data.mkdir()
    original = data / "assistant.sqlite3"
    original.write_bytes(b"existing")
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: config)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data/assistant.sqlite3", b"new database")
        output.writestr("config/settings.json", b"CONFIGURATION-CHECK")
    corrupt = archive.getvalue().replace(b"CONFIGURATION-CHECK", b"CONFIGURATION-BROKE")
    with pytest.raises(ValueError, match="Damaged file"):
        crypto_backup._restore_plain(corrupt)
    assert original.read_bytes() == b"existing"
    assert not config.exists()


def test_restore_rejects_file_and_directory_path_conflict_before_writing(tmp_path, monkeypatch):
    import pytest

    data = tmp_path / "data"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: tmp_path / "config")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data/settings", b"file")
        output.writestr("data/settings/profile.json", b"child")
    with pytest.raises(ValueError, match="Conflicting paths"):
        crypto_backup._restore_plain(archive.getvalue())
    assert not data.exists()
