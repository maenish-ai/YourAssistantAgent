"""Provenance-preserving PyPI and OSV acquisition for the F2.1 catalog.

This layer composes the bounded HTTPS transport with the pure source parsers.
It collects metadata only and never downloads or executes distributions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Sequence

from .catalog_aliases import OSVAliasResolution, resolve_osv_advisory_aliases
from .catalog_sources import (
    CatalogSourceError,
    OSVAdvisoryEvidence,
    PyPIReleaseEvidence,
    collect_osv_advisories,
    parse_pypi_release_evidence,
)
from .catalog_transport import CatalogHTTPResponse, CatalogHTTPTransport


@dataclass(frozen=True)
class CatalogSourceFetch:
    source: str
    url: str
    fetched_at: str
    server_date: str | None
    etag: str | None
    last_modified: str | None
    response_sha256: str


@dataclass(frozen=True)
class FetchedPyPIRelease:
    release: PyPIReleaseEvidence
    source_fetches: tuple[CatalogSourceFetch, ...]


@dataclass(frozen=True)
class FetchedOSVAdvisories:
    advisories: tuple[OSVAdvisoryEvidence, ...]
    source_fetches: tuple[CatalogSourceFetch, ...]


@dataclass(frozen=True)
class FetchedOSVAliases:
    resolution: OSVAliasResolution
    source_fetches: tuple[CatalogSourceFetch, ...]


def _fetch_record(source: str, url: str, response: CatalogHTTPResponse) -> CatalogSourceFetch:
    if not isinstance(response, CatalogHTTPResponse):
        raise CatalogSourceError("Catalog transport returned an invalid response record.")
    if not isinstance(response.body, bytes) or sha256(response.body).hexdigest() != response.response_sha256:
        raise CatalogSourceError("Catalog transport response digest does not match its body.")
    if not isinstance(response.fetched_at, str):
        raise CatalogSourceError("Catalog transport retrieval timestamp is invalid.")
    try:
        datetime.strptime(response.fetched_at, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise CatalogSourceError("Catalog transport retrieval timestamp is invalid.") from exc
    return CatalogSourceFetch(
        source=source,
        url=url,
        fetched_at=response.fetched_at,
        server_date=response.server_date,
        etag=response.etag,
        last_modified=response.last_modified,
        response_sha256=response.response_sha256,
    )


def fetch_pypi_release_evidence(
    transport: CatalogHTTPTransport,
    name: str,
    version: str,
) -> FetchedPyPIRelease:
    """Fetch one release and every artifact sidecar, retaining per-response provenance."""
    if not isinstance(transport, CatalogHTTPTransport):
        raise CatalogSourceError("A bounded catalog HTTP transport is required.")
    release_url = transport.pypi_release_url(name, version)
    release_response = transport.fetch_pypi_release(name, version)
    metadata_responses: dict[str, CatalogHTTPResponse] = {}

    def fetch_metadata(url: str) -> bytes:
        response = transport.fetch_pypi_metadata(url)
        metadata_responses[url] = response
        return response.body

    release = parse_pypi_release_evidence(name, version, release_response.body, fetch_metadata)
    records = [_fetch_record("pypi-release-json", release_url, release_response)]
    records.extend(
        _fetch_record("pypi-core-metadata", url, metadata_responses[url])
        for url in sorted(metadata_responses)
    )
    return FetchedPyPIRelease(release=release, source_fetches=tuple(records))


def fetch_osv_advisory_evidence(
    transport: CatalogHTTPTransport,
    packages: Sequence[tuple[str, str]],
) -> FetchedOSVAdvisories:
    """Fetch all bounded OSV querybatch pages and retain every response digest/time."""
    if not isinstance(transport, CatalogHTTPTransport):
        raise CatalogSourceError("A bounded catalog HTTP transport is required.")
    records: list[CatalogSourceFetch] = []
    endpoint = "https://api.osv.dev/v1/querybatch"

    def fetch_batch(queries: list[dict]) -> bytes:
        response = transport.fetch_osv_querybatch(queries)
        records.append(_fetch_record("osv-querybatch", endpoint, response))
        return response.body

    advisories = collect_osv_advisories(packages, fetch_batch)
    return FetchedOSVAdvisories(advisories=advisories, source_fetches=tuple(records))


def fetch_osv_alias_resolution(
    transport: CatalogHTTPTransport,
    identifiers: Sequence[str],
) -> FetchedOSVAliases:
    """Resolve querybatch IDs through OSV detail endpoints and retain response provenance."""
    if not isinstance(transport, CatalogHTTPTransport):
        raise CatalogSourceError("A bounded catalog HTTP transport is required.")
    records: list[CatalogSourceFetch] = []

    def fetch_detail(identifier: str) -> bytes:
        response = transport.fetch_osv_vulnerability(identifier)
        url = f"https://api.osv.dev/v1/vulns/{identifier}"
        records.append(_fetch_record("osv-vulnerability-detail", url, response))
        return response.body

    resolution = resolve_osv_advisory_aliases(identifiers, fetch_detail)
    return FetchedOSVAliases(resolution=resolution, source_fetches=tuple(records))


__all__ = [
    "CatalogSourceFetch",
    "FetchedOSVAdvisories",
    "FetchedOSVAliases",
    "FetchedPyPIRelease",
    "fetch_osv_advisory_evidence",
    "fetch_osv_alias_resolution",
    "fetch_pypi_release_evidence",
]
