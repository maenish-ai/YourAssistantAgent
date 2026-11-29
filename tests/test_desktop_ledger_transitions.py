import pytest

from yaa_lite.storage.db import ChatDB


@pytest.mark.parametrize("terminal", ["returned", "rejected", "unknown", "skipped"])
def test_delayed_checkpoint_cannot_overwrite_terminal_evidence(tmp_path, terminal):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    session = db.create_session("hammer")
    run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(run, 1, "window_action", "pending")
    db.checkpoint_desktop_step(run, 1, "window_action", terminal)

    reopened = ChatDB(path)
    reopened.checkpoint_desktop_step(run, 1, "window_action", "pending")
    reopened.checkpoint_desktop_step(run, 1, "window_action", "returned")
    assert reopened.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "window_action", "state": terminal},
    ]


def test_inventory_checkpoint_must_match_a_reviewed_ordinal_and_tool(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    run = db.start_desktop_run(session, inventory=("list_windows", "list_applications"))

    db.checkpoint_desktop_step(run, 1, "list_applications", "returned")
    db.checkpoint_desktop_step(run, 3, "list_windows", "pending")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "list_windows", "state": "planned"},
        {"step": 2, "tool": "list_applications", "state": "planned"},
    ]

    db.checkpoint_desktop_step(run, 1, "list_windows", "pending")
    db.checkpoint_desktop_step(run, 1, "list_windows", "returned")
    db.checkpoint_desktop_step(run, 2, "list_applications", "pending")
    db.checkpoint_desktop_step(run, 2, "list_applications", "skipped")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "list_windows", "state": "returned"},
        {"step": 2, "tool": "list_applications", "state": "skipped"},
    ]


def test_general_ledger_rejects_mismatched_tool_on_a_pending_ordinal(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    run = db.start_desktop_run(session)
    db.checkpoint_desktop_step(run, 1, "recycle_file", "pending")

    db.checkpoint_desktop_step(run, 1, "restore_file", "returned")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "recycle_file", "state": "pending"},
    ]
    db.checkpoint_desktop_step(run, 1, "recycle_file", "unknown")
    assert db.get_desktop_run(session, run)["steps"] == [
        {"step": 1, "tool": "recycle_file", "state": "unknown"},
    ]
