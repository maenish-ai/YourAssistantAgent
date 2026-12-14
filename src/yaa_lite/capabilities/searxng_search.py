"""Anonymous, bounded SearXNG adapter that returns candidate URLs only.

The endpoint must be explicitly supplied by owner-controlled configuration. No
public instance is selected by default. Search queries are disclosed to that
instance and may be forwarded to its configured upstream engines.
"""
from __future__ import annotations

from enum import Enum
import json
import math
import re
from typing import Callable
from urllib.parse import urlsplit

import requests


_DOMAIN = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_PATH = re.compile(r"^[A-Za-z0-9._~/-]*$")
_CONTENT_LENGTH = re.compile(r"^[0-9]{1,10}$")
_MAX_RESPONSE_BYTES = 512_000
_MAX_RESULT_ITEMS = 100


class SearchBackendRejection(str, Enum):
    REQUEST_FAILED = "request_failed"
    HTTP_STATUS = "http_status"
    UNSUPPORTED_CONTENT_TYPE = "unsupported_content_type"
    RESPONSE_TOO_LARGE = "response_too_large"
    INVALID_RESPONSE = "invalid_response"
    TOO_MANY_RESULTS = "too_many_results"


class SearchBackendError(ValueError):
    """A safe, non-sensitive search failure; query text and response bodies are omitted."""

    def __init__(self, reason: SearchBackendRejection):
        if not isinstance(reason, SearchBackendRejection):
            raise ValueError("Search backend rejection reason must be typed")
        self.reason = reason
        super().__init__(f"SearXNG search rejected: {reason.value}")


class SearXNGSearchURLProvider:
    """SearXNG JSON API adapter implementing the URL-only search contract.

    ``endpoint_url`` and ``allowed_host`` must come from owner-controlled
    settings, never from a model response or a search result. The exact host
    must match; wildcards, redirects, credentials and non-HTTPS endpoints are
    rejected. No instance or fallback endpoint is configured by default.
    """

    def __init__(
        self,
        endpoint_url: str,
        *,
        allowed_host: str,
        session_factory: Callable[[], object] = requests.Session,
        timeout: tuple[float, float] = (3.05, 10.0),
        max_response_bytes: int = _MAX_RESPONSE_BYTES,
        max_result_items: int = _MAX_RESULT_ITEMS,
    ) -> None:
        if (not isinstance(allowed_host, str) or allowed_host != allowed_host.lower()
                or not _DOMAIN.fullmatch(allowed_host)):
            raise ValueError("SearXNG allowed host must be one exact DNS hostname")
        if (not isinstance(endpoint_url, str) or not 1 <= len(endpoint_url) <= 512
                or any(char.isspace() or ord(char) < 0x20 or ord(char) == 0x7F for char in endpoint_url)):
            raise ValueError("SearXNG endpoint URL is malformed")
        try:
            parts = urlsplit(endpoint_url)
            port = parts.port
        except ValueError as exc:
            raise ValueError("SearXNG endpoint URL is malformed") from exc
        path = parts.path or "/"
        if (parts.scheme != "https" or parts.hostname != allowed_host
                or parts.username is not None or parts.password is not None
                or parts.query or parts.fragment or (port is not None and port != 443)
                or parts.netloc != allowed_host or len(path) > 256
                or not _PATH.fullmatch(path) or "//" in path
                or any(segment in {".", ".."} for segment in path.split("/"))
                or not (path == "/" or path.endswith("/search"))):
            raise ValueError("SearXNG endpoint must be an exact-host HTTPS / or /search URL")
        if not callable(session_factory):
            raise ValueError("SearXNG session factory must be callable")
        if (not isinstance(timeout, tuple) or len(timeout) != 2
                or any(type(value) not in {int, float} or not math.isfinite(value)
                       or value <= 0 or value > 30 for value in timeout)):
            raise ValueError("SearXNG timeout is outside the safe bound")
        if type(max_response_bytes) is not int or not 1 <= max_response_bytes <= _MAX_RESPONSE_BYTES:
            raise ValueError("SearXNG response limit is outside the safe bound")
        if type(max_result_items) is not int or not 1 <= max_result_items <= _MAX_RESULT_ITEMS:
            raise ValueError("SearXNG result-item limit is outside the safe bound")
        self.endpoint_url = endpoint_url
        self.allowed_host = allowed_host
        self._session_factory = session_factory
        self._timeout = timeout
        self._max_response_bytes = max_response_bytes
        self._max_result_items = max_result_items

    @staticmethod
    def _validate_query(query: str, limit: int) -> str:
        if (not isinstance(query, str) or not 3 <= len(query.strip()) <= 300
                or any(ord(char) < 0x20 or ord(char) == 0x7F for char in query)):
            raise ValueError("SearXNG query is outside the safe bound")
        if type(limit) is not int or not 1 <= limit <= 10:
            raise ValueError("SearXNG result limit is outside the safe bound")
        return query.strip()

    def search_urls(self, query: str, *, limit: int) -> tuple[str, ...]:
        """Perform one anonymous GET and return only URL strings.

        SearXNG's JSON format must be enabled by the configured instance. A
        disabled JSON API, HTTP redirect or malformed response fails closed;
        this adapter never falls back to HTML or follows redirects.
        """
        query = self._validate_query(query, limit)
        try:
            session = self._session_factory()
        except Exception:
            raise SearchBackendError(SearchBackendRejection.REQUEST_FAILED) from None

        response = None
        try:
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
            try:
                response = session.get(
                    self.endpoint_url,
                    params={
                        "q": query,
                        "format": "json",
                        "safesearch": "2",
                        "pageno": "1",
                    },
                    headers={
                        "Accept": "application/json",
                        "Accept-Encoding": "identity",
                        "User-Agent": "YourAssistantAgent-ReadOnlySearch/1.0",
                    },
                    timeout=self._timeout,
                    allow_redirects=False,
                    stream=True,
                    auth=None,
                    cookies={},
                )
            except (requests.RequestException, OSError):
                # Suppress exception text: HTTP client errors can include the
                # query string from the request URL.
                raise SearchBackendError(SearchBackendRejection.REQUEST_FAILED) from None

            if response.status_code != 200:
                raise SearchBackendError(SearchBackendRejection.HTTP_STATUS)
            content_type = response.headers.get("Content-Type", "")
            if (not isinstance(content_type, str)
                    or content_type.split(";", 1)[0].strip().lower() != "application/json"):
                raise SearchBackendError(SearchBackendRejection.UNSUPPORTED_CONTENT_TYPE)
            declared_length = response.headers.get("Content-Length")
            expected_length = None
            if declared_length is not None:
                if not isinstance(declared_length, str) or not _CONTENT_LENGTH.fullmatch(declared_length):
                    raise SearchBackendError(SearchBackendRejection.INVALID_RESPONSE)
                expected_length = int(declared_length)
                if not 1 <= expected_length <= self._max_response_bytes:
                    raise SearchBackendError(SearchBackendRejection.RESPONSE_TOO_LARGE)

            body = bytearray()
            try:
                for chunk in response.iter_content(chunk_size=32768):
                    if chunk:
                        if not isinstance(chunk, bytes):
                            raise SearchBackendError(SearchBackendRejection.INVALID_RESPONSE)
                        body.extend(chunk)
                        if len(body) > self._max_response_bytes:
                            raise SearchBackendError(SearchBackendRejection.RESPONSE_TOO_LARGE)
            except (requests.RequestException, OSError):
                raise SearchBackendError(SearchBackendRejection.REQUEST_FAILED) from None
            if not body or (expected_length is not None and len(body) != expected_length):
                raise SearchBackendError(SearchBackendRejection.INVALID_RESPONSE)
            try:
                payload = json.loads(bytes(body).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
                raise SearchBackendError(SearchBackendRejection.INVALID_RESPONSE) from None
            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise SearchBackendError(SearchBackendRejection.INVALID_RESPONSE)
            results = payload["results"]
            if len(results) > self._max_result_items:
                raise SearchBackendError(SearchBackendRejection.TOO_MANY_RESULTS)

            urls: list[str] = []
            seen: set[str] = set()
            for result in results:
                if not isinstance(result, dict):
                    continue
                # Deliberately read only "url"; title, content, answers and
                # suggestions are untrusted text and are never returned.
                candidate = result.get("url")
                if (not isinstance(candidate, str) or not 1 <= len(candidate) <= 2048
                        or any(char.isspace() or ord(char) < 0x20 or ord(char) == 0x7F for char in candidate)
                        or candidate in seen):
                    continue
                seen.add(candidate)
                urls.append(candidate)
                if len(urls) >= limit:
                    break
            return tuple(urls)
        finally:
            try:
                if response is not None:
                    response.close()
            finally:
                try:
                    if hasattr(session, "cookies"):
                        session.cookies.clear()
                finally:
                    session.close()
