"""Redirect-safe, bounded HTTPS transport for F2.1 catalog sources.

The transport only retrieves metadata from the exact PyPI and OSV hosts. It
never downloads distribution archives, installs packages, or executes code.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
import re
from typing import Mapping, Sequence
from urllib.parse import unquote, urlsplit

import requests

from .trusted_catalog import normalize_package_name

MAX_PYPI_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_CORE_METADATA_BYTES = 1024 * 1024
MAX_OSV_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_OSV_BATCH_SIZE = 128
MAX_OSV_REQUEST_BYTES = 1024 * 1024
_CONNECT_TIMEOUT_SECONDS = 3.05
_READ_TIMEOUT_SECONDS = 12.0
_VERSION = re.compile(
    r"^(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
    r"(?:\+[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?$"
)
_ADVISORY_ID = re.compile(
    r"^(?:CVE-\d{4}-\d{4,}|GHSA-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}|PYSEC-\d{4}-\d+)$"
)


class CatalogTransportError(ValueError):
    """A catalog source request was unsafe, incomplete, or unavailable."""


@dataclass(frozen=True)
class CatalogHTTPResponse:
    body: bytes
    fetched_at: str
    server_date: str | None
    etag: str | None
    last_modified: str | None
    response_sha256: str
    request_sha256: str | None = None


def _server_date(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 128:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError, OverflowError):
        return None


def _safe_header(value: object) -> str | None:
    if not isinstance(value, str) or len(value) > 512 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        return None
    return value


def _validate_https_url(url: object, *, host: str, path_prefix: str, suffix: str = "") -> str:
    if not isinstance(url, str) or len(url) > 2048 or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        raise CatalogTransportError("Catalog source URL is invalid.")
    try:
        parsed = urlsplit(url)
        decoded_path = unquote(parsed.path)
        invalid = (
            parsed.scheme != "https" or parsed.hostname != host or parsed.netloc != host
            or parsed.username is not None or parsed.password is not None or parsed.port is not None
            or parsed.query or parsed.fragment or not decoded_path.startswith(path_prefix)
            or not decoded_path.endswith(suffix)
            or "%" in parsed.path or parsed.path != decoded_path
            or "\\" in decoded_path or any(part in {".", ".."} for part in decoded_path.split("/"))
        )
    except ValueError:
        invalid = True
    if invalid:
        raise CatalogTransportError("Catalog source URL is outside the exact HTTPS host/path allowlist.")
    return url


class CatalogHTTPTransport:
    """A small HTTPS-only transport with no environment proxy inheritance."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self._session = session or requests.Session()
        # Do not inherit HTTP(S)_PROXY, .netrc, or other ambient user settings.
        self._session.trust_env = False
        self._session.headers.update({"User-Agent": "YourAssistantAgent-Catalog/1.0"})

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "CatalogHTTPTransport":
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    @staticmethod
    def pypi_release_url(name: str, version: str) -> str:
        normalized = normalize_package_name(name)
        if not isinstance(version, str) or len(version) > 128 or not _VERSION.fullmatch(version):
            raise CatalogTransportError("PyPI release version is invalid.")
        return f"https://pypi.org/pypi/{normalized}/{version}/json"

    def fetch_pypi_release(self, name: str, version: str) -> CatalogHTTPResponse:
        url = self.pypi_release_url(name, version)
        return self._request("GET", url, limit=MAX_PYPI_RESPONSE_BYTES, accept="application/json")

    def fetch_pypi_metadata(self, url: str) -> CatalogHTTPResponse:
        _validate_https_url(
            url, host="files.pythonhosted.org", path_prefix="/packages/", suffix=".metadata"
        )
        return self._request(
            "GET", url, limit=MAX_CORE_METADATA_BYTES,
            accept="application/vnd.pypi.simple.v1+json, application/octet-stream, */*",
        )

    def fetch_osv_vulnerability(self, identifier: str) -> CatalogHTTPResponse:
        if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier):
            raise CatalogTransportError("OSV vulnerability identifier is invalid.")
        url = f"https://api.osv.dev/v1/vulns/{identifier}"
        return self._request("GET", url, limit=MAX_OSV_RESPONSE_BYTES, accept="application/json")

    def fetch_osv_querybatch(self, queries: Sequence[Mapping[str, object]]) -> CatalogHTTPResponse:
        if not isinstance(queries, (list, tuple)) or not 1 <= len(queries) <= MAX_OSV_BATCH_SIZE:
            raise CatalogTransportError("OSV querybatch must contain between 1 and 128 queries.")
        if any(not isinstance(query, Mapping) for query in queries):
            raise CatalogTransportError("OSV querybatch contains an invalid query.")
        payload = {"queries": [dict(q) for q in queries]}
        try:
            encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError, RecursionError) as exc:
            raise CatalogTransportError("OSV querybatch is not valid JSON data.") from exc
        if len(encoded) > MAX_OSV_REQUEST_BYTES:
            raise CatalogTransportError("OSV querybatch request exceeds the size limit.")
        url = "https://api.osv.dev/v1/querybatch"
        return self._request(
            "POST", url, limit=MAX_OSV_RESPONSE_BYTES,
            accept="application/json", json_body=payload,
        )

    def _request(
        self,
        method: str,
        url: str,
        *,
        limit: int,
        accept: str,
        json_body: dict | None = None,
    ) -> CatalogHTTPResponse:
        # Validate every URL at the final request boundary as well as at public entry points.
        parsed = urlsplit(url)
        allowed = False
        if method == "GET" and parsed.hostname == "pypi.org":
            _validate_https_url(url, host="pypi.org", path_prefix="/pypi/", suffix="/json")
            allowed = len(parsed.path.split("/")) == 5
        elif method == "GET" and parsed.hostname == "files.pythonhosted.org":
            _validate_https_url(url, host="files.pythonhosted.org", path_prefix="/packages/", suffix=".metadata")
            allowed = True
        elif method == "POST" and url == "https://api.osv.dev/v1/querybatch":
            allowed = True
        elif method == "GET" and parsed.hostname == "api.osv.dev":
            _validate_https_url(url, host="api.osv.dev", path_prefix="/v1/vulns/", suffix="")
            identifier = parsed.path.removeprefix("/v1/vulns/")
            allowed = bool(_ADVISORY_ID.fullmatch(identifier)) and parsed.path == f"/v1/vulns/{identifier}"
        if not allowed:
            raise CatalogTransportError("Catalog request is outside the source allowlist.")
        request_body = None
        request_digest = None
        headers = {"Accept": accept}
        if json_body is not None:
            try:
                request_body = json.dumps(
                    json_body, sort_keys=True, ensure_ascii=True, separators=(",", ":")
                ).encode("utf-8")
            except (TypeError, ValueError, RecursionError, UnicodeEncodeError) as exc:
                raise CatalogTransportError("Catalog request body is not valid canonical JSON data.") from exc
            request_digest = sha256(request_body).hexdigest()
            headers["Content-Type"] = "application/json"
        try:
            response = self._session.request(
                method,
                url,
                data=request_body,
                headers=headers,
                timeout=(_CONNECT_TIMEOUT_SECONDS, _READ_TIMEOUT_SECONDS),
                allow_redirects=False,
                stream=True,
                verify=True,
            )
        except requests.RequestException as exc:
            raise CatalogTransportError("Catalog source request failed.") from exc
        try:
            if 300 <= response.status_code < 400:
                raise CatalogTransportError("Catalog source redirects are not permitted.")
            if response.status_code != 200:
                raise CatalogTransportError("Catalog source returned a non-success HTTP status.")
            content_length = response.headers.get("Content-Length")
            if content_length is not None:
                if not isinstance(content_length, str) or not re.fullmatch(r"[0-9]{1,12}", content_length):
                    raise CatalogTransportError("Catalog source Content-Length is invalid.")
                declared_length = int(content_length)
                if declared_length > limit:
                    raise CatalogTransportError("Catalog source response exceeds the size limit.")
            chunks: list[bytes] = []
            total = 0
            try:
                for chunk in response.iter_content(chunk_size=64 * 1024):
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > limit:
                        raise CatalogTransportError("Catalog source response exceeds the size limit.")
                    chunks.append(chunk)
            except requests.RequestException as exc:
                raise CatalogTransportError("Catalog source response stream failed.") from exc
            body = b"".join(chunks)
            if not body:
                raise CatalogTransportError("Catalog source response is empty.")
            headers = response.headers
            return CatalogHTTPResponse(
                body=body,
                fetched_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                server_date=_server_date(headers.get("Date")),
                etag=_safe_header(headers.get("ETag")),
                last_modified=_safe_header(headers.get("Last-Modified")),
                response_sha256=sha256(body).hexdigest(),
                request_sha256=request_digest,
            )
        finally:
            response.close()


__all__ = ["CatalogHTTPResponse", "CatalogHTTPTransport", "CatalogTransportError"]
