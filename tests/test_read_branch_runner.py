from yaa_lite.agent import read_branch_runner as runner
from yaa_lite.agent.tools import ToolExecution
from yaa_lite.review_voice_v270 import pending_signature
from yaa_lite.storage import branch_receipt_store as store


def invoke(context, execute, current=lambda: True):
    db, raw, preview, args = context
    sid = args['session_id']
    sig = pending_signature(db.get_pending_action(sid))
    return runner.run_reviewed_branch(db, session_id=sid, expected_signature=sig,
                                      execute=execute, is_current=current)


def test_runner_finalizes_and_never_replays(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    calls = []
    sig = pending_signature(db.get_pending_action(args['session_id']))
    def execute(tool, arguments):
        calls.append((tool, arguments))
        with db._lock, db._connect() as con:
            assert con.execute("SELECT COUNT(*) FROM desktop_run_steps WHERE state='pending'").fetchone()[0] == 1
        return ToolExecution(True, 'private result')
    result = invoke(goal_bound_context, execute)
    assert result.state == 'done' and len(result.evidence) == 1
    assert calls == [('app_status', {}), ('app_status', {})]
    assert store.read_branch_finalization(db, raw, **dict(args, run_id=result.run_id)) == ('done', result.evidence)
    again = runner.run_reviewed_branch(db, session_id=args['session_id'], expected_signature=sig,
                                       execute=execute, is_current=lambda: True)
    assert again.state == 'not_approved' and len(calls) == 2


def test_runner_false_predicate_and_failed_goal(goal_bound_context):
    calls = []
    def execute(tool, args):
        calls.append(tool)
        return ToolExecution(False, 'rejected')
    result = invoke(goal_bound_context, execute)
    assert result.state == 'failed' and result.evidence == () and len(calls) == 1


def test_runner_exception_marks_unknown_and_stops(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    calls = []
    def execute(tool, arguments):
        calls.append(tool)
        raise RuntimeError('uncertain')
    result = invoke(goal_bound_context, execute)
    assert result.state == 'unverified' and len(calls) == 1
    prefix, status = store.read_branch_run(db, raw, **dict(args, run_id=result.run_id))
    assert status == 'unverified' and prefix[-1].state == 'unknown'


def test_runner_cancellation_after_read_does_not_dispatch_again(goal_bound_context):
    calls = []
    def execute(tool, args):
        calls.append(tool)
        return ToolExecution(True, 'ok')
    result = invoke(goal_bound_context, execute, lambda: not calls)
    assert result.state == 'unverified' and len(calls) == 1
    db, raw, preview, args = goal_bound_context
    assert store.read_branch_run(db, raw, **dict(args, run_id=result.run_id))[1] == 'pending'


def test_runner_no_dispatch_if_pending_checkpoint_fails(goal_bound_context, monkeypatch):
    monkeypatch.setattr(store, 'append_branch_receipt', lambda *a, **k: None)
    calls = []
    def execute(*a):
        calls.append(a)
        return ToolExecution(True, 'unexpected')
    result = invoke(goal_bound_context, execute)
    assert result.state == 'unverified' and not calls


def test_runner_revocation_during_read(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    calls = []
    def execute(tool, arguments):
        calls.append(tool)
        db.update_session(args['session_id'], memory_enabled=False)
        db.update_session(args['session_id'], memory_enabled=True)
        return ToolExecution(True, 'ok')
    result = invoke(goal_bound_context, execute)
    assert result.state == 'unverified' and len(calls) == 1


def test_runner_requires_terminal_authenticated_readback(goal_bound_context, monkeypatch):
    monkeypatch.setattr(store, 'read_branch_finalization', lambda *a, **k: None)
    result = invoke(goal_bound_context, lambda *a: ToolExecution(True, 'ok'))
    assert result.state == 'unverified' and not result.evidence


def test_runner_serializes_execution_and_recovery(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    calls = []
    def execute(tool, arguments):
        calls.append(tool)
        other = runner.run_reviewed_branch(db, session_id=args['session_id'], expected_signature='0'*64,
                                           execute=execute, is_current=lambda: True)
        assert other.state == 'busy'
        assert not runner.retire_reviewed_missing_branch(db, session_id=args['session_id'], run_id=1,
                                                         expected_signature='0'*64, is_current=lambda: True)
        return ToolExecution(True, 'ok')
    assert invoke(goal_bound_context, execute).state == 'done'
    assert len(calls) == 2


def test_runner_reunlock_during_read_stops(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    calls = []
    def execute(tool, arguments):
        calls.append(tool)
        db._memory_security.unlock_with_password('synthetic goal store password')
        return ToolExecution(True, 'ok')
    result = invoke(goal_bound_context, execute)
    assert result.state == 'unverified' and len(calls) == 1


def test_runner_explicit_recovery_route(goal_bound_context):
    from yaa_lite.agent.task_contract import goal_contract_for_steps
    db, _, _, args = goal_bound_context
    sid = args['session_id']
    plan = {'steps': [
        dict(id='a', tool='app_status', arguments={}, depends_on=[]),
        dict(id='b', tool='backup_status', arguments={}, depends_on=['a'],
             when={'step_outcome': {'step_id': 'a', 'equals': 'rejected'}}),
    ]}
    goal = goal_contract_for_steps('Recovery', ('b',))
    assert store.stage_branch_preview(db, plan, session_id=sid, goal=goal)
    calls = []
    def execute(tool, arguments):
        calls.append(tool)
        return ToolExecution(tool == 'backup_status', 'result')
    result = invoke(goal_bound_context, execute)
    assert result.state == 'done' and calls == ['app_status', 'backup_status']
