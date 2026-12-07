"""Verifier for per-run signed worker-output receipts.

The hypervisor transport adapter is not implemented here. It must authenticate
VMID/CID and the Hyper-V socket/AF_VSOCK peer, compute the channel-binding
transcript digest, and deliver a one-time session secret through that channel.
This module verifies an HMAC proof binding the guest's ephemeral Ed25519 key to
the host challenge, then verifies the signed output receipt. It does not create
or authenticate the transport itself.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass
from hashlib import sha256
import hmac
import json
import re
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .worker_output import (
    MAX_OUTPUT_ARCHIVE_BYTES,
    ExpectedOutputFile,
    WorkerOutputError,
    WorkerOutputReceipt,
    WorkerOutputRequest,
    VerifiedWorkerOutput,
    _validate_expected_files,
    verify_worker_output_archive,
)

MAX_WORKER_CHANNEL_RECEIPT_BYTES = 64 * 1024
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_NONCE = re.compile(r"^[0-9a-f]{64}$")


class WorkerChannelReceiptError(RuntimeError):
    """A worker receipt is invalid or not bound to the active host challenge."""


_SESSION_MARKER = object()
_VERIFIED_RECEIPT_MARKER = object()
_VERIFIED_OUTPUT_MARKER = object()


@dataclass(frozen=True)
class WorkerChannelChallenge:
    run_id: str
    nonce: str
    manifest_sha256: str
    worker_image_sha256: str
    worker_policy_sha256: str
    transport_kind: str
    transport_binding_sha256: str
    expected_files: tuple[ExpectedOutputFile, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not _RUN_ID.fullmatch(self.run_id):
            raise WorkerChannelReceiptError("Worker channel run identity is invalid.")
        if not isinstance(self.nonce, str) or not _NONCE.fullmatch(self.nonce):
            raise WorkerChannelReceiptError("Worker channel nonce must be 256-bit lowercase hexadecimal.")
        for name, value in (
            ("manifest", self.manifest_sha256),
            ("worker image", self.worker_image_sha256),
            ("worker policy", self.worker_policy_sha256),
            ("transport binding", self.transport_binding_sha256),
        ):
            if not isinstance(value, str) or not _SHA256.fullmatch(value):
                raise WorkerChannelReceiptError(f"Worker channel {name} digest is invalid.")
        if not isinstance(self.transport_kind, str) or self.transport_kind not in {"hyperv_socket", "vsock"}:
            raise WorkerChannelReceiptError("Worker channel transport kind is unsupported.")
        try:
            _validate_expected_files(self.expected_files)
        except WorkerOutputError as exc:
            raise WorkerChannelReceiptError("Worker channel expected-output manifest is invalid.") from exc


@dataclass(frozen=True)
class AuthenticatedWorkerChannelSession:
    """Ephemeral guest key authenticated by a host-provided per-run secret."""
    challenge: WorkerChannelChallenge
    guest_public_key: bytes
    guest_key_sha256: str
    _verification_marker: object = None


@dataclass(frozen=True)
class AuthenticatedWorkerOutputReceipt:
    """Signed receipt verified against a key bound by the per-run HMAC handshake."""
    receipt: WorkerOutputReceipt
    guest_key_sha256: str
    transport_kind: str
    transport_binding_sha256: str
    receipt_sha256: str
    _verification_marker: object = None


@dataclass(frozen=True)
class AuthenticatedVerifiedWorkerOutput:
    output: VerifiedWorkerOutput
    guest_key_sha256: str
    transport_kind: str
    transport_binding_sha256: str
    receipt_sha256: str
    nonce_sha256: str
    _verification_marker: object = None


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise WorkerChannelReceiptError("Worker receipt JSON contains a duplicate key.")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    raise WorkerChannelReceiptError("Worker receipt JSON contains a non-standard numeric constant.")


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise WorkerChannelReceiptError("Worker receipt cannot be represented as canonical JSON.") from exc


def _parse_receipt(raw: bytes | str) -> dict[str, Any]:
    if isinstance(raw, bytes):
        if len(raw) > MAX_WORKER_CHANNEL_RECEIPT_BYTES:
            raise WorkerChannelReceiptError("Worker receipt exceeds the maximum size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise WorkerChannelReceiptError("Worker receipt must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise WorkerChannelReceiptError("Worker receipt must be valid UTF-8.") from exc
        if len(encoded) > MAX_WORKER_CHANNEL_RECEIPT_BYTES:
            raise WorkerChannelReceiptError("Worker receipt exceeds the maximum size.")
        text = raw
    else:
        raise WorkerChannelReceiptError("Worker receipt must be UTF-8 bytes or text.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except WorkerChannelReceiptError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise WorkerChannelReceiptError("Worker receipt is not valid strict JSON.") from exc
    if not isinstance(value, dict):
        raise WorkerChannelReceiptError("Worker receipt envelope must be a JSON object.")
    return value


def _expected_files_payload(files: tuple[ExpectedOutputFile, ...]) -> list[dict[str, object]]:
    return [
        {"path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
        for item in files
    ]


def _guest_key_binding_transcript(
    challenge: WorkerChannelChallenge,
    guest_public_key: bytes,
) -> bytes:
    key_id = sha256(guest_public_key).hexdigest()
    return _canonical_json({
        "protocol": "yaa-f3-worker-channel-v1",
        "run_id": challenge.run_id,
        "nonce": challenge.nonce,
        "manifest_sha256": challenge.manifest_sha256,
        "worker_image_sha256": challenge.worker_image_sha256,
        "worker_policy_sha256": challenge.worker_policy_sha256,
        "transport_kind": challenge.transport_kind,
        "transport_binding_sha256": challenge.transport_binding_sha256,
        "guest_key_sha256": key_id,
    })


def create_guest_key_binding_proof(
    guest_public_key: bytes,
    *,
    session_secret: bytes,
    challenge: WorkerChannelChallenge,
) -> str:
    """Create the guest-agent HMAC proof; keep the per-run secret memory-only."""
    if not isinstance(challenge, WorkerChannelChallenge):
        raise WorkerChannelReceiptError("An active host-generated worker channel challenge is required.")
    if not isinstance(guest_public_key, bytes) or len(guest_public_key) != 32:
        raise WorkerChannelReceiptError("Guest ephemeral Ed25519 public key is invalid.")
    if not isinstance(session_secret, bytes) or len(session_secret) != 32:
        raise WorkerChannelReceiptError("Worker channel session secret must be 256 bits.")
    proof = hmac.new(session_secret, _guest_key_binding_transcript(challenge, guest_public_key), "sha256").digest()
    return base64.b64encode(proof).decode("ascii")


def verify_guest_key_binding(
    guest_public_key: bytes,
    proof_text: str,
    *,
    session_secret: bytes,
    challenge: WorkerChannelChallenge,
) -> AuthenticatedWorkerChannelSession:
    """Bind the guest's ephemeral signing key to the one-time authenticated channel secret."""
    if not isinstance(challenge, WorkerChannelChallenge):
        raise WorkerChannelReceiptError("An active host-generated worker channel challenge is required.")
    if not isinstance(guest_public_key, bytes) or len(guest_public_key) != 32:
        raise WorkerChannelReceiptError("Guest ephemeral Ed25519 public key is invalid.")
    if not isinstance(session_secret, bytes) or len(session_secret) != 32:
        raise WorkerChannelReceiptError("Worker channel session secret must be 256 bits.")
    if not isinstance(proof_text, str) or len(proof_text) > 64:
        raise WorkerChannelReceiptError("Guest channel key-binding proof encoding is invalid.")
    try:
        supplied = base64.b64decode(proof_text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise WorkerChannelReceiptError("Guest channel key-binding proof is not valid base64.") from exc
    if len(supplied) != 32 or base64.b64encode(supplied).decode("ascii") != proof_text:
        raise WorkerChannelReceiptError("Guest channel key-binding proof must be canonical HMAC-SHA-256 base64.")
    expected = hmac.new(session_secret, _guest_key_binding_transcript(challenge, guest_public_key), "sha256").digest()
    if not hmac.compare_digest(supplied, expected):
        raise WorkerChannelReceiptError("Guest ephemeral key is not bound to the authenticated host channel.")
    return AuthenticatedWorkerChannelSession(
        challenge=challenge,
        guest_public_key=guest_public_key,
        guest_key_sha256=sha256(guest_public_key).hexdigest(),
        _verification_marker=_SESSION_MARKER,
    )


def verify_signed_worker_output_receipt(
    raw_receipt: bytes | str,
    *,
    session: AuthenticatedWorkerChannelSession,
    challenge: WorkerChannelChallenge,
) -> AuthenticatedWorkerOutputReceipt:
    """Verify a receipt after the guest signing key is HMAC-bound to this run's channel."""
    if (not isinstance(session, AuthenticatedWorkerChannelSession)
            or session._verification_marker is not _SESSION_MARKER):
        raise WorkerChannelReceiptError("A verifier-produced authenticated worker channel session is required.")
    if not isinstance(challenge, WorkerChannelChallenge) or session.challenge != challenge:
        raise WorkerChannelReceiptError("Worker channel session does not match the active host challenge.")
    guest_public_key = session.guest_public_key
    envelope = _parse_receipt(raw_receipt)
    if set(envelope) != {"schema_version", "key_id", "payload", "signature"}:
        raise WorkerChannelReceiptError("Worker receipt envelope has missing or unsupported fields.")
    if type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise WorkerChannelReceiptError("Unsupported worker receipt envelope version.")
    key_id = sha256(guest_public_key).hexdigest()
    if envelope["key_id"] != key_id:
        raise WorkerChannelReceiptError("Worker receipt key ID does not match the channel-provided guest key.")

    signature_text = envelope["signature"]
    if not isinstance(signature_text, str) or len(signature_text) > 128:
        raise WorkerChannelReceiptError("Worker receipt signature encoding is invalid.")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise WorkerChannelReceiptError("Worker receipt signature is not valid base64.") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
        raise WorkerChannelReceiptError("Worker receipt signature must be canonical Ed25519 base64.")

    payload = envelope["payload"]
    fields = {
        "schema_version", "run_id", "nonce", "manifest_sha256", "worker_image_sha256",
        "worker_policy_sha256", "transport_kind", "transport_binding_sha256",
        "archive_sha256", "archive_size_bytes", "files", "result",
    }
    if not isinstance(payload, dict) or set(payload) != fields:
        raise WorkerChannelReceiptError("Worker receipt payload has missing or unsupported fields.")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise WorkerChannelReceiptError("Unsupported worker receipt payload version.")
    comparisons = (
        (payload["run_id"], challenge.run_id, "run identity"),
        (payload["nonce"], challenge.nonce, "challenge nonce"),
        (payload["manifest_sha256"], challenge.manifest_sha256, "project manifest"),
        (payload["worker_image_sha256"], challenge.worker_image_sha256, "worker image"),
        (payload["worker_policy_sha256"], challenge.worker_policy_sha256, "worker policy"),
        (payload["transport_kind"], challenge.transport_kind, "transport kind"),
        (payload["transport_binding_sha256"], challenge.transport_binding_sha256, "transport binding"),
    )
    for actual, expected, label in comparisons:
        if actual != expected:
            raise WorkerChannelReceiptError(f"Worker receipt {label} does not match the active host challenge.")
    if not isinstance(payload["archive_sha256"], str) or not _SHA256.fullmatch(payload["archive_sha256"]):
        raise WorkerChannelReceiptError("Worker receipt archive SHA-256 is invalid.")
    archive_size = payload["archive_size_bytes"]
    if type(archive_size) is not int or not 1 <= archive_size <= MAX_OUTPUT_ARCHIVE_BYTES:
        raise WorkerChannelReceiptError("Worker receipt archive size is invalid.")
    if payload["result"] != "success":
        raise WorkerChannelReceiptError("Worker receipt does not report successful completion.")
    receipt_files = payload["files"]
    if not isinstance(receipt_files, list) or len(receipt_files) != len(challenge.expected_files):
        raise WorkerChannelReceiptError("Worker receipt file list differs from the host-declared output manifest.")
    for item in receipt_files:
        if (not isinstance(item, dict) or set(item) != {"path", "sha256", "size_bytes"}
                or not isinstance(item["path"], str)
                or not isinstance(item["sha256"], str) or not _SHA256.fullmatch(item["sha256"])
                or type(item["size_bytes"]) is not int or item["size_bytes"] < 0):
            raise WorkerChannelReceiptError("Worker receipt contains malformed output-file metadata.")
    if receipt_files != _expected_files_payload(challenge.expected_files):
        raise WorkerChannelReceiptError("Worker receipt file list differs from the host-declared output manifest.")

    signed_statement = _canonical_json({
        "schema_version": envelope["schema_version"],
        "key_id": key_id,
        "payload": payload,
    })
    try:
        Ed25519PublicKey.from_public_bytes(guest_public_key).verify(signature, signed_statement)
    except (InvalidSignature, ValueError) as exc:
        raise WorkerChannelReceiptError("Worker receipt signature verification failed.") from exc

    receipt = WorkerOutputReceipt(
        run_id=challenge.run_id,
        nonce=challenge.nonce,
        manifest_sha256=challenge.manifest_sha256,
        archive_sha256=payload["archive_sha256"],
        archive_size_bytes=archive_size,
    )
    return AuthenticatedWorkerOutputReceipt(
        receipt=receipt,
        guest_key_sha256=key_id,
        transport_kind=challenge.transport_kind,
        transport_binding_sha256=challenge.transport_binding_sha256,
        receipt_sha256=sha256(_canonical_json(envelope)).hexdigest(),
        _verification_marker=_VERIFIED_RECEIPT_MARKER,
    )


def verify_authenticated_worker_output_archive(
    archive: bytes,
    raw_receipt: bytes | str,
    *,
    session: AuthenticatedWorkerChannelSession,
    challenge: WorkerChannelChallenge,
    request: WorkerOutputRequest,
) -> AuthenticatedVerifiedWorkerOutput:
    """Verify the signed receipt then validate exact archive bytes without extraction."""
    if not isinstance(request, WorkerOutputRequest):
        raise WorkerChannelReceiptError("An active host-generated worker output request is required.")
    if (request.run_id != challenge.run_id or request.nonce != challenge.nonce
            or request.manifest_sha256 != challenge.manifest_sha256
            or request.expected_files != challenge.expected_files):
        raise WorkerChannelReceiptError("Worker output request differs from the active authenticated channel challenge.")
    authenticated = verify_signed_worker_output_receipt(
        raw_receipt, session=session, challenge=challenge
    )
    try:
        verified = verify_worker_output_archive(archive, request, authenticated.receipt)
    except WorkerOutputError as exc:
        raise WorkerChannelReceiptError("Signed worker receipt passed but archive validation failed.") from exc
    return AuthenticatedVerifiedWorkerOutput(
        output=verified,
        guest_key_sha256=authenticated.guest_key_sha256,
        transport_kind=authenticated.transport_kind,
        transport_binding_sha256=authenticated.transport_binding_sha256,
        receipt_sha256=authenticated.receipt_sha256,
        nonce_sha256=sha256(challenge.nonce.encode("ascii")).hexdigest(),
        _verification_marker=_VERIFIED_OUTPUT_MARKER,
    )
