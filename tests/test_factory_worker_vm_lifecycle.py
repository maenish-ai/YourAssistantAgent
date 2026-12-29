from __future__ import annotations

from dataclasses import replace

import pytest

from yaa_lite.factory.worker_output import MAX_OUTPUT_ARCHIVE_BYTES
from yaa_lite.factory.worker_vm_lifecycle import (
    WorkerVmLifecycleError,
    WorkerVmLifecycleEvent,
    WorkerVmLifecycleRequest,
    advance_worker_vm_lifecycle,
    create_worker_vm_lifecycle,
    is_worker_vm_lifecycle_record,
    worker_vm_ownership_tag,
)

RUN_ID = "vm-run-001"
NONCE = "a" * 64
MANIFEST = "b" * 64
IMAGE = "c" * 64
OUTPUT_MANIFEST = "d" * 64
RESOURCE_POLICY = "e" * 64
NETWORK_POLICY = "f" * 64
PREFLIGHT = "1" * 64
BINDING = "2" * 64
GUEST_KEY = "3" * 64
ARCHIVE = "4" * 64
RECEIPT = "5" * 64
VM_ID = "11111111-1111-4111-8111-111111111111"
OVERLAY_ID = "22222222-2222-4222-8222-222222222222"
SERVICE_GUID = "33333333-3333-4333-8333-333333333333"


def _request(*, transport_kind="hyperv_socket", transport_endpoint=SERVICE_GUID):
    return WorkerVmLifecycleRequest(
        run_id=RUN_ID,
        nonce_sha256=NONCE,
        manifest_sha256=MANIFEST,
        worker_image_sha256=IMAGE,
        output_manifest_sha256=OUTPUT_MANIFEST,
        profile_id="windows-python-cli-v1",
        resource_policy_sha256=RESOURCE_POLICY,
        network_policy_sha256=NETWORK_POLICY,
        transport_kind=transport_kind,
        transport_endpoint=transport_endpoint,
    )


def _event(record, kind, evidence=None, *, event_id=None):
    event = WorkerVmLifecycleEvent(
        event_id=event_id or f"event-{record.sequence + 1}",
        kind=kind,
        evidence=evidence or {},
    )
    return advance_worker_vm_lifecycle(record, event)


def _preflight(record):
    return _event(record, "preflight_ok", {
        "preflight_sha256": PREFLIGHT,
        "profile_id": record.request.profile_id,
        "worker_image_sha256": IMAGE,
        "resource_policy_sha256": RESOURCE_POLICY,
        "network_policy_sha256": NETWORK_POLICY,
    })


def _provision(record, *, guest_cid=None):
    return _event(record, "vm_provisioned", {
        "vm_id": VM_ID,
        "overlay_id": OVERLAY_ID,
        "ownership_tag_sha256": worker_vm_ownership_tag(record.request),
        "worker_image_sha256": IMAGE,
        "guest_cid": guest_cid,
        "resource_policy_sha256": RESOURCE_POLICY,
        "network_policy_sha256": NETWORK_POLICY,
        "fresh_vm": True,
        "immutable_base_image": True,
        "no_host_writable_mounts": True,
        "no_uplink_network": True,
        "resource_limits_enforced": True,
        "network_egress_denied": True,
    })


def _start(record):
    return _event(record, "vm_started", {
        "vm_id": VM_ID,
        "hypervisor_state": "running",
        "checkpoint_present": False,
        "network_egress_denied": True,
        "resource_limits_enforced": True,
    })


def _authenticate(record, *, peer_vm_id=VM_ID, guest_cid=None):
    return _event(record, "channel_authenticated", {
        "vm_id": VM_ID,
        "peer_vm_id": peer_vm_id,
        "guest_cid": guest_cid,
        "transport_kind": record.request.transport_kind,
        "transport_endpoint": record.request.transport_endpoint,
        "transport_binding_sha256": BINDING,
        "guest_key_sha256": GUEST_KEY,
    })


def _start_build(record, *, agent="worker-agent", build="untrusted-build"):
    return _event(record, "build_started", {
        "vm_id": VM_ID,
        "agent_identity": agent,
        "build_identity": build,
        "agent_image_sha256": IMAGE,
        "agent_build_isolation_verified": True,
    })


def _finish_build(record, *, exit_code=0, staging_frozen=True):
    return _event(record, "build_exited", {
        "vm_id": VM_ID,
        "exit_code": exit_code,
        "staging_frozen": staging_frozen,
    })


def _start_export(record):
    return _event(record, "export_started", {
        "vm_id": VM_ID,
        "transport_binding_sha256": BINDING,
        "output_manifest_sha256": OUTPUT_MANIFEST,
        "staging_frozen": True,
    })


def _verify_output(record, *, accepted=True, size=4096):
    return _event(record, "output_verified", {
        "vm_id": VM_ID,
        "transport_binding_sha256": BINDING,
        "output_manifest_sha256": OUTPUT_MANIFEST,
        "archive_sha256": ARCHIVE,
        "receipt_sha256": RECEIPT,
        "archive_size_bytes": size,
        "output_verifier_accepted": accepted,
    })


def _begin_cleanup(record):
    return _event(record, "cleanup_started", {
        "vm_id": record.vm_id,
        "ownership_tag_sha256": worker_vm_ownership_tag(record.request),
        "channel_close_requested": True,
        "session_secret_invalidation_requested": True,
    })


def _confirm_cleanup(record, **overrides):
    evidence = {
        "vm_id": record.vm_id,
        "overlay_id": record.overlay_id,
        "ownership_tag_sha256": worker_vm_ownership_tag(record.request),
        "vm_absent": True,
        "overlay_absent": True,
        "channel_closed": True,
        "session_secret_discarded": True,
        "ownership_verified": True,
    }
    evidence.update(overrides)
    return _event(record, "cleanup_confirmed", evidence)


def _verified_record():
    record = create_worker_vm_lifecycle(_request())
    for step in (_preflight, _provision, _start, _authenticate, _start_build, _finish_build, _start_export, _verify_output):
        record = step(record)
    return record


def test_happy_path_requires_all_host_observed_lifecycle_gates_and_destroy():
    record = _verified_record()
    assert record.phase == "verified"
    assert record.sequence == 8
    assert record.archive_sha256 == ARCHIVE
    assert record.receipt_sha256 == RECEIPT
    record = _begin_cleanup(record)
    assert record.phase == "destroying"
    record = _confirm_cleanup(record)
    assert record.phase == "destroyed"
    assert record.sequence == 10


def test_record_and_request_are_reducer_produced_and_marker_cannot_be_copied():
    record = create_worker_vm_lifecycle(_request())
    assert is_worker_vm_lifecycle_record(record)
    forged = replace(record, sequence=9)
    assert not is_worker_vm_lifecycle_record(forged)
    with pytest.raises(WorkerVmLifecycleError, match="reducer-produced"):
        advance_worker_vm_lifecycle(forged, WorkerVmLifecycleEvent("x", "timeout"))


def test_wrong_phase_and_unexpected_evidence_are_rejected():
    record = create_worker_vm_lifecycle(_request())
    with pytest.raises(WorkerVmLifecycleError, match="invalid while phase"):
        _event(record, "vm_started", {"vm_id": VM_ID, "hypervisor_state": "running"})
    with pytest.raises(WorkerVmLifecycleError, match="unsupported evidence"):
        _event(record, "preflight_ok", {"preflight_sha256": PREFLIGHT, "command": "python"})


def test_preflight_must_match_exact_profile_image_and_policy_digests():
    record = create_worker_vm_lifecycle(_request())
    with pytest.raises(WorkerVmLifecycleError, match="exact approved profile"):
        _event(record, "preflight_ok", {
            "preflight_sha256": PREFLIGHT,
            "profile_id": "other-profile",
            "worker_image_sha256": IMAGE,
            "resource_policy_sha256": RESOURCE_POLICY,
            "network_policy_sha256": NETWORK_POLICY,
        })


def test_provisioning_requires_host_ownership_tag_and_exact_image():
    record = _preflight(create_worker_vm_lifecycle(_request()))
    bad = {
        "vm_id": VM_ID, "overlay_id": OVERLAY_ID,
        "ownership_tag_sha256": "9" * 64, "worker_image_sha256": IMAGE, "guest_cid": None,
        "resource_policy_sha256": RESOURCE_POLICY, "network_policy_sha256": NETWORK_POLICY,
        "fresh_vm": True, "immutable_base_image": True, "no_host_writable_mounts": True,
        "no_uplink_network": True, "resource_limits_enforced": True, "network_egress_denied": True,
    }
    with pytest.raises(WorkerVmLifecycleError, match="ownership tag"):
        _event(record, "vm_provisioned", bad)
    bad["ownership_tag_sha256"] = worker_vm_ownership_tag(record.request)
    bad["worker_image_sha256"] = "8" * 64
    with pytest.raises(WorkerVmLifecycleError, match="image"):
        _event(record, "vm_provisioned", bad)


def test_vm_and_overlay_ids_must_be_canonical_uuids():
    record = _preflight(create_worker_vm_lifecycle(_request()))
    with pytest.raises(WorkerVmLifecycleError, match="VM ID"):
        _event(record, "vm_provisioned", {
            "vm_id": "vm-guest-supplied", "overlay_id": OVERLAY_ID,
            "ownership_tag_sha256": worker_vm_ownership_tag(record.request),
            "worker_image_sha256": IMAGE, "guest_cid": None,
            "resource_policy_sha256": RESOURCE_POLICY, "network_policy_sha256": NETWORK_POLICY,
            "fresh_vm": True, "immutable_base_image": True, "no_host_writable_mounts": True,
            "no_uplink_network": True, "resource_limits_enforced": True, "network_egress_denied": True,
        })


def test_host_must_observe_exact_vm_running_before_channel_handshake():
    record = _provision(_preflight(create_worker_vm_lifecycle(_request())))
    with pytest.raises(WorkerVmLifecycleError, match="exact host-owned VM"):
        _event(record, "vm_started", {
            "vm_id": "44444444-4444-4444-8444-444444444444", "hypervisor_state": "running",
            "checkpoint_present": False, "network_egress_denied": True, "resource_limits_enforced": True,
        })
    with pytest.raises(WorkerVmLifecycleError, match="observed running"):
        _event(record, "vm_started", {
            "vm_id": VM_ID, "hypervisor_state": "off", "checkpoint_present": False,
            "network_egress_denied": True, "resource_limits_enforced": True,
        })


def test_hyperv_channel_must_bind_exact_vm_id_and_service_guid():
    record = _start(_provision(_preflight(create_worker_vm_lifecycle(_request()))))
    with pytest.raises(WorkerVmLifecycleError, match="exact host-owned VM ID"):
        _authenticate(record, peer_vm_id="55555555-5555-4555-8555-555555555555")
    evidence = {
        "vm_id": VM_ID, "peer_vm_id": VM_ID, "guest_cid": None,
        "transport_kind": "hyperv_socket", "transport_endpoint": "66666666-6666-4666-8666-666666666666",
        "transport_binding_sha256": BINDING, "guest_key_sha256": GUEST_KEY,
    }
    with pytest.raises(WorkerVmLifecycleError, match="approved endpoint"):
        _event(record, "channel_authenticated", evidence)


def test_vsock_channel_must_bind_hypervisor_assigned_cid_and_fixed_port():
    request = _request(transport_kind="vsock", transport_endpoint="4050")
    record = _preflight(create_worker_vm_lifecycle(request))
    record = _provision(record, guest_cid=42)
    record = _start(record)
    with pytest.raises(WorkerVmLifecycleError, match="exact hypervisor-assigned guest CID"):
        _authenticate(record, peer_vm_id=None, guest_cid=43)
    record = _authenticate(record, peer_vm_id=None, guest_cid=42)
    assert record.phase == "authenticated"


def test_vsock_profile_rejects_cid_any_and_invalid_ports():
    record = _preflight(create_worker_vm_lifecycle(_request(transport_kind="vsock", transport_endpoint="4050")))
    with pytest.raises(WorkerVmLifecycleError, match="guest CID"):
        _provision(record, guest_cid=2)
    with pytest.raises(WorkerVmLifecycleError, match="VSOCK port"):
        _request(transport_kind="vsock", transport_endpoint="0")


def test_build_agent_and_untrusted_build_identity_must_be_separate():
    record = _authenticate(_start(_provision(_preflight(create_worker_vm_lifecycle(_request())))))
    with pytest.raises(WorkerVmLifecycleError, match="identities must be distinct"):
        _start_build(record, agent="same-user", build="same-user")
    evidence = {
        "vm_id": VM_ID, "agent_identity": "worker-agent", "build_identity": "untrusted-build",
        "agent_image_sha256": IMAGE, "agent_build_isolation_verified": False,
    }
    with pytest.raises(WorkerVmLifecycleError, match="isolation"):
        _event(record, "build_started", evidence)


def test_nonzero_exit_and_unfrozen_output_staging_quarantine_the_run():
    base = _start_build(_authenticate(_start(_provision(_preflight(create_worker_vm_lifecycle(_request()))))))
    failed = _finish_build(base, exit_code=1)
    assert failed.phase == "quarantined"
    assert failed.failure_code == "build_failed"
    unfrozen = _finish_build(base, staging_frozen=False)
    assert unfrozen.phase == "quarantined"
    assert unfrozen.failure_code == "output_not_frozen"


def test_export_requires_exact_frozen_manifest_and_channel_binding():
    record = _finish_build(_start_build(_authenticate(_start(_provision(_preflight(create_worker_vm_lifecycle(_request())))))))
    evidence = {
        "vm_id": VM_ID, "transport_binding_sha256": "9" * 64,
        "output_manifest_sha256": OUTPUT_MANIFEST, "staging_frozen": True,
    }
    with pytest.raises(WorkerVmLifecycleError, match="frozen expected output manifest"):
        _event(record, "export_started", evidence)


def test_output_verification_requires_exact_manifest_receipt_and_size_limit():
    record = _start_export(_finish_build(_start_build(_authenticate(_start(_provision(_preflight(create_worker_vm_lifecycle(_request()))))))))
    with pytest.raises(WorkerVmLifecycleError, match="does not match the active channel and manifest"):
        _event(record, "output_verified", {
            "vm_id": VM_ID, "transport_binding_sha256": BINDING,
            "output_manifest_sha256": "9" * 64, "archive_sha256": ARCHIVE,
            "receipt_sha256": RECEIPT, "archive_size_bytes": 10,
            "output_verifier_accepted": True,
        })
    with pytest.raises(WorkerVmLifecycleError, match="size limit"):
        _verify_output(record, size=MAX_OUTPUT_ARCHIVE_BYTES + 1)


def test_failed_output_verification_quarantines_instead_of_exporting():
    record = _start_export(_finish_build(_start_build(_authenticate(_start(_provision(_preflight(create_worker_vm_lifecycle(_request()))))))))
    quarantined = _verify_output(record, accepted=False)
    assert quarantined.phase == "quarantined"
    assert quarantined.failure_code == "output_verification_failed"


@pytest.mark.parametrize("kind", ["cancelled", "timeout", "disconnect", "host_restart", "policy_violation", "identity_mismatch", "quota_exceeded"])
def test_failure_timeout_cancel_and_restart_never_resume_the_vm(kind):
    record = _provision(_preflight(create_worker_vm_lifecycle(_request())))
    quarantined = _event(record, kind)
    assert quarantined.phase == "quarantined"
    assert quarantined.failure_code == kind
    with pytest.raises(WorkerVmLifecycleError, match="invalid while phase"):
        _event(quarantined, "vm_started", {
            "vm_id": VM_ID, "hypervisor_state": "running", "checkpoint_present": False,
            "network_egress_denied": True, "resource_limits_enforced": True,
        })


def test_cleanup_requires_channel_close_secret_invalidation_and_exact_ownership():
    record = _verified_record()
    evidence = {
        "vm_id": VM_ID, "ownership_tag_sha256": worker_vm_ownership_tag(record.request),
        "channel_close_requested": True, "session_secret_invalidation_requested": False,
    }
    with pytest.raises(WorkerVmLifecycleError, match="close the channel"):
        _event(record, "cleanup_started", evidence)


def test_incomplete_cleanup_keeps_broker_blocked_and_does_not_mark_destroyed():
    record = _begin_cleanup(_verified_record())
    with pytest.raises(WorkerVmLifecycleError, match="cleanup is incomplete"):
        _confirm_cleanup(record, overlay_absent=False)
    assert record.phase == "destroying"


def test_quarantined_preprovision_request_can_only_be_cleaned_by_ownership_tag():
    record = create_worker_vm_lifecycle(_request())
    record = _event(record, "host_restart")
    assert record.vm_id is None
    record = _begin_cleanup(record)
    assert record.phase == "destroying"
    record = _confirm_cleanup(record)
    assert record.phase == "destroyed"


def test_duplicate_event_is_idempotent_but_reused_id_with_new_evidence_fails():
    record = create_worker_vm_lifecycle(_request())
    event = WorkerVmLifecycleEvent("preflight-1", "preflight_ok", {
        "preflight_sha256": PREFLIGHT, "profile_id": record.request.profile_id,
        "worker_image_sha256": IMAGE, "resource_policy_sha256": RESOURCE_POLICY,
        "network_policy_sha256": NETWORK_POLICY,
    })
    advanced = advance_worker_vm_lifecycle(record, event)
    assert advance_worker_vm_lifecycle(advanced, event) is advanced
    conflicting = WorkerVmLifecycleEvent("preflight-1", "preflight_ok", {
        "preflight_sha256": "9" * 64, "profile_id": record.request.profile_id,
        "worker_image_sha256": IMAGE, "resource_policy_sha256": RESOURCE_POLICY,
        "network_policy_sha256": NETWORK_POLICY,
    })
    with pytest.raises(WorkerVmLifecycleError, match="reused with different evidence"):
        advance_worker_vm_lifecycle(advanced, conflicting)


def test_event_evidence_is_copied_and_frozen_at_construction():
    record = create_worker_vm_lifecycle(_request())
    evidence = {
        "preflight_sha256": PREFLIGHT, "profile_id": record.request.profile_id,
        "worker_image_sha256": IMAGE, "resource_policy_sha256": RESOURCE_POLICY,
        "network_policy_sha256": NETWORK_POLICY,
    }
    event = WorkerVmLifecycleEvent("preflight-frozen", "preflight_ok", evidence)
    evidence["profile_id"] = "attacker-profile"
    advanced = advance_worker_vm_lifecycle(record, event)
    assert advanced.phase == "preflighted"


def test_destroyed_records_are_terminal():
    record = _confirm_cleanup(_begin_cleanup(_verified_record()))
    with pytest.raises(WorkerVmLifecycleError, match="terminal"):
        _event(record, "timeout")


def test_provisioning_and_startup_must_enforce_no_egress_resource_limits_and_fresh_vm():
    record = _preflight(create_worker_vm_lifecycle(_request()))
    evidence = {
        "vm_id": VM_ID, "overlay_id": OVERLAY_ID,
        "ownership_tag_sha256": worker_vm_ownership_tag(record.request),
        "worker_image_sha256": IMAGE, "guest_cid": None,
        "resource_policy_sha256": RESOURCE_POLICY, "network_policy_sha256": NETWORK_POLICY,
        "fresh_vm": True, "immutable_base_image": True, "no_host_writable_mounts": True,
        "no_uplink_network": True, "resource_limits_enforced": True, "network_egress_denied": False,
    }
    with pytest.raises(WorkerVmLifecycleError, match="no-egress or resource limits"):
        _event(record, "vm_provisioned", evidence)

    record = _provision(record)
    evidence = {
        "vm_id": VM_ID, "hypervisor_state": "running", "checkpoint_present": True,
        "network_egress_denied": True, "resource_limits_enforced": True,
    }
    with pytest.raises(WorkerVmLifecycleError, match="checkpoint or lost host-enforced policy"):
        _event(record, "vm_started", evidence)


def test_lifecycle_events_reject_nested_or_non_scalar_untrusted_evidence():
    with pytest.raises(WorkerVmLifecycleError, match="scalar fields only"):
        WorkerVmLifecycleEvent("nested-evidence", "preflight_ok", {"host_paths": ["C:/"]})


def test_reserved_vsock_wildcards_are_not_dedicated_endpoints():
    wildcard = (1 << 32) - 1
    with pytest.raises(WorkerVmLifecycleError, match="VSOCK port"):
        _request(transport_kind="vsock", transport_endpoint=str(wildcard))
    request = _request(transport_kind="vsock", transport_endpoint=str(wildcard - 1))
    ready = _preflight(create_worker_vm_lifecycle(request))
    with pytest.raises(WorkerVmLifecycleError, match="guest CID"):
        _provision(ready, guest_cid=wildcard)
    assert _provision(ready, guest_cid=wildcard - 1).guest_cid == wildcard - 1


def test_nil_service_vm_and_overlay_ids_cannot_bind_a_worker(monkeypatch):
    nil = "00000000-0000-0000-0000-000000000000"
    with pytest.raises(WorkerVmLifecycleError, match="service GUID"):
        _request(transport_endpoint=nil)
    ready = _preflight(create_worker_vm_lifecycle(_request()))
    for key in ("VM_ID", "OVERLAY_ID"):
        with monkeypatch.context() as patch:
            patch.setitem(globals(), key, nil)
            with pytest.raises(WorkerVmLifecycleError, match="nil UUID"):
                _provision(ready)


@pytest.mark.parametrize("change", [
    {"resource_policy_sha256": "1" * 64}, {"network_policy_sha256": "2" * 64},
    {"output_manifest_sha256": "3" * 64}, {"transport_endpoint": OVERLAY_ID},
    {"transport_kind": "vsock", "transport_endpoint": "4050"},
])
def test_ownership_is_specific_to_the_entire_request(change):
    request = _request()
    assert worker_vm_ownership_tag(request) != worker_vm_ownership_tag(replace(request, **change))


def test_nonconsecutive_event_reuse_rejected_even_for_otherwise_valid_transition():
    record = _provision(_preflight(create_worker_vm_lifecycle(_request())))
    assert record.seen_event_ids == frozenset({"event-1", "event-2"})
    with pytest.raises(WorkerVmLifecycleError, match="cannot be reused"):
        _event(record, "timeout", event_id="event-1")
    assert _event(record, "timeout").phase == "quarantined"


def test_cleanup_restart_keeps_initial_failure_and_all_later_failures():
    failed = _event(_verified_record(), "policy_violation")
    cleaning = _begin_cleanup(failed)
    assert cleaning.failure_code == "policy_violation"
    interrupted = _event(cleaning, "host_restart")
    destroyed = _confirm_cleanup(_begin_cleanup(interrupted))
    assert destroyed.phase == "destroyed"
    assert destroyed.failure_code == "host_restart"
    assert destroyed.failure_history == ("policy_violation", "host_restart")
    assert len(destroyed.seen_event_ids) == destroyed.sequence
    assert failed.failure_history == ("policy_violation",)


def test_restart_at_every_live_phase_keeps_vm_identity_but_never_resumes(monkeypatch):
    from yaa_lite.factory.worker_vm_recovery import encode_worker_vm_journal, recover_worker_vm_lifecycle

    events = []
    advance = advance_worker_vm_lifecycle

    def capture(record, event):
        result = advance(record, event)
        events.append(event)
        return result

    monkeypatch.setitem(globals(), "advance_worker_vm_lifecycle", capture)
    live = create_worker_vm_lifecycle(_request())
    for step in (_preflight, _provision, _start, _authenticate, _start_build, _finish_build,
                 _start_export, _verify_output, _begin_cleanup):
        live = step(live)
        plan = recover_worker_vm_lifecycle(
            live.request, encode_worker_vm_journal(tuple(events)),
            expected_sequence=live.sequence, expected_history_sha256=live.history_sha256,
        )
        assert plan.record.phase == "quarantined"
        assert plan.record.vm_id == live.vm_id and plan.record.overlay_id == live.overlay_id
        assert plan.record.failure_code == "host_restart"
        assert plan.record.sequence == live.sequence + 1
        assert plan.pending_restart.kind == "host_restart"
