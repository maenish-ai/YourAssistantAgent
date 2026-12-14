from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor

import pytest

from yaa_lite.agent.task_contract import branch_goal_sha256
from yaa_lite.storage import branch_receipt_store as store
from yaa_lite.storage.db import ChatDB


def claim(db, preview, args):
    return store.claim_branch_preview(db, preview_id=preview['preview_id'], **args)


def finish_chain(db, raw, ctx, states):
    tail = None
    for step, state in states:
        event = store.append_branch_receipt(db, raw, **ctx, expected_tail=tail, step_id=step, state=state)
        assert event
        tail = event.sha256
    return tail


SUCCESS = [('a', 'pending'), ('a', 'returned'), ('b', 'pending'), ('b', 'returned')]
FAILURE = [('a', 'pending'), ('a', 'returned'), ('b', 'pending'), ('b', 'rejected')]


@pytest.mark.parametrize('states,outcome', [(SUCCESS, 'done'), (FAILURE, 'failed')])
def test_finalization_is_atomic_and_reauthenticates(goal_bound_context, states, outcome):
    db, raw, preview, args = goal_bound_context
    run, _ = claim(db, preview, args)
    ctx = dict(args, run_id=run)
    tail = finish_chain(db, raw, ctx, states)
    assert store.read_branch_finalization(db, raw, **ctx) is None
    assert store.finalize_branch_run(db, raw, **ctx, expected_tail='0'*64) is None
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER stop_finalization BEFORE UPDATE OF state ON desktop_runs BEGIN SELECT RAISE(ABORT, 'rollback'); END")
    assert store.finalize_branch_run(db, raw, **ctx, expected_tail=tail) is None
    assert store.read_branch_run(db, raw, **ctx)[1] == 'complete'
    with db._lock, db._connect() as con:
        con.execute('DROP TRIGGER stop_finalization')
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: store.finalize_branch_run(db, raw, **ctx, expected_tail=tail), range(8)))
    successes = [r for r in results if r is not None]
    assert len(successes) == 1
    result = successes[0]
    assert result[0] == outcome
    assert bool(result[1]) == (outcome == 'done')
    if result[1]:
        assert result[1][0].evidence_sha256 == tail
    assert db.get_desktop_run(args['session_id'], run)['state'] == outcome
    assert store.read_branch_run(db, raw, **ctx) is None
    assert store.append_branch_receipt(db, raw, **ctx, expected_tail=tail, step_id='b', state='pending') is None
    assert not store.retire_branch_run(db, raw, **ctx, expected_tail=tail)
    reopened = ChatDB(db.path, memory_security=db._memory_security)
    try:
        assert store.read_branch_finalization(reopened, raw, **ctx) == result
    finally:
        reopened.close()
    db.update_session(args['session_id'], memory_enabled=False)
    db.update_session(args['session_id'], memory_enabled=True)
    assert store.read_branch_finalization(db, raw, **ctx) is None
    assert db.get_desktop_run(args['session_id'], run)['state'] == 'stopped'


@pytest.mark.parametrize('change', ['state', 'projection', 'ciphertext', 'old_payload', 'goal'])
def test_terminal_readback_rejects_tampering(goal_bound_context, change):
    db, raw, preview, args = goal_bound_context
    run, _ = claim(db, preview, args)
    ctx = dict(args, run_id=run)
    tail = finish_chain(db, raw, ctx, SUCCESS)
    with db._lock, db._connect() as con:
        original = con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (run,)).fetchone()[0]
    assert store.finalize_branch_run(db, raw, **ctx, expected_tail=tail)
    with db._lock, db._connect() as con:
        if change == 'state':
            con.execute("UPDATE desktop_runs SET state='failed' WHERE id=?", (run,))
        elif change == 'projection':
            con.execute("UPDATE desktop_run_steps SET state='rejected' WHERE run_id=? AND step=2", (run,))
        elif change in {'ciphertext', 'old_payload'}:
            blob = con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (run,)).fetchone()[0]
            con.execute('UPDATE desktop_run_payloads SET payload=? WHERE run_id=?',
                        (original if change == 'old_payload' else blob[:-1] + bytes([blob[-1] ^ 1]), run))
        else:
            ctx['goal'] = replace(ctx['goal'], outcome='Different goal')
            ctx['approved_goal_sha256'] = branch_goal_sha256(raw, ctx['goal'])
    assert store.read_branch_finalization(db, raw, **ctx) is None


@pytest.mark.parametrize('states', [SUCCESS[:1], SUCCESS[:2], [('a', 'pending'), ('a', 'unknown')]])
def test_incomplete_or_unknown_is_not_finalizable(goal_bound_context, states):
    db, raw, preview, args = goal_bound_context
    run, _ = claim(db, preview, args)
    ctx = dict(args, run_id=run)
    tail = finish_chain(db, raw, ctx, states)
    assert store.finalize_branch_run(db, raw, **ctx, expected_tail=tail) is None
    assert store.read_branch_finalization(db, raw, **ctx) is None


def test_profile_generation_change_rolls_back_finalization(goal_bound_context, monkeypatch):
    db, raw, preview, args = goal_bound_context
    run, _ = claim(db, preview, args)
    ctx = dict(args, run_id=run)
    tail = finish_chain(db, raw, ctx, SUCCESS)
    security = db._memory_security
    encrypt = security.encrypt

    def re_unlock(data, aad):
        result = encrypt(data, aad)
        if aad.endswith(b':terminal:v3'):
            security.unlock_with_password('synthetic goal store password')
        return result

    with monkeypatch.context() as patch:
        patch.setattr(security, 'encrypt', re_unlock)
        assert store.finalize_branch_run(db, raw, **ctx, expected_tail=tail) is None
    assert store.read_branch_run(db, raw, **ctx)[1] == 'complete'
    assert store.finalize_branch_run(db, raw, **ctx, expected_tail=tail)[0] == 'done'
    with monkeypatch.context() as patch:
        patch.setattr(security, '_master_key', None)
        assert store.read_branch_finalization(db, raw, **ctx) is None
    assert store.read_branch_finalization(db, raw, **ctx)[0] == 'done'
