from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from yaa_lite.capabilities.registry import (
    CapabilityInterface,
    CapabilityProvider,
    CostEvidence,
    CostState,
    PrivacyImpact,
)
from yaa_lite.capabilities.source_validation import (
    ProviderProvenanceError,
    RepositoryObservation,
    RepositoryRejection,
    RepositoryTrust,
    PublisherTrust,
    SourceKind,
    SourceObservation,
    SourceRejection,
    validate_provider_provenance,
    validate_repository_observation,
    validate_source_observation,
)


NOW = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
TRUST = PublisherTrust(
    publisher_id="sample-publisher",
    publisher_name="Sample Publisher",
    official_domains=("provider.example.test", "docs.provider.example.test"),
    terms_domains=("legal.example.test",),
)


def _observation(kind=SourceKind.DOCUMENTATION, url="https://docs.provider.example.test/docs", **changes):
    values = {
        "publisher_id": "sample-publisher",
        "kind": kind,
        "requested_url": url,
        "final_url": url,
        "redirect_chain": (),
        "content_type": "text/html; charset=utf-8",
        "content_length": 100,
        "content_sha256": "a" * 64,
        "retrieved_at": NOW - timedelta(hours=1),
    }
    values.update(changes)
    return SourceObservation(**values)


def _provider(**changes):
    values = {
        "provider_id": "sample-provider",
        "capability_id": "translation",
        "display_name": "Sample Translator",
        "publisher": "Sample Publisher",
        "interface": CapabilityInterface.API,
        "official_source_url": "https://docs.provider.example.test/docs",
        "supported_inputs": ("text/plain",),
        "supported_outputs": ("text/plain",),
        "cost": CostEvidence(
            state=CostState.VERIFIED_ZERO,
            source_url="https://provider.example.test/pricing",
            verified_at=NOW - timedelta(hours=1),
            valid_until=NOW + timedelta(hours=1),
        ),
        "terms_url": "https://legal.example.test/terms",
        "privacy_url": "https://legal.example.test/privacy",
        "privacy_impact": PrivacyImpact.PROVIDER_PROCESSING,
    }
    values.update(changes)
    return CapabilityProvider(**values)


def test_official_source_and_same_domain_redirect_are_verified():
    observation = _observation(
        final_url="https://provider.example.test/docs/current",
        redirect_chain=("https://provider.example.test/docs/current",),
    )
    result = validate_source_observation(observation, TRUST, now=NOW)
    assert result.trusted is True
    assert result.reason is SourceRejection.VERIFIED
    assert result.canonical_url == observation.final_url


def test_unapproved_lookalike_domain_is_rejected():
    result = validate_source_observation(
        _observation(url="https://provider.example.test.attacker.invalid/docs"), TRUST, now=NOW
    )
    assert result.reason is SourceRejection.UNAPPROVED_DOMAIN


def test_cross_domain_redirect_is_rejected():
    observation = _observation(
        final_url="https://attacker.invalid/collect",
        redirect_chain=(
            "https://provider.example.test/redirect", "https://attacker.invalid/collect"
        ),
    )
    assert validate_source_observation(observation, TRUST, now=NOW).reason is SourceRejection.CROSS_DOMAIN_REDIRECT


def test_insecure_url_and_redirect_loop_are_rejected():
    assert validate_source_observation(
        _observation(url="http://provider.example.test/docs"), TRUST, now=NOW
    ).reason is SourceRejection.INSECURE_URL
    loop = _observation(redirect_chain=("https://provider.example.test/docs",))
    assert validate_source_observation(loop, TRUST, now=NOW).reason is SourceRejection.REDIRECT_LOOP


def test_unsafe_mime_oversize_and_bad_digest_are_rejected():
    assert validate_source_observation(
        _observation(content_type="application/javascript"), TRUST, now=NOW
    ).reason is SourceRejection.UNSUPPORTED_CONTENT_TYPE
    assert validate_source_observation(
        _observation(content_length=2_000_001), TRUST, now=NOW
    ).reason is SourceRejection.CONTENT_TOO_LARGE
    assert validate_source_observation(
        _observation(content_sha256="not-a-digest"), TRUST, now=NOW
    ).reason is SourceRejection.INVALID_DIGEST


def test_stale_future_and_wrong_publisher_observations_are_rejected():
    stale = _observation(retrieved_at=NOW - timedelta(days=8))
    future = _observation(retrieved_at=NOW + timedelta(minutes=1))
    wrong_publisher = _observation(publisher_id="different-publisher")
    assert validate_source_observation(stale, TRUST, now=NOW).reason is SourceRejection.STALE_OBSERVATION
    assert validate_source_observation(future, TRUST, now=NOW).reason is SourceRejection.FUTURE_OBSERVATION
    assert validate_source_observation(wrong_publisher, TRUST, now=NOW).reason is SourceRejection.PUBLISHER_MISMATCH


def test_redirect_count_is_bounded():
    chain = tuple(f"https://provider.example.test/docs/{i}" for i in range(6))
    result = validate_source_observation(
        _observation(final_url="https://provider.example.test/docs/final", redirect_chain=chain),
        TRUST, now=NOW,
    )
    assert result.reason is SourceRejection.TOO_MANY_REDIRECTS


def test_provider_requires_verified_docs_pricing_terms_and_privacy_sources():
    provider = _provider()
    observations = (
        _observation(),
        _observation(SourceKind.PRICING, "https://provider.example.test/pricing"),
        _observation(SourceKind.TERMS, "https://legal.example.test/terms"),
        _observation(SourceKind.PRIVACY, "https://legal.example.test/privacy"),
    )
    results = validate_provider_provenance(provider, TRUST, observations, now=NOW)
    assert len(results) == 4
    assert all(result.trusted for result in results)


def test_provider_provenance_rejects_missing_privacy_or_pricing_evidence():
    provider = _provider()
    docs_and_terms = (
        _observation(),
        _observation(SourceKind.TERMS, "https://legal.example.test/terms"),
    )
    with pytest.raises(ProviderProvenanceError) as exc:
        validate_provider_provenance(provider, TRUST, docs_and_terms, now=NOW)
    assert exc.value.reason is SourceRejection.MISSING_EVIDENCE


def test_provider_provenance_rejects_untrusted_source_even_if_other_sources_are_valid():
    provider = _provider()
    observations = (
        _observation(),
        _observation(SourceKind.PRICING, "https://attacker.invalid/pricing"),
        _observation(SourceKind.TERMS, "https://legal.example.test/terms"),
        _observation(SourceKind.PRIVACY, "https://legal.example.test/privacy"),
    )
    with pytest.raises(ProviderProvenanceError) as exc:
        validate_provider_provenance(provider, TRUST, observations, now=NOW)
    assert exc.value.reason is SourceRejection.UNAPPROVED_DOMAIN


def test_license_only_provider_requires_a_license_observation():
    provider = _provider(
        terms_url=None,
        license_expression="MIT",
        license_url="https://legal.example.test/license",
    )
    observations = (
        _observation(),
        _observation(SourceKind.PRICING, "https://provider.example.test/pricing"),
        _observation(SourceKind.LICENSE, "https://legal.example.test/license"),
        _observation(SourceKind.PRIVACY, "https://legal.example.test/privacy"),
    )
    assert all(item.trusted for item in validate_provider_provenance(provider, TRUST, observations, now=NOW))


def test_url_credentials_and_query_parameters_are_rejected():
    for url in (
        "https://user:pass@provider.example.test/docs",
        "https://provider.example.test/docs?token=secret",
        "https://provider.example.test/docs\x7f",
        "https://provider.example.test/docs\x01",
    ):
        result = validate_source_observation(_observation(url=url), TRUST, now=NOW)
        assert result.reason is SourceRejection.INSECURE_URL


def test_duplicate_source_observation_and_missing_privacy_url_are_rejected():
    provider = _provider()
    duplicate = _observation()
    observations = (
        duplicate,
        duplicate,
        _observation(SourceKind.PRICING, "https://provider.example.test/pricing"),
        _observation(SourceKind.TERMS, "https://legal.example.test/terms"),
        _observation(SourceKind.PRIVACY, "https://legal.example.test/privacy"),
    )
    with pytest.raises(ValueError, match="Duplicate source observation"):
        validate_provider_provenance(provider, TRUST, observations, now=NOW)
    with pytest.raises(ProviderProvenanceError) as exc:
        validate_provider_provenance(_provider(privacy_url=None), TRUST, (
            _observation(),
            _observation(SourceKind.PRICING, "https://provider.example.test/pricing"),
            _observation(SourceKind.TERMS, "https://legal.example.test/terms"),
        ), now=NOW)
    assert exc.value.reason is SourceRejection.MISSING_EVIDENCE


def test_subdomains_must_be_explicitly_allowlisted():
    result = validate_source_observation(
        _observation(url="https://uploads.provider.example.test/docs"), TRUST, now=NOW
    )
    assert result.reason is SourceRejection.UNAPPROVED_DOMAIN


def test_nonstandard_https_ports_are_not_trusted_as_official_sources():
    result = validate_source_observation(
        _observation(url="https://provider.example.test:8443/docs"), TRUST, now=NOW
    )
    assert result.reason is SourceRejection.INSECURE_URL


def test_source_observation_from_bytes_hashes_and_discards_the_body():
    body = b"provider documentation response"
    observation = SourceObservation.from_bytes(
        publisher_id="sample-publisher", kind=SourceKind.DOCUMENTATION,
        requested_url="https://docs.provider.example.test/docs",
        final_url="https://docs.provider.example.test/docs", redirect_chain=(),
        content_type="text/plain", content=body, retrieved_at=NOW,
    )
    assert observation.content_length == len(body)
    assert observation.content_sha256 == hashlib.sha256(body).hexdigest()
    assert not hasattr(observation, "content")
    with pytest.raises(ValueError, match="size bound"):
        SourceObservation.from_bytes(
            publisher_id="sample-publisher", kind=SourceKind.DOCUMENTATION,
            requested_url="https://docs.provider.example.test/docs",
            final_url="https://docs.provider.example.test/docs", redirect_chain=(),
            content_type="text/plain", content=b"x" * 2_000_001, retrieved_at=NOW,
        )


def _repository(**changes):
    values = {
        "publisher_id": "sample-publisher",
        "repository_url": "https://github.com/sample-owner/sample-tool",
        "full_name": "sample-owner/sample-tool",
        "revision_sha": "b" * 40,
        "license_expression": "MIT",
        "dependency_lock_sha256": "c" * 64,
        "dependency_lock_revision_sha": "b" * 40,
        "resource_bytes": 5_000_000,
        "retrieved_at": NOW - timedelta(days=1),
        "owner_verified": True,
        "revision_verified": True,
        "dependency_lock_verified": True,
    }
    values.update(changes)
    return RepositoryObservation(**values)


def _repository_trust(**changes):
    values = {
        "publisher_id": "sample-publisher",
        "allowed_repositories": ("sample-owner/sample-tool",),
        "approved_licenses": ("MIT", "Apache-2.0"),
        "allowed_hosts": ("github.com",),
        "max_resource_bytes": 10_000_000,
        "max_age": timedelta(days=30),
    }
    values.update(changes)
    return RepositoryTrust(**values)


def test_pinned_repository_with_verified_owner_license_and_dependency_hash_is_accepted():
    result = validate_repository_observation(_repository(), _repository_trust(), now=NOW)
    assert result.trusted is True
    assert result.reason is RepositoryRejection.VERIFIED
    assert result.revision_sha == "b" * 40


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        (
            {"full_name": "other-owner/sample-tool", "repository_url": "https://github.com/other-owner/sample-tool"},
            RepositoryRejection.REPOSITORY_NOT_ALLOWLISTED,
        ),
        ({"revision_sha": "main"}, RepositoryRejection.REVISION_NOT_PINNED),
        ({"owner_verified": False}, RepositoryRejection.OWNER_NOT_VERIFIED),
        ({"revision_verified": False}, RepositoryRejection.REVISION_NOT_PINNED),
        ({"license_expression": "UNKNOWN"}, RepositoryRejection.LICENSE_NOT_APPROVED),
        ({"dependency_lock_sha256": "bad"}, RepositoryRejection.DEPENDENCY_INTEGRITY_MISSING),
        ({"dependency_lock_revision_sha": "d" * 40}, RepositoryRejection.DEPENDENCY_INTEGRITY_MISSING),
        ({"dependency_lock_verified": False}, RepositoryRejection.DEPENDENCY_INTEGRITY_MISSING),
        ({"resource_bytes": 10_000_001}, RepositoryRejection.RESOURCE_LIMIT),
        ({"retrieved_at": NOW - timedelta(days=31)}, RepositoryRejection.STALE_OBSERVATION),
        ({"retrieved_at": NOW + timedelta(minutes=1)}, RepositoryRejection.FUTURE_OBSERVATION),
        (
            {"repository_url": "https://github.com.evil.invalid/sample-owner/sample-tool"},
            RepositoryRejection.UNAPPROVED_HOST,
        ),
    ],
)
def test_repository_provenance_rejects_unpinned_untrusted_or_unsafe_metadata(changes, reason):
    result = validate_repository_observation(_repository(**changes), _repository_trust(), now=NOW)
    assert result.trusted is False
    assert result.reason is reason


def test_repository_url_and_metadata_must_match_exact_allowlisted_identity():
    result = validate_repository_observation(
        _repository(repository_url="https://github.com/sample-owner/other-tool"),
        _repository_trust(), now=NOW,
    )
    assert result.reason is RepositoryRejection.REPOSITORY_NOT_ALLOWLISTED


def test_repository_observation_hashes_lockfile_bytes_without_retaining_them():
    lockfile = b"package==1.2.3\n"
    observation = RepositoryObservation.from_lockfile_bytes(
        publisher_id="sample-publisher",
        repository_url="https://github.com/sample-owner/sample-tool",
        full_name="sample-owner/sample-tool", revision_sha="b" * 40,
        license_expression="MIT", lockfile_bytes=lockfile, resource_bytes=5_000_000,
        retrieved_at=NOW, owner_verified=True, revision_verified=True,
    )
    assert observation.dependency_lock_sha256 == hashlib.sha256(lockfile).hexdigest()
    assert observation.dependency_lock_verified is True
    assert not hasattr(observation, "lockfile_bytes")
    with pytest.raises(ValueError, match="size bound"):
        RepositoryObservation.from_lockfile_bytes(
            publisher_id="sample-publisher",
            repository_url="https://github.com/sample-owner/sample-tool",
            full_name="sample-owner/sample-tool", revision_sha="b" * 40,
            license_expression="MIT", lockfile_bytes=b"x" * 2_000_001,
            resource_bytes=5_000_000, retrieved_at=NOW,
            owner_verified=True, revision_verified=True,
        )
