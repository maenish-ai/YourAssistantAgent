"""F2 deterministic dependency locks, content-cache verification and SPDX output.

This module intentionally does not fetch, install, unpack or execute packages.
Registry, license and advisory metadata remain NOASSERTION unless a verified
catalog is supplied; the release gate additionally requires an explicit SPDX
license policy.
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
from .catalog_v2 import (
    CatalogV2Error,
    VerifiedCatalogV2,
    catalog_v2_metadata_for_lock,
    evaluate_dependency_catalog_v2,
    _timestamp as _catalog_timestamp,
)
from .catalog_anchor import (
    AnchoredCatalogV2, CatalogAnchorError, CatalogAnchorState, MonotonicCatalogAnchor,
    _require_anchored,
)
from .trust_bundle import TrustBundleError, _require_current_trust_bundle
from .trusted_catalog import (
    LicensePolicy,
    TrustedCatalogError,
    VerifiedCatalog,
    catalog_metadata_for_lock,
    evaluate_dependency_catalog,
    normalize_package_name,
)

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


def create_spdx_sbom(
    lock: DependencyLock,
    *,
    created_at: str,
    catalog: VerifiedCatalog | VerifiedCatalogV2 | AnchoredCatalogV2 | None = None,
) -> bytes:
    """Create an SPDX 2.3 SBOM, optionally enriching it from a verified catalog.

    Catalog data is included only when its signature is verified and every
    package identity and SHA-256 digest matches this dependency lock. Advisory
    findings are preserved in sourceInfo; they are never hidden by SBOM output.
    """
    _validate_lock_object(lock)
    catalog_metadata = {}
    if isinstance(catalog, AnchoredCatalogV2):
        try:
            catalog = _require_anchored(catalog).catalog
        except CatalogAnchorError as exc:
            raise DependencyLockError("Catalog v2 has no valid independent anchor receipt.") from exc
    if isinstance(catalog, VerifiedCatalogV2):
        try:
            catalog_metadata = catalog_v2_metadata_for_lock(lock, catalog)
        except CatalogV2Error as exc:
            raise DependencyLockError("Signed catalog v2 metadata does not match the dependency lock.") from exc
    elif catalog is not None:
        try:
            catalog_metadata = catalog_metadata_for_lock(lock, catalog)
        except TrustedCatalogError as exc:
            raise DependencyLockError("Signed catalog metadata does not match the dependency lock.") from exc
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
        metadata = catalog_metadata.get((normalize_package_name(item.name), item.version))
        if isinstance(catalog, VerifiedCatalogV2) and metadata is not None:
            release, artifact = metadata
            download_location = artifact.url
            declared_license = artifact.license_expression
        else:
            release, artifact = None, None
            download_location = metadata.source_url if metadata else "NOASSERTION"
            declared_license = metadata.license_expression if metadata else "NOASSERTION"
        package = {
            "name": item.name,
            "SPDXID": spdx_id,
            "versionInfo": item.version,
            "downloadLocation": download_location,
            "filesAnalyzed": False,
            "licenseConcluded": "NOASSERTION",
            "licenseDeclared": declared_license,
            "copyrightText": "NOASSERTION",
            "checksums": [{"algorithm": "SHA256", "checksumValue": item.sha256}],
        }
        if release is not None and artifact is not None:
            advisory_ids = ", ".join(sorted(set(release.pypi_advisory_ids) | set(release.osv_advisory_ids))) or "none"
            package["sourceInfo"] = (
                f"Signed catalog v2 {catalog.catalog_id} sequence {catalog.sequence}; "
                f"registry pypi.org; artifact {artifact.filename}; "
                f"Core Metadata SHA-256 {artifact.core_metadata_sha256}; "
                f"advisory status {release.advisory_status}; "
                f"checked at {release.advisory_checked_at}; advisory IDs: {advisory_ids}"
            )
        elif metadata is not None:
            advisory_ids = ", ".join(metadata.advisory_ids) if metadata.advisory_ids else "none"
            package["sourceInfo"] = (
                f"Signed catalog {catalog.catalog_id} sequence {catalog.sequence}; "
                f"registry {metadata.registry_id}; advisory status {metadata.advisory_status}; "
                f"checked at {metadata.advisory_checked_at}; advisory IDs: {advisory_ids}"
            )
        packages.append(package)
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


def evaluate_dependency_release_gate(
    lock: DependencyLock,
    *,
    catalog: VerifiedCatalog | VerifiedCatalogV2 | AnchoredCatalogV2 | None = None,
    license_policy: LicensePolicy | None = None,
    anchor: MonotonicCatalogAnchor | None = None,
    root_trust_store: Mapping[str, bytes] | None = None,
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
    now: datetime | None = None,
) -> DependencyGateResult:
    """Authorize only a current catalog bound to the current anchored trust bundle.

    V1 and raw v2 objects remain usable for metadata/SBOM inspection, but cannot
    authorize dependency release through this gate. The current independent
    anchor is re-read for both the trust bundle and catalog to reject stale
    in-memory receipts after a signer revocation or catalog advancement.
    """
    _validate_lock_object(lock)
    if isinstance(catalog, VerifiedCatalogV2):
        return DependencyGateResult(
            False,
            ("Signed catalog v2 has no independent monotonic anchor-accepted receipt.",),
            lock.lock_sha256,
        )
    if isinstance(catalog, AnchoredCatalogV2):
        try:
            anchored = _require_anchored(catalog)
            if anchored.trust_bundle is None:
                raise TrustBundleError(
                    "An anchor-accepted trust bundle is required for dependency release authorization."
                )
            if anchor is None or not callable(getattr(anchor, "read", None)):
                raise CatalogAnchorError(
                    "The current independent monotonic anchor is required for release authorization."
                )
            trust_bundle = _require_current_trust_bundle(
                anchored.trust_bundle, anchor, root_trust_store, revoked_root_key_ids
            )
            current = now or datetime.now(timezone.utc)
            if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
                raise TrustBundleError("Dependency release verification time must be timezone-aware.")
            current = current.astimezone(timezone.utc)
            bundle = trust_bundle.bundle
            bundle_issued = _catalog_timestamp(bundle.issued_at, "trust bundle issued_at")
            bundle_expires = _catalog_timestamp(bundle.expires_at, "trust bundle expires_at")
            if current < bundle_issued or current >= bundle_expires:
                raise TrustBundleError("The current anchor-accepted trust bundle is expired or not yet valid.")
            try:
                current_catalog_state = anchor.read(anchored.catalog.catalog_id)
            except Exception as exc:
                raise CatalogAnchorError("The current independent monotonic anchor is unavailable.") from exc
            if type(current_catalog_state) is not CatalogAnchorState or current_catalog_state != anchored.receipt:
                raise CatalogAnchorError("Catalog receipt is stale or does not match the current independent anchor.")
            signer = next((item for item in bundle.signers if item.key_id == anchored.catalog.key_id), None)
            if signer is None or signer.key_id in bundle.revoked_key_ids:
                raise TrustBundleError("Catalog signer is absent or revoked in the current trust bundle.")
            if anchored.catalog.catalog_id not in signer.catalog_ids:
                raise TrustBundleError("Catalog signer is not authorized for this catalog identity.")
            catalog_issued = _catalog_timestamp(anchored.catalog.issued_at, "catalog issued_at")
            catalog_expires = _catalog_timestamp(anchored.catalog.expires_at, "catalog expires_at")
            signer_not_before = _catalog_timestamp(signer.not_before, "signer not_before")
            signer_not_after = _catalog_timestamp(signer.not_after, "signer not_after")
            if (current < catalog_issued or current >= catalog_expires
                    or catalog_issued < signer_not_before or catalog_issued > signer_not_after
                    or catalog_expires > signer_not_after or catalog_expires > bundle_expires):
                raise TrustBundleError("Catalog or signer validity window is no longer acceptable.")
            result = evaluate_dependency_catalog_v2(lock, anchored.catalog, license_policy=license_policy)
        except (CatalogV2Error, CatalogAnchorError, TrustBundleError) as exc:
            return DependencyGateResult(False, (str(exc),), lock.lock_sha256)
        return DependencyGateResult(result.allowed, result.blockers, lock.lock_sha256)
    if isinstance(catalog, VerifiedCatalog):
        return DependencyGateResult(
            False,
            ("Legacy signed catalog v1 is metadata-compatible but cannot authorize dependency release; an anchor-accepted v2 catalog is required.",),
            lock.lock_sha256,
        )
    if catalog is not None:
        return DependencyGateResult(False, ("Catalog must be verified by this module and independently anchor-accepted.",), lock.lock_sha256)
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
