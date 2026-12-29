"""Pure, fail-closed lifecycle reducer for a future isolated worker VM broker.

This module performs no hypervisor, socket, process, filesystem or network I/O.
Its typed events are a testable state-transition contract, not authenticated host
measurements. A future broker must construct evidence from its own trusted
hypervisor/OS adapters and persist transitions in an independent monotonic
journal before this reducer can participate in an execution path.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from hashlib import sha256
import json
import re
from types import MappingProxyType
from typing import Mapping
from uuid import UUID

from .worker_output import MAX_OUTPUT_ARCHIVE_BYTES


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PROFILE_ID = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_EVENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_PHASES = frozenset({
    "requested", "preflighted", "provisioned", "starting", "authenticated",
    "running", "quiescing", "exporting", "verified", "destroying",
    "destroyed", "quarantined",
})
_FAILURE_EVENTS = frozenset({
    "cancelled", "timeout", "disconnect", "host_restart", "policy_violation",
    "identity_mismatch", "quota_exceeded", "build_failed",
})
_RECORD_MARKER = object()
_VSOCK_ANY = (1 << 32) - 1  # Reserved for wildcard CID and port, never an exact peer.


class WorkerVmLifecycleError(RuntimeError):
    """A worker VM lifecycle request or transition is invalid or unsafe."""


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise WorkerVmLifecycleError("Worker VM lifecycle evidence is not canonical JSON.") from exc


def _require_digest(value: object, label: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise WorkerVmLifecycleError(f"Worker VM lifecycle {label} digest is invalid.")
    return value


def _require_uuid(value: object, label: str) -> str:
    if not isinstance(value, str):
        raise WorkerVmLifecycleError(f"Worker VM lifecycle {label} is invalid.")
    try:
        normalized = str(UUID(value))
    except (ValueError, AttributeError) as exc:
        raise WorkerVmLifecycleError(f"Worker VM lifecycle {label} is invalid.") from exc
    if value == "00000000-0000-0000-0000-000000000000":
        raise WorkerVmLifecycleError(f"Worker VM lifecycle {label} cannot be a nil UUID.")
    if value != normalized:
        raise WorkerVmLifecycleError(f"Worker VM lifecycle {label} must be a canonical lowercase UUID.")
    return value


@dataclass(frozen=True)
class WorkerVmLifecycleRequest:
    """Closed run identity and policy digests supplied by a future code-owned profile."""

    run_id: str
    nonce_sha256: str
    manifest_sha256: str
    worker_image_sha256: str
    output_manifest_sha256: str
    profile_id: str
    resource_policy_sha256: str
    network_policy_sha256: str
    transport_kind: str
    transport_endpoint: str

    def __post_init__(self) -> None:
        if not isinstance(self.run_id, str) or not _RUN_ID.fullmatch(self.run_id):
            raise WorkerVmLifecycleError("Worker VM lifecycle run identity is invalid.")
        for label in (
            "nonce", "manifest", "worker image", "output manifest",
            "resource policy", "network policy",
        ):
            _require_digest(getattr(self, f"{label.replace(' ', '_')}_sha256"), label)
        if not isinstance(self.profile_id, str) or not _PROFILE_ID.fullmatch(self.profile_id):
            raise WorkerVmLifecycleError("Worker VM lifecycle profile ID is invalid.")
        if self.transport_kind == "hyperv_socket":
            _require_uuid(self.transport_endpoint, "Hyper-V service GUID")
        elif self.transport_kind == "vsock":
            if (not isinstance(self.transport_endpoint, str)
                    or len(self.transport_endpoint) > 10
                    or not self.transport_endpoint.isascii()
                    or not self.transport_endpoint.isdecimal()
                    or str(int(self.transport_endpoint)) != self.transport_endpoint
                    or not 1 <= int(self.transport_endpoint) < _VSOCK_ANY):
                raise WorkerVmLifecycleError("Worker VM lifecycle VSOCK port is invalid.")
        else:
            raise WorkerVmLifecycleError("Worker VM lifecycle transport kind is unsupported.")


@dataclass(frozen=True)
class WorkerVmLifecycleEvent:
    """One host-observed event; adapters must authenticate evidence before construction."""

    event_id: str
    kind: str
    evidence: Mapping[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.event_id, str) or not _EVENT_ID.fullmatch(self.event_id):
            raise WorkerVmLifecycleError("Worker VM lifecycle event ID is invalid.")
        if not isinstance(self.kind, str) or self.kind not in _FAILURE_EVENTS | {
            "preflight_ok", "vm_provisioned", "vm_started", "channel_authenticated",
            "build_started", "build_exited", "export_started", "output_verified",
            "cleanup_started", "cleanup_confirmed",
        }:
            raise WorkerVmLifecycleError("Worker VM lifecycle event kind is unsupported.")
        if not isinstance(self.evidence, Mapping):
            raise WorkerVmLifecycleError("Worker VM lifecycle event evidence must be a mapping.")
        copied = dict(self.evidence)
        if any(
            not isinstance(key, str) or type(value) not in (str, int, bool) and value is not None
            for key, value in copied.items()
        ):
            raise WorkerVmLifecycleError("Worker VM lifecycle evidence must contain scalar fields only.")
        _canonical_json(copied)
        object.__setattr__(self, "evidence", MappingProxyType(copied))


@dataclass(frozen=True)
class WorkerVmLifecycleRecord:
    """Immutable reducer state. This is not a durable or independent anti-rollback journal."""

    request: WorkerVmLifecycleRequest
    phase: str
    sequence: int
    history_sha256: str
    vm_id: str | None = None
    overlay_id: str | None = None
    guest_cid: int | None = None
    transport_binding_sha256: str | None = None
    guest_key_sha256: str | None = None
    archive_sha256: str | None = None
    receipt_sha256: str | None = None
    failure_code: str | None = None
    failure_history: tuple[str, ...] = ()
    seen_event_ids: frozenset[str] = field(default_factory=frozenset, repr=False)
    last_event_id: str | None = None
    last_event_sha256: str | None = None
    _verification_marker: object = field(default=None, init=False, repr=False, compare=False)


def _mark(record: WorkerVmLifecycleRecord) -> WorkerVmLifecycleRecord:
    object.__setattr__(record, "_verification_marker", _RECORD_MARKER)
    return record


def is_worker_vm_lifecycle_record(value: object) -> bool:
    return (
        isinstance(value, WorkerVmLifecycleRecord)
        and value._verification_marker is _RECORD_MARKER
        and value.phase in _PHASES
    )


def worker_vm_ownership_tag(request: WorkerVmLifecycleRequest) -> str:
    """Return a deterministic host ownership tag; it is an identifier, not a secret."""
    if not isinstance(request, WorkerVmLifecycleRequest):
        raise WorkerVmLifecycleError("A validated worker VM lifecycle request is required.")
    return sha256(_canonical_json({
        "protocol": "yaa-worker-vm-owner-v2",
        "request": vars(request),
    })).hexdigest()


def create_worker_vm_lifecycle(request: WorkerVmLifecycleRequest) -> WorkerVmLifecycleRecord:
    """Create a requested-state record without creating or starting a VM."""
    if not isinstance(request, WorkerVmLifecycleRequest):
        raise WorkerVmLifecycleError("A validated worker VM lifecycle request is required.")
    digest = sha256(_canonical_json({"request": request.__dict__, "phase": "requested"})).hexdigest()
    return _mark(WorkerVmLifecycleRecord(
        request=request, phase="requested", sequence=0, history_sha256=digest,
    ))


def _event_digest(event: WorkerVmLifecycleEvent) -> str:
    return sha256(_canonical_json({
        "event_id": event.event_id,
        "kind": event.kind,
        "evidence": dict(event.evidence),
    })).hexdigest()


def _require_evidence(event: WorkerVmLifecycleEvent, keys: set[str]) -> dict[str, object]:
    evidence = dict(event.evidence)
    if set(evidence) != keys:
        raise WorkerVmLifecycleError("Worker VM lifecycle event has missing or unsupported evidence fields.")
    return evidence


def _same_vm(record: WorkerVmLifecycleRecord, evidence: Mapping[str, object]) -> None:
    if record.vm_id is None or evidence.get("vm_id") != record.vm_id:
        raise WorkerVmLifecycleError("Worker VM lifecycle event does not identify the exact host-owned VM.")


def _advance_record(
    record: WorkerVmLifecycleRecord,
    event: WorkerVmLifecycleEvent,
    *,
    phase: str,
    updates: Mapping[str, object] | None = None,
    failure_code: str | None = None,
) -> WorkerVmLifecycleRecord:
    digest = _event_digest(event)
    sequence = record.sequence + 1
    history = sha256(_canonical_json({
        "previous_history_sha256": record.history_sha256,
        "sequence": sequence,
        "phase": phase,
        "event_sha256": digest,
    })).hexdigest()
    values = dict(updates or {})
    values.update({
        "phase": phase,
        "sequence": sequence,
        "history_sha256": history,
        "failure_code": failure_code or record.failure_code,
        "failure_history": record.failure_history + ((failure_code,) if failure_code else ()),
        "seen_event_ids": record.seen_event_ids | {event.event_id},
        "last_event_id": event.event_id,
        "last_event_sha256": digest,
    })
    return _mark(replace(record, **values))


def advance_worker_vm_lifecycle(
    record: WorkerVmLifecycleRecord,
    event: WorkerVmLifecycleEvent,
) -> WorkerVmLifecycleRecord:
    """Apply one strict transition. Failures quarantine; quarantine never resumes execution."""
    if not is_worker_vm_lifecycle_record(record):
        raise WorkerVmLifecycleError("A reducer-produced worker VM lifecycle record is required.")
    if not isinstance(event, WorkerVmLifecycleEvent):
        raise WorkerVmLifecycleError("A validated worker VM lifecycle event is required.")
    event_sha = _event_digest(event)
    if event.event_id == record.last_event_id:
        if event_sha == record.last_event_sha256:
            return record
        raise WorkerVmLifecycleError("Worker VM lifecycle event ID was reused with different evidence.")
    if event.event_id in record.seen_event_ids:
        raise WorkerVmLifecycleError("A prior worker VM lifecycle event ID cannot be reused.")
    if record.phase == "destroyed":
        raise WorkerVmLifecycleError("Destroyed worker VM lifecycle records are terminal.")

    if event.kind in _FAILURE_EVENTS:
        _require_evidence(event, set())
        if record.phase == "quarantined":
            raise WorkerVmLifecycleError("Quarantined worker VM lifecycle records cannot resume or be rewritten.")
        return _advance_record(record, event, phase="quarantined", failure_code=event.kind)

    request = record.request
    evidence: dict[str, object]

    if record.phase == "requested" and event.kind == "preflight_ok":
        evidence = _require_evidence(event, {
            "preflight_sha256", "profile_id", "worker_image_sha256",
            "resource_policy_sha256", "network_policy_sha256",
        })
        _require_digest(evidence["preflight_sha256"], "preflight")
        if (evidence["profile_id"] != request.profile_id
                or evidence["worker_image_sha256"] != request.worker_image_sha256
                or evidence["resource_policy_sha256"] != request.resource_policy_sha256
                or evidence["network_policy_sha256"] != request.network_policy_sha256):
            raise WorkerVmLifecycleError("Worker VM preflight does not match the exact approved profile and policies.")
        return _advance_record(record, event, phase="preflighted")

    if record.phase == "preflighted" and event.kind == "vm_provisioned":
        evidence = _require_evidence(event, {
            "vm_id", "overlay_id", "ownership_tag_sha256", "worker_image_sha256", "guest_cid",
            "resource_policy_sha256", "network_policy_sha256", "fresh_vm",
            "immutable_base_image", "no_host_writable_mounts", "no_uplink_network",
            "resource_limits_enforced", "network_egress_denied",
        })
        vm_id = _require_uuid(evidence["vm_id"], "VM ID")
        overlay_id = _require_uuid(evidence["overlay_id"], "overlay ID")
        if evidence["ownership_tag_sha256"] != worker_vm_ownership_tag(request):
            raise WorkerVmLifecycleError("Provisioned VM does not carry the exact host-generated ownership tag.")
        if evidence["worker_image_sha256"] != request.worker_image_sha256:
            raise WorkerVmLifecycleError("Provisioned VM image does not match the approved image digest.")
        if (evidence["resource_policy_sha256"] != request.resource_policy_sha256
                or evidence["network_policy_sha256"] != request.network_policy_sha256):
            raise WorkerVmLifecycleError("Provisioned VM resource or network policy does not match the approved profile.")
        enforced = (
            "fresh_vm", "immutable_base_image", "no_host_writable_mounts", "no_uplink_network",
            "resource_limits_enforced", "network_egress_denied",
        )
        if any(evidence[name] is not True for name in enforced):
            raise WorkerVmLifecycleError("Provisioned VM isolation, no-egress or resource limits are not enforced.")
        guest_cid = evidence["guest_cid"]
        if request.transport_kind == "vsock":
            if type(guest_cid) is not int or not 3 <= guest_cid < _VSOCK_ANY:
                raise WorkerVmLifecycleError("Hypervisor-assigned VSOCK guest CID is invalid.")
        elif guest_cid is not None:
            raise WorkerVmLifecycleError("Hyper-V lifecycle records must not contain a VSOCK guest CID.")
        return _advance_record(record, event, phase="provisioned", updates={
            "vm_id": vm_id, "overlay_id": overlay_id, "guest_cid": guest_cid,
        })

    if record.phase == "provisioned" and event.kind == "vm_started":
        evidence = _require_evidence(event, {
            "vm_id", "hypervisor_state", "checkpoint_present",
            "network_egress_denied", "resource_limits_enforced",
        })
        _same_vm(record, evidence)
        if evidence["hypervisor_state"] != "running":
            raise WorkerVmLifecycleError("Worker VM must be observed running by the host hypervisor.")
        if (evidence["checkpoint_present"] is not False
                or evidence["network_egress_denied"] is not True
                or evidence["resource_limits_enforced"] is not True):
            raise WorkerVmLifecycleError("Started worker VM has a checkpoint or lost host-enforced policy.")
        return _advance_record(record, event, phase="starting")

    if record.phase == "starting" and event.kind == "channel_authenticated":
        evidence = _require_evidence(event, {
            "vm_id", "peer_vm_id", "guest_cid", "transport_kind", "transport_endpoint",
            "transport_binding_sha256", "guest_key_sha256",
        })
        _same_vm(record, evidence)
        if (evidence["transport_kind"] != request.transport_kind
                or evidence["transport_endpoint"] != request.transport_endpoint):
            raise WorkerVmLifecycleError("Worker channel transport does not match the approved endpoint.")
        if request.transport_kind == "hyperv_socket":
            if evidence["peer_vm_id"] != record.vm_id or evidence["guest_cid"] is not None:
                raise WorkerVmLifecycleError("Hyper-V channel peer is not the exact host-owned VM ID.")
        elif evidence["guest_cid"] != record.guest_cid or evidence["peer_vm_id"] is not None:
            raise WorkerVmLifecycleError("VSOCK channel peer is not the exact hypervisor-assigned guest CID.")
        binding = _require_digest(evidence["transport_binding_sha256"], "transport binding")
        guest_key = _require_digest(evidence["guest_key_sha256"], "guest key")
        return _advance_record(record, event, phase="authenticated", updates={
            "transport_binding_sha256": binding, "guest_key_sha256": guest_key,
        })

    if record.phase == "authenticated" and event.kind == "build_started":
        evidence = _require_evidence(event, {
            "vm_id", "agent_identity", "build_identity", "agent_image_sha256",
            "agent_build_isolation_verified",
        })
        _same_vm(record, evidence)
        agent_identity = evidence["agent_identity"]
        build_identity = evidence["build_identity"]
        if (not isinstance(agent_identity, str) or not agent_identity
                or not isinstance(build_identity, str) or not build_identity
                or agent_identity == build_identity):
            raise WorkerVmLifecycleError("Worker agent and untrusted build identities must be distinct.")
        if evidence["agent_image_sha256"] != request.worker_image_sha256:
            raise WorkerVmLifecycleError("Measured worker agent image does not match the approved image digest.")
        if evidence["agent_build_isolation_verified"] is not True:
            raise WorkerVmLifecycleError("Worker agent/build identity isolation has not been verified.")
        return _advance_record(record, event, phase="running")

    if record.phase == "running" and event.kind == "build_exited":
        evidence = _require_evidence(event, {"vm_id", "exit_code", "staging_frozen"})
        _same_vm(record, evidence)
        if type(evidence["exit_code"]) is not int or evidence["exit_code"] != 0:
            return _advance_record(record, event, phase="quarantined", failure_code="build_failed")
        if evidence["staging_frozen"] is not True:
            return _advance_record(record, event, phase="quarantined", failure_code="output_not_frozen")
        return _advance_record(record, event, phase="quiescing")

    if record.phase == "quiescing" and event.kind == "export_started":
        evidence = _require_evidence(event, {
            "vm_id", "transport_binding_sha256", "output_manifest_sha256", "staging_frozen",
        })
        _same_vm(record, evidence)
        if (evidence["transport_binding_sha256"] != record.transport_binding_sha256
                or evidence["output_manifest_sha256"] != request.output_manifest_sha256
                or evidence["staging_frozen"] is not True):
            raise WorkerVmLifecycleError("Worker export is not bound to the frozen expected output manifest.")
        return _advance_record(record, event, phase="exporting")

    if record.phase == "exporting" and event.kind == "output_verified":
        evidence = _require_evidence(event, {
            "vm_id", "transport_binding_sha256", "output_manifest_sha256", "archive_sha256",
            "receipt_sha256", "archive_size_bytes", "output_verifier_accepted",
        })
        _same_vm(record, evidence)
        archive = _require_digest(evidence["archive_sha256"], "archive")
        receipt = _require_digest(evidence["receipt_sha256"], "output receipt")
        size = evidence["archive_size_bytes"]
        if (evidence["transport_binding_sha256"] != record.transport_binding_sha256
                or evidence["output_manifest_sha256"] != request.output_manifest_sha256):
            raise WorkerVmLifecycleError("Verified worker output does not match the active channel and manifest.")
        if type(size) is not int or not 0 <= size <= MAX_OUTPUT_ARCHIVE_BYTES:
            raise WorkerVmLifecycleError("Verified worker output archive exceeds its size limit.")
        if evidence["output_verifier_accepted"] is not True:
            return _advance_record(record, event, phase="quarantined", failure_code="output_verification_failed")
        return _advance_record(record, event, phase="verified", updates={
            "archive_sha256": archive, "receipt_sha256": receipt,
        })

    if record.phase in {"verified", "quarantined"} and event.kind == "cleanup_started":
        evidence = _require_evidence(event, {
            "vm_id", "ownership_tag_sha256", "channel_close_requested",
            "session_secret_invalidation_requested",
        })
        if evidence["vm_id"] != record.vm_id:
            raise WorkerVmLifecycleError("Cleanup request does not identify the exact recorded VM.")
        if evidence["ownership_tag_sha256"] != worker_vm_ownership_tag(request):
            raise WorkerVmLifecycleError("Cleanup request does not carry the exact host ownership tag.")
        if (evidence["channel_close_requested"] is not True
                or evidence["session_secret_invalidation_requested"] is not True):
            raise WorkerVmLifecycleError("Cleanup must close the channel and invalidate the session secret.")
        return _advance_record(record, event, phase="destroying")

    if record.phase == "destroying" and event.kind == "cleanup_confirmed":
        evidence = _require_evidence(event, {
            "vm_id", "overlay_id", "ownership_tag_sha256", "vm_absent", "overlay_absent",
            "channel_closed", "session_secret_discarded", "ownership_verified",
        })
        if (evidence["vm_id"] != record.vm_id or evidence["overlay_id"] != record.overlay_id
                or evidence["ownership_tag_sha256"] != worker_vm_ownership_tag(request)):
            raise WorkerVmLifecycleError("Cleanup confirmation does not match the exact host-owned VM and overlay.")
        confirmations = (
            "vm_absent", "overlay_absent", "channel_closed",
            "session_secret_discarded", "ownership_verified",
        )
        if any(evidence[name] is not True for name in confirmations):
            raise WorkerVmLifecycleError("Worker VM cleanup is incomplete; the broker must remain blocked.")
        return _advance_record(record, event, phase="destroyed")

    raise WorkerVmLifecycleError(
        f"Worker VM lifecycle event {event.kind!r} is invalid while phase is {record.phase!r}."
    )
