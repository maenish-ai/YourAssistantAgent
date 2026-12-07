from __future__ import annotations

import base64
import ctypes
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import pytest
import zipfile

from yaa_lite.factory.worker_artifact_publisher import (
    WorkerArtifactPublishError,
    _artifact_id,
    publish_authenticated_worker_output,
)
from yaa_lite.factory.worker_artifact_publisher_windows import (
    _parse_windows_quarantine_root,
    _open_windows_quarantine_root,
    publish_windows_authenticated_worker_output,
)
from yaa_lite.factory.worker_channel import (
    WorkerChannelChallenge,
    create_guest_key_binding_proof,
    verify_authenticated_worker_output_archive,
    verify_guest_key_binding,
)
from yaa_lite.factory.worker_output import ExpectedOutputFile, WorkerOutputRequest

RUN_ID = "windows-publisher-run-001"
NONCE = "1" * 64
MANIFEST = "2" * 64
IMAGE = "3" * 64
POLICY = "4" * 64
BINDING = "5" * 64


class FakeRunAnchor:
    def __init__(self):
        self.states = {}
        self.fail_read = False

    def read(self, nonce_sha256):
        if self.fail_read:
            raise OSError("offline")
        return self.states.get(nonce_sha256)

    def compare_and_set(self, nonce_sha256, expected, replacement):
        if self.states.get(nonce_sha256) != expected:
            return False
        self.states[nonce_sha256] = replacement
        return True


def _verified_output(data=b"authenticated Windows worker artifact"):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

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
    secret = b"w" * 32
    proof = create_guest_key_binding_proof(public, session_secret=secret, challenge=challenge)
    session = verify_guest_key_binding(public, proof, session_secret=secret, challenge=challenge)
    return verify_authenticated_worker_output_archive(
        archive, receipt, session=session, challenge=challenge, request=request
    ), archive


def _windows_api_and_security(path: Path):
    from yaa_lite.factory.worker_artifact_publisher_windows import (
        _current_user_sid,
        _load_windows_api,
    )

    api = _load_windows_api()
    user_buffer, user_sid = _current_user_sid(api)
    sid_text = api.wintypes.LPWSTR()
    if not api.advapi32.ConvertSidToStringSidW(user_sid, ctypes.byref(sid_text)):
        raise OSError(ctypes.get_last_error(), "ConvertSidToStringSidW failed")
    try:
        sddl = f"O:{sid_text.value}D:P(A;;FA;;;{sid_text.value})(A;;FA;;;SY)"
    finally:
        api.kernel32.LocalFree(sid_text)
    descriptor = ctypes.c_void_p()
    if not api.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        sddl, 1, ctypes.byref(descriptor), None
    ):
        raise OSError(ctypes.get_last_error(), "ConvertStringSecurityDescriptorToSecurityDescriptorW failed")
    attributes = api.SecurityAttributes()
    attributes.length = ctypes.sizeof(attributes)
    attributes.security_descriptor = descriptor
    attributes.inherit_handle = False
    return api, user_buffer, descriptor, attributes


def _secure_directory(path: Path):
    api, user_buffer, descriptor, attributes = _windows_api_and_security(path)
    try:
        if not api.kernel32.CreateDirectoryW(str(path), ctypes.byref(attributes)):
            raise OSError(ctypes.get_last_error(), "CreateDirectoryW failed")
    finally:
        api.kernel32.LocalFree(descriptor)
    return path




def _directory_with_broad_acl(path: Path):
    api, user_buffer, descriptor, attributes = _windows_api_and_security(path)
    try:
        sid_text = api.wintypes.LPWSTR()
        # The descriptor's owner is the current user, but Everyone is also
        # granted full control. The production validator must reject it.
        from yaa_lite.factory.worker_artifact_publisher_windows import _current_user_sid
        current_buffer, current_sid = _current_user_sid(api)
        if not api.advapi32.ConvertSidToStringSidW(current_sid, ctypes.byref(sid_text)):
            raise OSError(ctypes.get_last_error(), "ConvertSidToStringSidW failed")
        api.kernel32.LocalFree(descriptor)
        sddl = f"O:{sid_text.value}D:P(A;;FA;;;WD)(A;;FA;;;{sid_text.value})(A;;FA;;;SY)"
        api.kernel32.LocalFree(sid_text)
        descriptor = ctypes.c_void_p()
        if not api.advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
            sddl, 1, ctypes.byref(descriptor), None
        ):
            raise OSError(ctypes.get_last_error(), "Could not create broad test DACL")
        attributes.security_descriptor = descriptor
        if not api.kernel32.CreateDirectoryW(str(path), ctypes.byref(attributes)):
            raise OSError(ctypes.get_last_error(), "CreateDirectoryW failed")
    finally:
        if descriptor:
            api.kernel32.LocalFree(descriptor)
    return path


def _secure_file(path: Path, data: bytes):
    api, user_buffer, descriptor, attributes = _windows_api_and_security(path)
    try:
        handle = api.kernel32.CreateFileW(
            str(path), 0x80000000 | 0x40000000 | 0x00010000 | 0x00020000 | 0x00000080,
            0x00000001 | 0x00000004, ctypes.byref(attributes), 1,
            0x00200000 | 0x08000000 | 0x80000000, None,
        )
        value = handle if isinstance(handle, int) else ctypes.cast(handle, ctypes.c_void_p).value
        if not value or value == ctypes.c_void_p(-1).value:
            raise OSError(ctypes.get_last_error(), "CreateFileW failed")
        try:
            offset = 0
            while offset < len(data):
                block = data[offset:offset + 1024 * 1024]
                buffer = ctypes.create_string_buffer(block, len(block))
                written = api.wintypes.DWORD()
                if not api.kernel32.WriteFile(value, buffer, len(block), ctypes.byref(written), None):
                    raise OSError(ctypes.get_last_error(), "WriteFile failed")
                if not written.value:
                    raise OSError("WriteFile made no progress")
                offset += int(written.value)
            if not api.kernel32.FlushFileBuffers(value):
                raise OSError(ctypes.get_last_error(), "FlushFileBuffers failed")
        finally:
            api.kernel32.CloseHandle(value)
    finally:
        api.kernel32.LocalFree(descriptor)


@pytest.mark.parametrize("path", [
    "C:relative\\quarantine",
    "C:\\Temp\\..\\quarantine",
    "C:\\Temp\\NUL",
    "C:\\Temp\\COM1 .txt",
    "C:\\Temp\\CLOCK$",
    "C:\\Temp\\name.",
    "C:\\Temp\\name:stream",
    "\\\\server\\share\\quarantine",
    "\\\\?\\C:\\Temp\\quarantine",
    "\\\\.\\C:\\Temp\\quarantine",
])
def test_windows_quarantine_path_parser_rejects_noncanonical_or_device_paths(path):
    with pytest.raises(ValueError):
        _parse_windows_quarantine_root(path)


def test_windows_quarantine_path_parser_accepts_canonical_local_drive_path():
    path, parts = _parse_windows_quarantine_root("C:\\ProgramData\\YAA\\Quarantine\\")
    assert path == "\\\\?\\C:\\ProgramData\\YAA\\Quarantine"
    assert parts == ("ProgramData", "YAA", "Quarantine")


def test_windows_publisher_rejects_wrong_archive_before_anchor_or_platform_api():
    output, archive = _verified_output()
    anchor = FakeRunAnchor()
    with pytest.raises(WorkerArtifactPublishError, match="authenticated output receipt"):
        publish_windows_authenticated_worker_output(
            output, archive + b"tampered", quarantine_root="C:\\unused\\quarantine",
            anchor=anchor, artifact_id=_artifact_id(output),
        )
    assert anchor.states == {}


@pytest.mark.skipif(os.name != "nt", reason="Native CreateFileW quarantine integration tests run on Windows CI")
def test_windows_publish_uses_owner_only_no_replace_quarantine_and_exact_retry(tmp_path):
    output, archive = _verified_output()
    root = _secure_directory(tmp_path / "quarantine")
    anchor = FakeRunAnchor()

    first = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    second = publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)

    assert first.path == root / f"{_artifact_id(output)}.zip"
    assert first.path.read_bytes() == archive
    assert first.sha256 == output.output.archive_sha256
    assert first.state.phase == "published"
    assert first.newly_written is True
    assert second.path == first.path and second.state == first.state
    assert second.newly_written is False
    assert [item.name for item in root.iterdir()] == [first.path.name]


@pytest.mark.skipif(os.name != "nt", reason="Native CreateFileW quarantine integration tests run on Windows CI")
def test_windows_conflicting_final_file_is_never_overwritten(tmp_path):
    output, archive = _verified_output()
    root = _secure_directory(tmp_path / "quarantine")
    final = root / f"{_artifact_id(output)}.zip"
    original = b"owner data that must remain unchanged"
    _secure_file(final, original)

    with pytest.raises(WorkerArtifactPublishError):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=FakeRunAnchor())
    assert final.read_bytes() == original


@pytest.mark.skipif(os.name != "nt", reason="Native CreateFileW quarantine integration tests run on Windows CI")
def test_windows_partial_pending_file_is_not_overwritten_or_published(tmp_path):
    output, archive = _verified_output()
    root = _secure_directory(tmp_path / "quarantine")
    pending = root / f".pending-{_artifact_id(output)}.part"
    original = b"partial crash residue"
    _secure_file(pending, original)

    with pytest.raises(WorkerArtifactPublishError):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=FakeRunAnchor())
    assert pending.read_bytes() == original
    assert not (root / f"{_artifact_id(output)}.zip").exists()


@pytest.mark.skipif(os.name != "nt", reason="Native CreateFileW quarantine integration tests run on Windows CI")
def test_windows_broad_root_acl_is_rejected(tmp_path):
    broad_root = _directory_with_broad_acl(tmp_path / "broad-acl")
    with pytest.raises(WorkerArtifactPublishError, match="DACL|owned"):
        _open_windows_quarantine_root(broad_root)


@pytest.mark.skipif(os.name != "nt", reason="Native CreateFileW quarantine integration tests run on Windows CI")
def test_windows_unavailable_anchor_fails_before_creating_pending_file(tmp_path):
    output, archive = _verified_output()
    root = _secure_directory(tmp_path / "quarantine")
    anchor = FakeRunAnchor()
    anchor.fail_read = True

    with pytest.raises(WorkerArtifactPublishError, match="Independent publication anchor"):
        publish_authenticated_worker_output(output, archive, quarantine_root=root, anchor=anchor)
    assert list(root.iterdir()) == []


@pytest.mark.skipif(os.name != "nt", reason="Native CreateFileW quarantine integration tests run on Windows CI")
def test_windows_symlinked_quarantine_root_fails_closed(tmp_path):
    root = _secure_directory(tmp_path / "real-quarantine")
    link = tmp_path / "linked-quarantine"
    try:
        os.symlink(root, link, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"Windows symlink privilege is unavailable: {exc}")
    with pytest.raises(WorkerArtifactPublishError):
        _open_windows_quarantine_root(link)
