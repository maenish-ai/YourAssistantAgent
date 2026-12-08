"""Typed capability-provider registry and explicit zero-cost eligibility policy.

This module is intentionally offline: registration and evaluation never contact a
provider, create an account, acquire credentials, consume quota or execute code.
Official-source verification and ranking belong to later T1/T2 milestones.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import math
import re
from typing import Iterable
from urllib.parse import urlsplit


_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_IO_TYPE = re.compile(r"^[a-z0-9][a-z0-9._/+:-]{0,63}$")


class CostState(str, Enum):
    VERIFIED_ZERO = "verified_zero"
    PAID = "paid"
    UNKNOWN = "unknown"


class CapabilityInterface(str, Enum):
    API = "api"
    BROWSER = "browser"
    LOCAL = "local"
    DETERMINISTIC = "deterministic"


class PrivacyImpact(str, Enum):
    LOCAL_ONLY = "local_only"
    PROVIDER_PROCESSING = "provider_processing"
    SENSITIVE_DATA = "sensitive_data"
    UNKNOWN = "unknown"


class EligibilityReason(str, Enum):
    ELIGIBLE = "eligible"
    NOT_REGISTERED = "not_registered"
    DISABLED = "disabled"
    PAID = "paid"
    UNKNOWN_COST = "unknown_cost"
    INVALID_EVIDENCE = "invalid_evidence"
    EVIDENCE_FROM_FUTURE = "evidence_from_future"
    EVIDENCE_EXPIRED = "evidence_expired"
    PAID_FALLBACK_ENABLED = "paid_fallback_enabled"
    CARD_REQUIRED = "card_required"
    GRANT_REQUIRED = "grant_required"
    GRANT_MISMATCH = "grant_mismatch"
    GRANT_NOT_YET_ACTIVE = "grant_not_yet_active"
    GRANT_EXPIRED = "grant_expired"
    QUOTA_EXHAUSTED = "quota_exhausted"
    TRIAL_CREDIT = "trial_credit"
    PROMOTIONAL_CREDIT = "promotional_credit"


@dataclass(frozen=True)
class UsageGrant:
    """A bounded, provider-specific usage allowance; never a billing credential."""

    grant_id: str
    provider_id: str
    capability_id: str
    issued_at: datetime
    expires_at: datetime
    remaining_units: int
    unit: str
    is_trial: bool = False
    is_promotional: bool = False
    card_required: bool = False


@dataclass(frozen=True)
class CostEvidence:
    """Time-bounded evidence for the provider's current service charge state."""

    state: CostState = CostState.UNKNOWN
    source_url: str | None = None
    verified_at: datetime | None = None
    valid_until: datetime | None = None
    grant: UsageGrant | None = None


@dataclass(frozen=True)
class CapabilityProvider:
    """A reviewed provider offer for one capability, not an executable adapter."""

    provider_id: str
    capability_id: str
    display_name: str
    publisher: str
    interface: CapabilityInterface
    official_source_url: str
    supported_inputs: tuple[str, ...]
    supported_outputs: tuple[str, ...]
    cost: CostEvidence = field(default_factory=CostEvidence)
    terms_url: str | None = None
    license_expression: str | None = None
    license_url: str | None = None
    privacy_url: str | None = None
    privacy_impact: PrivacyImpact = PrivacyImpact.UNKNOWN
    reliability_score: float | None = None
    reliability_observations: int = 0
    account_required: bool = False
    quota_limited: bool = False
    payment_card_required: bool = False
    automatic_paid_fallback: bool = False
    enabled: bool = True


@dataclass(frozen=True)
class EligibilityDecision:
    provider_id: str
    capability_id: str
    eligible: bool
    reason: EligibilityReason


class ProviderNotEligibleError(ValueError):
    def __init__(self, decision: EligibilityDecision):
        self.decision = decision
        super().__init__(
            f"Provider {decision.provider_id!r} is not eligible for "
            f"{decision.capability_id!r}: {decision.reason.value}"
        )


def _is_aware(value: object) -> bool:
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() is not None
    )


def _valid_https_url(value: object) -> bool:
    if not isinstance(value, str) or not value or len(value) > 2048 or any(char.isspace() for char in value):
        return False
    try:
        parts = urlsplit(value)
        port = parts.port
        return (
            parts.scheme == "https"
            and bool(parts.hostname)
            and (port is None or port == 443)
            and parts.username is None
            and parts.password is None
            and not parts.query
            and not parts.fragment
        )
    except ValueError:
        return False


def validate_capability_provider(provider: CapabilityProvider) -> CapabilityProvider:
    """Validate the closed provider-offer schema without network access."""
    if not isinstance(provider, CapabilityProvider):
        raise ValueError("Expected a capability provider record")
    if (not isinstance(provider.provider_id, str) or not _ID.fullmatch(provider.provider_id)
            or not isinstance(provider.capability_id, str) or not _ID.fullmatch(provider.capability_id)):
        raise ValueError("Provider and capability IDs must be normalized identifiers")
    for label, value in (("display name", provider.display_name), ("publisher", provider.publisher)):
        if (not isinstance(value, str) or not value.strip() or len(value) > 160
                or "\x00" in value):
            raise ValueError(f"Provider {label} is invalid")
    if not isinstance(provider.interface, CapabilityInterface):
        raise ValueError("Provider interface is unsupported")
    if not _valid_https_url(provider.official_source_url):
        raise ValueError("Provider official source must be an HTTPS URL")
    if provider.terms_url is not None and not _valid_https_url(provider.terms_url):
        raise ValueError("Provider terms URL must be HTTPS")
    if provider.license_url is not None and not _valid_https_url(provider.license_url):
        raise ValueError("Provider license URL must be HTTPS")
    if provider.privacy_url is not None and not _valid_https_url(provider.privacy_url):
        raise ValueError("Provider privacy URL must be HTTPS")
    if provider.license_expression is not None and (
        not isinstance(provider.license_expression, str)
        or not provider.license_expression.strip()
        or len(provider.license_expression) > 256
        or "\x00" in provider.license_expression
    ):
        raise ValueError("Provider license expression is invalid")
    if provider.license_expression is not None and provider.license_url is None:
        raise ValueError("Provider license expression needs a license source URL")
    if provider.terms_url is None and provider.license_expression is None:
        raise ValueError("Provider must declare a license expression or terms URL")
    if not isinstance(provider.privacy_impact, PrivacyImpact):
        raise ValueError("Provider privacy impact must be explicit")
    if provider.reliability_score is None:
        if type(provider.reliability_observations) is not int or provider.reliability_observations != 0:
            raise ValueError("Reliability observations require a measured score")
    elif (type(provider.reliability_score) not in {int, float}
          or not math.isfinite(provider.reliability_score)
          or not 0.0 <= provider.reliability_score <= 1.0
          or type(provider.reliability_observations) is not int
          or provider.reliability_observations < 1):
        raise ValueError("Provider reliability score and observation count are invalid")
    for label, values in (("inputs", provider.supported_inputs), ("outputs", provider.supported_outputs)):
        if (not isinstance(values, tuple) or not values
                or any(not isinstance(item, str) or not _IO_TYPE.fullmatch(item) for item in values)
                or len(set(values)) != len(values)):
            raise ValueError(f"Provider supported {label} must be unique typed values")
    for label in ("account_required", "quota_limited", "payment_card_required",
                  "automatic_paid_fallback", "enabled"):
        if type(getattr(provider, label)) is not bool:
            raise ValueError(f"Provider {label} must be boolean")
    evidence = provider.cost
    if not isinstance(evidence, CostEvidence) or not isinstance(evidence.state, CostState):
        raise ValueError("Provider cost state must be explicit")
    if evidence.source_url is not None and not _valid_https_url(evidence.source_url):
        raise ValueError("Cost evidence source must be an HTTPS URL")
    if evidence.verified_at is not None and not _is_aware(evidence.verified_at):
        raise ValueError("Cost evidence verification time must be timezone-aware")
    if evidence.valid_until is not None and not _is_aware(evidence.valid_until):
        raise ValueError("Cost evidence expiry must be timezone-aware")
    if (evidence.verified_at is not None and evidence.valid_until is not None
            and evidence.valid_until <= evidence.verified_at):
        raise ValueError("Cost evidence expiry must follow verification")
    if evidence.state is CostState.VERIFIED_ZERO:
        if (not _valid_https_url(evidence.source_url)
                or not _is_aware(evidence.verified_at)
                or not _is_aware(evidence.valid_until)
                or evidence.valid_until <= evidence.verified_at):
            raise ValueError("Verified-zero cost evidence needs a valid source and bounded verification window")
    grant = evidence.grant
    if grant is not None:
        if (not isinstance(grant, UsageGrant)
                or not isinstance(grant.grant_id, str) or not _ID.fullmatch(grant.grant_id)
                or not isinstance(grant.provider_id, str) or not _ID.fullmatch(grant.provider_id)
                or not isinstance(grant.capability_id, str) or not _ID.fullmatch(grant.capability_id)
                or not _is_aware(grant.issued_at) or not _is_aware(grant.expires_at)
                or grant.expires_at <= grant.issued_at
                or type(grant.remaining_units) is not int or grant.remaining_units < 0
                or not isinstance(grant.unit, str) or not grant.unit.strip() or len(grant.unit) > 64
                or "\x00" in grant.unit):
            raise ValueError("Provider usage grant is malformed")
        for label in ("is_trial", "is_promotional", "card_required"):
            if type(getattr(grant, label)) is not bool:
                raise ValueError(f"Usage grant {label} must be boolean")
    return provider


def evaluate_zero_cost(
    provider: CapabilityProvider,
    *,
    now: datetime | None = None,
) -> EligibilityDecision:
    """Return whether a provider is safe to select under a strict zero-cost policy.

    A free trial, promotional credit, card-required allowance, stale cost evidence,
    expired/exhausted grant, unknown price or automatic paid fallback is rejected.
    The caller supplies ``now`` for deterministic tests and consistent scheduling.
    """
    validate_capability_provider(provider)
    now = datetime.now(timezone.utc) if now is None else now
    if not _is_aware(now):
        raise ValueError("Eligibility evaluation time must be timezone-aware")

    def decision(reason: EligibilityReason) -> EligibilityDecision:
        return EligibilityDecision(
            provider.provider_id, provider.capability_id,
            reason is EligibilityReason.ELIGIBLE, reason,
        )

    if not provider.enabled:
        return decision(EligibilityReason.DISABLED)
    if provider.cost.state is CostState.PAID:
        return decision(EligibilityReason.PAID)
    if provider.cost.state is CostState.UNKNOWN:
        return decision(EligibilityReason.UNKNOWN_COST)
    if provider.automatic_paid_fallback:
        return decision(EligibilityReason.PAID_FALLBACK_ENABLED)
    if provider.payment_card_required:
        return decision(EligibilityReason.CARD_REQUIRED)

    evidence = provider.cost
    if not _is_aware(evidence.verified_at) or not _is_aware(evidence.valid_until):
        return decision(EligibilityReason.INVALID_EVIDENCE)
    if evidence.verified_at > now:
        return decision(EligibilityReason.EVIDENCE_FROM_FUTURE)
    if evidence.valid_until <= now:
        return decision(EligibilityReason.EVIDENCE_EXPIRED)

    grant = evidence.grant
    if (provider.account_required or provider.quota_limited) and grant is None:
        return decision(EligibilityReason.GRANT_REQUIRED)
    if grant is not None:
        if grant.provider_id != provider.provider_id or grant.capability_id != provider.capability_id:
            return decision(EligibilityReason.GRANT_MISMATCH)
        if grant.card_required:
            return decision(EligibilityReason.CARD_REQUIRED)
        if grant.is_trial:
            return decision(EligibilityReason.TRIAL_CREDIT)
        if grant.is_promotional:
            return decision(EligibilityReason.PROMOTIONAL_CREDIT)
        if grant.issued_at > now:
            return decision(EligibilityReason.GRANT_NOT_YET_ACTIVE)
        if grant.expires_at <= now:
            return decision(EligibilityReason.GRANT_EXPIRED)
        if grant.remaining_units <= 0:
            return decision(EligibilityReason.QUOTA_EXHAUSTED)
    return decision(EligibilityReason.ELIGIBLE)


class CapabilityRegistry:
    """In-memory typed registry; no discovery, network or execution side effects."""

    def __init__(self, providers: Iterable[CapabilityProvider] = ()):
        self._providers: dict[tuple[str, str], CapabilityProvider] = {}
        for provider in providers:
            self.register(provider)

    def register(self, provider: CapabilityProvider) -> None:
        validate_capability_provider(provider)
        key = (provider.capability_id, provider.provider_id)
        if key in self._providers:
            raise ValueError("Capability provider is already registered")
        self._providers[key] = provider

    def get(self, capability_id: str, provider_id: str) -> CapabilityProvider | None:
        if (not isinstance(capability_id, str) or not _ID.fullmatch(capability_id)
                or not isinstance(provider_id, str) or not _ID.fullmatch(provider_id)):
            return None
        return self._providers.get((capability_id, provider_id))

    def providers_for(self, capability_id: str) -> tuple[CapabilityProvider, ...]:
        if not isinstance(capability_id, str) or not _ID.fullmatch(capability_id):
            return ()
        return tuple(
            self._providers[key]
            for key in sorted(self._providers)
            if key[0] == capability_id
        )

    def evaluate(
        self,
        capability_id: str,
        provider_id: str,
        *,
        now: datetime | None = None,
    ) -> EligibilityDecision:
        if (not isinstance(capability_id, str) or not _ID.fullmatch(capability_id)
                or not isinstance(provider_id, str) or not _ID.fullmatch(provider_id)):
            raise ValueError("Capability and provider lookup IDs must be normalized")
        if now is not None and not _is_aware(now):
            raise ValueError("Eligibility evaluation time must be timezone-aware")
        provider = self.get(capability_id, provider_id)
        if provider is None:
            return EligibilityDecision(
                provider_id, capability_id, False, EligibilityReason.NOT_REGISTERED
            )
        return evaluate_zero_cost(provider, now=now)

    def eligible_zero_cost(
        self,
        capability_id: str,
        *,
        now: datetime | None = None,
    ) -> tuple[CapabilityProvider, ...]:
        """Return eligible entries in stable ID order; ranking is a later T2 gate."""
        if not isinstance(capability_id, str) or not _ID.fullmatch(capability_id):
            raise ValueError("Capability lookup ID must be normalized")
        evaluation_time = datetime.now(timezone.utc) if now is None else now
        if not _is_aware(evaluation_time):
            raise ValueError("Eligibility evaluation time must be timezone-aware")
        return tuple(
            provider for provider in self.providers_for(capability_id)
            if evaluate_zero_cost(provider, now=evaluation_time).eligible
        )

    def require_zero_cost(
        self,
        capability_id: str,
        provider_id: str,
        *,
        now: datetime | None = None,
    ) -> CapabilityProvider:
        if (not isinstance(capability_id, str) or not _ID.fullmatch(capability_id)
                or not isinstance(provider_id, str) or not _ID.fullmatch(provider_id)):
            raise ValueError("Capability and provider lookup IDs must be normalized")
        if now is not None and not _is_aware(now):
            raise ValueError("Eligibility evaluation time must be timezone-aware")
        provider = self.get(capability_id, provider_id)
        if provider is None:
            raise ProviderNotEligibleError(EligibilityDecision(
                provider_id, capability_id, False, EligibilityReason.NOT_REGISTERED
            ))
        decision = evaluate_zero_cost(provider, now=now)
        if not decision.eligible:
            raise ProviderNotEligibleError(decision)
        return provider
