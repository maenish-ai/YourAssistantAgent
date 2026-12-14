"""Offline verification of signed provider receipts for worker-run anchor transitions.

This module verifies provider-signed evidence only. It does not implement a
provider, establish provider independence, prove distributed linearizability,
or prevent rollback without a separately trusted monotonic witness.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
from typing import Any, Mapping, Sequence

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .worker_run_anchor import WorkerRunAnchorError, WorkerRunReceiptState

MAX_WORKER_ANCHOR_RECEIPT_BYTES = 16 * 1024
MAX_WORKER_ANCHOR_RECEIPT_KEY_VALIDITY = timedelta(days=365)
MAX_WORKER_ANCHOR_SEQUENCE = (1 << 63) - 1
_CLOCK_SKEW = timedelta(minutes=5)
WORKER_RUN_ANCHOR_NAMESPACE = "yaa-worker-run-v1"
_PROTOCOL = "yaa-worker-anchor-transition-v1"
_KEY_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_PROVIDER_ID = re.compile(r"^[a-z][a-z0-9._:-]{0,127}$")
_NAMESPACE = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_UTC_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_TRANSITIONS = frozenset({"consume", "reserve_publication", "publish"})
_VERIFIED_MARKER = object()


class WorkerAnchorReceiptError(RuntimeError):
    """A provider-signed worker-run anchor receipt is invalid or untrusted."""


@dataclass(frozen=True)
class WorkerAnchorReceiptKey:
    """Pinned Ed25519 key with bounded provider and namespace scope."""

    key_id: str
    public_key: bytes
    not_before: str
    not_after: str
    provider_ids: tuple[str, ...]
    namespaces: tuple[str, ...]


@dataclass(frozen=True)
class VerifiedWorkerAnchorReceipt:
    """A provider receipt whose signature and record digest were verified."""

    key_id: str
    provider_id: str
    namespace: str
    sequence: int
    previous_record_sha256: str | None
    record_sha256: str
    transition: str
    transition_sha256: str
    issued_at: str
    state: WorkerRunReceiptState
    receipt_sha256: str
    _verification_marker: object = field(default=None, init=False, repr=False, compare=False)


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise WorkerAnchorReceiptError("Worker anchor receipt is not canonical JSON data.") from exc


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WorkerAnchorReceiptError("Worker anchor receipt JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    raise WorkerAnchorReceiptError("Worker anchor receipt contains a non-standard numeric constant.")


def _parse_json(raw: bytes | str) -> dict[str, Any]:
    if isinstance(raw, bytes):
        if len(raw) > MAX_WORKER_ANCHOR_RECEIPT_BYTES:
            raise WorkerAnchorReceiptError("Worker anchor receipt exceeds the maximum size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise WorkerAnchorReceiptError("Worker anchor receipt must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise WorkerAnchorReceiptError("Worker anchor receipt must be valid UTF-8.") from exc
        if len(encoded) > MAX_WORKER_ANCHOR_RECEIPT_BYTES:
            raise WorkerAnchorReceiptError("Worker anchor receipt exceeds the maximum size.")
        text = raw
    else:
        raise WorkerAnchorReceiptError("Worker anchor receipt must be UTF-8 bytes or text.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except WorkerAnchorReceiptError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise WorkerAnchorReceiptError("Worker anchor receipt is not valid strict JSON.") from exc
    if not isinstance(value, dict):
        raise WorkerAnchorReceiptError("Worker anchor receipt envelope must be a JSON object.")
    return value


def _parse_utc(value: object, label: str) -> datetime:
    if not isinstance(value, str) or not _UTC_TIMESTAMP.fullmatch(value):
        raise WorkerAnchorReceiptError(f"Worker anchor receipt {label} must be a canonical UTC timestamp.")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise WorkerAnchorReceiptError(f"Worker anchor receipt {label} is not a valid UTC timestamp.") from exc


def _validate_key(key_id: str, key: WorkerAnchorReceiptKey, provider_id: str) -> None:
    if (not isinstance(key, WorkerAnchorReceiptKey) or key.key_id != key_id
            or not isinstance(key.public_key, bytes) or len(key.public_key) != 32):
        raise WorkerAnchorReceiptError("Pinned worker anchor receipt-key record is malformed.")
    if (not isinstance(key.provider_ids, tuple) or not key.provider_ids
            or any(not isinstance(item, str) or not _PROVIDER_ID.fullmatch(item) for item in key.provider_ids)
            or tuple(sorted(set(key.provider_ids))) != key.provider_ids):
        raise WorkerAnchorReceiptError("Pinned worker anchor receipt-key provider scope is malformed.")
    if (not isinstance(key.namespaces, tuple) or not key.namespaces
            or any(not isinstance(item, str) or not _NAMESPACE.fullmatch(item) for item in key.namespaces)
            or tuple(sorted(set(key.namespaces))) != key.namespaces):
        raise WorkerAnchorReceiptError("Pinned worker anchor receipt-key namespace scope is malformed.")
    not_before = _parse_utc(key.not_before, "key not_before")
    not_after = _parse_utc(key.not_after, "key not_after")
    if (not_before >= not_after
            or not_after - not_before > MAX_WORKER_ANCHOR_RECEIPT_KEY_VALIDITY):
        raise WorkerAnchorReceiptError(
            "Pinned worker anchor receipt-key validity window is invalid or exceeds one year."
        )
    if provider_id not in key.provider_ids or WORKER_RUN_ANCHOR_NAMESPACE not in key.namespaces:
        raise WorkerAnchorReceiptError("Worker anchor receipt key is not authorized for this provider namespace.")


def _record_digest(state: WorkerRunReceiptState) -> str:
    return sha256(_canonical_json(asdict(state))).hexdigest()


def _transition_digest(
    *,
    provider_id: str,
    namespace: str,
    sequence: int,
    previous_record_sha256: str | None,
    record_sha256: str,
    state: WorkerRunReceiptState,
    transition: str,
) -> str:
    return sha256(_canonical_json({
        "protocol": _PROTOCOL,
        "provider_id": provider_id,
        "namespace": namespace,
        "nonce_sha256": state.nonce_sha256,
        "sequence": sequence,
        "previous_record_sha256": previous_record_sha256,
        "record_sha256": record_sha256,
        "transition": transition,
    })).hexdigest()


def is_verified_worker_anchor_receipt(value: object) -> bool:
    """Return whether a value was produced by this module's signature verifier."""
    return (
        isinstance(value, VerifiedWorkerAnchorReceipt)
        and value._verification_marker is _VERIFIED_MARKER
    )


def verify_signed_worker_anchor_receipt(
    raw: bytes | str,
    trusted_receipt_keys: Mapping[str, WorkerAnchorReceiptKey],
    *,
    expected_provider_id: str,
    expected_state: WorkerRunReceiptState | None = None,
    revoked_key_ids: set[str] | frozenset[str] = frozenset(),
    now: datetime | None = None,
) -> VerifiedWorkerAnchorReceipt:
    """Verify a provider-signed immutable transition receipt.

    Signature verification authenticates the provider's statement only. Call
    ``verify_worker_anchor_receipt_transition`` (starting from sequence 1) to
    validate continuity; an independent witness is still required for
    rollback/equivocation resistance.
    """
    if (not isinstance(expected_provider_id, str)
            or not _PROVIDER_ID.fullmatch(expected_provider_id)):
        raise WorkerAnchorReceiptError("Expected worker anchor provider identity is invalid.")
    if expected_state is not None and not isinstance(expected_state, WorkerRunReceiptState):
        raise WorkerAnchorReceiptError("Expected worker anchor state must be a validated receipt-state record.")
    if (not isinstance(trusted_receipt_keys, Mapping)
            or not isinstance(revoked_key_ids, (set, frozenset))
            or any(not isinstance(item, str) or not _KEY_ID.fullmatch(item) for item in revoked_key_ids)):
        raise WorkerAnchorReceiptError("Pinned worker anchor receipt keys and revocation set are required.")
    current = datetime.now(timezone.utc) if now is None else now
    if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise WorkerAnchorReceiptError("Current worker anchor receipt verification time must be timezone-aware.")
    current = current.astimezone(timezone.utc)

    envelope = _parse_json(raw)
    if set(envelope) != {"schema_version", "key_id", "payload", "signature"}:
        raise WorkerAnchorReceiptError("Worker anchor receipt envelope has missing or unsupported fields.")
    if type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise WorkerAnchorReceiptError("Unsupported worker anchor receipt envelope version.")
    key_id = envelope["key_id"]
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        raise WorkerAnchorReceiptError("Worker anchor receipt key ID is invalid.")
    if key_id in revoked_key_ids:
        raise WorkerAnchorReceiptError("Worker anchor receipt signing key has been revoked.")
    key = trusted_receipt_keys.get(key_id)
    if not isinstance(key, WorkerAnchorReceiptKey):
        raise WorkerAnchorReceiptError("Worker anchor receipt key is not present in the pinned trust store.")
    _validate_key(key_id, key, expected_provider_id)

    signature_text = envelope["signature"]
    if not isinstance(signature_text, str) or len(signature_text) > 128:
        raise WorkerAnchorReceiptError("Worker anchor receipt signature encoding is invalid.")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise WorkerAnchorReceiptError("Worker anchor receipt signature is not valid base64.") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
        raise WorkerAnchorReceiptError("Worker anchor receipt signature must be canonical Ed25519 base64.")

    payload = envelope["payload"]
    fields = {
        "schema_version", "provider_id", "namespace", "sequence",
        "previous_record_sha256", "record", "record_sha256", "transition",
        "transition_sha256", "issued_at",
    }
    if not isinstance(payload, dict) or set(payload) != fields:
        raise WorkerAnchorReceiptError("Worker anchor receipt payload has missing or unsupported fields.")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise WorkerAnchorReceiptError("Unsupported worker anchor receipt payload version.")
    provider_id = payload["provider_id"]
    namespace = payload["namespace"]
    if (provider_id != expected_provider_id or not isinstance(provider_id, str)
            or not _PROVIDER_ID.fullmatch(provider_id)):
        raise WorkerAnchorReceiptError("Worker anchor receipt provider identity does not match the pinned provider.")
    if namespace != WORKER_RUN_ANCHOR_NAMESPACE:
        raise WorkerAnchorReceiptError("Worker anchor receipt namespace is unsupported.")
    if namespace not in key.namespaces:
        raise WorkerAnchorReceiptError("Worker anchor receipt key is not authorized for this namespace.")

    sequence = payload["sequence"]
    if type(sequence) is not int or not 1 <= sequence <= MAX_WORKER_ANCHOR_SEQUENCE:
        raise WorkerAnchorReceiptError("Worker anchor receipt sequence is invalid.")
    previous_digest = payload["previous_record_sha256"]
    if sequence == 1:
        if previous_digest is not None:
            raise WorkerAnchorReceiptError("First worker anchor receipt cannot name a previous record.")
    elif not isinstance(previous_digest, str) or not _SHA256.fullmatch(previous_digest):
        raise WorkerAnchorReceiptError("Worker anchor receipt previous-record digest is invalid.")

    transition = payload["transition"]
    if not isinstance(transition, str) or transition not in _TRANSITIONS:
        raise WorkerAnchorReceiptError("Worker anchor receipt transition type is unsupported.")
    record = payload["record"]
    record_fields = {
        "nonce_sha256", "run_id", "manifest_sha256", "receipt_sha256",
        "archive_sha256", "phase", "artifact_id", "published_sha256",
    }
    if not isinstance(record, dict) or set(record) != record_fields:
        raise WorkerAnchorReceiptError("Worker anchor receipt state has missing or unsupported fields.")
    try:
        state = WorkerRunReceiptState(**record)
    except (TypeError, ValueError, WorkerRunAnchorError) as exc:
        raise WorkerAnchorReceiptError("Worker anchor receipt contains an invalid worker-run state.") from exc
    if asdict(state) != record:
        raise WorkerAnchorReceiptError("Worker anchor receipt state is not an exact canonical record.")
    if expected_state is not None and state != expected_state:
        raise WorkerAnchorReceiptError("Worker anchor receipt state differs from the exact expected replacement.")

    record_digest = payload["record_sha256"]
    if not isinstance(record_digest, str) or not _SHA256.fullmatch(record_digest):
        raise WorkerAnchorReceiptError("Worker anchor receipt record digest is invalid.")
    if record_digest != _record_digest(state):
        raise WorkerAnchorReceiptError("Worker anchor receipt record digest does not match its state.")
    transition_digest = payload["transition_sha256"]
    if not isinstance(transition_digest, str) or not _SHA256.fullmatch(transition_digest):
        raise WorkerAnchorReceiptError("Worker anchor receipt transition digest is invalid.")
    expected_transition_digest = _transition_digest(
        provider_id=provider_id,
        namespace=namespace,
        sequence=sequence,
        previous_record_sha256=previous_digest,
        record_sha256=record_digest,
        state=state,
        transition=transition,
    )
    if transition_digest != expected_transition_digest:
        raise WorkerAnchorReceiptError("Worker anchor receipt transition digest does not match its contents.")

    issued_at = payload["issued_at"]
    issued = _parse_utc(issued_at, "issued_at")
    if issued > current + _CLOCK_SKEW:
        raise WorkerAnchorReceiptError("Worker anchor receipt issue time is in the future.")
    key_not_before = _parse_utc(key.not_before, "key not_before")
    key_not_after = _parse_utc(key.not_after, "key not_after")
    # Historical receipts remain verifiable after key expiry; the key must have
    # been valid when it signed the receipt. Explicit revocation still blocks it.
    if issued < key_not_before or issued >= key_not_after:
        raise WorkerAnchorReceiptError("Worker anchor receipt was signed outside its key validity window.")

    signed_statement = _canonical_json({
        "schema_version": envelope["schema_version"],
        "key_id": key_id,
        "payload": payload,
    })
    try:
        Ed25519PublicKey.from_public_bytes(key.public_key).verify(signature, signed_statement)
    except (InvalidSignature, ValueError) as exc:
        raise WorkerAnchorReceiptError("Worker anchor receipt signature verification failed.") from exc

    verified = VerifiedWorkerAnchorReceipt(
        key_id=key_id,
        provider_id=provider_id,
        namespace=namespace,
        sequence=sequence,
        previous_record_sha256=previous_digest,
        record_sha256=record_digest,
        transition=transition,
        transition_sha256=transition_digest,
        issued_at=issued_at,
        state=state,
        receipt_sha256=sha256(_canonical_json(envelope)).hexdigest(),
    )
    # Keep the verifier marker out of the public dataclass constructor so
    # dataclasses.replace() cannot copy a verified marker onto modified fields.
    object.__setattr__(verified, "_verification_marker", _VERIFIED_MARKER)
    return verified


def verify_worker_anchor_receipt_transition(
    previous: VerifiedWorkerAnchorReceipt | None,
    current: VerifiedWorkerAnchorReceipt,
) -> VerifiedWorkerAnchorReceipt:
    """Verify one signed transition against its immediately preceding receipt."""
    if not is_verified_worker_anchor_receipt(current):
        raise WorkerAnchorReceiptError("A verifier-produced current worker anchor receipt is required.")
    if previous is None:
        if (current.sequence != 1 or current.previous_record_sha256 is not None
                or current.transition != "consume" or current.state.phase != "consumed"):
            raise WorkerAnchorReceiptError(
                "Worker anchor receipt chain must begin with the initial consume transition."
            )
        return current
    if not is_verified_worker_anchor_receipt(previous):
        raise WorkerAnchorReceiptError("A verifier-produced previous worker anchor receipt is required.")
    if (current.provider_id != previous.provider_id
            or current.namespace != previous.namespace
            or current.state.nonce_sha256 != previous.state.nonce_sha256):
        raise WorkerAnchorReceiptError("Worker anchor receipt chain changes provider, namespace or nonce identity.")
    if current.sequence != previous.sequence + 1:
        raise WorkerAnchorReceiptError("Worker anchor receipt sequence is not the next monotonic value.")
    if current.previous_record_sha256 != previous.record_sha256:
        raise WorkerAnchorReceiptError("Worker anchor receipt does not bind the exact previous record digest.")
    immutable_fields = ("nonce_sha256", "run_id", "manifest_sha256", "receipt_sha256", "archive_sha256")
    if any(getattr(current.state, name) != getattr(previous.state, name) for name in immutable_fields):
        raise WorkerAnchorReceiptError("Worker anchor receipt chain changes immutable run identity or content digests.")

    if previous.state.phase == "consumed":
        valid = (
            current.transition == "reserve_publication"
            and current.state.phase == "publishing"
            and current.state.artifact_id is not None
            and current.state.published_sha256 is None
        )
    elif previous.state.phase == "publishing":
        valid = (
            current.transition == "publish"
            and current.state.phase == "published"
            and current.state.artifact_id == previous.state.artifact_id
            and current.state.published_sha256 == previous.state.archive_sha256
        )
    else:
        valid = False
    if not valid:
        raise WorkerAnchorReceiptError(
            "Worker anchor receipt chain skips, reverses or conflicts with a lifecycle phase."
        )
    return current


def verify_worker_anchor_receipt_chain(
    receipts: Sequence[VerifiedWorkerAnchorReceipt],
) -> VerifiedWorkerAnchorReceipt:
    """Verify a complete one-to-three-record consume/publication receipt chain."""
    if (not isinstance(receipts, (tuple, list)) or not 1 <= len(receipts) <= 3):
        raise WorkerAnchorReceiptError("Worker anchor receipt chain must contain one to three receipts.")
    previous = None
    for receipt in receipts:
        previous = verify_worker_anchor_receipt_transition(previous, receipt)
    if previous is None:
        raise WorkerAnchorReceiptError("Worker anchor receipt chain is empty.")
    expected_length = {"consumed": 1, "publishing": 2, "published": 3}[previous.state.phase]
    if len(receipts) != expected_length:
        raise WorkerAnchorReceiptError("Worker anchor receipt chain is incomplete for its final lifecycle phase.")
    return previous
