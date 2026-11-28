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
