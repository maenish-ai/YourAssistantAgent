from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.catalog_v2 import (
    CatalogV2Error,
    build_catalog_v2_payload,
    catalog_v2_metadata_for_lock,
    evaluate_dependency_catalog_v2,
    sign_catalog_v2,
    verify_signed_catalog_v2,
)
from yaa_lite.factory.dependency_lock import (
    DependencyLock,
    LockedDependency,
    _lock_digest,
    create_spdx_sbom,
    evaluate_dependency_release_gate,
)
from yaa_lite.factory.trusted_catalog import LicensePolicy

NOW = datetime.now(timezone.utc).replace(microsecond=0)
STAMP = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
EXPIRES = (NOW + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
KEY_ID = "catalog-v2-test"
FILE_HASH = "e" * 64
META_HASH = "d" * 64
PYPI_HASH = "a" * 64
OSV_QUERY_HASH = "b" * 64
OSV_DETAIL_HASH = "c" * 64
REQUEST_HASH = "7" * 64
ARTIFACT_URL = "https://files.pythonhosted.org/packages/aa/bb/requests-2.32.3-py3-none-any.whl"


def _source(source, url, digest):
    is_query = source == "osv-querybatch"
    return {
        "source": source,
        "url": url,
        "fetched_at": STAMP,
        "response_sha256": digest,
        "server_date": None,
        "etag": None,
        "last_modified": None,
        "request_sha256": REQUEST_HASH if is_query else None,
        "request_packages": [["requests", "2.32.3"]] if is_query else [],
    }


def _package(*, pypi_ids=None, osv_ids=None, aliases=None, details_complete=True, status="clear", yanked=False, license_expression="MIT"):
    pypi_ids = [] if pypi_ids is None else pypi_ids
    osv_ids = [] if osv_ids is None else osv_ids
    aliases = [] if aliases is None else aliases
    detail_records = []
    sources = [
        _source("osv-querybatch", "https://api.osv.dev/v1/querybatch", OSV_QUERY_HASH),
        _source("pypi-core-metadata", ARTIFACT_URL + ".metadata", META_HASH),
        _source("pypi-release-json", "https://pypi.org/pypi/requests/2.32.3/json", PYPI_HASH),
    ]
    if osv_ids:
        for index, identifier in enumerate(osv_ids):
            digest = OSV_DETAIL_HASH if index == 0 else ("f" * 64)
            detail_records.append({"id": identifier, "aliases": aliases if index == 0 else [], "response_sha256": digest})
            sources.append(_source("osv-vulnerability-detail", f"https://api.osv.dev/v1/vulns/{identifier}", digest))
    sources.sort(key=lambda item: (item["source"], item["url"], item["fetched_at"], item["response_sha256"]))
    return {
        "name": "requests",
        "version": "2.32.3",
        "source_url": "https://pypi.org/project/requests/2.32.3/",
        "pypi_response_sha256": PYPI_HASH,
        "pypi_advisory_ids": pypi_ids,
        "osv_advisory_ids": osv_ids,
        "osv_details": detail_records,
        "pypi_complete": True,
        "osv_complete": True,
        "osv_details_complete": details_complete,
        "advisory_status": status,
        "advisory_checked_at": STAMP,
        "osv_query_response_sha256s": [OSV_QUERY_HASH],
        "artifacts": [{
            "filename": "requests-2.32.3-py3-none-any.whl",
            "packagetype": "bdist_wheel",
            "python_version": "py3",
            "requires_python": ">=3.8",
            "yanked": yanked,
            "url": ARTIFACT_URL,
            "sha256": FILE_HASH,
            "core_metadata_sha256": META_HASH,
            "metadata_version": "2.4",
            "license_expression": license_expression,
            "metadata_response_sha256": META_HASH,
        }],
        "source_evidence": sources,
    }


def _payload(package=None, **changes):
    value = {
        "schema_version": 2,
        "catalog_id": "pypi-catalog-v2",
        "sequence": 9,
        "issued_at": STAMP,
        "expires_at": EXPIRES,
        "packages": [_package() if package is None else package],
    }
    value.update(changes)
    return value


def _sign(payload=None):
    key = Ed25519PrivateKey.generate()
    payload = _payload() if payload is None else payload
    raw = sign_catalog_v2(payload, KEY_ID, key)
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw, {KEY_ID: public}


def _sign_unchecked(payload):
    """Create adversarially signed fixtures that a production signer must refuse."""
    import base64
    key = Ed25519PrivateKey.generate()
    signed = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    envelope = {
        "schema_version": 2,
        "key_id": KEY_ID,
        "payload": payload,
        "signature": base64.b64encode(key.sign(signed)).decode("ascii"),
    }
    raw = json.dumps(envelope, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw, {KEY_ID: public}


def _verify(raw, keys, **kwargs):
    return verify_signed_catalog_v2(raw, keys, minimum_sequence=9, now=NOW, **kwargs)


def _lock(digest=FILE_HASH):
    dependencies = (LockedDependency("requests", "2.32.3", digest),)
    manifest_digest = "1" * 64
    return DependencyLock(1, manifest_digest, dependencies, _lock_digest(manifest_digest, dependencies))


def _policy(*ids):
    return LicensePolicy("test-license-policy", frozenset(ids))


def test_valid_v2_catalog_binds_exact_distribution_and_enables_release_gate():
    raw, keys = _sign()
    catalog = _verify(raw, keys)
    matched = catalog_v2_metadata_for_lock(_lock(), catalog)
    release, artifact = matched[("requests", "2.32.3")]
    assert artifact.filename == "requests-2.32.3-py3-none-any.whl"
    assert artifact.sha256 == FILE_HASH
    assert release.advisory_status == "clear"
    result = evaluate_dependency_catalog_v2(_lock(), catalog, license_policy=_policy("MIT"))
    assert result.allowed is True
    assert result.blockers == ()
    integrated = evaluate_dependency_release_gate(_lock(), catalog=catalog, license_policy=_policy("MIT"))
    assert integrated.allowed is True
    sbom = json.loads(create_spdx_sbom(_lock(), created_at=STAMP, catalog=catalog))
    assert sbom["packages"][0]["downloadLocation"] == ARTIFACT_URL
    assert sbom["packages"][0]["licenseDeclared"] == "MIT"
    assert "Core Metadata SHA-256" in sbom["packages"][0]["sourceInfo"]


def test_v2_signature_tampering_unknown_key_and_rollback_are_rejected():
    raw, keys = _sign()
    envelope = json.loads(raw)
    envelope["payload"]["packages"][0]["artifacts"][0]["sha256"] = "9" * 64
    with pytest.raises(CatalogV2Error, match="signature verification failed"):
        _verify(json.dumps(envelope), keys)
    raw, keys = _sign()
    with pytest.raises(CatalogV2Error, match="not present"):
        _verify(raw, {})
    with pytest.raises(CatalogV2Error, match="older than"):
        verify_signed_catalog_v2(raw, keys, minimum_sequence=10, now=NOW)
    with pytest.raises(CatalogV2Error, match="revoked"):
        _verify(raw, keys, revoked_key_ids={KEY_ID})


def test_v2_rejects_missing_or_mismatched_artifact_sidecar_provenance():
    package = _package()
    package["artifacts"][0]["metadata_response_sha256"] = "9" * 64
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="does not match its advertised digest"):
        _verify(raw, keys)
    package = _package()
    package["source_evidence"] = [item for item in package["source_evidence"] if item["source"] != "pypi-core-metadata"]
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="Core Metadata source records"):
        _verify(raw, keys)


def test_v2_rejects_duplicate_artifacts_and_unsafe_source_urls():
    package = _package()
    package["artifacts"].append(dict(package["artifacts"][0]))
    package["artifacts"].sort(key=lambda item: item["filename"])
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="unique, sorted"):
        _verify(raw, keys)
    package = _package()
    package["artifacts"][0]["url"] = "https://files.pythonhosted.org.evil.test/packages/x/requests-2.32.3-py3-none-any.whl"
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="allowlist"):
        _verify(raw, keys)


def test_v2_recomputes_advisory_status_from_osv_aliases_and_fails_closed_on_unknown():
    package = _package(
        pypi_ids=["CVE-2026-12345"],
        osv_ids=["GHSA-abcd-efgh-ijkl"],
        aliases=["CVE-2026-12345"],
        status="affected",
    )
    raw, keys = _sign(_payload(package))
    catalog = _verify(raw, keys)
    result = evaluate_dependency_catalog_v2(_lock(), catalog, license_policy=_policy("MIT"))
    assert result.allowed is False
    assert any("affected" in blocker for blocker in result.blockers)

    package = _package(
        pypi_ids=["CVE-2026-12345"],
        osv_ids=["GHSA-abcd-efgh-ijkl"],
        details_complete=False,
        status="unknown",
    )
    raw, keys = _sign(_payload(package))
    catalog = _verify(raw, keys)
    result = evaluate_dependency_catalog_v2(_lock(), catalog, license_policy=_policy("MIT"))
    assert result.allowed is False
    assert any("unknown" in blocker for blocker in result.blockers)


def test_v2_blocks_yanked_artifacts_and_unapproved_license_expressions():
    package = _package(yanked=True)
    raw, keys = _sign(_payload(package))
    catalog = _verify(raw, keys)
    result = evaluate_dependency_catalog_v2(_lock(), catalog, license_policy=_policy("MIT"))
    assert result.allowed is False
    assert any("yanked" in blocker for blocker in result.blockers)

    package = _package(license_expression="GPL-3.0-only")
    raw, keys = _sign(_payload(package))
    catalog = _verify(raw, keys)
    result = evaluate_dependency_catalog_v2(_lock(), catalog, license_policy=_policy("MIT"))
    assert result.allowed is False
    assert any("not allowed" in blocker for blocker in result.blockers)


def test_v2_rejects_stale_source_evidence_and_invalid_schema_version():
    package = _package()
    package["source_evidence"][0]["fetched_at"] = (NOW - timedelta(days=8)).strftime("%Y-%m-%dT%H:%M:%SZ")
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="future-dated or stale"):
        _verify(raw, keys)
    raw, keys = _sign()
    envelope = json.loads(raw)
    envelope["schema_version"] = 1
    with pytest.raises(CatalogV2Error, match="unsupported schema"):
        _verify(json.dumps(envelope), keys)


def test_v2_payload_builder_sorts_releases_and_rejects_invalid_records():
    packages = [_package()]
    payload = build_catalog_v2_payload("pypi-catalog-v2", 9, STAMP, EXPIRES, packages)
    assert payload["schema_version"] == 2
    assert payload["packages"][0]["name"] == "requests"
    with pytest.raises(CatalogV2Error):
        build_catalog_v2_payload("bad id", 9, STAMP, EXPIRES, packages)


def test_acquisition_records_build_artifact_specific_v2_package_with_alias_provenance():
    from yaa_lite.factory.catalog_acquisition import (
        CatalogSourceFetch,
        FetchedOSVAliases,
        FetchedOSVAdvisories,
        FetchedPyPIRelease,
    )
    from yaa_lite.factory.catalog_aliases import OSVAliasDetail, OSVAliasResolution
    from yaa_lite.factory.catalog_sources import (
        OSVAdvisoryEvidence,
        PyPIArtifactEvidence,
        PyPIReleaseEvidence,
    )
    from yaa_lite.factory.catalog_v2 import catalog_v2_package_from_acquisition

    pypi_release = PyPIReleaseEvidence(
        name="requests", version="2.32.3", source_url="https://pypi.org/project/requests/2.32.3/",
        artifacts=(PyPIArtifactEvidence(
            filename="requests-2.32.3-py3-none-any.whl", packagetype="bdist_wheel", python_version="py3",
            requires_python=">=3.8", yanked=False, url=ARTIFACT_URL, sha256=FILE_HASH,
            core_metadata_sha256=META_HASH, metadata_version="2.4", license_expression="MIT",
            metadata_response_sha256=META_HASH,
        ),), vulnerability_ids=("CVE-2026-12345",), response_sha256=PYPI_HASH,
    )
    pypi_fetches = (
        CatalogSourceFetch("pypi-release-json", "https://pypi.org/pypi/requests/2.32.3/json", STAMP, None, None, None, PYPI_HASH),
        CatalogSourceFetch("pypi-core-metadata", ARTIFACT_URL + ".metadata", STAMP, None, None, None, META_HASH),
    )
    osv_query = OSVAdvisoryEvidence("requests", "2.32.3", ("GHSA-abcd-efgh-ijkl",), (OSV_QUERY_HASH,))
    osv_fetches = (CatalogSourceFetch(
        "osv-querybatch", "https://api.osv.dev/v1/querybatch", STAMP, None, None, None,
        OSV_QUERY_HASH, REQUEST_HASH, (("requests", "2.32.3"),),
    ),)
    detail = OSVAliasDetail("GHSA-abcd-efgh-ijkl", ("CVE-2026-12345",), OSV_DETAIL_HASH)
    resolution = OSVAliasResolution(("CVE-2026-12345", "GHSA-abcd-efgh-ijkl"), (detail,))
    alias_fetches = (CatalogSourceFetch(
        "osv-vulnerability-detail", "https://api.osv.dev/v1/vulns/GHSA-abcd-efgh-ijkl", STAMP, None, None, None, OSV_DETAIL_HASH,
    ),)
    record = catalog_v2_package_from_acquisition(
        FetchedPyPIRelease(pypi_release, pypi_fetches),
        FetchedOSVAdvisories((osv_query,), osv_fetches),
        FetchedOSVAliases(resolution, alias_fetches),
    )
    assert record["advisory_status"] == "affected"
    assert record["artifacts"][0]["filename"] == "requests-2.32.3-py3-none-any.whl"
    payload = build_catalog_v2_payload("pypi-catalog-v2", 9, STAMP, EXPIRES, [record])
    raw, keys = _sign(payload)
    verified = _verify(raw, keys)
    assert verified.packages[0].advisory_status == "affected"
    assert verified.packages[0].osv_details[0].aliases == ("CVE-2026-12345",)


def test_v2_malformed_nested_types_and_urls_raise_catalog_errors_not_python_type_errors():
    package = _package()
    package["artifacts"][0]["packagetype"] = []
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="artifact type"):
        _verify(raw, keys)

    package = _package()
    package["source_evidence"][0]["url"] = "https://[invalid-url"
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="allowlist"):
        _verify(raw, keys)


def test_v2_osv_response_hash_must_be_bound_to_the_exact_requested_package_scope():
    package = _package()
    query = next(item for item in package["source_evidence"] if item["source"] == "osv-querybatch")
    query["request_packages"] = [["urllib3", "2.0.0"]]
    raw, keys = _sign_unchecked(_payload(package))
    with pytest.raises(CatalogV2Error, match="OSV query provenance"):
        _verify(raw, keys)
