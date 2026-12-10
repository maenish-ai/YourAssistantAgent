from __future__ import annotations

import base64
from hashlib import sha256
import io
import json
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.worker_channel import (
    WorkerChannelChallenge,
    create_guest_key_binding_proof,
    verify_authenticated_worker_output_archive,
    verify_guest_key_binding,
)
from yaa_lite.factory.worker_output import ExpectedOutputFile, WorkerOutputRequest
from yaa_lite.factory.worker_run_anchor import (
    WorkerRunAnchorError,
    WorkerRunReceiptState,
    consume_verified_worker_output,
)

RUN_ID = "anchored-run-001"
NONCE = "a" * 64
MANIFEST = "b" * 64
IMAGE = "c" * 64
POLICY = "d" * 64
BINDING = "e" * 64


class FakeRunAnchor:
    def __init__(self):
        self.states = {}
        self.fail_read = False
        self.commit_then_lose = False
        self.malformed_cas = False

    def read(self, nonce_sha256):
        if self.fail_read:
            raise OSError("offline")
        return self.states.get(nonce_sha256)

    def compare_and_set(self, nonce_sha256, expected, replacement):
        if self.malformed_cas:
            return 1
        if self.states.get(nonce_sha256) != expected:
            return False
        self.states[nonce_sha256] = replacement
        return not self.commit_then_lose


def _verified_output(*, data=b"anchor output", run_id=RUN_ID, nonce=NONCE, manifest=MANIFEST):
    file_entry = ExpectedOutputFile("app.bin", sha256(data).hexdigest(), len(data))
    challenge = WorkerChannelChallenge(
        run_id=run_id, nonce=nonce, manifest_sha256=manifest,
        worker_image_sha256=IMAGE, worker_policy_sha256=POLICY,
        transport_kind="vsock", transport_binding_sha256=BINDING,
        expected_files=(file_entry,),
    )
    archive_buffer = io.BytesIO()
    with zipfile.ZipFile(archive_buffer, "w", compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr("app.bin", data)
    archive = archive_buffer.getvalue()
    request = WorkerOutputRequest(run_id, nonce, manifest, (file_entry,))
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    payload = {
        "schema_version": 1, "run_id": run_id, "nonce": nonce,
        "manifest_sha256": manifest, "worker_image_sha256": IMAGE,
        "worker_policy_sha256": POLICY, "transport_kind": "vsock",
        "transport_binding_sha256": BINDING,
        "archive_sha256": sha256(archive).hexdigest(), "archive_size_bytes": len(archive),
        "files": [{"path": "app.bin", "sha256": file_entry.sha256, "size_bytes": file_entry.size_bytes}],
        "result": "success",
    }
    key_id = sha256(public).hexdigest()
    statement = {"schema_version": 1, "key_id": key_id, "payload": payload}
    signature = private.sign(json.dumps(statement, sort_keys=True, separators=(",", ":")).encode())
    raw = json.dumps({**statement, "signature": base64.b64encode(signature).decode()}, sort_keys=True, separators=(",", ":"))
    secret = b"s" * 32
    proof = create_guest_key_binding_proof(public, session_secret=secret, challenge=challenge)
    session = verify_guest_key_binding(public, proof, session_secret=secret, challenge=challenge)
    return verify_authenticated_worker_output_archive(
        archive, raw, session=session, challenge=challenge, request=request
    )


def test_worker_run_anchor_consumes_once_and_marks_exact_replay_idempotent():
    output = _verified_output()
    anchor = FakeRunAnchor()
    first = consume_verified_worker_output(output, anchor=anchor)
    assert first.newly_consumed is True
    assert first.state.run_id == RUN_ID
    assert first.state.nonce_sha256 == sha256(NONCE.encode("ascii")).hexdigest()
    second = consume_verified_worker_output(output, anchor=anchor)
    assert second.newly_consumed is False
    assert second.state == first.state


def test_worker_run_anchor_rejects_same_nonce_with_different_receipt_or_manifest():
    anchor = FakeRunAnchor()
    first = _verified_output(data=b"first")
    second = _verified_output(data=b"second")
    consume_verified_worker_output(first, anchor=anchor)
    with pytest.raises(WorkerRunAnchorError, match="different receipt"):
        consume_verified_worker_output(second, anchor=anchor)


def test_worker_run_anchor_fails_closed_when_unavailable_or_cas_is_malformed():
    output = _verified_output()
    offline = FakeRunAnchor()
    offline.fail_read = True
    with pytest.raises(WorkerRunAnchorError, match="unavailable"):
        consume_verified_worker_output(output, anchor=offline)
    malformed = FakeRunAnchor()
    malformed.malformed_cas = True
    with pytest.raises(WorkerRunAnchorError, match="malformed CAS"):
        consume_verified_worker_output(output, anchor=malformed)


def test_worker_run_anchor_reconciles_lost_cas_response_without_republishing():
    output = _verified_output()
    anchor = FakeRunAnchor()
    anchor.commit_then_lose = True
    result = consume_verified_worker_output(output, anchor=anchor)
    assert result.newly_consumed is False
    assert anchor.states[result.state.nonce_sha256] == result.state


def test_worker_run_anchor_rejects_forged_or_unvalidated_output_objects():
    from yaa_lite.factory.worker_channel import AuthenticatedVerifiedWorkerOutput
    forged = AuthenticatedVerifiedWorkerOutput(
        output=None, guest_key_sha256="f" * 64, transport_kind="vsock",
        transport_binding_sha256=BINDING, receipt_sha256="a" * 64, nonce_sha256="b" * 64,
    )
    with pytest.raises(WorkerRunAnchorError, match="verifier-produced"):
        consume_verified_worker_output(forged, anchor=FakeRunAnchor())


def test_worker_run_receipt_state_rejects_invalid_digest_and_run_id():
    with pytest.raises(WorkerRunAnchorError, match="digest"):
        WorkerRunReceiptState("bad", RUN_ID, MANIFEST, "a" * 64, "b" * 64)
    with pytest.raises(WorkerRunAnchorError, match="run ID"):
        WorkerRunReceiptState("a" * 64, "../run", MANIFEST, "a" * 64, "b" * 64)


def test_worker_publication_journal_tracks_consumed_publishing_and_published_states():
    from yaa_lite.factory.worker_run_anchor import begin_worker_output_publication, mark_worker_output_published
    output = _verified_output()
    anchor = FakeRunAnchor()
    consumed = consume_verified_worker_output(output, anchor=anchor).state
    assert consumed.phase == "consumed"
    publishing = begin_worker_output_publication(output, anchor=anchor, artifact_id="export-001")
    assert publishing.phase == "publishing"
    assert publishing.artifact_id == "export-001"
    assert begin_worker_output_publication(output, anchor=anchor, artifact_id="export-001") == publishing
    with pytest.raises(WorkerRunAnchorError, match="differs from the validated"):
        mark_worker_output_published(output, anchor=anchor, artifact_id="export-001", actual_sha256="f" * 64)
    published = mark_worker_output_published(
        output, anchor=anchor, artifact_id="export-001", actual_sha256=output.output.archive_sha256
    )
    assert published.phase == "published"
    assert published.published_sha256 == output.output.archive_sha256
    assert mark_worker_output_published(
        output, anchor=anchor, artifact_id="export-001", actual_sha256=output.output.archive_sha256
    ) == published
    assert begin_worker_output_publication(output, anchor=anchor, artifact_id="export-001") == published


def test_worker_publication_journal_rejects_wrong_artifact_and_unreserved_completion():
    from yaa_lite.factory.worker_run_anchor import begin_worker_output_publication, mark_worker_output_published
    output = _verified_output()
    anchor = FakeRunAnchor()
    consume_verified_worker_output(output, anchor=anchor)
    with pytest.raises(WorkerRunAnchorError, match="reserved"):
        mark_worker_output_published(output, anchor=anchor, artifact_id="export-001", actual_sha256=output.output.archive_sha256)
    begin_worker_output_publication(output, anchor=anchor, artifact_id="export-001")
    with pytest.raises(WorkerRunAnchorError, match="another artifact ID"):
        begin_worker_output_publication(output, anchor=anchor, artifact_id="export-002")
    with pytest.raises(WorkerRunAnchorError, match="reserved for this artifact"):
        mark_worker_output_published(output, anchor=anchor, artifact_id="export-002", actual_sha256=output.output.archive_sha256)


def test_worker_publication_journal_reconciles_lost_transition_response():
    from yaa_lite.factory.worker_run_anchor import begin_worker_output_publication
    output = _verified_output()
    anchor = FakeRunAnchor()
    consume_verified_worker_output(output, anchor=anchor)
    anchor.commit_then_lose = True
    state = begin_worker_output_publication(output, anchor=anchor, artifact_id="export-lost-response")
    assert state.phase == "publishing"
    assert state.artifact_id == "export-lost-response"


def test_worker_publication_journal_accepts_concurrent_monotonic_completion():
    from dataclasses import replace
    from yaa_lite.factory.worker_run_anchor import begin_worker_output_publication
    output = _verified_output()

    class CompletedDuringCas(FakeRunAnchor):
        def compare_and_set(self, nonce_sha256, expected, replacement):
            if replacement.phase == "publishing":
                self.states[nonce_sha256] = replace(
                    replacement, phase="published", published_sha256=replacement.archive_sha256
                )
                return False
            return super().compare_and_set(nonce_sha256, expected, replacement)

    anchor = CompletedDuringCas()
    consume_verified_worker_output(output, anchor=anchor)
    state = begin_worker_output_publication(output, anchor=anchor, artifact_id="export-concurrent")
    assert state.phase == "published"
    assert state.published_sha256 == output.output.archive_sha256


def test_worker_run_receipt_state_rejects_invalid_publication_metadata():
    with pytest.raises(WorkerRunAnchorError, match="phase"):
        WorkerRunReceiptState("a" * 64, RUN_ID, MANIFEST, "b" * 64, "c" * 64, phase=[])
    with pytest.raises(WorkerRunAnchorError, match="artifact ID"):
        WorkerRunReceiptState("a" * 64, RUN_ID, MANIFEST, "b" * 64, "c" * 64, phase="publishing", artifact_id="../escape")
    with pytest.raises(WorkerRunAnchorError, match="must match"):
        WorkerRunReceiptState(
            "a" * 64, RUN_ID, MANIFEST, "b" * 64, "c" * 64,
            phase="published", artifact_id="export-001", published_sha256="d" * 64,
        )


class LockedFakeRunAnchor(FakeRunAnchor):
    """Thread-safe linearizable test double; never a production anchor."""
    def __init__(self):
        import threading
        super().__init__()
        self._lock = threading.Lock()

    def read(self, nonce_sha256):
        with self._lock:
            if self.fail_read:
                raise OSError("offline")
            return self.states.get(nonce_sha256)

    def compare_and_set(self, nonce_sha256, expected, replacement):
        with self._lock:
            if self.malformed_cas:
                return 1
            if self.states.get(nonce_sha256) != expected:
                return False
            self.states[nonce_sha256] = replacement
            return not self.commit_then_lose


def test_worker_run_anchor_concurrent_exact_replays_consume_nonce_once():
    from concurrent.futures import ThreadPoolExecutor

    output = _verified_output()
    anchor = LockedFakeRunAnchor()
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda _index: consume_verified_worker_output(output, anchor=anchor), range(32)))
    assert sum(item.newly_consumed for item in results) == 1
    assert all(item.state == results[0].state for item in results)
    assert len(anchor.states) == 1


def test_worker_run_anchor_concurrent_conflicting_receipts_have_one_winner():
    from concurrent.futures import ThreadPoolExecutor
    import threading

    outputs = (_verified_output(data=b"race-a"), _verified_output(data=b"race-b"))
    anchor = LockedFakeRunAnchor()
    barrier = threading.Barrier(2)

    def consume(output):
        barrier.wait(timeout=5)
        try:
            return consume_verified_worker_output(output, anchor=anchor)
        except WorkerRunAnchorError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(consume, outputs))
    assert sum(result is not None for result in results) == 1
    assert len(anchor.states) == 1


def test_worker_publication_reservation_is_idempotent_under_concurrency():
    from concurrent.futures import ThreadPoolExecutor
    from yaa_lite.factory.worker_run_anchor import begin_worker_output_publication

    output = _verified_output()
    anchor = LockedFakeRunAnchor()
    artifact_id = "concurrent-artifact-001"
    with ThreadPoolExecutor(max_workers=12) as pool:
        states = list(pool.map(
            lambda _index: begin_worker_output_publication(output, anchor=anchor, artifact_id=artifact_id),
            range(24),
        ))
    assert all(state == states[0] for state in states)
    assert states[0].phase == "publishing"
    assert states[0].artifact_id == artifact_id
    assert len(anchor.states) == 1
