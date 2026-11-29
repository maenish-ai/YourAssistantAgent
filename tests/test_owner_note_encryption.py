import sqlite3
from contextlib import closing

from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.db import ChatDB


def test_unlocked_app_migrates_owner_notes_and_preserves_search_correction_and_provenance(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    legacy = ChatDB(path)
    original_source = legacy.create_session("hammer")
    correction_source = legacy.create_session("hammer")
    old_text = "راجع ملف التقرير الأسبوعي"
    new_text = "راجع التقرير بعد الظهر"
    note_id, _ = legacy.remember_owner_note(old_text, original_source)
    preference = legacy.add_memory_item("preference", "public metadata", original_source)
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic passphrase", mode="every_launch")

    protected = ChatDB(path, memory_security=security)
    with closing(sqlite3.connect(path)) as raw:
        [(kind, content), (_, unchanged)] = raw.execute(
            "SELECT typeof(content),content FROM memory_items ORDER BY id"
        ).fetchall()
    assert kind == "blob"
    assert isinstance(content, bytes) and old_text.encode() not in content
    assert unchanged == "public metadata"
    assert protected.remember_owner_note(old_text, correction_source) == (note_id, False)

    reloaded_security = SecurityManager(security.root)
    locked = ChatDB(path, memory_security=reloaded_security)
    assert not locked.list_memory_items(kind="owner_note")
    assert locked.remember_owner_note("locked attempted write", original_source) == (None, False)
    assert locked.correct_owner_note(note_id, new_text, correction_source) == "blocked"

    reloaded_security.unlock_with_password("synthetic passphrase")
    assert locked.correct_owner_note(note_id, new_text, correction_source) == "updated"
    [note] = locked.list_memory_items(kind="owner_note")
    assert (note["id"], note["content"], note["source_session_id"]) == (note_id, new_text, correction_source)
    assert [hit["id"] for hit in locked.global_search("التقرير") if hit["type"] == "memory"] == [note_id]
    assert [item["id"] for item in locked.list_memory_items(kind="preference")] == [preference]


def test_protected_db_blocks_unkeyed_writes_and_rejects_wrong_key_and_swapped_ciphertext(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic passphrase")
    db = ChatDB(path, memory_security=security)
    session = db.create_session("hammer")
    first_id, created = db.remember_owner_note("fresh protected phrase", session)
    assert created
    second_id = db.add_memory_item("owner_note", "another protected phrase", session)
    assert second_id is not None

    unsecured = ChatDB(path)
    assert unsecured.remember_owner_note("different phrase", session) == (None, False)
    assert unsecured.add_memory_item("owner_note", "generic attempted plaintext", session) is None
    assert unsecured.correct_owner_note(first_id, "correction without key", session) == "blocked"
    unsecured.set_memory_enabled(first_id, False)
    unsecured.delete_memory_item(second_id)

    other_security = SecurityManager(tmp_path / "wrong-key")
    other_security.setup("different synthetic passphrase")
    wrong_key = ChatDB(path, memory_security=other_security)
    assert not wrong_key.list_memory_items(kind="owner_note")
    assert not [hit for hit in wrong_key.global_search("protected") if hit["type"] == "memory"]
    assert {row["id"] for row in db.list_memory_items(kind="owner_note")} == {first_id, second_id}

    with closing(sqlite3.connect(path)) as raw, raw:
        first_blob = raw.execute("SELECT content FROM memory_items WHERE id=?", (first_id,)).fetchone()[0]
        assert b"fresh protected phrase" not in first_blob
        raw.execute("UPDATE memory_items SET content=? WHERE id=?", (first_blob, second_id))
    [intact] = db.list_memory_items(kind="owner_note")
    assert intact["id"] == first_id
    assert db.correct_owner_note(first_id, "correction with damaged peer", session) == "blocked"
    assert db.remember_owner_note("write with damaged peer", session) == (None, False)


def test_legacy_unsourced_owner_note_still_migrates(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    legacy = ChatDB(path)
    note_id = legacy.add_memory_item("owner_note", "unsourced legacy note")
    assert note_id is not None
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic passphrase")
    protected = ChatDB(path, memory_security=security)
    [note] = protected.list_memory_items(kind="owner_note")
    assert (note["id"], note["content"], note["source_session_id"]) == (note_id, "unsourced legacy note", None)
    assert ChatDB(path).add_memory_item("owner_note", "new unsourced plaintext") is None
