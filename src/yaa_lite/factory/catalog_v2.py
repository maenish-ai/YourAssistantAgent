"""Artifact-specific, provenance-bound F2.1 signed catalog schema v2.

This module verifies signed metadata only. It never downloads distributions,
installs dependencies, unpacks archives, or executes package/generated code.
Production signing-key custody and an independent monotonic anti-rollback
anchor are deliberately injected boundaries, not local-file defaults.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
from typing import Mapping, Sequence
from urllib.parse import unquote, urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .catalog_acquisition import FetchedOSVAliases, FetchedOSVAdvisories, FetchedPyPIRelease
from .catalog_aliases import reconcile_osv_alias_evidence
from .trusted_catalog import (
    LicensePolicy,
    TrustedCatalogError,
    _license_expression_identifiers,
    normalize_package_name,
    normalize_spdx_expression,
)

MAX_CATALOG_V2_BYTES = 4 * 1024 * 1024
MAX_CATALOG_V2_PACKAGES = 4096
MAX_CATALOG_V2_ARTIFACTS = 512
MAX_CATALOG_V2_SOURCE_RECORDS = 4096
MAX_CATALOG_V2_VALIDITY = timedelta(days=30)
MAX_CATALOG_V2_SOURCE_AGE = timedelta(days=7)
_CLOCK_SKEW = timedelta(minutes=5)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_KEY_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_CATALOG_ID = re.compile(r"^[a-z][a-z0-9._-]{0,63}$")
_VERSION = re.compile(
    r"^(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
    r"(?:\+[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?$"
)
_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,254}$")
_ADVISORY_ID = re.compile(
    r"^(?:CVE-\d{4}-\d{4,}|GHSA-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}|PYSEC-\d{4}-\d+)$"
)
_VERIFIED_MARKER = object()


class CatalogV2Error(ValueError):
    """A v2 catalog is malformed, untrusted, stale, or inconsistent."""


@dataclass(frozen=True)
class CatalogV2SourceEvidence:
    source: str
    url: str
    fetched_at: str
    response_sha256: str
    server_date: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    request_sha256: str | None = None
    request_packages: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class CatalogV2Artifact:
    filename: str
    packagetype: str
    python_version: str
    requires_python: str | None
    yanked: bool
    url: str
    sha256: str
    core_metadata_sha256: str
    metadata_version: str
    license_expression: str
    metadata_response_sha256: str


@dataclass(frozen=True)
class CatalogV2OSVDetail:
    identifier: str
    aliases: tuple[str, ...]
    response_sha256: str


@dataclass(frozen=True)
class CatalogV2Package:
    name: str
    version: str
    source_url: str
    pypi_response_sha256: str
    pypi_advisory_ids: tuple[str, ...]
    osv_advisory_ids: tuple[str, ...]
    osv_details: tuple[CatalogV2OSVDetail, ...]
    pypi_complete: bool
    osv_complete: bool
    osv_details_complete: bool
    advisory_status: str
    advisory_checked_at: str
    osv_query_response_sha256s: tuple[str, ...]
    artifacts: tuple[CatalogV2Artifact, ...]
    source_evidence: tuple[CatalogV2SourceEvidence, ...]

    @property
    def normalized_name(self) -> str:
        return normalize_package_name(self.name)


@dataclass(frozen=True)
class VerifiedCatalogV2:
    catalog_id: str
    sequence: int
    issued_at: str
    expires_at: str
    key_id: str
    packages: tuple[CatalogV2Package, ...]
    payload_sha256: str
    _verification_marker: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class CatalogV2GateResult:
    allowed: bool
    blockers: tuple[str, ...]
    catalog_id: str
    sequence: int
    payload_sha256: str
    key_id: str
    license_policy_id: str | None = None


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CatalogV2Error("Catalog v2 JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise CatalogV2Error("Catalog v2 JSON contains a non-standard numeric constant.")


def _parse_json(raw: bytes | str) -> dict:
    if isinstance(raw, bytes):
        if len(raw) > MAX_CATALOG_V2_BYTES:
            raise CatalogV2Error("Catalog v2 exceeds the maximum size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise CatalogV2Error("Catalog v2 must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise CatalogV2Error("Catalog v2 must be valid UTF-8.") from exc
        if len(encoded) > MAX_CATALOG_V2_BYTES:
            raise CatalogV2Error("Catalog v2 exceeds the maximum size.")
        text = raw
    else:
        raise CatalogV2Error("Catalog v2 input must be UTF-8 bytes or text.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except CatalogV2Error:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise CatalogV2Error("Catalog v2 is not valid strict JSON.") from exc
    if not isinstance(value, dict):
        raise CatalogV2Error("Catalog v2 envelope must be a JSON object.")
    return value


def _timestamp(value: object, field_name: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise CatalogV2Error(f"Catalog v2 {field_name} must be an RFC 3339 UTC timestamp ending in Z.")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise CatalogV2Error(f"Catalog v2 {field_name} is not a valid UTC timestamp.") from exc


def _digest(value: object, label: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise CatalogV2Error(f"{label} must be a lowercase SHA-256 digest.")
    return value


def _safe_optional_header(value: object, label: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > 512 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise CatalogV2Error(f"Catalog source {label} is invalid.")
    return value


def _validate_file_url(value: object, filename: str) -> str:
    if not isinstance(value, str) or len(value) > 2048 or any(ord(c) <= 32 or ord(c) == 127 for c in value):
        raise CatalogV2Error("PyPI artifact URL is invalid.")
    try:
        parsed = urlsplit(value)
        decoded = unquote(parsed.path)
        invalid = (
            parsed.scheme != "https" or parsed.netloc != "files.pythonhosted.org"
            or parsed.hostname != "files.pythonhosted.org" or parsed.username is not None
            or parsed.password is not None or parsed.port is not None or parsed.query or parsed.fragment
            or not decoded.startswith("/packages/") or not decoded.endswith("/" + filename)
            or "\\" in decoded or "%" in parsed.path
            or any(part in {".", ".."} for part in decoded.split("/"))
        )
    except ValueError:
        invalid = True
    if invalid:
        raise CatalogV2Error("PyPI artifact URL is outside the exact HTTPS files.pythonhosted.org allowlist.")
    return value


def _source_url(name: str, version: str, value: object) -> str:
    normalized = normalize_package_name(name)
    expected = f"/project/{normalized}/{version}/"
    if not isinstance(value, str) or len(value) > 512:
        raise CatalogV2Error("PyPI project source URL is invalid.")
    try:
        parsed = urlsplit(value)
        invalid = (
            parsed.scheme != "https" or parsed.netloc != "pypi.org" or parsed.hostname != "pypi.org"
            or parsed.username is not None or parsed.password is not None or parsed.port is not None
            or parsed.query or parsed.fragment or parsed.path != expected
        )
    except ValueError:
        invalid = True
    if invalid:
        raise CatalogV2Error("PyPI project URL must be the canonical HTTPS project URL.")
    return value


def _validate_source_record(value: object, issued: datetime, now: datetime) -> CatalogV2SourceEvidence:
    required = {
        "source", "url", "fetched_at", "response_sha256", "server_date", "etag", "last_modified",
        "request_sha256", "request_packages",
    }
    if not isinstance(value, dict) or set(value) != required:
        raise CatalogV2Error("Catalog source evidence has missing or unsupported fields.")
    source = value["source"]
    url = value["url"]
    try:
        if source == "pypi-release-json":
            parts = urlsplit(url) if isinstance(url, str) else None
            allowed = bool(parts and parts.scheme == "https" and parts.netloc == "pypi.org" and re.fullmatch(r"/pypi/[a-z0-9-]+/[A-Za-z0-9.!+_-]+/json", parts.path) and not parts.query and not parts.fragment)
        elif source == "pypi-core-metadata":
            parts = urlsplit(url) if isinstance(url, str) else None
            allowed = bool(parts and parts.scheme == "https" and parts.netloc == "files.pythonhosted.org" and parts.path.startswith("/packages/") and parts.path.endswith(".metadata") and not parts.query and not parts.fragment and "%" not in parts.path)
        elif source == "osv-querybatch":
            allowed = url == "https://api.osv.dev/v1/querybatch"
        elif source == "osv-vulnerability-detail":
            parts = urlsplit(url) if isinstance(url, str) else None
            identifier = parts.path.removeprefix("/v1/vulns/") if parts else ""
            allowed = bool(parts and parts.scheme == "https" and parts.netloc == "api.osv.dev" and parts.path == f"/v1/vulns/{identifier}" and _ADVISORY_ID.fullmatch(identifier) and not parts.query and not parts.fragment)
        else:
            allowed = False
    except ValueError:
        allowed = False
    if not allowed:
        raise CatalogV2Error("Catalog source evidence URL is outside its exact allowlist.")
    request_digest = value["request_sha256"]
    raw_scope = value["request_packages"]
    if source == "osv-querybatch":
        _digest(request_digest, "OSV query request SHA-256")
        if not isinstance(raw_scope, list) or not 1 <= len(raw_scope) <= 128:
            raise CatalogV2Error("OSV query request package scope is invalid.")
        scope = []
        for identity in raw_scope:
            if not isinstance(identity, list) or len(identity) != 2:
                raise CatalogV2Error("OSV query request package identity is invalid.")
            try:
                normalized = normalize_package_name(identity[0])
            except TrustedCatalogError as exc:
                raise CatalogV2Error("OSV query request package name is invalid.") from exc
            if normalized != identity[0] or not isinstance(identity[1], str) or not _VERSION.fullmatch(identity[1]):
                raise CatalogV2Error("OSV query request package identity is not canonical.")
            scope.append((normalized, identity[1]))
        if scope != sorted(set(scope)):
            raise CatalogV2Error("OSV query request package scope must be unique and sorted.")
    else:
        if request_digest is not None or raw_scope != []:
            raise CatalogV2Error("Unexpected request-body provenance for a metadata GET source.")
        scope = []
    fetched = _timestamp(value["fetched_at"], "source fetched_at")
    if fetched > issued + _CLOCK_SKEW or fetched > now + _CLOCK_SKEW or now - fetched > MAX_CATALOG_V2_SOURCE_AGE:
        raise CatalogV2Error("Catalog source evidence is future-dated or stale.")
    return CatalogV2SourceEvidence(
        source=source,
        url=url,
        fetched_at=value["fetched_at"],
        response_sha256=_digest(value["response_sha256"], "Source response SHA-256"),
        server_date=_safe_optional_header(value["server_date"], "server Date"),
        etag=_safe_optional_header(value["etag"], "ETag"),
        last_modified=_safe_optional_header(value["last_modified"], "Last-Modified"),
        request_sha256=request_digest,
        request_packages=tuple(scope),
    )


def _validate_artifact(value: object, name: str, version: str) -> CatalogV2Artifact:
    required = {
        "filename", "packagetype", "python_version", "requires_python", "yanked", "url", "sha256",
        "core_metadata_sha256", "metadata_version", "license_expression", "metadata_response_sha256",
    }
    if not isinstance(value, dict) or set(value) != required:
        raise CatalogV2Error("Catalog v2 artifact has missing or unsupported fields.")
    filename = value["filename"]
    if not isinstance(filename, str) or not _FILENAME.fullmatch(filename):
        raise CatalogV2Error("Catalog v2 artifact filename is invalid.")
    packagetype = value["packagetype"]
    if not isinstance(packagetype, str) or packagetype not in {"bdist_wheel", "sdist"}:
        raise CatalogV2Error("Catalog v2 artifact type is unsupported.")
    python_version = value["python_version"]
    if not isinstance(python_version, str) or not python_version or len(python_version) > 64:
        raise CatalogV2Error("Catalog v2 Python compatibility tag is invalid.")
    requires_python = value["requires_python"]
    if requires_python is not None and (not isinstance(requires_python, str) or not requires_python or len(requires_python) > 256):
        raise CatalogV2Error("Catalog v2 Requires-Python value is invalid.")
    if type(value["yanked"]) is not bool:
        raise CatalogV2Error("Catalog v2 yanked flag must be boolean.")
    url = _validate_file_url(value["url"], filename)
    file_digest = _digest(value["sha256"], "Artifact SHA-256")
    metadata_digest = _digest(value["core_metadata_sha256"], "Core Metadata SHA-256")
    metadata_response_digest = _digest(value["metadata_response_sha256"], "Core Metadata response SHA-256")
    if metadata_digest != metadata_response_digest:
        raise CatalogV2Error("Core Metadata sidecar response digest does not match its advertised digest.")
    if not isinstance(value["metadata_version"], str) or value["metadata_version"] not in {"2.4", "2.5", "2.6"}:
        raise CatalogV2Error("Catalog v2 Core Metadata version is unsupported.")
    try:
        license_expression = normalize_spdx_expression(value["license_expression"])
    except TrustedCatalogError as exc:
        raise CatalogV2Error("Catalog v2 artifact License-Expression is invalid or unsupported.") from exc
    return CatalogV2Artifact(
        filename=filename, packagetype=packagetype, python_version=python_version,
        requires_python=requires_python, yanked=value["yanked"], url=url, sha256=file_digest,
        core_metadata_sha256=metadata_digest, metadata_version=value["metadata_version"],
        license_expression=license_expression, metadata_response_sha256=metadata_response_digest,
    )


def _validate_package(value: object, issued: datetime, now: datetime) -> CatalogV2Package:
    required = {
        "name", "version", "source_url", "pypi_response_sha256", "pypi_advisory_ids", "osv_advisory_ids",
        "osv_details", "pypi_complete", "osv_complete", "osv_details_complete", "advisory_status",
        "advisory_checked_at", "osv_query_response_sha256s", "artifacts", "source_evidence",
    }
    if not isinstance(value, dict) or set(value) != required:
        raise CatalogV2Error("Catalog v2 package release has missing or unsupported fields.")
    name = value["name"]
    try:
        normalized_name = normalize_package_name(name)
    except TrustedCatalogError as exc:
        raise CatalogV2Error("Catalog v2 package name is invalid.") from exc
    version = value["version"]
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise CatalogV2Error("Catalog v2 package version must be exact and immutable.")
    source_url = _source_url(normalized_name, version, value["source_url"])
    pypi_digest = _digest(value["pypi_response_sha256"], "PyPI release response SHA-256")

    def ids(field_name: str) -> tuple[str, ...]:
        raw = value[field_name]
        if not isinstance(raw, list) or len(raw) > 4096 or any(not isinstance(item, str) or not _ADVISORY_ID.fullmatch(item) for item in raw):
            raise CatalogV2Error(f"Catalog v2 {field_name} is invalid.")
        if raw != sorted(set(raw)):
            raise CatalogV2Error(f"Catalog v2 {field_name} must be unique and sorted.")
        return tuple(raw)

    pypi_ids = ids("pypi_advisory_ids")
    osv_ids = ids("osv_advisory_ids")
    flags = (value["pypi_complete"], value["osv_complete"], value["osv_details_complete"])
    if any(type(flag) is not bool for flag in flags):
        raise CatalogV2Error("Catalog v2 advisory completeness flags must be boolean.")
    details_raw = value["osv_details"]
    if not isinstance(details_raw, list) or len(details_raw) > 4096:
        raise CatalogV2Error("Catalog v2 OSV detail list is invalid.")
    details = []
    for item in details_raw:
        if not isinstance(item, dict) or set(item) != {"id", "aliases", "response_sha256"}:
            raise CatalogV2Error("Catalog v2 OSV detail record is invalid.")
        identifier = item["id"]
        aliases = item["aliases"]
        if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier) or identifier not in osv_ids:
            raise CatalogV2Error("Catalog v2 OSV detail ID does not belong to the package query results.")
        if not isinstance(aliases, list) or len(aliases) > 64 or any(not isinstance(alias, str) or not _ADVISORY_ID.fullmatch(alias) for alias in aliases) or aliases != sorted(set(aliases)):
            raise CatalogV2Error("Catalog v2 OSV aliases are invalid, duplicated or unsorted.")
        details.append(CatalogV2OSVDetail(identifier, tuple(aliases), _digest(item["response_sha256"], "OSV detail response SHA-256")))
    if [item.identifier for item in details] != sorted(set(item.identifier for item in details)):
        raise CatalogV2Error("Catalog v2 OSV detail IDs must be unique and sorted.")
    if value["osv_details_complete"] and {item.identifier for item in details} != set(osv_ids):
        raise CatalogV2Error("Catalog v2 claims complete OSV details but does not include every detail record.")

    query_hashes = value["osv_query_response_sha256s"]
    if not isinstance(query_hashes, list) or not 1 <= len(query_hashes) <= 32:
        raise CatalogV2Error("Catalog v2 OSV query response hashes are invalid.")
    query_hashes = tuple(_digest(item, "OSV query response SHA-256") for item in query_hashes)
    if len(query_hashes) != len(set(query_hashes)):
        raise CatalogV2Error("Catalog v2 OSV query response hashes contain duplicates.")

    artifacts_raw = value["artifacts"]
    if not isinstance(artifacts_raw, list) or not 1 <= len(artifacts_raw) <= MAX_CATALOG_V2_ARTIFACTS:
        raise CatalogV2Error("Catalog v2 artifact list is invalid or too large.")
    artifacts = tuple(_validate_artifact(item, normalized_name, version) for item in artifacts_raw)
    filenames = [item.filename for item in artifacts]
    digests = [item.sha256 for item in artifacts]
    if filenames != sorted(set(filenames)) or len(digests) != len(set(digests)):
        raise CatalogV2Error("Catalog v2 artifacts must have unique, sorted filenames and unique digests.")

    evidence_raw = value["source_evidence"]
    if not isinstance(evidence_raw, list) or not 2 <= len(evidence_raw) <= MAX_CATALOG_V2_SOURCE_RECORDS:
        raise CatalogV2Error("Catalog v2 source evidence is invalid or incomplete.")
    evidence = tuple(_validate_source_record(item, issued, now) for item in evidence_raw)
    evidence_keys = [
        (item.source, item.url, item.fetched_at, item.response_sha256, item.request_sha256, item.request_packages)
        for item in evidence
    ]
    if evidence_keys != sorted(set(evidence_keys)):
        raise CatalogV2Error("Catalog v2 source evidence must be unique and canonically sorted.")
    by_source = {}
    for item in evidence:
        by_source.setdefault(item.source, []).append(item)
    release_records = by_source.get("pypi-release-json", [])
    if len(release_records) != 1 or release_records[0].url != f"https://pypi.org/pypi/{normalized_name}/{version}/json" or release_records[0].response_sha256 != pypi_digest:
        raise CatalogV2Error("Catalog v2 PyPI release response provenance is missing, unrelated or ambiguous.")
    metadata_records = by_source.get("pypi-core-metadata", [])
    expected_metadata_urls = {artifact.url + ".metadata" for artifact in artifacts}
    if len(metadata_records) != len(artifacts) or {item.url for item in metadata_records} != expected_metadata_urls:
        raise CatalogV2Error("Catalog v2 Core Metadata source records do not exactly match its artifacts.")
    for artifact in artifacts:
        matches = [item for item in metadata_records if item.url == artifact.url + ".metadata" and item.response_sha256 == artifact.metadata_response_sha256]
        if len(matches) != 1:
            raise CatalogV2Error("Catalog v2 artifact Core Metadata provenance is missing or ambiguous.")
    query_records = by_source.get("osv-querybatch", [])
    package_identity = (normalized_name, version)
    scoped_query_records = [item for item in query_records if package_identity in item.request_packages]
    scoped_hashes = [item.response_sha256 for item in scoped_query_records]
    if (
        any(item.url != "https://api.osv.dev/v1/querybatch" for item in query_records)
        or len(scoped_hashes) != len(query_hashes)
        or set(scoped_hashes) != set(query_hashes)
    ):
        raise CatalogV2Error("Catalog v2 OSV query provenance is missing, unrelated or inconsistent.")
    detail_records = by_source.get("osv-vulnerability-detail", [])
    if len(detail_records) != len(details):
        raise CatalogV2Error("Catalog v2 OSV detail source records are duplicated or incomplete.")
    for detail in details:
        matches = [item for item in detail_records if item.url == f"https://api.osv.dev/v1/vulns/{detail.identifier}" and item.response_sha256 == detail.response_sha256]
        if len(matches) != 1:
            raise CatalogV2Error("Catalog v2 OSV detail provenance is missing or ambiguous.")
    if {item.url.rsplit("/", 1)[-1] for item in detail_records} != {item.identifier for item in details}:
        raise CatalogV2Error("Catalog v2 OSV detail source records do not match the alias records.")

    checked_text = value["advisory_checked_at"]
    checked = _timestamp(checked_text, "advisory_checked_at")
    osv_times = [ _timestamp(item.fetched_at, "source fetched_at") for item in evidence if item.source in {"osv-querybatch", "osv-vulnerability-detail"} ]
    if not osv_times or checked != max(osv_times):
        raise CatalogV2Error("Catalog v2 advisory check time does not match the latest OSV source retrieval.")
    if checked > issued + _CLOCK_SKEW or checked > now + _CLOCK_SKEW or now - checked > MAX_CATALOG_V2_SOURCE_AGE:
        raise CatalogV2Error("Catalog v2 advisory evidence is future-dated or stale.")

    resolved_osv = set(osv_ids)
    for detail in details:
        resolved_osv.update(detail.aliases)
    complete = all(flags)
    if complete and not pypi_ids and not resolved_osv:
        expected_status = "clear"
    elif complete and pypi_ids and resolved_osv and set(pypi_ids).intersection(resolved_osv):
        expected_status = "affected"
    else:
        expected_status = "unknown"
    status = value["advisory_status"]
    if status != expected_status:
        raise CatalogV2Error("Catalog v2 advisory status does not match the complete source and alias evidence.")

    return CatalogV2Package(
        name=normalized_name, version=version, source_url=source_url, pypi_response_sha256=pypi_digest,
        pypi_advisory_ids=pypi_ids, osv_advisory_ids=osv_ids, osv_details=tuple(details),
        pypi_complete=flags[0], osv_complete=flags[1], osv_details_complete=flags[2],
        advisory_status=status, advisory_checked_at=checked_text, osv_query_response_sha256s=query_hashes,
        artifacts=artifacts, source_evidence=evidence,
    )


def _validate_payload(value: object, now: datetime) -> tuple[str, int, str, str, tuple[CatalogV2Package, ...]]:
    required = {"schema_version", "catalog_id", "sequence", "issued_at", "expires_at", "packages"}
    if not isinstance(value, dict) or set(value) != required:
        raise CatalogV2Error("Catalog v2 payload has missing or unsupported fields.")
    if type(value["schema_version"]) is not int or value["schema_version"] != 2:
        raise CatalogV2Error("Unsupported signed catalog payload schema version.")
    catalog_id = value["catalog_id"]
    if not isinstance(catalog_id, str) or not _CATALOG_ID.fullmatch(catalog_id):
        raise CatalogV2Error("Catalog v2 identifier is invalid.")
    sequence = value["sequence"]
    if type(sequence) is not int or sequence < 1:
        raise CatalogV2Error("Catalog v2 sequence must be a positive integer.")
    issued_text, expires_text = value["issued_at"], value["expires_at"]
    issued, expires = _timestamp(issued_text, "issued_at"), _timestamp(expires_text, "expires_at")
    if expires <= issued or expires - issued > MAX_CATALOG_V2_VALIDITY:
        raise CatalogV2Error("Catalog v2 validity interval is invalid or exceeds 30 days.")
    if issued > now + _CLOCK_SKEW or now < issued - _CLOCK_SKEW or now > expires:
        raise CatalogV2Error("Signed catalog v2 is not currently valid.")
    raw_packages = value["packages"]
    if not isinstance(raw_packages, list) or len(raw_packages) > MAX_CATALOG_V2_PACKAGES:
        raise CatalogV2Error("Catalog v2 package list is invalid or too large.")
    packages = tuple(_validate_package(item, issued, now) for item in raw_packages)
    identities = [(item.normalized_name, item.version) for item in packages]
    if identities != sorted(identities) or len(identities) != len(set(identities)):
        raise CatalogV2Error("Catalog v2 package releases must be uniquely sorted by normalized name and version.")
    return catalog_id, sequence, issued_text, expires_text, packages


def sign_catalog_v2(payload: Mapping[str, object], key_id: str, private_key: Ed25519PrivateKey) -> bytes:
    """Sign a v2 payload with a caller-supplied Ed25519 key; never loads or stores keys."""
    if not isinstance(payload, Mapping) or not isinstance(private_key, Ed25519PrivateKey):
        raise CatalogV2Error("Catalog v2 signing requires a payload and an injected Ed25519 private key.")
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        raise CatalogV2Error("Catalog v2 signing key ID is invalid.")
    payload_value = dict(payload)
    _validate_payload(payload_value, datetime.now(timezone.utc))
    try:
        signed = _canonical_json(payload_value)
    except (TypeError, ValueError) as exc:
        raise CatalogV2Error("Catalog v2 payload is not canonical JSON data.") from exc
    if len(signed) > MAX_CATALOG_V2_BYTES:
        raise CatalogV2Error("Catalog v2 payload exceeds the maximum size.")
    signature = private_key.sign(signed)
    envelope = {"schema_version": 2, "key_id": key_id, "payload": payload_value, "signature": base64.b64encode(signature).decode("ascii")}
    encoded = _canonical_json(envelope)
    if len(encoded) > MAX_CATALOG_V2_BYTES:
        raise CatalogV2Error("Signed catalog v2 envelope exceeds the maximum size.")
    return encoded


def verify_signed_catalog_v2(
    raw: bytes | str,
    trust_store: Mapping[str, bytes],
    *,
    minimum_sequence: int,
    now: datetime | None = None,
    revoked_key_ids: set[str] | frozenset[str] = frozenset(),
) -> VerifiedCatalogV2:
    """Verify a v2 signature and artifact-level evidence against explicit trust inputs."""
    if type(minimum_sequence) is not int or minimum_sequence < 0:
        raise CatalogV2Error("Catalog v2 anti-rollback floor is invalid.")
    if not isinstance(trust_store, Mapping) or not isinstance(revoked_key_ids, (set, frozenset)):
        raise CatalogV2Error("Catalog v2 trusted keys and revocation set are required.")
    current = now or datetime.now(timezone.utc)
    if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise CatalogV2Error("Catalog v2 verification time must be timezone-aware.")
    current = current.astimezone(timezone.utc)
    envelope = _parse_json(raw)
    if set(envelope) != {"schema_version", "key_id", "payload", "signature"} or type(envelope["schema_version"]) is not int or envelope["schema_version"] != 2:
        raise CatalogV2Error("Signed catalog v2 envelope has missing fields or an unsupported schema.")
    key_id = envelope["key_id"]
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id) or key_id in revoked_key_ids:
        raise CatalogV2Error("Catalog v2 signing key ID is invalid or revoked.")
    public_bytes = trust_store.get(key_id)
    if not isinstance(public_bytes, bytes) or len(public_bytes) != 32:
        raise CatalogV2Error("Catalog v2 signing key is not present in the trusted key store.")
    signature_text = envelope["signature"]
    if not isinstance(signature_text, str) or len(signature_text) > 128:
        raise CatalogV2Error("Catalog v2 signature encoding is invalid.")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise CatalogV2Error("Catalog v2 signature is not valid base64.") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
        raise CatalogV2Error("Catalog v2 signature must be canonical 64-byte Ed25519 base64.")
    payload = envelope["payload"]
    catalog_id, sequence, issued, expires, packages = _validate_payload(payload, current)
    if sequence < minimum_sequence:
        raise CatalogV2Error("Signed catalog v2 sequence is older than the supplied anti-rollback floor.")
    signed_bytes = _canonical_json(payload)
    try:
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(signature, signed_bytes)
    except (InvalidSignature, ValueError) as exc:
        raise CatalogV2Error("Signed catalog v2 signature verification failed.") from exc
    return VerifiedCatalogV2(
        catalog_id=catalog_id, sequence=sequence, issued_at=issued, expires_at=expires,
        key_id=key_id, packages=packages, payload_sha256=sha256(signed_bytes).hexdigest(),
        _verification_marker=_VERIFIED_MARKER,
    )


def _require_verified(catalog: object) -> VerifiedCatalogV2:
    if not isinstance(catalog, VerifiedCatalogV2) or catalog._verification_marker is not _VERIFIED_MARKER:
        raise CatalogV2Error("Dependency metadata requires a catalog v2 verified by this module.")
    return catalog


def catalog_v2_metadata_for_lock(lock: object, catalog: VerifiedCatalogV2) -> Mapping[tuple[str, str], tuple[CatalogV2Package, CatalogV2Artifact]]:
    verified = _require_verified(catalog)
    dependencies = getattr(lock, "dependencies", None)
    if not isinstance(dependencies, tuple) or len(dependencies) > 128:
        raise CatalogV2Error("Dependency lock entries are invalid or exceed the supported limit.")
    releases = {(item.normalized_name, item.version): item for item in verified.packages}
    matched = {}
    seen = set()
    for dependency in dependencies:
        try:
            name = normalize_package_name(dependency.name)
            version, digest = dependency.version, dependency.sha256
        except (AttributeError, TrustedCatalogError) as exc:
            raise CatalogV2Error("Dependency lock contains an invalid package identity.") from exc
        if not isinstance(version, str) or not _VERSION.fullmatch(version) or not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise CatalogV2Error("Dependency lock contains an invalid version or SHA-256 digest.")
        if name in seen:
            raise CatalogV2Error("Dependency lock contains PEP 503-equivalent package names.")
        seen.add(name)
        release = releases.get((name, version))
        if release is None:
            raise CatalogV2Error(f"Trusted v2 catalog has no release for {dependency.name} {version}.")
        artifacts = [item for item in release.artifacts if item.sha256 == digest]
        if len(artifacts) != 1:
            raise CatalogV2Error(f"Trusted v2 catalog has no unique artifact for {dependency.name} {version}.")
        if artifacts[0].yanked:
            raise CatalogV2Error(f"Trusted v2 catalog artifact for {dependency.name} {version} is yanked.")
        matched[(name, version)] = (release, artifacts[0])
    return matched


def evaluate_dependency_catalog_v2(lock: object, catalog: VerifiedCatalogV2, *, license_policy: LicensePolicy | None = None) -> CatalogV2GateResult:
    verified = _require_verified(catalog)
    blockers = []
    try:
        matched = catalog_v2_metadata_for_lock(lock, verified)
    except CatalogV2Error as exc:
        matched = {}
        blockers.append(str(exc))
    dependencies = getattr(lock, "dependencies", ())
    if not isinstance(dependencies, tuple):
        dependencies = ()
    if dependencies and license_policy is None:
        blockers.append("An explicit license policy is required for dependency release.")
    elif license_policy is not None and not isinstance(license_policy, LicensePolicy):
        blockers.append("Dependency release requires a validated license policy.")
    for dependency in dependencies:
        try:
            name = normalize_package_name(dependency.name)
            release, artifact = matched[(name, dependency.version)]
        except (AttributeError, KeyError, TrustedCatalogError):
            continue
        if release.advisory_status != "clear":
            blockers.append(f"{release.name}: vulnerability/advisory status is {release.advisory_status}")
        if isinstance(license_policy, LicensePolicy):
            try:
                license_ids = _license_expression_identifiers(artifact.license_expression)
            except TrustedCatalogError as exc:
                blockers.append(f"{release.name}: artifact license metadata is invalid")
                continue
            disallowed = sorted(license_ids - license_policy.allowed_license_ids)
            if disallowed:
                blockers.append(f"{release.name}: artifact license IDs are not allowed by {license_policy.policy_id}: {', '.join(disallowed)}")
    return CatalogV2GateResult(
        allowed=not blockers, blockers=tuple(blockers), catalog_id=verified.catalog_id,
        sequence=verified.sequence, payload_sha256=verified.payload_sha256, key_id=verified.key_id,
        license_policy_id=license_policy.policy_id if isinstance(license_policy, LicensePolicy) else None,
    )


def catalog_v2_package_from_acquisition(
    fetched_pypi: FetchedPyPIRelease,
    fetched_osv: FetchedOSVAdvisories,
    fetched_aliases: FetchedOSVAliases,
) -> dict:
    """Build one v2 release record from completed, provenance-preserving source acquisitions."""
    if not isinstance(fetched_pypi, FetchedPyPIRelease) or not isinstance(fetched_osv, FetchedOSVAdvisories) or not isinstance(fetched_aliases, FetchedOSVAliases):
        raise CatalogV2Error("Catalog v2 package building requires completed typed acquisition records.")
    release = fetched_pypi.release
    matches = [item for item in fetched_osv.advisories if (item.name, item.version) == (release.name, release.version)]
    if len(matches) != 1:
        raise CatalogV2Error("OSV acquisition does not contain exactly one matching package release.")
    osv = matches[0]
    detail_map = {item.identifier: item for item in fetched_aliases.resolution.details}
    relevant_details = [detail_map[item] for item in osv.vulnerability_ids if item in detail_map]
    if len(relevant_details) != len(osv.vulnerability_ids):
        raise CatalogV2Error("OSV alias acquisition is incomplete for this package release.")
    resolution = type(fetched_aliases.resolution)(
        tuple(sorted(set(osv.vulnerability_ids).union(*(set(item.aliases) for item in relevant_details)))),
        tuple(relevant_details),
    )
    reconciliation = reconcile_osv_alias_evidence(
        release.vulnerability_ids, osv.vulnerability_ids, resolution,
        pypi_complete=True, osv_complete=True,
    )
    relevant_alias_records = [
        item for item in fetched_aliases.source_fetches
        if item.url.rsplit("/", 1)[-1] in set(osv.vulnerability_ids)
    ]
    source_records = list(fetched_pypi.source_fetches) + list(fetched_osv.source_fetches) + relevant_alias_records
    source_records.sort(key=lambda item: (
        item.source, item.url, item.fetched_at, item.response_sha256,
        item.request_sha256 or "", item.request_packages,
    ))
    osv_times = [item.fetched_at for item in source_records if item.source in {"osv-querybatch", "osv-vulnerability-detail"}]
    if not osv_times:
        raise CatalogV2Error("OSV acquisition did not retain any source retrieval timestamps.")
    return {
        "name": release.name,
        "version": release.version,
        "source_url": release.source_url,
        "pypi_response_sha256": release.response_sha256,
        "pypi_advisory_ids": list(release.vulnerability_ids),
        "osv_advisory_ids": list(osv.vulnerability_ids),
        "osv_details": [
            {"id": item.identifier, "aliases": list(item.aliases), "response_sha256": item.response_sha256}
            for item in relevant_details
        ],
        "pypi_complete": True,
        "osv_complete": True,
        "osv_details_complete": True,
        "advisory_status": reconciliation.status,
        "advisory_checked_at": max(osv_times),
        "osv_query_response_sha256s": list(osv.response_sha256s),
        "artifacts": [
            {
                "filename": item.filename, "packagetype": item.packagetype,
                "python_version": item.python_version, "requires_python": item.requires_python,
                "yanked": item.yanked, "url": item.url, "sha256": item.sha256,
                "core_metadata_sha256": item.core_metadata_sha256,
                "metadata_version": item.metadata_version,
                "license_expression": item.license_expression,
                "metadata_response_sha256": item.metadata_response_sha256,
            }
            for item in release.artifacts
        ],
        "source_evidence": [
            {
                "source": item.source, "url": item.url, "fetched_at": item.fetched_at,
                "response_sha256": item.response_sha256, "server_date": item.server_date,
                "etag": item.etag, "last_modified": item.last_modified,
                "request_sha256": item.request_sha256,
                "request_packages": [list(identity) for identity in item.request_packages],
            }
            for item in source_records
        ],
    }


def build_catalog_v2_payload(catalog_id: str, sequence: int, issued_at: str, expires_at: str, packages: Sequence[Mapping[str, object]]) -> dict:
    """Create a canonicalizable v2 payload from verified acquisition records."""
    if not isinstance(packages, (list, tuple)) or len(packages) > MAX_CATALOG_V2_PACKAGES:
        raise CatalogV2Error("Catalog v2 package records are invalid or too numerous.")
    result = {
        "schema_version": 2, "catalog_id": catalog_id, "sequence": sequence,
        "issued_at": issued_at, "expires_at": expires_at,
        "packages": sorted((dict(item) for item in packages), key=lambda item: (normalize_package_name(item.get("name")), item.get("version", ""))),
    }
    now = datetime.now(timezone.utc)
    _validate_payload(result, now)
    return result


__all__ = [
    "CatalogV2Artifact", "CatalogV2Error", "CatalogV2GateResult", "CatalogV2OSVDetail",
    "CatalogV2Package", "CatalogV2SourceEvidence", "VerifiedCatalogV2",
    "build_catalog_v2_payload", "catalog_v2_metadata_for_lock", "catalog_v2_package_from_acquisition",
    "evaluate_dependency_catalog_v2", "sign_catalog_v2", "verify_signed_catalog_v2",
]
