from __future__ import annotations

import base64
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import stat
import struct
import warnings
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.backend_attestation import BackendApprovalPolicy, BackendReviewKey
from yaa_lite.factory.backend_registry import (
    BUILTIN_BACKEND_REGISTRY,
    BackendRegistryEntry,
    BackendRegistryError,
    measure_backend_implementation,
    verify_builtin_backend_attestation,
    _verify_registry_entry,
)
from yaa_lite.factory.backend_review_anchor import (
    BackendReviewEpochState,
    BackendReviewAnchorError,
    accept_backend_review_attestation,
)
from yaa_lite.factory.host_capabilities import (
    HostCapabilitySnapshot,
    evaluate_host_capabilities,
    probe_sandbox_availability,
)
from yaa_lite.factory.worker_output import (
    ExpectedOutputFile,
    WorkerOutputError,
    WorkerOutputReceipt,
    WorkerOutputRequest,
    verify_worker_output_archive,
)

NOW = datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)
KEY_ID = "f3-review"
IMAGE = "b" * 64
REPORT = "c" * 64
NONCE = "a" * 64
MANIFEST = "d" * 64


def _policy(source_digest):
    return BackendApprovalPolicy(
        backend_id="hyperv-windows", backend_version="1.0.0",
        implementation_sha256=source_digest, worker_image_sha256=IMAGE,
        host_platforms=("windows",), isolation_level="vm", network_mode="offline",
        resource_policy_ids=("standard-v1",), build_profile_ids=("windows-installer-v1",),
        minimum_review_epoch=4,
    )


def _signed_attestation(source_digest, *, epoch=4, review_id="F3-REVIEW-001"):
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    key = BackendReviewKey(
        KEY_ID, public, "2026-01-01T00:00:00Z", "2027-01-01T00:00:00Z",
        ("hyperv-windows",),
    )
    payload = {
        "schema_version": 1, "backend_id": "hyperv-windows", "backend_version": "1.0.0",
        "implementation_sha256": source_digest, "worker_image_sha256": IMAGE,
        "host_platforms": ["windows"], "isolation_level": "vm", "network_mode": "offline",
        "resource_policy_ids": ["standard-v1"], "build_profile_ids": ["windows-installer-v1"],
        "review_id": review_id, "review_report_sha256": REPORT, "review_epoch": epoch,
        "issued_at": "2026-12-07T05:00:00Z", "expires_at": "2026-12-08T05:00:00Z",
    }
    statement = {"schema_version": 1, "key_id": KEY_ID, "payload": payload}
    signature = private.sign(json.dumps(statement, sort_keys=True, separators=(",", ":")).encode())
    raw = json.dumps({**statement, "signature": base64.b64encode(signature).decode()}, sort_keys=True, separators=(",", ":"))
    return raw, key


def _registry_entry(source_digest, key, path="worker.py"):
    return BackendRegistryEntry(_policy(source_digest), path, {KEY_ID: key})


def _verified(tmp_path, *, epoch=4, review_id="F3-REVIEW-001"):
    source = b"reviewed worker source"
    (tmp_path / "worker.py").write_bytes(source)
    digest = sha256(source).hexdigest()
    raw, key = _signed_attestation(digest, epoch=epoch, review_id=review_id)
    return _verify_registry_entry(
        "hyperv-windows", _registry_entry(digest, key), raw,
        package_root=tmp_path, now=NOW,
    ).attestation


def test_builtin_backend_registry_is_empty_and_fails_closed():
    assert not BUILTIN_BACKEND_REGISTRY
    with pytest.raises(BackendRegistryError, match="No independently reviewed"):
        verify_builtin_backend_attestation("hyperv-windows", b"{}", now=NOW)


def test_backend_source_measurement_and_registry_digest_binding(tmp_path):
    source = b"reviewed implementation"
    (tmp_path / "worker.py").write_bytes(source)
    digest = sha256(source).hexdigest()
    measured = measure_backend_implementation(tmp_path, "worker.py")
    assert measured.sha256 == digest and measured.size_bytes == len(source)
    raw, key = _signed_attestation(digest)
    approved = _verify_registry_entry(
        "hyperv-windows", _registry_entry(digest, key), raw, package_root=tmp_path, now=NOW
    )
    assert approved.measurement.sha256 == approved.attestation.implementation_sha256


@pytest.mark.parametrize("path", [
    "../escape.py", "/absolute.py", "C:/ads.py", "folder\\escape.py",
    "CON.txt", "COM1.txt", "folder/LPT9.bin", "folder/NUL.bin",
])
def test_backend_registry_rejects_unsafe_source_paths(tmp_path, path):
    with pytest.raises(BackendRegistryError):
        measure_backend_implementation(tmp_path, path)


def test_backend_registry_rejects_source_tampering_and_symlinks(tmp_path):
    (tmp_path / "worker.py").write_bytes(b"changed")
    approved_digest = sha256(b"approved").hexdigest()
    raw, key = _signed_attestation(approved_digest)
    with pytest.raises(BackendRegistryError, match="does not match"):
        _verify_registry_entry(
            "hyperv-windows", _registry_entry(approved_digest, key), raw,
            package_root=tmp_path, now=NOW,
        )
    real = tmp_path / "real.py"
    real.write_text("x=1", encoding="utf-8")
    link = tmp_path / "link.py"
    try:
        link.symlink_to(real)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is unavailable.")
    with pytest.raises(BackendRegistryError):
        measure_backend_implementation(tmp_path, "link.py")


class FakeAnchor:
    def __init__(self):
        self.state = None
        self.fail_read = False
        self.commit_then_lose = False

    def read(self, _backend_id):
        if self.fail_read:
            raise OSError("offline")
        return self.state

    def compare_and_set(self, _backend_id, expected, replacement):
        if self.state != expected:
            return False
        self.state = replacement
        return not self.commit_then_lose


def test_backend_review_anchor_accepts_first_epoch_and_exact_replay(tmp_path):
    attestation = _verified(tmp_path)
    anchor = FakeAnchor()
    state = accept_backend_review_attestation(attestation, anchor=anchor)
    assert state.epoch == 4
    assert accept_backend_review_attestation(attestation, anchor=anchor) == state


def test_backend_review_anchor_rejects_rollback_and_equivocation(tmp_path):
    anchor = FakeAnchor()
    latest = _verified(tmp_path, epoch=5)
    old = _verified(tmp_path, epoch=4)
    accept_backend_review_attestation(latest, anchor=anchor)
    with pytest.raises(BackendReviewAnchorError, match="older"):
        accept_backend_review_attestation(old, anchor=anchor)
    different = _verified(tmp_path, epoch=5, review_id="F3-REVIEW-DIFFERENT")
    with pytest.raises(BackendReviewAnchorError, match="equivocation"):
        accept_backend_review_attestation(different, anchor=anchor)


def test_backend_review_anchor_fails_closed_when_unavailable_and_reconciles_lost_cas(tmp_path):
    attestation = _verified(tmp_path)
    offline = FakeAnchor()
    offline.fail_read = True
    with pytest.raises(BackendReviewAnchorError, match="unavailable"):
        accept_backend_review_attestation(attestation, anchor=offline)
    lost = FakeAnchor()
    lost.commit_then_lose = True
    assert accept_backend_review_attestation(attestation, anchor=lost).epoch == 4
    with pytest.raises(BackendReviewAnchorError, match="verifier-produced"):
        accept_backend_review_attestation(object(), anchor=FakeAnchor())


def _zip(entries, *, directories=(), compression=zipfile.ZIP_STORED):
    buffer = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        with zipfile.ZipFile(buffer, "w", compression=compression) as bundle:
            for directory in directories:
                bundle.writestr(directory.rstrip("/") + "/", b"")
            for name, data in entries:
                bundle.writestr(name, data)
    return buffer.getvalue()


def _expected(path, data):
    return ExpectedOutputFile(path, sha256(data).hexdigest(), len(data))


def _request(archive, files, *, run_id="run-001", nonce=NONCE, manifest=MANIFEST):
    request = WorkerOutputRequest(run_id, nonce, manifest, tuple(sorted(files, key=lambda x: x.path)))
    receipt = WorkerOutputReceipt(run_id, nonce, manifest, sha256(archive).hexdigest(), len(archive))
    return request, receipt


def test_worker_output_accepts_exact_declared_files_without_extracting(tmp_path):
    data = b"artifact bytes"
    archive = _zip([("dist/app.bin", data)], directories=("dist",))
    request, receipt = _request(archive, [_expected("dist/app.bin", data)])
    result = verify_worker_output_archive(archive, request, receipt)
    assert result.run_id == "run-001" and result.files[0].sha256 == sha256(data).hexdigest()
    assert list(tmp_path.iterdir()) == []


def test_worker_output_rejects_replay_receipt_and_hash_mismatch():
    data = b"artifact"
    archive = _zip([("app.bin", data)])
    request, receipt = _request(archive, [_expected("app.bin", data)])
    wrong = WorkerOutputReceipt("other-run", NONCE, MANIFEST, receipt.archive_sha256, len(archive))
    with pytest.raises(WorkerOutputError, match="different run"):
        verify_worker_output_archive(archive, request, wrong)
    wrong = WorkerOutputReceipt("run-001", "e" * 64, MANIFEST, receipt.archive_sha256, len(archive))
    with pytest.raises(WorkerOutputError, match="nonce"):
        verify_worker_output_archive(archive, request, wrong)
    bad = WorkerOutputRequest("run-001", NONCE, MANIFEST, (_expected("app.bin", b"not same"),))
    with pytest.raises(WorkerOutputError, match="SHA-256"):
        verify_worker_output_archive(archive, bad, receipt)


@pytest.mark.parametrize("name", ["../escape", "/absolute", "C:stream", "folder\\escape", "CON.txt", "folder/NUL.txt", "folder/noncanonical-e\u0301.txt"])
def test_worker_output_rejects_unsafe_paths(name):
    data = b"x"
    archive = _zip([(name, data)])
    request, receipt = _request(archive, [_expected(name, data)])
    with pytest.raises(WorkerOutputError):
        verify_worker_output_archive(archive, request, receipt)


def test_worker_output_rejects_symlink_special_file_case_collision_and_prefix_conflict():
    data = b"x"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        bundle.writestr(link, data)
    archive = buffer.getvalue()
    request, receipt = _request(archive, [_expected("link", data)])
    with pytest.raises(WorkerOutputError, match="symlink"):
        verify_worker_output_archive(archive, request, receipt)

    archive = _zip([("Readme.txt", data), ("README.txt", data)])
    request, receipt = _request(archive, [_expected("README.txt", data), _expected("Readme.txt", data)])
    with pytest.raises(WorkerOutputError, match="collid"):
        verify_worker_output_archive(archive, request, receipt)

    archive = _zip([("a", data), ("a/b", data)])
    request, receipt = _request(archive, [_expected("a", data), _expected("a/b", data)])
    with pytest.raises(WorkerOutputError, match="collid"):
        verify_worker_output_archive(archive, request, receipt)


def test_worker_output_rejects_zip_bomb_and_archive_polyglot_bytes():
    data = b"0" * 100_000
    archive = _zip([("large.txt", data)], compression=zipfile.ZIP_DEFLATED)
    request, receipt = _request(archive, [_expected("large.txt", data)])
    with pytest.raises(WorkerOutputError, match="compression-ratio"):
        verify_worker_output_archive(archive, request, receipt)
    clean = _zip([("app.bin", b"ok")])
    request, receipt = _request(clean + b"trailing", [_expected("app.bin", b"ok")])
    with pytest.raises(WorkerOutputError, match="ZIP"):
        verify_worker_output_archive(clean + b"trailing", request, receipt)


def _win(**changes):
    values = dict(
        platform_id="windows", architecture="amd64", os_release="10", os_build=26100,
        windows_edition_id="Professional", windows_hyperv_edition_supported=True,
        virtualization_firmware_enabled=True, slat_supported=True, hyperv_feature_enabled=True,
        hypervisor_present=True, kvm_device_available=None, is_wsl=False, cpu_count=8,
        available_memory_bytes=16 * 1024**3,
    )
    values.update(changes)
    return HostCapabilitySnapshot(**values)


def _linux(**changes):
    values = dict(
        platform_id="linux", architecture="x86_64", os_release="6.8", os_build=None,
        windows_edition_id=None, windows_hyperv_edition_supported=None,
        virtualization_firmware_enabled=None, slat_supported=None, hyperv_feature_enabled=None,
        hypervisor_present=None, kvm_device_available=True, is_wsl=False, cpu_count=8,
        available_memory_bytes=16 * 1024**3,
    )
    values.update(changes)
    return HostCapabilitySnapshot(**values)


def test_host_probe_separates_host_candidate_from_sandbox_availability():
    decision = evaluate_host_capabilities(_win())
    assert decision.host_candidate_ready
    assert not decision.backend_registered
    assert not decision.sandbox_available
    assert "no_independently_reviewed_backend_registered" in decision.reason_codes


def test_host_probe_rejects_unknown_windows_prerequisites_and_wsl_kvm():
    assert not evaluate_host_capabilities(_win(slat_supported=None)).host_candidate_ready
    assert not evaluate_host_capabilities(_win(windows_hyperv_edition_supported=False)).host_candidate_ready
    assert not evaluate_host_capabilities(_linux(is_wsl=True)).host_candidate_ready
    assert not evaluate_host_capabilities(_linux(kvm_device_available=False)).host_candidate_ready


def test_host_probe_rejects_low_resources_and_unknown_platform():
    assert not evaluate_host_capabilities(_win(cpu_count=2, available_memory_bytes=1024)).host_candidate_ready
    unsupported = HostCapabilitySnapshot(
        "darwin", "arm64", "24", None, None, None, None, None, None, None,
        None, False, 8, 16 * 1024**3,
    )
    assert not evaluate_host_capabilities(unsupported).sandbox_available
    snapshot, decision = probe_sandbox_availability()
    assert snapshot.platform_id
    assert decision.status == "sandbox_unavailable"


def test_backend_registry_rejects_symlinked_package_root(tmp_path):
    real_root = tmp_path / "real-root"
    real_root.mkdir()
    (real_root / "worker.py").write_text("x = 1", encoding="utf-8")
    linked_root = tmp_path / "linked-root"
    try:
        linked_root.symlink_to(real_root, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Directory symlink creation is unavailable.")
    with pytest.raises(BackendRegistryError, match="package root"):
        measure_backend_implementation(linked_root, "worker.py")


def test_backend_source_measurement_enforces_caller_size_limit(tmp_path):
    source = tmp_path / "worker.py"
    source.write_bytes(b"12345")
    with pytest.raises(BackendRegistryError, match="size limit"):
        measure_backend_implementation(tmp_path, "worker.py", maximum_bytes=4)


def test_windows_backend_measurement_rejects_hard_linked_source(tmp_path):
    import os
    if os.name != "nt":
        pytest.skip("Windows-specific hard-link policy.")
    source = tmp_path / "worker.py"
    source.write_bytes(b"reviewed source")
    linked = tmp_path / "worker-copy.py"
    try:
        os.link(source, linked)
    except OSError as exc:
        pytest.skip(f"Windows hard-link creation is unavailable: {exc}")
    with pytest.raises(BackendRegistryError, match="hard links"):
        measure_backend_implementation(tmp_path, "worker-copy.py")


def test_windows_backend_measurement_supports_nested_paths(tmp_path):
    import os
    if os.name != "nt":
        pytest.skip("Windows-specific no-follow path policy.")
    nested = tmp_path / "sub" / "deep"
    nested.mkdir(parents=True)
    source = b"nested reviewed worker source"
    (nested / "worker.py").write_bytes(source)
    measured = measure_backend_implementation(tmp_path, "sub/deep/worker.py")
    assert measured.sha256 == sha256(source).hexdigest()
    assert measured.size_bytes == len(source)


def test_windows_backend_measurement_rejects_nested_reparse_directory(tmp_path):
    import os
    if os.name != "nt":
        pytest.skip("Windows-specific no-follow path policy.")
    target = tmp_path / "outside"
    target.mkdir()
    (target / "worker.py").write_bytes(b"must not follow a junction")
    linked = tmp_path / "linked"
    try:
        linked.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Windows directory symlink privilege is unavailable: {exc}")
    with pytest.raises(BackendRegistryError, match="reparse point"):
        measure_backend_implementation(tmp_path, "linked/worker.py")


def test_windows_backend_measurement_rejects_nested_reparse_file(tmp_path):
    import os
    if os.name != "nt":
        pytest.skip("Windows-specific no-follow path policy.")
    nested = tmp_path / "sub"
    nested.mkdir()
    target = tmp_path / "outside.py"
    target.write_bytes(b"must not follow a file symlink")
    linked = nested / "worker.py"
    try:
        linked.symlink_to(target)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"Windows file symlink privilege is unavailable: {exc}")
    with pytest.raises(BackendRegistryError, match="reparse point"):
        measure_backend_implementation(tmp_path, "sub/worker.py")


class LockedBackendReviewAnchor(FakeAnchor):
    """Thread-safe in-memory CAS test double, not a production anchor."""
    def __init__(self):
        import threading
        super().__init__()
        self._lock = threading.Lock()

    def read(self, backend_id):
        with self._lock:
            if self.fail_read:
                raise OSError("offline")
            return self.state

    def compare_and_set(self, backend_id, expected, replacement):
        with self._lock:
            if self.state != expected:
                return False
            self.state = replacement
            return not self.commit_then_lose


def test_backend_review_anchor_concurrent_exact_acceptance_is_linearizable(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    attestation = _verified(tmp_path)
    anchor = LockedBackendReviewAnchor()
    with ThreadPoolExecutor(max_workers=16) as pool:
        states = list(pool.map(
            lambda _index: accept_backend_review_attestation(attestation, anchor=anchor),
            range(32),
        ))
    assert all(state == states[0] for state in states)
    assert states[0].epoch == attestation.review_epoch
    assert anchor.state == states[0]


def test_backend_review_anchor_concurrent_same_epoch_equivocation_has_one_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    import threading

    first = _verified(tmp_path, epoch=5, review_id="F3-REVIEW-RACE-A")
    second = _verified(tmp_path, epoch=5, review_id="F3-REVIEW-RACE-B")
    anchor = LockedBackendReviewAnchor()
    barrier = threading.Barrier(2)

    def accept(attestation):
        barrier.wait(timeout=5)
        try:
            return accept_backend_review_attestation(attestation, anchor=anchor)
        except BackendReviewAnchorError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        states = list(pool.map(accept, (first, second)))
    assert sum(state is not None for state in states) == 1
    assert anchor.state in states
