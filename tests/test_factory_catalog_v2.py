from __future__ import annotations

import base64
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
from yaa_lite.factory.catalog_anchor import (
    CatalogAnchorError,
    CatalogAnchorState,
    CatalogLedgerError,
    EncryptedCatalogSequenceLedger,
    accept_catalog_v2_with_anchor,
)
from yaa_lite.factory.dependency_lock import (
    DependencyLock,
    LockedDependency,
    _lock_digest,
    create_spdx_sbom,
    evaluate_dependency_release_gate,
)
from yaa_lite.factory.trust_bundle import (
    TrustBundleError,
    accept_trust_bundle_with_anchor,
    sign_trust_bundle,
    verify_signed_catalog_v2_with_trust_bundle,
    verify_signed_trust_bundle,
)
from yaa_lite.factory.trusted_catalog import LicensePolicy

NOW = datetime.now(timezone.utc).replace(microsecond=0)
STAMP = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
EXPIRES = (NOW + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
KEY_ID = "catalog-v2-test"
ROOT_KEY_ID = "offline-root-test"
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
    assert integrated.allowed is False
    assert "anchor-accepted receipt" in integrated.blockers[0]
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


class _FakeMonotonicAnchor:
    def __init__(self):
        self.states = {}
        self.available = True

    def read(self, catalog_id):
        if not self.available:
            raise OSError("anchor unavailable")
        return self.states.get(catalog_id)

    def compare_and_set(self, catalog_id, expected, replacement):
        if not self.available:
            raise OSError("anchor unavailable")
        if self.states.get(catalog_id) != expected:
            return False
        self.states[catalog_id] = replacement
        return True


def test_v2_release_gate_requires_anchor_accepted_trust_bundle(tmp_path):
    raw, keys = _sign()
    catalog = _verify(raw, keys)
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "catalog-ledger.sqlite3", key=b"l" * 32)
    try:
        accepted = accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=anchor)
        result = evaluate_dependency_release_gate(
            _lock(), catalog=accepted, license_policy=_policy("MIT"), anchor=anchor, now=NOW
        )
        assert result.allowed is False
        assert "anchor-accepted trust bundle" in result.blockers[0]
    finally:
        ledger.close()


def test_anchor_rejects_rollback_and_same_sequence_equivocation(tmp_path):
    raw, keys = _sign()
    catalog = _verify(raw, keys)
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "ledger.sqlite3", key=b"k" * 32)
    try:
        accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=anchor)
        lower_key = Ed25519PrivateKey.generate()
        lower_raw = sign_catalog_v2(_payload(sequence=8), KEY_ID, lower_key)
        lower_public = lower_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        lower_catalog = verify_signed_catalog_v2(lower_raw, {KEY_ID: lower_public}, minimum_sequence=0, now=NOW)
        with pytest.raises(CatalogAnchorError, match="older"):
            accept_catalog_v2_with_anchor(lower_catalog, ledger=ledger, anchor=anchor)

        equivocal_key = Ed25519PrivateKey.generate()
        equivocal_payload = _payload(_package(license_expression="Apache-2.0"), sequence=catalog.sequence)
        equivocal_raw = sign_catalog_v2(equivocal_payload, KEY_ID, equivocal_key)
        equivocal_public = equivocal_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        equivocal = verify_signed_catalog_v2(equivocal_raw, {KEY_ID: equivocal_public}, minimum_sequence=0, now=NOW)
        with pytest.raises(CatalogAnchorError, match="equivocation"):
            accept_catalog_v2_with_anchor(equivocal, ledger=ledger, anchor=anchor)
    finally:
        ledger.close()


def test_anchor_missing_unavailable_and_interrupted_update_fail_closed_or_recover(tmp_path, monkeypatch):
    raw, keys = _sign()
    catalog = _verify(raw, keys)
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "ledger.sqlite3", key=b"m" * 32)
    try:
        original_cas = ledger.compare_and_set
        monkeypatch.setattr(ledger, "compare_and_set", lambda *args, **kwargs: False)
        with pytest.raises(CatalogAnchorError, match="retry exact catalog"):
            accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=anchor)
        monkeypatch.setattr(ledger, "compare_and_set", original_cas)
        recovered = accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=anchor)
        assert recovered.receipt == anchor.read(catalog.catalog_id)
        anchor.available = False
        with pytest.raises(CatalogAnchorError, match="unavailable"):
            accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=anchor)
        anchor.available = True
        anchor.states.clear()
        with pytest.raises(CatalogAnchorError, match="anchor is missing"):
            accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=anchor)
    finally:
        ledger.close()


def test_restored_old_encrypted_profile_ledger_recovers_from_independent_anchor(tmp_path):
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    keys = {KEY_ID: public}
    raw_old = sign_catalog_v2(_payload(sequence=9), KEY_ID, key)
    raw_new = sign_catalog_v2(_payload(sequence=10), KEY_ID, key)
    old_catalog = verify_signed_catalog_v2(raw_old, keys, minimum_sequence=0, now=NOW)
    new_catalog = verify_signed_catalog_v2(raw_new, keys, minimum_sequence=0, now=NOW)
    anchor = _FakeMonotonicAnchor()
    path = tmp_path / "catalog-ledger.sqlite3"
    ledger_key = b"r" * 32
    ledger = EncryptedCatalogSequenceLedger(path, key=ledger_key)
    accept_catalog_v2_with_anchor(old_catalog, ledger=ledger, anchor=anchor)
    old_profile_snapshot = path.read_bytes()
    accept_catalog_v2_with_anchor(new_catalog, ledger=ledger, anchor=anchor)
    ledger.close()
    path.write_bytes(old_profile_snapshot)
    restored = EncryptedCatalogSequenceLedger(path, key=ledger_key)
    try:
        accepted = accept_catalog_v2_with_anchor(new_catalog, ledger=restored, anchor=anchor)
        assert accepted.receipt == CatalogAnchorState(10, new_catalog.payload_sha256)
        assert restored.read(new_catalog.catalog_id) == accepted.receipt
    finally:
        restored.close()


def test_encrypted_catalog_ledger_derives_key_only_from_unlocked_app_security(tmp_path):
    from yaa_lite.security.manager import SecurityManager
    security = SecurityManager(tmp_path / "profile")
    security.setup("test-password")
    path = tmp_path / "profile" / "catalog-ledger.sqlite3"
    ledger = EncryptedCatalogSequenceLedger.from_security(path, security)
    assert ledger.read("pypi-catalog-v2") is None
    ledger.close()
    locked = SecurityManager(tmp_path / "profile")
    with pytest.raises(CatalogLedgerError, match="Unlock the application"):
        EncryptedCatalogSequenceLedger.from_security(path, locked)
    locked.unlock_with_password("test-password")
    reopened = EncryptedCatalogSequenceLedger.from_security(path, locked)
    try:
        assert reopened.read("pypi-catalog-v2") is None
    finally:
        reopened.close()


def test_anchor_rejects_malformed_state_and_non_boolean_cas_result(tmp_path):
    raw, keys = _sign()
    catalog = _verify(raw, keys)
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "ledger.sqlite3", key=b"z" * 32)
    try:
        class MalformedStateAnchor(_FakeMonotonicAnchor):
            def read(self, catalog_id):
                return {"sequence": 9, "payload_sha256": catalog.payload_sha256}

        with pytest.raises(CatalogAnchorError, match="malformed state"):
            accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=MalformedStateAnchor())

        class NonBooleanCASAnchor(_FakeMonotonicAnchor):
            def compare_and_set(self, catalog_id, expected, replacement):
                return "true"

        with pytest.raises(CatalogAnchorError, match="Concurrent"):
            accept_catalog_v2_with_anchor(catalog, ledger=ledger, anchor=NonBooleanCASAnchor())
    finally:
        ledger.close()



def _signed_trust_bundle(
    catalog_key,
    *,
    root_key=None,
    root_key_id=ROOT_KEY_ID,
    bundle_sequence=1,
    signer_key_id=KEY_ID,
    revoked_key_ids=(),
    catalog_ids=("pypi-catalog-v2",),
    signer_not_before=None,
    signer_not_after=None,
    bundle_id="pypi-catalog-trust",
    issued_at=STAMP,
    expires_at=EXPIRES,
):
    root_key = root_key or Ed25519PrivateKey.generate()
    catalog_public = catalog_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    signer_not_before = signer_not_before or (NOW - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    signer_not_after = signer_not_after or (NOW + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "schema_version": 1,
        "bundle_id": bundle_id,
        "sequence": bundle_sequence,
        "issued_at": issued_at,
        "expires_at": expires_at,
        "signers": [{
            "key_id": signer_key_id,
            "public_key": base64.b64encode(catalog_public).decode("ascii"),
            "not_before": signer_not_before,
            "not_after": signer_not_after,
            "catalog_ids": sorted(catalog_ids),
        }],
        "revoked_key_ids": sorted(revoked_key_ids),
    }
    raw = sign_trust_bundle(payload, root_key_id, root_key, now=NOW)
    root_public = root_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return raw, root_key, root_public


def _accept_trust_bundle(catalog_key, *, anchor, ledger, **kwargs):
    raw, root_key, root_public = _signed_trust_bundle(catalog_key, **kwargs)
    verified = verify_signed_trust_bundle(
        raw, {kwargs.get("root_key_id", ROOT_KEY_ID): root_public},
        minimum_sequence=0, now=NOW,
    )
    anchored = accept_trust_bundle_with_anchor(
        verified, ledger=ledger, anchor=anchor,
        root_trust_store={kwargs.get("root_key_id", ROOT_KEY_ID): root_public},
    )
    return anchored, root_key, root_public, raw


def test_v2_release_gate_requires_current_anchored_trust_bundle_and_encrypted_ledger(tmp_path):
    catalog_key = Ed25519PrivateKey.generate()
    raw = sign_catalog_v2(_payload(), KEY_ID, catalog_key)
    anchor = _FakeMonotonicAnchor()
    ledger_path = tmp_path / "catalog-ledger.sqlite3"
    ledger = EncryptedCatalogSequenceLedger(ledger_path, key=b"l" * 32)
    try:
        trust_bundle, _root_key, root_public, _bundle_raw = _accept_trust_bundle(
            catalog_key, anchor=anchor, ledger=ledger
        )
        root_store = {ROOT_KEY_ID: root_public}
        trust_bound = verify_signed_catalog_v2_with_trust_bundle(
            raw, trust_bundle, anchor=anchor, root_trust_store=root_store,
            minimum_sequence=9, now=NOW
        )
        accepted = accept_catalog_v2_with_anchor(
            trust_bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
        )
        result = evaluate_dependency_release_gate(
            _lock(), catalog=accepted, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW
        )
        assert result.allowed is True
        assert anchor.read(accepted.catalog.catalog_id) == CatalogAnchorState(
            accepted.catalog.sequence, accepted.catalog.payload_sha256
        )
        assert anchor.read(trust_bundle.anchor_id) == trust_bundle.receipt
        assert ledger.read(accepted.catalog.catalog_id) == anchor.read(accepted.catalog.catalog_id)
        assert ledger.read(trust_bundle.anchor_id) == trust_bundle.receipt
        assert b"pypi-catalog-v2" not in ledger_path.read_bytes()
        repeated = accept_catalog_v2_with_anchor(
            trust_bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
        )
        assert evaluate_dependency_release_gate(
            _lock(), catalog=repeated, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW
        ).allowed
    finally:
        ledger.close()


def test_anchor_accepted_release_gate_rejects_artifact_digest_mismatch(tmp_path):
    package = _package()
    package["artifacts"][0]["sha256"] = "c" * 64
    catalog_key = Ed25519PrivateKey.generate()
    raw = sign_catalog_v2(_payload(package), KEY_ID, catalog_key)
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "catalog-ledger.sqlite3", key=b"x" * 32)
    try:
        trust_bundle, _root_key, root_public, _bundle_raw = _accept_trust_bundle(
            catalog_key, anchor=anchor, ledger=ledger
        )
        root_store = {ROOT_KEY_ID: root_public}
        trust_bound = verify_signed_catalog_v2_with_trust_bundle(
            raw, trust_bundle, anchor=anchor, root_trust_store=root_store,
            minimum_sequence=9, now=NOW
        )
        anchored = accept_catalog_v2_with_anchor(
            trust_bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
        )
        result = evaluate_dependency_release_gate(
            _lock(), catalog=anchored, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW
        )
        assert result.allowed is False
        assert any("no unique artifact" in blocker for blocker in result.blockers)
    finally:
        ledger.close()


def test_signed_trust_bundle_requires_pinned_root_and_current_validity():
    catalog_key = Ed25519PrivateKey.generate()
    raw, _root_key, root_public = _signed_trust_bundle(catalog_key)
    verified = verify_signed_trust_bundle(
        raw, {ROOT_KEY_ID: root_public}, minimum_sequence=1, now=NOW
    )
    assert verified.bundle_id == "pypi-catalog-trust"
    assert verified.sequence == 1
    assert verified.signers[0].key_id == KEY_ID

    with pytest.raises(TrustBundleError, match="pinned root store"):
        verify_signed_trust_bundle(raw, {}, minimum_sequence=1, now=NOW)
    wrong_root = Ed25519PrivateKey.generate().public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    with pytest.raises(TrustBundleError, match="signature verification failed"):
        verify_signed_trust_bundle(raw, {ROOT_KEY_ID: wrong_root}, minimum_sequence=1, now=NOW)
    with pytest.raises(TrustBundleError, match="revoked"):
        verify_signed_trust_bundle(
            raw, {ROOT_KEY_ID: root_public}, minimum_sequence=1, now=NOW,
            revoked_root_key_ids={ROOT_KEY_ID},
        )
    with pytest.raises(TrustBundleError, match="older"):
        verify_signed_trust_bundle(raw, {ROOT_KEY_ID: root_public}, minimum_sequence=2, now=NOW)
    with pytest.raises(TrustBundleError, match="not currently valid"):
        verify_signed_trust_bundle(
            raw, {ROOT_KEY_ID: root_public}, minimum_sequence=1, now=NOW + timedelta(days=8)
        )
    with pytest.raises(TrustBundleError, match="duplicate object key"):
        verify_signed_trust_bundle(
            b'{"schema_version":1,"schema_version":1}',
            {ROOT_KEY_ID: root_public}, minimum_sequence=1, now=NOW,
        )
    envelope = json.loads(raw)
    envelope["root_key_id"] = "offline-root-alias"
    aliased = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with pytest.raises(TrustBundleError, match="signature verification failed"):
        verify_signed_trust_bundle(
            aliased, {"offline-root-alias": root_public}, minimum_sequence=1, now=NOW
        )


def test_trust_bundle_anchor_uses_namespaced_monotonic_sequence_and_rejects_equivocation(tmp_path):
    catalog_key = Ed25519PrivateKey.generate()
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "trust-ledger.sqlite3", key=b"t" * 32)
    try:
        first, root_key, first_root_public, _raw = _accept_trust_bundle(
            catalog_key, anchor=anchor, ledger=ledger, bundle_sequence=1
        )
        assert first.anchor_id == "trust-bundle:pypi-catalog-trust"
        assert anchor.read(first.anchor_id) == first.receipt
        assert ledger.read(first.anchor_id) == first.receipt

        equivocal_raw, _same_root, same_root_public = _signed_trust_bundle(
            catalog_key, root_key=root_key, bundle_sequence=1,
            revoked_key_ids=("retired-catalog-key",),
        )
        equivocal = verify_signed_trust_bundle(
            equivocal_raw, {ROOT_KEY_ID: same_root_public}, minimum_sequence=0, now=NOW
        )
        with pytest.raises(CatalogAnchorError, match="equivocation"):
            accept_trust_bundle_with_anchor(
                equivocal, ledger=ledger, anchor=anchor,
                root_trust_store={ROOT_KEY_ID: same_root_public},
            )

        replacement_root = Ed25519PrivateKey.generate()
        replacement_raw, _replacement_root, replacement_public = _signed_trust_bundle(
            catalog_key, root_key=replacement_root, bundle_sequence=1,
        )
        replacement_verified = verify_signed_trust_bundle(
            replacement_raw, {ROOT_KEY_ID: replacement_public}, minimum_sequence=0, now=NOW
        )
        with pytest.raises(CatalogAnchorError, match="equivocation"):
            accept_trust_bundle_with_anchor(
                replacement_verified, ledger=ledger, anchor=anchor,
                root_trust_store={ROOT_KEY_ID: replacement_public},
            )

        second_raw, _same_root, second_root_public = _signed_trust_bundle(
            catalog_key, root_key=root_key, bundle_sequence=2,
        )
        second = verify_signed_trust_bundle(
            second_raw, {ROOT_KEY_ID: second_root_public}, minimum_sequence=0, now=NOW
        )
        accepted_second = accept_trust_bundle_with_anchor(
            second, ledger=ledger, anchor=anchor,
            root_trust_store={ROOT_KEY_ID: second_root_public},
        )
        assert accepted_second.receipt.sequence == 2
        with pytest.raises(CatalogAnchorError, match="older"):
            accept_trust_bundle_with_anchor(
                first.bundle, ledger=ledger, anchor=anchor,
                root_trust_store={ROOT_KEY_ID: first_root_public},
            )
    finally:
        ledger.close()


def test_catalog_signer_rotation_and_emergency_revocation_block_stale_receipts(tmp_path):
    old_key = Ed25519PrivateKey.generate()
    new_key = Ed25519PrivateKey.generate()
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "rotation-ledger.sqlite3", key=b"r" * 32)
    try:
        bundle_one, root_key, root_public, _raw = _accept_trust_bundle(
            old_key, anchor=anchor, ledger=ledger, signer_key_id="catalog-v2-old"
        )
        root_store = {ROOT_KEY_ID: root_public}
        old_raw = sign_catalog_v2(_payload(sequence=9), "catalog-v2-old", old_key)
        old_bound = verify_signed_catalog_v2_with_trust_bundle(
            old_raw, bundle_one, anchor=anchor, root_trust_store=root_store,
            minimum_sequence=9, now=NOW
        )
        old_accepted = accept_catalog_v2_with_anchor(
            old_bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
        )
        assert evaluate_dependency_release_gate(
            _lock(), catalog=old_accepted, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW
        ).allowed

        bundle_two, _same_root, root_public_two, _raw_two = _accept_trust_bundle(
            new_key, anchor=anchor, ledger=ledger, root_key=root_key,
            bundle_sequence=2, signer_key_id="catalog-v2-new",
            revoked_key_ids=("catalog-v2-old",),
        )
        stale = evaluate_dependency_release_gate(
            _lock(), catalog=old_accepted, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW
        )
        assert stale.allowed is False
        assert any("trust bundle receipt is stale" in item.lower() for item in stale.blockers)
        with pytest.raises(CatalogAnchorError, match="stale"):
            verify_signed_catalog_v2_with_trust_bundle(
                old_raw, bundle_one, anchor=anchor, root_trust_store=root_store,
                minimum_sequence=9, now=NOW
            )
        with pytest.raises(CatalogAnchorError, match="stale"):
            accept_catalog_v2_with_anchor(
                old_bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
            )
        with pytest.raises(CatalogV2Error, match="revoked"):
            verify_signed_catalog_v2_with_trust_bundle(
                old_raw, bundle_two, anchor=anchor, root_trust_store={ROOT_KEY_ID: root_public_two},
                minimum_sequence=9, now=NOW
            )

        new_raw = sign_catalog_v2(_payload(sequence=10), "catalog-v2-new", new_key)
        new_bound = verify_signed_catalog_v2_with_trust_bundle(
            new_raw, bundle_two, anchor=anchor, root_trust_store={ROOT_KEY_ID: root_public_two},
            minimum_sequence=9, now=NOW
        )
        new_accepted = accept_catalog_v2_with_anchor(
            new_bound, ledger=ledger, anchor=anchor, root_trust_store={ROOT_KEY_ID: root_public_two}
        )
        current = evaluate_dependency_release_gate(
            _lock(), catalog=new_accepted, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store={ROOT_KEY_ID: root_public_two}, now=NOW
        )
        assert current.allowed is True
    finally:
        ledger.close()


def test_trust_bundle_signer_scope_and_validity_windows_are_enforced(tmp_path):
    catalog_key = Ed25519PrivateKey.generate()
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "scope-ledger.sqlite3", key=b"s" * 32)
    try:
        future_bundle, _root_key, future_root_public, _raw = _accept_trust_bundle(
            catalog_key, anchor=anchor, ledger=ledger,
            signer_not_before=(NOW + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        raw = sign_catalog_v2(_payload(), KEY_ID, catalog_key)
        with pytest.raises(TrustBundleError, match="validity is outside"):
            verify_signed_catalog_v2_with_trust_bundle(
                raw, future_bundle, anchor=anchor, root_trust_store={ROOT_KEY_ID: future_root_public},
                minimum_sequence=9, now=NOW
            )

        scope_bundle, _root_key, scope_root_public, _raw = _accept_trust_bundle(
            catalog_key, anchor=anchor, ledger=ledger, bundle_sequence=2,
            catalog_ids=("another-catalog",),
        )
        with pytest.raises(TrustBundleError, match="not authorized for this catalog"):
            verify_signed_catalog_v2_with_trust_bundle(
                raw, scope_bundle, anchor=anchor, root_trust_store={ROOT_KEY_ID: scope_root_public},
                minimum_sequence=9, now=NOW
            )
    finally:
        ledger.close()


def test_root_rotation_requires_an_out_of_band_root_pin_update(tmp_path):
    catalog_key = Ed25519PrivateKey.generate()
    old_root = Ed25519PrivateKey.generate()
    new_root = Ed25519PrivateKey.generate()
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "root-rotation-ledger.sqlite3", key=b"o" * 32)
    try:
        first_raw, _old_root, old_root_public = _signed_trust_bundle(
            catalog_key, root_key=old_root, root_key_id=ROOT_KEY_ID, bundle_sequence=1
        )
        first = verify_signed_trust_bundle(
            first_raw, {ROOT_KEY_ID: old_root_public}, minimum_sequence=1, now=NOW
        )
        accepted_first = accept_trust_bundle_with_anchor(
            first, ledger=ledger, anchor=anchor, root_trust_store={ROOT_KEY_ID: old_root_public}
        )
        assert accepted_first.receipt.sequence == 1

        second_raw, _new_root, new_root_public = _signed_trust_bundle(
            catalog_key, root_key=new_root, root_key_id="offline-root-next", bundle_sequence=2
        )
        with pytest.raises(TrustBundleError, match="pinned root store"):
            verify_signed_trust_bundle(
                second_raw, {ROOT_KEY_ID: old_root_public}, minimum_sequence=2, now=NOW
            )
        second = verify_signed_trust_bundle(
            second_raw,
            {"offline-root-next": new_root_public},
            minimum_sequence=2,
            now=NOW,
            revoked_root_key_ids={ROOT_KEY_ID},
        )
        accepted_second = accept_trust_bundle_with_anchor(
            second, ledger=ledger, anchor=anchor,
            root_trust_store={"offline-root-next": new_root_public},
            revoked_root_key_ids={ROOT_KEY_ID},
        )
        assert accepted_second.receipt.sequence == 2
        assert anchor.read(accepted_second.anchor_id) == accepted_second.receipt
    finally:
        ledger.close()


def test_release_gate_rechecks_current_root_pin_and_revocation(tmp_path):
    catalog_key = Ed25519PrivateKey.generate()
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "root-pin-ledger.sqlite3", key=b"p" * 32)
    try:
        bundle, _root_key, root_public, _raw = _accept_trust_bundle(
            catalog_key, anchor=anchor, ledger=ledger
        )
        root_store = {ROOT_KEY_ID: root_public}
        raw = sign_catalog_v2(_payload(), KEY_ID, catalog_key)
        bound = verify_signed_catalog_v2_with_trust_bundle(
            raw, bundle, anchor=anchor, root_trust_store=root_store,
            minimum_sequence=9, now=NOW,
        )
        accepted = accept_catalog_v2_with_anchor(
            bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
        )
        assert evaluate_dependency_release_gate(
            _lock(), catalog=accepted, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW,
        ).allowed

        revoked = evaluate_dependency_release_gate(
            _lock(), catalog=accepted, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, revoked_root_key_ids={ROOT_KEY_ID}, now=NOW,
        )
        assert revoked.allowed is False
        assert "root signing key has been revoked" in revoked.blockers[0]

        replaced_pin = {ROOT_KEY_ID: Ed25519PrivateKey.generate().public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )}
        changed = evaluate_dependency_release_gate(
            _lock(), catalog=accepted, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=replaced_pin, now=NOW,
        )
        assert changed.allowed is False
        assert "root pin changed" in changed.blockers[0]
    finally:
        ledger.close()


def test_release_gate_rejects_catalog_receipt_after_newer_catalog_is_anchored(tmp_path):
    catalog_key = Ed25519PrivateKey.generate()
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "catalog-current-ledger.sqlite3", key=b"c" * 32)
    try:
        bundle, _root_key, root_public, _raw = _accept_trust_bundle(
            catalog_key, anchor=anchor, ledger=ledger
        )
        root_store = {ROOT_KEY_ID: root_public}
        first_raw = sign_catalog_v2(_payload(sequence=9), KEY_ID, catalog_key)
        first_bound = verify_signed_catalog_v2_with_trust_bundle(
            first_raw, bundle, anchor=anchor, root_trust_store=root_store,
            minimum_sequence=9, now=NOW,
        )
        first = accept_catalog_v2_with_anchor(
            first_bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
        )
        second_raw = sign_catalog_v2(_payload(sequence=10), KEY_ID, catalog_key)
        second_bound = verify_signed_catalog_v2_with_trust_bundle(
            second_raw, bundle, anchor=anchor, root_trust_store=root_store,
            minimum_sequence=9, now=NOW,
        )
        second = accept_catalog_v2_with_anchor(
            second_bound, ledger=ledger, anchor=anchor, root_trust_store=root_store
        )
        stale = evaluate_dependency_release_gate(
            _lock(), catalog=first, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW,
        )
        assert stale.allowed is False
        assert "catalog receipt is stale" in stale.blockers[0].lower()
        assert evaluate_dependency_release_gate(
            _lock(), catalog=second, license_policy=_policy("MIT"), anchor=anchor,
            root_trust_store=root_store, now=NOW,
        ).allowed
    finally:
        ledger.close()


def test_trust_bundle_anchor_first_crash_recovers_only_exact_bundle(tmp_path, monkeypatch):
    catalog_key = Ed25519PrivateKey.generate()
    anchor = _FakeMonotonicAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "trust-recovery-ledger.sqlite3", key=b"z" * 32)
    try:
        raw, _root_key, root_public = _signed_trust_bundle(catalog_key)
        verified = verify_signed_trust_bundle(
            raw, {ROOT_KEY_ID: root_public}, minimum_sequence=0, now=NOW
        )
        original_cas = ledger.compare_and_set
        monkeypatch.setattr(ledger, "compare_and_set", lambda *_args: False)
        with pytest.raises(CatalogAnchorError, match="retry exact catalog/object"):
            accept_trust_bundle_with_anchor(
                verified, ledger=ledger, anchor=anchor,
                root_trust_store={ROOT_KEY_ID: root_public},
            )
        monkeypatch.setattr(ledger, "compare_and_set", original_cas)
        recovered = accept_trust_bundle_with_anchor(
            verified, ledger=ledger, anchor=anchor,
            root_trust_store={ROOT_KEY_ID: root_public},
        )
        assert anchor.read(recovered.anchor_id) == recovered.receipt
        assert ledger.read(recovered.anchor_id) == recovered.receipt
    finally:
        ledger.close()

