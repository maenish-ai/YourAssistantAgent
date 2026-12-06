from __future__ import annotations

from hashlib import sha256
import json

import pytest

from yaa_lite.factory.catalog_acquisition import (
    fetch_osv_advisory_evidence,
    fetch_osv_alias_resolution,
    fetch_pypi_release_evidence,
)
from yaa_lite.factory.catalog_sources import CatalogSourceError
from yaa_lite.factory.catalog_transport import CatalogHTTPResponse, CatalogHTTPTransport


class DummySession:
    def __init__(self):
        self.headers = {}
        self.trust_env = True

    def close(self):
        pass


class FakeTransport(CatalogHTTPTransport):
    def __init__(self, release=None, metadata=None, osv_pages=None, osv_details=None):
        super().__init__(DummySession())
        self.release = release
        self.metadata = metadata or {}
        self.osv_pages = list(osv_pages or [])
        self.osv_details = osv_details or {}
        self.metadata_calls = []
        self.osv_detail_calls = []
        self.osv_calls = []

    def fetch_pypi_release(self, name, version):
        return self.release

    def fetch_pypi_metadata(self, url):
        self.metadata_calls.append(url)
        return self.metadata[url]

    def fetch_osv_querybatch(self, queries):
        self.osv_calls.append(queries)
        return self.osv_pages.pop(0)

    def fetch_osv_vulnerability(self, identifier):
        self.osv_detail_calls.append(identifier)
        return self.osv_details[identifier]


def _response(body, *, second=0, request_sha256=None):
    return CatalogHTTPResponse(
        body=body,
        fetched_at=f"2026-12-06T16:0{second}:00Z",
        server_date="2026-12-06T16:00:00Z",
        etag=f'"etag-{second}"',
        last_modified=None,
        response_sha256=sha256(body).hexdigest(),
        request_sha256=request_sha256,
    )


def _pypi_fixture():
    metadata = b"Metadata-Version: 2.6\nName: requests\nVersion: 2.32.3\nLicense-Expression: MIT\n\n"
    url = "https://files.pythonhosted.org/packages/ab/cd/requests-2.32.3-py3-none-any.whl"
    payload = {
        "info": {"name": "requests", "version": "2.32.3"},
        "urls": [{
            "filename": "requests-2.32.3-py3-none-any.whl",
            "packagetype": "bdist_wheel",
            "python_version": "py3",
            "requires_python": ">=3.8",
            "yanked": False,
            "url": url,
            "digests": {"sha256": "a" * 64},
            "core-metadata": {"sha256": sha256(metadata).hexdigest()},
        }],
        "vulnerabilities": [],
    }
    release_body = json.dumps(payload, separators=(",", ":")).encode()
    return release_body, url + ".metadata", metadata


def test_pypi_acquisition_preserves_release_and_each_sidecar_provenance():
    release_body, metadata_url, metadata_body = _pypi_fixture()
    transport = FakeTransport(
        release=_response(release_body),
        metadata={metadata_url: _response(metadata_body, second=1)},
    )

    fetched = fetch_pypi_release_evidence(transport, "Requests", "2.32.3")

    assert fetched.release.name == "requests"
    assert fetched.release.artifacts[0].license_expression == "MIT"
    assert len(fetched.source_fetches) == 2
    assert [item.source for item in fetched.source_fetches] == ["pypi-release-json", "pypi-core-metadata"]
    assert fetched.source_fetches[0].response_sha256 == sha256(release_body).hexdigest()
    assert fetched.source_fetches[1].response_sha256 == sha256(metadata_body).hexdigest()
    assert fetched.source_fetches[1].fetched_at == "2026-12-06T16:01:00Z"
    assert fetched.source_fetches[1].etag == '"etag-1"'
    assert transport.metadata_calls == [metadata_url]


def test_pypi_acquisition_fails_closed_on_transport_digest_mismatch():
    release_body, metadata_url, metadata_body = _pypi_fixture()
    bad_response = CatalogHTTPResponse(
        body=release_body,
        fetched_at="2026-12-06T16:00:00Z",
        server_date=None,
        etag=None,
        last_modified=None,
        response_sha256="0" * 64,
    )
    transport = FakeTransport(release=bad_response, metadata={metadata_url: _response(metadata_body, second=1)})
    with pytest.raises(CatalogSourceError, match="digest does not match"):
        fetch_pypi_release_evidence(transport, "requests", "2.32.3")


def test_pypi_acquisition_rejects_malformed_retrieval_timestamp():
    release_body, metadata_url, metadata_body = _pypi_fixture()
    bad_response = CatalogHTTPResponse(
        body=release_body,
        fetched_at="yesterday",
        server_date=None,
        etag=None,
        last_modified=None,
        response_sha256=sha256(release_body).hexdigest(),
    )
    transport = FakeTransport(release=bad_response, metadata={metadata_url: _response(metadata_body, second=1)})
    with pytest.raises(CatalogSourceError, match="timestamp is invalid"):
        fetch_pypi_release_evidence(transport, "requests", "2.32.3")


def test_osv_acquisition_preserves_each_paginated_response_timestamp_and_digest():
    first = json.dumps({"results": [{"vulns": [{"id": "CVE-2026-12345"}], "next_page_token": "page-2"}]}).encode()
    second = json.dumps({"results": [{"vulns": [{"id": "CVE-2026-12345"}]}]}).encode()
    transport = FakeTransport(osv_pages=[_response(first, request_sha256="f" * 64), _response(second, second=1, request_sha256="e" * 64)])

    fetched = fetch_osv_advisory_evidence(transport, [("requests", "2.32.3")])

    assert fetched.advisories[0].vulnerability_ids == ("CVE-2026-12345",)
    assert len(fetched.source_fetches) == 2
    assert [item.response_sha256 for item in fetched.source_fetches] == [sha256(first).hexdigest(), sha256(second).hexdigest()]
    assert fetched.source_fetches[0].source == "osv-querybatch"
    assert fetched.source_fetches[1].fetched_at == "2026-12-06T16:01:00Z"
    assert fetched.source_fetches[0].request_sha256 == "f" * 64
    assert fetched.source_fetches[0].request_packages == (("requests", "2.32.3"),)
    assert transport.osv_calls[1][0]["page_token"] == "page-2"



def test_osv_alias_acquisition_records_every_detail_response():
    ghsa = b'{"id":"GHSA-abcd-efgh-ijkl","aliases":["CVE-2026-12345"]}'
    pysec = b'{"id":"PYSEC-2026-123","aliases":["CVE-2026-12345"]}'
    transport = FakeTransport(osv_details={
        "GHSA-abcd-efgh-ijkl": _response(ghsa),
        "PYSEC-2026-123": _response(pysec, second=1),
    })

    fetched = fetch_osv_alias_resolution(transport, ["PYSEC-2026-123", "GHSA-abcd-efgh-ijkl"])

    assert fetched.resolution.identifiers == (
        "CVE-2026-12345", "GHSA-abcd-efgh-ijkl", "PYSEC-2026-123"
    )
    assert len(fetched.source_fetches) == 2
    assert all(item.source == "osv-vulnerability-detail" for item in fetched.source_fetches)
    assert fetched.source_fetches[1].fetched_at == "2026-12-06T16:01:00Z"
    assert transport.osv_detail_calls == ["GHSA-abcd-efgh-ijkl", "PYSEC-2026-123"]
