from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.catalog_acquisition import (
    fetch_osv_advisory_evidence,
    fetch_osv_alias_resolution,
    fetch_pypi_release_evidence,
)
from yaa_lite.factory.catalog_v2 import CatalogV2Error
from yaa_lite.factory.catalog_anchor import (
    CatalogAnchorError,
    CatalogAnchorState,
    EncryptedCatalogSequenceLedger,
)
from yaa_lite.factory import acquire_and_prepare_catalog_v2_release as public_refresh_api
from yaa_lite.factory.catalog_publisher import (
    acquire_and_prepare_catalog_v2_release,
    prepare_catalog_v2_release,
)
from yaa_lite.factory.catalog_transport import CatalogHTTPResponse, CatalogHTTPTransport
from yaa_lite.factory.trust_bundle import (
    accept_trust_bundle_with_anchor,
    sign_trust_bundle,
    verify_signed_trust_bundle,
)


NOW = datetime.now(timezone.utc).replace(microsecond=0)
STAMP = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")
EXPIRES = (NOW + timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
CATALOG_ID = "pypi-catalog-v2"
ROOT_KEY_ID = "offline-root-publisher"
SIGNER_KEY_ID = "catalog-v2-publisher"
ARTIFACT_URL = "https://files.pythonhosted.org/packages/ab/cd/requests-2.32.3-py3-none-any.whl"


class _DummySession:
    def __init__(self):
        self.headers = {}
        self.trust_env = True

    def close(self):
        pass


class _FakeTransport(CatalogHTTPTransport):
    def __init__(self, release, metadata, osv_page, vulnerability_details=None):
        super().__init__(_DummySession())
        self.release = release
        self.metadata = metadata
        self.osv_page = osv_page
        self.vulnerability_details = vulnerability_details or {}
        self.calls = []

    def fetch_pypi_release(self, name, version):
        self.calls.append(("pypi-release", name, version))
        return self.release

    def fetch_pypi_metadata(self, url):
        self.calls.append(("pypi-metadata", url))
        return self.metadata[url]

    def fetch_osv_querybatch(self, queries):
        self.calls.append(("osv-querybatch", tuple(queries)))
        return self.osv_page

    def fetch_osv_vulnerability(self, identifier):
        self.calls.append(("osv-vulnerability", identifier))
        if identifier not in self.vulnerability_details:
            raise AssertionError("Unexpected OSV vulnerability detail request")
        return self.vulnerability_details[identifier]


class _FakeAnchor:
    def __init__(self):
        self.states = {}

    def read(self, identity):
        return self.states.get(identity)

    def compare_and_set(self, identity, expected, replacement):
        if self.states.get(identity) != expected:
            return False
        self.states[identity] = replacement
        return True


def _response(body: bytes, *, request_sha256=None) -> CatalogHTTPResponse:
    return CatalogHTTPResponse(
        body=body,
        fetched_at=STAMP,
        server_date=STAMP,
        etag='"publisher-fixture"',
        last_modified=None,
        response_sha256=sha256(body).hexdigest(),
        request_sha256=request_sha256,
    )


def _fake_transport(osv_name="requests", advisory_id=None):
    metadata = (
        b"Metadata-Version: 2.6\nName: requests\nVersion: 2.32.3\n"
        b"License-Expression: MIT\n\n"
    )
    release_body = json.dumps({
        "info": {"name": "requests", "version": "2.32.3"},
        "urls": [{
            "filename": "requests-2.32.3-py3-none-any.whl",
            "packagetype": "bdist_wheel",
            "python_version": "py3",
            "requires_python": ">=3.8",
            "yanked": False,
            "url": ARTIFACT_URL,
            "digests": {"sha256": "a" * 64},
            "core-metadata": {"sha256": sha256(metadata).hexdigest()},
        }],
        "vulnerabilities": ([] if advisory_id is None else [{"id": advisory_id, "aliases": []}]),
    }, separators=(",", ":")).encode("utf-8")
    osv_vulns = [] if advisory_id is None else [{"id": advisory_id}]
    osv_body = json.dumps({"results": [{"vulns": osv_vulns}]}).encode("utf-8")
    details = {} if advisory_id is None else {
        advisory_id: _response(json.dumps({"id": advisory_id, "aliases": []}).encode("utf-8"))
    }
    return _FakeTransport(
        release=_response(release_body),
        metadata={ARTIFACT_URL + ".metadata": _response(metadata)},
        osv_page=_response(osv_body, request_sha256="f" * 64),
        vulnerability_details=details,
    )


def _acquisitions(osv_name="requests"):
    transport = _fake_transport(osv_name)
    pypi = fetch_pypi_release_evidence(transport, "requests", "2.32.3")
    osv = fetch_osv_advisory_evidence(transport, [(osv_name, "2.32.3")])
    aliases = fetch_osv_alias_resolution(transport, [])
    return pypi, osv, aliases


def _anchored_trust_bundle(signer_key, *, anchor, ledger):
    signer_public = signer_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    root_key = Ed25519PrivateKey.generate()
    payload = {
        "schema_version": 1,
        "bundle_id": "pypi-catalog-trust",
        "sequence": 1,
        "issued_at": STAMP,
        "expires_at": EXPIRES,
        "signers": [{
            "key_id": SIGNER_KEY_ID,
            "public_key": base64.b64encode(signer_public).decode("ascii"),
            "not_before": (NOW - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "not_after": (NOW + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "catalog_ids": [CATALOG_ID],
        }],
        "revoked_key_ids": [],
    }
    raw = sign_trust_bundle(payload, ROOT_KEY_ID, root_key, now=NOW)
    root_public = root_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    root_store = {ROOT_KEY_ID: root_public}
    verified = verify_signed_trust_bundle(
        raw, root_store, minimum_sequence=1, now=NOW
    )
    anchored = accept_trust_bundle_with_anchor(
        verified, ledger=ledger, anchor=anchor, root_trust_store=root_store
    )
    return anchored, root_store


def _prepare(tmp_path, *, sequence=1, osv_name="requests", signer_key=None, issued_at=STAMP):
    signer_key = signer_key or Ed25519PrivateKey.generate()
    anchor = _FakeAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "publisher-ledger.sqlite3", key=b"p" * 32)
    bundle, root_store = _anchored_trust_bundle(signer_key, anchor=anchor, ledger=ledger)
    pypi, osv, aliases = _acquisitions(osv_name=osv_name)
    try:
        release = prepare_catalog_v2_release(
            catalog_id=CATALOG_ID,
            sequence=sequence,
            issued_at=issued_at,
            expires_at=EXPIRES,
            fetched_pypi_releases=[pypi],
            fetched_osv_advisories=osv,
            fetched_osv_aliases=aliases,
            signer_key_id=SIGNER_KEY_ID,
            signer_private_key=signer_key,
            trust_bundle=bundle,
            minimum_sequence=1,
            root_trust_store=root_store,
            ledger=ledger,
            anchor=anchor,
            now=NOW,
        )
        return release, anchor, ledger, bundle, root_store, pypi, osv, aliases, signer_key
    except Exception:
        ledger.close()
        raise


def test_catalog_publisher_prepares_signed_release_from_typed_acquisition(tmp_path):
    release, anchor, ledger, bundle, root_store, pypi, osv, aliases, signer_key = _prepare(tmp_path)
    try:
        assert release.catalog_id == CATALOG_ID
        assert release.sequence == 1
        assert release.signer_key_id == SIGNER_KEY_ID
        assert release.package_count == 1
        assert release.artifact_count == 1
        assert release.source_fetch_count == 3
        assert len(release.catalog_sha256) == 64
        assert len(release.payload_sha256) == 64
        assert len(release.source_evidence_sha256) == 64
        assert release.trust_bundle_id == bundle.bundle.bundle_id
        assert release.trust_bundle_sequence == bundle.bundle.sequence
        assert release.anchored_catalog.trust_bundle == bundle
        assert anchor.read(bundle.anchor_id) == bundle.receipt
        assert anchor.read(CATALOG_ID) == release.anchored_catalog.receipt
        assert ledger.read(CATALOG_ID) == release.anchored_catalog.receipt
        repeated = prepare_catalog_v2_release(
            catalog_id=CATALOG_ID,
            sequence=1,
            issued_at=STAMP,
            expires_at=EXPIRES,
            fetched_pypi_releases=[pypi],
            fetched_osv_advisories=osv,
            fetched_osv_aliases=aliases,
            signer_key_id=SIGNER_KEY_ID,
            signer_private_key=signer_key,
            trust_bundle=bundle,
            minimum_sequence=1,
            root_trust_store=root_store,
            ledger=ledger,
            anchor=anchor,
            now=NOW,
        )
        assert repeated.catalog_sha256 == release.catalog_sha256
        assert repeated.anchored_catalog.receipt == release.anchored_catalog.receipt
    finally:
        ledger.close()


def test_catalog_publisher_rejects_wrong_signer_key_and_incomplete_osv_coverage(tmp_path):
    signer_key = Ed25519PrivateKey.generate()
    (
        release, anchor, ledger, bundle, root_store, pypi, osv, aliases, _prepared_signer
    ) = _prepare(tmp_path, signer_key=signer_key)
    try:
        with pytest.raises(CatalogV2Error, match="signature"):
            prepare_catalog_v2_release(
                catalog_id=CATALOG_ID,
                sequence=2,
                issued_at=STAMP,
                expires_at=EXPIRES,
                fetched_pypi_releases=[pypi],
                fetched_osv_advisories=osv,
                fetched_osv_aliases=aliases,
                signer_key_id=SIGNER_KEY_ID,
                signer_private_key=Ed25519PrivateKey.generate(),
                trust_bundle=bundle,
                minimum_sequence=1,
                root_trust_store=root_store,
                ledger=ledger,
                anchor=anchor,
                now=NOW,
            )
        _wrong_pypi, wrong_osv, _wrong_aliases = _acquisitions(osv_name="other-package")
        with pytest.raises(CatalogV2Error, match="exactly cover"):
            prepare_catalog_v2_release(
                catalog_id=CATALOG_ID,
                sequence=2,
                issued_at=STAMP,
                expires_at=EXPIRES,
                fetched_pypi_releases=[pypi],
                fetched_osv_advisories=wrong_osv,
                fetched_osv_aliases=aliases,
                signer_key_id=SIGNER_KEY_ID,
                signer_private_key=signer_key,
                trust_bundle=bundle,
                minimum_sequence=1,
                root_trust_store=root_store,
                ledger=ledger,
                anchor=anchor,
                now=NOW,
            )
    finally:
        ledger.close()


def test_catalog_publisher_rejects_duplicate_packages_and_anti_rollback(tmp_path):
    (
        release, anchor, ledger, bundle, root_store, pypi, osv, aliases, signer_key
    ) = _prepare(tmp_path)
    try:
        with pytest.raises(CatalogV2Error, match="duplicate PyPI"):
            prepare_catalog_v2_release(
                catalog_id=CATALOG_ID,
                sequence=2,
                issued_at=STAMP,
                expires_at=EXPIRES,
                fetched_pypi_releases=[pypi, pypi],
                fetched_osv_advisories=osv,
                fetched_osv_aliases=aliases,
                signer_key_id=SIGNER_KEY_ID,
                signer_private_key=Ed25519PrivateKey.generate(),
                trust_bundle=bundle,
                minimum_sequence=1,
                root_trust_store=root_store,
                ledger=ledger,
                anchor=anchor,
                now=NOW,
            )
        older_issued = (NOW - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with pytest.raises(CatalogAnchorError, match="equivocation"):
            prepare_catalog_v2_release(
                catalog_id=CATALOG_ID,
                sequence=1,
                issued_at=older_issued,
                expires_at=EXPIRES,
                fetched_pypi_releases=[pypi],
                fetched_osv_advisories=osv,
                fetched_osv_aliases=aliases,
                signer_key_id=SIGNER_KEY_ID,
                signer_private_key=signer_key,
                trust_bundle=bundle,
                minimum_sequence=1,
                root_trust_store=root_store,
                ledger=ledger,
                anchor=anchor,
                now=NOW,
            )
    finally:
        ledger.close()


def test_catalog_refresh_orchestrates_pypi_osv_and_anchor_acceptance(tmp_path):
    signer_key = Ed25519PrivateKey.generate()
    anchor = _FakeAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "refresh-ledger.sqlite3", key=b"r" * 32)
    bundle, root_store = _anchored_trust_bundle(signer_key, anchor=anchor, ledger=ledger)
    transport = _fake_transport()
    try:
        release = acquire_and_prepare_catalog_v2_release(
            packages=[("Requests", "2.32.3")],
            transport=transport,
            catalog_id=CATALOG_ID,
            sequence=1,
            issued_at=STAMP,
            expires_at=EXPIRES,
            signer_key_id=SIGNER_KEY_ID,
            signer_private_key=signer_key,
            trust_bundle=bundle,
            minimum_sequence=1,
            root_trust_store=root_store,
            ledger=ledger,
            anchor=anchor,
            now=NOW,
        )
        assert release.package_count == 1
        assert release.artifact_count == 1
        assert release.source_fetch_count == 3
        assert anchor.read(CATALOG_ID) == release.anchored_catalog.receipt
    finally:
        ledger.close()


def test_catalog_refresh_rejects_duplicate_normalized_identities_before_fetch(tmp_path):
    signer_key = Ed25519PrivateKey.generate()
    anchor = _FakeAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "duplicate-refresh-ledger.sqlite3", key=b"d" * 32)
    bundle, root_store = _anchored_trust_bundle(signer_key, anchor=anchor, ledger=ledger)
    transport = _fake_transport()
    try:
        with pytest.raises(CatalogV2Error, match="duplicate normalized"):
            acquire_and_prepare_catalog_v2_release(
                packages=[("Requests", "2.32.3"), ("requests", "2.32.3")],
                transport=transport,
                catalog_id=CATALOG_ID,
                sequence=1,
                issued_at=STAMP,
                expires_at=EXPIRES,
                signer_key_id=SIGNER_KEY_ID,
                signer_private_key=signer_key,
                trust_bundle=bundle,
                minimum_sequence=1,
                root_trust_store=root_store,
                ledger=ledger,
                anchor=anchor,
                now=NOW,
            )
        assert anchor.read(CATALOG_ID) is None
        assert transport.calls == []
    finally:
        ledger.close()


def test_catalog_refresh_fetches_and_reconciles_osv_alias_details(tmp_path):
    advisory_id = "GHSA-aaaa-bbbb-cccc"
    signer_key = Ed25519PrivateKey.generate()
    anchor = _FakeAnchor()
    ledger = EncryptedCatalogSequenceLedger(tmp_path / "advisory-refresh-ledger.sqlite3", key=b"a" * 32)
    bundle, root_store = _anchored_trust_bundle(signer_key, anchor=anchor, ledger=ledger)
    transport = _fake_transport(advisory_id=advisory_id)
    try:
        release = acquire_and_prepare_catalog_v2_release(
            packages=[("requests", "2.32.3")],
            transport=transport,
            catalog_id=CATALOG_ID,
            sequence=1,
            issued_at=STAMP,
            expires_at=EXPIRES,
            signer_key_id=SIGNER_KEY_ID,
            signer_private_key=signer_key,
            trust_bundle=bundle,
            minimum_sequence=1,
            root_trust_store=root_store,
            ledger=ledger,
            anchor=anchor,
            now=NOW,
        )
        package = release.anchored_catalog.catalog.packages[0]
        assert package.advisory_status == "affected"
        assert package.osv_details[0].identifier == advisory_id
        assert release.source_fetch_count == 4
    finally:
        ledger.close()


def test_catalog_refresh_orchestration_is_exported_from_factory_package():
    assert public_refresh_api is acquire_and_prepare_catalog_v2_release
