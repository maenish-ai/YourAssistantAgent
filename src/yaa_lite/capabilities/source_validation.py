"""Read-only provenance checks for capability-provider discovery observations.

The module validates evidence supplied by a future read-only fetcher. It performs
no network requests, does not parse page instructions, and never executes content.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum
import hashlib
import re
from urllib.parse import urlsplit

from .registry import CapabilityProvider, validate_capability_provider


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PUBLISHER_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_REPOSITORY = re.compile(r"^[a-z0-9_.-]+/[a-z0-9_.-]+$")
_DOMAIN = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_ALLOWED_CONTENT_TYPES = frozenset({"text/html", "text/plain", "application/json", "application/pdf"})
_MAX_CONTENT_BYTES = 2_000_000
_MAX_REDIRECTS = 5


class SourceKind(str, Enum):
    DOCUMENTATION = "documentation"
    PRICING = "pricing"
    TERMS = "terms"
    LICENSE = "license"
    PRIVACY = "privacy"
    QUOTA = "quota"


class SourceRejection(str, Enum):
    VERIFIED = "verified"
    PUBLISHER_MISMATCH = "publisher_mismatch"
    INSECURE_URL = "insecure_url"
    UNAPPROVED_DOMAIN = "unapproved_domain"
    CROSS_DOMAIN_REDIRECT = "cross_domain_redirect"
    REDIRECT_LOOP = "redirect_loop"
    TOO_MANY_REDIRECTS = "too_many_redirects"
    UNSUPPORTED_CONTENT_TYPE = "unsupported_content_type"
    CONTENT_TOO_LARGE = "content_too_large"
    INVALID_DIGEST = "invalid_digest"
    FUTURE_OBSERVATION = "future_observation"
    STALE_OBSERVATION = "stale_observation"
    MISSING_EVIDENCE = "missing_evidence"


@dataclass(frozen=True)
class PublisherTrust:
    publisher_id: str
    publisher_name: str
    official_domains: tuple[str, ...]
    terms_domains: tuple[str, ...] = ()


@dataclass(frozen=True)
class SourceObservation:
    publisher_id: str
    kind: SourceKind
    requested_url: str
    final_url: str
    redirect_chain: tuple[str, ...]
    content_type: str
    content_length: int
    content_sha256: str
    retrieved_at: datetime

    @classmethod
    def from_bytes(
        cls,
        *,
        publisher_id: str,
        kind: SourceKind,
        requested_url: str,
        final_url: str,
        redirect_chain: tuple[str, ...],
        content_type: str,
        content: bytes,
        retrieved_at: datetime,
    ) -> "SourceObservation":
        """Capture only bounded response metadata and a digest; never retain body bytes."""
        if not isinstance(content, bytes) or not 1 <= len(content) <= _MAX_CONTENT_BYTES:
            raise ValueError("Source response bytes are outside the safe size bound")
        return cls(
            publisher_id=publisher_id,
            kind=kind,
            requested_url=requested_url,
            final_url=final_url,
            redirect_chain=redirect_chain,
            content_type=content_type,
            content_length=len(content),
            content_sha256=hashlib.sha256(content).hexdigest(),
            retrieved_at=retrieved_at,
        )


@dataclass(frozen=True)
class SourceValidation:
    trusted: bool
    reason: SourceRejection
    canonical_url: str


class ProviderProvenanceError(ValueError):
    def __init__(self, url: str, reason: SourceRejection):
        self.url = url
        self.reason = reason
        super().__init__(f"Provider source {url!r} rejected: {reason.value}")


def _safe_url(value: object) -> tuple[str, str] | None:
    if not isinstance(value, str) or not value or len(value) > 2048 or any(c.isspace() or ord(c) < 0x20 or ord(c) == 0x7F for c in value):
        return None
    try:
        parts = urlsplit(value)
        port = parts.port
    except ValueError:
        return None
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None
            or parts.password is not None or parts.query or parts.fragment
            or (port is not None and port != 443)):
        return None
    return value, parts.hostname.lower().rstrip(".")


def _valid_domain(value: object) -> bool:
    return isinstance(value, str) and value == value.lower() and bool(_DOMAIN.fullmatch(value))


def _within(host: str, domains: tuple[str, ...]) -> bool:
    """Use exact host allowlists; subdomains must be listed explicitly."""
    return host in domains


def validate_publisher_trust(publisher: PublisherTrust) -> PublisherTrust:
    """Validate an exact-host trust anchor before it is used for network access."""
    if not isinstance(publisher, PublisherTrust):
        raise ValueError("Expected a typed publisher trust record")
    if (not isinstance(publisher.publisher_id, str) or not _PUBLISHER_ID.fullmatch(publisher.publisher_id)
            or not isinstance(publisher.publisher_name, str) or not publisher.publisher_name.strip()
            or len(publisher.publisher_name) > 160 or "\x00" in publisher.publisher_name
            or not isinstance(publisher.official_domains, tuple) or not publisher.official_domains
            or not isinstance(publisher.terms_domains, tuple)
            or any(not _valid_domain(domain) for domain in publisher.official_domains + publisher.terms_domains)
            or len(set(publisher.official_domains)) != len(publisher.official_domains)
            or len(set(publisher.terms_domains)) != len(publisher.terms_domains)):
        raise ValueError("Publisher trust record is malformed")
    return publisher


def validate_source_observation(
    observation: SourceObservation,
    publisher: PublisherTrust,
    *,
    now: datetime | None = None,
    max_age: timedelta = timedelta(days=7),
    max_content_bytes: int = _MAX_CONTENT_BYTES,
) -> SourceValidation:
    """Validate source identity, redirects, MIME, size, digest and freshness.

    ``redirect_chain`` records every redirect destination, including the final URL.
    """
    if not isinstance(observation, SourceObservation) or not isinstance(publisher, PublisherTrust):
        raise ValueError("Expected typed source observation and publisher trust records")
    validate_publisher_trust(publisher)
    if not isinstance(observation.kind, SourceKind):
        raise ValueError("Unsupported source observation kind")
    now = datetime.now(timezone.utc) if now is None else now
    if (not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None
            or not isinstance(observation.retrieved_at, datetime)
            or observation.retrieved_at.tzinfo is None or observation.retrieved_at.utcoffset() is None):
        raise ValueError("Source timestamps must be timezone-aware")
    if not isinstance(max_age, timedelta) or max_age <= timedelta(0):
        raise ValueError("Source maximum age must be positive")
    if type(max_content_bytes) is not int or not 1 <= max_content_bytes <= _MAX_CONTENT_BYTES:
        raise ValueError("Source content limit is outside the safe bound")
    if observation.publisher_id != publisher.publisher_id:
        return SourceValidation(False, SourceRejection.PUBLISHER_MISMATCH, "")

    requested = _safe_url(observation.requested_url)
    final = _safe_url(observation.final_url)
    redirects = observation.redirect_chain
    if requested is None or final is None or not isinstance(redirects, tuple):
        return SourceValidation(False, SourceRejection.INSECURE_URL, "")
    if len(redirects) > _MAX_REDIRECTS:
        return SourceValidation(False, SourceRejection.TOO_MANY_REDIRECTS, final[0])
    redirect_urls = [_safe_url(url) for url in redirects]
    if any(item is None for item in redirect_urls):
        return SourceValidation(False, SourceRejection.INSECURE_URL, final[0])
    all_urls = [requested, *redirect_urls]
    if redirects and redirects[-1] != final[0]:
        all_urls.append(final)
    elif not redirects and requested[0] != final[0]:
        return SourceValidation(False, SourceRejection.CROSS_DOMAIN_REDIRECT, final[0])
    canonical_urls = [item[0] for item in all_urls]
    if len(set(canonical_urls)) != len(canonical_urls):
        return SourceValidation(False, SourceRejection.REDIRECT_LOOP, final[0])
    if observation.kind in {SourceKind.TERMS, SourceKind.LICENSE, SourceKind.PRIVACY}:
        domains = publisher.terms_domains or publisher.official_domains
    else:
        domains = publisher.official_domains
    if not _within(requested[1], domains):
        return SourceValidation(False, SourceRejection.UNAPPROVED_DOMAIN, final[0])
    if any(not _within(item[1], domains) for item in all_urls[1:]):
        return SourceValidation(False, SourceRejection.CROSS_DOMAIN_REDIRECT, final[0])

    content_type = (
        observation.content_type.split(";", 1)[0].strip().lower()
        if isinstance(observation.content_type, str) else ""
    )
    if content_type not in _ALLOWED_CONTENT_TYPES:
        return SourceValidation(False, SourceRejection.UNSUPPORTED_CONTENT_TYPE, final[0])
    if type(observation.content_length) is not int or not 1 <= observation.content_length <= max_content_bytes:
        return SourceValidation(False, SourceRejection.CONTENT_TOO_LARGE, final[0])
    if not isinstance(observation.content_sha256, str) or not _SHA256.fullmatch(observation.content_sha256):
        return SourceValidation(False, SourceRejection.INVALID_DIGEST, final[0])
    if observation.retrieved_at > now:
        return SourceValidation(False, SourceRejection.FUTURE_OBSERVATION, final[0])
    if now - observation.retrieved_at > max_age:
        return SourceValidation(False, SourceRejection.STALE_OBSERVATION, final[0])
    return SourceValidation(True, SourceRejection.VERIFIED, final[0])


def validate_provider_provenance(
    provider: CapabilityProvider,
    publisher: PublisherTrust,
    observations: tuple[SourceObservation, ...],
    *,
    now: datetime | None = None,
) -> tuple[SourceValidation, ...]:
    """Require official docs, pricing, terms/license and privacy source evidence."""
    validate_capability_provider(provider)
    if provider.publisher != publisher.publisher_name:
        raise ValueError("Provider publisher label does not match the trust record")
    if not isinstance(observations, tuple) or not observations:
        raise ValueError("Provider provenance needs source observations")
    validated = tuple(validate_source_observation(item, publisher, now=now) for item in observations)
    by_url: dict[str, list[SourceObservation]] = {}
    seen: set[tuple[str, SourceKind]] = set()
    for observation, result in zip(observations, validated):
        if not result.trusted:
            raise ProviderProvenanceError(observation.final_url, result.reason)
        pair = (result.canonical_url, observation.kind)
        if pair in seen:
            raise ValueError("Duplicate source observation for the same URL and kind")
        seen.add(pair)
        by_url.setdefault(result.canonical_url, []).append(observation)
        by_url.setdefault(observation.requested_url, []).append(observation)

    required: list[tuple[str | None, frozenset[SourceKind]]] = [
        (provider.official_source_url, frozenset({SourceKind.DOCUMENTATION})),
        (provider.privacy_url, frozenset({SourceKind.PRIVACY})),
        (provider.terms_url, frozenset({SourceKind.TERMS})),
        (provider.license_url, frozenset({SourceKind.LICENSE})),
    ]
    if provider.cost.source_url is not None:
        required.append((provider.cost.source_url, frozenset({SourceKind.PRICING, SourceKind.QUOTA})))
    for url, allowed_kinds in required:
        if url is None:
            if allowed_kinds == frozenset({SourceKind.PRIVACY}):
                raise ProviderProvenanceError("<privacy-url>", SourceRejection.MISSING_EVIDENCE)
            continue
        matches = by_url.get(url, [])
        if not any(item.kind in allowed_kinds for item in matches):
            raise ProviderProvenanceError(url, SourceRejection.MISSING_EVIDENCE)
    return validated


class RepositoryRejection(str, Enum):
    VERIFIED = "verified"
    PUBLISHER_MISMATCH = "publisher_mismatch"
    UNAPPROVED_HOST = "unapproved_host"
    REPOSITORY_NOT_ALLOWLISTED = "repository_not_allowlisted"
    REVISION_NOT_PINNED = "revision_not_pinned"
    OWNER_NOT_VERIFIED = "owner_not_verified"
    LICENSE_NOT_APPROVED = "license_not_approved"
    DEPENDENCY_INTEGRITY_MISSING = "dependency_integrity_missing"
    RESOURCE_LIMIT = "resource_limit"
    FUTURE_OBSERVATION = "future_observation"
    STALE_OBSERVATION = "stale_observation"


@dataclass(frozen=True)
class RepositoryTrust:
    publisher_id: str
    allowed_repositories: tuple[str, ...]
    approved_licenses: tuple[str, ...]
    allowed_hosts: tuple[str, ...] = ("github.com",)
    max_resource_bytes: int = 50_000_000
    max_age: timedelta = timedelta(days=30)


@dataclass(frozen=True)
class RepositoryObservation:
    publisher_id: str
    repository_url: str
    full_name: str
    revision_sha: str
    license_expression: str
    dependency_lock_sha256: str
    dependency_lock_revision_sha: str
    resource_bytes: int
    retrieved_at: datetime
    owner_verified: bool
    revision_verified: bool
    dependency_lock_verified: bool

    @classmethod
    def from_lockfile_bytes(
        cls,
        *,
        publisher_id: str,
        repository_url: str,
        full_name: str,
        revision_sha: str,
        license_expression: str,
        lockfile_bytes: bytes,
        resource_bytes: int,
        retrieved_at: datetime,
        owner_verified: bool,
        revision_verified: bool,
    ) -> "RepositoryObservation":
        """Hash a bounded lockfile without retaining dependency or source contents."""
        if not isinstance(lockfile_bytes, bytes) or not 1 <= len(lockfile_bytes) <= 2_000_000:
            raise ValueError("Dependency lockfile bytes are outside the safe size bound")
        return cls(
            publisher_id=publisher_id, repository_url=repository_url, full_name=full_name,
            revision_sha=revision_sha, license_expression=license_expression,
            dependency_lock_sha256=hashlib.sha256(lockfile_bytes).hexdigest(),
            dependency_lock_revision_sha=revision_sha,
            resource_bytes=resource_bytes, retrieved_at=retrieved_at,
            owner_verified=owner_verified, revision_verified=revision_verified,
            dependency_lock_verified=True,
        )


@dataclass(frozen=True)
class RepositoryValidation:
    trusted: bool
    reason: RepositoryRejection
    full_name: str
    revision_sha: str


def validate_repository_observation(
    observation: RepositoryObservation,
    trust: RepositoryTrust,
    *,
    now: datetime | None = None,
) -> RepositoryValidation:
    """Validate pinned repository metadata only; never fetch, install or execute code."""
    if not isinstance(observation, RepositoryObservation) or not isinstance(trust, RepositoryTrust):
        raise ValueError("Expected typed repository observation and trust records")
    if (not isinstance(trust.publisher_id, str) or not _PUBLISHER_ID.fullmatch(trust.publisher_id)
            or not isinstance(trust.allowed_repositories, tuple) or not trust.allowed_repositories
            or any(not isinstance(name, str) or not _REPOSITORY.fullmatch(name) or name != name.lower()
                   for name in trust.allowed_repositories)
            or len(set(trust.allowed_repositories)) != len(trust.allowed_repositories)
            or not isinstance(trust.approved_licenses, tuple) or not trust.approved_licenses
            or any(not isinstance(license_id, str) or not license_id.strip() for license_id in trust.approved_licenses)
            or not isinstance(trust.allowed_hosts, tuple) or not trust.allowed_hosts
            or any(not _valid_domain(host) for host in trust.allowed_hosts)
            or len(set(trust.allowed_hosts)) != len(trust.allowed_hosts)
            or type(trust.max_resource_bytes) is not int or not 1 <= trust.max_resource_bytes <= 500_000_000
            or not isinstance(trust.max_age, timedelta) or trust.max_age <= timedelta(0)):
        raise ValueError("Repository trust record is malformed")
    now = datetime.now(timezone.utc) if now is None else now
    if (not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None
            or not isinstance(observation.retrieved_at, datetime)
            or observation.retrieved_at.tzinfo is None or observation.retrieved_at.utcoffset() is None):
        raise ValueError("Repository timestamps must be timezone-aware")
    def rejected(reason: RepositoryRejection) -> RepositoryValidation:
        return RepositoryValidation(False, reason, observation.full_name, observation.revision_sha)
    if observation.publisher_id != trust.publisher_id:
        return rejected(RepositoryRejection.PUBLISHER_MISMATCH)
    url = _safe_url(observation.repository_url)
    if url is None:
        return rejected(RepositoryRejection.UNAPPROVED_HOST)
    if url[1] not in trust.allowed_hosts:
        return rejected(RepositoryRejection.UNAPPROVED_HOST)
    path_name = urlsplit(url[0]).path.strip("/")
    if (not isinstance(observation.full_name, str) or not _REPOSITORY.fullmatch(observation.full_name)
            or observation.full_name != observation.full_name.lower()
            or path_name != observation.full_name
            or observation.full_name not in trust.allowed_repositories):
        return rejected(RepositoryRejection.REPOSITORY_NOT_ALLOWLISTED)
    if not isinstance(observation.revision_sha, str) or not _REVISION.fullmatch(observation.revision_sha):
        return rejected(RepositoryRejection.REVISION_NOT_PINNED)
    if type(observation.owner_verified) is not bool or not observation.owner_verified:
        return rejected(RepositoryRejection.OWNER_NOT_VERIFIED)
    if type(observation.revision_verified) is not bool or not observation.revision_verified:
        return rejected(RepositoryRejection.REVISION_NOT_PINNED)
    if (not isinstance(observation.license_expression, str)
            or observation.license_expression not in trust.approved_licenses):
        return rejected(RepositoryRejection.LICENSE_NOT_APPROVED)
    if (not isinstance(observation.dependency_lock_sha256, str)
            or not _SHA256.fullmatch(observation.dependency_lock_sha256)
            or observation.dependency_lock_revision_sha != observation.revision_sha
            or type(observation.dependency_lock_verified) is not bool
            or not observation.dependency_lock_verified):
        return rejected(RepositoryRejection.DEPENDENCY_INTEGRITY_MISSING)
    if type(observation.resource_bytes) is not int or not 1 <= observation.resource_bytes <= trust.max_resource_bytes:
        return rejected(RepositoryRejection.RESOURCE_LIMIT)
    if observation.retrieved_at > now:
        return rejected(RepositoryRejection.FUTURE_OBSERVATION)
    if now - observation.retrieved_at > trust.max_age:
        return rejected(RepositoryRejection.STALE_OBSERVATION)
    return RepositoryValidation(True, RepositoryRejection.VERIFIED, observation.full_name, observation.revision_sha)
