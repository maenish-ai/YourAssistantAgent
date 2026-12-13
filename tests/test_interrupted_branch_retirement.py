from concurrent.futures import ThreadPoolExecutor

import pytest

from yaa_lite.agent import read_branch_runner as runner
from yaa_lite.storage import branch_receipt_store as store


@pytest.fixture
def interrupted(goal_bound_context):
    db, plan, preview, args = goal_bound_context
    run, _ = store.claim_branch_preview(db, preview_id=preview['preview_id'], **args)
    ctx = dict(args, run_id=run)
    event = store.append_branch_receipt(db, plan, **ctx, expected_tail=None, step_id='a', state='pending')
    assert event
    review = runner.review_interrupted_branch(db, session_id=args['session_id'])
    assert review and review.state == 'pending'
    return db, plan, ctx, event, review


def retire(db, review):
    return runner.retire_reviewed_interrupted_branch(db, session_id=review.session_id, run_id=review.run_id,
        expected_signature=review.signature, is_current=lambda: True)


def test_discard_pending_without_replay(interrupted):
    db, plan, ctx, _, review = interrupted
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(lambda _: retire(db, review), range(8))) == 1
    assert db.get_desktop_run(review.session_id, review.run_id)['state'] == 'stopped'
    assert store.read_branch_run(db, plan, **ctx) is None
    assert store.read_branch_finalization(db, plan, **ctx) is None
    with db._lock, db._connect() as con:
        assert [r[0] for r in con.execute('SELECT state FROM desktop_run_steps WHERE run_id=? ORDER BY step',
                                            (review.run_id,))] == ['unknown', 'unknown']
    assert store.stage_branch_preview(db, plan, session_id=review.session_id, goal=ctx['goal'])


@pytest.mark.parametrize('change', ['advance', 'corrupt', 'missing', 'projection', 'reunlock', 'revoke'])
def test_stale_or_invalid_review_refused(interrupted, change):
    db, plan, ctx, event, review = interrupted
    if change == 'advance':
        assert store.append_branch_receipt(db, plan, **ctx, expected_tail=event.sha256, step_id='a', state='unknown')
    elif change == 'reunlock':
        db._memory_security.unlock_with_password('synthetic goal store password')
    elif change == 'revoke':
        db.update_session(review.session_id, memory_enabled=False)
        db.update_session(review.session_id, memory_enabled=True)
    else:
        with db._lock, db._connect() as con:
            if change == 'corrupt':
                con.execute('UPDATE desktop_run_payloads SET payload=? WHERE run_id=?', (b'corrupt', review.run_id))
            elif change == 'missing':
                con.execute('DELETE FROM desktop_run_payloads WHERE run_id=?', (review.run_id,))
            else:
                con.execute("UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=1", (review.run_id,))
    assert not retire(db, review)
    if change in {'corrupt', 'missing', 'projection', 'revoke'}:
        assert runner.review_interrupted_branch(db, session_id=review.session_id) is None


def test_rollback_and_busy(interrupted):
    db, plan, ctx, _, review = interrupted
    assert runner._SLOT.acquire(blocking=False)
    try:
        assert runner.review_interrupted_branch(db, session_id=review.session_id) is None
        assert not retire(db, review)
    finally:
        runner._SLOT.release()
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER reject_interrupted BEFORE UPDATE ON desktop_run_steps BEGIN SELECT RAISE(ABORT, 'rollback'); END")
    assert not retire(db, review)
    assert runner.review_interrupted_branch(db, session_id=review.session_id) == review
    assert store.read_branch_run(db, plan, **ctx)[1] == 'pending'
    with db._lock, db._connect() as con:
        con.execute('DROP TRIGGER reject_interrupted')
    assert retire(db, review)
