"""Bounded, non-executing parsers for authoritative PyPI and OSV catalog evidence.

The module accepts response bytes from an injected transport. It never performs
network I/O, downloads distribution archives, installs packages, or executes
package code. Every PyPI artifact must have a digest-verified Core Metadata
sidecar with an artifact-specific SPDX License-Expression.
"""
from __future__ import annotations

from dataclasses import dataclass
from email import policy
from email.parser import BytesParser
from hashlib import sha256
import json
import re
from typing import Callable, Sequence
from urllib.parse import unquote, urlsplit

from .trusted_catalog import normalize_package_name, normalize_spdx_expression

MAX_PYPI_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_CORE_METADATA_BYTES = 1024 * 1024
MAX_PYPI_ARTIFACTS = 512
MAX_OSV_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_OSV_BATCH_SIZE = 128
MAX_OSV_PAGES = 32
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_VERSION = re.compile(
    r"^(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
    r"(?:\+[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?$"
)
_FILENAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,254}$")
_METADATA_VERSIONS = frozenset({"2.4", "2.5", "2.6"})
_ADVISORY_ID = re.compile(
    r"^(?:CVE-\d{4}-\d{4,}|GHSA-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}|PYSEC-\d{4}-\d+)$"
)


class CatalogSourceError(ValueError):
    """Authoritative source evidence is incomplete, malformed or inconsistent."""


@dataclass(frozen=True)
class PyPIArtifactEvidence:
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
class PyPIReleaseEvidence:
    name: str
    version: str
    source_url: str
    artifacts: tuple[PyPIArtifactEvidence, ...]
    vulnerability_ids: tuple[str, ...]
    response_sha256: str


@dataclass(frozen=True)
class OSVPageResult:
    vulnerability_ids: tuple[str, ...]
    next_page_token: str | None
    response_sha256: str


@dataclass(frozen=True)
class OSVAdvisoryEvidence:
    name: str
    version: str
    vulnerability_ids: tuple[str, ...]
    response_sha256s: tuple[str, ...]


@dataclass(frozen=True)
class AdvisoryReconciliation:
    status: str
    vulnerability_ids: tuple[str, ...]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CatalogSourceError("Source JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise CatalogSourceError("Source JSON contains a non-standard numeric constant.")


def _strict_json(raw: bytes | str, *, limit: int, label: str) -> tuple[dict, bytes]:
    if isinstance(raw, bytes):
        encoded = raw
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise CatalogSourceError(f"{label} must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise CatalogSourceError(f"{label} must be valid UTF-8.") from exc
        text = raw
    else:
        raise CatalogSourceError(f"{label} must be UTF-8 bytes or text.")
    if len(encoded) > limit:
        raise CatalogSourceError(f"{label} exceeds the maximum response size.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except CatalogSourceError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise CatalogSourceError(f"{label} is not valid strict JSON.") from exc
    if not isinstance(value, dict):
        raise CatalogSourceError(f"{label} must be a JSON object.")
    return value, encoded


def _require_sha256(value: object, label: str) -> str:
    if not isinstance(value, str) or not _SHA256.fullmatch(value):
        raise CatalogSourceError(f"{label} must be a lowercase SHA-256 digest.")
    return value


def _validate_version(value: object) -> str:
    if not isinstance(value, str) or len(value) > 128 or not _VERSION.fullmatch(value):
        raise CatalogSourceError("PyPI release version must be exact and immutable.")
    return value


def _validate_file_url(value: object, filename: str) -> str:
    if (not isinstance(value, str) or len(value) > 2048
            or any(ord(char) <= 0x20 or ord(char) == 0x7f for char in value)):
        raise CatalogSourceError("PyPI artifact URL is invalid.")
    try:
        parsed = urlsplit(value)
        decoded_path = unquote(parsed.path)
        invalid = (
            parsed.scheme != "https" or parsed.hostname != "files.pythonhosted.org"
            or parsed.username is not None or parsed.password is not None or parsed.port is not None
            or parsed.query or parsed.fragment or not decoded_path.startswith("/packages/")
            or "\\" in decoded_path
            or any(segment in {".", ".."} for segment in decoded_path.split("/"))
            or not decoded_path.endswith("/" + filename)
        )
    except ValueError:
        invalid = True
    if invalid:
        raise CatalogSourceError("PyPI artifact URL must use the exact HTTPS files.pythonhosted.org host and filename.")
    return value


def _one_header(message, name: str, *, required: bool = True) -> str | None:
    values = message.get_all(name, [])
    if len(values) != 1:
        if not required and not values:
            return None
        raise CatalogSourceError(f"Core Metadata must contain exactly one {name} field.")
    value = str(values[0]).strip()
    if not value:
        raise CatalogSourceError(f"Core Metadata {name} field is empty.")
    return value


def _parse_core_metadata(
    raw: bytes,
    *,
    expected_name: str,
    expected_version: str,
    expected_sha256: str,
) -> tuple[str, str, str]:
    if not isinstance(raw, bytes) or len(raw) > MAX_CORE_METADATA_BYTES:
        raise CatalogSourceError("PyPI Core Metadata sidecar is invalid or too large.")
    actual_digest = sha256(raw).hexdigest()
    if actual_digest != expected_sha256:
        raise CatalogSourceError("PyPI Core Metadata sidecar SHA-256 does not match the advertised digest.")
    try:
        message = BytesParser(policy=policy.compat32).parsebytes(raw, headersonly=True)
    except (TypeError, ValueError) as exc:
        raise CatalogSourceError("PyPI Core Metadata sidecar cannot be parsed.") from exc
    metadata_version = _one_header(message, "Metadata-Version")
    name = _one_header(message, "Name")
    version = _one_header(message, "Version")
    license_expression = _one_header(message, "License-Expression")
    if metadata_version not in _METADATA_VERSIONS:
        raise CatalogSourceError("PyPI Core Metadata version is unsupported for trusted license evaluation.")
    try:
        normalized_name = normalize_package_name(name)
    except ValueError as exc:
        raise CatalogSourceError("PyPI Core Metadata package name is invalid.") from exc
    if normalized_name != expected_name or version != expected_version:
        raise CatalogSourceError("PyPI Core Metadata Name or Version does not match the requested release.")
    try:
        canonical_license = normalize_spdx_expression(license_expression)
    except ValueError as exc:
        raise CatalogSourceError("PyPI artifact License-Expression is missing, unsupported or invalid.") from exc
    return metadata_version, canonical_license, actual_digest


def _parse_pypi_vulnerabilities(value: object) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) > 4096:
        raise CatalogSourceError("PyPI release vulnerability list is invalid or too large.")
    identifiers: set[str] = set()
    for item in value:
        if not isinstance(item, dict):
            raise CatalogSourceError("PyPI release vulnerability entry is invalid.")
        candidates = [item.get("id")]
        aliases = item.get("aliases", [])
        if not isinstance(aliases, list) or len(aliases) > 64:
            raise CatalogSourceError("PyPI vulnerability aliases are invalid.")
        candidates.extend(aliases)
        for identifier in candidates:
            if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier):
                raise CatalogSourceError("PyPI release contains an unsupported vulnerability identifier.")
            identifiers.add(identifier)
    return tuple(sorted(identifiers))


def parse_pypi_release_evidence(
    project_name: str,
    version: str,
    raw_response: bytes | str,
    fetch_metadata: Callable[[str], bytes],
) -> PyPIReleaseEvidence:
    """Parse one PyPI release and verify every artifact's Core Metadata sidecar.

    The injected bounded transport callback receives only a validated metadata
    sidecar URL on files.pythonhosted.org. It must not follow redirects to
    unapproved hosts.
    """
    try:
        normalized_name = normalize_package_name(project_name)
    except ValueError as exc:
        raise CatalogSourceError("Requested PyPI project name is invalid.") from exc
    version = _validate_version(version)
    if not callable(fetch_metadata):
        raise CatalogSourceError("A Core Metadata sidecar fetcher is required.")
    payload, encoded = _strict_json(raw_response, limit=MAX_PYPI_RESPONSE_BYTES, label="PyPI release response")
    info = payload.get("info")
    urls = payload.get("urls")
    if not isinstance(info, dict) or not isinstance(urls, list) or not 1 <= len(urls) <= MAX_PYPI_ARTIFACTS:
        raise CatalogSourceError("PyPI release response has no valid artifact list.")
    info_name = info.get("name")
    info_version = info.get("version")
    if info_name is not None:
        try:
            returned_name = normalize_package_name(info_name)
        except ValueError as exc:
            raise CatalogSourceError("PyPI response project name is invalid.") from exc
        if returned_name != normalized_name:
            raise CatalogSourceError("PyPI response project name does not match the requested project.")
    if info_version is not None and info_version != version:
        raise CatalogSourceError("PyPI response version does not match the requested release.")

    artifacts: list[PyPIArtifactEvidence] = []
    filenames: set[str] = set()
    urls_seen: set[str] = set()
    digests_seen: set[str] = set()
    for item in urls:
        if not isinstance(item, dict):
            raise CatalogSourceError("PyPI artifact record is invalid.")
        filename = item.get("filename")
        if not isinstance(filename, str) or not _FILENAME.fullmatch(filename):
            raise CatalogSourceError("PyPI artifact filename is invalid.")
        if filename in filenames:
            raise CatalogSourceError("PyPI release contains a duplicate artifact filename.")
        filenames.add(filename)
        packagetype = item.get("packagetype")
        if not isinstance(packagetype, str) or packagetype not in {"bdist_wheel", "sdist"}:
            raise CatalogSourceError("PyPI artifact type is unsupported.")
        python_version = item.get("python_version")
        if not isinstance(python_version, str) or not python_version or len(python_version) > 64:
            raise CatalogSourceError("PyPI artifact Python compatibility tag is invalid.")
        requires_python = item.get("requires_python")
        if requires_python is not None and (
            not isinstance(requires_python, str) or not requires_python or len(requires_python) > 256
        ):
            raise CatalogSourceError("PyPI artifact Requires-Python value is invalid.")
        yanked = item.get("yanked")
        if type(yanked) is not bool:
            raise CatalogSourceError("PyPI artifact yanked status must be explicit.")
        url = _validate_file_url(item.get("url"), filename)
        if url in urls_seen:
            raise CatalogSourceError("PyPI release contains a duplicate artifact URL.")
        urls_seen.add(url)
        digests = item.get("digests")
        if not isinstance(digests, dict):
            raise CatalogSourceError("PyPI artifact digests are missing.")
        file_digest = _require_sha256(digests.get("sha256"), "PyPI artifact SHA-256")
        if file_digest in digests_seen:
            raise CatalogSourceError("PyPI release contains ambiguous duplicate artifact digests.")
        digests_seen.add(file_digest)
        core_metadata = item.get("core-metadata")
        if not isinstance(core_metadata, dict):
            raise CatalogSourceError("PyPI artifact has no verifiable Core Metadata sidecar.")
        metadata_digest = _require_sha256(core_metadata.get("sha256"), "PyPI Core Metadata SHA-256")
        sidecar_url = url + ".metadata"
        if len(sidecar_url) > 2048:
            raise CatalogSourceError("PyPI Core Metadata sidecar URL is too long.")
        try:
            sidecar = fetch_metadata(sidecar_url)
        except Exception as exc:
            raise CatalogSourceError("Could not retrieve the PyPI Core Metadata sidecar.") from exc
        metadata_version, license_expression, metadata_response_digest = _parse_core_metadata(
            sidecar,
            expected_name=normalized_name,
            expected_version=version,
            expected_sha256=metadata_digest,
        )
        artifacts.append(PyPIArtifactEvidence(
            filename=filename,
            packagetype=packagetype,
            python_version=python_version,
            requires_python=requires_python,
            yanked=yanked,
            url=url,
            sha256=file_digest,
            core_metadata_sha256=metadata_digest,
            metadata_version=metadata_version,
            license_expression=license_expression,
            metadata_response_sha256=metadata_response_digest,
        ))
    artifacts.sort(key=lambda artifact: artifact.filename)
    vulnerability_ids = _parse_pypi_vulnerabilities(payload.get("vulnerabilities"))
    source_url = f"https://pypi.org/project/{normalized_name}/{version}/"
    return PyPIReleaseEvidence(
        name=normalized_name,
        version=version,
        source_url=source_url,
        artifacts=tuple(artifacts),
        vulnerability_ids=vulnerability_ids,
        response_sha256=sha256(encoded).hexdigest(),
    )


def match_pypi_artifact(
    release: PyPIReleaseEvidence,
    name: str,
    version: str,
    artifact_sha256: str,
) -> PyPIArtifactEvidence:
    """Resolve a lock's exact name/version/digest to one non-yanked artifact."""
    if not isinstance(release, PyPIReleaseEvidence):
        raise CatalogSourceError("Artifact matching requires parsed PyPI release evidence.")
    try:
        normalized_name = normalize_package_name(name)
    except ValueError as exc:
        raise CatalogSourceError("Locked PyPI package name is invalid.") from exc
    version = _validate_version(version)
    digest = _require_sha256(artifact_sha256, "Locked artifact SHA-256")
    if (release.name, release.version) != (normalized_name, version):
        raise CatalogSourceError("PyPI release identity does not match the dependency lock.")
    matches = [artifact for artifact in release.artifacts if artifact.sha256 == digest]
    if len(matches) != 1:
        raise CatalogSourceError("Dependency lock digest does not identify exactly one PyPI artifact.")
    if matches[0].yanked:
        raise CatalogSourceError("A yanked PyPI artifact cannot be selected for a new dependency lock.")
    return matches[0]


def parse_osv_querybatch_page(raw_response: bytes | str, *, expected_results: int) -> tuple[OSVPageResult, ...]:
    """Parse one OSV querybatch page, preserving per-query pagination tokens."""
    if type(expected_results) is not int or not 1 <= expected_results <= MAX_OSV_BATCH_SIZE:
        raise CatalogSourceError("OSV expected result count is invalid.")
    payload, encoded = _strict_json(raw_response, limit=MAX_OSV_RESPONSE_BYTES, label="OSV querybatch response")
    results = payload.get("results")
    if not isinstance(results, list) or len(results) != expected_results:
        raise CatalogSourceError("OSV querybatch response count does not match the submitted batch.")
    response_digest = sha256(encoded).hexdigest()
    parsed: list[OSVPageResult] = []
    for result in results:
        if not isinstance(result, dict):
            raise CatalogSourceError("OSV querybatch result is invalid.")
        vulns = result.get("vulns", [])
        if not isinstance(vulns, list) or len(vulns) > 4096:
            raise CatalogSourceError("OSV vulnerability result list is invalid or too large.")
        identifiers: set[str] = set()
        for vulnerability in vulns:
            if not isinstance(vulnerability, dict):
                raise CatalogSourceError("OSV vulnerability record is invalid.")
            identifier = vulnerability.get("id")
            if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier):
                raise CatalogSourceError("OSV response contains an unsupported vulnerability identifier.")
            identifiers.add(identifier)
        token = result.get("next_page_token")
        if token is not None and (not isinstance(token, str) or len(token) > 1024):
            raise CatalogSourceError("OSV pagination token is invalid.")
        if token == "":
            token = None
        parsed.append(OSVPageResult(tuple(sorted(identifiers)), token, response_digest))
    return tuple(parsed)


def collect_osv_advisories(
    packages: Sequence[tuple[str, str]],
    fetch_batch: Callable[[list[dict]], bytes | str],
    *,
    max_pages: int = MAX_OSV_PAGES,
) -> tuple[OSVAdvisoryEvidence, ...]:
    """Collect every OSV querybatch page with bounded, per-query pagination.

    The injected callback receives JSON-ready query dictionaries and returns
    the raw response body. Network transport, TLS and host allowlisting remain
    outside this pure collector.
    """
    if not isinstance(packages, (list, tuple)) or not 1 <= len(packages) <= MAX_OSV_BATCH_SIZE:
        raise CatalogSourceError("OSV package batch must contain between 1 and 128 packages.")
    if not callable(fetch_batch):
        raise CatalogSourceError("An OSV querybatch fetcher is required.")
    if type(max_pages) is not int or not 1 <= max_pages <= MAX_OSV_PAGES:
        raise CatalogSourceError("OSV page limit is invalid.")
    originals: list[tuple[str, str]] = []
    base_queries: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for pair in packages:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise CatalogSourceError("OSV package identity is invalid.")
        try:
            name = normalize_package_name(pair[0])
        except ValueError as exc:
            raise CatalogSourceError("OSV package name is invalid.") from exc
        version = _validate_version(pair[1])
        identity = (name, version)
        if identity in seen:
            raise CatalogSourceError("OSV batch contains a duplicate package/version identity.")
        seen.add(identity)
        originals.append(identity)
        base_queries.append({"package": {"name": name, "ecosystem": "PyPI"}, "version": version})

    identifiers = [set() for _ in originals]
    response_hashes: list[list[str]] = [[] for _ in originals]
    pending = [(index, query) for index, query in enumerate(base_queries)]
    for _page in range(max_pages):
        if not pending:
            break
        request_queries = [dict(query) for _, query in pending]
        try:
            raw = fetch_batch(request_queries)
        except Exception as exc:
            raise CatalogSourceError("OSV querybatch request failed.") from exc
        page_results = parse_osv_querybatch_page(raw, expected_results=len(pending))
        next_pending = []
        for (original_index, query), result in zip(pending, page_results):
            identifiers[original_index].update(result.vulnerability_ids)
            response_hashes[original_index].append(result.response_sha256)
            if result.next_page_token is not None:
                next_pending.append((original_index, {**query, "page_token": result.next_page_token}))
        pending = next_pending
    if pending:
        raise CatalogSourceError("OSV querybatch pagination exceeded the configured page limit.")
    return tuple(
        OSVAdvisoryEvidence(name, version, tuple(sorted(identifiers[index])), tuple(response_hashes[index]))
        for index, (name, version) in enumerate(originals)
    )


def reconcile_advisory_evidence(
    pypi_ids: Sequence[str],
    osv_ids: Sequence[str],
    *,
    pypi_complete: bool,
    osv_complete: bool,
) -> AdvisoryReconciliation:
    """Fail closed when PyPI and OSV evidence is incomplete or disagrees.

    The initial collector compares exact IDs only. Alias reconciliation from
    OSV vulnerability detail records is a separate publisher step; different
    non-empty ID sets therefore remain unknown rather than being guessed.
    """
    if type(pypi_complete) is not bool or type(osv_complete) is not bool:
        raise CatalogSourceError("Advisory source completeness flags must be boolean.")
    normalized_sets = []
    for source_ids in (pypi_ids, osv_ids):
        if not isinstance(source_ids, (list, tuple, set, frozenset)):
            raise CatalogSourceError("Advisory identifier collection is invalid.")
        identifiers = set()
        for identifier in source_ids:
            if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier):
                raise CatalogSourceError("Advisory identifier is invalid.")
            identifiers.add(identifier)
        normalized_sets.append(identifiers)
    pypi, osv = normalized_sets
    union = tuple(sorted(pypi | osv))
    if pypi_complete and osv_complete and not union:
        status = "clear"
    elif pypi_complete and osv_complete and pypi and osv and pypi == osv:
        status = "affected"
    else:
        status = "unknown"
    return AdvisoryReconciliation(status, union)


__all__ = [
    "AdvisoryReconciliation",
    "CatalogSourceError",
    "OSVAdvisoryEvidence",
    "OSVPageResult",
    "PyPIArtifactEvidence",
    "PyPIReleaseEvidence",
    "collect_osv_advisories",
    "match_pypi_artifact",
    "parse_osv_querybatch_page",
    "parse_pypi_release_evidence",
    "reconcile_advisory_evidence",
]
