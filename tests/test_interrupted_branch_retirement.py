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


def damage_tag(db, run_id):
    with db._lock, db._connect() as con:
        data = con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (run_id,)).fetchone()[0]
        data = data[:-1] + bytes([data[-1] ^ 1])
        con.execute('UPDATE desktop_run_payloads SET payload=? WHERE run_id=?', (data, run_id))
        return data


def quarantine(db, review, current=True):
    return runner.quarantine_reviewed_branch(db, session_id=review.session_id, run_id=review.run_id,
        expected_signature=review.signature, is_current=lambda: current)


def test_quarantine_keeps_bytes_and_never_verifies(interrupted):
    db, plan, ctx, _, original = interrupted
    sid = original.session_id
    assert runner.review_quarantine(db, session_id=sid) is None
    data = damage_tag(db, original.run_id)
    review = runner.review_quarantine(db, session_id=sid)
    assert review and not retire(db, review) and not quarantine(db, original)
    assert not quarantine(db, review, current=False)
    assert runner._SLOT.acquire(blocking=False)
    try:
        assert not quarantine(db, review)
        assert runner.review_quarantine(db, session_id=sid) is None
    finally:
        runner._SLOT.release()
    assert quarantine(db, review)
    assert not quarantine(db, review)
    with db._lock, db._connect() as con:
        assert con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (review.run_id,)).fetchone()[0] == data
        assert tuple(con.execute('SELECT state,graph_json FROM desktop_runs WHERE id=?',
                                 (review.run_id,)).fetchone()) == ('stopped', None)
        assert [row[0] for row in con.execute('SELECT state FROM desktop_run_steps WHERE run_id=?',
                                               (review.run_id,))] == ['unknown', 'unknown']
    assert store.read_branch_finalization(db, plan, **ctx) is None
    assert store.read_branch_run(db, plan, **ctx) is None


@pytest.mark.parametrize('change', ['bytes', 'projection', 'rollback', 'format', 'oversize', 'missing'])
def test_quarantine_rechecks_snapshot(interrupted, change):
    db, _, _, _, original = interrupted
    rid = original.run_id
    data = damage_tag(db, rid)
    review = runner.review_quarantine(db, session_id=original.session_id)
    assert review
    with db._lock, db._connect() as con:
        if change == 'projection':
            con.execute("UPDATE desktop_run_steps SET state='unknown' WHERE run_id=?", (rid,))
        elif change == 'rollback':
            con.execute("CREATE TRIGGER reject_stop BEFORE UPDATE ON desktop_run_steps BEGIN SELECT RAISE(ABORT, 'rollback'); END")
        elif change == 'missing':
            con.execute('DELETE FROM desktop_run_payloads WHERE run_id=?', (rid,))
        else:
            changed = {'format': b'x'*64, 'oversize': data + bytes(33000), 'bytes': data+b'x'}[change]
            con.execute('UPDATE desktop_run_payloads SET payload=? WHERE run_id=?', (changed, rid))
    assert not quarantine(db, review)
    assert db.get_desktop_run(original.session_id, rid)['state'] == review.state
    if change in ('format', 'oversize', 'missing'):
        assert runner.review_quarantine(db, session_id=original.session_id) is None
    if change == 'rollback':
        assert runner.review_quarantine(db, session_id=original.session_id) == review


@pytest.mark.parametrize('action', ['delete', 'revoke', 'private'])
def test_quarantined_bytes_follow_privacy_deletion(interrupted, action):
    db, _, _, _, original = interrupted
    sid = original.session_id
    damage_tag(db, original.run_id)
    assert quarantine(db, runner.review_quarantine(db, session_id=sid))
    if action == 'delete':
        db.delete_session(sid)
    elif action == 'private':
        db.update_session(sid, is_private=True)
    else:
        db.update_session(sid, memory_enabled=False)
    with db._lock, db._connect() as con:
        assert con.execute('SELECT 1 FROM desktop_run_payloads WHERE run_id=?',
                           (original.run_id,)).fetchone() is None


def test_only_state_mismatch_can_be_stopped_without_repair(interrupted):
    db, plan, ctx, _, original = interrupted
    sid, rid = original.session_id, original.run_id
    with db._lock, db._connect() as con:
        payload = con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (rid,)).fetchone()[0]
        con.execute("UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=1", (rid,))
    assert not retire(db, original)
    assert store.read_branch_run(db, plan, **ctx) is None
    assert runner.review_interrupted_branch(db, session_id=sid) is None
    review = runner.review_quarantine(db, session_id=sid)
    assert review and review.state_mismatch
    assert not quarantine(db, review, current=False)
    with db._lock, db._connect() as con:
        con.execute("UPDATE desktop_run_steps SET state='unknown' WHERE run_id=? AND step=1", (rid,))
    assert not quarantine(db, review)
    fresh = runner.review_quarantine(db, session_id=sid)
    assert fresh and fresh.signature != review.signature
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(lambda _: quarantine(db, fresh), range(8))) == 1
    assert store.read_branch_finalization(db, plan, **ctx) is None
    with db._lock, db._connect() as con:
        assert con.execute('SELECT payload FROM desktop_run_payloads WHERE run_id=?', (rid,)).fetchone()[0] == payload
        assert tuple(con.execute('SELECT state,graph_json FROM desktop_runs WHERE id=?', (rid,)).fetchone()) == ('stopped', None)
        assert [row[0] for row in con.execute('SELECT state FROM desktop_run_steps WHERE run_id=?',
                                              (rid,))] == ['unknown', 'unknown']
    assert store.stage_branch_preview(db, plan, session_id=sid, goal=ctx['goal'])


@pytest.mark.parametrize('change', [
    "UPDATE desktop_runs SET state='unverified' WHERE id=?",
    "UPDATE desktop_runs SET graph_json='[]' WHERE id=?",
    "DELETE FROM desktop_run_steps WHERE run_id=? AND step=2",
    "UPDATE desktop_run_steps SET tool='other' WHERE run_id=? AND step=2",
    "UPDATE desktop_run_steps SET state='invalid' WHERE run_id=? AND step=2",
])
def test_step_state_disagreement_never_masks_other_damage(interrupted, change):
    db, _, _, _, original = interrupted
    with db._lock, db._connect() as con:
        con.execute("UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=1", (original.run_id,))
        con.execute(change, (original.run_id,))
    assert runner.review_quarantine(db, session_id=original.session_id) is None
    assert runner.review_interrupted_branch(db, session_id=original.session_id) is None
    assert not retire(db, original)
