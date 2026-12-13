from concurrent.futures import ThreadPoolExecutor

import pytest

from yaa_lite.review_voice_v270 import pending_signature, pending_branch_review_text
from yaa_lite.storage import branch_receipt_store as store
from yaa_lite.storage.db import ChatDB


def signature(db, sid):
    pending = db.get_pending_action(sid)
    assert pending_branch_review_text(pending)
    return pending_signature(pending)


def test_reviewed_claim_binds_exact_goal_and_is_single_use(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    sid = args['session_id']
    sig = signature(db, sid)
    other = db.create_session('hammer')
    assert store.claim_reviewed_branch_preview(db, session_id=other, expected_signature=sig) is None
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: store.claim_reviewed_branch_preview(
            db, session_id=sid, expected_signature=sig), range(8)))
    claims = [c for c in results if c is not None]
    assert len(claims) == 1
    claim = claims[0]
    assert claim.session_id == sid and claim.goal == args['goal']
    assert claim.arguments == preview['plan']
    assert claim.approved_sha256 == args['approved_sha256']
    assert claim.approved_goal_sha256 == args['approved_goal_sha256']
    assert db.get_pending_action(sid) is None
    assert store.read_branch_run(db, claim.arguments, run_id=claim.run_id, **args) == ((), 'incomplete')
    assert db.get_desktop_run(sid, claim.run_id)['state'] == 'running'
    assert store.claim_reviewed_branch_preview(db, session_id=sid, expected_signature=sig) is None


def test_replacement_and_legacy_review_rejected(goal_bound_context):
    db, raw, _, args = goal_bound_context
    sid = args['session_id']
    sig = signature(db, sid)
    assert store.stage_branch_preview(db, raw, session_id=sid, goal=args['goal'])
    newer = signature(db, sid)
    assert newer != sig
    assert store.claim_reviewed_branch_preview(db, session_id=sid, expected_signature=sig) is None
    assert signature(db, sid) == newer
    assert store.stage_branch_preview(db, raw, session_id=sid)
    legacy = signature(db, sid)
    assert store.claim_reviewed_branch_preview(db, session_id=sid, expected_signature=legacy) is None
    assert signature(db, sid) == legacy
    assert db.get_desktop_run(sid) is None


def test_reviewed_claim_rollback_and_cancel(goal_bound_context):
    db, raw, _, args = goal_bound_context
    sid = args['session_id']
    sig = signature(db, sid)
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER reject_claim BEFORE DELETE ON pending_actions BEGIN SELECT RAISE(ABORT, 'rollback'); END")
    assert store.claim_reviewed_branch_preview(db, session_id=sid, expected_signature=sig) is None
    assert signature(db, sid) == sig
    assert db.get_desktop_run(sid) is None
    with db._lock, db._connect() as con:
        con.execute('DROP TRIGGER reject_claim')
    assert store.cancel_reviewed_branch_preview(db, session_id=sid, expected_signature=sig)
    assert store.claim_reviewed_branch_preview(db, session_id=sid, expected_signature=sig) is None


@pytest.mark.parametrize('change', ['reopen', 'reunlock', 'expiry', 'revocation', 'private'])
def test_reviewed_claim_requires_current_consent_and_epoch(goal_bound_context, monkeypatch, change):
    db, raw, _, args = goal_bound_context
    sid = args['session_id']
    sig = signature(db, sid)
    target = db
    if change == 'reopen':
        target = ChatDB(db.path, memory_security=db._memory_security)
    elif change == 'reunlock':
        db._memory_security.unlock_with_password('synthetic goal store password')
    elif change == 'expiry':
        monkeypatch.setattr(store, '_PREVIEW_TTL_NS', -1)
    elif change == 'revocation':
        db.update_session(sid, memory_enabled=False)
        db.update_session(sid, memory_enabled=True)
    else:
        db.update_session(sid, is_private=True)
    try:
        assert store.claim_reviewed_branch_preview(target, session_id=sid, expected_signature=sig) is None
        assert target.get_desktop_run(sid) is None
    finally:
        if target is not db:
            target.close()
