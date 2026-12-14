"""Transactional, non-dispatching adapter for conditional read receipts.

Uses the existing desktop run ledger and encrypted payload table. The caller
must obtain the plan digest from a trusted owner-approved preview; this adapter
neither approves nor dispatches a plan. Whole-profile rollback is out of scope.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re
import secrets
import sqlite3
import time

from ..agent.read_branch_payload import (
    open_branch_receipts, seal_branch_receipts,
    open_goal_bound_branch_receipts, seal_goal_bound_branch_receipts,
)
from ..agent.task_contract import GoalContract, branch_goal_sha256
from ..agent.read_branch_plan import branch_plan_sha256, normalize_branch_plan
from ..agent.read_branch_receipt import next_branch_receipt, validate_branch_receipts
from ..security.manager import SecurityError

KIND = "app_read_branch"
PREVIEW_KIND = "approve_app_read_branch"
_PREVIEW_ID = re.compile(r"[0-9a-f]{32}")
_PREVIEW_TTL_NS = 15 * 60 * 10**9


def _identity(value):
    return type(value) is int and 1 <= value < 2**63


def _plan(arguments, approved_sha256):
    steps = normalize_branch_plan(arguments)
    if not any("when" in step or "join" in step for step in steps):
        raise ValueError("Not a conditional plan")
    if type(approved_sha256) is not str or branch_plan_sha256(arguments) != approved_sha256:
        raise ValueError("Approved plan digest mismatch")
    encoded = json.dumps(list(steps), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return steps, encoded


def _projection(steps, receipts):
    states = {receipt.step_id: receipt.state for receipt in receipts}
    return [(i, step["tool"], states.get(step["id"], "planned")) for i, step in enumerate(steps, 1)]


def _goal_binding(arguments, goal, approved_goal_sha256):
    if goal is None and approved_goal_sha256 is None:
        return {}
    if (type(goal) is not GoalContract or type(approved_goal_sha256) is not str
            or branch_goal_sha256(arguments, goal) != approved_goal_sha256):
        raise ValueError("Approved goal binding mismatch")
    return {"goal": goal, "approved_goal_sha256": approved_goal_sha256}


class _StepStateMismatch(ValueError):
    """Only the projected step states disagree with the verified receipts."""


def _load(con, security, arguments, session_id, run_id, approved_sha256, binding=None):
    steps, encoded = _plan(arguments, approved_sha256)
    row = con.execute(
        "SELECT r.graph_json,r.state,p.payload FROM desktop_runs r "
        "JOIN sessions s ON s.id=r.session_id JOIN desktop_run_payloads p ON p.run_id=r.id "
        "WHERE r.id=? AND r.session_id=? AND r.kind=? AND s.is_private=0 AND s.memory_enabled=1",
        (run_id, session_id, KIND),
    ).fetchone()
    if row is None or row["graph_json"] != encoded:
        raise ValueError("Conditional run is missing or mismatched")
    binding = binding or {}
    opener = open_goal_bound_branch_receipts if binding else open_branch_receipts
    receipts = opener(security, arguments, session_id=session_id, run_id=run_id,
                      approved_sha256=approved_sha256, payload=row["payload"], **binding)
    status = validate_branch_receipts(arguments, run_id=run_id, approved_sha256=approved_sha256,
                                      receipts=receipts)
    if row["state"] != ("unverified" if status == "unverified" else "running"):
        raise ValueError("Conditional run state mismatch")
    projection = [tuple(item) for item in con.execute(
        "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step LIMIT 6", (run_id,))]
    expected = _projection(steps, receipts)
    if projection != expected:
        if [item[:2] for item in projection] == [item[:2] for item in expected]:
            raise _StepStateMismatch("Conditional run step state mismatch")
        raise ValueError("Conditional run projection mismatch")
    return steps, receipts, status


def _insert_branch_run(con, security, arguments, session_id, approved_sha256, steps, encoded, binding=None):
    if con.execute("SELECT 1 FROM desktop_runs WHERE session_id=? AND kind=? "
                   "AND state IN ('running','unverified')", (session_id, KIND)).fetchone():
        return None
    cursor = con.execute(
        "INSERT INTO desktop_runs(session_id,kind,started_at,graph_json) "
        "SELECT id,?,CURRENT_TIMESTAMP,? FROM sessions WHERE id=? AND is_private=0 AND memory_enabled=1",
        (KIND, encoded, session_id),
    )
    if not cursor.rowcount:
        return None
    run_id = cursor.lastrowid
    binding = binding or {}
    sealer = seal_goal_bound_branch_receipts if binding else seal_branch_receipts
    payload = sealer(security, arguments, session_id=session_id, run_id=run_id,
                     approved_sha256=approved_sha256, receipts=(), **binding)
    con.executemany("INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,?)",
                    ((run_id, *item) for item in _projection(steps, ())))
    con.execute("INSERT INTO desktop_run_payloads(run_id,payload) VALUES(?,?)", (run_id, payload))
    if not security.unlocked:
        raise SecurityError("Profile locked during receipt creation")
    return run_id


def start_branch_run(db, arguments, *, session_id: int, approved_sha256: str) -> int | None:
    """Low-level test/adapter entry point, not a source of approval authority.

    A controller must use claim_branch_preview instead of directly calling this.
    """
    security = db._memory_security
    if not _identity(session_id) or security is None or not security.unlocked:
        return None
    try:
        steps, encoded = _plan(arguments, approved_sha256)
        with db._lock, db._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            return _insert_branch_run(con, security, arguments, session_id, approved_sha256, steps, encoded)
    except (SecurityError, ValueError, sqlite3.Error):
        return None


def stage_branch_preview(db, arguments, *, session_id: int, goal: GoalContract | None = None):
    """Persist one encrypted, non-dispatching preview with a fresh identity.

    The caller must present the returned exact normalized plan to the owner;
    the identifier is only a correlation token, never authorization by itself.
    Do not present another preview or call the claim path automatically.
    """
    security = db._memory_security
    if not _identity(session_id) or security is None or not security.unlocked:
        return None
    try:
        digest = branch_plan_sha256(arguments)
        steps, _ = _plan(arguments, digest)
        preview = {"preview_id": secrets.token_hex(16), "plan_sha256": digest,
                   "plan": {"steps": list(steps)}}
        if goal is not None:
            if type(goal) is not GoalContract:
                return None
            preview["goal_sha256"] = branch_goal_sha256(arguments, goal)
            preview["goal"] = json.loads(json.dumps(asdict(goal), ensure_ascii=False))
        envelope = {**preview, "db_epoch": db._branch_preview_epoch,
                    "unlock_generation": security.unlock_generation,
                    "issued_ns": time.monotonic_ns()}
        with db._lock, db._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if db._owner_note_policy(con) != (True, True) or not con.execute(
                "SELECT 1 FROM sessions WHERE id=? AND is_private=0 AND memory_enabled=1", (session_id,)
            ).fetchone():
                return None
            if con.execute("SELECT 1 FROM desktop_runs WHERE session_id=? AND kind=? "
                           "AND state IN ('running','unverified')", (session_id, KIND)).fetchone():
                return None
            # No model-controlled summary or approval text is stored. The
            # controller renders the exact normalized plan itself.
            stored = db._encrypt_pending_action(session_id, PREVIEW_KIND, envelope, "Conditional read preview")
            con.execute("INSERT INTO pending_actions(session_id,tool_name,arguments_json,summary) VALUES(?,?,?,'') "
                        "ON CONFLICT(session_id) DO UPDATE SET tool_name=excluded.tool_name, "
                        "arguments_json=excluded.arguments_json,summary='',created_at=CURRENT_TIMESTAMP",
                        (session_id, PREVIEW_KIND, stored))
            if not security.unlocked or security.unlock_generation != envelope["unlock_generation"]:
                raise SecurityError("Profile changed during preview")
            return preview
    except (SecurityError, ValueError, sqlite3.Error):
        return None


@dataclass(frozen=True)
class ReviewedBranchClaim:
    session_id: int
    run_id: int
    arguments: dict
    approved_sha256: str
    goal: GoalContract
    approved_goal_sha256: str


def claim_reviewed_branch_preview(db, *, session_id: int, expected_signature: str) -> ReviewedBranchClaim | None:
    """Consume the exact goal-bearing review shown by a trusted local owner UI.

    The caller must have received an explicit click for this session and the
    displayed signature. This is not a public/model tool or dispatch authority.
    All plan/goal inputs come from the authenticated row, never the callback.
    """
    if type(expected_signature) is not str or not re.fullmatch(r"[0-9a-f]{64}", expected_signature):
        return None
    return _claim_branch_preview(db, session_id=session_id, reviewed_signature=expected_signature)


def claim_branch_preview(db, *, session_id: int, preview_id: str, approved_sha256: str,
                         goal: GoalContract | None = None, approved_goal_sha256: str | None = None):
    """Low-level non-dispatching adapter; not the trusted reviewed-click path."""
    return _claim_branch_preview(db, session_id=session_id, preview_id=preview_id,
                                 approved_sha256=approved_sha256, goal=goal,
                                 approved_goal_sha256=approved_goal_sha256)


def _claim_branch_preview(db, *, session_id: int, preview_id=None, approved_sha256=None,
                          goal=None, approved_goal_sha256=None, reviewed_signature=None):
    """Atomically consume exactly one presented preview and create its run.

    Call only in response to explicit owner approval of this preview identity
    and digest. A stale, replaced, cancelled or already consumed preview cannot
    authorize another run. No tool dispatch occurs in this function.
    """
    security = db._memory_security
    if not _identity(session_id) or security is None or not security.unlocked:
        return None
    if reviewed_signature is None and (type(preview_id) is not str or not _PREVIEW_ID.fullmatch(preview_id)
                                       or type(approved_sha256) is not str):
        return None
    try:
        with db._lock, db._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if db._owner_note_policy(con) != (True, True):
                return None
            row = con.execute("SELECT p.* FROM pending_actions p JOIN sessions s ON s.id=p.session_id "
                              "WHERE p.session_id=? AND p.tool_name=? AND s.is_private=0 AND s.memory_enabled=1",
                              (session_id, PREVIEW_KIND)).fetchone()
            if row is None or type(row["arguments_json"]) is not bytes:
                return None
            payload = json.loads(security.decrypt(row["arguments_json"], db._pending_action_aad(session_id, PREVIEW_KIND)))
            if (type(payload) is not dict or set(payload) != {"arguments", "summary"}
                    or payload["summary"] != "Conditional read preview"):
                return None
            preview = payload["arguments"]
            if reviewed_signature is not None:
                from ..review_voice_v270 import pending_signature

                pending = dict(row)
                pending.pop("arguments_json")
                pending.update(payload)
                if pending_signature(pending) != reviewed_signature or type(preview) is not dict:
                    return None
                raw_goal = preview.get("goal")
                if (type(raw_goal) is not dict
                        or set(raw_goal) != {"goal_id", "outcome", "success_criteria", "constraints", "privacy_scope"}
                        or type(raw_goal["success_criteria"]) is not list or type(raw_goal["constraints"]) is not list):
                    return None
                goal = GoalContract(raw_goal["goal_id"], raw_goal["outcome"], tuple(raw_goal["success_criteria"]),
                                    tuple(raw_goal["constraints"]), raw_goal["privacy_scope"])
                preview_id = preview.get("preview_id")
                approved_sha256 = preview.get("plan_sha256")
                approved_goal_sha256 = preview.get("goal_sha256")
                if (type(preview_id) is not str or not _PREVIEW_ID.fullmatch(preview_id)
                        or type(approved_sha256) is not str or type(approved_goal_sha256) is not str):
                    return None
            fields = {"preview_id", "plan_sha256", "plan", "db_epoch", "unlock_generation", "issued_ns"}
            if goal is not None or approved_goal_sha256 is not None:
                fields |= {"goal", "goal_sha256"}
            if (type(preview) is not dict or set(preview) != fields
                    or preview["preview_id"] != preview_id or preview["plan_sha256"] != approved_sha256
                    or preview["db_epoch"] != db._branch_preview_epoch
                    or preview["unlock_generation"] != security.unlock_generation
                    or type(preview["issued_ns"]) is not int
                    or not 0 <= time.monotonic_ns() - preview["issued_ns"] <= _PREVIEW_TTL_NS):
                return None
            arguments = preview["plan"]
            steps, encoded = _plan(arguments, approved_sha256)
            binding = _goal_binding(arguments, goal, approved_goal_sha256)
            if binding and (preview["goal_sha256"] != approved_goal_sha256
                            or preview["goal"] != json.loads(json.dumps(asdict(goal), ensure_ascii=False))):
                return None
            run_id = _insert_branch_run(con, security, arguments, session_id, approved_sha256, steps, encoded, binding)
            if run_id is None:
                return None
            cursor = con.execute("DELETE FROM pending_actions WHERE session_id=? AND tool_name=? AND arguments_json=?",
                                 (session_id, PREVIEW_KIND, row["arguments_json"]))
            if (cursor.rowcount != 1 or not security.unlocked
                    or preview["unlock_generation"] != security.unlock_generation):
                raise ValueError("Preview consumption rejected")
            if reviewed_signature is not None:
                return ReviewedBranchClaim(session_id, run_id, arguments, approved_sha256, goal, approved_goal_sha256)
            return run_id, arguments
    except (SecurityError, ValueError, TypeError, UnicodeError, RecursionError, sqlite3.Error):
        return None


def read_branch_run(db, arguments, *, session_id: int, run_id: int, approved_sha256: str,
                    goal: GoalContract | None = None, approved_goal_sha256: str | None = None):
    """Read an authenticated prefix, not permission to resume a pending action."""
    security = db._memory_security
    if not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked:
        return None
    try:
        with db._lock, db._connect() as con:
            con.execute("BEGIN")
            binding = _goal_binding(arguments, goal, approved_goal_sha256)
            _, receipts, status = _load(con, security, arguments, session_id, run_id, approved_sha256, binding)
            if not security.unlocked:
                return None
            return receipts, status
    except (SecurityError, ValueError, sqlite3.Error):
        return None


def append_branch_receipt(db, arguments, *, session_id: int, run_id: int, approved_sha256: str,
                          expected_tail: str | None, step_id: str, state: str,
                          goal: GoalContract | None = None, approved_goal_sha256: str | None = None):
    """Compare-and-append a single event and its projection in one transaction."""
    security = db._memory_security
    if not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked:
        return None
    if expected_tail is not None and type(expected_tail) is not str:
        return None
    try:
        with db._lock, db._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            binding = _goal_binding(arguments, goal, approved_goal_sha256)
            steps, receipts, status = _load(con, security, arguments, session_id, run_id, approved_sha256, binding)
            if status in {"complete", "unverified"} or expected_tail != (receipts[-1].sha256 if receipts else None):
                return None
            receipt = next_branch_receipt(arguments, run_id=run_id, approved_sha256=approved_sha256,
                                          receipts=receipts, state=state)
            if type(step_id) is not str or receipt.step_id != step_id:
                return None
            updated = (*receipts, receipt)
            sealer = seal_goal_bound_branch_receipts if binding else seal_branch_receipts
            payload = sealer(security, arguments, session_id=session_id, run_id=run_id,
                             approved_sha256=approved_sha256, receipts=updated, **binding)
            for old, new in zip(_projection(steps, receipts), _projection(steps, updated)):
                if old != new:
                    cursor = con.execute("UPDATE desktop_run_steps SET state=? WHERE run_id=? AND step=? "
                                         "AND tool=? AND state=?", (new[2], run_id, *old))
                    if cursor.rowcount != 1:
                        raise ValueError("Receipt projection update rejected")
            cursor = con.execute("UPDATE desktop_run_payloads SET payload=? WHERE run_id=?", (payload, run_id))
            if cursor.rowcount != 1:
                raise ValueError("Receipt payload update rejected")
            if state == "unknown":
                con.execute("UPDATE desktop_runs SET state='unverified',finished_at=CURRENT_TIMESTAMP WHERE id=?",
                            (run_id,))
            if not security.unlocked:
                raise SecurityError("Profile locked during receipt append")
            # A terminal prefix alone is NOT proof of goal satisfaction. Leave
            # finalization to the future approved controller integration.
            return receipt
    except (SecurityError, ValueError, sqlite3.Error):
        return None


def retire_branch_run(db, arguments, *, session_id: int, run_id: int, approved_sha256: str,
                      expected_tail: str | None, goal: GoalContract | None = None,
                      approved_goal_sha256: str | None = None) -> bool:
    """Retire an authenticated read-only run without certifying goal success.

    Only the future trusted controller may call this after explicit owner
    cancellation or retirement and after ensuring no dispatcher is active.
    A pending event must first be reconciled to unknown; this never retries it.
    Payload removal prevents the retired prefix from being resumed by this API.
    """
    security = db._memory_security
    if not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked:
        return False
    if expected_tail is not None and type(expected_tail) is not str:
        return False
    try:
        with db._lock, db._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            binding = _goal_binding(arguments, goal, approved_goal_sha256)
            _, receipts, status = _load(con, security, arguments, session_id, run_id, approved_sha256, binding)
            if status == "pending" or expected_tail != (receipts[-1].sha256 if receipts else None):
                return False
            cursor = con.execute("UPDATE desktop_runs SET state='stopped',finished_at=CURRENT_TIMESTAMP,graph_json=NULL "
                                 "WHERE id=? AND session_id=? AND kind=? AND state IN ('running','unverified')",
                                 (run_id, session_id, KIND))
            if cursor.rowcount != 1:
                raise ValueError("Conditional run retirement rejected")
            cursor = con.execute("DELETE FROM desktop_run_payloads WHERE run_id=?", (run_id,))
            if cursor.rowcount != 1:
                raise ValueError("Conditional payload retirement rejected")
            if not security.unlocked:
                raise SecurityError("Profile locked during retirement")
            return True
    except (SecurityError, ValueError, sqlite3.Error):
        return False


def finalize_branch_run(db, arguments, *, session_id: int, run_id: int, approved_sha256: str,
                        expected_tail: str, goal: GoalContract, approved_goal_sha256: str):
    """Commit terminal outcome and encrypted criterion evidence together, without dispatch.

    Only a trusted controller may call this after its approved run has stopped
    dispatching. Neither SQL state nor a complete receipt chain alone proves success.
    """
    from ..agent.read_branch_finalization import seal_branch_finalization

    security = db._memory_security
    if (not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked
            or type(expected_tail) is not str):
        return None
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if db._owner_note_policy(con) != (True, True):
                return None
            binding = _goal_binding(arguments, goal, approved_goal_sha256)
            if not binding:
                return None
            _, receipts, status = _load(con, security, arguments, session_id, run_id, approved_sha256, binding)
            if status != "complete" or not receipts or expected_tail != receipts[-1].sha256:
                return None
            payload, outcome, evidence = seal_branch_finalization(
                security, arguments, session_id=session_id, run_id=run_id,
                approved_sha256=approved_sha256, receipts=receipts, **binding)
            updated = con.execute("UPDATE desktop_run_payloads SET payload=? WHERE run_id=?", (payload, run_id))
            if updated.rowcount != 1:
                raise ValueError("Terminal payload update rejected")
            updated = con.execute("UPDATE desktop_runs SET state=?,finished_at=CURRENT_TIMESTAMP "
                                  "WHERE id=? AND session_id=? AND kind=? AND state='running'",
                                  (outcome, run_id, session_id, KIND))
            if updated.rowcount != 1 or not security.unlocked or security.unlock_generation != generation:
                raise ValueError("Terminal state update rejected")
            return outcome, evidence
    except (SecurityError, ValueError, sqlite3.Error):
        return None


def _verify_terminal(con, security, generation, row, arguments, session_id, run_id, approved_sha256, steps, binding):
    from ..agent.read_branch_finalization import open_branch_finalization

    receipts, outcome, evidence = open_branch_finalization(
        security, arguments, session_id=session_id, run_id=run_id,
        approved_sha256=approved_sha256, payload=row["payload"], **binding)
    projection = [tuple(item) for item in con.execute(
        "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step LIMIT 6", (run_id,))]
    if (projection != _projection(steps, receipts) or row["state"] != outcome
            or not security.unlocked or security.unlock_generation != generation):
        return None
    return outcome, evidence


@dataclass(frozen=True)
class BranchHistory:
    run_id: int
    outcome: str
    criterion_count: int


def latest_branch_history(db, *, session_id: int) -> BranchHistory | None:
    """Verify only the newest local read in this session, without resuming it."""
    from ..agent.read_branch_finalization import historical_goal, _MAX_BYTES

    security = db._memory_security
    if not _identity(session_id) or security is None or not security.unlocked:
        return None
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute("BEGIN")
            if db._owner_note_policy(con) != (True, True):
                return None
            # Never hide a newer stopped or damaged run behind an older success.
            row = con.execute(
                "SELECT r.id,r.state,r.source_run_id,"
                "CASE WHEN length(CAST(r.graph_json AS BLOB)) <= 32768 THEN r.graph_json END AS graph_json,"
                "CASE WHEN typeof(p.payload)='blob' AND length(p.payload) BETWEEN 33 AND ? THEN p.payload END AS payload "
                "FROM desktop_runs r JOIN sessions s ON s.id=r.session_id "
                "LEFT JOIN desktop_run_payloads p ON p.run_id=r.id "
                "WHERE r.session_id=? AND r.kind=? AND s.is_private=0 AND s.memory_enabled=1 "
                "ORDER BY r.id DESC LIMIT 1", (_MAX_BYTES + 32, session_id, KIND)).fetchone()
            if (row is None or row['state'] not in ('done', 'failed') or row['source_run_id'] is not None
                    or type(row['graph_json']) is not str or not _identity(row['id'])):
                return None
            run_id = row['id']
            goal = historical_goal(security, session_id, run_id, row['payload'])
            arguments = {'steps': json.loads(row['graph_json'])}
            digest = branch_plan_sha256(arguments)
            steps, encoded = _plan(arguments, digest)
            if encoded != row['graph_json']:
                return None
            binding = _goal_binding(arguments, goal, branch_goal_sha256(arguments, goal))
            verified = _verify_terminal(con, security, generation, row, arguments, session_id,
                                        run_id, digest, steps, binding)
            if verified is not None:
                return BranchHistory(run_id, verified[0], len(goal.success_criteria))
    except (SecurityError, ValueError, TypeError, RecursionError, sqlite3.Error):
        return None
    return None


def read_branch_finalization(db, arguments, *, session_id: int, run_id: int, approved_sha256: str,
                             goal: GoalContract, approved_goal_sha256: str):
    """Reauthenticate terminal evidence; never trust the SQL state as proof."""
    security = db._memory_security
    if not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked:
        return None
    generation = security.unlock_generation
    try:
        steps, encoded = _plan(arguments, approved_sha256)
        binding = _goal_binding(arguments, goal, approved_goal_sha256)
        if not binding:
            return None
        with db._lock, db._connect() as con:
            con.execute("BEGIN")
            if db._owner_note_policy(con) != (True, True):
                return None
            row = con.execute(
                "SELECT r.graph_json,r.state,p.payload FROM desktop_runs r "
                "JOIN sessions s ON s.id=r.session_id JOIN desktop_run_payloads p ON p.run_id=r.id "
                "WHERE r.id=? AND r.session_id=? AND r.kind=? AND s.is_private=0 AND s.memory_enabled=1",
                (run_id, session_id, KIND)).fetchone()
            if row is None or row["graph_json"] != encoded or row["state"] not in {"done", "failed"}:
                return None
            return _verify_terminal(con, security, generation, row, arguments, session_id,
                                    run_id, approved_sha256, steps, binding)
    except (SecurityError, ValueError, sqlite3.Error):
        return None


def cancel_reviewed_branch_preview(db, *, session_id: int, expected_signature: str) -> bool:
    """Discard only the exact displayed preview, without dispatch or model input.

    The trusted desktop review button supplies the displayed signature. A newer
    pending action, a different session, or an already claimed preview survives.
    """
    from ..review_voice_v270 import pending_signature

    security = db._memory_security
    if (not _identity(session_id) or security is None or not security.unlocked
            or type(expected_signature) is not str or not re.fullmatch(r'[0-9a-f]{64}', expected_signature)):
        return False
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute('BEGIN IMMEDIATE')
            if db._owner_note_policy(con) != (True, True):
                return False
            row = con.execute('SELECT p.* FROM pending_actions p JOIN sessions s ON s.id=p.session_id '
                              'WHERE p.session_id=? AND p.tool_name=? AND s.is_private=0 AND s.memory_enabled=1',
                              (session_id, PREVIEW_KIND)).fetchone()
            if row is None or type(row['arguments_json']) is not bytes:
                return False
            payload = json.loads(security.decrypt(row['arguments_json'], db._pending_action_aad(session_id, PREVIEW_KIND)))
            if (type(payload) is not dict or set(payload) != {'arguments', 'summary'}
                    or type(payload['arguments']) is not dict or payload['summary'] != 'Conditional read preview'):
                return False
            pending = dict(row)
            pending.pop('arguments_json')
            pending.update(payload)
            if pending_signature(pending) != expected_signature:
                return False
            result = con.execute('DELETE FROM pending_actions WHERE session_id=? AND tool_name=? AND arguments_json=?',
                                 (session_id, PREVIEW_KIND, row['arguments_json']))
            if result.rowcount != 1 or not security.unlocked or security.unlock_generation != generation:
                raise ValueError('Preview cancellation rejected')
            return True
    except (SecurityError, ValueError, TypeError, UnicodeError, RecursionError, sqlite3.Error):
        return False


@dataclass(frozen=True)
class MissingBranchReview:
    """Local recovery metadata, not authenticated execution evidence."""
    session_id: int
    run_id: int
    state: str
    step_count: int
    signature: str
    state_mismatch: bool = False


def _unverified_review(db, con, security, session_id, run_id, *, quarantine=False):
    from ..agent.read_workflow import READ_TOOL_LABELS

    if db._owner_note_policy(con) != (True, True):
        return None
    row = con.execute(
        "SELECT r.state,r.graph_json,r.started_at,r.finished_at FROM desktop_runs r "
        "JOIN sessions s ON s.id=r.session_id WHERE r.id=? AND r.session_id=? "
        "AND r.kind=? AND r.state IN ('running','unverified') AND r.source_run_id IS NULL "
        "AND s.is_private=0 AND s.memory_enabled=1",
        (run_id, session_id, KIND)).fetchone()
    if row is None:
        return None
    evidence = con.execute(
        "SELECT length(payload),typeof(payload) FROM desktop_run_payloads WHERE run_id=?", (run_id,)).fetchone()
    state_mismatch = False
    if quarantine:
        from cryptography.exceptions import InvalidTag
        from ..agent.read_branch_payload import _aad, _GOAL_MAX_BYTES

        if evidence is None or evidence[1] != 'blob' or not 33 <= evidence[0] <= _GOAL_MAX_BYTES + 32:
            return None
        payload = con.execute("SELECT payload FROM desktop_run_payloads WHERE run_id=?", (run_id,)).fetchone()[0]
        try:
            _interrupted_branch_review(db, con, security, session_id)
        except _StepStateMismatch:
            state_mismatch = True
        except SecurityError as exc:
            # A failed v2 tag might mean a legacy envelope or a key mismatch.
            if not isinstance(exc.__cause__, InvalidTag):
                return None
            try:
                security.decrypt(payload, _aad(session_id, run_id))
            except SecurityError as legacy_error:
                if not isinstance(legacy_error.__cause__, InvalidTag):
                    return None
            else:
                return None
        else:
            return None
    elif evidence is not None:
        return None
    graph = row['graph_json']
    if graph is not None and (type(graph) is not str or len(graph) > 32768):
        return None
    steps = [tuple(item) for item in con.execute(
        "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step LIMIT 6", (run_id,))]
    if not 1 <= len(steps) <= 5 or any(
        ordinal != i or tool not in READ_TOOL_LABELS or state not in {
            'planned', 'pending', 'returned', 'rejected', 'unknown', 'skipped_condition', 'blocked_dependency'}
        for i, (ordinal, tool, state) in enumerate(steps, 1)
    ):
        return None
    # The signature binds an exact local snapshot to this DB instance and unlock
    # epoch. It is a stale-review guard, not a proof of any past tool outcome.
    snapshot = [db._branch_preview_epoch, security.unlock_generation, session_id, run_id,
                list(row), steps]
    if quarantine:
        snapshot.extend(["quarantine", state_mismatch, hashlib.sha256(payload).hexdigest()])
    digest = hashlib.sha256(json.dumps(snapshot, ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()
    return MissingBranchReview(session_id, run_id, row['state'], len(steps), digest, state_mismatch)


def review_missing_branch_run(db, *, session_id: int, run_id: int) -> MissingBranchReview | None:
    """Review a missing-payload run for explicit local discard only.

    An existing but unreadable payload is not missing and must not be deleted
    through this path. No plan or private text is returned.
    """
    security = db._memory_security
    if not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked:
        return None
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute('BEGIN')
            review = _unverified_review(db, con, security, session_id, run_id)
            return review if security.unlocked and security.unlock_generation == generation else None
    except (SecurityError, ValueError, TypeError, sqlite3.Error):
        return None


def review_current_missing_branch_run(db, *, session_id: int):
    return _review_unverified(db, session_id, quarantine=False)


def review_quarantine(db, *, session_id: int):
    return _review_unverified(db, session_id, quarantine=True)


def _review_unverified(db, session_id, *, quarantine) -> MissingBranchReview | None:
    """Resolve the single unresolved conditional run, not the latest arbitrary run."""
    security = db._memory_security
    if not _identity(session_id) or security is None or not security.unlocked:
        return None
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute('BEGIN')
            runs = con.execute(
                "SELECT id FROM desktop_runs WHERE session_id=? AND kind=? "
                "AND state IN ('running','unverified') LIMIT 2", (session_id, KIND)).fetchall()
            if len(runs) != 1:
                return None
            review = _unverified_review(db, con, security, session_id, runs[0]['id'], quarantine=quarantine)
            return review if security.unlocked and security.unlock_generation == generation else None
    except (SecurityError, ValueError, TypeError, RecursionError, sqlite3.Error):
        return None


def retire_missing_branch_run(db, *, session_id: int, run_id: int, expected_signature: str) -> bool:
    return _stop_unverified(db, session_id, run_id, expected_signature, quarantine=False)


def quarantine_branch_run(db, *, session_id, run_id, expected_signature):
    return _stop_unverified(db, session_id, run_id, expected_signature, quarantine=True)


def _stop_unverified(db, session_id, run_id, expected_signature, *, quarantine):
    """Stop an exact unverified snapshot without certifying any outcome.

    The trusted local controller must obtain explicit owner confirmation and
    ensure no dispatcher is active. This adapter neither prompts nor dispatches.
    """
    security = db._memory_security
    if (not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked
            or type(expected_signature) is not str or not re.fullmatch(r'[0-9a-f]{64}', expected_signature)):
        return False
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute('BEGIN IMMEDIATE')
            if quarantine:
                count = con.execute("SELECT count(*) FROM desktop_runs WHERE session_id=? AND kind=? "
                                    "AND state IN ('running','unverified')", (session_id, KIND)).fetchone()[0]
                if count != 1:
                    return False
            review = _unverified_review(db, con, security, session_id, run_id, quarantine=quarantine)
            if review is None or not secrets.compare_digest(review.signature, expected_signature):
                return False
            updated = con.execute("UPDATE desktop_runs SET state='stopped',finished_at=CURRENT_TIMESTAMP,graph_json=NULL "
                                  "WHERE id=? AND session_id=? AND kind=? AND state=? "
                                  "AND EXISTS (SELECT 1 FROM desktop_run_payloads WHERE run_id=?) = ?",
                                  (run_id, session_id, KIND, review.state, run_id, quarantine))
            if updated.rowcount != 1:
                raise ValueError('Unverified branch retirement rejected')
            # With no authenticated chain, none of the projected outcomes is
            # trustworthy. Preserve the bounded step labels but mark all unknown.
            updated = con.execute("UPDATE desktop_run_steps SET state='unknown' WHERE run_id=?", (run_id,))
            if (updated.rowcount != review.step_count or not security.unlocked
                    or security.unlock_generation != generation):
                raise ValueError('Unverified branch retirement checkpoint rejected')
            return True
    except (SecurityError, ValueError, TypeError, RecursionError, sqlite3.Error):
        return False


@dataclass(frozen=True)
class InterruptedBranchReview:
    session_id: int
    run_id: int
    state: str
    step_count: int
    signature: str


def _interrupted_branch_review(db, con, security, session_id):
    from ..agent.read_branch_payload import _goal_aad, _GOAL_MAX_BYTES

    if db._owner_note_policy(con) != (True, True):
        return None
    rows = con.execute(
        "SELECT r.id,r.graph_json,r.state,CASE WHEN typeof(p.payload)='blob' AND length(p.payload) "
        "BETWEEN 33 AND ? THEN p.payload END AS payload FROM desktop_runs r "
        "JOIN sessions s ON s.id=r.session_id LEFT JOIN desktop_run_payloads p ON p.run_id=r.id "
        "WHERE r.session_id=? AND r.kind=? AND r.state IN ('running','unverified') "
        "AND r.source_run_id IS NULL AND s.is_private=0 AND s.memory_enabled=1 LIMIT 2",
        (_GOAL_MAX_BYTES + 32, session_id, KIND)).fetchall()
    if len(rows) != 1:
        return None
    row = rows[0]
    payload, graph, run_id = row['payload'], row['graph_json'], row['id']
    if (type(payload) is not bytes or not 33 <= len(payload) <= _GOAL_MAX_BYTES + 32
            or type(graph) is not str or len(graph) > 32768):
        return None
    data = security.decrypt(payload, _goal_aad(session_id, run_id))
    if type(data) is not bytes or not 1 <= len(data) <= _GOAL_MAX_BYTES:
        return None
    obj = json.loads(data)
    if type(obj) is not dict or type(obj.get('goal')) is not dict:
        return None
    raw = obj['goal']
    if (set(raw) != {'goal_id', 'outcome', 'success_criteria', 'constraints', 'privacy_scope'}
            or type(raw['success_criteria']) is not list or type(raw['constraints']) is not list):
        return None
    goal = GoalContract(raw['goal_id'], raw['outcome'], tuple(raw['success_criteria']),
                        tuple(raw['constraints']), raw['privacy_scope'])
    arguments = {'steps': json.loads(graph)}
    digest = branch_plan_sha256(arguments)
    binding = _goal_binding(arguments, goal, obj.get('goal_sha256'))
    steps, receipts, status = _load(con, security, arguments, session_id, run_id, digest, binding)
    snapshot = [db._branch_preview_epoch, security.unlock_generation, session_id, run_id,
                row['state'], digest, hashlib.sha256(payload).hexdigest(), status]
    signature = hashlib.sha256(json.dumps(snapshot, separators=(',', ':')).encode()).hexdigest()
    return InterruptedBranchReview(session_id, run_id, status, len(steps), signature)


def review_interrupted_branch_run(db, *, session_id: int) -> InterruptedBranchReview | None:
    """Review an authenticated v2 run for explicit discard, never resume."""
    security = db._memory_security
    if not _identity(session_id) or security is None or not security.unlocked:
        return None
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute('BEGIN')
            review = _interrupted_branch_review(db, con, security, session_id)
            return review if security.unlocked and security.unlock_generation == generation else None
    except (SecurityError, ValueError, TypeError, UnicodeError, RecursionError, sqlite3.Error):
        return None


def retire_interrupted_branch_run(db, *, session_id: int, run_id: int, expected_signature: str) -> bool:
    """Stop the exact authenticated run; erase evidence, never certify or replay.

    Caller must hold the local dispatch exclusion and obtain explicit owner consent.
    A present but corrupt payload is deliberately not eligible for this operation.
    """
    security = db._memory_security
    if (not (_identity(session_id) and _identity(run_id)) or security is None or not security.unlocked
            or type(expected_signature) is not str or not re.fullmatch(r'[0-9a-f]{64}', expected_signature)):
        return False
    generation = security.unlock_generation
    try:
        with db._lock, db._connect() as con:
            con.execute('BEGIN IMMEDIATE')
            review = _interrupted_branch_review(db, con, security, session_id)
            if review is None or review.run_id != run_id or not secrets.compare_digest(review.signature, expected_signature):
                return False
            updated = con.execute("UPDATE desktop_runs SET state='stopped',finished_at=CURRENT_TIMESTAMP,graph_json=NULL "
                                  "WHERE id=? AND session_id=? AND kind=? AND state IN ('running','unverified')",
                                  (run_id, session_id, KIND))
            if updated.rowcount != 1:
                raise ValueError('Interrupted run retirement rejected')
            deleted = con.execute('DELETE FROM desktop_run_payloads WHERE run_id=?', (run_id,))
            updated = con.execute("UPDATE desktop_run_steps SET state='unknown' WHERE run_id=?", (run_id,))
            if (deleted.rowcount != 1 or updated.rowcount != review.step_count or not security.unlocked
                    or security.unlock_generation != generation):
                raise ValueError('Interrupted run retirement checkpoint rejected')
            return True
    except (SecurityError, ValueError, TypeError, UnicodeError, RecursionError, sqlite3.Error):
        return False
