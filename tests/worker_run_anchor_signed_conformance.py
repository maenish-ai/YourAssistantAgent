"""Provider-neutral conformance checks for signed worker-run anchor receipts.

Production adapters must expose read_signed() and compare_and_set_signed().
A successful mutation returns the provider's immutable signed receipt; a CAS
conflict returns None. These checks exercise adapter behavior through fresh
clients, but a local test double cannot establish provider independence,
durability, distributed linearizability or rollback resistance.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import threading
from typing import Callable, Mapping, Protocol

from yaa_lite.factory.worker_run_anchor import WorkerRunReceiptState
from yaa_lite.factory.worker_run_anchor_receipts import (
    WorkerAnchorReceiptError,
    WorkerAnchorReceiptKey,
    VerifiedWorkerAnchorReceipt,
    verify_signed_worker_anchor_receipt,
    verify_worker_anchor_receipt_chain,
    verify_worker_anchor_receipt_transition,
)


class SignedWorkerRunAnchorClient(Protocol):
    """Minimal client contract required from a provider-specific adapter."""

    def read_signed(self, nonce_sha256: str) -> bytes | str | None: ...

    def compare_and_set_signed(
        self,
        nonce_sha256: str,
        expected: WorkerRunReceiptState | None,
        replacement: WorkerRunReceiptState,
    ) -> bytes | str | None: ...


def _digest(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _require_receipt(
    raw: bytes | str | None,
    *,
    trusted_receipt_keys: Mapping[str, WorkerAnchorReceiptKey],
    expected_provider_id: str,
    expected_state: WorkerRunReceiptState,
    now: datetime,
) -> VerifiedWorkerAnchorReceipt:
    if not isinstance(raw, (bytes, str)):
        raise AssertionError("A successful signed anchor mutation must return its receipt bytes.")
    try:
        return verify_signed_worker_anchor_receipt(
            raw,
            trusted_receipt_keys,
            expected_provider_id=expected_provider_id,
            expected_state=expected_state,
            now=now,
        )
    except WorkerAnchorReceiptError as exc:
        raise AssertionError("Provider returned an invalid signed worker-run receipt.") from exc


def assert_signed_worker_run_anchor_conformance(
    anchor_factory: Callable[[], SignedWorkerRunAnchorClient],
    trusted_receipt_keys: Mapping[str, WorkerAnchorReceiptKey],
    *,
    expected_provider_id: str,
    prefix: str,
    now: datetime | None = None,
) -> None:
    """Exercise signed receipts, exact retries, 32-client CAS and lost responses.

    The adapter contract is deliberately small: reads return the latest signed
    receipt or None; a successful exact CAS returns the committed receipt; a
    conflict returns None. Exact retries must return the original receipt,
    not mint a new sequence. The helper never assumes a timed-out write failed.
    """
    if not isinstance(prefix, str) or not prefix:
        raise ValueError("A unique signed-anchor conformance prefix is required.")
    if not isinstance(expected_provider_id, str) or not expected_provider_id:
        raise ValueError("A pinned provider identity is required.")
    current_time = datetime.now(timezone.utc) if now is None else now
    if (not isinstance(current_time, datetime) or current_time.tzinfo is None
            or current_time.utcoffset() is None):
        raise ValueError("Signed-anchor conformance time must be timezone-aware.")
    current_time = current_time.astimezone(timezone.utc)

    nonce = _digest(prefix + ":signed-race-nonce")
    identity = _digest(prefix + ":identity")
    consumed = WorkerRunReceiptState(
        nonce_sha256=nonce,
        run_id="signed-conformance-" + identity[:24],
        manifest_sha256=_digest(prefix + ":manifest"),
        receipt_sha256=_digest(prefix + ":receipt"),
        archive_sha256=_digest(prefix + ":archive"),
    )
    publishing_candidates = tuple(
        WorkerRunReceiptState(
            nonce_sha256=nonce,
            run_id=consumed.run_id,
            manifest_sha256=consumed.manifest_sha256,
            receipt_sha256=consumed.receipt_sha256,
            archive_sha256=consumed.archive_sha256,
            phase="publishing",
            artifact_id="artifact-" + _digest(prefix + f":race-artifact-{index}")[:24],
        )
        for index in range(32)
    )

    first = anchor_factory()
    second = anchor_factory()
    if first is second:
        raise AssertionError("anchor_factory must return independently constructed clients.")
    if first.read_signed(nonce) is not None:
        raise AssertionError("A fresh signed-anchor nonce unexpectedly already exists.")

    raw1 = first.compare_and_set_signed(nonce, None, consumed)
    receipt1 = _require_receipt(
        raw1,
        trusted_receipt_keys=trusted_receipt_keys,
        expected_provider_id=expected_provider_id,
        expected_state=consumed,
        now=current_time,
    )
    verify_worker_anchor_receipt_transition(None, receipt1)
    if (receipt1.sequence != 1 or receipt1.transition != "consume"
            or receipt1.previous_record_sha256 is not None):
        raise AssertionError("Initial signed anchor mutation must be sequence-1 consume.")

    read_raw = second.read_signed(nonce)
    if read_raw != raw1:
        raise AssertionError("A fresh provider client did not observe the exact committed signed receipt.")
    read_receipt = _require_receipt(
        read_raw,
        trusted_receipt_keys=trusted_receipt_keys,
        expected_provider_id=expected_provider_id,
        expected_state=consumed,
        now=current_time,
    )
    if read_receipt.receipt_sha256 != receipt1.receipt_sha256:
        raise AssertionError("Provider read returned a different signed receipt for the same state.")

    wrong_expected = WorkerRunReceiptState(
        nonce_sha256=nonce,
        run_id="signed-conformance-wrong-expected",
        manifest_sha256=consumed.manifest_sha256,
        receipt_sha256=consumed.receipt_sha256,
        archive_sha256=consumed.archive_sha256,
    )
    if second.compare_and_set_signed(nonce, wrong_expected, publishing_candidates[0]) is not None:
        raise AssertionError("Provider accepted a stale or mismatched expected record.")

    clients = [anchor_factory() for _ in publishing_candidates]
    if len({id(client) for client in clients}) != 32:
        raise AssertionError("The signed-anchor race requires 32 independently constructed clients.")
    barrier = threading.Barrier(32)

    def race(pair):
        client, candidate = pair
        barrier.wait(timeout=20)
        return client.compare_and_set_signed(nonce, consumed, candidate)

    with ThreadPoolExecutor(max_workers=32) as pool:
        results = list(pool.map(race, zip(clients, publishing_candidates)))
    winners = [
        (candidate, raw)
        for candidate, raw in zip(publishing_candidates, results)
        if raw is not None
    ]
    if len(winners) != 1:
        raise AssertionError("Exactly one signed provider receipt may win a 32-client conflicting CAS race.")
    publishing, raw2 = winners[0]
    receipt2 = _require_receipt(
        raw2,
        trusted_receipt_keys=trusted_receipt_keys,
        expected_provider_id=expected_provider_id,
        expected_state=publishing,
        now=current_time,
    )
    verify_worker_anchor_receipt_transition(receipt1, receipt2)
    if (receipt2.sequence != 2 or receipt2.transition != "reserve_publication"
            or receipt2.previous_record_sha256 != receipt1.record_sha256):
        raise AssertionError("Publication reservation must bind the exact sequence-1 record.")

    retry = second.compare_and_set_signed(nonce, consumed, publishing)
    if retry != raw2:
        raise AssertionError("Exact signed-anchor retry must return the original committed receipt bytes.")
    if first.compare_and_set_signed(nonce, None, consumed) is not None:
        raise AssertionError("A stale insert-if-absent retry must not replace a later state.")

    published = WorkerRunReceiptState(
        nonce_sha256=nonce,
        run_id=consumed.run_id,
        manifest_sha256=consumed.manifest_sha256,
        receipt_sha256=consumed.receipt_sha256,
        archive_sha256=consumed.archive_sha256,
        phase="published",
        artifact_id=publishing.artifact_id,
        published_sha256=consumed.archive_sha256,
    )
    raw3 = second.compare_and_set_signed(nonce, publishing, published)
    receipt3 = _require_receipt(
        raw3,
        trusted_receipt_keys=trusted_receipt_keys,
        expected_provider_id=expected_provider_id,
        expected_state=published,
        now=current_time,
    )
    verify_worker_anchor_receipt_chain((receipt1, receipt2, receipt3))
    if (receipt3.sequence != 3 or receipt3.transition != "publish"
            or receipt3.previous_record_sha256 != receipt2.record_sha256):
        raise AssertionError("Final publication receipt must bind the exact sequence-2 record.")

    observed_raw = anchor_factory().read_signed(nonce)
    if observed_raw != raw3:
        raise AssertionError("A fresh client did not observe the winning signed publication receipt.")
    if anchor_factory().compare_and_set_signed(nonce, publishing, published) != raw3:
        raise AssertionError("Exact publication retry must return the original sequence-3 receipt.")
    loser = next(candidate for candidate in publishing_candidates if candidate != publishing)
    if anchor_factory().compare_and_set_signed(nonce, consumed, loser) is not None:
        raise AssertionError("A conflicting artifact reservation must not receive a successful signed receipt.")

    # A response may be lost after the provider commits. Reconcile by a fresh
    # read and require the exact same receipt on an idempotent retry.
    nonce2 = _digest(prefix + ":lost-response-nonce")
    consumed2 = WorkerRunReceiptState(
        nonce_sha256=nonce2,
        run_id="signed-conformance-" + identity[:20] + "-lost",
        manifest_sha256=_digest(prefix + ":lost-manifest"),
        receipt_sha256=_digest(prefix + ":lost-receipt"),
        archive_sha256=_digest(prefix + ":lost-archive"),
    )
    publishing2 = WorkerRunReceiptState(
        nonce_sha256=nonce2,
        run_id=consumed2.run_id,
        manifest_sha256=consumed2.manifest_sha256,
        receipt_sha256=consumed2.receipt_sha256,
        archive_sha256=consumed2.archive_sha256,
        phase="publishing",
        artifact_id="artifact-" + _digest(prefix + ":lost-artifact")[:24],
    )
    lost_client = anchor_factory()
    raw_lost1 = lost_client.compare_and_set_signed(nonce2, None, consumed2)
    lost_receipt1 = _require_receipt(
        raw_lost1,
        trusted_receipt_keys=trusted_receipt_keys,
        expected_provider_id=expected_provider_id,
        expected_state=consumed2,
        now=current_time,
    )
    verify_worker_anchor_receipt_transition(None, lost_receipt1)

    class LoseCommittedResponse:
        def __init__(self, delegate):
            self.delegate = delegate

        def read_signed(self, key):
            return self.delegate.read_signed(key)

        def compare_and_set_signed(self, key, expected, replacement):
            result = self.delegate.compare_and_set_signed(key, expected, replacement)
            if result is not None:
                raise TimeoutError("simulated lost response after signed CAS commit")
            return None

    lost = LoseCommittedResponse(anchor_factory())
    try:
        lost.compare_and_set_signed(nonce2, consumed2, publishing2)
    except TimeoutError:
        pass
    else:
        raise AssertionError("The lost-response adapter did not simulate a committed timeout.")

    recovered_raw = anchor_factory().read_signed(nonce2)
    recovered = _require_receipt(
        recovered_raw,
        trusted_receipt_keys=trusted_receipt_keys,
        expected_provider_id=expected_provider_id,
        expected_state=publishing2,
        now=current_time,
    )
    verify_worker_anchor_receipt_transition(lost_receipt1, recovered)
    if anchor_factory().compare_and_set_signed(nonce2, consumed2, publishing2) != recovered_raw:
        raise AssertionError("Lost-response reconciliation must return the exact already-committed receipt.")

    # A timeout before commit must not be mistaken for success or create state.
    nonce3 = _digest(prefix + ":pre-commit-timeout-nonce")

    class LoseBeforeCommit:
        def __init__(self, delegate):
            self.delegate = delegate

        def read_signed(self, key):
            return self.delegate.read_signed(key)

        def compare_and_set_signed(self, key, expected, replacement):
            raise TimeoutError("simulated timeout before provider commit")

    try:
        LoseBeforeCommit(anchor_factory()).compare_and_set_signed(nonce3, None, consumed)
    except TimeoutError:
        pass
    else:
        raise AssertionError("The pre-commit timeout adapter did not raise.")
    if anchor_factory().read_signed(nonce3) is not None:
        raise AssertionError("A timeout before commit must not create a provider record.")
