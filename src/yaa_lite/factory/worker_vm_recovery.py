"""Offline lifecycle journal recovery. No storage, execution or cleanup authority.

The caller must independently authenticate the request and latest checkpoint.
A digest stored next to the journal cannot establish freshness or ownership.
"""
from __future__ import annotations

from dataclasses import dataclass
import json

from .worker_vm_lifecycle import (
    WorkerVmLifecycleError,
    WorkerVmLifecycleEvent,
    WorkerVmLifecycleRecord,
    WorkerVmLifecycleRequest,
    _canonical_json,
    _require_digest,
    advance_worker_vm_lifecycle,
    create_worker_vm_lifecycle,
)

MAX_JOURNAL_BYTES = 1024 * 1024
MAX_JOURNAL_EVENTS = 256
_PROTOCOL = "yaa-worker-vm-journal-v1"


@dataclass(frozen=True)
class RecoveryPlan:
    """A proposed restart event must be committed before any reconciliation."""

    record: WorkerVmLifecycleRecord
    pending_restart: WorkerVmLifecycleEvent | None


def encode_worker_vm_journal(events: tuple[WorkerVmLifecycleEvent, ...]) -> bytes:
    """The caller supplies accepted transitions without transport retries."""
    if type(events) is not tuple or len(events) > MAX_JOURNAL_EVENTS:
        raise WorkerVmLifecycleError("Invalid worker journal event collection.")
    entries = []
    for event in events:
        if type(event) is not WorkerVmLifecycleEvent:
            raise WorkerVmLifecycleError("Expected a worker lifecycle event.")
        entries.append({"event_id": event.event_id, "kind": event.kind, "evidence": dict(event.evidence)})
    raw = _canonical_json({"protocol": _PROTOCOL, "events": entries})
    if len(raw) > MAX_JOURNAL_BYTES:
        raise WorkerVmLifecycleError("Worker journal exceeds the recovery size limit.")
    return raw


def recover_worker_vm_lifecycle(
    request: WorkerVmLifecycleRequest,
    journal: bytes,
    *,
    expected_sequence: int,
    expected_history_sha256: str,
) -> RecoveryPlan:
    """Replay a bounded canonical event log and return only quarantined or terminal state."""
    if (type(journal) is not bytes or not 0 < len(journal) <= MAX_JOURNAL_BYTES
            or type(expected_sequence) is not int or not 0 <= expected_sequence <= MAX_JOURNAL_EVENTS):
        raise WorkerVmLifecycleError("Invalid worker journal size or checkpoint sequence.")
    _require_digest(expected_history_sha256, "checkpoint")
    try:
        payload = json.loads(journal.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise WorkerVmLifecycleError("Malformed worker journal.") from exc
    if (type(payload) is not dict or set(payload) != {"protocol", "events"}
            or payload["protocol"] != _PROTOCOL or type(payload["events"]) is not list
            or len(payload["events"]) != expected_sequence):
        raise WorkerVmLifecycleError("Worker journal schema or count does not match the checkpoint.")

    events = []
    for entry in payload["events"]:
        if type(entry) is not dict or set(entry) != {"event_id", "kind", "evidence"}:
            raise WorkerVmLifecycleError("Invalid worker journal entry.")
        events.append(WorkerVmLifecycleEvent(**entry))
    # Exact round trip also rejects duplicate keys and alternate encodings.
    if encode_worker_vm_journal(tuple(events)) != journal:
        raise WorkerVmLifecycleError("Noncanonical worker journal.")

    record = create_worker_vm_lifecycle(request)
    for sequence, event in enumerate(events, 1):
        record = advance_worker_vm_lifecycle(record, event)
        if record.sequence != sequence:
            raise WorkerVmLifecycleError("Repeated transition in worker journal.")
    if record.history_sha256 != expected_history_sha256:
        raise WorkerVmLifecycleError("Worker history does not match the independent checkpoint.")
    if record.phase in {"destroyed", "quarantined"}:
        return RecoveryPlan(record, None)

    restart = WorkerVmLifecycleEvent("restart-" + record.history_sha256, "host_restart")
    # Never propose an append that cannot itself be recovered within the bounds.
    encode_worker_vm_journal((*events, restart))
    return RecoveryPlan(advance_worker_vm_lifecycle(record, restart), restart)
