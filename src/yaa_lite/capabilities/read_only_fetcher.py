"""Bounded GET-only source fetcher for allowlisted provider documentation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Protocol, Sequence
from urllib.parse import urljoin

import requests

from .source_validation import (
    PublisherTrust,
    SourceKind,
    SourceObservation,
    SourceRejection,
    _ALLOWED_CONTENT_TYPES,
    _MAX_CONTENT_BYTES,
    _safe_url,
    _within,
    validate_publisher_trust,
    validate_source_observation,
)


class SourceFetchError(ValueError):
    def __init__(self, url: str, reason: SourceRejection):
        self.url = url
        self.reason = reason
        super().__init__(f"Read-only source fetch rejected {url!r}: {reason.value}")


class ReadOnlySourceFetcher:
    """Fetch a known URL using anonymous HTTPS GETs; never follows redirects implicitly."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], object] = requests.Session,
        timeout: tuple[float, float] = (3.05, 10.0),
        max_content_bytes: int = _MAX_CONTENT_BYTES,
    ) -> None:
        if (not isinstance(timeout, tuple) or len(timeout) != 2
                or any(type(value) not in {int, float} or value <= 0 or value > 30 for value in timeout)):
            raise ValueError("Read-only fetch timeout is outside the safe bound")
        if type(max_content_bytes) is not int or not 1 <= max_content_bytes <= _MAX_CONTENT_BYTES:
            raise ValueError("Read-only fetch content limit is outside the safe bound")
        self._session_factory = session_factory
        self._timeout = timeout
        self._max_content_bytes = max_content_bytes

    def fetch(
        self,
        url: str,
        publisher: PublisherTrust,
        kind: SourceKind,
        *,
        now: datetime | None = None,
        is_current: Callable[[], bool] | None = None,
    ) -> SourceObservation:
        validate_publisher_trust(publisher)
        if not isinstance(kind, SourceKind):
            raise ValueError("Unsupported source kind")
        retrieved_at = datetime.now(timezone.utc) if now is None else now
        if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
            raise ValueError("Fetch timestamp must be timezone-aware")
        allowed = (publisher.terms_domains or publisher.official_domains) if kind in {
            SourceKind.TERMS, SourceKind.LICENSE, SourceKind.PRIVACY
        } else publisher.official_domains
        parsed = _safe_url(url)
        if parsed is None:
            raise SourceFetchError(str(url), SourceRejection.INSECURE_URL)
        if not _within(parsed[1], allowed):
            raise SourceFetchError(url, SourceRejection.UNAPPROVED_DOMAIN)

        session = self._session_factory()
        session.trust_env = False
        session.auth = None
        if hasattr(session, "proxies"):
            session.proxies.clear()
        if hasattr(session, "cookies"):
            session.cookies.clear()
        if hasattr(session, "headers"):
            session.headers.clear()
        if hasattr(session, "verify"):
            session.verify = True
        if hasattr(session, "cert"):
            session.cert = None
        current = url
        redirects: list[str] = []
        seen = {current}
        try:
            while True:
                if is_current is not None and is_current() is not True:
                    raise SourceFetchError(current, SourceRejection.MISSING_EVIDENCE)
                try:
                    response = session.get(
                        current,
                        headers={
                            "Accept": ", ".join(sorted(_ALLOWED_CONTENT_TYPES)),
                            "User-Agent": "YourAssistantAgent-SourceAudit/1.0",
                        },
                        timeout=self._timeout,
                        allow_redirects=False,
                        stream=True,
                        auth=None,
                        cookies={},
                    )
                except (requests.RequestException, OSError) as exc:
                    raise SourceFetchError(current, SourceRejection.MISSING_EVIDENCE) from exc
                try:
                    status = response.status_code
                    if status in {301, 302, 303, 307, 308}:
                        location = response.headers.get("Location")
                        if not isinstance(location, str) or not location:
                            raise SourceFetchError(current, SourceRejection.INSECURE_URL)
                        target = urljoin(current, location)
                        safe_target = _safe_url(target)
                        if safe_target is None:
                            raise SourceFetchError(target, SourceRejection.INSECURE_URL)
                        if not _within(safe_target[1], allowed):
                            raise SourceFetchError(target, SourceRejection.CROSS_DOMAIN_REDIRECT)
                        if target in seen:
                            raise SourceFetchError(target, SourceRejection.REDIRECT_LOOP)
                        if len(redirects) >= 5:
                            raise SourceFetchError(target, SourceRejection.TOO_MANY_REDIRECTS)
                        redirects.append(target)
                        seen.add(target)
                        current = target
                        continue
                    if status != 200:
                        raise SourceFetchError(current, SourceRejection.MISSING_EVIDENCE)
                    content_type = response.headers.get("Content-Type", "")
                    if not isinstance(content_type, str):
                        raise SourceFetchError(current, SourceRejection.UNSUPPORTED_CONTENT_TYPE)
                    mime = content_type.split(";", 1)[0].strip().lower()
                    if mime not in _ALLOWED_CONTENT_TYPES:
                        raise SourceFetchError(current, SourceRejection.UNSUPPORTED_CONTENT_TYPE)
                    length = response.headers.get("Content-Length")
                    if length is not None:
                        try:
                            content_length = int(length)
                        except (TypeError, ValueError) as exc:
                            raise SourceFetchError(current, SourceRejection.CONTENT_TOO_LARGE) from exc
                        if not 1 <= content_length <= self._max_content_bytes:
                            raise SourceFetchError(current, SourceRejection.CONTENT_TOO_LARGE)
                    body = bytearray()
                    try:
                        for chunk in response.iter_content(chunk_size=65536):
                            if chunk:
                                if not isinstance(chunk, bytes):
                                    raise SourceFetchError(current, SourceRejection.MISSING_EVIDENCE)
                                body.extend(chunk)
                                if len(body) > self._max_content_bytes:
                                    raise SourceFetchError(current, SourceRejection.CONTENT_TOO_LARGE)
                    except (requests.RequestException, OSError) as exc:
                        raise SourceFetchError(current, SourceRejection.MISSING_EVIDENCE) from exc
                    if length is not None and len(body) != content_length:
                        raise SourceFetchError(current, SourceRejection.MISSING_EVIDENCE)
                    if not body:
                        raise SourceFetchError(current, SourceRejection.CONTENT_TOO_LARGE)
                    observation = SourceObservation.from_bytes(
                        publisher_id=publisher.publisher_id,
                        kind=kind,
                        requested_url=url,
                        final_url=current,
                        redirect_chain=tuple(redirects),
                        content_type=content_type,
                        content=bytes(body),
                        retrieved_at=retrieved_at,
                    )
                    result = validate_source_observation(
                        observation, publisher, now=retrieved_at,
                        max_content_bytes=self._max_content_bytes,
                    )
                    if not result.trusted:
                        raise SourceFetchError(current, result.reason)
                    return observation
                finally:
                    response.close()
                    if hasattr(session, "cookies"):
                        session.cookies.clear()
        finally:
            session.close()


class SearchURLProvider(Protocol):
    """Read-only search adapter contract; results contain URLs only, never snippets."""

    def search_urls(self, query: str, *, limit: int) -> Sequence[str]: ...


@dataclass(frozen=True)
class DiscoveryReport:
    observations: tuple[SourceObservation, ...]
    rejected: tuple[tuple[str, SourceRejection], ...]


class ReadOnlySourceDiscovery:
    """Filter URL-only search candidates through publisher trust and the GET fetcher."""

    def __init__(self, searcher: SearchURLProvider, fetcher: ReadOnlySourceFetcher | None = None):
        self._searcher = searcher
        self._fetcher = fetcher or ReadOnlySourceFetcher()

    def discover(
        self,
        query: str,
        publisher: PublisherTrust,
        kind: SourceKind,
        *,
        limit: int = 5,
        now: datetime | None = None,
        is_current: Callable[[], bool] | None = None,
    ) -> DiscoveryReport:
        validate_publisher_trust(publisher)
        if (not isinstance(query, str) or not 3 <= len(query.strip()) <= 300
                or "\x00" in query or not isinstance(kind, SourceKind)):
            raise ValueError("Read-only discovery query or source kind is invalid")
        if type(limit) is not int or not 1 <= limit <= 10:
            raise ValueError("Read-only discovery limit is outside the safe bound")
        if is_current is not None and is_current() is not True:
            return DiscoveryReport((), ())
        candidates = self._searcher.search_urls(query.strip(), limit=limit)
        if not isinstance(candidates, (tuple, list)) or len(candidates) > limit:
            raise ValueError("Search backend returned an invalid candidate list")
        allowed = (publisher.terms_domains or publisher.official_domains) if kind in {
            SourceKind.TERMS, SourceKind.LICENSE, SourceKind.PRIVACY
        } else publisher.official_domains
        observations: list[SourceObservation] = []
        rejected: list[tuple[str, SourceRejection]] = []
        seen: set[str] = set()
        for candidate in candidates:
            if is_current is not None and is_current() is not True:
                return DiscoveryReport((), ())
            if not isinstance(candidate, str):
                rejected.append(("<invalid-candidate>", SourceRejection.INSECURE_URL))
                continue
            if candidate in seen:
                continue
            seen.add(candidate)
            parsed = _safe_url(candidate)
            if parsed is None:
                rejected.append((candidate, SourceRejection.INSECURE_URL))
                continue
            if not _within(parsed[1], allowed):
                rejected.append((candidate, SourceRejection.UNAPPROVED_DOMAIN))
                continue
            try:
                if is_current is None:
                    observation = self._fetcher.fetch(candidate, publisher, kind, now=now)
                else:
                    observation = self._fetcher.fetch(candidate, publisher, kind, now=now, is_current=is_current)
                observations.append(observation)
            except SourceFetchError as exc:
                rejected.append((candidate, exc.reason))
        if is_current is not None and is_current() is not True:
            return DiscoveryReport((), ())
        return DiscoveryReport(tuple(observations), tuple(rejected))
