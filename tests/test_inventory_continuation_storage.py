"""Verify resumed-inventory isolation and uniqueness at the SQLite boundary."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sqlite3
from threading import Barrier

from yaa_lite.storage.db import ChatDB


def test_inventory_allows_only_one_continuation_across_database_connections(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    session = db.create_session("hammer")
    source = db.start_desktop_run(session, inventory=("list_windows", "list_applications"))
    db.checkpoint_desktop_step(source, 1, "list_windows", "returned")
    contenders = [ChatDB(path), ChatDB(path)]
    start = Barrier(len(contenders))

    def claim(connection):
        start.wait(timeout=5)
        return connection.start_desktop_run(session, inventory=("list_applications",), source_run_id=source)

    with ThreadPoolExecutor(max_workers=2) as executor:
        claims = list(executor.map(claim, contenders))

    continuations = [claim_id for claim_id in claims if claim_id is not None]
    assert len(continuations) == 1
    continuation = continuations[0]
    assert db.get_desktop_run(session, source)["continuation_id"] == continuation
    assert db.get_desktop_run(session, continuation)["steps"] == [
        {"step": 1, "tool": "list_applications", "state": "planned"}
    ]


def test_inventory_privacy_purges_source_and_continuation_without_touching_another_session(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    private_session = db.create_session("hammer")
    other_session = db.create_session("hammer")
    source = db.start_desktop_run(private_session, inventory=("list_windows", "list_applications"))
    db.checkpoint_desktop_step(source, 1, "list_windows", "returned")
    other = db.start_desktop_run(other_session, inventory=("list_windows",))

    assert db.get_desktop_run(other_session, source) is None
    assert db.start_desktop_run(other_session, inventory=("list_applications",), source_run_id=source) is None
    continuation = db.start_desktop_run(private_session, inventory=("list_applications",), source_run_id=source)
    assert continuation is not None
    db.update_session(private_session, is_private=True)

    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT id FROM desktop_runs").fetchall() == [(other,)]
        assert connection.execute("SELECT DISTINCT run_id FROM desktop_run_steps").fetchall() == [(other,)]

    db.update_session(private_session, is_private=False)
    assert db.get_desktop_run(private_session, source) is None
    assert db.get_desktop_run(private_session, continuation) is None
    assert db.start_desktop_run(private_session, inventory=("list_applications",), source_run_id=source) is None


def test_completed_inventory_evidence_is_counted_once_across_connections(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    session = db.create_session("hammer")
    db.save_reviewed_skill(session, "inventory", 1)
    run = db.start_desktop_run(session, inventory=("list_windows", "list_applications"))
    db.checkpoint_desktop_step(run, 1, "list_windows", "returned")
    db.checkpoint_desktop_step(run, 2, "list_applications", "returned")
    db.finish_desktop_run(run, "done")
    contenders = [ChatDB(path), ChatDB(path)]
    start = Barrier(len(contenders))

    def claim(connection):
        start.wait(timeout=5)
        connection.record_reviewed_skill_success(session, "inventory", 1, completed_run_id=run)

    with ThreadPoolExecutor(max_workers=2) as executor:
        list(executor.map(claim, contenders))
    assert db.reviewed_skills(session)[0]["successful_runs"] == 1
    db.record_reviewed_skill_success(session, "inventory", 1, completed_run_id=run)
    assert db.reviewed_skills(session)[0]["successful_runs"] == 1
    db.update_session(session, is_private=True)
    with closing(sqlite3.connect(path)) as con:
        assert con.execute("SELECT count(*) FROM reviewed_skill_run_evidence").fetchone()[0] == 0


def test_inventory_success_requires_completed_run_evidence(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    db.save_reviewed_skill(session, "inventory", 1)
    db.record_reviewed_skill_success(session, "inventory", 1)
    db.record_reviewed_skill_success(session, "inventory", 1, window_count=0)
    assert db.reviewed_skills(session)[0]["successful_runs"] == 0
    db.save_reviewed_skill(session, "count_windows", 2)
    for invalid in (None, True, -1):
        db.record_reviewed_skill_success(session, "count_windows", 2, window_count=invalid)
    assert db.reviewed_skills(session)[0]["successful_runs"] == 0
    db.record_reviewed_skill_success(session, "count_windows", 2, window_count=0)
    assert db.reviewed_skills(session)[0]["successful_runs"] == 1
