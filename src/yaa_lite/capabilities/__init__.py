"""Typed, fail-closed capability discovery and zero-cost eligibility contracts."""

from .registry import (
    CapabilityInterface,
    CapabilityProvider,
    CapabilityRegistry,
    CostEvidence,
    CostState,
    EligibilityDecision,
    EligibilityReason,
    PrivacyImpact,
    ProviderNotEligibleError,
    UsageGrant,
    evaluate_zero_cost,
    validate_capability_provider,
)

__all__ = [
    "CapabilityInterface",
    "CapabilityProvider",
    "CapabilityRegistry",
    "CostEvidence",
    "CostState",
    "EligibilityDecision",
    "EligibilityReason",
    "PrivacyImpact",
    "ProviderNotEligibleError",
    "UsageGrant",
    "evaluate_zero_cost",
    "validate_capability_provider",
]
