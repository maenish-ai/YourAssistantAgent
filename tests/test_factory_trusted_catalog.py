from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from yaa_lite.factory.trusted_catalog import (
    LicensePolicy,
    TrustedCatalogError,
    evaluate_dependency_catalog,
    verify_signed_catalog,
)

NOW = datetime(2026, 12, 4, 12, 0, 0, tzinfo=timezone.utc)
ISSUED = "2026-12-04T11:00:00Z"
CHECKED = "2026-12-04T10:30:00Z"
EXPIRES = "2026-12-05T11:00:00Z"
KEY_ID = "pypi-catalog-2026"


def _package(**changes):
    item = {
        "name": "requests",
        "version": "2.32.3",
        "sha256": "a" * 64,
        "registry_id": "pypi.org",
        "source_url": "https://pypi.org/project/requests/2.32.3/",
        "license_expression": "Apache-2.0 OR MIT",
        "advisory_status": "clear",
        "advisory_checked_at": CHECKED,
        "advisory_ids": [],
    }
    item.update(changes)
    return item


def _payload(packages=None, **changes):
    value = {
        "schema_version": 1,
        "catalog_id": "pypi-security-catalog",
        "sequence": 7,
        "issued_at": ISSUED,
        "expires_at": EXPIRES,
        "packages": [_package()] if packages is None else packages,
    }
    value.update(changes)
    return value


def _signed(payload=None, *, key=None):
    key = key or Ed25519PrivateKey.generate()
    payload = _payload() if payload is None else payload
    signed = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    envelope = {
        "schema_version": 1,
        "key_id": KEY_ID,
        "payload": payload,
        "signature": base64.b64encode(key.sign(signed)).decode("ascii"),
    }
    raw = json.dumps(envelope, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return raw, {KEY_ID: public}


def _lock(*dependencies):
    if not dependencies:
        dependencies = (SimpleNamespace(name="requests", version="2.32.3", sha256="a" * 64),)
    return SimpleNamespace(dependencies=tuple(dependencies), lock_sha256="b" * 64)


def _verify(raw, keys, **kwargs):
    return verify_signed_catalog(raw, keys, minimum_sequence=7, now=NOW, **kwargs)

def _license_policy():
    return LicensePolicy("permissive-v1", frozenset({"Apache-2.0", "MIT"}))


def test_valid_signed_catalog_verifies_and_allows_exact_clean_lock():
    raw, keys = _signed()
    catalog = _verify(raw, keys)
    result = evaluate_dependency_catalog(_lock(), catalog, license_policy=_license_policy())
    assert result.allowed is True
    assert result.blockers == ()
    assert result.catalog_id == "pypi-security-catalog"
    assert result.sequence == 7
    assert result.key_id == KEY_ID
    assert len(result.payload_sha256) == 64


def test_payload_tampering_invalidates_signature():
    raw, keys = _signed()
    envelope = json.loads(raw)
    envelope["payload"]["packages"][0]["license_expression"] = "GPL-3.0-only"
    with pytest.raises(TrustedCatalogError, match="signature verification failed"):
        _verify(json.dumps(envelope), keys)


def test_unknown_and_revoked_signing_keys_are_rejected():
    raw, keys = _signed()
    with pytest.raises(TrustedCatalogError, match="not present"):
        _verify(raw, {})
    with pytest.raises(TrustedCatalogError, match="revoked"):
        _verify(raw, keys, revoked_key_ids={KEY_ID})


def test_signature_must_be_canonical_base64_and_64_bytes():
    raw, keys = _signed()
    envelope = json.loads(raw)
    envelope["signature"] = "not-base64!"
    with pytest.raises(TrustedCatalogError, match="base64"):
        _verify(json.dumps(envelope), keys)
    envelope["signature"] = base64.b64encode(b"short").decode()
    with pytest.raises(TrustedCatalogError, match="64-byte"):
        _verify(json.dumps(envelope), keys)


def test_duplicate_json_keys_and_unsupported_fields_are_rejected():
    raw, keys = _signed()
    duplicate = raw.replace('"schema_version":1', '"schema_version":1,"schema_version":1', 1)
    with pytest.raises(TrustedCatalogError, match="duplicate"):
        _verify(duplicate, keys)
    envelope = json.loads(raw)
    envelope["unexpected"] = True
    with pytest.raises(TrustedCatalogError, match="envelope"):
        _verify(json.dumps(envelope), keys)


def test_catalog_expiry_future_issue_and_long_validity_are_rejected():
    raw, keys = _signed(_payload(expires_at="2026-12-04T11:59:59Z"))
    with pytest.raises(TrustedCatalogError, match="not currently valid"):
        _verify(raw, keys)
    raw, keys = _signed(_payload(issued_at="2026-12-04T13:00:00Z", expires_at="2026-12-05T13:00:00Z"))
    with pytest.raises(TrustedCatalogError, match="future"):
        _verify(raw, keys)
    raw, keys = _signed(_payload(expires_at="2027-02-01T11:00:00Z"))
    with pytest.raises(TrustedCatalogError, match="30 days"):
        _verify(raw, keys)


def test_anti_rollback_floor_is_enforced_and_must_be_explicit_integer():
    raw, keys = _signed()
    with pytest.raises(TrustedCatalogError, match="anti-rollback floor"):
        verify_signed_catalog(raw, keys, minimum_sequence=8, now=NOW)
    with pytest.raises(TrustedCatalogError, match="floor is invalid"):
        verify_signed_catalog(raw, keys, minimum_sequence=True, now=NOW)


def test_stale_or_future_advisory_data_is_rejected():
    stale = _package(advisory_checked_at="2026-11-01T10:30:00Z")
    raw, keys = _signed(_payload(packages=[stale]))
    with pytest.raises(TrustedCatalogError, match="stale"):
        _verify(raw, keys)
    future = _package(advisory_checked_at="2026-12-04T12:10:00Z")
    raw, keys = _signed(_payload(packages=[future]))
    with pytest.raises(TrustedCatalogError, match="future"):
        _verify(raw, keys)


def test_only_canonical_https_pypi_source_url_is_accepted():
    for url in (
        "http://pypi.org/project/requests/2.32.3/",
        "https://evil.example/project/requests/2.32.3/",
        "https://pypi.org.evil.example/project/requests/2.32.3/",
        "https://user@pypi.org/project/requests/2.32.3/",
        "https://pypi.org/project/other/2.32.3/",
        "https://pypi.org/project/requests/2.32.3/?next=evil",
    ):
        raw, keys = _signed(_payload(packages=[_package(source_url=url)]))
        with pytest.raises(TrustedCatalogError, match="canonical HTTPS PyPI"):
            _verify(raw, keys)


def test_invalid_spdx_expressions_and_unknown_identifiers_are_rejected():
    for expression in (
        "", "MIT AND", "OR MIT", "MIT WITH", "MIT ??? Apache-2.0",
        "(MIT OR Apache-2.0", "(MIT OR Apache-2.0) WITH Classpath-exception-2.0",
        "Use-it-after-midnight", "Apache-2.0 OR 2-BSD-Clause",
        "LicenseRef-Proprietary", "MIT WITH MIT",
    ):
        raw, keys = _signed(_payload(packages=[_package(license_expression=expression)]))
        with pytest.raises(TrustedCatalogError, match="SPDX license"):
            _verify(raw, keys)


def test_spdx_parser_normalizes_known_aliases_and_rejects_unknown_ids():
    expression = "GPL-2.0 or LGPL-2.1 and mit"
    raw, keys = _signed(_payload(packages=[_package(license_expression=expression)]))
    catalog = _verify(raw, keys)
    assert catalog.packages[0].license_expression == "GPL-2.0-only OR (LGPL-2.1-only AND MIT)"


def test_spdx_with_exception_requires_allowlisting_the_exception_too():
    expression = "GPL-2.0-or-later WITH Classpath-exception-2.0"
    raw, keys = _signed(_payload(packages=[_package(license_expression=expression)]))
    catalog = _verify(raw, keys)
    license_only = LicensePolicy("gpl-only-v1", frozenset({"GPL-2.0-or-later"}))
    assert evaluate_dependency_catalog(_lock(), catalog, license_policy=license_only).allowed is False
    full_policy = LicensePolicy(
        "gpl-exception-v1",
        frozenset({"GPL-2.0-or-later", "Classpath-exception-2.0"}),
    )
    assert evaluate_dependency_catalog(_lock(), catalog, license_policy=full_policy).allowed is True


def test_catalog_packages_must_be_sorted_and_unique_after_pep503_normalization():
    first = _package(name="a_requests", source_url="https://pypi.org/project/a-requests/2.32.3/")
    second = _package(name="requests")
    raw, keys = _signed(_payload(packages=[second, first]))
    with pytest.raises(TrustedCatalogError, match="uniquely sorted"):
        _verify(raw, keys)
    alias = _package(name="Requests", source_url="https://pypi.org/project/requests/2.32.3/")
    raw, keys = _signed(_payload(packages=[second, alias]))
    with pytest.raises(TrustedCatalogError, match="uniquely sorted"):
        _verify(raw, keys)


def test_dependency_hash_and_missing_catalog_entries_fail_closed():
    raw, keys = _signed()
    catalog = _verify(raw, keys)
    mismatch = _lock(SimpleNamespace(name="requests", version="2.32.3", sha256="c" * 64))
    result = evaluate_dependency_catalog(mismatch, catalog)
    assert result.allowed is False
    assert "anchor-accepted v2" in result.blockers[0]
    missing = _lock(SimpleNamespace(name="urllib3", version="2.2.1", sha256="d" * 64))
    result = evaluate_dependency_catalog(missing, catalog)
    assert result.allowed is False
    assert "no entry" in result.blockers[0]


def test_affected_and_unknown_advisory_statuses_block_release():
    for status, ids, expected in (
        ("affected", ["CVE-2026-12345"], "affected by CVE-2026-12345"),
        ("unknown", [], "status is unknown"),
    ):
        raw, keys = _signed(_payload(packages=[_package(advisory_status=status, advisory_ids=ids)]))
        catalog = _verify(raw, keys)
        result = evaluate_dependency_catalog(_lock(), catalog, license_policy=_license_policy())
        assert result.allowed is False
        assert expected in result.blockers[0]


def test_catalog_clear_status_cannot_hide_advisory_identifiers():
    raw, keys = _signed(_payload(packages=[_package(advisory_ids=["CVE-2026-12345"])]))
    with pytest.raises(TrustedCatalogError, match="clear advisory status"):
        _verify(raw, keys)


def test_unverified_catalog_object_cannot_authorize_dependency_metadata():
    forged = SimpleNamespace(catalog_id="forged", sequence=1, packages=())
    with pytest.raises(TrustedCatalogError, match="verified by this module"):
        evaluate_dependency_catalog(_lock(), forged)


def test_lock_rejects_pep503_equivalent_duplicate_package_names():
    raw, keys = _signed(_payload(packages=[
        _package(name="my_pkg", source_url="https://pypi.org/project/my-pkg/2.32.3/"),
        _package(name="my-pkg", source_url="https://pypi.org/project/my-pkg/2.32.4/", version="2.32.4"),
    ]))
    catalog = _verify(raw, keys)
    duplicate_lock = _lock(
        SimpleNamespace(name="my_pkg", version="2.32.3", sha256="a" * 64),
        SimpleNamespace(name="my-pkg", version="2.32.4", sha256="a" * 64),
    )
    result = evaluate_dependency_catalog(duplicate_lock, catalog)
    assert result.allowed is False
    assert "PEP 503-equivalent" in result.blockers[0]


def test_verification_requires_timezone_aware_clock_and_valid_public_key():
    raw, keys = _signed()
    with pytest.raises(TrustedCatalogError, match="timezone-aware"):
        verify_signed_catalog(raw, keys, minimum_sequence=7, now=datetime(2026, 12, 4, 12, 0, 0))
    with pytest.raises(TrustedCatalogError, match="not present"):
        _verify(raw, {KEY_ID: b"short"})


def test_catalog_size_and_input_type_are_bounded():
    with pytest.raises(TrustedCatalogError, match="maximum size"):
        verify_signed_catalog(b" " * (1024 * 1024 + 1), {}, minimum_sequence=1, now=NOW)
    with pytest.raises(TrustedCatalogError, match="UTF-8 bytes or text"):
        verify_signed_catalog(object(), {}, minimum_sequence=1, now=NOW)


def test_release_gate_requires_explicit_license_policy_and_blocks_disallowed_ids():
    raw, keys = _signed()
    catalog = _verify(raw, keys)
    missing_policy = evaluate_dependency_catalog(_lock(), catalog)
    assert missing_policy.allowed is False
    assert "explicit license policy is required" in missing_policy.blockers[0]

    gpl = _package(license_expression="GPL-3.0-only")
    raw, keys = _signed(_payload(packages=[gpl]))
    catalog = _verify(raw, keys)
    blocked = evaluate_dependency_catalog(_lock(), catalog, license_policy=_license_policy())
    assert blocked.allowed is False
    assert "GPL-3.0-only" in blocked.blockers[0]


def test_license_policy_must_be_explicit_and_well_formed():
    with pytest.raises(TrustedCatalogError, match="non-empty allowlist"):
        LicensePolicy("empty-v1", frozenset())
    with pytest.raises(TrustedCatalogError, match="invalid or unsupported SPDX identifier"):
        LicensePolicy("bad-v1", frozenset({"MIT", "OR"}))
    with pytest.raises(TrustedCatalogError, match="invalid or unsupported SPDX identifier"):
        LicensePolicy("unknown-v1", frozenset({"Use-it-after-midnight"}))


def _real_dependency_lock():
    from yaa_lite.factory.contract import parse_manifest
    from yaa_lite.factory.dependency_lock import create_dependency_lock

    payload = {
        "schema_version": 1,
        "project_id": "catalog_demo",
        "template_id": "python_cli",
        "template_version": "1.0.0",
        "template_sha256": "f" * 64,
        "target_platforms": ["windows"],
        "runtime_profile_ids": ["windows-python-3.11"],
        "build_profile_ids": ["windows-installer-v1"],
        "requested_outputs": ["windows_installer"],
        "resource_policy_id": "standard-v1",
        "network_policy_id": "offline-v1",
        "source_files": [{"path": "main.py", "sha256": "e" * 64, "size_bytes": 1}],
        "dependencies": [{"name": "requests", "version": "2.32.3", "sha256": "a" * 64}],
        "options": {},
    }
    return create_dependency_lock(parse_manifest(json.dumps(payload)))


def test_dependency_release_gate_rejects_legacy_catalog_for_release_authorization():
    from yaa_lite.factory.dependency_lock import evaluate_dependency_release_gate

    lock = _real_dependency_lock()
    assert evaluate_dependency_release_gate(lock).allowed is False
    raw, keys = _signed()
    catalog = _verify(raw, keys)
    result = evaluate_dependency_release_gate(lock, catalog=catalog, license_policy=_license_policy())
    assert result.allowed is False
    assert "anchor-accepted v2" in result.blockers[0]
    assert result.lock_sha256 == lock.lock_sha256


def test_release_gate_blocks_catalog_digest_mismatch_and_forged_catalog():
    from yaa_lite.factory.dependency_lock import evaluate_dependency_release_gate

    lock = _real_dependency_lock()
    raw, keys = _signed(_payload(packages=[_package(sha256="c" * 64)]))
    catalog = _verify(raw, keys)
    result = evaluate_dependency_release_gate(lock, catalog=catalog, license_policy=_license_policy())
    assert result.allowed is False
    assert "digest does not match" in result.blockers[0]
    forged = SimpleNamespace(catalog_id="fake", sequence=7, packages=())
    result = evaluate_dependency_release_gate(lock, catalog=forged)
    assert result.allowed is False
    assert "verified by this module" in result.blockers[0]


def test_spdx_uses_signed_catalog_metadata_without_hiding_advisory_findings():
    from yaa_lite.factory.dependency_lock import create_spdx_sbom, evaluate_dependency_release_gate

    lock = _real_dependency_lock()
    affected = _package(advisory_status="affected", advisory_ids=["CVE-2026-12345"])
    raw, keys = _signed(_payload(packages=[affected]))
    catalog = _verify(raw, keys)
    sbom = json.loads(create_spdx_sbom(lock, created_at="2026-12-04T12:00:00Z", catalog=catalog))
    package = sbom["packages"][0]
    assert package["downloadLocation"] == "https://pypi.org/project/requests/2.32.3/"
    assert package["licenseDeclared"] == "Apache-2.0 OR MIT"
    assert "advisory status affected" in package["sourceInfo"]
    assert "CVE-2026-12345" in package["sourceInfo"]
    assert evaluate_dependency_release_gate(lock, catalog=catalog, license_policy=_license_policy()).allowed is False


def test_spdx_refuses_catalog_metadata_that_does_not_match_lock_hashes():
    from yaa_lite.factory.dependency_lock import DependencyLockError, create_spdx_sbom

    lock = _real_dependency_lock()
    raw, keys = _signed(_payload(packages=[_package(sha256="c" * 64)]))
    catalog = _verify(raw, keys)
    with pytest.raises(DependencyLockError, match="Signed catalog metadata"):
        create_spdx_sbom(lock, created_at="2026-12-04T12:00:00Z", catalog=catalog)
