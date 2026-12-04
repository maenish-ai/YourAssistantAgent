"""F2 deterministic dependency locks, content-cache verification and SPDX output.

This module intentionally does not fetch, install, unpack or execute packages.
Registry, license and advisory metadata remain NOASSERTION until a separately
verified catalog integration is implemented.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from typing import Mapping

from .contract import ProjectManifest, validate_manifest
from .generator import manifest_digest

MAX_LOCK_BYTES = 256 * 1024
MAX_CACHED_ARTIFACT_BYTES = 64 * 1024 * 1024
MAX_TOTAL_CACHE_BYTES = 256 * 1024 * 1024
MAX_LOCKED_DEPENDENCIES = 128
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PACKAGE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_VERSION = re.compile(
    r"^(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
    r"(?:\+[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?$"
)


class DependencyLockError(ValueError):
    """Dependency lock, artifact cache or SBOM data is invalid."""


@dataclass(frozen=True)
class LockedDependency:
    name: str
    version: str
    sha256: str
    registry_id: str = "NOASSERTION"
    license_expression: str = "NOASSERTION"
    advisory_status: str = "unknown"


@dataclass(frozen=True)
class DependencyLock:
    schema_version: int
    manifest_sha256: str
    dependencies: tuple[LockedDependency, ...]
    lock_sha256: str


@dataclass(frozen=True)
class CachedArtifact:
    name: str
    version: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class DependencyGateResult:
    allowed: bool
    blockers: tuple[str, ...]
    lock_sha256: str


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise DependencyLockError("Dependency lock contains a duplicate JSON key.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise DependencyLockError("Dependency lock contains a non-standard JSON constant.")


def _manifest_from_payload(manifest: ProjectManifest) -> ProjectManifest:
    payload = {
        "schema_version": manifest.schema_version,
        "project_id": manifest.project_id,
        "template_id": manifest.template_id,
        "template_version": manifest.template_version,
        "template_sha256": manifest.template_sha256,
        "target_platforms": list(manifest.target_platforms),
        "runtime_profile_ids": list(manifest.runtime_profile_ids),
        "build_profile_ids": list(manifest.build_profile_ids),
        "requested_outputs": list(manifest.requested_outputs),
        "resource_policy_id": manifest.resource_policy_id,
        "network_policy_id": manifest.network_policy_id,
        "source_files": [
            {"path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
            for item in manifest.source_files
        ],
        "dependencies": [
            {"name": item.name, "version": item.version, "sha256": item.sha256}
            for item in manifest.dependencies
        ],
        "options": dict(manifest.options),
    }
    try:
        return validate_manifest(payload)
    except Exception as exc:
        raise DependencyLockError("Manifest failed F0 validation before dependency locking.") from exc


def _lock_payload(manifest_sha: str, dependencies: tuple[LockedDependency, ...]) -> dict:
    return {
        "schema_version": 1,
        "manifest_sha256": manifest_sha,
        "dependencies": [
            {
                "name": item.name,
                "version": item.version,
                "sha256": item.sha256,
                "registry_id": item.registry_id,
                "license_expression": item.license_expression,
                "advisory_status": item.advisory_status,
            }
            for item in dependencies
        ],
    }


def _canonical_json(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _lock_digest(manifest_sha: str, dependencies: tuple[LockedDependency, ...]) -> str:
    return sha256(_canonical_json(_lock_payload(manifest_sha, dependencies))).hexdigest()


def create_dependency_lock(manifest: ProjectManifest) -> DependencyLock:
    """Create a deterministic lock snapshot from already hash-pinned F0 metadata."""
    if not isinstance(manifest, ProjectManifest):
        raise DependencyLockError("Dependency locking requires a validated F0 manifest.")
    manifest = _manifest_from_payload(manifest)
    entries = tuple(
        LockedDependency(item.name, item.version, item.sha256)
        for item in sorted(manifest.dependencies, key=lambda dep: (dep.name.casefold(), dep.version, dep.sha256))
    )
    if len(entries) > MAX_LOCKED_DEPENDENCIES:
        raise DependencyLockError("Dependency count exceeds the F2 lock limit.")
    manifest_sha = manifest_digest(manifest)
    return DependencyLock(1, manifest_sha, entries, _lock_digest(manifest_sha, entries))


def serialize_dependency_lock(lock: DependencyLock) -> bytes:
    _validate_lock_object(lock)
    payload = _lock_payload(lock.manifest_sha256, lock.dependencies)
    payload["lock_sha256"] = lock.lock_sha256
    encoded = _canonical_json(payload)
    if len(encoded) > MAX_LOCK_BYTES:
        raise DependencyLockError("Dependency lock exceeds the maximum encoded size.")
    return encoded


def _validate_lock_object(lock: DependencyLock) -> None:
    if not isinstance(lock, DependencyLock) or type(lock.schema_version) is not int or lock.schema_version != 1:
        raise DependencyLockError("Unsupported dependency lock object or schema version.")
    if not isinstance(lock.manifest_sha256, str) or not _SHA256.fullmatch(lock.manifest_sha256):
        raise DependencyLockError("Dependency lock manifest digest is invalid.")
    if not isinstance(lock.dependencies, tuple) or len(lock.dependencies) > MAX_LOCKED_DEPENDENCIES:
        raise DependencyLockError("Dependency lock list is invalid or too large.")
    seen = set()
    for item in lock.dependencies:
        if not isinstance(item, LockedDependency):
            raise DependencyLockError("Dependency lock contains an invalid entry.")
        if (not isinstance(item.name, str) or not _PACKAGE.fullmatch(item.name)
                or not isinstance(item.version, str) or not _VERSION.fullmatch(item.version)
                or not isinstance(item.sha256, str) or not _SHA256.fullmatch(item.sha256)):
            raise DependencyLockError("Dependency lock entry name, version or digest is invalid.")
        if (type(item.registry_id) is not str or item.registry_id != "NOASSERTION"
                or type(item.license_expression) is not str or item.license_expression != "NOASSERTION"
                or type(item.advisory_status) is not str or item.advisory_status != "unknown"):
            raise DependencyLockError("Unverified registry, license or advisory metadata is not accepted.")
        identity = (item.name.casefold(), item.version)
        if identity in seen:
            raise DependencyLockError("Dependency lock contains a duplicate package/version.")
        seen.add(identity)
    ordered = tuple(sorted(lock.dependencies, key=lambda item: (item.name.casefold(), item.version, item.sha256)))
    if ordered != lock.dependencies:
        raise DependencyLockError("Dependency lock entries must use canonical sorted order.")
    if not isinstance(lock.lock_sha256, str) or not _SHA256.fullmatch(lock.lock_sha256):
        raise DependencyLockError("Dependency lock digest is invalid.")
    if _lock_digest(lock.manifest_sha256, lock.dependencies) != lock.lock_sha256:
        raise DependencyLockError("Dependency lock digest does not match its contents.")


def parse_dependency_lock(raw: bytes | str) -> DependencyLock:
    if isinstance(raw, bytes):
        if len(raw) > MAX_LOCK_BYTES:
            raise DependencyLockError("Dependency lock exceeds the maximum encoded size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise DependencyLockError("Dependency lock must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise DependencyLockError("Dependency lock must be valid UTF-8.") from exc
        if len(encoded) > MAX_LOCK_BYTES:
            raise DependencyLockError("Dependency lock exceeds the maximum encoded size.")
        text = raw
    else:
        raise DependencyLockError("Dependency lock input must be UTF-8 bytes or text.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except DependencyLockError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise DependencyLockError("Dependency lock is not valid strict JSON.") from exc
    if not isinstance(value, dict) or set(value) != {"schema_version", "manifest_sha256", "dependencies", "lock_sha256"}:
        raise DependencyLockError("Dependency lock has missing or unsupported top-level fields.")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise DependencyLockError("Unsupported dependency lock schema version.")
    raw_dependencies = value["dependencies"]
    if not isinstance(raw_dependencies, list) or len(raw_dependencies) > MAX_LOCKED_DEPENDENCIES:
        raise DependencyLockError("Dependency lock list is invalid or too large.")
    entries = []
    for item in raw_dependencies:
        if not isinstance(item, dict) or set(item) != {
            "name", "version", "sha256", "registry_id", "license_expression", "advisory_status"
        }:
            raise DependencyLockError("Dependency lock entry has missing or unsupported fields.")
        entries.append(LockedDependency(**item))
    lock = DependencyLock(value["schema_version"], value["manifest_sha256"], tuple(entries), value["lock_sha256"])
    _validate_lock_object(lock)
    return lock


def verify_dependency_lock(lock: DependencyLock, manifest: ProjectManifest) -> bool:
    if not isinstance(manifest, ProjectManifest):
        raise DependencyLockError("Dependency lock verification requires an F0 manifest.")
    manifest = _manifest_from_payload(manifest)
    _validate_lock_object(lock)
    expected = create_dependency_lock(manifest)
    if lock != expected:
        raise DependencyLockError("Dependency lock does not match the current manifest.")
    return True


def verify_cached_artifacts(lock: DependencyLock, cache: Mapping[str, bytes]) -> tuple[CachedArtifact, ...]:
    """Verify in-memory content-addressed artifacts; no network or extraction occurs."""
    _validate_lock_object(lock)
    if not isinstance(cache, Mapping):
        raise DependencyLockError("Dependency cache must be a SHA-256 keyed mapping.")
    expected_hashes = {item.sha256 for item in lock.dependencies}
    if set(cache) != expected_hashes:
        raise DependencyLockError("Dependency cache is missing artifacts or contains unreferenced content.")
    total = 0
    sizes = {}
    for digest, content in cache.items():
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest) or not isinstance(content, bytes):
            raise DependencyLockError("Dependency cache entry has an invalid key or byte payload.")
        if len(content) > MAX_CACHED_ARTIFACT_BYTES:
            raise DependencyLockError("A cached dependency exceeds the per-artifact size limit.")
        total += len(content)
        if total > MAX_TOTAL_CACHE_BYTES:
            raise DependencyLockError("Cached dependencies exceed the aggregate size limit.")
        if sha256(content).hexdigest() != digest:
            raise DependencyLockError("Cached dependency content does not match its SHA-256 key.")
        sizes[digest] = len(content)
    return tuple(CachedArtifact(item.name, item.version, item.sha256, sizes[item.sha256]) for item in lock.dependencies)


def create_spdx_sbom(lock: DependencyLock, *, created_at: str) -> bytes:
    """Create a deterministic SPDX 2.3 JSON SBOM; unknown metadata stays NOASSERTION."""
    _validate_lock_object(lock)
    if not isinstance(created_at, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", created_at):
        raise DependencyLockError("SBOM creation time must be an RFC 3339 UTC timestamp ending in Z.")
    try:
        datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise DependencyLockError("SBOM creation time is not a valid UTC timestamp.") from exc
    packages = []
    relationships = []
    for index, item in enumerate(lock.dependencies, start=1):
        spdx_id = f"SPDXRef-Package-{index}"
        packages.append({
            "name": item.name,
            "SPDXID": spdx_id,
            "versionInfo": item.version,
            "downloadLocation": "NOASSERTION",
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": "NOASSERTION",
            "copyrightText": "NOASSERTION",
            "checksums": [{"algorithm": "SHA256", "checksumValue": item.sha256}],
        })
        relationships.append({
            "spdxElementId": "SPDXRef-DOCUMENT",
            "relationshipType": "DESCRIBES",
            "relatedSpdxElement": spdx_id,
        })
    document = {
        "spdxVersion": "SPDX-2.3",
        "dataLicense": "CC0-1.0",
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": f"YourAssistantAgent dependency inventory {lock.lock_sha256[:12]}",
        "documentNamespace": f"https://spdx.org/spdxdocs/yaa-{lock.lock_sha256}",
        "creationInfo": {
            "creators": ["Tool: YourAssistantAgent-F2"],
            "created": created_at,
        },
        "packages": packages,
        "relationships": relationships,
    }
    return _canonical_json(document)


def evaluate_dependency_release_gate(lock: DependencyLock) -> DependencyGateResult:
    """Fail closed while registry, license and vulnerability metadata are unknown."""
    _validate_lock_object(lock)
    blockers = []
    for item in lock.dependencies:
        blockers.extend((
            f"{item.name}: source registry is NOASSERTION",
            f"{item.name}: license is NOASSERTION",
            f"{item.name}: vulnerability/advisory status is unknown",
        ))
    return DependencyGateResult(not blockers, tuple(blockers), lock.lock_sha256)


__all__ = [
    "CachedArtifact",
    "DependencyGateResult",
    "DependencyLock",
    "DependencyLockError",
    "LockedDependency",
    "create_dependency_lock",
    "create_spdx_sbom",
    "evaluate_dependency_release_gate",
    "parse_dependency_lock",
    "serialize_dependency_lock",
    "verify_cached_artifacts",
    "verify_dependency_lock",
]
