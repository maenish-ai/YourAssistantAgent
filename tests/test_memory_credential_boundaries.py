import sqlite3
from contextlib import closing

import pytest

from yaa_lite.storage.db import ChatDB


@pytest.mark.parametrize("content", [
    "gsk_" + "sample" * 6,
    "sk-proj-" + "sample" * 6,
    "ghp_" + "sample" * 6,
    "https://test-account:fake-password@example.invalid/path",
    'Bearer ' + 'sample-token-' * 4,
    '{"client_secret": "synthetic-secret"}',
    "GROQ_API_KEY=synthetic-test-value",
    "RELAY_TOKEN=synthetic-test-value",
    "كلمة المرور: synthetic-password",
    "-----BEGIN OPENSSH PRIVATE KEY-----",
])
def test_all_memory_writes_reject_credential_material(tmp_path, content):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    session = db.create_session("hammer")
    owner_note, created = db.remember_owner_note("Use a password manager", session)
    assert created

    assert db.add_memory_item("facebook_selection", content, session) is None
    assert db.add_memory_item("preference", content) is None
    assert db.remember_owner_note(content, session) == (None, False)
    assert db.correct_owner_note(owner_note, content, session) == "sensitive"

    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT content FROM memory_items").fetchall() == [
            ("Use a password manager",)
        ]


def test_ordinary_security_discussion_passes_storage_filter(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    assert db.add_memory_item("preference", "Set up a password manager", session) is not None
    note, created = db.remember_owner_note("Review API key settings tomorrow", session)
    assert created
    assert db.correct_owner_note(note, "Review token rotation procedures", session) == "updated"
