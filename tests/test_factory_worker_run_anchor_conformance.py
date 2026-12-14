from __future__ import annotations

from dataclasses import asdict
import json
import sqlite3

from yaa_lite.factory.worker_run_anchor import WorkerRunReceiptState
from tests.worker_run_anchor_conformance import assert_worker_run_anchor_conformance


class SQLiteTestAnchor:
    """Persistent test-only adapter; it is not a production independent anchor."""

    def __init__(self, path):
        self.path = str(path)
        with sqlite3.connect(self.path, timeout=30) as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS worker_anchor ("
                "nonce_sha256 TEXT PRIMARY KEY, state_json TEXT NOT NULL)"
            )

    @staticmethod
    def _encode(state):
        return json.dumps(asdict(state), sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _decode(value):
        return WorkerRunReceiptState(**json.loads(value))

    def read(self, nonce_sha256):
        with sqlite3.connect(self.path, timeout=30) as connection:
            row = connection.execute(
                "SELECT state_json FROM worker_anchor WHERE nonce_sha256 = ?",
                (nonce_sha256,),
            ).fetchone()
        state = self._decode(row[0]) if row else None
        if state is not None and state.nonce_sha256 != nonce_sha256:
            raise ValueError("Stored worker-run state is bound to a different nonce key.")
        return state

    def compare_and_set(self, nonce_sha256, expected, replacement):
        if replacement.nonce_sha256 != nonce_sha256:
            raise ValueError("Replacement state is bound to a different nonce key.")
        if expected is not None and expected.nonce_sha256 != nonce_sha256:
            raise ValueError("Expected state is bound to a different nonce key.")
        expected_json = self._encode(expected) if expected is not None else None
        replacement_json = self._encode(replacement)
        with sqlite3.connect(self.path, timeout=30, isolation_level=None) as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT state_json FROM worker_anchor WHERE nonce_sha256 = ?",
                (nonce_sha256,),
            ).fetchone()
            current_json = row[0] if row else None
            if current_json != expected_json:
                connection.execute("ROLLBACK")
                return False
            if row is None:
                connection.execute(
                    "INSERT INTO worker_anchor(nonce_sha256, state_json) VALUES (?, ?)",
                    (nonce_sha256, replacement_json),
                )
            else:
                connection.execute(
                    "UPDATE worker_anchor SET state_json = ? WHERE nonce_sha256 = ?",
                    (replacement_json, nonce_sha256),
                )
            connection.execute("COMMIT")
            return True


def test_provider_conformance_harness_against_persistent_multi_client_test_adapter(tmp_path):
    database = tmp_path / "independent-anchor-test.sqlite3"
    assert_worker_run_anchor_conformance(
        lambda: SQLiteTestAnchor(database),
        prefix="sqlite test / provider:alpha",
    )
