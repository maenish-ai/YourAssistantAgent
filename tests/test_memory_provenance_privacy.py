import sqlite3

import pytest

from yaa_lite.storage.db import ChatDB


@pytest.mark.parametrize("remove", ["private", "delete"])
def test_removing_source_erases_its_memory_across_restarts(tmp_path, remove):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    source = db.create_session("hammer")
    other = db.create_session("hammer")
    note, created = db.remember_owner_note("source note", source)
    assert created and note is not None
    assert db.add_memory_item("desktop_failure", "source failure", source) is not None
    assert db.add_memory_item("preference", "other source", other) is not None
    assert db.add_memory_item("preference", "unsourced") is not None

    if remove == "private":
        db.update_session(source, is_private=True)
        db.update_session(source, is_private=False)
    else:
        db.delete_session(source)

    reopened = ChatDB(path)
    assert {row["content"] for row in reopened.list_memory_items()} == {"other source", "unsourced"}
    assert not [hit for hit in reopened.global_search("source note") if hit["type"] == "memory"]


@pytest.mark.parametrize("state", ["private", "disabled", "deleted"])
def test_database_rechecks_source_permission_even_after_caller_observed_public_session(tmp_path, state):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    source = db.create_session("hammer")
    other = db.create_session("hammer")
    note, _ = db.remember_owner_note("permitted original", other)

    assert not db.get_session(source)["is_private"]
    independent = ChatDB(path)
    if state == "private":
        independent.update_session(source, is_private=True)
    elif state == "disabled":
        independent.update_session(source, memory_enabled=False)
    else:
        independent.delete_session(source)

    assert db.add_memory_item("preference", "blocked preference", source) is None
    assert db.remember_owner_note("blocked note", source) == (None, False)
    assert db.correct_owner_note(note, "blocked correction", source) == "blocked"
    assert [row["content"] for row in db.list_memory_items()] == ["permitted original"]


def test_reopen_applies_legacy_private_choice_and_excludes_missing_provenance(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    private = db.create_session("hammer")
    public = db.create_session("hammer")
    db.update_session(private, is_private=True)
    with sqlite3.connect(path) as legacy:
        legacy.executemany(
            "INSERT INTO memory_items(kind,content,source_session_id) VALUES('owner_note',?,?)",
            [("legacy private", private), ("legacy orphan", public + 1), ("legacy public", public)],
        )

    reopened = ChatDB(path)
    reopened.update_session(private, is_private=False)
    assert [row["content"] for row in reopened.list_memory_items(enabled_only=False)] == ["legacy public"]
    assert [hit["detail"] for hit in reopened.global_search("legacy") if hit["type"] == "memory"] == ["legacy public"]
    assert reopened.remember_owner_note("legacy orphan", public)[1]
