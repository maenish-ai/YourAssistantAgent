from __future__ import annotations

import base64
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.worker_run_anchor import WorkerRunReceiptState
from yaa_lite.factory.worker_run_anchor_receipts import (
    MAX_WORKER_ANCHOR_RECEIPT_BYTES,
    WORKER_RUN_ANCHOR_NAMESPACE,
    WorkerAnchorReceiptError,
    WorkerAnchorReceiptKey,
    is_verified_worker_anchor_receipt,
    verify_signed_worker_anchor_receipt,
    verify_worker_anchor_receipt_chain,
    verify_worker_anchor_receipt_transition,
)

NOW = datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)
PROVIDER = "test-provider"
KEY_ID = "anchor-key-01"
NONCE = "a" * 64
MANIFEST = "b" * 64
RECEIPT = "c" * 64
ARCHIVE = "d" * 64


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _digest(value):
    return sha256(_canonical(value)).hexdigest()


def _trust(
    *,
    provider_ids=(PROVIDER,),
    namespaces=(WORKER_RUN_ANCHOR_NAMESPACE,),
    not_before="2026-01-01T00:00:00Z",
    not_after="2027-01-01T00:00:00Z",
):
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    key = WorkerAnchorReceiptKey(
        key_id=KEY_ID,
        public_key=public,
        not_before=not_before,
        not_after=not_after,
        provider_ids=tuple(sorted(provider_ids)),
        namespaces=tuple(sorted(namespaces)),
    )
    return private, {KEY_ID: key}


def _signed_receipt(
    private,
    state,
    *,
    sequence,
    previous_record_sha256,
    transition,
    provider_id=PROVIDER,
    namespace=WORKER_RUN_ANCHOR_NAMESPACE,
    key_id=KEY_ID,
    issued_at="2026-12-07T05:00:00Z",
    record_sha256=None,
    transition_sha256=None,
    extra_payload=None,
):
    record = asdict(state)
    record_digest = _digest(record) if record_sha256 is None else record_sha256
    transition_data = {
        "protocol": "yaa-worker-anchor-transition-v1",
        "provider_id": provider_id,
        "namespace": namespace,
        "nonce_sha256": state.nonce_sha256,
        "sequence": sequence,
        "previous_record_sha256": previous_record_sha256,
        "record_sha256": record_digest,
        "transition": transition,
    }
    transition_digest = _digest(transition_data) if transition_sha256 is None else transition_sha256
    payload = {
        "schema_version": 1,
        "provider_id": provider_id,
        "namespace": namespace,
        "sequence": sequence,
        "previous_record_sha256": previous_record_sha256,
        "record": record,
        "record_sha256": record_digest,
        "transition": transition,
        "transition_sha256": transition_digest,
        "issued_at": issued_at,
    }
    if extra_payload:
        payload.update(extra_payload)
    statement = {"schema_version": 1, "key_id": key_id, "payload": payload}
    signature = private.sign(_canonical(statement))
    envelope = {**statement, "signature": base64.b64encode(signature).decode("ascii")}
    return json.dumps(envelope, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _states():
    consumed = WorkerRunReceiptState(
        nonce_sha256=NONCE,
        run_id="run-001",
        manifest_sha256=MANIFEST,
        receipt_sha256=RECEIPT,
        archive_sha256=ARCHIVE,
    )
    publishing = replace(consumed, phase="publishing", artifact_id="artifact-001")
    published = replace(publishing, phase="published", published_sha256=ARCHIVE)
    return consumed, publishing, published


def _verified_chain(*, now=NOW):
    private, trust = _trust()
    consumed, publishing, published = _states()
    raw1 = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None, transition="consume"
    )
    digest1 = _digest(asdict(consumed))
    raw2 = _signed_receipt(
        private, publishing, sequence=2, previous_record_sha256=digest1,
        transition="reserve_publication",
    )
    digest2 = _digest(asdict(publishing))
    raw3 = _signed_receipt(
        private, published, sequence=3, previous_record_sha256=digest2,
        transition="publish",
    )
    verified = [
        verify_signed_worker_anchor_receipt(raw, trust, expected_provider_id=PROVIDER, now=now)
        for raw in (raw1, raw2, raw3)
    ]
    return private, trust, (raw1, raw2, raw3), tuple(verified)


def test_valid_signed_receipts_verify_complete_monotonic_publication_chain():
    _private, _trust_store, raw, verified = _verified_chain()
    assert all(is_verified_worker_anchor_receipt(item) for item in verified)
    assert [item.sequence for item in verified] == [1, 2, 3]
    assert [item.transition for item in verified] == ["consume", "reserve_publication", "publish"]
    final = verify_worker_anchor_receipt_chain(verified)
    assert final.state.phase == "published"
    assert final.state.published_sha256 == ARCHIVE
    assert final.receipt_sha256 == sha256(_canonical(json.loads(raw[2]))).hexdigest()


def test_transition_verifier_rejects_skips_gaps_and_wrong_previous_digest():
    private, trust = _trust()
    consumed, publishing, published = _states()
    raw1 = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    verified1 = verify_signed_worker_anchor_receipt(raw1, trust, expected_provider_id=PROVIDER, now=NOW)
    raw2 = _signed_receipt(
        private, published, sequence=2, previous_record_sha256=verified1.record_sha256,
        transition="publish",
    )
    verified2 = verify_signed_worker_anchor_receipt(raw2, trust, expected_provider_id=PROVIDER, now=NOW)
    with pytest.raises(WorkerAnchorReceiptError, match="skips, reverses"):
        verify_worker_anchor_receipt_transition(verified1, verified2)

    raw3 = _signed_receipt(
        private, publishing, sequence=3, previous_record_sha256=verified1.record_sha256,
        transition="reserve_publication",
    )
    verified3 = verify_signed_worker_anchor_receipt(raw3, trust, expected_provider_id=PROVIDER, now=NOW)
    with pytest.raises(WorkerAnchorReceiptError, match="next monotonic"):
        verify_worker_anchor_receipt_transition(verified1, verified3)


def test_transition_verifier_rejects_changed_identity_and_artifact_id():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    raw1 = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    verified1 = verify_signed_worker_anchor_receipt(raw1, trust, expected_provider_id=PROVIDER, now=NOW)
    changed = replace(consumed, phase="publishing", artifact_id="artifact-other", manifest_sha256="e" * 64)
    raw2 = _signed_receipt(
        private, changed, sequence=2, previous_record_sha256=verified1.record_sha256,
        transition="reserve_publication",
    )
    verified2 = verify_signed_worker_anchor_receipt(raw2, trust, expected_provider_id=PROVIDER, now=NOW)
    with pytest.raises(WorkerAnchorReceiptError, match="changes immutable"):
        verify_worker_anchor_receipt_transition(verified1, verified2)


def test_chain_must_start_with_consume_and_be_complete_for_its_phase():
    private, trust = _trust()
    consumed, publishing, _published = _states()
    bad_first = _signed_receipt(
        private, publishing, sequence=1, previous_record_sha256=None,
        transition="reserve_publication",
    )
    verified_bad_first = verify_signed_worker_anchor_receipt(
        bad_first, trust, expected_provider_id=PROVIDER, now=NOW
    )
    with pytest.raises(WorkerAnchorReceiptError, match="begin with the initial consume"):
        verify_worker_anchor_receipt_transition(None, verified_bad_first)

    first = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    second = _signed_receipt(
        private, publishing, sequence=2, previous_record_sha256=_digest(asdict(consumed)),
        transition="reserve_publication",
    )
    v1 = verify_signed_worker_anchor_receipt(first, trust, expected_provider_id=PROVIDER, now=NOW)
    v2 = verify_signed_worker_anchor_receipt(second, trust, expected_provider_id=PROVIDER, now=NOW)
    assert verify_worker_anchor_receipt_chain([v1]).state.phase == "consumed"
    assert verify_worker_anchor_receipt_chain([v1, v2]).state.phase == "publishing"


def test_provider_namespace_and_pinned_key_scope_are_enforced():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    raw_wrong_provider = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", provider_id="other-provider",
    )
    with pytest.raises(WorkerAnchorReceiptError, match="provider identity"):
        verify_signed_worker_anchor_receipt(
            raw_wrong_provider, trust, expected_provider_id=PROVIDER, now=NOW
        )

    raw_wrong_namespace = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", namespace="yaa-other-namespace",
    )
    with pytest.raises(WorkerAnchorReceiptError, match="namespace is unsupported"):
        verify_signed_worker_anchor_receipt(
            raw_wrong_namespace, trust, expected_provider_id=PROVIDER, now=NOW
        )

    _private, wrong_scope = _trust(provider_ids=("other-provider",))
    raw = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    with pytest.raises(WorkerAnchorReceiptError, match="not authorized"):
        verify_signed_worker_anchor_receipt(raw, wrong_scope, expected_provider_id=PROVIDER, now=NOW)


def test_unknown_revoked_and_invalid_signing_keys_fail_closed():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    raw = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    with pytest.raises(WorkerAnchorReceiptError, match="revoked"):
        verify_signed_worker_anchor_receipt(
            raw, trust, expected_provider_id=PROVIDER, revoked_key_ids={KEY_ID}, now=NOW
        )
    with pytest.raises(WorkerAnchorReceiptError, match="not present"):
        verify_signed_worker_anchor_receipt(
            raw, {}, expected_provider_id=PROVIDER, now=NOW
        )

    other_private = Ed25519PrivateKey.generate()
    bad_signature = _signed_receipt(
        other_private, consumed, sequence=1, previous_record_sha256=None, transition="consume"
    )
    with pytest.raises(WorkerAnchorReceiptError, match="signature verification failed"):
        verify_signed_worker_anchor_receipt(bad_signature, trust, expected_provider_id=PROVIDER, now=NOW)


def test_record_and_transition_digests_are_bound_to_signed_contents():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    bad_record_digest = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", record_sha256="f" * 64,
    )
    with pytest.raises(WorkerAnchorReceiptError, match="record digest does not match"):
        verify_signed_worker_anchor_receipt(
            bad_record_digest, trust, expected_provider_id=PROVIDER, now=NOW
        )
    bad_transition_digest = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", transition_sha256="e" * 64,
    )
    with pytest.raises(WorkerAnchorReceiptError, match="transition digest does not match"):
        verify_signed_worker_anchor_receipt(
            bad_transition_digest, trust, expected_provider_id=PROVIDER, now=NOW
        )


def test_duplicate_json_keys_unknown_fields_and_nonstandard_constants_rejected():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    with pytest.raises(WorkerAnchorReceiptError, match="duplicate object key"):
        verify_signed_worker_anchor_receipt(
            '{"schema_version":1,"schema_version":1}', trust,
            expected_provider_id=PROVIDER, now=NOW,
        )

    unknown = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", extra_payload={"unreviewed": True},
    )
    with pytest.raises(WorkerAnchorReceiptError, match="missing or unsupported fields"):
        verify_signed_worker_anchor_receipt(unknown, trust, expected_provider_id=PROVIDER, now=NOW)
    with pytest.raises(WorkerAnchorReceiptError, match="non-standard numeric"):
        verify_signed_worker_anchor_receipt(
            '{"schema_version":NaN}', trust, expected_provider_id=PROVIDER, now=NOW
        )
    with pytest.raises(WorkerAnchorReceiptError, match="maximum size"):
        verify_signed_worker_anchor_receipt(
            " " * (MAX_WORKER_ANCHOR_RECEIPT_BYTES + 1), trust,
            expected_provider_id=PROVIDER, now=NOW,
        )
    with pytest.raises(WorkerAnchorReceiptError, match="valid UTF-8"):
        verify_signed_worker_anchor_receipt(b"\xff", trust, expected_provider_id=PROVIDER, now=NOW)


def test_sequence_type_and_previous_digest_are_strict():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    raw_bool_sequence = _signed_receipt(
        private, consumed, sequence=True, previous_record_sha256=None, transition="consume"
    )
    with pytest.raises(WorkerAnchorReceiptError, match="sequence is invalid"):
        verify_signed_worker_anchor_receipt(
            raw_bool_sequence, trust, expected_provider_id=PROVIDER, now=NOW
        )
    raw_missing_previous = _signed_receipt(
        private, consumed, sequence=2, previous_record_sha256=None, transition="consume"
    )
    with pytest.raises(WorkerAnchorReceiptError, match="previous-record digest is invalid"):
        verify_signed_worker_anchor_receipt(
            raw_missing_previous, trust, expected_provider_id=PROVIDER, now=NOW
        )
    raw_first_with_previous = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256="a" * 64, transition="consume"
    )
    with pytest.raises(WorkerAnchorReceiptError, match="cannot name a previous record"):
        verify_signed_worker_anchor_receipt(
            raw_first_with_previous, trust, expected_provider_id=PROVIDER, now=NOW
        )


def test_key_validity_is_checked_at_signing_time_and_revocation_is_immediate():
    private, trust = _trust(
        not_before="2026-01-01T00:00:00Z", not_after="2026-12-01T00:00:00Z"
    )
    consumed, _publishing, _published = _states()
    historical = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", issued_at="2026-11-30T23:59:00Z",
    )
    later = datetime(2028, 1, 1, tzinfo=timezone.utc)
    assert verify_signed_worker_anchor_receipt(
        historical, trust, expected_provider_id=PROVIDER, now=later
    ).state == consumed
    with pytest.raises(WorkerAnchorReceiptError, match="revoked"):
        verify_signed_worker_anchor_receipt(
            historical, trust, expected_provider_id=PROVIDER,
            revoked_key_ids={KEY_ID}, now=later,
        )

    outside_window = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", issued_at="2026-12-01T00:00:00Z",
    )
    with pytest.raises(WorkerAnchorReceiptError, match="outside its key validity"):
        verify_signed_worker_anchor_receipt(
            outside_window, trust, expected_provider_id=PROVIDER, now=later
        )


def test_future_issue_time_naive_clock_and_malformed_key_window_fail():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    future = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", issued_at="2026-12-07T07:00:00Z",
    )
    with pytest.raises(WorkerAnchorReceiptError, match="in the future"):
        verify_signed_worker_anchor_receipt(future, trust, expected_provider_id=PROVIDER, now=NOW)
    with pytest.raises(WorkerAnchorReceiptError, match="timezone-aware"):
        verify_signed_worker_anchor_receipt(
            future, trust, expected_provider_id=PROVIDER,
            now=datetime(2026, 12, 7, 6, 0),
        )
    with pytest.raises(WorkerAnchorReceiptError, match="timezone-aware"):
        verify_signed_worker_anchor_receipt(
            future, trust, expected_provider_id=PROVIDER, now=0,
        )

    _private, malformed = _trust(not_before="2025-01-01T00:00:00Z", not_after="2027-01-02T00:00:00Z")
    with pytest.raises(WorkerAnchorReceiptError, match="exceeds one year"):
        verify_signed_worker_anchor_receipt(
            _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume"),
            malformed, expected_provider_id=PROVIDER, now=NOW,
        )


def test_malformed_key_records_and_noncanonical_signature_encoding_fail():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    raw = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    envelope = json.loads(raw)
    envelope["signature"] = "not-base64"
    bad_encoding = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    with pytest.raises(WorkerAnchorReceiptError, match="not valid base64"):
        verify_signed_worker_anchor_receipt(bad_encoding, trust, expected_provider_id=PROVIDER, now=NOW)

    key = trust[KEY_ID]
    malformed = {KEY_ID: replace(key, public_key=b"short")}
    with pytest.raises(WorkerAnchorReceiptError, match="record is malformed"):
        verify_signed_worker_anchor_receipt(raw, malformed, expected_provider_id=PROVIDER, now=NOW)
    wrong_namespace = {KEY_ID: replace(key, namespaces=("other",))}
    with pytest.raises(WorkerAnchorReceiptError, match="namespace scope is malformed|not authorized"):
        verify_signed_worker_anchor_receipt(raw, wrong_namespace, expected_provider_id=PROVIDER, now=NOW)


def test_noncanonical_timestamp_and_invalid_state_are_rejected():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    bad_time = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None,
        transition="consume", issued_at="2026-12-07T05:00:00+00:00",
    )
    with pytest.raises(WorkerAnchorReceiptError, match="canonical UTC timestamp"):
        verify_signed_worker_anchor_receipt(bad_time, trust, expected_provider_id=PROVIDER, now=NOW)

    raw = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    envelope = json.loads(raw)
    envelope["payload"]["record"]["phase"] = "unknown"
    bad_state = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    with pytest.raises(WorkerAnchorReceiptError, match="invalid worker-run state"):
        verify_signed_worker_anchor_receipt(bad_state, trust, expected_provider_id=PROVIDER, now=NOW)


def test_unverified_objects_cannot_be_used_to_advance_a_chain():
    _private, _trust_store, _raw, verified = _verified_chain()
    forged = replace(verified[0], sequence=2)
    assert not is_verified_worker_anchor_receipt(forged)
    with pytest.raises(WorkerAnchorReceiptError, match="verifier-produced"):
        verify_worker_anchor_receipt_transition(forged, verified[1])
    with pytest.raises(WorkerAnchorReceiptError, match="current worker anchor receipt"):
        verify_worker_anchor_receipt_transition(None, object())


def test_signature_covers_key_id_even_when_two_pins_share_the_same_public_key():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    raw = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    envelope = json.loads(raw)
    envelope["key_id"] = "anchor-key-alternate"
    original = trust[KEY_ID]
    alternate = replace(original, key_id="anchor-key-alternate")
    trust_with_alias = {KEY_ID: original, alternate.key_id: alternate}
    tampered = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    with pytest.raises(WorkerAnchorReceiptError, match="signature verification failed"):
        verify_signed_worker_anchor_receipt(
            tampered, trust_with_alias, expected_provider_id=PROVIDER, now=NOW
        )


def test_chain_rejects_provider_or_nonce_switch_and_terminal_rewrite():
    private, trust = _trust(provider_ids=(PROVIDER, "other-provider"))
    consumed, publishing, published = _states()
    first_raw = _signed_receipt(
        private, consumed, sequence=1, previous_record_sha256=None, transition="consume"
    )
    first = verify_signed_worker_anchor_receipt(
        first_raw, trust, expected_provider_id=PROVIDER, now=NOW
    )

    other_provider_raw = _signed_receipt(
        private, publishing, sequence=2, previous_record_sha256=first.record_sha256,
        transition="reserve_publication", provider_id="other-provider",
    )
    other_provider = verify_signed_worker_anchor_receipt(
        other_provider_raw, trust, expected_provider_id="other-provider", now=NOW
    )
    with pytest.raises(WorkerAnchorReceiptError, match="changes provider"):
        verify_worker_anchor_receipt_transition(first, other_provider)

    other_nonce_state = replace(publishing, nonce_sha256="e" * 64)
    other_nonce_raw = _signed_receipt(
        private, other_nonce_state, sequence=2, previous_record_sha256=first.record_sha256,
        transition="reserve_publication",
    )
    other_nonce = verify_signed_worker_anchor_receipt(
        other_nonce_raw, trust, expected_provider_id=PROVIDER, now=NOW
    )
    with pytest.raises(WorkerAnchorReceiptError, match="changes provider, namespace or nonce"):
        verify_worker_anchor_receipt_transition(first, other_nonce)

    published_first = _signed_receipt(
        private, published, sequence=3, previous_record_sha256="f" * 64,
        transition="publish",
    )
    published_verified = verify_signed_worker_anchor_receipt(
        published_first, trust, expected_provider_id=PROVIDER, now=NOW
    )
    terminal_rewrite_state = replace(published, phase="publishing", published_sha256=None)
    terminal_rewrite_raw = _signed_receipt(
        private, terminal_rewrite_state, sequence=4,
        previous_record_sha256=published_verified.record_sha256,
        transition="reserve_publication",
    )
    terminal_rewrite = verify_signed_worker_anchor_receipt(
        terminal_rewrite_raw, trust, expected_provider_id=PROVIDER, now=NOW
    )
    with pytest.raises(WorkerAnchorReceiptError, match="skips, reverses or conflicts"):
        verify_worker_anchor_receipt_transition(published_verified, terminal_rewrite)


def test_published_transition_cannot_change_reserved_artifact_id_or_archive_digest():
    private, trust = _trust()
    consumed, publishing, _published = _states()
    first = verify_signed_worker_anchor_receipt(
        _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume"),
        trust, expected_provider_id=PROVIDER, now=NOW,
    )
    second = verify_signed_worker_anchor_receipt(
        _signed_receipt(
            private, publishing, sequence=2, previous_record_sha256=first.record_sha256,
            transition="reserve_publication",
        ),
        trust, expected_provider_id=PROVIDER, now=NOW,
    )
    changed_artifact = replace(publishing, phase="published", artifact_id="artifact-other", published_sha256=ARCHIVE)
    third = verify_signed_worker_anchor_receipt(
        _signed_receipt(
            private, changed_artifact, sequence=3, previous_record_sha256=second.record_sha256,
            transition="publish",
        ),
        trust, expected_provider_id=PROVIDER, now=NOW,
    )
    with pytest.raises(WorkerAnchorReceiptError, match="skips, reverses or conflicts"):
        verify_worker_anchor_receipt_transition(second, third)


def test_verifier_can_require_the_exact_cas_replacement_state():
    private, trust = _trust()
    consumed, _publishing, _published = _states()
    raw = _signed_receipt(private, consumed, sequence=1, previous_record_sha256=None, transition="consume")
    assert verify_signed_worker_anchor_receipt(
        raw, trust, expected_provider_id=PROVIDER, expected_state=consumed, now=NOW
    ).state == consumed
    with pytest.raises(WorkerAnchorReceiptError, match="exact expected replacement"):
        verify_signed_worker_anchor_receipt(
            raw, trust, expected_provider_id=PROVIDER,
            expected_state=replace(consumed, run_id="different-run"), now=NOW,
        )
    with pytest.raises(WorkerAnchorReceiptError, match="validated receipt-state"):
        verify_signed_worker_anchor_receipt(
            raw, trust, expected_provider_id=PROVIDER, expected_state=object(), now=NOW,
        )
