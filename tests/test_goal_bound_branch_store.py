from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor

import pytest

from yaa_lite.agent.task_contract import branch_goal_sha256, goal_contract_for_steps
from yaa_lite.storage import branch_receipt_store as store
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.db import ChatDB


@pytest.fixture
def context(tmp_path):
    security = SecurityManager(tmp_path / 'security')
    security.setup('synthetic goal store password')
    db = ChatDB(tmp_path / 'assistant.sqlite3', memory_security=security)
    raw = {'steps': [
        dict(id='a', tool='app_status', arguments={}, depends_on=[]),
        dict(id='b', tool='app_status', arguments={}, depends_on=['a'],
             when={'step_outcome': {'step_id': 'a', 'equals': 'returned'}}),
    ]}
    goal = goal_contract_for_steps('Private goal', ('b',), constraints=('read only',))
    sid = db.create_session('hammer')
    preview = store.stage_branch_preview(db, raw, session_id=sid, goal=goal)
    assert preview and preview['goal_sha256'] == branch_goal_sha256(raw, goal)
    args = dict(session_id=sid, approved_sha256=preview['plan_sha256'], goal=goal,
                approved_goal_sha256=preview['goal_sha256'])
    yield db, raw, preview, args
    db.close()


def claim(db, preview, args):
    return store.claim_branch_preview(db, preview_id=preview['preview_id'], **args)


def test_goal_claim_and_run_reject_legacy_and_wrong_goal(context):
    db, raw, preview, args = context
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


def test_goal_claim_transaction_and_consent_revocation(context):
    db, raw, preview, args = context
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


def test_goal_bound_claim_cannot_upgrade_legacy_preview(context):
    db, raw, _, args = context
    legacy = store.stage_branch_preview(db, raw, session_id=args['session_id'])
    assert legacy and claim(db, legacy, args) is None
    legacy_args = {k: v for k, v in args.items() if k not in ('goal', 'approved_goal_sha256')}
    run, _ = claim(db, legacy, legacy_args)
    assert store.read_branch_run(db, raw, **dict(args, run_id=run)) is None


def test_goal_bound_complete_chain_reopens_without_certifying_success(context):
    db, raw, preview, args = context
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
