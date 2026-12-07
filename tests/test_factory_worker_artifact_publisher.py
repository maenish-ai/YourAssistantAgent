from __future__ import annotations

import base64
from hashlib import sha256
import io
import json
import os
import stat
import zipfile

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX no-follow publisher tests; Windows has a separate fail-closed test")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.worker_channel import (
    WorkerChannelChallenge,
    create_guest_key_binding_proof,
    verify_authenticated_worker_output_archive,
    verify_guest_key_binding,
)
from yaa_lite.factory.worker_output import ExpectedOutputFile, WorkerOutputRequest
from yaa_lite.factory.worker_artifact_publisher import (
    WorkerArtifactPublishError,
    publish_authenticated_worker_output,
)

RUN_ID = "publisher-run-001"
NONCE = "a" * 64
MANIFEST = "b" * 64
IMAGE = "c" * 64
POLICY = "d" * 64
BINDING = "e" * 64


class FakeRunAnchor:
    def __init__(self):
        self.states = {}
        self.fail_read = False
        self.fail_published_cas = False

    def read(self, nonce_sha256):
        if self.fail_read:
            raise OSError("offline")
        return self.states.get(nonce_sha256)

    def compare_and_set(self, nonce_sha256, expected, replacement):
        if self.fail_published_cas and replacement.phase == "published":
            self.fail_published_cas = False
            raise OSError("simulated lost/unavailable completion")
        if self.states.get(nonce_sha256) != expected:
            return False
        self.states[nonce_sha256] = replacement
        return True


def _verified_output(data=b"worker artifact bytes"):
    entry = ExpectedOutputFile("dist/app.bin", sha256(data).hexdigest(), len(data))
    challenge = WorkerChannelChallenge(
        run_id=RUN_ID, nonce=NONCE, manifest_sha256=MANIFEST,
        worker_image_sha256=IMAGE, worker_policy_sha256=POLICY,
        transport_kind="vsock", transport_binding_sha256=BINDING,
        expected_files=(entry,),
    )
    archive_io = io.BytesIO()
    with zipfile.ZipFile(archive_io, "w", compression=zipfile.ZIP_STORED) as bundle:
        bundle.writestr(entry.path, data)
    archive = archive_io.getvalue()
    request = WorkerOutputRequest(RUN_ID, NONCE, MANIFEST, (entry,))
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    payload = {
        "schema_version": 1, "run_id": RUN_ID, "nonce": NONCE,
        "manifest_sha256": MANIFEST, "worker_image_sha256": IMAGE,
        "worker_policy_sha256": POLICY, "transport_kind": "vsock",
        "transport_binding_sha256": BINDING,
        "archive_sha256": sha256(archive).hexdigest(), "archive_size_bytes": len(archive),
        "files": [{"path": entry.path, "sha256": entry.sha256, "size_bytes": entry.size_bytes}],
        "result": "success",
    }
    key_id = sha256(public).hexdigest()
    statement = {"schema_version": 1, "key_id": key_id, "payload": payload}
    signature = private.sign(json.dumps(statement, sort_keys=True, separators=(",", ":")).encode())
    receipt = json.dumps(
        {**statement, "signature": base64.b64encode(signature).decode()},
        sort_keys=True, separators=(",", ":"),
    )
    secret = b"s" * 32
    proof = create_guest_key_binding_proof(public, session_secret=secret, challenge=challenge)
    session = verify_guest_key_binding(public, proof, session_secret=secret, challenge=challenge)
    return verify_authenticated_worker_output_archive(
        archive, receipt, session=session, challenge=challenge, request=request
    ), archive


def _root(tmp_path):
    root = tmp_path / "quarantine"
    root.mkdir(mode=0o700)
    root.chmod(0o700)
    return root


def _artifact_name(output):
    return f"yaa-{output.nonce_sha256[:32]}-{output.output.archive_sha256[:16]}.zip"


def test_publish_writes_exact_verified_zip_exclusively_and_marks_anchor(tmp_path):
    output, archive = _verified_output()
    root = _root(tmp_path)
    result = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=FakeRunAnchor())
    assert result.path == root / _artifact_name(output)
    assert result.path.read_bytes() == archive
    assert result.sha256 == output.output.archive_sha256
    assert result.size_bytes == len(archive)
    assert result.state.phase == "published"
    assert result.newly_written is True
    assert stat.S_IMODE(result.path.stat().st_mode) == 0o600
    assert list(root.iterdir()) == [result.path]


def test_exact_retry_reconciles_existing_bytes_without_overwrite(tmp_path):
    output, archive = _verified_output()
    root, anchor = _root(tmp_path), FakeRunAnchor()
    first = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    second = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert second.path == first.path and second.state == first.state
    assert second.newly_written is False and second.path.read_bytes() == archive


def test_conflicting_existing_artifact_is_never_overwritten(tmp_path):
    output, archive = _verified_output()
    root, anchor = _root(tmp_path), FakeRunAnchor()
    final = root / _artifact_name(output)
    final.write_bytes(b"owner data - must remain untouched")
    with pytest.raises(WorkerArtifactPublishError, match="conflicting final"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert final.read_bytes() == b"owner data - must remain untouched"
    assert anchor.states[output.nonce_sha256].phase == "publishing"


def test_symlink_final_artifact_and_symlink_root_fail_closed(tmp_path):
    output, archive = _verified_output()
    root = _root(tmp_path)
    target = tmp_path / "target.bin"
    target.write_bytes(b"do not touch")
    (root / _artifact_name(output)).symlink_to(target)
    with pytest.raises(WorkerArtifactPublishError, match="unsafe"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=FakeRunAnchor())
    assert target.read_bytes() == b"do not touch"
    (tmp_path / "second").mkdir()
    real_root = _root(tmp_path / "second")
    symlink_root = tmp_path / "linked-root"
    symlink_root.symlink_to(real_root, target_is_directory=True)
    with pytest.raises(WorkerArtifactPublishError, match="without following links"):
        publish_authenticated_worker_output(output, archive, quarantine_root=symlink_root, anchor=FakeRunAnchor())


def test_wrong_archive_bytes_are_rejected_before_nonce_consumption(tmp_path):
    output, archive = _verified_output()
    anchor = FakeRunAnchor()
    with pytest.raises(WorkerArtifactPublishError, match="differ from the authenticated"):
        publish_authenticated_worker_output(output, archive + b"tamper", quarantine_root=_root(tmp_path), anchor=anchor)
    assert anchor.states == {}


def test_unavailable_anchor_fails_before_any_artifact_is_written(tmp_path):
    output, archive = _verified_output()
    root, anchor = _root(tmp_path), FakeRunAnchor()
    anchor.fail_read = True
    with pytest.raises(WorkerArtifactPublishError, match="Independent publication anchor"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert list(root.iterdir()) == []


def test_lost_completion_response_reconciles_existing_artifact_on_retry(tmp_path):
    output, archive = _verified_output()
    root, anchor = _root(tmp_path), FakeRunAnchor()
    anchor.fail_published_cas = True
    with pytest.raises(WorkerArtifactPublishError, match="needs reconciliation"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert anchor.states[output.nonce_sha256].phase == "publishing"
    result = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert result.state.phase == "published" and result.newly_written is False
    assert result.path.read_bytes() == archive


def test_published_anchor_with_missing_artifact_is_not_silently_recreated(tmp_path):
    output, archive = _verified_output()
    root, anchor = _root(tmp_path), FakeRunAnchor()
    result = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    result.path.unlink()
    with pytest.raises(WorkerArtifactPublishError, match="says artifact is published"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert list(root.iterdir()) == []


def test_insecure_quarantine_permissions_are_rejected(tmp_path):
    output, archive = _verified_output()
    root = tmp_path / "permissive"
    root.mkdir(mode=0o755)
    root.chmod(0o755)
    with pytest.raises(WorkerArtifactPublishError, match="inaccessible to group/others"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=FakeRunAnchor())


def test_crash_after_atomic_link_before_temp_unlink_is_reconciled(tmp_path):
    output, archive = _verified_output()
    root = _root(tmp_path)
    final = root / _artifact_name(output)
    pending = root / f".pending-{_artifact_name(output)[:-4]}.part"
    final.write_bytes(archive)
    os.chmod(final, 0o600)
    os.link(final, pending)
    assert final.stat().st_nlink == 2
    result = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=FakeRunAnchor())
    assert result.state.phase == "published" and result.newly_written is False
    assert final.stat().st_nlink == 1 and not pending.exists()
    assert final.read_bytes() == archive


def test_incomplete_pending_file_is_not_overwritten_or_published(tmp_path):
    output, archive = _verified_output()
    root, anchor = _root(tmp_path), FakeRunAnchor()
    pending = root / f".pending-{_artifact_name(output)[:-4]}.part"
    pending.write_bytes(b"partial crash residue")
    os.chmod(pending, 0o600)
    with pytest.raises(WorkerArtifactPublishError, match="stale or conflicting pending"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert pending.read_bytes() == b"partial crash residue"
    assert not (root / _artifact_name(output)).exists()
    assert anchor.states[output.nonce_sha256].phase == "publishing"


def test_unexplained_hardlink_to_final_artifact_fails_closed(tmp_path):
    output, archive = _verified_output()
    root, anchor = _root(tmp_path), FakeRunAnchor()
    final, outside = root / _artifact_name(output), tmp_path / "unexpected-link.bin"
    final.write_bytes(archive)
    os.chmod(final, 0o600)
    os.link(final, outside)
    with pytest.raises(WorkerArtifactPublishError, match="unexplained hard link"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert final.read_bytes() == archive and outside.read_bytes() == archive
    assert final.stat().st_nlink == 2
    assert anchor.states[output.nonce_sha256].phase == "publishing"


def test_intermediate_symlink_in_quarantine_path_is_rejected(tmp_path):
    output, archive = _verified_output()
    real_parent = tmp_path / "real-parent"
    real_parent.mkdir()
    real_root = _root(real_parent)
    linked_parent = tmp_path / "linked-parent"
    linked_parent.symlink_to(real_parent, target_is_directory=True)
    anchor = FakeRunAnchor()
    with pytest.raises(WorkerArtifactPublishError, match="without following links"):
        publish_authenticated_worker_output(output, archive, quarantine_root=linked_parent / "quarantine", anchor=anchor)
    assert list(real_root.iterdir()) == [] and anchor.states == {}
