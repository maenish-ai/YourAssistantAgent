from dataclasses import replace

import pytest

from yaa_lite.factory.worker_vm_lifecycle import (
    WorkerVmLifecycleError, WorkerVmLifecycleEvent, WorkerVmLifecycleRequest,
    advance_worker_vm_lifecycle, create_worker_vm_lifecycle, worker_vm_ownership_tag,
)
from yaa_lite.factory.worker_vm_recovery import (
    MAX_JOURNAL_BYTES, MAX_JOURNAL_EVENTS, encode_worker_vm_journal, recover_worker_vm_lifecycle,
)


@pytest.fixture
def request_spec():
    return WorkerVmLifecycleRequest(
        "recovery-1", "a" * 64, "b" * 64, "c" * 64, "d" * 64, "profile-1",
        "e" * 64, "f" * 64, "vsock", "4050",
    )


def preflight(spec):
    return WorkerVmLifecycleEvent("prepare", "preflight_ok", {
        "preflight_sha256": "1" * 64, "profile_id": spec.profile_id,
        "worker_image_sha256": spec.worker_image_sha256,
        "resource_policy_sha256": spec.resource_policy_sha256,
        "network_policy_sha256": spec.network_policy_sha256,
    })


def checkpoint(spec, events):
    record = create_worker_vm_lifecycle(spec)
    for event in events:
        record = advance_worker_vm_lifecycle(record, event)
    return dict(expected_sequence=record.sequence, expected_history_sha256=record.history_sha256)


@pytest.mark.parametrize("before_preflight", [False, True])
def test_restart_only_proposes_quarantine_and_replays_identically(request_spec, before_preflight):
    events = () if before_preflight else (preflight(request_spec),)
    raw = encode_worker_vm_journal(events)
    trusted = checkpoint(request_spec, events)
    plan = recover_worker_vm_lifecycle(request_spec, raw, **trusted)
    assert plan.record.phase == "quarantined"
    assert plan.record.failure_history == ("host_restart",)
    assert recover_worker_vm_lifecycle(request_spec, raw, **trusted) == plan
    with pytest.raises(WorkerVmLifecycleError):
        advance_worker_vm_lifecycle(plan.record, preflight(request_spec))
    committed = (*events, plan.pending_restart)
    recovered = recover_worker_vm_lifecycle(
        request_spec, encode_worker_vm_journal(committed), **checkpoint(request_spec, committed))
    assert recovered.record == plan.record and recovered.pending_restart is None


def test_cleanup_recovery_keeps_prior_failure_and_terminal_state(request_spec):
    ownership = {"vm_id": None, "ownership_tag_sha256": worker_vm_ownership_tag(request_spec)}
    events = (
        preflight(request_spec), WorkerVmLifecycleEvent("stop", "cancelled"),
        WorkerVmLifecycleEvent("clean", "cleanup_started", {
            **ownership, "channel_close_requested": True, "session_secret_invalidation_requested": True}),
    )
    plan = recover_worker_vm_lifecycle(
        request_spec, encode_worker_vm_journal(events), **checkpoint(request_spec, events))
    assert plan.record.phase == "quarantined"
    assert plan.record.failure_history == ("cancelled", "host_restart")
    done = (*events, WorkerVmLifecycleEvent("done", "cleanup_confirmed", {
        **ownership, "overlay_id": None, "vm_absent": True, "overlay_absent": True,
        "channel_closed": True, "session_secret_discarded": True, "ownership_verified": True}))
    final = recover_worker_vm_lifecycle(
        request_spec, encode_worker_vm_journal(done), **checkpoint(request_spec, done))
    assert final.record.phase == "destroyed" and final.pending_restart is None
    assert final.record.failure_history == ("cancelled",)


def test_rejects_rollback_splicing_retries_and_changed_request(request_spec):
    first = preflight(request_spec)
    events = (first, WorkerVmLifecycleEvent("stop", "timeout"))
    trusted = checkpoint(request_spec, events)
    for altered in (events[:1], events[::-1], (first, first),
                    (first, WorkerVmLifecycleEvent("stop", "disconnect")),
                    (replace(first, event_id="other"), events[1])):
        with pytest.raises(WorkerVmLifecycleError):
            recover_worker_vm_lifecycle(request_spec, encode_worker_vm_journal(altered), **trusted)
    with pytest.raises(WorkerVmLifecycleError, match="independent checkpoint"):
        recover_worker_vm_lifecycle(replace(request_spec, run_id="another"), encode_worker_vm_journal(events), **trusted)


def test_requires_bounded_canonical_bytes_and_strict_checkpoint(request_spec):
    raw = encode_worker_vm_journal(())
    trusted = checkpoint(request_spec, ())
    for invalid in (raw + b' ', raw.replace(b'"events":', b'"events":[],"events":'),
                    raw.replace(b'v1', b'v2'), b'\xff', b'[' * 5000, b'x' * (MAX_JOURNAL_BYTES + 1)):
        with pytest.raises(WorkerVmLifecycleError):
            recover_worker_vm_lifecycle(request_spec, invalid, **trusted)
    for seq in (False, -1, MAX_JOURNAL_EVENTS + 1):
        with pytest.raises(WorkerVmLifecycleError):
            recover_worker_vm_lifecycle(request_spec, raw, **dict(trusted, expected_sequence=seq))
