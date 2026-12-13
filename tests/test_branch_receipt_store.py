from concurrent.futures import ThreadPoolExecutor

import pytest

from yaa_lite.agent.read_branch_plan import branch_plan_sha256
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.branch_receipt_store import append_branch_receipt, read_branch_run, start_branch_run
from yaa_lite.storage.db import ChatDB


@pytest.fixture
def profile(tmp_path):
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic receipt store password")
    db = ChatDB(tmp_path / "assistant.sqlite3", memory_security=security)
    yield db, security
    db.close()


def plan():
    def step(key, deps=(), **extra):
        return dict(id=key, tool="app_status", arguments={}, depends_on=list(deps), **extra)
    return {"steps": [step("a"), step("b", ["a"], when={"step_outcome": {"step_id": "a", "equals": "returned"}})]}


def start(db):
    raw = plan()
    ctx = dict(session_id=db.create_session("hammer"), approved_sha256=branch_plan_sha256(raw))
    run = start_branch_run(db, raw, **ctx)
    assert run is not None
    return raw, dict(**ctx, run_id=run)


def append(db, raw, ctx, state, step="a", tail=None):
    return append_branch_receipt(db, raw, **ctx, expected_tail=tail, step_id=step, state=state)


def test_reopen_and_projection(profile):
    db, security = profile
    raw, ctx = start(db)
    assert read_branch_run(db, raw, **ctx) == ((), "incomplete")
    pending = append(db, raw, ctx, "pending")
    assert pending
    assert read_branch_run(db, raw, **ctx) == ((pending,), "pending")
    assert append(db, raw, ctx, "returned") is None  # stale CAS
    assert append(db, raw, ctx, "returned", step="b", tail=pending.sha256) is None
    returned = append(db, raw, ctx, "rejected", tail=pending.sha256)
    skipped = append(db, raw, ctx, "skipped_condition", step="b", tail=returned.sha256)
    assert skipped
    path = db.path
    db.close()
    reopened = ChatDB(path, memory_security=security)
    try:
        assert read_branch_run(reopened, raw, **ctx) == ((pending, returned, skipped), "complete")
        assert reopened.get_desktop_run(ctx["session_id"], ctx["run_id"])["state"] != "done"
        assert append(reopened, raw, ctx, "pending", step="b", tail=skipped.sha256) is None
    finally:
        reopened.close()


def test_generic_ledger_cannot_modify_branch(profile):
    db, _ = profile
    raw, ctx = start(db)
    run = ctx["run_id"]
    pending = append(db, raw, ctx, "pending")
    assert not db.checkpoint_desktop_step(run, 1, "app_status", "returned")
    assert not db.resolve_desktop_step(ctx["session_id"], run, 1, "completed")
    db.finish_desktop_run(run, "done")
    assert read_branch_run(db, raw, **ctx) == ((pending,), "pending")
    unknown = append(db, raw, ctx, "unknown", tail=pending.sha256)
    assert unknown
    assert read_branch_run(db, raw, **ctx) == ((pending, unknown), "unverified")
    assert not db.resolve_desktop_step(ctx["session_id"], run, 1, "completed")
    assert append(db, raw, ctx, "returned", tail=unknown.sha256) is None


def test_concurrent_append_only_one_wins(profile):
    db, _ = profile
    raw, ctx = start(db)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: append(db, raw, ctx, "pending"), range(16)))
    assert sum(value is not None for value in results) == 1
    assert len(read_branch_run(db, raw, **ctx)[0]) == 1


@pytest.mark.parametrize("change", ["stale_payload", "projection", "missing", "wrong_session", "wrong_digest"])
def test_tamper_and_stale_data_fail_closed(profile, change):
    db, _ = profile
    raw, ctx = start(db)
    with db._lock, db._connect() as con:
        original = con.execute("SELECT payload FROM desktop_run_payloads WHERE run_id=?", (ctx["run_id"],)).fetchone()[0]
    pending = append(db, raw, ctx, "pending")
    assert pending
    with db._lock, db._connect() as con:
        if change == "stale_payload":
            con.execute("UPDATE desktop_run_payloads SET payload=? WHERE run_id=?", (original, ctx["run_id"]))
        elif change == "projection":
            con.execute("UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=1", (ctx["run_id"],))
        elif change == "missing":
            con.execute("DELETE FROM desktop_run_payloads WHERE run_id=?", (ctx["run_id"],))
    if change == "wrong_session":
        ctx["session_id"] = db.create_session("hammer")
    elif change == "wrong_digest":
        ctx["approved_sha256"] = "0" * 64
    assert read_branch_run(db, raw, **ctx) is None
    assert append(db, raw, ctx, "returned", tail=pending.sha256) is None


@pytest.mark.parametrize("change", ["private", "memory", "delete"])
def test_consent_revocation(profile, change):
    db, _ = profile
    raw, ctx = start(db)
    if change == "private":
        db.update_session(ctx["session_id"], is_private=True)
    elif change == "memory":
        db.update_session(ctx["session_id"], memory_enabled=False)
        db.update_session(ctx["session_id"], memory_enabled=True)
    else:
        db.delete_session(ctx["session_id"])
    assert read_branch_run(db, raw, **ctx) is None
    assert append(db, raw, ctx, "pending") is None


def test_rollback_if_payload_write_fails(profile):
    db, _ = profile
    raw, ctx = start(db)
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER reject_payload BEFORE UPDATE ON desktop_run_payloads "
                    "BEGIN SELECT RAISE(ABORT, 'test rollback'); END")
    assert append(db, raw, ctx, "pending") is None
    assert read_branch_run(db, raw, **ctx) == ((), "incomplete")


def test_no_duplicate_or_unapproved_or_locked_creation(profile):
    db, security = profile
    raw, ctx = start(db)
    start_ctx = {key: value for key, value in ctx.items() if key != "run_id"}
    assert start_branch_run(db, raw, **start_ctx) is None
    assert start_branch_run(db, raw, session_id=db.create_session("hammer"), approved_sha256="0" * 64) is None
    security._master_key = None
    assert read_branch_run(db, raw, **ctx) is None
    assert append(db, raw, ctx, "pending") is None
    security.unlock_with_password("synthetic receipt store password")


def test_retirement_never_certifies_success_or_replays(profile):
    from yaa_lite.storage.branch_receipt_store import retire_branch_run
    db, _ = profile
    raw, ctx = start(db)
    pending = append(db, raw, ctx, "pending")
    assert pending
    assert not retire_branch_run(db, raw, **ctx, expected_tail=pending.sha256)
    unknown = append(db, raw, ctx, "unknown", tail=pending.sha256)
    assert unknown
    assert not retire_branch_run(db, raw, **ctx, expected_tail=pending.sha256)
    assert retire_branch_run(db, raw, **ctx, expected_tail=unknown.sha256)
    stored = db.get_desktop_run(ctx["session_id"], ctx["run_id"])
    assert stored["state"] == "stopped"
    assert stored["graph_json"] is None
    assert not db.desktop_run_checkpoint(ctx["session_id"], ctx["run_id"])["has_resume_payload"]
    assert read_branch_run(db, raw, **ctx) is None
    assert append(db, raw, ctx, "returned", tail=unknown.sha256) is None
    assert not retire_branch_run(db, raw, **ctx, expected_tail=unknown.sha256)
    fresh = start_branch_run(db, raw, session_id=ctx["session_id"], approved_sha256=ctx["approved_sha256"])
    assert fresh and fresh != ctx["run_id"]


def test_retirement_rolls_back_if_payload_delete_fails(profile):
    from yaa_lite.storage.branch_receipt_store import retire_branch_run
    db, _ = profile
    raw, ctx = start(db)
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER reject_retirement BEFORE DELETE ON desktop_run_payloads "
                    "BEGIN SELECT RAISE(ABORT, 'test rollback'); END")
    assert not retire_branch_run(db, raw, **ctx, expected_tail=None)
    assert read_branch_run(db, raw, **ctx) == ((), "incomplete")


def test_branch_reads_do_not_hide_real_mutation_or_require_write_reconciliation(profile):
    db, _ = profile
    raw, ctx = start(db)
    session = ctx["session_id"]
    assert append(db, raw, ctx, "pending")
    assert db.unresolved_desktop_mutation(session) is None
    assert db.desktop_run_checkpoint(session, ctx["run_id"])["uncertain_step"] is None
    assert db.desktop_recovery_queue(session)[0]["uncertain_step"] is None
    run = db.start_desktop_run(session)
    assert db.checkpoint_desktop_step(run, 1, "app_status", "pending")
    assert db.unresolved_desktop_mutation(session)["run_id"] == run
    assert db.desktop_run_checkpoint(session, run)["uncertain_step"] == 1
    assert db.resolve_desktop_step(session, run, 1, "not_done")
    assert db.unresolved_desktop_mutation(session) is None
