"""Prepare, sign and anchor a catalog-v2 release from verified source evidence.

This module does not fetch metadata, publish to a remote service, download
package distributions, install dependencies, or execute package code. Signing
keys, root pins, the encrypted ledger and the independent anchor are injected.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
import json
from typing import Mapping, Sequence

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from .catalog_acquisition import (
    FetchedOSVAliases,
    FetchedOSVAdvisories,
    FetchedPyPIRelease,
    fetch_osv_advisory_evidence,
    fetch_osv_alias_resolution,
    fetch_pypi_release_evidence,
)
from .catalog_transport import CatalogHTTPTransport
from .catalog_anchor import (
    AnchoredCatalogV2,
    EncryptedCatalogSequenceLedger,
    MonotonicCatalogAnchor,
    accept_catalog_v2_with_anchor,
)
from .catalog_v2 import (
    MAX_CATALOG_V2_PACKAGES,
    CatalogV2Error,
    build_catalog_v2_payload,
    catalog_v2_package_from_acquisition,
    sign_catalog_v2,
)
from .trust_bundle import AnchoredTrustBundle, verify_signed_catalog_v2_with_trust_bundle
from .trusted_catalog import normalize_package_name


@dataclass(frozen=True)
class PreparedCatalogV2Release:
    """Signed catalog bytes plus the current independent-anchor receipt."""

    catalog_id: str
    sequence: int
    signer_key_id: str
    catalog_sha256: str
    payload_sha256: str
    source_evidence_sha256: str
    package_count: int
    artifact_count: int
    source_fetch_count: int
    trust_bundle_id: str
    trust_bundle_sequence: int
    trust_bundle_sha256: str
    signed_catalog: bytes
    anchored_catalog: AnchoredCatalogV2


def _source_evidence_digest(records: Sequence[Mapping[str, object]]) -> tuple[str, int]:
    unique: dict[str, dict] = {}
    for record in records:
        if not isinstance(record, Mapping):
            raise CatalogV2Error("Catalog publisher received an invalid source-provenance record.")
        try:
            canonical = json.dumps(
                dict(record), sort_keys=True, ensure_ascii=True, separators=(",", ":")
            )
        except (TypeError, ValueError, RecursionError) as exc:
            raise CatalogV2Error("Catalog source-provenance record is not canonical JSON data.") from exc
        unique[canonical] = dict(record)
    ordered = [unique[key] for key in sorted(unique)]
    try:
        encoded = json.dumps(
            ordered, sort_keys=True, ensure_ascii=True, separators=(",", ":")
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise CatalogV2Error("Catalog source-provenance records are not canonical JSON data.") from exc
    return sha256(encoded).hexdigest(), len(ordered)


def prepare_catalog_v2_release(
    *,
    catalog_id: str,
    sequence: int,
    issued_at: str,
    expires_at: str,
    fetched_pypi_releases: Sequence[FetchedPyPIRelease],
    fetched_osv_advisories: FetchedOSVAdvisories,
    fetched_osv_aliases: FetchedOSVAliases,
    signer_key_id: str,
    signer_private_key: Ed25519PrivateKey,
    trust_bundle: AnchoredTrustBundle,
    minimum_sequence: int,
    root_trust_store: Mapping[str, bytes],
    ledger: EncryptedCatalogSequenceLedger,
    anchor: MonotonicCatalogAnchor,
    now: datetime | None = None,
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
) -> PreparedCatalogV2Release:
    """Build, sign, verify and anchor one catalog from completed source acquisitions.

    The function accepts only typed acquisition results; source retrieval is a
    separate bounded stage. The signer private key is caller-supplied and is
    never persisted or returned. A release is returned only after the current
    trust bundle/root pin and the independent catalog anchor both accept it.
    """
    if (not isinstance(fetched_pypi_releases, (list, tuple))
            or not 1 <= len(fetched_pypi_releases) <= MAX_CATALOG_V2_PACKAGES
            or any(not isinstance(item, FetchedPyPIRelease) for item in fetched_pypi_releases)):
        raise CatalogV2Error("Catalog publisher requires a bounded list of completed PyPI release acquisitions.")
    if not isinstance(fetched_osv_advisories, FetchedOSVAdvisories):
        raise CatalogV2Error("Catalog publisher requires completed OSV advisory acquisition evidence.")
    if not isinstance(fetched_osv_aliases, FetchedOSVAliases):
        raise CatalogV2Error("Catalog publisher requires completed OSV alias-detail acquisition evidence.")
    if not isinstance(signer_private_key, Ed25519PrivateKey):
        raise CatalogV2Error("Catalog publisher requires an injected Ed25519 signer key.")
    if type(minimum_sequence) is not int or minimum_sequence < 0:
        raise CatalogV2Error("Catalog publisher anti-rollback floor is invalid.")
    if type(sequence) is not int or sequence < max(1, minimum_sequence):
        raise CatalogV2Error("Catalog sequence is below the publisher anti-rollback floor.")

    expected_pairs: list[tuple[str, str]] = []
    for fetched in fetched_pypi_releases:
        release = fetched.release
        try:
            pair = (normalize_package_name(release.name), release.version)
        except (AttributeError, ValueError) as exc:
            raise CatalogV2Error("PyPI acquisition contains an invalid package identity.") from exc
        expected_pairs.append(pair)
    if len(set(expected_pairs)) != len(expected_pairs):
        raise CatalogV2Error("Catalog publisher received duplicate PyPI package releases.")

    actual_pairs: list[tuple[str, str]] = []
    for advisory in fetched_osv_advisories.advisories:
        try:
            actual_pairs.append((normalize_package_name(advisory.name), advisory.version))
        except (AttributeError, ValueError) as exc:
            raise CatalogV2Error("OSV acquisition contains an invalid package identity.") from exc
    if len(set(actual_pairs)) != len(actual_pairs) or set(actual_pairs) != set(expected_pairs):
        raise CatalogV2Error("OSV acquisition must exactly cover every catalog package release once.")

    package_records = [
        catalog_v2_package_from_acquisition(
            fetched, fetched_osv_advisories, fetched_osv_aliases
        )
        for fetched in fetched_pypi_releases
    ]
    payload = build_catalog_v2_payload(
        catalog_id, sequence, issued_at, expires_at, package_records
    )
    signed_catalog = sign_catalog_v2(payload, signer_key_id, signer_private_key)
    trust_bound = verify_signed_catalog_v2_with_trust_bundle(
        signed_catalog,
        trust_bundle,
        anchor=anchor,
        root_trust_store=root_trust_store,
        minimum_sequence=minimum_sequence,
        now=now,
        revoked_root_key_ids=revoked_root_key_ids,
    )
    signed_source_records = [
        evidence
        for package in package_records
        for evidence in package["source_evidence"]
    ]
    source_digest, source_count = _source_evidence_digest(signed_source_records)
    artifact_count = sum(len(package["artifacts"]) for package in package_records)
    bundle = trust_bound.trust_bundle.bundle
    catalog = trust_bound.catalog
    catalog_sha256 = sha256(signed_catalog).hexdigest()

    # Anchor acceptance is deliberately the last fallible publication step.
    anchored = accept_catalog_v2_with_anchor(
        trust_bound,
        ledger=ledger,
        anchor=anchor,
        root_trust_store=root_trust_store,
        revoked_root_key_ids=revoked_root_key_ids,
    )
    return PreparedCatalogV2Release(
        catalog_id=catalog.catalog_id,
        sequence=catalog.sequence,
        signer_key_id=catalog.key_id,
        catalog_sha256=catalog_sha256,
        payload_sha256=catalog.payload_sha256,
        source_evidence_sha256=source_digest,
        package_count=len(catalog.packages),
        artifact_count=artifact_count,
        source_fetch_count=source_count,
        trust_bundle_id=bundle.bundle_id,
        trust_bundle_sequence=bundle.sequence,
        trust_bundle_sha256=bundle.bundle_sha256,
        signed_catalog=signed_catalog,
        anchored_catalog=anchored,
    )




def acquire_and_prepare_catalog_v2_release(
    *,
    packages: Sequence[tuple[str, str]],
    transport: CatalogHTTPTransport,
    catalog_id: str,
    sequence: int,
    issued_at: str,
    expires_at: str,
    signer_key_id: str,
    signer_private_key: Ed25519PrivateKey,
    trust_bundle: AnchoredTrustBundle,
    minimum_sequence: int,
    root_trust_store: Mapping[str, bytes],
    ledger: EncryptedCatalogSequenceLedger,
    anchor: MonotonicCatalogAnchor,
    now: datetime | None = None,
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
) -> PreparedCatalogV2Release:
    """Acquire current PyPI/OSV metadata and prepare one anchored catalog release.

    This is the bounded source-refresh orchestration entry point. It performs
    metadata-only HTTPS requests through the injected allowlisted transport;
    it never downloads distributions, installs dependencies, executes code,
    uploads the signed catalog, or persists signing keys.
    """
    if not isinstance(transport, CatalogHTTPTransport):
        raise CatalogV2Error("Catalog refresh requires the bounded HTTPS source transport.")
    if (not isinstance(packages, (list, tuple))
            or not 1 <= len(packages) <= MAX_CATALOG_V2_PACKAGES):
        raise CatalogV2Error("Catalog refresh requires a bounded package/version list.")

    normalized: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for pair in packages:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise CatalogV2Error("Catalog refresh package identity is invalid.")
        try:
            name = normalize_package_name(pair[0])
            version = pair[1]
            # Reuse the transport's strict immutable-version validation without
            # issuing a request; the returned URL is intentionally discarded.
            transport.pypi_release_url(name, version)
        except (TypeError, ValueError) as exc:
            raise CatalogV2Error("Catalog refresh package name or exact version is invalid.") from exc
        identity = (name, version)
        if identity in seen:
            raise CatalogV2Error("Catalog refresh contains duplicate normalized package/version identities.")
        seen.add(identity)
        normalized.append(identity)

    fetched_pypi = tuple(
        fetch_pypi_release_evidence(transport, name, version)
        for name, version in normalized
    )
    fetched_osv = fetch_osv_advisory_evidence(transport, normalized)
    advisory_ids = sorted({
        identifier
        for advisory in fetched_osv.advisories
        for identifier in advisory.vulnerability_ids
    })
    fetched_aliases = fetch_osv_alias_resolution(transport, advisory_ids)
    return prepare_catalog_v2_release(
        catalog_id=catalog_id,
        sequence=sequence,
        issued_at=issued_at,
        expires_at=expires_at,
        fetched_pypi_releases=fetched_pypi,
        fetched_osv_advisories=fetched_osv,
        fetched_osv_aliases=fetched_aliases,
        signer_key_id=signer_key_id,
        signer_private_key=signer_private_key,
        trust_bundle=trust_bundle,
        minimum_sequence=minimum_sequence,
        root_trust_store=root_trust_store,
        ledger=ledger,
        anchor=anchor,
        now=now,
        revoked_root_key_ids=revoked_root_key_ids,
    )


__all__ = [
    "PreparedCatalogV2Release",
    "acquire_and_prepare_catalog_v2_release",
    "prepare_catalog_v2_release",
]
