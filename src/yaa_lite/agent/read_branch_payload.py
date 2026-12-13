"""Bounded authenticated payload for the existing desktop-run receipt store.

Not a database writer or approval mechanism. The caller must supply the approved
plan digest and session/run IDs from trusted state and commit changes atomically.
AEAD does not prevent rollback to an older valid encrypted payload.
"""
from __future__ import annotations

from dataclasses import asdict
import json

from ..security.manager import SecurityError, SecurityManager
from .read_branch_receipt import BranchReceipt, validate_branch_receipts

_MAX_BYTES = 16384
_FIELDS = set(BranchReceipt.__dataclass_fields__)


def _aad(session_id: int, run_id: int) -> bytes:
    if any(type(value) is not int or not 1 <= value < 2**63 for value in (session_id, run_id)):
        raise ValueError("Invalid branch receipt identity")
    return f"yaa-branch-receipts:v1:{session_id}:{run_id}".encode("ascii")


def _encode(arguments, run_id, approved_sha256, receipts):
    validate_branch_receipts(arguments, run_id=run_id, approved_sha256=approved_sha256, receipts=receipts)
    data = json.dumps({"version": 1, "plan_sha256": approved_sha256,
                       "receipts": [asdict(receipt) for receipt in receipts]},
                      sort_keys=True, separators=(",", ":")).encode("utf-8")
    if len(data) > _MAX_BYTES:
        raise ValueError("Branch receipt payload too large")
    return data


def _decode(data, arguments, run_id, approved_sha256):
    if type(data) is not bytes or not 1 <= len(data) <= _MAX_BYTES:
        raise ValueError("Invalid branch receipt payload size")
    try:
        obj = json.loads(data.decode("utf-8"))
        if (type(obj) is not dict or set(obj) != {"version", "plan_sha256", "receipts"}
                or type(obj["version"]) is not int or obj["version"] != 1
                or obj["plan_sha256"] != approved_sha256 or type(obj["receipts"]) is not list
                or len(obj["receipts"]) > 10):
            raise ValueError("Invalid branch receipt payload envelope")
        records = []
        for item in obj["receipts"]:
            if type(item) is not dict or set(item) != _FIELDS or type(item["sources"]) is not list:
                raise ValueError("Invalid branch receipt record")
            if len(item["sources"]) > 4 or any(type(pair) is not list or len(pair) != 2
                                                or any(type(value) is not str for value in pair)
                                                for pair in item["sources"]):
                raise ValueError("Invalid branch receipt sources")
            records.append(BranchReceipt(**{**item, "sources": tuple(map(tuple, item["sources"]))}))
        receipts = tuple(records)
        # Exact canonical bytes reject duplicate keys, type aliases and alternate encodings.
        if _encode(arguments, run_id, approved_sha256, receipts) != data:
            raise ValueError("Noncanonical branch receipt payload")
        return receipts
    except (UnicodeError, TypeError, RecursionError, ValueError) as exc:
        raise ValueError("Invalid branch receipt payload") from exc


def seal_branch_receipts(security: SecurityManager, arguments, *, session_id: int, run_id: int,
                         approved_sha256: str, receipts: tuple[BranchReceipt, ...]) -> bytes:
    aad = _aad(session_id, run_id)
    return security.encrypt(_encode(arguments, run_id, approved_sha256, receipts), aad)


def open_branch_receipts(security: SecurityManager, arguments, *, session_id: int, run_id: int,
                         approved_sha256: str, payload: bytes) -> tuple[BranchReceipt, ...]:
    aad = _aad(session_id, run_id)
    # SecurityManager's YAA2 envelope adds 4-byte prefix, 12-byte nonce and 16-byte tag.
    if type(payload) is not bytes or not 33 <= len(payload) <= _MAX_BYTES + 32:
        raise ValueError("Invalid encrypted branch receipt size")
    try:
        data = security.decrypt(payload, aad)
    except SecurityError as exc:
        raise ValueError("Could not authenticate branch receipt payload") from exc
    return _decode(data, arguments, run_id, approved_sha256)
