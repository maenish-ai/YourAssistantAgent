"""Independent one-use replay anchor for verified worker-output receipts.

This module defines a provider-neutral atomic consume protocol only. The
production adapter must be a separately operated, durable, linearizable store;
local profile/SQLite state and test doubles are not independent anti-replay
protection. Consume only after signature and archive validation, before any
artifact is published or made executable.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import re
from typing import Protocol

from .worker_channel import AuthenticatedVerifiedWorkerOutput, _VERIFIED_OUTPUT_MARKER

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_ARTIFACT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$")


class WorkerRunAnchorError(RuntimeError):
    """The independent worker-run replay anchor is unavailable or inconsistent."""


@dataclass(frozen=True)
class WorkerRunReceiptState:
    nonce_sha256: str
    run_id: str
    manifest_sha256: str
    receipt_sha256: str
    archive_sha256: str
    phase: str = "consumed"
    artifact_id: str | None = None
    published_sha256: str | None = None

    def __post_init__(self) -> None:
        for label, value in (
            ("nonce", self.nonce_sha256),
            ("manifest", self.manifest_sha256),
            ("receipt", self.receipt_sha256),
            ("archive", self.archive_sha256),
        ):
            if not isinstance(value, str) or not _SHA256.fullmatch(value):
                raise WorkerRunAnchorError(f"Worker run anchor {label} digest is invalid.")
        if not isinstance(self.run_id, str) or not _RUN_ID.fullmatch(self.run_id):
            raise WorkerRunAnchorError("Worker run anchor run ID is invalid.")
        if not isinstance(self.phase, str) or self.phase not in {"consumed", "publishing", "published"}:
            raise WorkerRunAnchorError("Worker run anchor publication phase is invalid.")
        if self.phase == "consumed":
            if self.artifact_id is not None or self.published_sha256 is not None:
                raise WorkerRunAnchorError("Consumed worker run cannot already contain publication metadata.")
        else:
            if not isinstance(self.artifact_id, str) or not _ARTIFACT_ID.fullmatch(self.artifact_id):
                raise WorkerRunAnchorError("Worker run anchor artifact ID is invalid.")
            if self.phase == "publishing" and self.published_sha256 is not None:
                raise WorkerRunAnchorError("Publishing worker run cannot claim a completed artifact digest.")
            if self.phase == "published" and self.published_sha256 != self.archive_sha256:
                raise WorkerRunAnchorError("Published worker artifact digest must match the validated archive.")
            if self.published_sha256 is not None and not _SHA256.fullmatch(self.published_sha256):
                raise WorkerRunAnchorError("Published worker artifact digest is invalid.")


@dataclass(frozen=True)
class WorkerRunReceiptConsumption:
    state: WorkerRunReceiptState
    newly_consumed: bool


class WorkerRunReceiptAnchor(Protocol):
    """Independent store with linearizable reads and per-nonce atomic compare-and-set transitions."""

    def read(self, nonce_sha256: str) -> WorkerRunReceiptState | None: ...

    def compare_and_set(
        self,
        nonce_sha256: str,
        expected: WorkerRunReceiptState | None,
        replacement: WorkerRunReceiptState,
    ) -> bool: ...


def _receipt_identity_matches(left: WorkerRunReceiptState, right: WorkerRunReceiptState) -> bool:
    return (
        left.nonce_sha256 == right.nonce_sha256
        and left.run_id == right.run_id
        and left.manifest_sha256 == right.manifest_sha256
        and left.receipt_sha256 == right.receipt_sha256
        and left.archive_sha256 == right.archive_sha256
    )


def _read_state(anchor: WorkerRunReceiptAnchor, nonce_sha256: str) -> WorkerRunReceiptState | None:
    try:
        current = anchor.read(nonce_sha256)
    except Exception as exc:
        raise WorkerRunAnchorError("Independent worker-run replay anchor is unavailable.") from exc
    if current is not None and type(current) is not WorkerRunReceiptState:
        raise WorkerRunAnchorError("Independent worker-run replay anchor returned malformed state.")
    if current is not None and current.nonce_sha256 != nonce_sha256:
        raise WorkerRunAnchorError("Independent worker-run replay anchor returned a different nonce key.")
    return current


def _require_anchor(anchor: WorkerRunReceiptAnchor) -> None:
    if (anchor is None or not callable(getattr(anchor, "read", None))
            or not callable(getattr(anchor, "compare_and_set", None))):
        raise WorkerRunAnchorError("An independent worker-run replay anchor is required.")


def _verified_output_state(output: AuthenticatedVerifiedWorkerOutput) -> WorkerRunReceiptState:
    if (not isinstance(output, AuthenticatedVerifiedWorkerOutput)
            or output._verification_marker is not _VERIFIED_OUTPUT_MARKER):
        raise WorkerRunAnchorError("A verifier-produced, archive-validated worker output is required.")
    return WorkerRunReceiptState(
        nonce_sha256=output.nonce_sha256,
        run_id=output.output.run_id,
        manifest_sha256=output.output.manifest_sha256,
        receipt_sha256=output.receipt_sha256,
        archive_sha256=output.output.archive_sha256,
    )


def consume_verified_worker_output(
    output: AuthenticatedVerifiedWorkerOutput,
    *,
    anchor: WorkerRunReceiptAnchor,
) -> WorkerRunReceiptConsumption:
    """Atomically consume a validated receipt nonce before artifact publication."""
    _require_anchor(anchor)
    state = _verified_output_state(output)
    current = _read_state(anchor, state.nonce_sha256)
    if current is not None:
        if _receipt_identity_matches(current, state):
            return WorkerRunReceiptConsumption(state=current, newly_consumed=False)
        raise WorkerRunAnchorError("Worker output nonce was already consumed by a different receipt.")

    try:
        advanced = anchor.compare_and_set(state.nonce_sha256, None, state)
    except Exception as exc:
        raise WorkerRunAnchorError("Independent worker-run replay anchor update failed.") from exc
    if type(advanced) is not bool:
        raise WorkerRunAnchorError("Independent worker-run replay anchor returned a malformed CAS result.")
    if advanced:
        return WorkerRunReceiptConsumption(state=state, newly_consumed=True)

    observed = _read_state(anchor, state.nonce_sha256)
    if observed is not None and _receipt_identity_matches(observed, state):
        return WorkerRunReceiptConsumption(state=observed, newly_consumed=False)
    raise WorkerRunAnchorError("Concurrent worker-run nonce consumption requires reconciliation.")


def _compare_and_set_transition(
    anchor: WorkerRunReceiptAnchor,
    current: WorkerRunReceiptState,
    replacement: WorkerRunReceiptState,
) -> WorkerRunReceiptState:
    try:
        advanced = anchor.compare_and_set(current.nonce_sha256, current, replacement)
    except Exception as exc:
        raise WorkerRunAnchorError("Worker publication journal transition failed.") from exc
    if type(advanced) is not bool:
        raise WorkerRunAnchorError("Worker publication journal returned a malformed CAS result.")
    if advanced:
        return replacement
    observed = _read_state(anchor, current.nonce_sha256)
    if observed == replacement:
        return observed
    if (observed is not None
            and _receipt_identity_matches(observed, current)
            and observed.phase == "published"
            and replacement.phase == "publishing"
            and observed.artifact_id == replacement.artifact_id):
        # Another publisher completed the exact reserved artifact while this
        # caller was reconciling its earlier PUBLISHING transition.
        return observed
    raise WorkerRunAnchorError("Concurrent worker publication transition requires reconciliation.")


def begin_worker_output_publication(
    output: AuthenticatedVerifiedWorkerOutput,
    *,
    anchor: WorkerRunReceiptAnchor,
    artifact_id: str,
) -> WorkerRunReceiptState:
    """Move a consumed output into a durable PUBLISHING phase, idempotently.

    The anchor must be the same independent CAS store used to consume the nonce.
    The publisher must create the artifact exclusively and verify its bytes before
    calling mark_worker_output_published(). A retry in PUBLISHING reconciles the
    deterministic artifact ID and digest; it must never overwrite a conflict.
    """
    _require_anchor(anchor)
    _verified_output_state(output)
    if not isinstance(artifact_id, str) or not _ARTIFACT_ID.fullmatch(artifact_id):
        raise WorkerRunAnchorError("Worker publication artifact ID is invalid.")
    consumed = consume_verified_worker_output(output, anchor=anchor).state
    if consumed.phase == "published":
        if consumed.artifact_id != artifact_id:
            raise WorkerRunAnchorError("Worker output is already published under a different artifact ID.")
        return consumed
    if consumed.phase == "publishing":
        if consumed.artifact_id != artifact_id:
            raise WorkerRunAnchorError("Worker output publication is already reserved for another artifact ID.")
        return consumed
    replacement = replace(consumed, phase="publishing", artifact_id=artifact_id)
    return _compare_and_set_transition(anchor, consumed, replacement)


def mark_worker_output_published(
    output: AuthenticatedVerifiedWorkerOutput,
    *,
    anchor: WorkerRunReceiptAnchor,
    artifact_id: str,
    actual_sha256: str,
) -> WorkerRunReceiptState:
    """Mark publication complete only after exclusive write and hash verification."""
    _require_anchor(anchor)
    state = _verified_output_state(output)
    if not isinstance(artifact_id, str) or not _ARTIFACT_ID.fullmatch(artifact_id):
        raise WorkerRunAnchorError("Worker publication artifact ID is invalid.")
    if not isinstance(actual_sha256, str) or not _SHA256.fullmatch(actual_sha256):
        raise WorkerRunAnchorError("Worker publication artifact digest is invalid.")
    if actual_sha256 != state.archive_sha256:
        raise WorkerRunAnchorError("Published artifact digest differs from the validated worker archive.")
    current = consume_verified_worker_output(output, anchor=anchor).state
    if current.phase == "published":
        if current.artifact_id == artifact_id and current.published_sha256 == actual_sha256:
            return current
        raise WorkerRunAnchorError("Worker output was already published with different metadata.")
    if current.phase != "publishing" or current.artifact_id != artifact_id:
        raise WorkerRunAnchorError("Worker output must be reserved for this artifact before publication completes.")
    replacement = replace(current, phase="published", published_sha256=actual_sha256)
    return _compare_and_set_transition(anchor, current, replacement)
