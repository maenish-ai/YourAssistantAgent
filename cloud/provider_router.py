"""Zero-cost provider routing foundation.

Providers are registered only after their terms and free tier have been checked.
This module does not scrape sites, create accounts, or bypass quotas.
"""
from dataclasses import dataclass
from typing import Callable, Iterable


@dataclass(frozen=True)
class Provider:
    name: str
    capability: str
    documentation_url: str
    terms_url: str
    verified_at: str
    free: bool
    automation_permitted: bool
    requires_payment: bool = False
    remaining_quota: int | None = None
    enabled: bool = False

    def eligible(self, capability: str) -> bool:
        return (
            self.enabled
            and self.capability == capability
            and self.free
            and self.automation_permitted
            and not self.requires_payment
            and (self.remaining_quota is None or self.remaining_quota > 0)
            and bool(self.name.strip())
            and bool(self.verified_at.strip())
            and self.documentation_url.startswith("https://")
            and self.terms_url.startswith("https://")
        )


class NoFreeProviderAvailable(RuntimeError):
    pass


class ProviderRouter:
    def __init__(self, providers: Iterable[Provider]):
        self.providers = tuple(providers)

    def candidates(self, capability: str) -> list[Provider]:
        return [p for p in self.providers if p.eligible(capability)]

    def execute(self, capability: str, operation: Callable[[Provider], object]) -> tuple[Provider, object]:
        """Try eligible providers once each. Never fabricate a successful artifact."""
        candidates = self.candidates(capability)
        if not candidates:
            raise NoFreeProviderAvailable(f"No verified free provider for {capability}")
        errors = []
        for provider in candidates:
            try:
                result = operation(provider)
                if result is None or result == b"" or result == "" or result == [] or result == {}:
                    raise ValueError("Provider returned no artifact")
                return provider, result
            except Exception as exc:
                errors.append(f"{provider.name}: {type(exc).__name__}")
        raise NoFreeProviderAvailable(
            f"All verified free providers failed for {capability}: " + "; ".join(errors)
        )


# Intentionally empty: no provider may be enabled without real terms,
# quota, authorization, and integration verification.
VERIFIED_PROVIDERS: tuple[Provider, ...] = ()
