"""Bounded reviewed read execution; not registered as a model or UI action.

One process-wide execution slot also serializes the recovery adapter. A trusted
local controller must supply a genuine displayed-review click and an active
session/cancellation guard. Never resume an old run or dispatch a pending receipt.
"""
from __future__ import annotations

from dataclasses import dataclass
from threading import Lock

from .read_branch_plan import normalize_branch_plan
from .read_branch_receipt import next_branch_receipt
from .read_workflow import READ_TOOL_LABELS
from .tools import ToolExecution
from ..storage import branch_receipt_store as store

_SLOT = Lock()


@dataclass(frozen=True)
class BranchRunResult:
    state: str
    run_id: int | None = None
    evidence: tuple = ()


def run_reviewed_branch(db, *, session_id, expected_signature, execute, is_current):
    """Consume a reviewed signature once; run only allowlisted, argument-free reads.

    is_current must be a trusted local, nonblocking guard for the current session
    and cancellation state. It is checked before each dispatch and after return;
    it cannot interrupt a read already in flight. No raw result text is persisted
    or returned by this boundary. A caller must not retry on an unverified result.
    """
    if not _SLOT.acquire(blocking=False):
        return BranchRunResult('busy')
    claim = None
    try:
        security = db._memory_security
        if security is None or not security.unlocked:
            return BranchRunResult('not_approved')
        generation = security.unlock_generation

        def current():
            if not security.unlocked or security.unlock_generation != generation:
                return False
            try:
                if is_current() is not True:
                    return False
                with db._lock, db._connect() as con:
                    return db._owner_note_policy(con) == (True, True)
            except Exception:
                return False

        if not current():
            return BranchRunResult('not_approved')
        claim = store.claim_reviewed_branch_preview(db, session_id=session_id,
                                                    expected_signature=expected_signature)
        if claim is None:
            return BranchRunResult('not_approved')
        plan = claim.arguments
        ctx = dict(session_id=session_id, run_id=claim.run_id, approved_sha256=claim.approved_sha256,
                   goal=claim.goal, approved_goal_sha256=claim.approved_goal_sha256)
        result = BranchRunResult('unverified', claim.run_id)
        receipts = ()
        tail = None

        def matches():
            snapshot = store.read_branch_run(db, plan, **ctx)
            return snapshot is not None and snapshot[0] == receipts

        def record(step, state):
            nonlocal receipts, tail
            event = store.append_branch_receipt(db, plan, **ctx, expected_tail=tail,
                                                step_id=step, state=state)
            if event is None:
                return False
            receipts = (*receipts, event)
            tail = event.sha256
            return True

        for step in normalize_branch_plan(plan):
            if not current() or not matches():
                return result
            decision = None
            for state in ('pending', 'skipped_condition', 'blocked_dependency'):
                try:
                    event = next_branch_receipt(plan, run_id=claim.run_id,
                                               approved_sha256=claim.approved_sha256,
                                               receipts=receipts, state=state)
                except ValueError:
                    continue
                if event.step_id == step['id']:
                    decision = state
                    break
            if decision is None or not record(step['id'], decision):
                return result
            if decision != 'pending':
                continue
            try:
                # Serialize the final persisted permission/receipt check and the
                # bounded local read with same-instance database revocation.
                # No database transaction stays open across the tool call.
                with db._lock:
                    if not current() or not matches():
                        return result
                    if step['tool'] not in READ_TOOL_LABELS or step['arguments'] != {}:
                        return result
                    returned = execute(step['tool'], {})
            except Exception:
                # Uncertain execution is never a confirmed rejection/recovery route.
                if current() and matches():
                    record(step['id'], 'unknown')
                return result
            if not current() or not matches():
                return result
            if type(returned) is not ToolExecution or type(returned.ok) is not bool:
                record(step['id'], 'unknown')
                return result
            if not record(step['id'], 'returned' if returned.ok else 'rejected'):
                return result
        if not current() or not matches() or tail is None:
            return result
        terminal = store.finalize_branch_run(db, plan, **ctx, expected_tail=tail)
        if terminal is None or not current():
            return result
        verified = store.read_branch_finalization(db, plan, **ctx)
        if verified != terminal or not current():
            return result
        return BranchRunResult(verified[0], claim.run_id, verified[1])
    finally:
        _SLOT.release()


def review_current_missing_branch(db, *, session_id):
    """Do not review a recovery snapshot while a local operation is active."""
    if not _SLOT.acquire(blocking=False):
        return None
    try:
        return store.review_current_missing_branch_run(db, session_id=session_id)
    finally:
        _SLOT.release()


def retire_reviewed_missing_branch(db, *, session_id, run_id, expected_signature, is_current):
    """Trusted local discard, serialized with the reviewed runner; never executes."""
    if not _SLOT.acquire(blocking=False):
        return False
    try:
        if is_current() is not True:
            return False
        return store.retire_missing_branch_run(db, session_id=session_id, run_id=run_id,
                                               expected_signature=expected_signature)
    finally:
        _SLOT.release()


def review_interrupted_branch(db, *, session_id):
    if not _SLOT.acquire(blocking=False):
        return None
    try:
        return store.review_interrupted_branch_run(db, session_id=session_id)
    finally:
        _SLOT.release()


def retire_reviewed_interrupted_branch(db, *, session_id, run_id, expected_signature, is_current):
    if not _SLOT.acquire(blocking=False):
        return False
    try:
        if is_current() is not True:
            return False
        return store.retire_interrupted_branch_run(db, session_id=session_id, run_id=run_id,
                                                   expected_signature=expected_signature)
    finally:
        _SLOT.release()


def review_quarantine(db, *, session_id):
    if not _SLOT.acquire(blocking=False):
        return None
    try:
        return store.review_quarantine(db, session_id=session_id)
    finally:
        _SLOT.release()


def quarantine_reviewed_branch(db, *, session_id, run_id, expected_signature, is_current):
    if not _SLOT.acquire(blocking=False):
        return False
    try:
        if is_current() is not True:
            return False
        return store.quarantine_branch_run(db, session_id=session_id, run_id=run_id,
                                           expected_signature=expected_signature)
    finally:
        _SLOT.release()
