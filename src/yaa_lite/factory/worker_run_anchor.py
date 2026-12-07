"""Independent one-use replay anchor for verified worker-output receipts.

This module defines a provider-neutral atomic consume protocol only. The
production adapter must be a separately operated, durable, linearizable store;
local profile/SQLite state and test doubles are not independent anti-replay
protection. Consume only after signature and archive validation, before any
artifact is published or made executable.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Protocol

from .worker_channel import AuthenticatedVerifiedWorkerOutput, _VERIFIED_OUTPUT_MARKER

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class WorkerRunAnchorError(RuntimeError):
    """The independent worker-run replay anchor is unavailable or inconsistent."""


@dataclass(frozen=True)
class WorkerRunReceiptState:
    nonce_sha256: str
    run_id: str
    manifest_sha256: str
    receipt_sha256: str
    archive_sha256: str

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


@dataclass(frozen=True)
class WorkerRunReceiptConsumption:
    state: WorkerRunReceiptState
    newly_consumed: bool


class WorkerRunReceiptAnchor(Protocol):
    """Independent store with linearizable read and atomic insert-if-absent."""

    def read(self, nonce_sha256: str) -> WorkerRunReceiptState | None: ...

    def compare_and_set(
        self,
        nonce_sha256: str,
        expected: WorkerRunReceiptState | None,
        replacement: WorkerRunReceiptState,
    ) -> bool: ...


def consume_verified_worker_output(
    output: AuthenticatedVerifiedWorkerOutput,
    *,
    anchor: WorkerRunReceiptAnchor,
) -> WorkerRunReceiptConsumption:
    """Atomically consume a validated receipt nonce before artifact publication.

    Exact duplicate delivery is idempotently recognized but marked
    ``newly_consumed=False`` so callers do not publish the same artifact twice.
    A timeout/CAS race is reconciled only by reading the exact same state.
    """
    if (not isinstance(output, AuthenticatedVerifiedWorkerOutput)
            or output._verification_marker is not _VERIFIED_OUTPUT_MARKER):
        raise WorkerRunAnchorError("A verifier-produced, archive-validated worker output is required.")
    if (anchor is None or not callable(getattr(anchor, "read", None))
            or not callable(getattr(anchor, "compare_and_set", None))):
        raise WorkerRunAnchorError("An independent worker-run replay anchor is required.")
    state = WorkerRunReceiptState(
        nonce_sha256=output.nonce_sha256,
        run_id=output.output.run_id,
        manifest_sha256=output.output.manifest_sha256,
        receipt_sha256=output.receipt_sha256,
        archive_sha256=output.output.archive_sha256,
    )
    try:
        current = anchor.read(state.nonce_sha256)
    except Exception as exc:
        raise WorkerRunAnchorError("Independent worker-run replay anchor is unavailable.") from exc
    if current is not None and type(current) is not WorkerRunReceiptState:
        raise WorkerRunAnchorError("Independent worker-run replay anchor returned malformed state.")
    if current is not None:
        if current == state:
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

    try:
        observed = anchor.read(state.nonce_sha256)
    except Exception as exc:
        raise WorkerRunAnchorError("Could not reconcile the worker-run replay anchor response.") from exc
    if type(observed) is WorkerRunReceiptState and observed == state:
        return WorkerRunReceiptConsumption(state=observed, newly_consumed=False)
    raise WorkerRunAnchorError("Concurrent worker-run nonce consumption requires reconciliation.")
