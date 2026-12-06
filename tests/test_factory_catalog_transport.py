from __future__ import annotations

from hashlib import sha256

import pytest
import requests

from yaa_lite.factory.catalog_transport import (
    CatalogHTTPTransport,
    CatalogTransportError,
    MAX_CORE_METADATA_BYTES,
    MAX_OSV_RESPONSE_BYTES,
    MAX_PYPI_RESPONSE_BYTES,
)


class FakeResponse:
    def __init__(self, body=b'{"ok":true}', status=200, headers=None, chunk_size=None):
        self.status_code = status
        self.headers = headers or {}
        self.body = body
        self.chunk_size = chunk_size or len(body) or 1
        self.closed = False

    def iter_content(self, chunk_size):
        for start in range(0, len(self.body), self.chunk_size):
            yield self.body[start:start + self.chunk_size]

    def close(self):
        self.closed = True


class FakeSession:
    def __init__(self, response=None):
        self.response = response or FakeResponse()
        self.headers = {}
        self.trust_env = True
        self.calls = []
        self.closed = False

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response

    def close(self):
        self.closed = True


def test_transport_disables_environment_proxy_and_uses_bounded_tls_request():
    session = FakeSession(FakeResponse(b'{"info":{}}', headers={"Date": "Sun, 06 Dec 2026 16:00:00 GMT", "ETag": '"abc"'}))
    transport = CatalogHTTPTransport(session)

    result = transport.fetch_pypi_release("Requests", "2.32.3")

    assert session.trust_env is False
    method, url, options = session.calls[0]
    assert method == "GET"
    assert url == "https://pypi.org/pypi/requests/2.32.3/json"
    assert options["allow_redirects"] is False
    assert options["verify"] is True
    assert options["stream"] is True
    assert options["timeout"] == (3.05, 12.0)
    assert result.body == b'{"info":{}}'
    assert result.response_sha256 == sha256(result.body).hexdigest()
    assert result.server_date == "2026-12-06T16:00:00Z"
    assert result.etag == '"abc"'
    assert session.response.closed is True


def test_release_url_normalizes_project_and_rejects_unsafe_versions():
    assert CatalogHTTPTransport.pypi_release_url("my_package.Name", "1.2.3") == (
        "https://pypi.org/pypi/my-package-name/1.2.3/json"
    )
    for version in ("../admin", "1.0?token=x", "", "1" * 129):
        with pytest.raises(CatalogTransportError):
            CatalogHTTPTransport.pypi_release_url("requests", version)


@pytest.mark.parametrize("url", [
    "http://files.pythonhosted.org/packages/x.whl.metadata",
    "https://files.pythonhosted.org.evil.test/packages/x.whl.metadata",
    "https://user@files.pythonhosted.org/packages/x.whl.metadata",
    "https://files.pythonhosted.org:443/packages/x.whl.metadata",
    "https://files.pythonhosted.org/packages/x.whl.metadata?redirect=1",
    "https://files.pythonhosted.org/packages/../x.whl.metadata",
    "https://files.pythonhosted.org/packages/%2e%2e/x.whl.metadata",
    "https://files.pythonhosted.org/packages/%252e%252e/x.whl.metadata",
    "https://files.pythonhosted.org/packages/x.whl",
])
def test_metadata_transport_rejects_non_allowlisted_urls_before_network(url):
    session = FakeSession()
    transport = CatalogHTTPTransport(session)
    with pytest.raises(CatalogTransportError):
        transport.fetch_pypi_metadata(url)
    assert session.calls == []


def test_metadata_transport_accepts_only_exact_sidecar_url():
    session = FakeSession(FakeResponse(b"Metadata-Version: 2.6\n"))
    transport = CatalogHTTPTransport(session)
    result = transport.fetch_pypi_metadata(
        "https://files.pythonhosted.org/packages/ab/cd/pkg.whl.metadata"
    )
    assert result.body.startswith(b"Metadata-Version")
    assert session.calls[0][1].endswith(".whl.metadata")


def test_osv_querybatch_posts_only_to_fixed_endpoint_and_bounds_batch():
    session = FakeSession(FakeResponse(b'{"results":[{}]}'))
    transport = CatalogHTTPTransport(session)
    result = transport.fetch_osv_querybatch([{"package": {"name": "requests", "ecosystem": "PyPI"}, "version": "2.32.3"}])
    method, url, options = session.calls[0]
    assert method == "POST"
    assert url == "https://api.osv.dev/v1/querybatch"
    assert b'"ecosystem":"PyPI"' in options["data"]
    assert options["headers"]["Content-Type"] == "application/json"
    assert result.request_sha256 == sha256(options["data"]).hexdigest()
    assert result.body == b'{"results":[{}]}'
    with pytest.raises(CatalogTransportError):
        transport.fetch_osv_querybatch([])
    with pytest.raises(CatalogTransportError):
        transport.fetch_osv_querybatch([{}] * 129)
    with pytest.raises(CatalogTransportError, match="request exceeds"):
        transport.fetch_osv_querybatch([{"data": "x" * (1024 * 1024)}])
    with pytest.raises(CatalogTransportError, match="valid JSON"):
        transport.fetch_osv_querybatch([{"bad": {1, 2}}])


def test_redirects_and_non_200_statuses_are_rejected_and_response_is_closed():
    for status in (301, 302, 307, 308, 404, 503):
        response = FakeResponse(b"redirect", status=status, headers={"Location": "https://evil.test/"})
        session = FakeSession(response)
        transport = CatalogHTTPTransport(session)
        with pytest.raises(CatalogTransportError):
            transport.fetch_pypi_release("requests", "2.32.3")
        assert response.closed is True


def test_declared_and_streamed_oversized_bodies_are_rejected():
    response = FakeResponse(b"x", headers={"Content-Length": str(MAX_PYPI_RESPONSE_BYTES + 1)})
    with pytest.raises(CatalogTransportError, match="size limit"):
        CatalogHTTPTransport(FakeSession(response)).fetch_pypi_release("requests", "2.32.3")

    response = FakeResponse(b"x" * (MAX_CORE_METADATA_BYTES + 1), chunk_size=65536)
    with pytest.raises(CatalogTransportError, match="size limit"):
        CatalogHTTPTransport(FakeSession(response)).fetch_pypi_metadata(
            "https://files.pythonhosted.org/packages/pkg.whl.metadata"
        )
    assert response.closed is True

    response = FakeResponse(b"x" * (MAX_OSV_RESPONSE_BYTES + 1), chunk_size=65536)
    with pytest.raises(CatalogTransportError, match="size limit"):
        CatalogHTTPTransport(FakeSession(response)).fetch_osv_querybatch([{"package": {}}])
    assert response.closed is True


def test_invalid_content_length_and_empty_response_fail_closed():
    for headers, body in (({"Content-Length": "not-a-number"}, b"body"), ({"Content-Length": "+1"}, b"body"), ({}, b"")):
        response = FakeResponse(body, headers=headers)
        with pytest.raises(CatalogTransportError):
            CatalogHTTPTransport(FakeSession(response)).fetch_pypi_release("requests", "2.32.3")
        assert response.closed is True


def test_request_exception_is_sanitized_and_context_manager_closes_session(monkeypatch):
    session = FakeSession()

    def fail(*_args, **_kwargs):
        raise requests.Timeout("sensitive request details")

    session.request = fail
    transport = CatalogHTTPTransport(session)
    with pytest.raises(CatalogTransportError, match="request failed") as exc:
        transport.fetch_pypi_release("requests", "2.32.3")
    assert "sensitive" not in str(exc.value)
    transport.close()
    assert session.closed is True


def test_untrusted_server_date_and_control_character_headers_are_ignored():
    session = FakeSession(FakeResponse(
        b"ok",
        headers={"Date": "not a date", "ETag": "bad\nheader", "Last-Modified": "Sun, 06 Dec 2026 16:00:00 GMT"},
    ))
    result = CatalogHTTPTransport(session).fetch_pypi_release("requests", "2.32.3")
    assert result.server_date is None
    assert result.etag is None
    assert result.last_modified == "Sun, 06 Dec 2026 16:00:00 GMT"


def test_stream_read_failure_is_sanitized_and_response_is_closed():
    class BrokenStream(FakeResponse):
        def iter_content(self, chunk_size):
            raise requests.exceptions.ChunkedEncodingError("sensitive body detail")
            yield b""

    response = BrokenStream()
    with pytest.raises(CatalogTransportError, match="stream failed") as exc:
        CatalogHTTPTransport(FakeSession(response)).fetch_pypi_release("requests", "2.32.3")
    assert "sensitive" not in str(exc.value)
    assert response.closed is True
