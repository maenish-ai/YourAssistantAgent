from __future__ import annotations

import base64
from datetime import datetime, timezone
import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.backend_attestation import (
    BackendApprovalPolicy,
    BackendAttestationError,
    is_verified_backend_attestation,
    verify_signed_backend_attestation,
)

NOW = datetime(2026, 12, 7, 6, 0, 0, tzinfo=timezone.utc)
KEY_ID = "f3-review-2026"
IMPLEMENTATION = "a" * 64
IMAGE = "b" * 64
REPORT = "c" * 64


def _policy(**changes):
    values = {
        "backend_id": "hyperv-windows",
        "backend_version": "1.0.0",
        "implementation_sha256": IMPLEMENTATION,
        "worker_image_sha256": IMAGE,
        "host_platforms": ("windows",),
        "isolation_level": "vm",
        "network_mode": "offline",
        "resource_policy_ids": ("standard-v1",),
        "build_profile_ids": ("windows-installer-v1",),
        "minimum_review_epoch": 4,
    }
    values.update(changes)
    return BackendApprovalPolicy(**values)


def _payload(**changes):
    value = {
        "schema_version": 1,
        "backend_id": "hyperv-windows",
        "backend_version": "1.0.0",
        "implementation_sha256": IMPLEMENTATION,
        "worker_image_sha256": IMAGE,
        "host_platforms": ["windows"],
        "isolation_level": "vm",
        "network_mode": "offline",
        "resource_policy_ids": ["standard-v1"],
        "build_profile_ids": ["windows-installer-v1"],
        "review_id": "F3-REVIEW-2026-001",
        "review_report_sha256": REPORT,
        "review_epoch": 4,
        "issued_at": "2026-12-07T05:00:00Z",
        "expires_at": "2026-12-08T05:00:00Z",
    }
    value.update(changes)
    return value


def _signed(payload=None, *, key=None):
    key = key or Ed25519PrivateKey.generate()
    payload = _payload() if payload is None else payload
    signed = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    envelope = {
        "schema_version": 1,
        "key_id": KEY_ID,
        "payload": payload,
        "signature": base64.b64encode(key.sign(signed)).decode("ascii"),
    }
    raw = json.dumps(envelope, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw, {KEY_ID: public}


def _verify(raw, keys, **kwargs):
    return verify_signed_backend_attestation(
        raw, keys, approval_policy=_policy(), now=NOW, **kwargs
    )


def test_valid_signed_review_attestation_is_verified_but_not_an_execution_token():
    raw, keys = _signed()
    verified = _verify(raw, keys)
    assert is_verified_backend_attestation(verified)
    assert verified.backend_id == "hyperv-windows"
    assert verified.review_epoch == 4
    assert len(verified.attestation_sha256) == 64
    assert is_verified_backend_attestation(object()) is False


def test_fabricated_capability_claims_without_trusted_signature_are_rejected():
    raw, _keys = _signed()
    with pytest.raises(BackendAttestationError, match="not present"):
        _verify(raw, {})


def test_unknown_revoked_and_wrong_review_keys_are_rejected():
    raw, keys = _signed()
    other_key = Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    with pytest.raises(BackendAttestationError, match="not present"):
        _verify(raw, {"other": other_key})
    with pytest.raises(BackendAttestationError, match="signature verification failed"):
        _verify(raw, {KEY_ID: other_key})
    with pytest.raises(BackendAttestationError, match="revoked"):
        _verify(raw, keys, revoked_key_ids={KEY_ID})


def test_implementation_and_worker_image_must_match_independent_measurements():
    raw, keys = _signed()
    with pytest.raises(BackendAttestationError, match="implementation digest"):
        verify_signed_backend_attestation(
            raw, keys, approval_policy=_policy(implementation_sha256="d" * 64), now=NOW
        )
    with pytest.raises(BackendAttestationError, match="worker image digest"):
        verify_signed_backend_attestation(
            raw, keys, approval_policy=_policy(worker_image_sha256="e" * 64), now=NOW
        )


def test_backend_version_platform_policy_and_profile_are_exactly_bound():
    cases = (
        (_payload(backend_version="1.0.1"), "backend version"),
        (_payload(host_platforms=["linux"]), "host platforms"),
        (_payload(isolation_level="hardened_container"), "isolation level"),
        (_payload(network_mode="internet"), "network policy"),
        (_payload(resource_policy_ids=["unbounded"]), "resource policies"),
        (_payload(build_profile_ids=["android-debug-apk-v1"]), "build profiles"),
    )
    for payload, message in cases:
        signed_candidate, candidate_keys = _signed(payload)
        with pytest.raises(BackendAttestationError, match=message):
            _verify(signed_candidate, candidate_keys)


def test_review_epoch_floor_is_enforced_without_boolean_coercion():
    raw, keys = _signed(_payload(review_epoch=3))
    with pytest.raises(BackendAttestationError, match="anti-rollback floor"):
        _verify(raw, keys)
    valid_raw, valid_keys = _signed()
    with pytest.raises(BackendAttestationError, match="policy is malformed"):
        verify_signed_backend_attestation(
            valid_raw, valid_keys, approval_policy=_policy(minimum_review_epoch=True), now=NOW
        )


def test_expired_future_and_overlong_attestations_are_rejected():
    for payload, message in (
        (_payload(expires_at="2026-12-07T05:59:59Z"), "not currently valid"),
        (_payload(issued_at="2026-12-07T07:00:00Z", expires_at="2026-12-08T07:00:00Z"), "future"),
        (_payload(expires_at="2027-04-01T05:00:00Z"), "exceeds 90 days"),
    ):
        raw, keys = _signed(payload)
        with pytest.raises(BackendAttestationError, match=message):
            _verify(raw, keys)


def test_duplicate_keys_unsupported_fields_and_noncanonical_signature_are_rejected():
    raw, keys = _signed()
    duplicate = raw.replace('"schema_version":1', '"schema_version":1,"schema_version":1', 1)
    with pytest.raises(BackendAttestationError, match="duplicate"):
        _verify(duplicate, keys)
    envelope = json.loads(raw)
    envelope["unexpected"] = True
    with pytest.raises(BackendAttestationError, match="envelope"):
        _verify(json.dumps(envelope), keys)
    envelope = json.loads(raw)
    envelope["signature"] = "not-base64!"
    with pytest.raises(BackendAttestationError, match="base64"):
        _verify(json.dumps(envelope), keys)


def test_payload_must_be_signed_and_exactly_schema_versioned():
    raw, keys = _signed()
    envelope = json.loads(raw)
    envelope["payload"]["review_id"] = "tampered"
    with pytest.raises(BackendAttestationError, match="signature verification failed"):
        _verify(json.dumps(envelope), keys)
    raw, keys = _signed(_payload(schema_version=True))
    with pytest.raises(BackendAttestationError, match="payload version"):
        _verify(raw, keys)


def test_malformed_code_owned_policy_fails_closed():
    raw, keys = _signed()
    invalid_policies = (
        _policy(host_platforms=([],)),
        _policy(resource_policy_ids=("bad id",)),
        _policy(build_profile_ids=()),
        _policy(isolation_level="process"),
        _policy(minimum_review_epoch=0),
    )
    for policy in invalid_policies:
        with pytest.raises(BackendAttestationError, match="policy is malformed"):
            verify_signed_backend_attestation(raw, keys, approval_policy=policy, now=NOW)
