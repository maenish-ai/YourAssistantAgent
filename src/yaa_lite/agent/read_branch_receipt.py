"""Pure conditional-read receipt validation; no execution or persistence.

Digests detect inconsistency, not a malicious rewrite of the entire ledger.
The approved plan digest, run identity and durable events must be obtained from
an authenticated, owner-approved persistence boundary before runtime use.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json

from .read_branch_plan import branch_plan_sha256, normalize_branch_plan
from .read_predicate import (
    evaluate_read_predicate, parse_read_predicate, predicate_requires_rejection,
)


@dataclass(frozen=True)
class BranchReceipt:
    run_id: int
    plan_sha256: str
    step_id: str
    state: str
    predicate_sha256: str | None
    previous_sha256: str | None
    sources: tuple[tuple[str, str], ...]

    @property
    def sha256(self) -> str:
        encoded = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _context(step, terminal, ancestors):
    deps = step["depends_on"]
    predicate = None
    if "when" in step:
        predicate = parse_read_predicate(step["when"], ancestors=ancestors)
    refs = sorted(set(deps) | (predicate.references if predicate else set()))
    if any(key not in terminal for key in refs):
        raise ValueError("Missing prerequisite receipt")
    outcomes = {key: terminal[key].state for key in refs}
    if predicate is not None:
        # Validate every referenced outcome before evaluating, including NOT/OR.
        selected = evaluate_read_predicate(step["when"], ancestors=ancestors, outcomes=outcomes)
        if not selected:
            decision = "skipped_condition"
        elif any(outcomes[dep] != "returned" and not (
            outcomes[dep] == "rejected" and predicate_requires_rejection(
                step["when"], ancestors=ancestors, step_id=dep)
        ) for dep in deps):
            decision = "blocked_dependency"
        else:
            decision = "pending"
    elif step.get("join") == "exclusive":
        decision = "pending" if sorted(outcomes[dep] for dep in deps) == [
            "returned", "skipped_condition"] else "blocked_dependency"
    else:
        decision = "pending" if all(outcomes[dep] == "returned" for dep in deps) else "blocked_dependency"
    return decision, predicate.sha256 if predicate else None, tuple(
        (key, terminal[key].sha256) for key in refs)


def _replay(arguments, run_id, approved_sha256, receipts, next_state=None):
    if type(run_id) is not int or run_id < 1:
        raise ValueError("Invalid run identity")
    steps = normalize_branch_plan(arguments)
    if type(approved_sha256) is not str or branch_plan_sha256(arguments) != approved_sha256:
        raise ValueError("Approved plan digest mismatch")
    if type(receipts) is not tuple or len(receipts) > 2 * len(steps):
        raise ValueError("Invalid receipt sequence")
    ancestors = {}
    for step in steps:
        deps = step["depends_on"]
        ancestors[step["id"]] = frozenset(deps).union(*(ancestors[dep] for dep in deps))
    terminal, previous, index, pending = {}, None, 0, False
    events = (*receipts, next_state) if next_state is not None else receipts
    for position, event in enumerate(events):
        generating = next_state is not None and position == len(receipts)
        if index >= len(steps) or (not generating and type(event) is not BranchReceipt):
            raise ValueError("Unexpected receipt")
        step = steps[index]
        decision, predicate_sha, sources = _context(step, terminal, ancestors[step["id"]])
        state = event if generating else event.state
        allowed = {"returned", "rejected", "unknown"} if pending else {decision}
        if type(state) is not str or state not in allowed:
            raise ValueError("Invalid branch receipt transition")
        expected = BranchReceipt(run_id, approved_sha256, step["id"], state,
                                 predicate_sha, previous, sources)
        if generating:
            return expected
        # Compare canonical encoding, not just dataclass equality (True == 1).
        if event != expected or event.sha256 != expected.sha256:
            raise ValueError("Receipt binding mismatch")
        previous = expected.sha256
        if state == "unknown":
            if position != len(events) - 1:
                raise ValueError("Unknown receipt stops the run")
            return "unverified"
        if state == "pending":
            pending = True
        else:
            pending = False
            terminal[step["id"]] = expected
            index += 1
    if pending:
        return "pending"
    return "complete" if index == len(steps) else "incomplete"


def validate_branch_receipts(arguments, *, run_id: int, approved_sha256: str,
                             receipts: tuple[BranchReceipt, ...]) -> str:
    """Validate a sequential event prefix; complete means terminal, not goal success."""
    return _replay(arguments, run_id, approved_sha256, receipts)


def next_branch_receipt(arguments, *, run_id: int, approved_sha256: str,
                        receipts: tuple[BranchReceipt, ...], state: str) -> BranchReceipt:
    """Construct the next valid event, without dispatching a tool or committing it."""
    if type(state) is not str:
        raise ValueError("Invalid receipt state")
    result = _replay(arguments, run_id, approved_sha256, receipts, state)
    if type(result) is not BranchReceipt:
        raise ValueError("Cannot extend receipt sequence")
    return result
