from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from yaa_lite.capabilities.registry import (
    CapabilityInterface, CapabilityProvider, CapabilityRegistry, CostEvidence, CostState,
    PrivacyImpact, UsageGrant,
)
from yaa_lite.capabilities.routing import ReviewedOffer, RouteRequest, reserve_route
from yaa_lite.capabilities.source_validation import PublisherTrust, SourceKind, SourceObservation

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
BASE = 'https://provider.example.test/'
TRUST = PublisherTrust('sample', 'Sample', ('provider.example.test',), ('provider.example.test',))
REQUEST = RouteRequest('translation', 'text/plain', 'text/plain', 512, 2, 'characters')


def offer(pid, *, local=True, units=5):
    grant = UsageGrant('allowance', pid, 'translation', NOW - HOUR, NOW + HOUR, units, 'characters')
    return CapabilityProvider(
        pid, 'translation', pid, 'Sample', CapabilityInterface.LOCAL if local else CapabilityInterface.API,
        BASE + 'docs', ('text/plain',), ('text/plain',),
        cost=CostEvidence(CostState.VERIFIED_ZERO, BASE + 'pricing', NOW - HOUR, NOW + HOUR, grant),
        privacy_impact=PrivacyImpact.LOCAL_ONLY if local else PrivacyImpact.PROVIDER_PROCESSING,
        terms_url=BASE + 'terms', privacy_url=BASE + 'privacy', quota_limited=True)


def review(provider):
    sources = tuple(SourceObservation(
        publisher_id='sample', kind=kind, requested_url=BASE + path, final_url=BASE + path,
        redirect_chain=(), content_type='text/html', content_length=100,
        content_sha256='a'*64, retrieved_at=NOW - HOUR)
        for kind, path in [(SourceKind.DOCUMENTATION, 'docs'), (SourceKind.PRICING, 'pricing'),
                           (SourceKind.TERMS, 'terms'), (SourceKind.PRIVACY, 'privacy')])
    return ReviewedOffer(provider, TRUST, sources, 256, 100, 90)


@pytest.fixture
def db(tmp_path):
    from yaa_lite.security.manager import SecurityManager
    from yaa_lite.storage.db import ChatDB

    security = SecurityManager(tmp_path / 'security')
    security.setup('synthetic allowance test password')
    db = ChatDB(tmp_path / 'chat.sqlite3', memory_security=security)
    yield db
    db.close()


def reserve(db, offers, token='one', *, request=REQUEST, reviews=None, now=NOW):
    if reviews is None:
        reviews = tuple(review(o) for o in offers)
    return reserve_route(db, CapabilityRegistry(offers), request, reviews, request_id=token, now=now)


def test_prefer_local_and_never_send_private_data_to_fallback(db):
    offers = [offer('api', local=False), offer('local', units=2)]
    assert reserve(db, offers).provider_id == 'local'
    assert reserve(db, offers, 'two') is None
    request = replace(REQUEST, external_providers=('api',))
    route = reserve(db, offers, 'two', request=request)
    assert route.provider_id == 'api' and route.remaining_units == 3
    assert route.skipped == (('local', 'quota'),)
    assert reserve(db, offers, 'two', request=request) is None


def test_restart_preserves_spend_and_dedup(db):
    from yaa_lite.storage.db import ChatDB

    assert reserve(db, [offer('a')]).remaining_units == 3
    path, security = db.path, db._memory_security
    db.close()
    reopened = ChatDB(path, memory_security=security)
    try:
        assert reserve(reopened, [offer('a')]) is None
        assert reserve(reopened, [offer('a', units=500)], 'two').remaining_units == 1
        assert reserve(reopened, [offer('a')], 'three') is None
    finally:
        reopened.close()


@pytest.mark.parametrize('same', [True, False])
def test_parallel_debits(db, same):
    with ThreadPoolExecutor(max_workers=6) as pool:
        routes = list(pool.map(lambda i: reserve(db, [offer('a')], 'same' if same else str(i)), range(10)))
    assert sum(r is not None for r in routes) == (1 if same else 2)


def test_rechecks_expiry_task_fit_and_provenance(db):
    offers = [offer('a')]
    assert reserve(db, offers, now=NOW + HOUR) is None
    assert reserve(db, offers, request=replace(REQUEST, memory_mib=10)) is None
    assert reserve(db, offers, request=replace(REQUEST, unit='tokens')) is None
    assert reserve(db, offers, request=replace(REQUEST, output_type='image/png')) is None
    assert reserve(db, offers, reviews=(replace(review(offers[0]), sources=review(offers[0]).sources[:-1]),)) is None
    assert reserve(db, offers).remaining_units == 3


def test_ranking_and_cost_gate(db):
    a, b, c = offer('a'), offer('b'), offer('c')
    a = replace(a, cost=replace(a.cost, state=CostState.PAID))
    reviews = (review(a), review(b), replace(review(c), latency_ms=10))
    route = reserve(db, [a, b, c], reviews=reviews)
    assert route.provider_id == 'c' and route.skipped == (('a', 'paid'),)
    assert reserve(db, [replace(b, cost=replace(b.cost, state=CostState.UNKNOWN))], 'other') is None


@pytest.mark.parametrize('units', [0, -1, True, 1.2, 2**63])
def test_invalid_units_do_not_consume_grant(db, units):
    with pytest.raises(ValueError):
        reserve(db, [offer('a')], request=replace(REQUEST, units=units))
    assert reserve(db, [offer('a')]).remaining_units == 3


def test_stale_review_and_excess_candidates_are_rejected(db):
    with pytest.raises(ValueError):
        reserve(db, [offer('a', local=False)], reviews=(review(offer('a')),))
    with pytest.raises(ValueError):
        reserve(db, [offer(str(n)) for n in range(17)])
    with pytest.raises(ValueError):
        reserve(db, [offer('a')], reviews=(review(offer('a')),)*2)


def test_rollback_does_not_burn_units(db):
    import sqlite3

    assert reserve(db, [offer('a')]).remaining_units == 3
    with db._lock, db._connect() as con:
        con.execute("CREATE TRIGGER reject_request BEFORE INSERT ON capability_reservations "
                    "BEGIN SELECT RAISE(ABORT,'test'); END")
    with pytest.raises(sqlite3.IntegrityError):
        reserve(db, [offer('a')], 'two')
    with db._lock, db._connect() as con:
        con.execute("DROP TRIGGER reject_request")
    assert reserve(db, [offer('a')], 'two').remaining_units == 1
