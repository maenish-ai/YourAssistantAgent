from __future__ import annotations

from base64 import b64encode
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import sqlite3

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.worker_run_anchor import WorkerRunReceiptState
from yaa_lite.factory.worker_run_anchor_receipts import (
    WORKER_RUN_ANCHOR_NAMESPACE,
    WorkerAnchorReceiptKey,
    verify_signed_worker_anchor_receipt,
)
from tests.worker_run_anchor_signed_conformance import (
    assert_signed_worker_run_anchor_conformance,
)


PROVIDER_ID = "test-provider-instance"
KEY_ID = "test-provider-signing-key"
NOW = datetime.now(timezone.utc).replace(microsecond=0)
PRIVATE_KEY = Ed25519PrivateKey.generate()
PRIVATE_KEY_BYTES = PRIVATE_KEY.private_bytes(
    encoding=serialization.Encoding.Raw,
    format=serialization.PrivateFormat.Raw,
    encryption_algorithm=serialization.NoEncryption(),
)
PUBLIC_KEY = PRIVATE_KEY.public_key().public_bytes(
    encoding=serialization.Encoding.Raw,
    format=serialization.PublicFormat.Raw,
)
TRUSTED_KEYS = {
    KEY_ID: WorkerAnchorReceiptKey(
        key_id=KEY_ID,
        public_key=PUBLIC_KEY,
        not_before=(NOW - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        not_after=(NOW + timedelta(days=364)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        provider_ids=(PROVIDER_ID,),
        namespaces=(WORKER_RUN_ANCHOR_NAMESPACE,),
    )
}


def _canonical_json(value):
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8", errors="strict")


def _record_digest(state):
    return sha256(_canonical_json(asdict(state))).hexdigest()


def _transition_digest(state, sequence, previous_record_sha256, record_sha256, transition):
    return sha256(_canonical_json({
        "protocol": "yaa-worker-anchor-transition-v1",
        "provider_id": PROVIDER_ID,
        "namespace": WORKER_RUN_ANCHOR_NAMESPACE,
        "nonce_sha256": state.nonce_sha256,
        "sequence": sequence,
        "previous_record_sha256": previous_record_sha256,
        "record_sha256": record_sha256,
        "transition": transition,
    })).hexdigest()


class SignedSQLiteTestAnchor:
    """Persistent signed test adapter; SQLite is not a production independent anchor."""

    def __init__(self, path):
        self.path = str(path)
        with sqlite3.connect(self.path, timeout=30) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS signed_worker_anchor ("
                "nonce_sha256 TEXT PRIMARY KEY, state_json TEXT NOT NULL, receipt_json BLOB NOT NULL)"
            )

    def read_signed(self, nonce_sha256):
        with sqlite3.connect(self.path, timeout=30) as connection:
            row = connection.execute(
                "SELECT receipt_json FROM signed_worker_anchor WHERE nonce_sha256 = ?",
                (nonce_sha256,),
            ).fetchone()
        return bytes(row[0]) if row else None

    def _sign(self, state, sequence, previous_record_sha256, transition):
        record = asdict(state)
        record_sha256 = _record_digest(state)
        payload = {
            "schema_version": 1,
            "provider_id": PROVIDER_ID,
            "namespace": WORKER_RUN_ANCHOR_NAMESPACE,
            "sequence": sequence,
            "previous_record_sha256": previous_record_sha256,
            "record": record,
            "record_sha256": record_sha256,
            "transition": transition,
            "transition_sha256": _transition_digest(
                state, sequence, previous_record_sha256, record_sha256, transition
            ),
            "issued_at": NOW.strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        statement = _canonical_json({
            "schema_version": 1,
            "key_id": KEY_ID,
            "payload": payload,
        })
        signature = Ed25519PrivateKey.from_private_bytes(PRIVATE_KEY_BYTES).sign(statement)
        return _canonical_json({
            "schema_version": 1,
            "key_id": KEY_ID,
            "payload": payload,
            "signature": b64encode(signature).decode("ascii"),
        })

    def compare_and_set_signed(self, nonce_sha256, expected, replacement):
        if not isinstance(replacement, WorkerRunReceiptState):
            raise TypeError("replacement must be a WorkerRunReceiptState")
        if replacement.nonce_sha256 != nonce_sha256:
            raise ValueError("Replacement state is bound to a different nonce key.")
        if expected is not None and (
            not isinstance(expected, WorkerRunReceiptState)
            or expected.nonce_sha256 != nonce_sha256
        ):
            raise ValueError("Expected state is bound to a different nonce key.")

        with sqlite3.connect(self.path, timeout=30, isolation_level=None) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT state_json, receipt_json FROM signed_worker_anchor WHERE nonce_sha256 = ?",
                (nonce_sha256,),
            ).fetchone()
            current = WorkerRunReceiptState(**json.loads(row[0])) if row else None
            current_raw = bytes(row[1]) if row else None
            previous_receipt = None
            if current_raw is not None:
                previous_receipt = verify_signed_worker_anchor_receipt(
                    current_raw,
                    TRUSTED_KEYS,
                    expected_provider_id=PROVIDER_ID,
                    expected_state=current,
                    now=NOW,
                )

            # A retry after a lost response returns the exact existing receipt,
            # but only when the caller names the exact predecessor record.
            if current == replacement and previous_receipt is not None:
                expected_previous = None if expected is None else _record_digest(expected)
                if previous_receipt.previous_record_sha256 == expected_previous:
                    connection.execute("COMMIT")
                    return current_raw
                connection.execute("ROLLBACK")
                return None

            if current != expected:
                connection.execute("ROLLBACK")
                return None

            if previous_receipt is None:
                if replacement.phase != "consumed":
                    connection.execute("ROLLBACK")
                    raise ValueError("The first signed transition must consume a nonce.")
                sequence, previous_digest, transition = 1, None, "consume"
            elif current.phase == "consumed" and replacement.phase == "publishing":
                sequence = previous_receipt.sequence + 1
                previous_digest = previous_receipt.record_sha256
                transition = "reserve_publication"
            elif current.phase == "publishing" and replacement.phase == "published":
                if replacement.artifact_id != current.artifact_id:
                    connection.execute("ROLLBACK")
                    raise ValueError("Publication must preserve the reserved artifact identity.")
                if replacement.published_sha256 != current.archive_sha256:
                    connection.execute("ROLLBACK")
                    raise ValueError("Publication digest must match the authenticated archive.")
                sequence = previous_receipt.sequence + 1
                previous_digest = previous_receipt.record_sha256
                transition = "publish"
            else:
                connection.execute("ROLLBACK")
                raise ValueError("Invalid signed worker-run state transition.")

            raw = self._sign(replacement, sequence, previous_digest, transition)
            state_json = _canonical_json(asdict(replacement)).decode("utf-8")
            if row is None:
                connection.execute(
                    "INSERT INTO signed_worker_anchor(nonce_sha256, state_json, receipt_json) VALUES (?, ?, ?)",
                    (nonce_sha256, state_json, raw),
                )
            else:
                connection.execute(
                    "UPDATE signed_worker_anchor SET state_json = ?, receipt_json = ? WHERE nonce_sha256 = ?",
                    (state_json, raw, nonce_sha256),
                )
            connection.execute("COMMIT")
            return raw


def test_signed_provider_adapter_conformance_against_persistent_sqlite_test_double(tmp_path):
    database = tmp_path / "signed-worker-anchor-test.sqlite3"
    assert_signed_worker_run_anchor_conformance(
        lambda: SignedSQLiteTestAnchor(database),
        TRUSTED_KEYS,
        expected_provider_id=PROVIDER_ID,
        prefix="sqlite signed adapter conformance",
        now=NOW,
    )


def test_signed_adapter_rejects_replacement_under_another_nonce_key(tmp_path):
    anchor = SignedSQLiteTestAnchor(tmp_path / "nonce-binding.sqlite3")
    state = WorkerRunReceiptState(
        nonce_sha256=sha256(b"expected-nonce").hexdigest(),
        run_id="nonce-binding-test",
        manifest_sha256=sha256(b"manifest").hexdigest(),
        receipt_sha256=sha256(b"receipt").hexdigest(),
        archive_sha256=sha256(b"archive").hexdigest(),
    )
    with pytest.raises(ValueError, match="different nonce key"):
        anchor.compare_and_set_signed(sha256(b"other-nonce").hexdigest(), None, state)


def test_signed_adapter_does_not_mint_a_new_receipt_for_exact_retry(tmp_path):
    anchor = SignedSQLiteTestAnchor(tmp_path / "idempotent.sqlite3")
    state = WorkerRunReceiptState(
        nonce_sha256=sha256(b"idempotent-nonce").hexdigest(),
        run_id="idempotent-test",
        manifest_sha256=sha256(b"manifest").hexdigest(),
        receipt_sha256=sha256(b"receipt").hexdigest(),
        archive_sha256=sha256(b"archive").hexdigest(),
    )
    first = anchor.compare_and_set_signed(state.nonce_sha256, None, state)
    second = anchor.compare_and_set_signed(state.nonce_sha256, None, state)
    assert first == second
    verified = verify_signed_worker_anchor_receipt(
        first, TRUSTED_KEYS, expected_provider_id=PROVIDER_ID, expected_state=state, now=NOW
    )
    assert verified.sequence == 1
    assert verified.transition == "consume"
