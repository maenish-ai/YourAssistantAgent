from __future__ import annotations

import base64
from hashlib import sha256
import io
import json
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.worker_channel import (
    WorkerChannelChallenge,
    WorkerChannelReceiptError,
    create_guest_key_binding_proof,
    verify_authenticated_worker_output_archive,
    verify_guest_key_binding,
    verify_signed_worker_output_receipt,
)
from yaa_lite.factory.worker_output import ExpectedOutputFile, WorkerOutputRequest

RUN_ID = "channel-run-001"
NONCE = "a" * 64
MANIFEST = "b" * 64
IMAGE = "c" * 64
POLICY = "d" * 64
BINDING = "e" * 64


def _challenge(files):
    return WorkerChannelChallenge(
        run_id=RUN_ID,
        nonce=NONCE,
        manifest_sha256=MANIFEST,
        worker_image_sha256=IMAGE,
        worker_policy_sha256=POLICY,
        transport_kind="hyperv_socket",
        transport_binding_sha256=BINDING,
        expected_files=tuple(sorted(files, key=lambda item: item.path)),
    )


def _archive(files):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as bundle:
        for path, data in files:
            bundle.writestr(path, data)
    return buffer.getvalue()


def _signed_receipt(challenge, archive, files, *, private=None, payload_changes=None):
    private = private or Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    payload = {
        "schema_version": 1,
        "run_id": challenge.run_id,
        "nonce": challenge.nonce,
        "manifest_sha256": challenge.manifest_sha256,
        "worker_image_sha256": challenge.worker_image_sha256,
        "worker_policy_sha256": challenge.worker_policy_sha256,
        "transport_kind": challenge.transport_kind,
        "transport_binding_sha256": challenge.transport_binding_sha256,
        "archive_sha256": sha256(archive).hexdigest(),
        "archive_size_bytes": len(archive),
        "files": [
            {"path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
            for item in sorted(files, key=lambda item: item.path)
        ],
        "result": "success",
    }
    if payload_changes:
        payload.update(payload_changes)
    key_id = sha256(public).hexdigest()
    statement = {"schema_version": 1, "key_id": key_id, "payload": payload}
    signature = private.sign(json.dumps(statement, sort_keys=True, separators=(",", ":")).encode())
    envelope = {**statement, "signature": base64.b64encode(signature).decode("ascii")}
    raw = json.dumps(envelope, sort_keys=True, separators=(",", ":"))
    return raw, public, payload


def _expected(path, data):
    return ExpectedOutputFile(path, sha256(data).hexdigest(), len(data))


def _session(challenge, public, secret=b"s" * 32):
    proof = create_guest_key_binding_proof(public, session_secret=secret, challenge=challenge)
    return verify_guest_key_binding(public, proof, session_secret=secret, challenge=challenge)


def test_signed_receipt_authenticates_run_and_output_before_archive_validation():
    data = b"signed output"
    files = [_expected("dist/app.bin", data)]
    challenge = _challenge(files)
    archive = _archive([("dist/app.bin", data)])
    request = WorkerOutputRequest(RUN_ID, NONCE, MANIFEST, tuple(files))
    raw, public, _payload = _signed_receipt(challenge, archive, files)
    session = _session(challenge, public)
    result = verify_authenticated_worker_output_archive(
        archive, raw, session=session, challenge=challenge, request=request
    )
    assert result.output.run_id == RUN_ID
    assert result.transport_kind == "hyperv_socket"
    assert result.transport_binding_sha256 == BINDING
    assert result.guest_key_sha256 == sha256(public).hexdigest()


def test_receipt_rejects_wrong_run_nonce_manifest_image_policy_and_channel_binding():
    data = b"x"
    files = [_expected("app.bin", data)]
    challenge = _challenge(files)
    archive = _archive([("app.bin", data)])
    changes = (
        ("run_id", "another-run"),
        ("nonce", "f" * 64),
        ("manifest_sha256", "f" * 64),
        ("worker_image_sha256", "f" * 64),
        ("worker_policy_sha256", "f" * 64),
        ("transport_binding_sha256", "f" * 64),
    )
    for key, value in changes:
        raw, public, _ = _signed_receipt(challenge, archive, files, payload_changes={key: value})
        session = _session(challenge, public)
        with pytest.raises(WorkerChannelReceiptError, match="does not match"):
            verify_signed_worker_output_receipt(raw, session=session, challenge=challenge)


def test_receipt_rejects_wrong_key_tampered_signature_and_key_id():
    data = b"x"
    files = [_expected("app.bin", data)]
    challenge = _challenge(files)
    archive = _archive([("app.bin", data)])
    raw, public, _ = _signed_receipt(challenge, archive, files)
    session = _session(challenge, public)
    other_public = Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    other_session = _session(challenge, other_public)
    with pytest.raises(WorkerChannelReceiptError, match="key ID"):
        verify_signed_worker_output_receipt(raw, session=other_session, challenge=challenge)
    envelope = json.loads(raw)
    envelope["signature"] = base64.b64encode(b"0" * 64).decode("ascii")
    with pytest.raises(WorkerChannelReceiptError, match="signature verification failed"):
        verify_signed_worker_output_receipt(json.dumps(envelope), session=session, challenge=challenge)
    envelope = json.loads(raw)
    envelope["key_id"] = "0" * 64
    with pytest.raises(WorkerChannelReceiptError, match="key ID"):
        verify_signed_worker_output_receipt(json.dumps(envelope), session=session, challenge=challenge)


def test_receipt_requires_exact_declared_output_files_and_strict_metadata():
    data = b"x"
    files = [_expected("app.bin", data)]
    challenge = _challenge(files)
    archive = _archive([("app.bin", data)])
    raw, public, payload = _signed_receipt(challenge, archive, files)
    payload["files"][0]["size_bytes"] = True
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    key_id = sha256(public).hexdigest()
    statement = {"schema_version": 1, "key_id": key_id, "payload": payload}
    signature = private.sign(json.dumps(statement, sort_keys=True, separators=(",", ":")).encode())
    malformed = json.dumps({**statement, "signature": base64.b64encode(signature).decode()})
    session = _session(challenge, public)
    with pytest.raises(WorkerChannelReceiptError, match="malformed output-file"):
        verify_signed_worker_output_receipt(malformed, session=session, challenge=challenge)


def test_receipt_rejects_duplicate_json_keys_and_unsupported_fields():
    data = b"x"
    files = [_expected("app.bin", data)]
    challenge = _challenge(files)
    archive = _archive([("app.bin", data)])
    raw, public, _ = _signed_receipt(challenge, archive, files)
    session = _session(challenge, public)
    duplicate = raw.replace('"schema_version":1', '"schema_version":1,"schema_version":1', 1)
    with pytest.raises(WorkerChannelReceiptError, match="duplicate"):
        verify_signed_worker_output_receipt(duplicate, session=session, challenge=challenge)
    envelope = json.loads(raw)
    envelope["unexpected"] = 1
    with pytest.raises(WorkerChannelReceiptError, match="envelope"):
        verify_signed_worker_output_receipt(json.dumps(envelope), session=session, challenge=challenge)


def test_request_and_challenge_must_match_and_archive_must_match_signed_receipt():
    data = b"x"
    files = [_expected("app.bin", data)]
    challenge = _challenge(files)
    archive = _archive([("app.bin", data)])
    raw, public, _ = _signed_receipt(challenge, archive, files)
    wrong_request = WorkerOutputRequest("other-run", NONCE, MANIFEST, tuple(files))
    request = WorkerOutputRequest(RUN_ID, NONCE, MANIFEST, tuple(files))
    session = _session(challenge, public)
    with pytest.raises(WorkerChannelReceiptError, match="differs"):
        verify_authenticated_worker_output_archive(
            archive, raw, session=session, challenge=challenge, request=wrong_request
        )
    with pytest.raises(WorkerChannelReceiptError, match="archive validation failed"):
        verify_authenticated_worker_output_archive(
            archive + b"tampered", raw, session=session, challenge=challenge, request=request
        )


def test_challenge_rejects_unsupported_transport_and_bad_digest():
    files = (_expected("app.bin", b"x"),)
    with pytest.raises(WorkerChannelReceiptError, match="transport kind"):
        WorkerChannelChallenge(RUN_ID, NONCE, MANIFEST, IMAGE, POLICY, "tcp", BINDING, files)
    with pytest.raises(WorkerChannelReceiptError, match="digest"):
        WorkerChannelChallenge(RUN_ID, NONCE, MANIFEST, "bad", POLICY, "vsock", BINDING, files)


def test_guest_ephemeral_key_must_prove_possession_of_the_per_run_session_secret():
    files = [_expected("app.bin", b"x")]
    challenge = _challenge(files)
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    proof = create_guest_key_binding_proof(public, session_secret=b"s" * 32, challenge=challenge)
    with pytest.raises(WorkerChannelReceiptError, match="not bound"):
        verify_guest_key_binding(public, proof, session_secret=b"t" * 32, challenge=challenge)
    session = verify_guest_key_binding(public, proof, session_secret=b"s" * 32, challenge=challenge)
    other_challenge = WorkerChannelChallenge(
        run_id=RUN_ID, nonce=NONCE, manifest_sha256=MANIFEST,
        worker_image_sha256=IMAGE, worker_policy_sha256=POLICY,
        transport_kind="vsock", transport_binding_sha256=BINDING,
        expected_files=tuple(files),
    )
    with pytest.raises(WorkerChannelReceiptError, match="does not match"):
        verify_signed_worker_output_receipt("{}", session=session, challenge=other_challenge)
