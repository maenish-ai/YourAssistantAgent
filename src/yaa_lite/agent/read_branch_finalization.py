"""Authenticated terminal goal evidence, separate from resumable receipt payloads."""
from dataclasses import asdict
import json

from .read_branch_payload import _aad, _decode, _goal_bound_data
from .read_branch_receipt import validate_branch_receipts
from .task_contract import branch_criterion_evidence
from ..security.manager import SecurityError

_MAX_BYTES = 49152


def _terminal_data(arguments, run_id, approved_sha256, goal, approved_goal_sha256, receipts):
    bound = _goal_bound_data(arguments, run_id, approved_sha256, goal, approved_goal_sha256, receipts)
    if validate_branch_receipts(arguments, run_id=run_id, approved_sha256=approved_sha256,
                                receipts=receipts) != "complete":
        raise ValueError("Only a complete authenticated branch can be finalized")
    try:
        evidence = branch_criterion_evidence(arguments, goal, run_id=run_id,
                                             approved_plan_sha256=approved_sha256,
                                             approved_goal_sha256=approved_goal_sha256, receipts=receipts)
    except ValueError:
        outcome, evidence = "failed", ()
    else:
        outcome = "done"
    data = json.dumps({"version": 3, "bound": json.loads(bound), "outcome": outcome,
                       "evidence": [asdict(item) for item in evidence]}, ensure_ascii=False,
                      sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(data) > _MAX_BYTES:
        raise ValueError("Terminal branch payload too large")
    return data, outcome, evidence


def seal_branch_finalization(security, arguments, *, session_id, run_id, approved_sha256,
                             goal, approved_goal_sha256, receipts):
    data, outcome, evidence = _terminal_data(arguments, run_id, approved_sha256, goal,
                                              approved_goal_sha256, receipts)
    return security.encrypt(data, _aad(session_id, run_id) + b":terminal:v3"), outcome, evidence


def _terminal_envelope(security, session_id, run_id, payload):
    if type(payload) is not bytes or not 33 <= len(payload) <= _MAX_BYTES + 32:
        raise ValueError("Invalid encrypted finalization size")
    try:
        data = security.decrypt(payload, _aad(session_id, run_id) + b":terminal:v3")
        if type(data) is not bytes or not 1 <= len(data) <= _MAX_BYTES:
            raise ValueError("Invalid terminal payload size")
        obj = json.loads(data)
        if type(obj) is not dict or type(obj.get("bound")) is not dict or "chain" not in obj["bound"]:
            raise ValueError("Invalid terminal envelope")
        return data, obj["bound"]
    except (SecurityError, UnicodeError, TypeError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid terminal envelope") from exc


def historical_goal(security, session_id, run_id, payload):
    """Recover a candidate goal for revalidation only. Never authorize dispatch."""
    from .task_contract import GoalContract

    _, bound = _terminal_envelope(security, session_id, run_id, payload)
    raw = bound.get('goal')
    if (type(raw) is not dict or type(raw.get('success_criteria')) is not list
            or type(raw.get('constraints')) is not list):
        raise ValueError("Invalid terminal goal")
    return GoalContract(raw.get('goal_id'), raw.get('outcome'), tuple(raw['success_criteria']),
                        tuple(raw['constraints']), raw.get('privacy_scope'))


def open_branch_finalization(security, arguments, *, session_id, run_id, approved_sha256,
                             goal, approved_goal_sha256, payload):
    try:
        data, bound = _terminal_envelope(security, session_id, run_id, payload)
        chain = json.dumps(bound["chain"], sort_keys=True, separators=(",", ":")).encode("utf-8")
        receipts = _decode(chain, arguments, run_id, approved_sha256)
        canonical, outcome, evidence = _terminal_data(arguments, run_id, approved_sha256, goal,
                                                       approved_goal_sha256, receipts)
        if canonical != data:
            raise ValueError("Terminal evidence mismatch")
        return receipts, outcome, evidence
    except (SecurityError, UnicodeError, TypeError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid authenticated terminal branch payload") from exc
