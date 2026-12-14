"""Historical results are verified independently of the in-memory approval."""
import pytest

from yaa_lite.agent.read_branch_runner import run_reviewed_branch
from yaa_lite.agent.tools import ToolExecution
from yaa_lite.review_voice_v270 import pending_signature
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage import branch_receipt_store as store
from yaa_lite.storage.db import ChatDB


def finish(db, sid, ok=True):
    return run_reviewed_branch(
        db, session_id=sid, expected_signature=pending_signature(db.get_pending_action(sid)),
        execute=lambda *_: ToolExecution(ok, 'private text'), is_current=lambda: True)


@pytest.mark.parametrize('ok', [False, True])
def test_verify_after_restart(goal_bound_context, tmp_path, ok, monkeypatch):
    db, _, _, args = goal_bound_context
    sid = args['session_id']
    result = finish(db, sid, ok)
    assert result.state == ('done' if ok else 'failed')
    db.close()
    security = SecurityManager(tmp_path / 'security')
    security.unlock_with_password('synthetic goal store password')
    reopened = ChatDB(tmp_path / 'assistant.sqlite3', memory_security=security)
    try:
        expected = store.BranchHistory(result.run_id, result.state, 1)
        assert store.latest_branch_history(reopened, session_id=sid) == expected
        assert store.latest_branch_history(reopened, session_id=sid) == expected
        assert reopened.get_pending_action(sid) is None
        assert reopened.recent_messages('hammer', 60, session_id=sid) == []
        monkeypatch.setattr(reopened, "_memory_security", SecurityManager(tmp_path / "security"))
        assert store.latest_branch_history(reopened, session_id=sid) is None
    finally:
        reopened.close()


@pytest.mark.parametrize('change', [
    "UPDATE desktop_run_steps SET state='unknown' WHERE run_id=?",
    "UPDATE desktop_runs SET graph_json='[]' WHERE id=?",
    "UPDATE desktop_runs SET graph_json='invalid' WHERE id=?",
    "UPDATE desktop_runs SET state='failed' WHERE id=?",
    "UPDATE desktop_runs SET state='stopped' WHERE id=?",
    "UPDATE desktop_run_payloads SET payload=zeroblob(64) WHERE run_id=?",
    "UPDATE desktop_run_payloads SET payload=zeroblob(50000) WHERE run_id=?",
    "DELETE FROM desktop_run_payloads WHERE run_id=?",
])
def test_newest_record_cannot_fall_back_to_previous_success(goal_bound_context, change):
    db, plan, _, args = goal_bound_context
    sid = args['session_id']
    assert finish(db, sid).state == 'done'
    assert store.stage_branch_preview(db, plan, session_id=sid, goal=args['goal'])
    latest = finish(db, sid)
    assert store.latest_branch_history(db, session_id=sid).run_id == latest.run_id
    with db._lock, db._connect() as con:
        con.execute(change, (latest.run_id,))
    assert store.latest_branch_history(db, session_id=sid) is None


def test_history_is_scoped_and_revocable(goal_bound_context):
    db, _, _, args = goal_bound_context
    sid = args['session_id']
    assert finish(db, sid).state == 'done'
    assert store.latest_branch_history(db, session_id=db.create_session('hammer')) is None
    assert store.latest_branch_history(db, session_id=True) is None
    db.update_session(sid, memory_enabled=False)
    db.update_session(sid, memory_enabled=True)
    assert store.latest_branch_history(db, session_id=sid) is None


def test_new_unlock_during_verification_suppresses_history(goal_bound_context, monkeypatch):
    db, _, _, args = goal_bound_context
    sid = args['session_id']
    assert finish(db, sid).state == 'done'
    security = db._memory_security
    decrypt = security.decrypt

    def reunlock(*args, **kwargs):
        security.unlock_with_password('synthetic goal store password')
        return decrypt(*args, **kwargs)

    monkeypatch.setattr(security, 'decrypt', reunlock)
    assert store.latest_branch_history(db, session_id=sid) is None
