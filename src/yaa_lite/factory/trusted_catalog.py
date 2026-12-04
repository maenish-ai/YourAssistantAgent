"""F2.1 signed dependency-catalog verification.

This module verifies offline Ed25519-signed PyPI metadata. It never fetches,
installs, unpacks or executes packages. Trust keys and the anti-rollback floor
must be supplied by the caller from an independently protected trust store.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import re
from types import MappingProxyType
from typing import Mapping
from urllib.parse import urlsplit

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

MAX_CATALOG_BYTES = 1024 * 1024
MAX_CATALOG_PACKAGES = 4096
MAX_CATALOG_VALIDITY = timedelta(days=30)
MAX_ADVISORY_AGE = timedelta(days=7)
_CLOCK_SKEW = timedelta(minutes=5)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_KEY_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_PACKAGE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_VERSION = re.compile(
    r"^(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
    r"(?:\+[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?$"
)
_CATALOG_ID = re.compile(r"^[a-z][a-z0-9._-]{0,63}$")
_LICENSE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+:-]{0,127}$")
_ADVISORY_ID = re.compile(r"^(?:CVE-\d{4}-\d{4,}|GHSA-[A-Za-z0-9-]{4,})$")
_LICENSE_TOKEN = re.compile(r"\s*(\(|\)|AND\b|OR\b|WITH\b|[A-Za-z0-9][A-Za-z0-9.+:-]*)", re.I)
_VERIFIED_MARKER = object()


class TrustedCatalogError(ValueError):
    """A signed dependency catalog is malformed, untrusted or stale."""


@dataclass(frozen=True)
class CatalogPackage:
    name: str
    version: str
    sha256: str
    registry_id: str
    source_url: str
    license_expression: str
    advisory_status: str
    advisory_checked_at: str
    advisory_ids: tuple[str, ...]

    @property
    def normalized_name(self) -> str:
        return normalize_package_name(self.name)


@dataclass(frozen=True)
class LicensePolicy:
    """Caller-owned SPDX identifier allowlist; no implicit license is approved."""

    policy_id: str
    allowed_license_ids: frozenset[str]

    def __post_init__(self) -> None:
        if not isinstance(self.policy_id, str) or not _CATALOG_ID.fullmatch(self.policy_id):
            raise TrustedCatalogError("License policy ID is invalid.")
        values = self.allowed_license_ids
        if not isinstance(values, (set, frozenset)) or not values:
            raise TrustedCatalogError("License policy must contain an explicit non-empty allowlist.")
        normalized = frozenset(values)
        if any(
            not isinstance(item, str) or not _LICENSE_ID.fullmatch(item)
            or item.upper() in {"AND", "OR", "WITH"}
            for item in normalized
        ):
            raise TrustedCatalogError("License policy contains an invalid SPDX identifier.")
        object.__setattr__(self, "allowed_license_ids", normalized)


@dataclass(frozen=True)
class VerifiedCatalog:
    catalog_id: str
    sequence: int
    issued_at: str
    expires_at: str
    key_id: str
    packages: tuple[CatalogPackage, ...]
    payload_sha256: str
    _verification_marker: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class CatalogGateResult:
    allowed: bool
    blockers: tuple[str, ...]
    catalog_id: str
    sequence: int
    payload_sha256: str
    key_id: str
    license_policy_id: str | None = None


def normalize_package_name(name: str) -> str:
    """Apply the PEP 503 name normalization used by Python package indexes."""
    if not isinstance(name, str) or not _PACKAGE_NAME.fullmatch(name):
        raise TrustedCatalogError("Package name is invalid.")
    return re.sub(r"[-_.]+", "-", name).lower()


def _canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise TrustedCatalogError("Catalog JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise TrustedCatalogError("Catalog JSON contains a non-standard numeric constant.")


def _parse_json(raw: bytes | str) -> dict:
    if isinstance(raw, bytes):
        if len(raw) > MAX_CATALOG_BYTES:
            raise TrustedCatalogError("Signed catalog exceeds the maximum size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise TrustedCatalogError("Signed catalog must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise TrustedCatalogError("Signed catalog must be valid UTF-8.") from exc
        if len(encoded) > MAX_CATALOG_BYTES:
            raise TrustedCatalogError("Signed catalog exceeds the maximum size.")
        text = raw
    else:
        raise TrustedCatalogError("Signed catalog input must be UTF-8 bytes or text.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except TrustedCatalogError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise TrustedCatalogError("Signed catalog is not valid strict JSON.") from exc
    if not isinstance(value, dict):
        raise TrustedCatalogError("Signed catalog envelope must be a JSON object.")
    return value


def _parse_timestamp(value: object, field_name: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise TrustedCatalogError(f"Catalog {field_name} must be an RFC 3339 UTC timestamp ending in Z.")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise TrustedCatalogError(f"Catalog {field_name} is not a valid UTC timestamp.") from exc


def _license_expression_is_valid(expression: object) -> bool:
    """Validate the conservative SPDX expression grammar (IDs, AND/OR/WITH, parentheses)."""
    if not isinstance(expression, str) or not expression or len(expression) > 256:
        return False
    tokens = []
    position = 0
    while position < len(expression):
        match = _LICENSE_TOKEN.match(expression, position)
        if not match:
            return False
        tokens.append(match.group(1))
        position = match.end()
    if not tokens:
        return False
    index = 0

    def parse_atom() -> bool:
        nonlocal index
        if index >= len(tokens):
            return False
        token = tokens[index]
        if token == "(":
            index += 1
            if not parse_or() or index >= len(tokens) or tokens[index] != ")":
                return False
            index += 1
            return True
        if token in {"AND", "OR", "WITH", ")", "("}:
            return False
        index += 1
        return True

    def parse_with() -> bool:
        nonlocal index
        atom_start = index
        if not parse_atom():
            return False
        # SPDX WITH applies to one license identifier, not a parenthesized expression.
        if index < len(tokens) and tokens[index].upper() == "WITH":
            if tokens[atom_start] == "(":
                return False
            index += 1
            if index >= len(tokens) or tokens[index].upper() in {"AND", "OR", "WITH"} or tokens[index] in {"(", ")"}:
                return False
            index += 1
        return True

    def parse_and() -> bool:
        nonlocal index
        if not parse_with():
            return False
        while index < len(tokens) and tokens[index].upper() == "AND":
            index += 1
            if not parse_with():
                return False
        return True

    def parse_or() -> bool:
        nonlocal index
        if not parse_and():
            return False
        while index < len(tokens) and tokens[index].upper() == "OR":
            index += 1
            if not parse_and():
                return False
        return True

    return parse_or() and index == len(tokens)


def _license_expression_identifiers(expression: str) -> frozenset[str]:
    if not _license_expression_is_valid(expression):
        raise TrustedCatalogError("Catalog package SPDX license expression is invalid.")
    identifiers = set()
    for match in _LICENSE_TOKEN.finditer(expression):
        token = match.group(1)
        if token not in {"(", ")"} and token.upper() not in {"AND", "OR", "WITH"}:
            identifiers.add(token)
    return frozenset(identifiers)


def _validate_source_url(name: str, version: str, source_url: object) -> str:
    normalized = normalize_package_name(name)
    expected_path = f"/project/{normalized}/{version}/"
    if not isinstance(source_url, str) or len(source_url) > 512:
        raise TrustedCatalogError("Catalog package source URL is invalid.")
    try:
        parsed = urlsplit(source_url)
        invalid = (
            parsed.scheme != "https" or parsed.netloc != "pypi.org" or parsed.hostname != "pypi.org"
            or parsed.username is not None or parsed.password is not None or parsed.port is not None
            or parsed.query or parsed.fragment or parsed.path != expected_path
        )
    except ValueError:
        invalid = True
    if invalid:
        raise TrustedCatalogError("Catalog package source URL must be the canonical HTTPS PyPI project URL.")
    return source_url


def _parse_package(value: object, issued_at: datetime, now: datetime) -> CatalogPackage:
    required = {
        "name", "version", "sha256", "registry_id", "source_url", "license_expression",
        "advisory_status", "advisory_checked_at", "advisory_ids",
    }
    if not isinstance(value, dict) or set(value) != required:
        raise TrustedCatalogError("Catalog package entry has missing or unsupported fields.")
    name = value["name"]
    if not isinstance(name, str) or not _PACKAGE_NAME.fullmatch(name):
        raise TrustedCatalogError("Catalog package name is invalid.")
    version = value["version"]
    if not isinstance(version, str) or not _VERSION.fullmatch(version):
        raise TrustedCatalogError("Catalog package version must be exact and immutable.")
    digest = value["sha256"]
    if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
        raise TrustedCatalogError("Catalog package SHA-256 digest is invalid.")
    if value["registry_id"] != "pypi.org":
        raise TrustedCatalogError("Only the explicitly supported pypi.org registry is accepted.")
    source_url = _validate_source_url(name, version, value["source_url"])
    license_expression = value["license_expression"]
    if not _license_expression_is_valid(license_expression):
        raise TrustedCatalogError("Catalog package SPDX license expression is invalid.")
    status = value["advisory_status"]
    if not isinstance(status, str) or status not in {"clear", "affected", "unknown"}:
        raise TrustedCatalogError("Catalog advisory status is invalid.")
    checked_at_text = value["advisory_checked_at"]
    checked_at = _parse_timestamp(checked_at_text, "advisory_checked_at")
    if checked_at > issued_at + _CLOCK_SKEW or checked_at > now + _CLOCK_SKEW:
        raise TrustedCatalogError("Catalog advisory check time is in the future.")
    if now - checked_at > MAX_ADVISORY_AGE:
        raise TrustedCatalogError("Catalog advisory metadata is stale.")
    advisory_ids = value["advisory_ids"]
    if not isinstance(advisory_ids, list) or len(advisory_ids) > 32:
        raise TrustedCatalogError("Catalog advisory identifiers are invalid or too numerous.")
    if any(not isinstance(item, str) or not _ADVISORY_ID.fullmatch(item) for item in advisory_ids):
        raise TrustedCatalogError("Catalog contains an invalid advisory identifier.")
    if advisory_ids != sorted(set(advisory_ids)):
        raise TrustedCatalogError("Catalog advisory identifiers must be unique and sorted.")
    if status == "clear" and advisory_ids:
        raise TrustedCatalogError("A clear advisory status cannot include affected advisory identifiers.")
    if status == "affected" and not advisory_ids:
        raise TrustedCatalogError("An affected advisory status must identify at least one advisory.")
    return CatalogPackage(
        name=name,
        version=version,
        sha256=digest,
        registry_id="pypi.org",
        source_url=source_url,
        license_expression=license_expression,
        advisory_status=status,
        advisory_checked_at=checked_at_text,
        advisory_ids=tuple(advisory_ids),
    )


def _validate_payload(value: object, now: datetime) -> tuple[str, int, str, str, tuple[CatalogPackage, ...]]:
    required = {"schema_version", "catalog_id", "sequence", "issued_at", "expires_at", "packages"}
    if not isinstance(value, dict) or set(value) != required:
        raise TrustedCatalogError("Catalog payload has missing or unsupported fields.")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise TrustedCatalogError("Unsupported signed catalog schema version.")
    catalog_id = value["catalog_id"]
    if not isinstance(catalog_id, str) or not _CATALOG_ID.fullmatch(catalog_id):
        raise TrustedCatalogError("Catalog identifier is invalid.")
    sequence = value["sequence"]
    if type(sequence) is not int or sequence < 1:
        raise TrustedCatalogError("Catalog sequence must be a positive integer.")
    issued_text = value["issued_at"]
    expires_text = value["expires_at"]
    issued = _parse_timestamp(issued_text, "issued_at")
    expires = _parse_timestamp(expires_text, "expires_at")
    if expires <= issued or expires - issued > MAX_CATALOG_VALIDITY:
        raise TrustedCatalogError("Catalog validity interval is invalid or exceeds 30 days.")
    if issued > now + _CLOCK_SKEW:
        raise TrustedCatalogError("Catalog issue time is in the future.")
    if now < issued - _CLOCK_SKEW or now > expires:
        raise TrustedCatalogError("Signed catalog is not currently valid.")
    raw_packages = value["packages"]
    if not isinstance(raw_packages, list) or len(raw_packages) > MAX_CATALOG_PACKAGES:
        raise TrustedCatalogError("Catalog package list is invalid or exceeds its limit.")
    packages = tuple(_parse_package(item, issued, now) for item in raw_packages)
    identities = [(item.normalized_name, item.version) for item in packages]
    if identities != sorted(identities) or len(identities) != len(set(identities)):
        raise TrustedCatalogError("Catalog packages must be uniquely sorted by normalized name and version.")
    return catalog_id, sequence, issued_text, expires_text, packages


def verify_signed_catalog(
    raw: bytes | str,
    trust_store: Mapping[str, bytes],
    *,
    minimum_sequence: int,
    now: datetime | None = None,
    revoked_key_ids: frozenset[str] | set[str] = frozenset(),
) -> VerifiedCatalog:
    """Verify an offline Ed25519 catalog against explicit trusted public keys.

    ``minimum_sequence`` must be the caller's persisted high-water mark for this
    catalog. Key rotation is performed by updating the external trust store;
    revoked key IDs must be passed explicitly. No key is embedded in the repo.
    """
    if type(minimum_sequence) is not int or minimum_sequence < 0:
        raise TrustedCatalogError("Catalog anti-rollback sequence floor is invalid.")
    if not isinstance(trust_store, Mapping):
        raise TrustedCatalogError("A trusted catalog key mapping is required.")
    if not isinstance(revoked_key_ids, (set, frozenset)):
        raise TrustedCatalogError("Revoked catalog key IDs must be a set.")
    current = now or datetime.now(timezone.utc)
    if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise TrustedCatalogError("Verification time must be timezone-aware.")
    current = current.astimezone(timezone.utc)
    envelope = _parse_json(raw)
    if set(envelope) != {"schema_version", "key_id", "payload", "signature"}:
        raise TrustedCatalogError("Signed catalog envelope has missing or unsupported fields.")
    if type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise TrustedCatalogError("Unsupported signed catalog envelope version.")
    key_id = envelope["key_id"]
    if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id):
        raise TrustedCatalogError("Catalog signing key ID is invalid.")
    if key_id in revoked_key_ids:
        raise TrustedCatalogError("Catalog signing key has been revoked.")
    public_bytes = trust_store.get(key_id)
    if not isinstance(public_bytes, bytes) or len(public_bytes) != 32:
        raise TrustedCatalogError("Catalog signing key is not present in the trusted key store.")
    signature_text = envelope["signature"]
    if not isinstance(signature_text, str) or len(signature_text) > 128:
        raise TrustedCatalogError("Catalog signature encoding is invalid.")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise TrustedCatalogError("Catalog signature is not valid base64.") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
        raise TrustedCatalogError("Catalog signature must be canonical 64-byte Ed25519 base64.")
    payload = envelope["payload"]
    catalog_id, sequence, issued_text, expires_text, packages = _validate_payload(payload, current)
    if sequence < minimum_sequence:
        raise TrustedCatalogError("Signed catalog sequence is older than the persisted anti-rollback floor.")
    signed_bytes = _canonical_json(payload)
    try:
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(signature, signed_bytes)
    except (InvalidSignature, ValueError) as exc:
        raise TrustedCatalogError("Signed catalog signature verification failed.") from exc
    return VerifiedCatalog(
        catalog_id=catalog_id,
        sequence=sequence,
        issued_at=issued_text,
        expires_at=expires_text,
        key_id=key_id,
        packages=packages,
        payload_sha256=sha256(signed_bytes).hexdigest(),
        _verification_marker=_VERIFIED_MARKER,
    )


def _require_verified(catalog: object) -> VerifiedCatalog:
    if not isinstance(catalog, VerifiedCatalog) or catalog._verification_marker is not _VERIFIED_MARKER:
        raise TrustedCatalogError("Dependency metadata requires a catalog verified by this module.")
    return catalog


def catalog_metadata_for_lock(lock: object, catalog: VerifiedCatalog) -> Mapping[tuple[str, str], CatalogPackage]:
    """Return catalog records matching every lock entry, including exact hashes."""
    verified = _require_verified(catalog)
    dependencies = getattr(lock, "dependencies", None)
    if not isinstance(dependencies, tuple) or len(dependencies) > 128:
        raise TrustedCatalogError("Dependency lock entries are invalid or exceed the supported limit.")
    catalog_entries = {(item.normalized_name, item.version): item for item in verified.packages}
    matched = {}
    seen_names = set()
    for dependency in dependencies:
        try:
            normalized = normalize_package_name(dependency.name)
            version = dependency.version
            digest = dependency.sha256
        except (AttributeError, TrustedCatalogError) as exc:
            raise TrustedCatalogError("Dependency lock contains an invalid package identity.") from exc
        if not isinstance(version, str) or not _VERSION.fullmatch(version) or not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise TrustedCatalogError("Dependency lock contains an invalid version or SHA-256 digest.")
        if normalized in seen_names:
            raise TrustedCatalogError("Dependency lock contains PEP 503-equivalent package names.")
        seen_names.add(normalized)
        package = catalog_entries.get((normalized, version))
        if package is None:
            raise TrustedCatalogError(f"Trusted catalog has no entry for {dependency.name} {version}.")
        if package.sha256 != digest:
            raise TrustedCatalogError(f"Trusted catalog digest does not match {dependency.name} {version}.")
        matched[(normalized, version)] = package
    return MappingProxyType(matched)


def evaluate_dependency_catalog(
    lock: object,
    catalog: VerifiedCatalog,
    *,
    license_policy: LicensePolicy | None = None,
) -> CatalogGateResult:
    """Require signed source/advisory data and an explicit SPDX license allowlist."""
    verified = _require_verified(catalog)
    blockers = []
    try:
        matched = catalog_metadata_for_lock(lock, verified)
    except TrustedCatalogError as exc:
        matched = {}
        blockers.append(str(exc))
    dependencies = getattr(lock, "dependencies", ())
    if not isinstance(dependencies, tuple):
        dependencies = ()
    if dependencies and license_policy is None:
        blockers.append("An explicit license policy is required for dependency release.")
    elif license_policy is not None and not isinstance(license_policy, LicensePolicy):
        blockers.append("Dependency release requires a validated license policy.")
    for dependency in dependencies:
        try:
            normalized = normalize_package_name(dependency.name)
            package = matched.get((normalized, dependency.version))
        except (AttributeError, TrustedCatalogError):
            continue
        if package is None:
            continue
        if package.registry_id != "pypi.org":
            blockers.append(f"{package.name}: source registry is not an approved registry")
        if isinstance(license_policy, LicensePolicy):
            license_ids = _license_expression_identifiers(package.license_expression)
            disallowed = sorted(license_ids - license_policy.allowed_license_ids)
            if disallowed:
                blockers.append(
                    f"{package.name}: license IDs are not allowed by {license_policy.policy_id}: {', '.join(disallowed)}"
                )
        if package.advisory_status != "clear":
            if package.advisory_status == "affected":
                identifiers = ", ".join(package.advisory_ids)
                blockers.append(f"{package.name}: affected by {identifiers}")
            else:
                blockers.append(f"{package.name}: vulnerability/advisory status is unknown")
    return CatalogGateResult(
        allowed=not blockers,
        blockers=tuple(blockers),
        catalog_id=verified.catalog_id,
        sequence=verified.sequence,
        payload_sha256=verified.payload_sha256,
        key_id=verified.key_id,
        license_policy_id=license_policy.policy_id if isinstance(license_policy, LicensePolicy) else None,
    )


__all__ = [
    "CatalogGateResult",
    "CatalogPackage",
    "LicensePolicy",
    "TrustedCatalogError",
    "VerifiedCatalog",
    "catalog_metadata_for_lock",
    "evaluate_dependency_catalog",
    "normalize_package_name",
    "verify_signed_catalog",
]
