from hashlib import sha256
import json

import pytest

from yaa_lite.factory.contract import parse_manifest
from yaa_lite.factory.dependency_lock import (
    DependencyLockError,
    create_dependency_lock,
    DependencyLock,
    LockedDependency,
    create_spdx_sbom,
    evaluate_dependency_release_gate,
    parse_dependency_lock,
    serialize_dependency_lock,
    verify_cached_artifacts,
    verify_dependency_lock,
)


def _manifest(dependencies=()):
    value = {
        "schema_version": 1,
        "project_id": "dependency_demo",
        "template_id": "python_cli",
        "template_version": "1.0.0",
        "template_sha256": "a" * 64,
        "target_platforms": ["windows"],
        "runtime_profile_ids": ["windows-python-3.11"],
        "build_profile_ids": ["windows-installer-v1"],
        "requested_outputs": ["windows_installer"],
        "resource_policy_id": "standard-v1",
        "network_policy_id": "offline-v1",
        "source_files": [{"path": "main.py", "sha256": "b" * 64, "size_bytes": 1}],
        "dependencies": list(dependencies),
        "options": {},
    }
    return parse_manifest(json.dumps(value))


def _dependencies():
    return [
        {"name": "requests", "version": "2.32.3", "sha256": "c" * 64},
        {"name": "urllib3", "version": "2.2.1", "sha256": "d" * 64},
    ]


def test_dependency_lock_is_deterministic_and_manifest_bound():
    manifest = _manifest(_dependencies())
    first = create_dependency_lock(manifest)
    second = create_dependency_lock(manifest)
    assert first == second
    assert len(first.lock_sha256) == 64
    assert first.manifest_sha256
    assert verify_dependency_lock(first, manifest)


def test_dependency_lock_round_trip_is_canonical():
    lock = create_dependency_lock(_manifest(_dependencies()))
    encoded = serialize_dependency_lock(lock)
    parsed = parse_dependency_lock(encoded)
    assert parsed == lock
    assert serialize_dependency_lock(parsed) == encoded


def test_dependency_lock_rejects_duplicate_json_keys():
    lock = create_dependency_lock(_manifest(_dependencies()))
    raw = serialize_dependency_lock(lock).decode()
    raw = raw.replace('"schema_version":1', '"schema_version":1,"schema_version":1', 1)
    with pytest.raises(DependencyLockError, match="duplicate"):
        parse_dependency_lock(raw)


def test_dependency_lock_must_match_manifest():
    first = _manifest(_dependencies())
    second = _manifest([{"name": "requests", "version": "2.32.3", "sha256": "e" * 64}])
    lock = create_dependency_lock(first)
    with pytest.raises(DependencyLockError, match="does not match"):
        verify_dependency_lock(lock, second)


def test_cache_verification_checks_every_digest_and_rejects_extra_content():
    requests = b"requests-wheel-content"
    urllib = b"urllib3-wheel-content"
    requests_sha = sha256(requests).hexdigest()
    urllib_sha = sha256(urllib).hexdigest()
    manifest = _manifest([
        {"name": "requests", "version": "2.32.3", "sha256": requests_sha},
        {"name": "urllib3", "version": "2.2.1", "sha256": urllib_sha},
    ])
    lock = create_dependency_lock(manifest)
    artifacts = verify_cached_artifacts(lock, {requests_sha: requests, urllib_sha: urllib})
    assert [item.size_bytes for item in artifacts] == [len(requests), len(urllib)]
    with pytest.raises(DependencyLockError, match="SHA-256"):
        verify_cached_artifacts(lock, {requests_sha: b"tampered", urllib_sha: urllib})
    with pytest.raises(DependencyLockError, match="unreferenced"):
        verify_cached_artifacts(lock, {requests_sha: requests, urllib_sha: urllib, "0" * 64: b"extra"})


def test_spdx_sbom_is_deterministic_and_does_not_invent_metadata():
    lock = create_dependency_lock(_manifest(_dependencies()))
    first = create_spdx_sbom(lock, created_at="2026-12-04T00:00:00Z")
    second = create_spdx_sbom(lock, created_at="2026-12-04T00:00:00Z")
    assert first == second
    sbom = json.loads(first)
    assert sbom["spdxVersion"] == "SPDX-2.3"
    assert len(sbom["packages"]) == 2
    assert all(item["licenseDeclared"] == "NOASSERTION" for item in sbom["packages"])
    assert all(item["downloadLocation"] == "NOASSERTION" for item in sbom["packages"])


def test_release_gate_blocks_unknown_registry_license_and_advisories():
    result = evaluate_dependency_release_gate(create_dependency_lock(_manifest(_dependencies())))
    assert result.allowed is False
    assert len(result.blockers) == 6
    assert any("license is NOASSERTION" in item for item in result.blockers)
    assert any("advisory status is unknown" in item for item in result.blockers)


def test_empty_dependency_lock_has_no_dependency_release_blockers():
    result = evaluate_dependency_release_gate(create_dependency_lock(_manifest()))
    assert result.allowed is True
    assert result.blockers == ()


def test_sbom_rejects_invalid_timestamps():
    lock = create_dependency_lock(_manifest())
    for timestamp in ("not-a-date", "2026-99-99T00:00:00Z", "2026-12-04T00:00:00+03:00"):
        with pytest.raises(DependencyLockError):
            create_spdx_sbom(lock, created_at=timestamp)


def test_lock_parser_rejects_unverified_registry_license_or_advisory_fields():
    lock = create_dependency_lock(_manifest(_dependencies()))
    payload = json.loads(serialize_dependency_lock(lock))
    payload["dependencies"][0]["license_expression"] = "MIT"
    payload["lock_sha256"] = "0" * 64
    with pytest.raises(DependencyLockError):
        parse_dependency_lock(json.dumps(payload))


def test_lock_object_rejects_boolean_schema_version():
    lock = create_dependency_lock(_manifest(_dependencies()))
    invalid = DependencyLock(True, lock.manifest_sha256, lock.dependencies, lock.lock_sha256)
    with pytest.raises(DependencyLockError):
        serialize_dependency_lock(invalid)


def test_lock_object_rejects_noncanonical_dependency_order():
    lock = create_dependency_lock(_manifest(_dependencies()))
    reversed_entries = tuple(reversed(lock.dependencies))
    invalid = DependencyLock(
        lock.schema_version,
        lock.manifest_sha256,
        reversed_entries,
        lock.lock_sha256,
    )
    with pytest.raises(DependencyLockError, match="sorted order"):
        serialize_dependency_lock(invalid)
