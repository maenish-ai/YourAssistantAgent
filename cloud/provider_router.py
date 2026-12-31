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


CLASSIC = Provider("Pollinations Classic", "image",
    "https://github.com/pollinations/pollinations/blob/master/APIDOCS.md",
    "https://pollinations.ai/terms", "2026-12-31", True, True, enabled=True)
VERIFIED_PROVIDERS = (CLASSIC,)
CLASSIC_DOCS = "https://raw.githubusercontent.com/pollinations/pollinations/master/APIDOCS.md"
CLASSIC_INTERVAL = 45


def classic_matches(document):
    """Check reviewed image and quota clauses. Never derive URLs or permissions from remote text."""
    lines = [line.strip() for line in document.splitlines()]
    limits = [line for line in lines if line.startswith("| Images ")]
    return (limits == [f"| Images | One at a time, at least {CLASSIC_INTERVAL} seconds apart |"]
            and "> **Free · no signup · rate-limited.** The Classic API is kept stable for existing apps." in lines
            and "Free requests are anonymous and limited per IP address:" in lines
            and "https://image.pollinations.ai/prompt/{your prompt}" in lines
            and any(line.startswith("Beyond the limit you get **402 Payment Required**, with a `Retry-After` header")
                    for line in lines)
            and any(f"[Terms of Service]({CLASSIC.terms_url})" in line for line in lines))
