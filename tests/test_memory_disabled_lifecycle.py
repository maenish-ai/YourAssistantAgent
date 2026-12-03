from yaa_lite.storage.db import ChatDB


def test_disabled_note_keeps_its_identity_without_becoming_active_on_repeat(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    source = db.create_session("hammer")
    second_source = db.create_session("hammer")
    note_id, created = db.remember_owner_note("  Prefer concise summaries  ", source)
    assert created
    db.set_memory_enabled(note_id, False)

    db = ChatDB(path)
    assert db.remember_owner_note("prefer concise summaries", second_source) == (note_id, False)
    assert db.list_memory_items(kind="owner_note") == []
    [paused] = db.list_memory_items(enabled_only=False, kind="owner_note")
    assert paused["id"] == note_id
    assert paused["source_session_id"] == source
    assert not paused["enabled"]

    db.set_memory_enabled(note_id, True)
    [restored] = db.list_memory_items(kind="owner_note")
    assert restored["id"] == note_id


def test_disabled_notes_reserve_their_content_but_do_not_consume_active_capacity(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    source = db.create_session("hammer")
    disabled, created = db.remember_owner_note("paused preference", source)
    assert created
    db.set_memory_enabled(disabled, False)

    for index in range(20):
        note, created = db.remember_owner_note(f"active note {index}", source)
        assert created

    assert db.remember_owner_note("capacity is full", source) == (None, False)
    assert db.correct_owner_note(note, "paused preference", source) == "duplicate"
    assert db.correct_owner_note(disabled, "changed while disabled", source) == "missing"
    assert len(db.list_memory_items(kind="owner_note")) == 20

    db.delete_memory_item(disabled)
    assert db.correct_owner_note(note, "paused preference", source) == "updated"
