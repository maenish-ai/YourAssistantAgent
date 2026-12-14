from __future__ import annotations

import json

import pytest

from yaa_lite.factory.catalog_transport import CatalogHTTPTransport, CatalogTransportError
from yaa_lite.factory.catalog_aliases import (
    OSVAliasError,
    parse_osv_vulnerability_detail,
    resolve_osv_advisory_aliases,
    reconcile_osv_alias_evidence,
)


def test_osv_detail_parses_and_sorts_authoritative_aliases():
    raw = json.dumps({"id": "GHSA-abcd-efgh-ijkl", "aliases": ["PYSEC-2026-123", "CVE-2026-12345"]})
    detail = parse_osv_vulnerability_detail(raw, "GHSA-abcd-efgh-ijkl")
    assert detail.identifier == "GHSA-abcd-efgh-ijkl"
    assert detail.aliases == ("CVE-2026-12345", "PYSEC-2026-123")
    assert len(detail.response_sha256) == 64


def test_osv_detail_rejects_wrong_id_invalid_duplicate_and_oversized_aliases():
    with pytest.raises(OSVAliasError, match="does not match"):
        parse_osv_vulnerability_detail('{"id":"CVE-2026-12346"}', "CVE-2026-12345")
    with pytest.raises(OSVAliasError, match="unsupported alias"):
        parse_osv_vulnerability_detail(
            '{"id":"CVE-2026-12345","aliases":["https://evil.test"]}', "CVE-2026-12345"
        )
    with pytest.raises(OSVAliasError, match="duplicate aliases"):
        parse_osv_vulnerability_detail(
            '{"id":"CVE-2026-12345","aliases":["GHSA-abcd-efgh-ijkl","GHSA-abcd-efgh-ijkl"]}',
            "CVE-2026-12345",
        )
    with pytest.raises(OSVAliasError, match="too numerous"):
        parse_osv_vulnerability_detail(
            json.dumps({"id": "CVE-2026-12345", "aliases": [f"CVE-2026-{i + 10000}" for i in range(65)]}),
            "CVE-2026-12345",
        )


def test_osv_detail_rejects_duplicate_json_keys_and_invalid_utf8():
    with pytest.raises(OSVAliasError, match="duplicate object key"):
        parse_osv_vulnerability_detail(
            '{"id":"CVE-2026-12345","id":"CVE-2026-12345"}', "CVE-2026-12345"
        )
    with pytest.raises(OSVAliasError, match="UTF-8"):
        parse_osv_vulnerability_detail(b"\xff", "CVE-2026-12345")


def test_osv_alias_resolution_unions_aliases_and_preserves_each_detail_hash():
    payloads = {
        "GHSA-abcd-efgh-ijkl": '{"id":"GHSA-abcd-efgh-ijkl","aliases":["CVE-2026-12345"]}',
        "PYSEC-2026-123": '{"id":"PYSEC-2026-123","aliases":["CVE-2026-12345"]}',
    }
    requested = []

    def fetch(identifier):
        requested.append(identifier)
        return payloads[identifier]

    result = resolve_osv_advisory_aliases(["PYSEC-2026-123", "GHSA-abcd-efgh-ijkl"], fetch)
    assert result.identifiers == ("CVE-2026-12345", "GHSA-abcd-efgh-ijkl", "PYSEC-2026-123")
    assert requested == ["GHSA-abcd-efgh-ijkl", "PYSEC-2026-123"]
    assert len(result.details) == 2
    assert all(len(detail.response_sha256) == 64 for detail in result.details)


def test_osv_alias_resolution_fails_closed_if_any_detail_is_unavailable():
    def fetch(_identifier):
        raise TimeoutError("sensitive endpoint details")

    with pytest.raises(OSVAliasError, match="Could not retrieve") as exc:
        resolve_osv_advisory_aliases(["CVE-2026-12345"], fetch)
    assert "sensitive" not in str(exc.value)


def test_osv_alias_resolution_rejects_invalid_input_and_missing_fetcher():
    with pytest.raises(OSVAliasError):
        resolve_osv_advisory_aliases(["not-an-id"], lambda _identifier: "{}")
    with pytest.raises(OSVAliasError, match="fetcher is required"):
        resolve_osv_advisory_aliases(["CVE-2026-12345"], None)


class _Response:
    status_code = 200
    headers = {}

    def iter_content(self, chunk_size):
        yield b'{"id":"CVE-2026-12345","aliases":[]}'

    def close(self):
        pass


class _Session:
    def __init__(self):
        self.headers = {}
        self.trust_env = True
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return _Response()

    def close(self):
        pass


def test_osv_detail_transport_uses_fixed_endpoint_and_disables_redirects():
    session = _Session()
    response = CatalogHTTPTransport(session).fetch_osv_vulnerability("CVE-2026-12345")
    method, url, options = session.calls[0]
    assert method == "GET"
    assert url == "https://api.osv.dev/v1/vulns/CVE-2026-12345"
    assert options["allow_redirects"] is False
    assert options["verify"] is True
    assert response.body.startswith(b'{"id"')


@pytest.mark.parametrize("identifier", [
    "../../etc/passwd", "CVE-2026-1", "GHSA-invalid", "https://evil.test/CVE-2026-12345", "",
])
def test_osv_detail_transport_rejects_invalid_ids_before_network(identifier):
    session = _Session()
    with pytest.raises(CatalogTransportError):
        CatalogHTTPTransport(session).fetch_osv_vulnerability(identifier)
    assert session.calls == []


def test_cross_source_reconciliation_uses_osv_aliases_not_raw_id_equality():
    resolution = resolve_osv_advisory_aliases(
        ["GHSA-abcd-efgh-ijkl"],
        lambda identifier: '{"id":"GHSA-abcd-efgh-ijkl","aliases":["PYSEC-2026-123"]}',
    )
    result = reconcile_osv_alias_evidence(
        ["PYSEC-2026-123"], ["GHSA-abcd-efgh-ijkl"], resolution,
        pypi_complete=True, osv_complete=True,
    )
    assert result.status == "affected"
    assert result.vulnerability_ids == ("GHSA-abcd-efgh-ijkl", "PYSEC-2026-123")


def test_cross_source_reconciliation_marks_missing_detail_or_disagreement_unknown():
    empty = resolve_osv_advisory_aliases([], lambda _identifier: "{}")
    missing = reconcile_osv_alias_evidence(
        ["PYSEC-2026-123"], ["GHSA-abcd-efgh-ijkl"], empty,
        pypi_complete=True, osv_complete=True,
    )
    assert missing.status == "unknown"
    resolution = resolve_osv_advisory_aliases(
        ["GHSA-abcd-efgh-ijkl"],
        lambda identifier: '{"id":"GHSA-abcd-efgh-ijkl","aliases":["CVE-2026-12345"]}',
    )
    disagreement = reconcile_osv_alias_evidence(
        ["PYSEC-2026-123"], ["GHSA-abcd-efgh-ijkl"], resolution,
        pypi_complete=True, osv_complete=True,
    )
    assert disagreement.status == "unknown"


def test_cross_source_reconciliation_requires_complete_evidence_and_clears_only_when_both_empty():
    empty = resolve_osv_advisory_aliases([], lambda _identifier: "{}")
    clear = reconcile_osv_alias_evidence(
        [], [], empty, pypi_complete=True, osv_complete=True,
    )
    assert clear.status == "clear"
    unknown = reconcile_osv_alias_evidence(
        [], [], empty, pypi_complete=True, osv_complete=False,
    )
    assert unknown.status == "unknown"
