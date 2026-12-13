from concurrent.futures import ThreadPoolExecutor

import pytest

from yaa_lite.storage import branch_receipt_store as store
from yaa_lite.storage.db import ChatDB


@pytest.fixture
def missing(goal_bound_context):
    db, raw, preview, args = goal_bound_context
    run, _ = store.claim_branch_preview(db, preview_id=preview['preview_id'], **args)
    sid = args['session_id']
    ctx = dict(args, run_id=run)
    pending = store.append_branch_receipt(db, raw, **ctx, expected_tail=None, step_id='a', state='pending')
    assert pending
    assert store.review_missing_branch_run(db, session_id=sid, run_id=run) is None
    with db._lock, db._connect() as con:
        payload = con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (run,)).fetchone()[0]
        con.execute('DELETE FROM desktop_run_payloads WHERE run_id=?', (run,))
    review = store.review_missing_branch_run(db, session_id=sid, run_id=run)
    assert review and review.step_count == 2 and review.state == 'running'
    return db, raw, args, ctx, review, payload


def discard(db, review):
    return store.retire_missing_branch_run(db, session_id=review.session_id, run_id=review.run_id,
                                           expected_signature=review.signature)


def test_explicit_retirement_never_certifies_success_and_allows_new_review(missing):
    db, raw, args, ctx, review, _ = missing
    sid, run = review.session_id, review.run_id
    assert store.stage_branch_preview(db, raw, session_id=sid, goal=args['goal']) is None
    assert store.read_branch_run(db, raw, **ctx) is None
    assert store.finalize_branch_run(db, raw, **ctx, expected_tail='0' * 64) is None
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: discard(db, review), range(8)))
    assert sum(results) == 1
    assert db.get_desktop_run(sid, run)['state'] == 'stopped'
    assert db.get_desktop_run(sid, run)['graph_json'] is None
    assert store.read_branch_finalization(db, raw, **ctx) is None
    assert store.review_missing_branch_run(db, session_id=sid, run_id=run) is None
    with db._lock, db._connect() as con:
        assert [r[0] for r in con.execute('SELECT state FROM desktop_run_steps WHERE run_id=? ORDER BY step', (run,))] == ['unknown', 'unknown']
    assert store.stage_branch_preview(db, raw, session_id=sid, goal=args['goal'])


@pytest.mark.parametrize('change', ['payload', 'corrupt_payload', 'projection', 'graph', 'state', 'kind', 'session'])
def test_retirement_rejects_changed_snapshot(missing, change):
    db, raw, args, ctx, review, payload = missing
    sid, run = review.session_id, review.run_id
    other = db.create_session('hammer')
    with db._lock, db._connect() as con:
        if change in {'payload', 'corrupt_payload'}:
            con.execute('INSERT INTO desktop_run_payloads(run_id,payload) VALUES(?,?)',
                        (run, payload if change == 'payload' else b'corrupt'))
        elif change == 'projection':
            con.execute("UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=1", (run,))
        elif change == 'graph':
            con.execute('UPDATE desktop_runs SET graph_json=NULL WHERE id=?', (run,))
        elif change == 'state':
            con.execute("UPDATE desktop_runs SET state='unverified' WHERE id=?", (run,))
        elif change == 'kind':
            con.execute("UPDATE desktop_runs SET kind='general' WHERE id=?", (run,))
        else:
            con.execute('UPDATE desktop_runs SET session_id=? WHERE id=?', (other, run))
    assert not discard(db, review)
    if change in {'payload', 'corrupt_payload', 'kind', 'session'}:
        assert store.review_missing_branch_run(db, session_id=sid, run_id=run) is None
    else:
        assert store.review_missing_branch_run(db, session_id=sid, run_id=run).signature != review.signature


@pytest.mark.parametrize('change', ['reopen', 'reunlock', 'revoke', 'private'])
def test_retirement_requires_current_profile_and_consent(missing, change):
    db, _, _, _, review, _ = missing
    target = db
    if change == 'reopen':
        target = ChatDB(db.path, memory_security=db._memory_security)
    elif change == 'reunlock':
        db._memory_security.unlock_with_password('synthetic goal store password')
    elif change == 'revoke':
        db.update_session(review.session_id, memory_enabled=False)
        db.update_session(review.session_id, memory_enabled=True)
    else:
        db.update_session(review.session_id, is_private=True)
    try:
        assert not discard(target, review)
    finally:
        if target is not db:
            target.close()


def test_retirement_transaction_rolls_back_if_projection_update_fails(missing):
    db, _, _, _, review, _ = missing
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER reject_retirement BEFORE UPDATE ON desktop_run_steps BEGIN SELECT RAISE(ABORT, 'rollback'); END")
    assert not discard(db, review)
    assert store.review_missing_branch_run(db, session_id=review.session_id, run_id=review.run_id) == review
    with db._lock, db._connect() as con:
        con.execute('DROP TRIGGER reject_retirement')
    assert discard(db, review)
