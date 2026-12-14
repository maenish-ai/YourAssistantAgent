"""Strict OSV vulnerability-detail parsing and alias reconciliation."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
import re
from typing import Callable, Sequence

from .catalog_sources import AdvisoryReconciliation

MAX_OSV_DETAIL_BYTES = 1024 * 1024
MAX_OSV_ALIAS_IDS = 64
MAX_OSV_DETAIL_RECORDS = 4096
_ADVISORY_ID = re.compile(
    r"^(?:CVE-\d{4}-\d{4,}|GHSA-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}|PYSEC-\d{4}-\d+)$"
)


class OSVAliasError(ValueError):
    """OSV alias evidence is malformed, incomplete or inconsistent."""


@dataclass(frozen=True)
class OSVAliasDetail:
    identifier: str
    aliases: tuple[str, ...]
    response_sha256: str


@dataclass(frozen=True)
class OSVAliasResolution:
    identifiers: tuple[str, ...]
    details: tuple[OSVAliasDetail, ...]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise OSVAliasError("OSV detail JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise OSVAliasError("OSV detail JSON contains a non-standard numeric constant.")


def parse_osv_vulnerability_detail(raw_response: bytes | str, expected_id: str) -> OSVAliasDetail:
    if not isinstance(expected_id, str) or not _ADVISORY_ID.fullmatch(expected_id):
        raise OSVAliasError("Requested OSV vulnerability identifier is invalid.")
    if isinstance(raw_response, bytes):
        if len(raw_response) > MAX_OSV_DETAIL_BYTES:
            raise OSVAliasError("OSV vulnerability detail exceeds the maximum size.")
        try:
            text = raw_response.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise OSVAliasError("OSV vulnerability detail must be valid UTF-8.") from exc
        encoded = raw_response
    elif isinstance(raw_response, str):
        try:
            encoded = raw_response.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise OSVAliasError("OSV vulnerability detail must be valid UTF-8.") from exc
        if len(encoded) > MAX_OSV_DETAIL_BYTES:
            raise OSVAliasError("OSV vulnerability detail exceeds the maximum size.")
        text = raw_response
    else:
        raise OSVAliasError("OSV vulnerability detail must be UTF-8 bytes or text.")
    try:
        payload = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except OSVAliasError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise OSVAliasError("OSV vulnerability detail is not valid strict JSON.") from exc
    if not isinstance(payload, dict) or payload.get("id") != expected_id:
        raise OSVAliasError("OSV vulnerability detail ID does not match the requested identifier.")
    aliases = payload.get("aliases", [])
    if not isinstance(aliases, list) or len(aliases) > MAX_OSV_ALIAS_IDS:
        raise OSVAliasError("OSV vulnerability aliases are invalid or too numerous.")
    if any(not isinstance(alias, str) or not _ADVISORY_ID.fullmatch(alias) for alias in aliases):
        raise OSVAliasError("OSV vulnerability detail contains an unsupported alias identifier.")
    if len(aliases) != len(set(aliases)):
        raise OSVAliasError("OSV vulnerability detail contains duplicate aliases.")
    return OSVAliasDetail(
        identifier=expected_id,
        aliases=tuple(sorted(aliases)),
        response_sha256=sha256(encoded).hexdigest(),
    )


def resolve_osv_advisory_aliases(
    identifiers: Sequence[str],
    fetch_detail: Callable[[str], bytes | str],
) -> OSVAliasResolution:
    """Expand IDs with authoritative OSV aliases; any missing detail fails closed."""
    if not isinstance(identifiers, (list, tuple, set, frozenset)) or len(identifiers) > MAX_OSV_DETAIL_RECORDS:
        raise OSVAliasError("OSV identifier set is invalid or exceeds the detail lookup limit.")
    if not callable(fetch_detail):
        raise OSVAliasError("An OSV vulnerability-detail fetcher is required.")
    requested = set()
    for identifier in identifiers:
        if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier):
            raise OSVAliasError("OSV query result contains an invalid advisory identifier.")
        requested.add(identifier)
    details = []
    resolved = set(requested)
    for identifier in sorted(requested):
        try:
            raw = fetch_detail(identifier)
        except Exception as exc:
            raise OSVAliasError("Could not retrieve authoritative OSV vulnerability detail.") from exc
        detail = parse_osv_vulnerability_detail(raw, identifier)
        details.append(detail)
        resolved.update(detail.aliases)
    return OSVAliasResolution(tuple(sorted(resolved)), tuple(details))


def reconcile_osv_alias_evidence(
    pypi_ids: Sequence[str],
    osv_ids: Sequence[str],
    resolution: OSVAliasResolution,
    *,
    pypi_complete: bool,
    osv_complete: bool,
) -> AdvisoryReconciliation:
    """Compare PyPI IDs with OSV IDs after authoritative alias expansion.

    The sources may name the same advisory by different aliases. At least one
    shared identifier after expansion is required; missing detail or disjoint
    non-empty sets remain unknown. Any shared affected advisory remains a
    blocker even when one source reports additional IDs.
    """
    if not isinstance(resolution, OSVAliasResolution):
        raise OSVAliasError("A verified OSV alias resolution is required.")
    if type(pypi_complete) is not bool or type(osv_complete) is not bool:
        raise OSVAliasError("Advisory source completeness flags must be boolean.")
    if not isinstance(pypi_ids, (list, tuple, set, frozenset)):
        raise OSVAliasError("PyPI advisory identifiers are invalid.")
    if not isinstance(osv_ids, (list, tuple, set, frozenset)):
        raise OSVAliasError("OSV advisory identifiers are invalid.")
    pypi = set()
    for identifier in pypi_ids:
        if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier):
            raise OSVAliasError("PyPI advisory identifier is invalid.")
        pypi.add(identifier)
    detail_map = {detail.identifier: detail for detail in resolution.details}
    expanded = set()
    missing_details = False
    for identifier in osv_ids:
        if not isinstance(identifier, str) or not _ADVISORY_ID.fullmatch(identifier):
            raise OSVAliasError("OSV advisory identifier is invalid.")
        detail = detail_map.get(identifier)
        if detail is None:
            missing_details = True
            expanded.add(identifier)
        else:
            expanded.add(identifier)
            expanded.update(detail.aliases)
    union = tuple(sorted(pypi | expanded))
    complete = pypi_complete and osv_complete and not missing_details
    if complete and not pypi and not expanded:
        status = "clear"
    elif complete and pypi and expanded and pypi.intersection(expanded):
        status = "affected"
    else:
        status = "unknown"
    return AdvisoryReconciliation(status, union)


__all__ = [
    "OSVAliasDetail",
    "OSVAliasError",
    "OSVAliasResolution",
    "parse_osv_vulnerability_detail",
    "resolve_osv_advisory_aliases",
    "reconcile_osv_alias_evidence",
]
