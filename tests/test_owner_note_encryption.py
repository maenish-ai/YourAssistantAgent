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
        [(kind, content), (other_type, encrypted_preference)] = raw.execute(
            "SELECT typeof(content),content FROM memory_items ORDER BY id"
        ).fetchall()
    assert kind == "blob"
    assert isinstance(content, bytes) and old_text.encode() not in content
    assert other_type == "blob"
    assert isinstance(encrypted_preference, bytes) and b"public metadata" not in encrypted_preference
    assert protected.list_memory_items(kind="preference")[0]["content"] == "public metadata"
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


def test_other_memory_is_encrypted_and_key_gated_across_restart(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic passphrase")
    db = ChatDB(path, memory_security=security)
    source = db.create_session("hammer")
    first = db.add_memory_item("desktop_failure", "synthetic failure evidence", source)
    second = db.add_memory_item("preference", "synthetic preference", None)
    assert first is not None and second is not None
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("SELECT DISTINCT typeof(content) FROM memory_items").fetchall() == [("blob",)]
    locked = ChatDB(path)
    assert locked.list_memory_items() == []
    assert not [r for r in locked.global_search("synthetic") if r["type"] == "memory"]
    assert locked.add_memory_item("preference", "blocked plaintext", source) is None
    locked.set_memory_enabled(first, False)
    locked.delete_memory_item(second)
    wrong = SecurityManager(tmp_path / "other-security")
    wrong.setup("another passphrase")
    assert ChatDB(path, memory_security=wrong).list_memory_items() == []
    reopened = ChatDB(path, memory_security=security)
    assert {r["id"] for r in reopened.list_memory_items()} == {first, second}
    assert {r["id"] for r in reopened.global_search("synthetic") if r["type"] == "memory"} == {first, second}
    reopened.update_session(source, is_private=True)
    assert [r["id"] for r in reopened.list_memory_items()] == [second]


def test_other_memory_migrates_existing_owner_note_protected_profile(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic passphrase")
    db = ChatDB(path, memory_security=security)
    source = db.create_session("hammer")
    with closing(sqlite3.connect(path)) as raw, raw:
        legacy_id = raw.execute(
            "INSERT INTO memory_items(kind,content,source_session_id) VALUES(?,?,?)",
            ("desktop_failure", "legacy episodic memory", source),
        ).lastrowid
    assert ChatDB(path).list_memory_items() == []
    migrated = ChatDB(path, memory_security=security)
    [row] = migrated.list_memory_items()
    assert (row["id"], row["content"]) == (legacy_id, "legacy episodic memory")
    with closing(sqlite3.connect(path)) as raw:
        assert raw.execute("SELECT typeof(content) FROM memory_items").fetchone()[0] == "blob"


def test_other_memory_ciphertext_is_bound_to_row_kind_and_source(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic passphrase")
    db = ChatDB(path, memory_security=security)
    source = db.create_session("hammer")
    other = db.create_session("hammer")
    first = db.add_memory_item("desktop_failure", "first", source)
    second = db.add_memory_item("desktop_failure", "second", source)
    third = db.add_memory_item("desktop_failure", "third", source)
    with closing(sqlite3.connect(path)) as raw, raw:
        blob = raw.execute("SELECT content FROM memory_items WHERE id=?", (first,)).fetchone()[0]
        raw.execute("UPDATE memory_items SET content=? WHERE id=?", (blob, second))
        raw.execute("UPDATE memory_items SET source_session_id=? WHERE id=?", (other, first))
        raw.execute("UPDATE memory_items SET kind='preference' WHERE id=?", (third,))
    assert db.list_memory_items() == []
