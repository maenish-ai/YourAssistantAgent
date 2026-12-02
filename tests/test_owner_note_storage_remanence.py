import sqlite3
from contextlib import closing

import pytest

from yaa_lite.security.manager import SecurityError, SecurityManager
from yaa_lite.storage.db import ChatDB


def test_migration_clears_old_record_bytes_in_database_and_unpinned_wal(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    old_note = "legacy-private-observation-9341167"
    db = ChatDB(path)
    session = db.create_session("hammer")
    note_id, _ = db.remember_owner_note(old_note, session)

    db.close()
    with closing(sqlite3.connect(path)) as checkpoint_connection:
        checkpoint_connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        assert old_note.encode() in path.read_bytes()

    # Windows cannot replace or unlink SQLite files while an external handle
    # still owns them. Complete the checkpoint, close that handle, then migrate.
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    protected = ChatDB(path, memory_security=security)

    [note] = protected.list_memory_items(kind="owner_note")
    assert note["id"] == note_id and note["content"] == old_note
    assert old_note.encode() not in path.read_bytes()
    wal = path.with_name(path.name + "-wal")
    assert not wal.exists() or wal.stat().st_size == 0


def test_busy_reader_keeps_its_snapshot_and_does_not_break_note_migration(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    old_note = "plaintext-visible-to-old-reader"
    session = db.create_session("hammer")
    db.remember_owner_note(old_note, session)

    reader = sqlite3.connect(path)
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    try:
        reader.execute("BEGIN")
        assert reader.execute("SELECT content FROM memory_items").fetchone()[0] == old_note
        with pytest.raises(SecurityError, match="Close other database readers"):
            ChatDB(path, memory_security=security)
        # A live legacy reader keeps its original snapshot; migration refuses
        # to replace the file until that reader has released its transaction.
        assert reader.execute("SELECT content FROM memory_items").fetchone()[0] == old_note
        reader.rollback()
    finally:
        reader.close()
    protected = ChatDB(path, memory_security=security)
    assert protected.list_memory_items(kind="owner_note")[0]["content"] == old_note
    assert old_note.encode() not in path.read_bytes()
