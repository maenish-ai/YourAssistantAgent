"""Offline verification of signed F3 backend review attestations.

Not wired to a build backend. Expected digests and review keys must come from
code-owned, independently provisioned sources. This module cannot measure a
process/VM/host or provide durable anti-rollback storage.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import re
from hashlib import sha256
from typing import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

MAX_BACKEND_ATTESTATION_BYTES = 32 * 1024
MAX_BACKEND_ATTESTATION_VALIDITY = timedelta(days=90)
MAX_BACKEND_REVIEW_KEY_VALIDITY = timedelta(days=365)
MAX_BACKEND_REVIEW_EPOCH = (1 << 63) - 1
_CLOCK_SKEW = timedelta(minutes=5)
_KEY_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_BACKEND_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,79}$")
_REVIEW_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$")
_PROFILE_ID = re.compile(r"^[a-z][a-z0-9_-]{0,79}$")
_POLICY_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_UTC_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_VERIFIED_MARKER = object()


class BackendAttestationError(RuntimeError):
    """A backend review attestation cannot authorize the requested backend."""


@dataclass(frozen=True)
class BackendApprovalPolicy:
    """Expected values supplied by the app's code-owned backend registry."""
    backend_id: str
    backend_version: str
    implementation_sha256: str
    worker_image_sha256: str
    host_platforms: tuple[str, ...]
    isolation_level: str
    network_mode: str
    resource_policy_ids: tuple[str, ...]
    build_profile_ids: tuple[str, ...]
    minimum_review_epoch: int


@dataclass(frozen=True)
class BackendReviewKey:
    """Pinned review key with explicit validity and backend scope."""
    key_id: str
    public_key: bytes
    not_before: str
    not_after: str
    backend_ids: tuple[str, ...]


@dataclass(frozen=True)
class VerifiedBackendAttestation:
    key_id: str
    backend_id: str
    backend_version: str
    implementation_sha256: str
    worker_image_sha256: str
    review_id: str
    review_report_sha256: str
    review_epoch: int
    issued_at: str
    expires_at: str
    attestation_sha256: str
    _verification_marker: object = field(default=None, repr=False, compare=False)


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise BackendAttestationError("Backend attestation is not canonical JSON data.") from exc


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise BackendAttestationError("Backend attestation JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise BackendAttestationError("Backend attestation contains a non-standard numeric constant.")


def _parse_json(raw: bytes | str) -> dict:
    if isinstance(raw, bytes):
        if len(raw) > MAX_BACKEND_ATTESTATION_BYTES:
            raise BackendAttestationError("Backend attestation exceeds the maximum size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise BackendAttestationError("Backend attestation must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise BackendAttestationError("Backend attestation must be valid UTF-8.") from exc
        if len(encoded) > MAX_BACKEND_ATTESTATION_BYTES:
            raise BackendAttestationError("Backend attestation exceeds the maximum size.")
        text = raw
    else:
        raise BackendAttestationError("Backend attestation must be UTF-8 bytes or text.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except BackendAttestationError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise BackendAttestationError("Backend attestation is not valid strict JSON.") from exc
    if not isinstance(value, dict):
        raise BackendAttestationError("Backend attestation envelope must be a JSON object.")
    return value


def _parse_utc(value: object, label: str) -> datetime:
    if not isinstance(value, str) or not _UTC_TIMESTAMP.fullmatch(value):
        raise BackendAttestationError(f"Backend attestation {label} must be a canonical UTC timestamp.")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise BackendAttestationError(f"Backend attestation {label} is not a valid UTC timestamp.") from exc


def _string_list(value: object, label: str, pattern: re.Pattern[str], maximum: int) -> tuple[str, ...]:
    if (not isinstance(value, list) or not 1 <= len(value) <= maximum
            or any(not isinstance(item, str) or not pattern.fullmatch(item) for item in value)
            or value != sorted(set(value))):
        raise BackendAttestationError(f"Backend attestation {label} must be sorted, unique and valid.")
    return tuple(value)


def _validate_policy(policy: BackendApprovalPolicy) -> None:
    if not isinstance(policy, BackendApprovalPolicy):
        raise BackendAttestationError("A code-owned backend approval policy is required.")
    if (not isinstance(policy.backend_id, str) or not _BACKEND_ID.fullmatch(policy.backend_id)
            or not isinstance(policy.backend_version, str) or not _VERSION.fullmatch(policy.backend_version)
            or not isinstance(policy.implementation_sha256, str) or not _SHA256.fullmatch(policy.implementation_sha256)
            or not isinstance(policy.worker_image_sha256, str) or not _SHA256.fullmatch(policy.worker_image_sha256)
            or not isinstance(policy.host_platforms, tuple) or not policy.host_platforms
            or any(not isinstance(item, str) or item not in {"windows", "linux"} for item in policy.host_platforms)
            or tuple(sorted(set(policy.host_platforms))) != policy.host_platforms
            or not isinstance(policy.isolation_level, str) or policy.isolation_level not in {"vm", "hardened_container"}
            or not isinstance(policy.network_mode, str) or policy.network_mode != "offline"
            or not isinstance(policy.resource_policy_ids, tuple) or not policy.resource_policy_ids
            or any(not isinstance(item, str) or not _POLICY_ID.fullmatch(item) for item in policy.resource_policy_ids)
            or tuple(sorted(set(policy.resource_policy_ids))) != policy.resource_policy_ids
            or not isinstance(policy.build_profile_ids, tuple) or not policy.build_profile_ids
            or any(not isinstance(item, str) or not _PROFILE_ID.fullmatch(item) for item in policy.build_profile_ids)
            or tuple(sorted(set(policy.build_profile_ids))) != policy.build_profile_ids
            or type(policy.minimum_review_epoch) is not int
            or not 1 <= policy.minimum_review_epoch <= MAX_BACKEND_REVIEW_EPOCH):
        raise BackendAttestationError("Code-owned backend approval policy is malformed or unsupported.")


def verify_signed_backend_attestation(
    raw: bytes | str,
    trusted_review_keys: Mapping[str, BackendReviewKey],
    *,
    approval_policy: BackendApprovalPolicy,
    revoked_key_ids: set[str] | frozenset[str] = frozenset(),
    now: datetime | None = None,
) -> VerifiedBackendAttestation:
    """Verify a review statement; this is not a runtime measurement or execution token."""
    if not isinstance(trusted_review_keys, Mapping) or not isinstance(revoked_key_ids, (set, frozenset)):
        raise BackendAttestationError("Pinned review keys and a revocation set are required.")
    _validate_policy(approval_policy)
    current = datetime.now(timezone.utc) if now is None else now
    if (not isinstance(current, datetime) or current.tzinfo is None
            or current.utcoffset() is None):
        raise BackendAttestationError("Current verification time must be timezone-aware.")
    current = current.astimezone(timezone.utc)

    envelope = _parse_json(raw)
    if set(envelope) != {"schema_version", "key_id", "payload", "signature"}:
        raise BackendAttestationError("Backend attestation envelope has missing or unsupported fields.")
    if type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise BackendAttestationError("Unsupported backend attestation envelope version.")
    key_id = envelope["key_id"]
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        raise BackendAttestationError("Backend attestation review key ID is invalid.")
    if key_id in revoked_key_ids:
        raise BackendAttestationError("Backend attestation review key has been revoked.")
    review_key = trusted_review_keys.get(key_id)
    if not isinstance(review_key, BackendReviewKey):
        raise BackendAttestationError("Backend attestation review key is not present in the pinned trust store.")
    if (review_key.key_id != key_id or not isinstance(review_key.public_key, bytes)
            or len(review_key.public_key) != 32):
        raise BackendAttestationError("Pinned backend review-key record is malformed.")
    if (not isinstance(review_key.backend_ids, tuple) or not review_key.backend_ids
            or any(not isinstance(item, str) or not _BACKEND_ID.fullmatch(item) for item in review_key.backend_ids)
            or tuple(sorted(set(review_key.backend_ids))) != review_key.backend_ids):
        raise BackendAttestationError("Pinned backend review-key scope is malformed.")
    key_not_before = _parse_utc(review_key.not_before, "review key not_before")
    key_not_after = _parse_utc(review_key.not_after, "review key not_after")
    if (key_not_before >= key_not_after
            or key_not_after - key_not_before > MAX_BACKEND_REVIEW_KEY_VALIDITY):
        raise BackendAttestationError("Pinned backend review-key validity window is invalid or exceeds one year.")
    signature_text = envelope["signature"]
    if not isinstance(signature_text, str) or len(signature_text) > 128:
        raise BackendAttestationError("Backend attestation signature encoding is invalid.")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise BackendAttestationError("Backend attestation signature is not valid base64.") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
        raise BackendAttestationError("Backend attestation signature must be canonical 64-byte Ed25519 base64.")

    payload = envelope["payload"]
    fields = {
        "schema_version", "backend_id", "backend_version", "implementation_sha256",
        "worker_image_sha256", "host_platforms", "isolation_level", "network_mode",
        "resource_policy_ids", "build_profile_ids", "review_id", "review_report_sha256",
        "review_epoch", "issued_at", "expires_at",
    }
    if not isinstance(payload, dict) or set(payload) != fields:
        raise BackendAttestationError("Backend attestation payload has missing or unsupported fields.")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise BackendAttestationError("Unsupported backend attestation payload version.")
    if (not isinstance(payload["backend_id"], str) or not _BACKEND_ID.fullmatch(payload["backend_id"])
            or not isinstance(payload["backend_version"], str) or not _VERSION.fullmatch(payload["backend_version"])
            or not isinstance(payload["implementation_sha256"], str) or not _SHA256.fullmatch(payload["implementation_sha256"])
            or not isinstance(payload["worker_image_sha256"], str) or not _SHA256.fullmatch(payload["worker_image_sha256"])):
        raise BackendAttestationError("Backend attestation identity or digest fields are invalid.")
    if (not isinstance(payload["isolation_level"], str)
            or payload["isolation_level"] not in {"vm", "hardened_container"}
            or payload["network_mode"] != "offline"):
        raise BackendAttestationError("Backend attestation isolation or network policy is unsupported.")
    host_platforms = _string_list(payload["host_platforms"], "host platforms", re.compile(r"^(windows|linux)$"), 2)
    resource_ids = _string_list(payload["resource_policy_ids"], "resource policies", _POLICY_ID, 16)
    profile_ids = _string_list(payload["build_profile_ids"], "build profiles", _PROFILE_ID, 32)
    review_id, report_digest = payload["review_id"], payload["review_report_sha256"]
    if not isinstance(review_id, str) or not _REVIEW_ID.fullmatch(review_id) or not isinstance(report_digest, str) or not _SHA256.fullmatch(report_digest):
        raise BackendAttestationError("Backend attestation review evidence is invalid.")
    epoch = payload["review_epoch"]
    if (type(epoch) is not int or not 1 <= epoch <= MAX_BACKEND_REVIEW_EPOCH
            or epoch < approval_policy.minimum_review_epoch):
        raise BackendAttestationError(
            "Backend attestation review epoch is below the trusted anti-rollback floor or out of range."
        )

    issued = _parse_utc(payload["issued_at"], "issued_at")
    expires = _parse_utc(payload["expires_at"], "expires_at")
    if issued > current + _CLOCK_SKEW:
        raise BackendAttestationError("Backend attestation issue time is in the future.")
    if expires <= current or expires <= issued:
        raise BackendAttestationError("Backend attestation is not currently valid.")
    if expires - issued > MAX_BACKEND_ATTESTATION_VALIDITY:
        raise BackendAttestationError("Backend attestation validity exceeds 90 days.")
    if current < key_not_before or current >= key_not_after or issued < key_not_before or issued >= key_not_after:
        raise BackendAttestationError("Backend attestation review key is outside its validity window.")
    if payload["backend_id"] not in review_key.backend_ids:
        raise BackendAttestationError("Backend attestation review key is not authorized for this backend.")

    comparisons = (
        (payload["backend_id"], approval_policy.backend_id, "backend ID"),
        (payload["backend_version"], approval_policy.backend_version, "backend version"),
        (payload["implementation_sha256"], approval_policy.implementation_sha256, "implementation digest"),
        (payload["worker_image_sha256"], approval_policy.worker_image_sha256, "worker image digest"),
        (host_platforms, approval_policy.host_platforms, "host platforms"),
        (payload["isolation_level"], approval_policy.isolation_level, "isolation level"),
        (payload["network_mode"], approval_policy.network_mode, "network mode"),
        (resource_ids, approval_policy.resource_policy_ids, "resource policies"),
        (profile_ids, approval_policy.build_profile_ids, "build profiles"),
    )
    for actual, expected, label in comparisons:
        if actual != expected:
            raise BackendAttestationError(f"Backend attestation {label} does not match the code-owned approval policy.")

    try:
        signed_statement = _canonical_json({
            "schema_version": envelope["schema_version"],
            "key_id": key_id,
            "payload": payload,
        })
        Ed25519PublicKey.from_public_bytes(review_key.public_key).verify(signature, signed_statement)
    except (InvalidSignature, ValueError) as exc:
        raise BackendAttestationError("Backend attestation signature verification failed.") from exc

    return VerifiedBackendAttestation(
        key_id=key_id, backend_id=payload["backend_id"], backend_version=payload["backend_version"],
        implementation_sha256=payload["implementation_sha256"], worker_image_sha256=payload["worker_image_sha256"],
        review_id=review_id, review_report_sha256=report_digest, review_epoch=epoch,
        issued_at=payload["issued_at"], expires_at=payload["expires_at"],
        attestation_sha256=sha256(_canonical_json(envelope)).hexdigest(),
        _verification_marker=_VERIFIED_MARKER,
    )


def is_verified_backend_attestation(value: object) -> bool:
    """Return whether a value was produced by this module's verifier."""
    return isinstance(value, VerifiedBackendAttestation) and value._verification_marker is _VERIFIED_MARKER
