from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor

import pytest

from yaa_lite.agent.task_contract import branch_goal_sha256
from yaa_lite.storage import branch_receipt_store as store
from yaa_lite.storage.db import ChatDB


def claim(db, preview, args):
    return store.claim_branch_preview(db, preview_id=preview['preview_id'], **args)


def test_goal_claim_and_run_reject_legacy_and_wrong_goal(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    legacy = {k: v for k, v in args.items() if k not in ('goal', 'approved_goal_sha256')}
    wrong_goal = replace(args['goal'], outcome='Different goal')
    wrong = dict(args, goal=wrong_goal, approved_goal_sha256=branch_goal_sha256(raw, wrong_goal))
    assert claim(db, preview, legacy) is None
    assert claim(db, preview, wrong) is None
    assert claim(db, preview, dict(args, approved_goal_sha256='0'*64)) is None
    assert claim(db, preview, dict(args, goal=None)) is None
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: claim(db, preview, args), range(8)))
    successful = [item for item in results if item is not None]
    assert len(successful) == 1
    run, _ = successful[0]
    ctx = dict(args, run_id=run)
    old = dict(legacy, run_id=run)
    assert store.read_branch_run(db, raw, **old) is None
    assert store.read_branch_run(db, raw, **dict(wrong, run_id=run)) is None
    assert store.append_branch_receipt(db, raw, **old, expected_tail=None, step_id='a', state='pending') is None
    assert not store.retire_branch_run(db, raw, **old, expected_tail=None)
    assert store.read_branch_run(db, raw, **ctx) == ((), 'incomplete')
    pending = store.append_branch_receipt(db, raw, **ctx, expected_tail=None, step_id='a', state='pending')
    assert pending
    assert store.read_branch_run(db, raw, **ctx) == ((pending,), 'pending')
    assert not store.retire_branch_run(db, raw, **ctx, expected_tail=pending.sha256)
    unknown = store.append_branch_receipt(db, raw, **ctx, expected_tail=pending.sha256, step_id='a', state='unknown')
    assert unknown and store.retire_branch_run(db, raw, **ctx, expected_tail=unknown.sha256)
    assert store.read_branch_run(db, raw, **ctx) is None
    assert db.get_desktop_run(args['session_id'], run)['state'] == 'stopped'


def test_goal_claim_transaction_and_consent_revocation(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    with db._lock, db._connect() as con:
        blob = con.execute('SELECT arguments_json FROM pending_actions WHERE session_id=?', (args['session_id'],)).fetchone()[0]
        assert b'Private goal' not in blob and preview['goal_sha256'].encode() not in blob
        con.execute("CREATE TRIGGER reject_goal_claim BEFORE DELETE ON pending_actions BEGIN SELECT RAISE(ABORT, 'test rollback'); END")
    assert claim(db, preview, args) is None
    with db._lock, db._connect() as con:
        assert con.execute('SELECT COUNT(*) FROM desktop_runs WHERE session_id=?', (args['session_id'],)).fetchone()[0] == 0
        con.execute('DROP TRIGGER reject_goal_claim')
    run, _ = claim(db, preview, args)
    ctx = dict(args, run_id=run)
    db.update_session(args['session_id'], memory_enabled=False)
    db.update_session(args['session_id'], memory_enabled=True)
    assert store.read_branch_run(db, raw, **ctx) is None
    assert store.append_branch_receipt(db, raw, **ctx, expected_tail=None, step_id='a', state='pending') is None
    assert not store.retire_branch_run(db, raw, **ctx, expected_tail=None)
    assert claim(db, preview, args) is None
    assert store.stage_branch_preview(db, raw, session_id=args['session_id'], goal=args['goal'])


def test_goal_bound_claim_cannot_upgrade_legacy_preview(goal_bound_context):
    db, raw, _, args = goal_bound_context
    legacy = store.stage_branch_preview(db, raw, session_id=args['session_id'])
    assert legacy and claim(db, legacy, args) is None
    legacy_args = {k: v for k, v in args.items() if k not in ('goal', 'approved_goal_sha256')}
    run, _ = claim(db, legacy, legacy_args)
    assert store.read_branch_run(db, raw, **dict(args, run_id=run)) is None


def test_goal_bound_complete_chain_reopens_without_certifying_success(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    run, _ = claim(db, preview, args)
    ctx = dict(args, run_id=run)
    tail = None
    receipts = []
    for step in ('a', 'b'):
        for state in ('pending', 'returned'):
            receipt = store.append_branch_receipt(db, raw, **ctx, expected_tail=tail, step_id=step, state=state)
            assert receipt
            receipts.append(receipt)
            tail = receipt.sha256
    with db._lock, db._connect() as con:
        payload = con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (run,)).fetchone()[0]
        assert b'Private goal' not in payload and preview['goal_sha256'].encode() not in payload
    assert db.get_desktop_run(args['session_id'], run)['state'] != 'done'
    reopened = ChatDB(db.path, memory_security=db._memory_security)
    try:
        assert store.read_branch_run(reopened, raw, **ctx) == (tuple(receipts), 'complete')
        assert store.append_branch_receipt(reopened, raw, **ctx, expected_tail=tail, step_id='b', state='pending') is None
    finally:
        reopened.close()


def test_reviewed_cancel_is_exact_atomic_and_never_cancels_replacement(goal_bound_context):
    from yaa_lite.review_voice_v270 import pending_signature
    db, raw, preview, args = goal_bound_context
    sid = args['session_id']
    signature = pending_signature(db.get_pending_action(sid))
    newer = store.stage_branch_preview(db, raw, session_id=sid, goal=args['goal'])
    assert newer and newer['preview_id'] != preview['preview_id']
    assert not store.cancel_reviewed_branch_preview(db, session_id=sid, expected_signature=signature)
    signature = pending_signature(db.get_pending_action(sid))
    other = db.create_session('hammer')
    assert not store.cancel_reviewed_branch_preview(db, session_id=other, expected_signature=signature)
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER reject_cancel BEFORE DELETE ON pending_actions BEGIN SELECT RAISE(ABORT, 'rollback'); END")
    assert not store.cancel_reviewed_branch_preview(db, session_id=sid, expected_signature=signature)
    assert pending_signature(db.get_pending_action(sid)) == signature
    with db._lock, db._connect() as con:
        con.execute('DROP TRIGGER reject_cancel')
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: store.cancel_reviewed_branch_preview(db, session_id=sid,
                                                        expected_signature=signature), range(8)))
    assert sum(results) == 1
    assert db.get_pending_action(sid) is None
    assert claim(db, newer, args) is None
    assert db.get_desktop_run(sid) is None


def test_reviewed_cancel_does_not_touch_other_pending_kind_or_claimed_run(goal_bound_context):
    from yaa_lite.review_voice_v270 import pending_signature
    db, raw, preview, args = goal_bound_context
    sid = args['session_id']
    sig = pending_signature(db.get_pending_action(sid))
    run, _ = claim(db, preview, args)
    assert not store.cancel_reviewed_branch_preview(db, session_id=sid, expected_signature=sig)
    assert store.read_branch_run(db, raw, **dict(args, run_id=run)) == ((), 'incomplete')
    db.set_pending_action(sid, 'approve_facebook_campaign', {}, 'synthetic')
    other = pending_signature(db.get_pending_action(sid))
    assert not store.cancel_reviewed_branch_preview(db, session_id=sid, expected_signature=other)
    assert pending_signature(db.get_pending_action(sid)) == other
