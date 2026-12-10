"""Provider-neutral monotonic acceptance protocol for backend review epochs.

The protocol is intentionally injected: no production TPM, cloud witness or
transparency-log adapter is included. A local database/profile backup is not
an independent anchor. Callers must provide a separately operated atomic
compare-and-set service and fail closed when it is unavailable.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Protocol

from .backend_attestation import (
    VerifiedBackendAttestation,
    is_verified_backend_attestation,
)

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_BACKEND_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")


class BackendReviewAnchorError(RuntimeError):
    """The independent backend-review epoch anchor is missing or inconsistent."""


@dataclass(frozen=True)
class BackendReviewEpochState:
    backend_id: str
    epoch: int
    attestation_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.backend_id, str) or not _BACKEND_ID.fullmatch(self.backend_id):
            raise BackendReviewAnchorError("Backend review anchor identity is invalid.")
        if type(self.epoch) is not int or not 1 <= self.epoch <= (1 << 63) - 1:
            raise BackendReviewAnchorError("Backend review anchor epoch is invalid.")
        if not isinstance(self.attestation_sha256, str) or not _SHA256.fullmatch(self.attestation_sha256):
            raise BackendReviewAnchorError("Backend review anchor attestation digest is invalid.")


class MonotonicBackendReviewAnchor(Protocol):
    """Independent store with linearizable read and atomic compare-and-set."""

    def read(self, backend_id: str) -> BackendReviewEpochState | None: ...

    def compare_and_set(
        self,
        backend_id: str,
        expected: BackendReviewEpochState | None,
        replacement: BackendReviewEpochState,
    ) -> bool: ...


def accept_backend_review_attestation(
    attestation: VerifiedBackendAttestation,
    *,
    anchor: MonotonicBackendReviewAnchor,
) -> BackendReviewEpochState:
    """Atomically accept a verified review epoch; this is not a production adapter."""
    if not is_verified_backend_attestation(attestation):
        raise BackendReviewAnchorError("A verifier-produced backend review attestation is required.")
    if (anchor is None or not callable(getattr(anchor, "read", None))
            or not callable(getattr(anchor, "compare_and_set", None))):
        raise BackendReviewAnchorError("An independent monotonic backend review anchor is required.")

    replacement = BackendReviewEpochState(
        backend_id=attestation.backend_id,
        epoch=attestation.review_epoch,
        attestation_sha256=attestation.attestation_sha256,
    )
    try:
        current = anchor.read(attestation.backend_id)
    except Exception as exc:
        raise BackendReviewAnchorError("Independent backend review anchor is unavailable.") from exc
    if current is not None and type(current) is not BackendReviewEpochState:
        raise BackendReviewAnchorError("Independent backend review anchor returned malformed state.")
    if current is not None and current.backend_id != attestation.backend_id:
        raise BackendReviewAnchorError("Independent backend review anchor returned another backend identity.")

    if current is not None:
        if replacement.epoch < current.epoch:
            raise BackendReviewAnchorError("Backend review attestation is older than the independent anchor.")
        if replacement.epoch == current.epoch:
            if replacement.attestation_sha256 != current.attestation_sha256:
                raise BackendReviewAnchorError("Backend review epoch equivocation: same epoch has a different digest.")
            return current

    try:
        advanced = anchor.compare_and_set(attestation.backend_id, current, replacement)
    except Exception as exc:
        raise BackendReviewAnchorError("Independent backend review anchor update failed.") from exc
    if type(advanced) is not bool:
        raise BackendReviewAnchorError("Independent backend review anchor returned a malformed CAS result.")
    if advanced:
        return replacement

    # Resolve a lost CAS response only when the independent anchor now contains
    # the exact same epoch/digest. Never infer success from a timeout alone.
    try:
        observed = anchor.read(attestation.backend_id)
    except Exception as exc:
        raise BackendReviewAnchorError("Could not reconcile the independent backend review anchor.") from exc
    if type(observed) is BackendReviewEpochState and observed == replacement:
        return observed
    raise BackendReviewAnchorError("Concurrent backend review anchor update requires reconciliation.")
