from datetime import datetime, timedelta, timezone

import pytest

from yaa_lite.capabilities.registry import (
    CapabilityInterface,
    CapabilityProvider,
    CapabilityRegistry,
    CostEvidence,
    CostState,
    EligibilityReason,
    ProviderNotEligibleError,
    PrivacyImpact,
    UsageGrant,
    evaluate_zero_cost,
    validate_capability_provider,
)


NOW = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)


def _grant(**changes):
    values = {
        "grant_id": "free-tier-1",
        "provider_id": "sample-provider",
        "capability_id": "translation",
        "issued_at": NOW - timedelta(days=1),
        "expires_at": NOW + timedelta(days=1),
        "remaining_units": 100,
        "unit": "characters",
    }
    values.update(changes)
    return UsageGrant(**values)


def _provider(**changes):
    values = {
        "provider_id": "sample-provider",
        "capability_id": "translation",
        "display_name": "Sample Translator",
        "publisher": "Sample Publisher",
        "interface": CapabilityInterface.API,
        "official_source_url": "https://provider.example.test/docs",
        "supported_inputs": ("text/plain",),
        "supported_outputs": ("text/plain",),
        "terms_url": "https://provider.example.test/terms",
        "privacy_url": "https://provider.example.test/privacy",
        "privacy_impact": PrivacyImpact.PROVIDER_PROCESSING,
        "cost": CostEvidence(
            state=CostState.VERIFIED_ZERO,
            source_url="https://provider.example.test/pricing",
            verified_at=NOW - timedelta(hours=1),
            valid_until=NOW + timedelta(hours=1),
        ),
    }
    values.update(changes)
    return CapabilityProvider(**values)


def test_verified_zero_cost_provider_is_eligible_with_current_evidence():
    result = evaluate_zero_cost(_provider(), now=NOW)
    assert result.eligible is True
    assert result.reason is EligibilityReason.ELIGIBLE


@pytest.mark.parametrize(
    ("state", "reason"),
    [
        (CostState.UNKNOWN, EligibilityReason.UNKNOWN_COST),
        (CostState.PAID, EligibilityReason.PAID),
    ],
)
def test_unknown_or_paid_cost_is_never_zero_cost_eligible(state, reason):
    provider = _provider(cost=CostEvidence(state=state))
    result = evaluate_zero_cost(provider, now=NOW)
    assert result.eligible is False
    assert result.reason is reason


def test_expired_cost_verification_is_rejected():
    evidence = CostEvidence(
        state=CostState.VERIFIED_ZERO,
        source_url="https://provider.example.test/pricing",
        verified_at=NOW - timedelta(days=2),
        valid_until=NOW,
    )
    assert evaluate_zero_cost(_provider(cost=evidence), now=NOW).reason is EligibilityReason.EVIDENCE_EXPIRED


def test_future_cost_verification_is_rejected():
    evidence = CostEvidence(
        state=CostState.VERIFIED_ZERO,
        source_url="https://provider.example.test/pricing",
        verified_at=NOW + timedelta(minutes=1),
        valid_until=NOW + timedelta(days=1),
    )
    assert evaluate_zero_cost(_provider(cost=evidence), now=NOW).reason is EligibilityReason.EVIDENCE_FROM_FUTURE


def test_account_or_quota_limited_provider_requires_a_current_grant():
    provider = _provider(account_required=True)
    assert evaluate_zero_cost(provider, now=NOW).reason is EligibilityReason.GRANT_REQUIRED
    provider = _provider(quota_limited=True)
    assert evaluate_zero_cost(provider, now=NOW).reason is EligibilityReason.GRANT_REQUIRED


def test_active_non_promotional_non_card_grant_is_eligible():
    provider = _provider(account_required=True, quota_limited=True,
                         cost=CostEvidence(
                             state=CostState.VERIFIED_ZERO,
                             source_url="https://provider.example.test/pricing",
                             verified_at=NOW - timedelta(hours=1),
                             valid_until=NOW + timedelta(hours=1),
                             grant=_grant(),
                         ))
    assert evaluate_zero_cost(provider, now=NOW).eligible is True


@pytest.mark.parametrize(
    ("grant", "reason"),
    [
        (_grant(expires_at=NOW), EligibilityReason.GRANT_EXPIRED),
        (_grant(issued_at=NOW + timedelta(minutes=1)), EligibilityReason.GRANT_NOT_YET_ACTIVE),
        (_grant(remaining_units=0), EligibilityReason.QUOTA_EXHAUSTED),
        (_grant(is_trial=True), EligibilityReason.TRIAL_CREDIT),
        (_grant(is_promotional=True), EligibilityReason.PROMOTIONAL_CREDIT),
        (_grant(card_required=True), EligibilityReason.CARD_REQUIRED),
        (_grant(provider_id="other-provider"), EligibilityReason.GRANT_MISMATCH),
    ],
)
def test_invalid_expired_or_non_guaranteed_grants_are_rejected(grant, reason):
    evidence = _provider().cost
    provider = _provider(account_required=True, cost=CostEvidence(
        state=evidence.state, source_url=evidence.source_url,
        verified_at=evidence.verified_at, valid_until=evidence.valid_until, grant=grant,
    ))
    result = evaluate_zero_cost(provider, now=NOW)
    assert result.eligible is False
    assert result.reason is reason


def test_card_requirement_and_automatic_paid_fallback_are_rejected():
    assert evaluate_zero_cost(_provider(payment_card_required=True), now=NOW).reason is EligibilityReason.CARD_REQUIRED
    assert evaluate_zero_cost(
        _provider(automatic_paid_fallback=True), now=NOW
    ).reason is EligibilityReason.PAID_FALLBACK_ENABLED


def test_disabled_provider_is_not_eligible():
    assert evaluate_zero_cost(_provider(enabled=False), now=NOW).reason is EligibilityReason.DISABLED


def test_registry_is_typed_deterministic_and_does_not_rank_or_execute():
    first = _provider(provider_id="zeta")
    second = _provider(provider_id="alpha")
    registry = CapabilityRegistry((first, second))
    assert [item.provider_id for item in registry.providers_for("translation")] == ["alpha", "zeta"]
    assert [item.provider_id for item in registry.eligible_zero_cost("translation", now=NOW)] == ["alpha", "zeta"]
    assert registry.evaluate("translation", "missing", now=NOW).reason is EligibilityReason.NOT_REGISTERED
    assert registry.require_zero_cost("translation", "alpha", now=NOW) == second


def test_registry_rejects_duplicate_provider_capability_pairs():
    registry = CapabilityRegistry((_provider(),))
    with pytest.raises(ValueError, match="already registered"):
        registry.register(_provider())


def test_require_zero_cost_raises_a_machine_readable_rejection():
    registry = CapabilityRegistry((_provider(cost=CostEvidence(state=CostState.UNKNOWN)),))
    with pytest.raises(ProviderNotEligibleError) as exc:
        registry.require_zero_cost("translation", "sample-provider", now=NOW)
    assert exc.value.decision.reason is EligibilityReason.UNKNOWN_COST


@pytest.mark.parametrize(
    "changes",
    [
        {"provider_id": "UpperCase"},
        {"official_source_url": "http://provider.example.test/docs"},
        {"official_source_url": "https://user:pass@provider.example.test/docs"},
        {"official_source_url": "https://provider.example.test/docs?token=secret"},
        {"supported_inputs": ("text/plain", "text/plain")},
        {"automatic_paid_fallback": 1},
        {"reliability_score": 1.1, "reliability_observations": 5},
        {"terms_url": None, "license_expression": None},
        {"license_expression": "MIT", "license_url": None},
        {"cost": CostEvidence(state=CostState.VERIFIED_ZERO)},
    ],
)
def test_provider_contract_rejects_malformed_or_ambiguous_metadata(changes):
    with pytest.raises(ValueError):
        validate_capability_provider(_provider(**changes))


def test_naive_evaluation_time_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        evaluate_zero_cost(_provider(), now=datetime(2026, 12, 8, 9, 0))


def test_provider_registry_records_privacy_license_terms_and_measured_reliability():
    provider = _provider(
        terms_url=None, license_expression="MIT",
        license_url="https://provider.example.test/license",
        privacy_impact=PrivacyImpact.LOCAL_ONLY,
        reliability_score=0.97, reliability_observations=120,
    )
    assert validate_capability_provider(provider) is provider
    assert provider.privacy_impact is PrivacyImpact.LOCAL_ONLY
    assert provider.reliability_score == 0.97
    assert provider.reliability_observations == 120


def test_registry_rejects_malformed_lookup_ids_and_naive_time_even_for_unknown_provider():
    registry = CapabilityRegistry()
    with pytest.raises(ValueError, match="normalized"):
        registry.evaluate("../translation", "sample-provider", now=NOW)
    with pytest.raises(ValueError, match="timezone-aware"):
        registry.evaluate("translation", "missing", now=datetime(2026, 12, 8, 9, 0))
