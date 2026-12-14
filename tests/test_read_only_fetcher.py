from datetime import datetime, timezone

import pytest
import requests

from yaa_lite.capabilities import (
    PublisherTrust,
    ReadOnlySourceDiscovery,
    ReadOnlySourceFetcher,
    SourceObservation,
    SourceFetchError,
    SourceKind,
    SourceRejection,
)


NOW = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
TRUST = PublisherTrust(
    publisher_id="sample-publisher",
    publisher_name="Sample Publisher",
    official_domains=("provider.example.test",),
)


class _Cookies:
    def __init__(self):
        self.clear_count = 0

    def clear(self):
        self.clear_count += 1


class _Response:
    def __init__(self, status=200, headers=None, chunks=(b"official docs",)):
        self.status_code = status
        self.headers = headers or {"Content-Type": "text/plain", "Content-Length": "13"}
        self.chunks = chunks
        self.closed = False

    def iter_content(self, chunk_size):
        assert chunk_size == 65536
        yield from self.chunks

    def close(self):
        self.closed = True


class _Session:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.trust_env = True
        self.auth = "unexpected"
        self.proxies = {"https": "http://proxy.invalid"}
        self.headers = {"Authorization": "Bearer secret"}
        self.verify = False
        self.cert = "unexpected-client-certificate"
        self.cookies = _Cookies()
        self.closed = False

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return self.responses.pop(0)

    def close(self):
        self.closed = True


def _fetcher(session):
    return ReadOnlySourceFetcher(session_factory=lambda: session)


def test_fetcher_uses_anonymous_get_only_and_hashes_response_without_retaining_body():
    response = _Response()
    session = _Session([response])
    observation = _fetcher(session).fetch(
        "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
    )
    url, kwargs = session.calls[0]
    assert url == "https://provider.example.test/docs"
    assert kwargs["allow_redirects"] is False
    assert kwargs["auth"] is None and kwargs["cookies"] == {}
    assert session.trust_env is False and session.auth is None and session.proxies == {}
    assert session.headers == {} and session.verify is True and session.cert is None
    assert response.closed and session.closed
    assert observation.content_sha256
    assert not hasattr(observation, "content")


def test_fetcher_follows_only_allowlisted_redirects_and_records_the_chain():
    first = _Response(status=302, headers={"Location": "https://provider.example.test/current"}, chunks=())
    final = _Response()
    session = _Session([first, final])
    observation = _fetcher(session).fetch(
        "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
    )
    assert len(session.calls) == 2
    assert observation.redirect_chain == ("https://provider.example.test/current",)
    assert observation.final_url == "https://provider.example.test/current"


def test_fetcher_rejects_cross_domain_redirect_before_following_it():
    redirect = _Response(status=302, headers={"Location": "https://attacker.invalid/collect"}, chunks=())
    session = _Session([redirect])
    with pytest.raises(SourceFetchError) as exc:
        _fetcher(session).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.CROSS_DOMAIN_REDIRECT
    assert len(session.calls) == 1
    assert redirect.closed and session.closed


def test_fetcher_rejects_redirect_loop_and_too_many_redirects():
    loop = _Response(status=302, headers={"Location": "https://provider.example.test/docs"}, chunks=())
    session = _Session([loop])
    with pytest.raises(SourceFetchError) as exc:
        _fetcher(session).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.REDIRECT_LOOP

    responses = [
        _Response(status=302, headers={"Location": f"https://provider.example.test/{i}"}, chunks=())
        for i in range(6)
    ]
    session = _Session(responses)
    with pytest.raises(SourceFetchError) as exc:
        _fetcher(session).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.TOO_MANY_REDIRECTS


def test_fetcher_rejects_unsafe_mime_http_errors_and_oversized_bodies():
    session = _Session([_Response(headers={"Content-Type": "application/javascript"})])
    with pytest.raises(SourceFetchError) as exc:
        _fetcher(session).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.UNSUPPORTED_CONTENT_TYPE

    session = _Session([_Response(status=503)])
    with pytest.raises(SourceFetchError) as exc:
        _fetcher(session).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.MISSING_EVIDENCE

    session = _Session([_Response(headers={"Content-Type": "text/plain"}, chunks=(b"x" * 2_000_001,))])
    with pytest.raises(SourceFetchError) as exc:
        ReadOnlySourceFetcher(session_factory=lambda: session, max_content_bytes=100).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.CONTENT_TOO_LARGE


def test_fetcher_rejects_untrusted_candidate_before_creating_a_session():
    created = []

    def factory():
        created.append(True)
        return _Session([_Response()])

    fetcher = ReadOnlySourceFetcher(session_factory=factory)
    with pytest.raises(SourceFetchError) as exc:
        fetcher.fetch("https://attacker.invalid/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW)
    assert exc.value.reason is SourceRejection.UNAPPROVED_DOMAIN
    assert created == []


def test_fetcher_wraps_network_errors_and_closes_session():
    class BrokenSession(_Session):
        def get(self, url, **kwargs):
            raise requests.Timeout("simulated timeout")

    session = BrokenSession([])
    with pytest.raises(SourceFetchError) as exc:
        _fetcher(session).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.MISSING_EVIDENCE
    assert session.closed


def test_fetcher_rejects_mismatched_content_length():
    response = _Response(headers={"Content-Type": "text/plain", "Content-Length": "99"})
    session = _Session([response])
    with pytest.raises(SourceFetchError) as exc:
        _fetcher(session).fetch(
            "https://provider.example.test/docs", TRUST, SourceKind.DOCUMENTATION, now=NOW
        )
    assert exc.value.reason is SourceRejection.MISSING_EVIDENCE


class _Searcher:
    def __init__(self, candidates):
        self.candidates = candidates
        self.calls = []

    def search_urls(self, query, *, limit):
        self.calls.append((query, limit))
        return self.candidates


class _RecordingFetcher:
    def __init__(self):
        self.calls = []

    def fetch(self, url, publisher, kind, *, now=None):
        self.calls.append(url)
        return SourceObservation.from_bytes(
            publisher_id=publisher.publisher_id, kind=kind,
            requested_url=url, final_url=url, redirect_chain=(),
            content_type="text/plain", content=b"verified source", retrieved_at=now,
        )


def test_discovery_uses_url_only_candidates_and_filters_untrusted_hosts_before_fetch():
    approved = "https://provider.example.test/pricing"
    searcher = _Searcher((approved, "https://attacker.invalid/source", "http://provider.example.test/x", approved))
    fetcher = _RecordingFetcher()
    discovery = ReadOnlySourceDiscovery(searcher, fetcher)
    report = discovery.discover("  official pricing  ", TRUST, SourceKind.PRICING, limit=4, now=NOW)
    assert searcher.calls == [("official pricing", 4)]
    assert fetcher.calls == [approved]
    assert len(report.observations) == 1
    assert [reason for _, reason in report.rejected] == [
        SourceRejection.UNAPPROVED_DOMAIN, SourceRejection.INSECURE_URL
    ]


def test_discovery_rejects_invalid_query_limit_and_overfull_search_results():
    fetcher = _RecordingFetcher()
    with pytest.raises(ValueError, match="query or source kind"):
        ReadOnlySourceDiscovery(_Searcher([]), fetcher).discover("  ", TRUST, SourceKind.DOCUMENTATION)
    with pytest.raises(ValueError, match="limit"):
        ReadOnlySourceDiscovery(_Searcher([]), fetcher).discover("docs", TRUST, SourceKind.DOCUMENTATION, limit=11)
    with pytest.raises(ValueError, match="candidate list"):
        ReadOnlySourceDiscovery(_Searcher(["https://provider.example.test/1"] * 3), fetcher).discover(
            "docs", TRUST, SourceKind.DOCUMENTATION, limit=2
        )


def test_consent_rechecked_before_each_redirect():
    first = _Response(status=302, headers={'Location': '/second'})
    session = _Session([first, _Response()])
    with pytest.raises(SourceFetchError):
        _fetcher(session).fetch('https://provider.example.test/docs', TRUST, SourceKind.DOCUMENTATION,
                                now=NOW, is_current=lambda: not session.calls)
    assert len(session.calls) == 1
    assert first.closed and session.closed
