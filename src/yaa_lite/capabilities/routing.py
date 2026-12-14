"""Offline T2 selection for reviewed offers. No credentials, dispatch or billing.

The caller supplies independently reviewed sources and measured resource needs.
A reservation is a conservative local debit, never permission to submit data.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hashlib
import json

from .registry import (
    CapabilityInterface, CapabilityProvider, CapabilityRegistry, PrivacyImpact, UsageGrant, evaluate_zero_cost,
)
from .source_validation import PublisherTrust, SourceObservation, validate_provider_provenance


@dataclass(frozen=True)
class ReviewedOffer:
    provider: CapabilityProvider
    publisher: PublisherTrust
    sources: tuple[SourceObservation, ...]
    memory_mib: int
    latency_ms: int
    quality_percent: int


@dataclass(frozen=True)
class QuotaSnapshot:
    """One provider reading from a trusted adapter, without billing credentials."""
    provider_id: str
    capability_id: str
    grant_id: str
    unit: str
    remaining_units: int
    observed_at: datetime

    def matches(self, grant: UsageGrant, instant: datetime) -> bool:
        return (self.provider_id == grant.provider_id and self.capability_id == grant.capability_id
                and self.grant_id == grant.grant_id and self.unit == grant.unit
                and _integer(self.remaining_units)
                and type(self.observed_at) is datetime and self.observed_at.utcoffset() is not None
                and grant.issued_at <= self.observed_at <= instant < grant.expires_at
                and instant - self.observed_at <= timedelta(seconds=60))


@dataclass(frozen=True)
class RouteRequest:
    capability_id: str
    input_type: str
    output_type: str
    memory_mib: int
    units: int
    unit: str
    # Local-only by default. External consent is specific to a reviewed provider.
    external_providers: tuple[str, ...] = ()


@dataclass(frozen=True)
class Route:
    provider_id: str
    remaining_units: int | None
    skipped: tuple[tuple[str, str], ...]


def _integer(value, minimum=0):
    return type(value) is int and minimum <= value <= 2**63 - 1


def _key(*values):
    return hashlib.sha256(json.dumps(values, separators=(',', ':')).encode()).hexdigest()


def _rank(registry, request, reviews, now):
    candidates, skipped = [], []
    seen = set()
    for review in reviews:
        if (type(review) is not ReviewedOffer or type(review.provider) is not CapabilityProvider
                or review.provider.provider_id in seen or not _integer(review.memory_mib)
                or not _integer(review.latency_ms) or not _integer(review.quality_percent)
                or review.quality_percent > 100 or type(review.publisher) is not PublisherTrust
                or type(review.sources) is not tuple or not 1 <= len(review.sources) <= 32):
            raise ValueError('Invalid or duplicate routing review')
        pid = review.provider.provider_id
        seen.add(pid)
        offer = registry.get(request.capability_id, pid)
        if offer != review.provider:
            raise ValueError('Offer differs from the reviewed registry entry')
        decision = evaluate_zero_cost(offer, now=now)
        local = (offer.interface in (CapabilityInterface.LOCAL, CapabilityInterface.DETERMINISTIC)
                 and offer.privacy_impact is PrivacyImpact.LOCAL_ONLY)
        grant = offer.cost.grant
        if not decision.eligible:
            skipped.append((pid, decision.reason.value))
        elif not local and not (
            offer.interface in (CapabilityInterface.API, CapabilityInterface.BROWSER)
            and offer.privacy_impact is PrivacyImpact.PROVIDER_PROCESSING
            and pid in request.external_providers
        ):
            skipped.append((pid, 'privacy'))
        elif (request.input_type not in offer.supported_inputs or request.output_type not in offer.supported_outputs
              or review.memory_mib > request.memory_mib):
            skipped.append((pid, 'task_fit'))
        elif grant is not None and (grant.unit != request.unit or grant.remaining_units < request.units
                                    or not _integer(grant.remaining_units)):
            skipped.append((pid, 'quota'))
        elif not offer.cost.source_url:
            skipped.append((pid, 'pricing_source'))
        else:
            try:
                validate_provider_provenance(offer, review.publisher, review.sources, now=now)
            except ValueError:
                skipped.append((pid, 'provenance'))
                continue
            score = (not local, -review.quality_percent, -(offer.reliability_score or 0),
                     review.latency_ms, review.memory_mib, pid)
            candidates.append((score, offer))
    return sorted(candidates, key=lambda item: item[0]), skipped


def reserve_route(db, registry: CapabilityRegistry, request: RouteRequest,
                  reviews: tuple[ReviewedOffer, ...], *, request_id: str,
                  now: datetime | None = None) -> Route | None:
    """Reserve one best eligible offer per opaque request ID, including across restarts.

    No automatic reattempt after a reservation, even when delivery is uncertain.
    Fallback is pre-dispatch only. A fresh grant ID is required to replenish quota.
    """
    _validate_request(request, reviews, request_id)
    security = db._memory_security
    if security is None or not security.unlocked or db._encrypted_store is None:
        return None
    generation = security.unlock_generation
    return _reserve(db, registry, request, reviews, request_id, security, generation,
                    lambda: datetime.now(timezone.utc) if now is None else now)


def _validate_request(request, reviews, request_id):
    if (type(request) is not RouteRequest or type(reviews) is not tuple or len(reviews) > 16
            or type(request_id) is not str or not 1 <= len(request_id) <= 128 or not request_id.strip()
            or not _integer(request.units, 1) or not _integer(request.memory_mib)
            or type(request.unit) is not str or not request.unit.strip() or len(request.unit) > 64
            or type(request.external_providers) is not tuple or len(request.external_providers) > 16
            or any(type(pid) is not str for pid in request.external_providers)
            or any(type(value) is not str or not value for value in
                   (request.capability_id, request.input_type, request.output_type))):
        raise ValueError('Invalid route request')


def _tables(con):
    con.execute('CREATE TABLE IF NOT EXISTS capability_reservations (request_hash TEXT PRIMARY KEY)')
    con.execute('CREATE TABLE IF NOT EXISTS capability_balances (grant_hash TEXT PRIMARY KEY, '
                'unit_hash TEXT NOT NULL, remaining INTEGER NOT NULL CHECK(remaining>=0))')


def _balance(con, grant):
    key = _key(grant.provider_id, grant.capability_id, grant.grant_id)
    row = con.execute('SELECT unit_hash,remaining FROM capability_balances WHERE grant_hash=?',
                      (key,)).fetchone()
    available = grant.remaining_units
    if row is not None:
        if row[0] != _key(grant.unit) or not _integer(row[1]):
            raise ValueError('Inconsistent grant balance')
        available = min(available, row[1])
    return key, available


def _save_balance(con, key, unit, remaining):
    con.execute('INSERT INTO capability_balances VALUES(?,?,?) ON CONFLICT(grant_hash) '
                'DO UPDATE SET remaining=excluded.remaining', (key, _key(unit), remaining))


def _reserve(db, registry, request, reviews, request_id, security, generation, clock, *, snapshot=None):
    with db._lock, db._connect() as con:
        con.execute('BEGIN IMMEDIATE')
        if db._memory_security is not security or not security.unlocked or security.unlock_generation != generation:
            return None
        instant = clock()
        candidates, skipped = _rank(registry, request, reviews, instant)
        if not candidates:
            return None
        _tables(con)
        token = _key(request_id)
        if con.execute('SELECT 1 FROM capability_reservations WHERE request_hash=?', (token,)).fetchone():
            return None
        for _, offer in candidates:
            grant = offer.cost.grant
            remaining = None
            if grant is not None:
                key, available = _balance(con, grant)
                if snapshot is not None:
                    if type(snapshot) is not QuotaSnapshot or not snapshot.matches(grant, instant):
                        return None
                    if snapshot.remaining_units < available:
                        available = snapshot.remaining_units
                        # Persist a lower ceiling even when this request cannot fit.
                        # A later stale high reading must not restore spent units.
                        if available < request.units:
                            _save_balance(con, key, grant.unit, available)
                            if (db._memory_security is not security or not security.unlocked
                                    or security.unlock_generation != generation):
                                raise ValueError('Unlock changed during quota refresh')
                if available < request.units:
                    skipped.append((offer.provider_id, 'quota'))
                    continue
                remaining = available - request.units
                _save_balance(con, key, grant.unit, remaining)
            con.execute('INSERT INTO capability_reservations VALUES(?)', (token,))
            if db._memory_security is not security or not security.unlocked or security.unlock_generation != generation:
                raise ValueError('Unlock changed during reservation')
            return Route(offer.provider_id, remaining, tuple(skipped))
    return None
