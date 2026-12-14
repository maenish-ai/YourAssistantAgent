from __future__ import annotations

from hashlib import sha256
import json

import pytest

from yaa_lite.factory.catalog_sources import (
    CatalogSourceError,
    collect_osv_advisories,
    match_pypi_artifact,
    parse_osv_querybatch_page,
    parse_pypi_release_evidence,
    reconcile_advisory_evidence,
)


PROJECT = "requests"
VERSION = "2.32.3"


def _metadata(*, name=PROJECT, version=VERSION, license_expression="MIT", metadata_version="2.6", extra=""):
    return (
        f"Metadata-Version: {metadata_version}\n"
        f"Name: {name}\n"
        f"Version: {version}\n"
        f"{extra}"
        f"License-Expression: {license_expression}\n\n"
    ).encode("utf-8")


def _artifact(filename, metadata, *, license_hash=None, digest_char="a", yanked=False, url=None):
    artifact_url = url or f"https://files.pythonhosted.org/packages/ab/cd/{filename}"
    return {
        "filename": filename,
        "packagetype": "bdist_wheel" if filename.endswith(".whl") else "sdist",
        "python_version": "py3" if filename.endswith(".whl") else "source",
        "requires_python": ">=3.8",
        "yanked": yanked,
        "url": artifact_url,
        "digests": {"sha256": digest_char * 64},
        "core-metadata": {"sha256": license_hash or sha256(metadata).hexdigest()},
    }


def _release(files, *, vulnerabilities=None, info_name="Requests", info_version=VERSION):
    payload = {
        "info": {"name": info_name, "version": info_version, "license": "DO NOT TRUST PROJECT LICENSE"},
        "urls": files,
        "vulnerabilities": [] if vulnerabilities is None else vulnerabilities,
    }
    return json.dumps(payload, separators=(",", ":"))


def _parse(raw, metadata_by_url):
    return parse_pypi_release_evidence(
        PROJECT,
        VERSION,
        raw,
        lambda url: metadata_by_url[url],
    )


def test_pypi_release_keeps_artifact_specific_license_and_hash_metadata():
    wheel_meta = _metadata(license_expression="MIT")
    source_meta = _metadata(license_expression="Apache-2.0")
    wheel = _artifact("requests-2.32.3-py3-none-any.whl", wheel_meta, digest_char="a")
    source = _artifact("requests-2.32.3.tar.gz", source_meta, digest_char="b")
    raw = _release([source, wheel])
    metadata = {wheel["url"] + ".metadata": wheel_meta, source["url"] + ".metadata": source_meta}

    release = _parse(raw, metadata)

    assert release.name == "requests"
    assert release.version == VERSION
    assert release.source_url == f"https://pypi.org/project/requests/{VERSION}/"
    assert [item.filename for item in release.artifacts] == sorted([wheel["filename"], source["filename"]])
    licenses = {item.filename: item.license_expression for item in release.artifacts}
    assert licenses[wheel["filename"]] == "MIT"
    assert licenses[source["filename"]] == "Apache-2.0"
    assert all(len(item.sha256) == 64 and len(item.core_metadata_sha256) == 64 for item in release.artifacts)
    assert len(release.response_sha256) == 64
    assert release.vulnerability_ids == ()


def test_pypi_sidecar_digest_mismatch_is_rejected_before_metadata_is_used():
    metadata = _metadata()
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", metadata, license_hash="f" * 64)
    with pytest.raises(CatalogSourceError, match="sidecar SHA-256"):
        _parse(_release([artifact]), {artifact["url"] + ".metadata": metadata})


def test_missing_core_metadata_sidecar_fails_closed():
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", _metadata())
    artifact["core-metadata"] = False
    with pytest.raises(CatalogSourceError, match="no verifiable Core Metadata"):
        _parse(_release([artifact]), {})


def test_legacy_license_header_does_not_substitute_for_license_expression():
    metadata = (
        f"Metadata-Version: 2.6\nName: {PROJECT}\nVersion: {VERSION}\n"
        "License: MIT\n\n"
    ).encode()
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", metadata)
    with pytest.raises(CatalogSourceError, match="License-Expression"):
        _parse(_release([artifact]), {artifact["url"] + ".metadata": metadata})


@pytest.mark.parametrize(
    "metadata, message",
    [
        (_metadata(name="other"), "Name or Version"),
        (_metadata(version="9.9.9"), "Name or Version"),
        (_metadata(metadata_version="2.3"), "version is unsupported"),
        (_metadata(license_expression="LicenseRef-Unknown"), "License-Expression"),
        (_metadata(extra="License-Expression: MIT\n", license_expression="Apache-2.0"), "exactly one License-Expression"),
    ],
)
def test_invalid_core_metadata_identity_version_or_license_is_rejected(metadata, message):
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", metadata)
    with pytest.raises(CatalogSourceError, match=message):
        _parse(_release([artifact]), {artifact["url"] + ".metadata": metadata})


def test_artifact_url_must_be_exact_https_files_host_and_filename():
    metadata = _metadata()
    for url in (
        "http://files.pythonhosted.org/packages/requests-2.32.3.whl",
        "https://files.pythonhosted.org.evil.example/packages/requests-2.32.3.whl",
        "https://user@files.pythonhosted.org/packages/requests-2.32.3.whl",
        "https://files.pythonhosted.org:443/packages/requests-2.32.3.whl",
        "https://files.pythonhosted.org/packages/other.whl?next=evil",
        "https://files.pythonhosted.org/packages/../requests-2.32.3-py3-none-any.whl",
        "https://files.pythonhosted.org/packages/%2e%2e/requests-2.32.3-py3-none-any.whl",
    ):
        artifact = _artifact("requests-2.32.3-py3-none-any.whl", metadata, url=url)
        with pytest.raises(CatalogSourceError, match="exact HTTPS files.pythonhosted.org"):
            _parse(_release([artifact]), {url + ".metadata": metadata})


def test_artifact_url_rejects_control_characters_before_transport():
    metadata = _metadata()
    url = "https://files.pythonhosted.org/packages/ab/cd/requests-2.32.3-py3-none-any.whl\n"
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", metadata, url=url)
    with pytest.raises(CatalogSourceError, match="URL is invalid"):
        _parse(_release([artifact]), {url + ".metadata": metadata})


def test_empty_requires_python_and_overlong_versions_are_rejected():
    metadata = _metadata()
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", metadata)
    artifact["requires_python"] = ""
    with pytest.raises(CatalogSourceError, match="Requires-Python"):
        _parse(_release([artifact]), {artifact["url"] + ".metadata": metadata})
    with pytest.raises(CatalogSourceError, match="version must be exact"):
        parse_pypi_release_evidence(
            PROJECT,
            "1" * 129,
            _release([_artifact("requests-2.32.3-py3-none-any.whl", metadata)]),
            lambda _url: metadata,
        )


def test_duplicate_filename_or_digest_is_rejected_as_ambiguous():
    metadata = _metadata()
    first = _artifact("requests-2.32.3-py3-none-any.whl", metadata, digest_char="a")
    second = _artifact(
        "requests-2.32.3-py3-none-any.whl",
        metadata,
        digest_char="b",
        url="https://files.pythonhosted.org/packages/other/requests-2.32.3-py3-none-any.whl",
    )
    with pytest.raises(CatalogSourceError, match="duplicate artifact filename"):
        _parse(_release([first, second]), {
            first["url"] + ".metadata": metadata,
            second["url"] + ".metadata": metadata,
        })
    second["filename"] = "requests-2.32.3-other.whl"
    second["url"] = "https://files.pythonhosted.org/packages/other/requests-2.32.3-other.whl"
    second["digests"] = dict(first["digests"])
    with pytest.raises(CatalogSourceError, match="duplicate artifact digests"):
        _parse(_release([first, second]), {
            first["url"] + ".metadata": metadata,
            second["url"] + ".metadata": metadata,
        })


def test_lock_digest_matches_one_exact_non_yanked_distribution_artifact():
    metadata = _metadata()
    usable = _artifact("requests-2.32.3-py3-none-any.whl", metadata, digest_char="a")
    yanked = _artifact(
        "requests-2.32.3-cp311-win_amd64.whl",
        metadata,
        digest_char="b",
        url="https://files.pythonhosted.org/packages/ab/cd/requests-2.32.3-cp311-win_amd64.whl",
        yanked=True,
    )
    release = _parse(_release([usable, yanked]), {
        usable["url"] + ".metadata": metadata,
        yanked["url"] + ".metadata": metadata,
    })
    assert match_pypi_artifact(release, PROJECT, VERSION, "a" * 64).filename == usable["filename"]
    with pytest.raises(CatalogSourceError, match="yanked"):
        match_pypi_artifact(release, PROJECT, VERSION, "b" * 64)
    with pytest.raises(CatalogSourceError, match="does not identify exactly one"):
        match_pypi_artifact(release, PROJECT, VERSION, "c" * 64)
    with pytest.raises(CatalogSourceError, match="identity does not match"):
        match_pypi_artifact(release, "urllib3", VERSION, "a" * 64)


def test_yanked_status_and_pypi_vulnerability_ids_are_preserved():
    metadata = _metadata()
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", metadata, yanked=True)
    release = _parse(
        _release([artifact], vulnerabilities=[{"id": "PYSEC-2026-123", "aliases": ["CVE-2026-12345"]}]),
        {artifact["url"] + ".metadata": metadata},
    )
    assert release.artifacts[0].yanked is True
    assert release.vulnerability_ids == ("CVE-2026-12345", "PYSEC-2026-123")


def test_pypi_response_rejects_duplicate_json_keys_and_empty_artifact_list():
    duplicate = '{"info":{},"info":{},"urls":[],"vulnerabilities":[]}'
    with pytest.raises(CatalogSourceError, match="duplicate object key"):
        _parse(duplicate, {})
    with pytest.raises(CatalogSourceError, match="valid artifact list"):
        _parse(_release([]), {})


def test_osv_querybatch_parser_preserves_per_query_tokens_and_hashes():
    raw = json.dumps({
        "results": [
            {"vulns": [{"id": "GHSA-abcd-efgh-ijkl", "modified": "2026-12-01T00:00:00Z"}], "next_page_token": "next-page"},
            {"vulns": []},
        ]
    })
    results = parse_osv_querybatch_page(raw, expected_results=2)
    assert results[0].vulnerability_ids == ("GHSA-abcd-efgh-ijkl",)
    assert results[0].next_page_token == "next-page"
    assert results[1].vulnerability_ids == ()
    assert results[1].next_page_token is None
    assert results[0].response_sha256 == results[1].response_sha256


def test_osv_querybatch_parser_rejects_mismatched_count_and_bad_ids():
    with pytest.raises(CatalogSourceError, match="count does not match"):
        parse_osv_querybatch_page('{"results":[]}', expected_results=1)
    bad = json.dumps({"results": [{"vulns": [{"id": "not-an-advisory"}]}]})
    with pytest.raises(CatalogSourceError, match="unsupported vulnerability identifier"):
        parse_osv_querybatch_page(bad, expected_results=1)
    malformed_ghsa = json.dumps({"results": [{"vulns": [{"id": "GHSA-abcd"}]}]})
    with pytest.raises(CatalogSourceError, match="unsupported vulnerability identifier"):
        parse_osv_querybatch_page(malformed_ghsa, expected_results=1)
    empty_token = parse_osv_querybatch_page(
        json.dumps({"results": [{"vulns": [], "next_page_token": ""}]}), expected_results=1
    )
    assert empty_token[0].next_page_token is None


def test_osv_collector_follows_each_query_pagination_token_and_keeps_evidence():
    calls = []

    def fetch_batch(queries):
        calls.append(queries)
        if len(calls) == 1:
            return json.dumps({"results": [
                {"vulns": [{"id": "GHSA-abcd-efgh-ijkl"}], "next_page_token": "token-1"},
                {"vulns": []},
            ]})
        assert queries == [{
            "package": {"name": "requests", "ecosystem": "PyPI"},
            "version": VERSION,
            "page_token": "token-1",
        }]
        return json.dumps({"results": [{"vulns": [{"id": "CVE-2026-12345"}]}]})

    evidence = collect_osv_advisories(
        [("Requests", VERSION), ("urllib3", "2.2.1")],
        fetch_batch,
    )
    assert len(calls) == 2
    assert evidence[0].name == "requests"
    assert evidence[0].vulnerability_ids == ("CVE-2026-12345", "GHSA-abcd-efgh-ijkl")
    assert len(evidence[0].response_sha256s) == 2
    assert evidence[1].name == "urllib3"
    assert evidence[1].vulnerability_ids == ()
    assert len(evidence[1].response_sha256s) == 1


def test_osv_collector_fails_when_pagination_is_incomplete_or_source_fails():
    always_paged = lambda _queries: json.dumps({"results": [{"vulns": [], "next_page_token": "again"}]})
    with pytest.raises(CatalogSourceError, match="exceeded"):
        collect_osv_advisories([(PROJECT, VERSION)], always_paged, max_pages=1)
    with pytest.raises(CatalogSourceError, match="request failed"):
        collect_osv_advisories([(PROJECT, VERSION)], lambda _queries: (_ for _ in ()).throw(OSError("offline")))


def test_advisory_reconciliation_is_clear_only_when_both_sources_are_complete_and_empty():
    clear = reconcile_advisory_evidence([], [], pypi_complete=True, osv_complete=True)
    assert clear.status == "clear" and clear.vulnerability_ids == ()
    affected = reconcile_advisory_evidence(
        ["CVE-2026-12345"], ["CVE-2026-12345"], pypi_complete=True, osv_complete=True
    )
    assert affected.status == "affected"
    assert affected.vulnerability_ids == ("CVE-2026-12345",)
    disagreement = reconcile_advisory_evidence(
        ["CVE-2026-12345"], ["GHSA-abcd-efgh-ijkl"], pypi_complete=True, osv_complete=True
    )
    assert disagreement.status == "unknown"
    incomplete = reconcile_advisory_evidence(
        [], [], pypi_complete=True, osv_complete=False
    )
    assert incomplete.status == "unknown"


def test_advisory_reconciliation_rejects_non_boolean_completeness_flags():
    with pytest.raises(CatalogSourceError, match="must be boolean"):
        reconcile_advisory_evidence([], [], pypi_complete=1, osv_complete=True)


def test_pypi_response_and_metadata_sidecar_size_limits_are_enforced():
    with pytest.raises(CatalogSourceError, match="maximum response size"):
        parse_pypi_release_evidence(PROJECT, VERSION, b" " * (4 * 1024 * 1024 + 1), lambda _url: b"")
    oversized_metadata = b"X" * (1024 * 1024 + 1)
    artifact = _artifact("requests-2.32.3-py3-none-any.whl", oversized_metadata)
    with pytest.raises(CatalogSourceError, match="invalid or too large"):
        _parse(_release([artifact]), {artifact["url"] + ".metadata": oversized_metadata})


def test_osv_response_size_limit_and_invalid_fetcher_configuration_are_rejected():
    with pytest.raises(CatalogSourceError, match="maximum response size"):
        parse_osv_querybatch_page(b" " * (4 * 1024 * 1024 + 1), expected_results=1)
    with pytest.raises(CatalogSourceError, match="fetcher is required"):
        parse_pypi_release_evidence(PROJECT, VERSION, _release([]), None)
    with pytest.raises(CatalogSourceError, match="page limit is invalid"):
        collect_osv_advisories([(PROJECT, VERSION)], lambda _queries: b"{}", max_pages=0)


def test_osv_collector_rejects_duplicate_package_identities_before_fetching():
    calls = []
    with pytest.raises(CatalogSourceError, match="duplicate package/version"):
        collect_osv_advisories(
            [("Requests", VERSION), ("requests", VERSION)],
            lambda queries: calls.append(queries) or b"{}",
        )
    assert calls == []
