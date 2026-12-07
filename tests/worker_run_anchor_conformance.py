"""Reusable provider conformance checks for independent worker-run anchors.

Provider-specific tests should call this helper with a factory that creates a
fresh client for the same authoritative store on every invocation. The helper
is intentionally independent of a particular vendor or transport.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from dataclasses import replace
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
    published_a = replace(publishing, phase="published", published_sha256=consumed.archive_sha256)
    published_b = replace(
        publishing,
        artifact_id="artifact-" + _digest(prefix + ":artifact-b")[:24],
        phase="published",
        published_sha256=consumed.archive_sha256,
    )

    first = anchor_factory()
    second = anchor_factory()
    assert first.read(nonce) is None
    assert first.compare_and_set(nonce, None, consumed) is True
    assert second.read(nonce) == consumed
    assert second.compare_and_set(nonce, None, publishing) is False
    assert first.compare_and_set(nonce, consumed, publishing) is True
    assert anchor_factory().read(nonce) == publishing

    # Two independent clients race to complete the same reserved nonce with
    # different artifact identities. Exactly one may become authoritative.
    def race(client, replacement):
        return client.compare_and_set(nonce, publishing, replacement)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(
            lambda pair: race(pair[0], pair[1]),
            ((anchor_factory(), published_a), (anchor_factory(), published_b)),
        ))
    assert sum(result is True for result in results) == 1
    winner = anchor_factory().read(nonce)
    assert winner in {published_a, published_b}
    loser = published_b if winner == published_a else published_a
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
