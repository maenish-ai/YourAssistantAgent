from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from yaa_lite.capabilities.registry import (
    CapabilityInterface, CapabilityProvider, CapabilityRegistry, CostEvidence, CostState,
    PrivacyImpact, UsageGrant,
)
from yaa_lite.capabilities.routing import QuotaSnapshot, ReviewedOffer, RouteRequest, reserve_route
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


def quota(provider):
    grant = provider.cost.grant
    return QuotaSnapshot(provider.provider_id, provider.capability_id, grant.grant_id,
                         grant.unit, grant.remaining_units, NOW)


class FakeSources:
    def __init__(self):
        self.calls = []
        self.failure = None

    def fetch(self, url, publisher, kind, *, now, is_current=None):
        self.calls.append(url)
        if self.failure:
            self.failure(url)
        original = next(item for item in review(offer('a')).sources if item.kind == kind)
        return replace(original, retrieved_at=now)


def select(router, db, offers, *, token='one', consent=lambda offer: True, reviews=None):
    if reviews is None:
        reviews = tuple(review(item) for item in offers)
    request = replace(REQUEST, external_providers=tuple(item.provider_id for item in offers))
    return router.select(db, CapabilityRegistry(offers), request, reviews,
                         request_id=token, authorized=consent)


@pytest.fixture
def checked():
    from yaa_lite.capabilities import SourceCheckedRouter
    sources = FakeSources()
    router = SourceCheckedRouter(quota_reader=quota, fetcher=sources, clock=lambda: NOW)
    return router, sources


def test_local_paid_denied_and_duplicate_never_need_get(db, checked):
    router, sources = checked
    remote = offer('remote', local=False)
    paid = replace(remote, cost=replace(remote.cost, state=CostState.PAID))
    assert select(router, db, [paid]).route is None
    assert select(router, db, [remote], consent=lambda _: 1).route is None
    assert select(router, db, [remote, offer('local')]).route.provider_id == 'local'
    assert select(router, db, [remote]).skipped == (('remote', 'duplicate'),)
    assert not sources.calls


def test_verified_sources_then_quota_preflight(db, checked):
    router, sources = checked
    offers = [offer('remote', local=False, units=2)]
    assert select(router, db, offers).route.remaining_units == 0
    assert select(router, db, offers, token='two').skipped == (('remote', 'quota'),)
    assert sources.calls == [BASE + suffix for suffix in ('docs', 'pricing', 'terms', 'privacy')]


@pytest.mark.parametrize('field,value', [
    ('content_sha256', 'b'*64), ('retrieved_at', NOW - HOUR), ('content_length', 200),
    ('final_url', BASE + 'other'), ('redirect_chain', (BASE + 'extra',)),
])
def test_changed_source_requires_review_without_debit(db, checked, field, value):
    router, sources = checked
    original = sources.fetch

    def changed(*a, **kw):
        result = original(*a, **kw)
        return replace(result, **{field: value}) if result.kind == SourceKind.PRICING else result

    sources.fetch = changed
    offers = [offer('remote', local=False)]
    assert select(router, db, offers).skipped == (('remote', 'review_required'),)
    assert len(sources.calls) == 2
    assert reserve(db, offers, request=replace(REQUEST, external_providers=('remote',))).remaining_units == 3


def test_circuit_breaker_and_probe_after_cooldown(db):
    from yaa_lite.capabilities import SourceCheckedRouter
    timer = [0]
    sources = FakeSources()
    router = SourceCheckedRouter(quota_reader=quota, fetcher=sources, clock=lambda: NOW, timer=lambda: timer[0])
    offers = [offer(pid, local=False) for pid in 'abcd']

    def fail(url):
        raise OSError('unavailable')

    sources.failure = fail
    result = select(router, db, offers)
    assert result.route is None and result.skipped[-1] == ('d', 'attempt_limit')
    assert len(sources.calls) == 3
    sources.failure = None
    timer[0] = 59
    assert select(router, db, offers[:1]).skipped == (('a', 'cooldown'),)
    assert len(sources.calls) == 3
    timer[0] = 60
    assert select(router, db, offers).route.provider_id == 'a'


def test_bounded_fallback_before_dispatch_only(db, checked):
    router, sources = checked

    def first_failed(url):
        sources.failure = None
        raise OSError('unavailable')

    sources.failure = first_failed
    result = select(router, db, [offer('a', local=False), offer('b', local=False)])
    assert result.route.provider_id == 'b'
    assert result.route.skipped == (('a', 'source_unavailable'),)
    assert len(sources.calls) == 5


def test_revoke_during_get_never_reserves_or_falls_back(db, checked):
    router, sources = checked
    offers = [offer(pid, local=False) for pid in 'ab']
    result = select(router, db, offers, consent=lambda _: not sources.calls)
    assert result.route is None and len(sources.calls) == 1
    assert select(router, db, offers).route.remaining_units == 3


def test_expiry_during_refresh_prevents_reservation(db):
    from yaa_lite.capabilities import SourceCheckedRouter
    sources = FakeSources()
    router = SourceCheckedRouter(quota_reader=quota, fetcher=sources, clock=lambda: NOW + HOUR if len(sources.calls) == 4 else NOW)
    assert select(router, db, [offer('remote', local=False)]).route is None


def test_concurrent_refresh_does_not_repeat_requests(db, checked):
    router, sources = checked
    offers = [offer('a', local=False)]

    def during_get(url):
        assert select(router, db, offers).skipped == (('', 'busy'),)
        assert db._lock.acquire(blocking=False)
        db._lock.release()

    sources.failure = during_get
    assert select(router, db, offers).route.provider_id == 'a'
    assert len(sources.calls) == 4


def test_real_fetcher_uses_only_public_reviewed_urls(db):
    import hashlib
    from yaa_lite.capabilities import ReadOnlySourceFetcher, SourceCheckedRouter

    calls = []
    body = b'public page'

    class Response:
        status_code = 200
        headers = {'Content-Type': 'text/html'}

        def iter_content(self, chunk_size):
            yield body

        def close(self):
            pass

    class Session:
        def get(self, url, **kwargs):
            assert self.trust_env is False
            assert kwargs['auth'] is None and not kwargs['cookies']
            assert 'private-request' not in repr(kwargs)
            calls.append(url)
            return Response()

        def close(self):
            pass

    provider = offer('remote', local=False)
    reviewed = review(provider)
    sources = tuple(replace(item, content_sha256=hashlib.sha256(body).hexdigest(),
                            content_length=len(body)) for item in reviewed.sources)
    extra = replace(sources[0], requested_url=BASE+'extra', final_url=BASE+'extra')
    router = SourceCheckedRouter(quota_reader=quota, fetcher=ReadOnlySourceFetcher(session_factory=Session), clock=lambda: NOW)
    result = select(router, db, [provider], token='private-request',
                    reviews=(replace(reviewed, sources=(*sources, extra)),))
    assert result.route.provider_id == 'remote'
    assert calls == [item.requested_url for item in sources]


def test_expiry_mid_fetch_stops_further_reads(db):
    from yaa_lite.capabilities import SourceCheckedRouter
    sources = FakeSources()
    router = SourceCheckedRouter(quota_reader=quota, fetcher=sources, clock=lambda: NOW + HOUR if sources.calls else NOW)
    result = select(router, db, [offer('remote', local=False)])
    assert result.skipped == (('remote', 'evidence_expired'),)
    assert len(sources.calls) == 1


def test_changed_unlock_prevents_further_reads_and_debit(db, checked):
    router, sources = checked
    sources.failure = lambda url: db._memory_security.unlock_with_password('synthetic allowance test password')
    offers = [offer('a', local=False)]
    assert select(router, db, offers).route is None
    assert len(sources.calls) == 1
    sources.failure = None
    assert select(router, db, offers).route.remaining_units == 3


@pytest.mark.parametrize('change', [
    {'provider_id': 'other'}, {'capability_id': 'other'}, {'grant_id': 'another'},
    {'unit': 'tokens'}, {'remaining_units': True}, {'remaining_units': -1},
    {'observed_at': NOW - timedelta(seconds=61)}, {'observed_at': NOW + HOUR},
    {'observed_at': NOW.replace(tzinfo=None)},
])
def test_quota_requires_current_scoped_provider_evidence(db, change):
    from yaa_lite.capabilities import SourceCheckedRouter
    provider = offer('remote', local=False)
    reader = lambda item: replace(quota(item), **change)
    router = SourceCheckedRouter(fetcher=FakeSources(), quota_reader=reader, clock=lambda: NOW)
    assert select(router, db, [provider]).skipped == (('remote', 'quota_unavailable'),)
    assert reserve(db, [provider], request=replace(REQUEST, external_providers=('remote',))).remaining_units == 3


def test_external_grant_needs_explicit_reader_before_any_get(db):
    from yaa_lite.capabilities import SourceCheckedRouter
    sources = FakeSources()
    router = SourceCheckedRouter(fetcher=sources, clock=lambda: NOW)
    assert select(router, db, [offer('remote', local=False)]).skipped == (('remote', 'quota_unavailable'),)
    assert not sources.calls


def test_minimum_balance_survives_newer_high_reading(db):
    from yaa_lite.capabilities import SourceCheckedRouter
    balances = iter([3, 5])
    router = SourceCheckedRouter(fetcher=FakeSources(), clock=lambda: NOW,
                                 quota_reader=lambda item: replace(quota(item), remaining_units=next(balances)))
    provider = offer('remote', local=False)
    assert select(router, db, [provider]).route.remaining_units == 1
    assert select(router, db, [provider], token='two').skipped == (('remote', 'quota'),)
    assert next(balances) == 5


def test_insufficient_remote_balance_persists_and_falls_back(db):
    from yaa_lite.capabilities import SourceCheckedRouter
    providers = [offer(name, local=False) for name in ('a', 'b')]
    calls = []

    def reader(item):
        calls.append(item.provider_id)
        return replace(quota(item), remaining_units=0 if item.provider_id == 'a' else 4)

    router = SourceCheckedRouter(fetcher=FakeSources(), quota_reader=reader, clock=lambda: NOW)
    result = select(router, db, providers)
    assert result.route.provider_id == 'b' and result.route.remaining_units == 2
    assert result.skipped == (('a', 'quota'),)
    assert select(router, db, providers[:1], token='two').route is None
    assert calls == ['a', 'b']


class Search:
    def __init__(self):
        self.queries = []

    def search_urls(self, query, *, limit):
        self.queries.append((query, limit))
        return ['https://untrusted.example.test/search', BASE+'pricing', BASE+'pricing']


def alternatives(db, router, search, offers, *, allow=lambda *_: True, request=REQUEST):
    from yaa_lite.capabilities import DiscoveryPolicy, ReadOnlySourceDiscovery
    provider_ids = tuple(item.provider_id for item in offers)
    return router.select(
        db, CapabilityRegistry(offers), replace(request, external_providers=provider_ids),
        tuple(review(item) for item in offers), request_id='private-request',
        authorized=lambda _: True,
        discovery=DiscoveryPolicy(ReadOnlySourceDiscovery(search, FakeSources()), TRUST, allow),
    )


def test_exhaustion_searches_public_topic_without_registering_or_reserving(db, checked):
    router, _ = checked
    search = Search()
    result = alternatives(db, router, search, [offer('limited', units=1)])
    assert result.route is None and result.discovery_status == 'review_required'
    assert len(result.candidates) == 1
    assert result.candidates[0].final_url == BASE+'pricing'
    assert search.queries == [('site:provider.example.test translation API pricing free quota', 3)]
    assert alternatives(db, router, search, [offer('local')]).route.provider_id == 'local'
    assert alternatives(db, router, search, []).discovery_status == 'duplicate'
    assert len(search.queries) == 1


def test_discovery_denied_or_unsupported_never_searches(db, checked):
    router, _ = checked
    search = Search()
    assert alternatives(db, router, search, [], allow=lambda *_: 1).discovery_status == 'consent'
    assert alternatives(db, router, search, [], request=replace(REQUEST, capability_id='private-text')).discovery_status == 'unsupported'
    assert not search.queries


def test_consent_loss_after_search_suppresses_results(db, checked):
    router, _ = checked
    search = Search()
    result = alternatives(db, router, search, [], allow=lambda *_: not search.queries)
    assert len(search.queries) == 1
    assert result.discovery_status == 'consent' and not result.candidates


def test_search_failure_is_redacted(db, checked):
    router, _ = checked

    class Unavailable:
        def search_urls(self, query, *, limit):
            raise OSError('private network message')

    result = alternatives(db, router, Unavailable(), [])
    assert result.discovery_status == 'unavailable' and 'private' not in repr(result)


def test_snapshot_expires_while_waiting_for_commit(db):
    from yaa_lite.capabilities import SourceCheckedRouter
    now = [NOW]
    read = [False]

    def reader(provider):
        read[0] = True
        return quota(provider)

    def consent(_):
        if read[0]:
            now[0] = NOW + timedelta(seconds=61)
        return True

    router = SourceCheckedRouter(fetcher=FakeSources(), clock=lambda: now[0], quota_reader=reader)
    provider = offer('remote', local=False)
    result = select(router, db, [provider], consent=consent)
    assert result.route is None and read[0]
    assert reserve(db, [provider], request=replace(REQUEST, external_providers=('remote',))).remaining_units == 3


def test_no_reader_output_or_task_data_in_reason(db):
    from yaa_lite.capabilities import SourceCheckedRouter

    def unavailable(provider):
        raise OSError('private quota account')

    router = SourceCheckedRouter(fetcher=FakeSources(), clock=lambda: NOW, quota_reader=unavailable)
    result = select(router, db, [offer('remote', local=False)])
    assert result.skipped == (('remote', 'quota_unavailable'),)
    assert 'private' not in repr(result)
