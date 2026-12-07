"""Reusable provider conformance checks for independent worker-run anchors.

Provider-specific tests should call this helper with a factory that creates a
fresh client for the same authoritative store on every invocation. The helper
is intentionally independent of a particular vendor or transport.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
import threading
from typing import Callable

from yaa_lite.factory.worker_run_anchor import WorkerRunReceiptState


def _digest(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


class _LoseSuccessfulResponse:
    def __init__(self, delegate):
        self.delegate = delegate

    def read(self, nonce_sha256):
        return self.delegate.read(nonce_sha256)

    def compare_and_set(self, nonce_sha256, expected, replacement):
        changed = self.delegate.compare_and_set(nonce_sha256, expected, replacement)
        if changed:
            raise TimeoutError("simulated response loss after durable CAS commit")
        return changed


def assert_worker_run_anchor_conformance(anchor_factory: Callable[[], object], *, prefix: str) -> None:
    """Assert linearizable CAS, multi-client visibility, races and lost-response recovery."""
    if not isinstance(prefix, str) or not prefix:
        raise ValueError("A unique conformance prefix is required.")

    nonce = _digest(prefix + ":race-nonce")
    identity = _digest(prefix)
    consumed = WorkerRunReceiptState(
        nonce_sha256=nonce,
        run_id="conformance-" + identity[:24],
        manifest_sha256=_digest(prefix + ":manifest"),
        receipt_sha256=_digest(prefix + ":receipt"),
        archive_sha256=_digest(prefix + ":archive"),
    )
    publishing = replace(consumed, phase="publishing", artifact_id="artifact-" + _digest(prefix + ":artifact-a")[:24])
    first = anchor_factory()
    second = anchor_factory()
    if first is second:
        raise AssertionError("anchor_factory must return independently constructed clients")
    assert first.read(nonce) is None
    wrong_nonce = _digest(prefix + ":wrong-key")
    try:
        wrong_key_result = first.compare_and_set(wrong_nonce, None, consumed)
    except (TypeError, ValueError):
        pass
    else:
        if wrong_key_result is not False:
            raise AssertionError("anchor accepted a state under a different nonce key")
    wrong_expected = replace(consumed, nonce_sha256=wrong_nonce)
    try:
        wrong_expected_result = first.compare_and_set(nonce, wrong_expected, publishing)
    except (TypeError, ValueError):
        pass
    else:
        if wrong_expected_result is not False:
            raise AssertionError("anchor accepted an expected state bound to a different nonce key")
    assert first.read(wrong_nonce) is None
    assert first.compare_and_set(nonce, None, consumed) is True
    assert second.read(nonce) == consumed
    assert second.compare_and_set(nonce, None, publishing) is False
    assert first.compare_and_set(nonce, consumed, publishing) is True
    assert anchor_factory().read(nonce) == publishing

    # Thirty-two independently constructed clients race to complete the same
    # reserved nonce with different artifact identities. Exactly one may win.
    candidates = tuple(
        replace(
            publishing,
            artifact_id="artifact-" + _digest(prefix + f":artifact-{index}")[:24],
            phase="published",
            published_sha256=consumed.archive_sha256,
        )
        for index in range(32)
    )
    clients = [anchor_factory() for _ in candidates]
    assert len({id(client) for client in clients}) == 32
    barrier = threading.Barrier(32)

    def race(pair):
        client, replacement = pair
        barrier.wait(timeout=20)
        result = client.compare_and_set(nonce, publishing, replacement)
        assert type(result) is bool
        return result

    with ThreadPoolExecutor(max_workers=32) as pool:
        results = list(pool.map(race, zip(clients, candidates)))
    assert sum(result is True for result in results) == 1
    winner = anchor_factory().read(nonce)
    assert winner in candidates
    loser = next(candidate for candidate in candidates if candidate != winner)
    assert anchor_factory().compare_and_set(nonce, publishing, loser) is False
    assert anchor_factory().read(nonce) == winner

    # A provider may commit but lose its HTTP response. The caller must resolve
    # that ambiguity through a fresh read, not assume the write was rolled back.
    nonce2 = _digest(prefix + ":lost-response-nonce")
    consumed2 = replace(consumed, nonce_sha256=nonce2, run_id="conformance-" + identity[:20] + "-lost")
    publishing2 = replace(consumed2, phase="publishing", artifact_id="artifact-" + _digest(prefix + ":artifact-lost")[:24])
    client = anchor_factory()
    assert client.compare_and_set(nonce2, None, consumed2) is True
    lost = _LoseSuccessfulResponse(anchor_factory())
    try:
        lost.compare_and_set(nonce2, consumed2, publishing2)
    except TimeoutError:
        pass
    else:
        raise AssertionError("The lost-response adapter did not simulate a timeout.")
    assert anchor_factory().read(nonce2) == publishing2
    # Retrying the same CAS after a lost response must not create another
    # transition; the caller observes the already-committed replacement.
    assert anchor_factory().compare_and_set(nonce2, consumed2, publishing2) is False
    published2 = replace(publishing2, phase="published", published_sha256=publishing2.archive_sha256)
    for field, changed in (
        ("run_id", "conformance-tampered-identity"),
        ("manifest_sha256", _digest(prefix + ":wrong-manifest")),
        ("receipt_sha256", _digest(prefix + ":wrong-receipt")),
        ("archive_sha256", _digest(prefix + ":wrong-archive")),
    ):
        tampered_expected = replace(publishing2, **{field: changed})
        assert anchor_factory().compare_and_set(nonce2, tampered_expected, published2) is False
        assert anchor_factory().read(nonce2) == publishing2
