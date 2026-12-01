from yaa_lite.storage.db import ChatDB


def test_chat_sessions_and_titles(tmp_path):
    db = ChatDB(tmp_path / "db.sqlite3")
    sid = db.create_session("arabic")
    db.add_message("user", "كيف حالك", "arabic", sid)
    db.rename_session_from_first_message(sid, "كيف حالك اليوم")
    s = db.get_session(sid)
    assert s["title"].startswith("كيف حالك")
    assert db.recent_messages("arabic", session_id=sid)[0]["content"] == "كيف حالك"


def test_protected_pending_action_is_encrypted_and_key_gated(tmp_path):
    import sqlite3
    from contextlib import closing
    import pytest
    from yaa_lite.security.manager import SecurityManager, SecurityError

    path = tmp_path / "db.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    db = ChatDB(path, memory_security=security)
    sid = db.create_session("hammer")
    db.set_pending_action(sid, "example_tool", {"text": "private argument"}, "private summary")
    with closing(sqlite3.connect(path)) as raw:
        blob, summary = raw.execute("SELECT arguments_json,summary FROM pending_actions").fetchone()
        assert isinstance(blob, bytes) and b"private argument" not in blob
        assert b"private summary" not in blob and summary == ""
    locked = ChatDB(path)
    assert locked.get_pending_action(sid) is None
    with pytest.raises(SecurityError):
        locked.set_pending_action(sid, "example_tool", {}, "replacement")
    pending = db.get_pending_action(sid)
    assert pending["arguments"] == {"text": "private argument"}
    assert pending["summary"] == "private summary"
    assert ChatDB(path, memory_security=security).get_pending_action(sid) == pending
    db.clear_pending_action(sid)
    assert db.get_pending_action(sid) is None


def test_pending_ciphertext_is_bound_to_session_and_tool(tmp_path):
    import sqlite3
    from contextlib import closing
    from yaa_lite.security.manager import SecurityManager

    path = tmp_path / "db.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    db = ChatDB(path, memory_security=security)
    first = db.create_session("hammer")
    second = db.create_session("hammer")
    db.set_pending_action(first, "tool_a", {"x": 1}, "first")
    db.set_pending_action(second, "tool_a", {"x": 2}, "second")
    with closing(sqlite3.connect(path)) as raw, raw:
        blob = raw.execute("SELECT arguments_json FROM pending_actions WHERE session_id=?", (first,)).fetchone()[0]
        raw.execute("UPDATE pending_actions SET arguments_json=? WHERE session_id=?", (blob, second))
        raw.execute("UPDATE pending_actions SET tool_name='tool_b' WHERE session_id=?", (first,))
    assert db.get_pending_action(first) is None
    assert db.get_pending_action(second) is None


def test_legacy_pending_preview_requires_fresh_approval_after_encryption_migration(tmp_path):
    from yaa_lite.security.manager import SecurityManager

    path = tmp_path / "db.sqlite3"
    legacy = ChatDB(path)
    sid = legacy.create_session("hammer")
    legacy.set_pending_action(sid, "tool_a", {"x": 1}, "legacy")
    assert legacy.get_pending_action(sid)["arguments"] == {"x": 1}
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic test passphrase")
    protected = ChatDB(path, memory_security=security)
    assert protected.get_pending_action(sid) is None
    protected.set_pending_action(sid, "tool_a", {"x": 2}, "fresh")
    assert protected.get_pending_action(sid)["arguments"] == {"x": 2}


def test_malformed_legacy_pending_arguments_fail_closed(tmp_path):
    import sqlite3
    from contextlib import closing

    path = tmp_path / "db.sqlite3"
    db = ChatDB(path)
    sid = db.create_session("hammer")
    db.set_pending_action(sid, "tool_a", {}, "legacy")
    with closing(sqlite3.connect(path)) as raw, raw:
        raw.execute("UPDATE pending_actions SET arguments_json='[]' WHERE session_id=?", (sid,))
    assert db.get_pending_action(sid) is None
