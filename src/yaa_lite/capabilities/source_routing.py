"""Opt-in, anonymous source rechecks before a local quota reservation.

The trusted quota reader receives only a reviewed offer. No task is submitted.
Reuse one router per profile. A failed recheck never extends a reviewed offer.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from threading import Lock
from time import monotonic
from typing import Callable

from .read_only_fetcher import ReadOnlySourceDiscovery, ReadOnlySourceFetcher
from .registry import PrivacyImpact, evaluate_zero_cost
from .routing import QuotaSnapshot, Route, _balance, _key, _rank, _reserve, _tables, _validate_request
from .source_validation import (
    PublisherTrust, SourceKind, SourceObservation, validate_publisher_trust, validate_source_observation,
)


# Queries never interpolate text supplied by the task, the model or a search result.
_TOPICS = {
    'translation': 'translation API pricing free quota',
    'image_generation': 'image generation API pricing free quota',
    'transcription': 'speech transcription API pricing free quota',
}


@dataclass(frozen=True)
class DiscoveryPolicy:
    """Explicit controller configuration. No search endpoint is chosen by default."""
    discovery: ReadOnlySourceDiscovery
    publisher: PublisherTrust
    authorized: Callable[[str, PublisherTrust], bool]


@dataclass(frozen=True)
class Selection:
    route: Route | None
    skipped: tuple[tuple[str, str], ...]
    candidates: tuple[SourceObservation, ...] = ()
    discovery_status: str = 'not_requested'


def _utcnow():
    return datetime.now(timezone.utc)


def _required_sources(review):
    offer = review.provider
    kinds = {
        SourceKind.DOCUMENTATION: offer.official_source_url,
        SourceKind.PRICING: offer.cost.source_url,
        SourceKind.QUOTA: offer.cost.source_url,
        SourceKind.PRIVACY: offer.privacy_url,
        SourceKind.TERMS: offer.terms_url,
        SourceKind.LICENSE: offer.license_url,
    }
    # Never visit unrelated links that happen to appear in discovery evidence.
    return tuple(item for item in review.sources
                 if kinds.get(item.kind) in (item.requested_url, item.final_url))


class SourceCheckedRouter:
    """Recheck at most three external offers. No automatic submission or replay."""

    def __init__(self, *, fetcher=None, quota_reader=None, clock=_utcnow, timer=monotonic):
        self._fetcher = ReadOnlySourceFetcher() if fetcher is None else fetcher
        self._quota_reader = quota_reader
        self._clock = clock
        self._timer = timer
        self._lock = Lock()
        self._blocked_until = {}

    def select(self, db, registry, request, reviews, *, request_id, authorized, discovery=None):
        """The trusted controller must confirm current provider-specific consent."""
        _validate_request(request, reviews, request_id)
        if not callable(authorized):
            raise ValueError('Missing consent check')
        if not self._lock.acquire(blocking=False):
            return Selection(None, (('', 'busy'),))
        try:
            security = db._memory_security
            generation = security.unlock_generation if security is not None else None
            result = self._select(db, registry, request, reviews, request_id, authorized)
            if (discovery is None or result.route is not None
                    or any(reason in ('duplicate', 'locked', 'consent', 'privacy', 'reservation_unavailable')
                           for _, reason in result.skipped)):
                return result
            return self._discover(db, security, generation, request.capability_id, request_id, discovery, result)
        finally:
            self._lock.release()

    def _discover(self, db, security, generation, capability, request_id, policy, result):
        if (type(policy) is not DiscoveryPolicy or not callable(policy.authorized)
                or type(policy.discovery) is not ReadOnlySourceDiscovery):
            raise ValueError('Missing discovery policy')
        topic = _TOPICS.get(capability)
        if topic is None:
            return replace(result, discovery_status='unsupported')
        publisher = validate_publisher_trust(policy.publisher)

        def current():
            return (policy.authorized(capability, publisher) is True
                    and security is not None and db._memory_security is security and security.unlocked
                    and security.unlock_generation == generation)

        if not current():
            return replace(result, discovery_status='consent')
        # Even a request with no eligible offers may already have a reservation.
        with db._lock, db._connect() as con:
            _tables(con)
            if con.execute('SELECT 1 FROM capability_reservations WHERE request_hash=?',
                           (_key(request_id),)).fetchone():
                return replace(result, discovery_status='duplicate')
        query = f'site:{publisher.official_domains[0]} {topic}'
        try:
            report = policy.discovery.discover(query, publisher, SourceKind.PRICING, limit=3,
                                               now=self._clock(), is_current=current)
            if not current():
                return replace(result, discovery_status='consent')
            candidates = tuple(item for item in report.observations
                               if type(item) is SourceObservation and item.kind is SourceKind.PRICING
                               and validate_source_observation(item, publisher, now=self._clock()).trusted)
        except (ValueError, OSError):
            return replace(result, discovery_status='unavailable')
        return replace(result, candidates=candidates,
                       discovery_status='review_required' if candidates else 'no_results')

    def _select(self, db, registry, request, reviews, request_id, authorized):
        security = db._memory_security
        if security is None or not security.unlocked or db._encrypted_store is None:
            return Selection(None, (('', 'locked'),))
        generation = security.unlock_generation

        def current():
            return (db._memory_security is security and security.unlocked
                    and security.unlock_generation == generation)

        ranked, skipped = _rank(registry, request, reviews, self._clock())
        if not ranked:
            return Selection(None, tuple(skipped))
        lookup = {review.provider.provider_id: review for review in reviews}
        tick = self._timer()
        self._blocked_until = {key: end for key, end in self._blocked_until.items() if end > tick}
        attempts = 0
        for _, offer in ranked:
            pid = offer.provider_id
            review = lookup[pid]
            if not current():
                return Selection(None, (*skipped, (pid, 'locked')))
            # Fast rejection before any public GET. The actual debit rechecks
            # both the request and balance in its own exclusive transaction.
            with db._lock, db._connect() as con:
                _tables(con)
                if con.execute('SELECT 1 FROM capability_reservations WHERE request_hash=?',
                               (_key(request_id),)).fetchone():
                    return Selection(None, (*skipped, (pid, 'duplicate')))
                grant = offer.cost.grant
                if grant and _balance(con, grant)[1] < request.units:
                    skipped.append((pid, 'quota'))
                    continue
            snapshot = None
            if offer.privacy_impact is not PrivacyImpact.LOCAL_ONLY:
                if grant is not None and not callable(self._quota_reader):
                    skipped.append((pid, 'quota_unavailable'))
                    continue
                key = (request.capability_id, pid)
                if self._blocked_until.get(key, 0) > self._timer():
                    skipped.append((pid, 'cooldown'))
                    continue
                if len(self._blocked_until) >= 256:
                    skipped.append((pid, 'cooldown_capacity'))
                    continue
                if attempts >= 3:
                    skipped.append((pid, 'attempt_limit'))
                    continue
                if authorized(offer) is not True or not current():
                    skipped.append((pid, 'consent'))
                    continue
                attempts += 1
                observations = _required_sources(review)
                if not 1 <= len(observations) <= 6:
                    skipped.append((pid, 'source_limit'))
                    continue
                fresh = []
                for old in observations:
                    if authorized(offer) is not True or not current():
                        return Selection(None, (*skipped, (pid, 'consent')))
                    started = self._clock()
                    decision = evaluate_zero_cost(offer, now=started)
                    if not decision.eligible:
                        reason = decision.reason.value
                        break
                    try:
                        item = self._fetcher.fetch(
                            old.requested_url, review.publisher, old.kind, now=started,
                            is_current=lambda: authorized(offer) is True and current(),
                        )
                    except (ValueError, OSError):
                        if authorized(offer) is not True or not current():
                            return Selection(None, (*skipped, (pid, 'consent')))
                        reason = 'source_unavailable'
                        break
                    if type(item) is not SourceObservation or item != replace(old, retrieved_at=started):
                        reason = 'review_required'
                        break
                    fresh.append(item)
                if len(fresh) != len(observations):
                    if reason in ('source_unavailable', 'review_required'):
                        self._blocked_until[key] = self._timer() + 60
                    skipped.append((pid, reason))
                    continue
                if grant is not None:
                    if authorized(offer) is not True or not current():
                        return Selection(None, (*skipped, (pid, 'consent')))
                    if not evaluate_zero_cost(offer, now=self._clock()).eligible:
                        skipped.append((pid, 'expired'))
                        continue
                    try:
                        snapshot = self._quota_reader(offer)
                    except (OSError, ValueError):
                        snapshot = None
                    if type(snapshot) is not QuotaSnapshot or not snapshot.matches(grant, self._clock()):
                        self._blocked_until[key] = self._timer() + 60
                        skipped.append((pid, 'quota_unavailable'))
                        continue
                self._blocked_until.pop(key, None)
                if authorized(offer) is not True:
                    return Selection(None, (*skipped, (pid, 'consent')))
                review = replace(review, sources=tuple(fresh))
            if not current():
                return Selection(None, (*skipped, (pid, 'locked')))
            route = _reserve(db, registry, request, (review,), request_id, security, generation,
                             self._clock, snapshot=snapshot)
            if route is not None:
                return Selection(replace(route, skipped=tuple(skipped)), tuple(skipped))
            if snapshot is not None and snapshot.remaining_units < request.units:
                skipped.append((pid, 'quota'))
            else:
                skipped.append((pid, 'reservation_unavailable'))
        return Selection(None, tuple(skipped))
