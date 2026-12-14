"""Offline-root-signed catalog signer bundles and anchored trust lifecycle.

Root public keys are supplied by an out-of-band trust configuration. This
module never loads, stores, generates, or provisions production private keys.
"""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import re
from hashlib import sha256
from typing import Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from .catalog_anchor import (
    CatalogAnchorError,
    CatalogAnchorState,
    EncryptedCatalogSequenceLedger,
    MonotonicCatalogAnchor,
    accept_sequence_digest_with_anchor,
)
from .catalog_v2 import (
    VerifiedCatalogV2,
    _require_verified,
    verify_signed_catalog_v2,
)

MAX_TRUST_BUNDLE_BYTES = 64 * 1024
MAX_TRUST_BUNDLE_SIGNERS = 64
MAX_TRUST_BUNDLE_REVOKED_KEYS = 128
MAX_TRUST_BUNDLE_VALIDITY = timedelta(days=90)
_CLOCK_SKEW = timedelta(minutes=5)
_BUNDLE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")
_KEY_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_CATALOG_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_UTC_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_VERIFIED_MARKER = object()
_ANCHORED_MARKER = object()
_TRUST_BOUND_CATALOG_MARKER = object()


class TrustBundleError(RuntimeError):
    """The signed trust bundle or its anchored lifecycle is invalid."""


@dataclass(frozen=True)
class CatalogSigner:
    key_id: str
    public_key: bytes
    not_before: str
    not_after: str
    catalog_ids: tuple[str, ...]


@dataclass(frozen=True)
class VerifiedTrustBundle:
    bundle_id: str
    sequence: int
    issued_at: str
    expires_at: str
    root_key_id: str
    root_public_key_sha256: str
    signers: tuple[CatalogSigner, ...]
    revoked_key_ids: tuple[str, ...]
    bundle_sha256: str
    _verification_marker: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class AnchoredTrustBundle:
    bundle: VerifiedTrustBundle
    anchor_id: str
    receipt: CatalogAnchorState
    _anchor_marker: object = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class TrustBoundCatalogV2:
    catalog: VerifiedCatalogV2
    trust_bundle: AnchoredTrustBundle
    _trust_marker: object = field(default=None, repr=False, compare=False)


def _canonical_json(value: object) -> bytes:
    try:
        return json.dumps(
            value, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise TrustBundleError("Trust bundle data is not canonical JSON.") from exc


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise TrustBundleError("Trust bundle JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value):
    raise TrustBundleError("Trust bundle JSON contains a non-standard numeric constant.")


def _parse_json(raw: bytes | str) -> dict:
    if isinstance(raw, bytes):
        if len(raw) > MAX_TRUST_BUNDLE_BYTES:
            raise TrustBundleError("Trust bundle exceeds the maximum size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise TrustBundleError("Trust bundle must be valid UTF-8.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise TrustBundleError("Trust bundle must be valid UTF-8.") from exc
        if len(encoded) > MAX_TRUST_BUNDLE_BYTES:
            raise TrustBundleError("Trust bundle exceeds the maximum size.")
        text = raw
    else:
        raise TrustBundleError("Trust bundle input must be UTF-8 bytes or text.")
    try:
        value = json.loads(
            text, object_pairs_hook=_unique_object, parse_constant=_reject_constant
        )
    except TrustBundleError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise TrustBundleError("Trust bundle is not valid strict JSON.") from exc
    if not isinstance(value, dict):
        raise TrustBundleError("Trust bundle envelope must be a JSON object.")
    return value


def _parse_utc(value: object, label: str) -> datetime:
    if not isinstance(value, str) or not _UTC_TIMESTAMP.fullmatch(value):
        raise TrustBundleError(f"Trust bundle {label} must be a canonical UTC timestamp.")
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise TrustBundleError(f"Trust bundle {label} is not a valid UTC timestamp.") from exc


def _validate_payload(payload: object, current: datetime):
    if not isinstance(payload, dict) or set(payload) != {
        "schema_version", "bundle_id", "sequence", "issued_at", "expires_at",
        "signers", "revoked_key_ids",
    }:
        raise TrustBundleError("Trust bundle payload has missing or unsupported fields.")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise TrustBundleError("Unsupported trust bundle schema version.")
    bundle_id = payload["bundle_id"]
    if not isinstance(bundle_id, str) or not _BUNDLE_ID.fullmatch(bundle_id):
        raise TrustBundleError("Trust bundle identity is invalid.")
    sequence = payload["sequence"]
    if type(sequence) is not int or sequence < 1:
        raise TrustBundleError("Trust bundle sequence is invalid.")
    issued = _parse_utc(payload["issued_at"], "issued_at")
    expires = _parse_utc(payload["expires_at"], "expires_at")
    if issued > current + _CLOCK_SKEW:
        raise TrustBundleError("Trust bundle issue time is in the future.")
    if expires <= current or expires <= issued:
        raise TrustBundleError("Trust bundle is not currently valid.")
    if expires - issued > MAX_TRUST_BUNDLE_VALIDITY:
        raise TrustBundleError("Trust bundle validity exceeds 90 days.")

    raw_signers = payload["signers"]
    if not isinstance(raw_signers, list) or not 1 <= len(raw_signers) <= MAX_TRUST_BUNDLE_SIGNERS:
        raise TrustBundleError("Trust bundle signer list is invalid or too large.")
    signers = []
    seen_signers = set()
    for item in raw_signers:
        if not isinstance(item, dict) or set(item) != {
            "key_id", "public_key", "not_before", "not_after", "catalog_ids",
        }:
            raise TrustBundleError("Trust bundle signer entry has missing or unsupported fields.")
        key_id = item["key_id"]
        if not isinstance(key_id, str) or not _KEY_ID.fullmatch(key_id) or key_id in seen_signers:
            raise TrustBundleError("Trust bundle signer key ID is invalid or duplicated.")
        seen_signers.add(key_id)
        encoded_key = item["public_key"]
        if not isinstance(encoded_key, str) or len(encoded_key) > 64:
            raise TrustBundleError("Trust bundle signer public key encoding is invalid.")
        try:
            public_key = base64.b64decode(encoded_key, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise TrustBundleError("Trust bundle signer public key is not valid base64.") from exc
        if len(public_key) != 32 or base64.b64encode(public_key).decode("ascii") != encoded_key:
            raise TrustBundleError("Trust bundle signer public key must be canonical 32-byte Ed25519 base64.")
        not_before = _parse_utc(item["not_before"], "signer not_before")
        not_after = _parse_utc(item["not_after"], "signer not_after")
        if not_before >= not_after or not_after <= issued or not_before >= expires:
            raise TrustBundleError("Trust bundle signer validity window is invalid or does not overlap the bundle.")
        raw_catalog_ids = item["catalog_ids"]
        if (not isinstance(raw_catalog_ids, list) or not 1 <= len(raw_catalog_ids) <= 16
                or any(not isinstance(value, str) or not _CATALOG_ID.fullmatch(value) for value in raw_catalog_ids)
                or raw_catalog_ids != sorted(set(raw_catalog_ids))):
            raise TrustBundleError("Trust bundle signer catalog scope is invalid or non-canonical.")
        signers.append(CatalogSigner(
            key_id=key_id,
            public_key=public_key,
            not_before=item["not_before"],
            not_after=item["not_after"],
            catalog_ids=tuple(raw_catalog_ids),
        ))
    if [item.key_id for item in signers] != sorted(seen_signers):
        raise TrustBundleError("Trust bundle signers must be uniquely sorted by key ID.")

    raw_revoked = payload["revoked_key_ids"]
    if (not isinstance(raw_revoked, list) or len(raw_revoked) > MAX_TRUST_BUNDLE_REVOKED_KEYS
            or any(not isinstance(value, str) or not _KEY_ID.fullmatch(value) for value in raw_revoked)
            or raw_revoked != sorted(set(raw_revoked))):
        raise TrustBundleError("Trust bundle revoked-key list is invalid or non-canonical.")
    if seen_signers.intersection(raw_revoked):
        raise TrustBundleError("A trust bundle cannot activate and revoke the same signer key.")
    return bundle_id, sequence, payload["issued_at"], payload["expires_at"], tuple(signers), tuple(raw_revoked)


def sign_trust_bundle(
    payload: Mapping[str, object],
    root_key_id: str,
    private_key: Ed25519PrivateKey,
    *,
    now: datetime | None = None,
) -> bytes:
    """Sign a trust bundle with a caller-supplied offline-root key."""
    if not isinstance(payload, Mapping) or not isinstance(private_key, Ed25519PrivateKey):
        raise TrustBundleError("Trust bundle signing requires a payload and an injected Ed25519 private key.")
    if not isinstance(root_key_id, str) or not _KEY_ID.fullmatch(root_key_id):
        raise TrustBundleError("Trust bundle root key ID is invalid.")
    current = now or datetime.now(timezone.utc)
    if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise TrustBundleError("Trust bundle signing time must be timezone-aware.")
    payload_value = dict(payload)
    _validate_payload(payload_value, current.astimezone(timezone.utc))
    signed = _canonical_json({
        "schema_version": 1,
        "root_key_id": root_key_id,
        "payload": payload_value,
    })
    envelope = {
        "schema_version": 1,
        "root_key_id": root_key_id,
        "payload": payload_value,
        "signature": base64.b64encode(private_key.sign(signed)).decode("ascii"),
    }
    encoded = _canonical_json(envelope)
    if len(encoded) > MAX_TRUST_BUNDLE_BYTES:
        raise TrustBundleError("Signed trust bundle exceeds the maximum size.")
    return encoded


def verify_signed_trust_bundle(
    raw: bytes | str,
    root_trust_store: Mapping[str, bytes],
    *,
    minimum_sequence: int,
    now: datetime | None = None,
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
) -> VerifiedTrustBundle:
    """Verify an offline-root-signed bundle against explicitly pinned root keys."""
    if type(minimum_sequence) is not int or minimum_sequence < 0:
        raise TrustBundleError("Trust bundle anti-rollback floor is invalid.")
    if not isinstance(root_trust_store, Mapping) or not isinstance(revoked_root_key_ids, (set, frozenset)):
        raise TrustBundleError("An explicit root trust store and revoked-root set are required.")
    current = now or datetime.now(timezone.utc)
    if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise TrustBundleError("Trust bundle verification time must be timezone-aware.")
    current = current.astimezone(timezone.utc)
    envelope = _parse_json(raw)
    if set(envelope) != {"schema_version", "root_key_id", "payload", "signature"}:
        raise TrustBundleError("Signed trust bundle envelope has missing or unsupported fields.")
    if type(envelope["schema_version"]) is not int or envelope["schema_version"] != 1:
        raise TrustBundleError("Unsupported signed trust bundle envelope version.")
    root_key_id = envelope["root_key_id"]
    if not isinstance(root_key_id, str) or not _KEY_ID.fullmatch(root_key_id):
        raise TrustBundleError("Trust bundle root key ID is invalid.")
    if root_key_id in revoked_root_key_ids:
        raise TrustBundleError("Trust bundle root signing key has been revoked.")
    root_public = root_trust_store.get(root_key_id)
    if not isinstance(root_public, bytes) or len(root_public) != 32:
        raise TrustBundleError("Trust bundle root signing key is not present in the pinned root store.")
    signature_text = envelope["signature"]
    if not isinstance(signature_text, str) or len(signature_text) > 128:
        raise TrustBundleError("Trust bundle signature encoding is invalid.")
    try:
        signature = base64.b64decode(signature_text, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise TrustBundleError("Trust bundle signature is not valid base64.") from exc
    if len(signature) != 64 or base64.b64encode(signature).decode("ascii") != signature_text:
        raise TrustBundleError("Trust bundle signature must be canonical 64-byte Ed25519 base64.")
    payload = envelope["payload"]
    bundle_id, sequence, issued, expires, signers, revoked = _validate_payload(payload, current)
    if sequence < minimum_sequence:
        raise TrustBundleError("Signed trust bundle sequence is older than the supplied anti-rollback floor.")
    signed = _canonical_json({
        "schema_version": 1,
        "root_key_id": root_key_id,
        "payload": payload,
    })
    try:
        Ed25519PublicKey.from_public_bytes(root_public).verify(signature, signed)
    except (InvalidSignature, ValueError) as exc:
        raise TrustBundleError("Signed trust bundle root signature verification failed.") from exc
    return VerifiedTrustBundle(
        bundle_id=bundle_id,
        sequence=sequence,
        issued_at=issued,
        expires_at=expires,
        root_key_id=root_key_id,
        root_public_key_sha256=sha256(root_public).hexdigest(),
        signers=signers,
        revoked_key_ids=revoked,
        bundle_sha256=sha256(_canonical_json(envelope)).hexdigest(),
        _verification_marker=_VERIFIED_MARKER,
    )


def _require_verified_trust_bundle(value: object) -> VerifiedTrustBundle:
    if not isinstance(value, VerifiedTrustBundle) or value._verification_marker is not _VERIFIED_MARKER:
        raise TrustBundleError("Trust metadata requires a bundle verified by this module.")
    if (not isinstance(value.bundle_sha256, str) or not _SHA256.fullmatch(value.bundle_sha256)
            or not isinstance(value.root_public_key_sha256, str)
            or not _SHA256.fullmatch(value.root_public_key_sha256)):
        raise TrustBundleError("Verified trust bundle digest or root pin fingerprint is malformed.")
    return value


def _trust_bundle_anchor_id(bundle_id: str) -> str:
    if not isinstance(bundle_id, str) or not _BUNDLE_ID.fullmatch(bundle_id):
        raise TrustBundleError("Trust bundle identity is invalid.")
    return f"trust-bundle:{bundle_id}"


def _require_current_root_pin(
    bundle: VerifiedTrustBundle,
    root_trust_store: Mapping[str, bytes],
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
) -> VerifiedTrustBundle:
    verified = _require_verified_trust_bundle(bundle)
    if not isinstance(root_trust_store, Mapping) or not isinstance(revoked_root_key_ids, (set, frozenset)):
        raise TrustBundleError("The current pinned root trust store and revocation set are required.")
    if verified.root_key_id in revoked_root_key_ids:
        raise TrustBundleError("The trust bundle root signing key has been revoked from the current root policy.")
    current_root = root_trust_store.get(verified.root_key_id)
    if (not isinstance(current_root, bytes) or len(current_root) != 32
            or sha256(current_root).hexdigest() != verified.root_public_key_sha256):
        raise TrustBundleError(
            "Trust bundle root pin changed; the bundle must be reverified with the current root policy."
        )
    return verified


def accept_trust_bundle_with_anchor(
    bundle: VerifiedTrustBundle,
    *,
    ledger: EncryptedCatalogSequenceLedger,
    anchor: MonotonicCatalogAnchor,
    root_trust_store: Mapping[str, bytes],
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
) -> AnchoredTrustBundle:
    """Accept the bundle sequence/digest in the same independent anchor namespace."""
    verified = _require_current_root_pin(bundle, root_trust_store, revoked_root_key_ids)
    anchor_id = _trust_bundle_anchor_id(verified.bundle_id)
    replacement = CatalogAnchorState(verified.sequence, verified.bundle_sha256)
    receipt = accept_sequence_digest_with_anchor(
        anchor_id, replacement, ledger=ledger, anchor=anchor
    )
    return AnchoredTrustBundle(
        bundle=verified,
        anchor_id=anchor_id,
        receipt=receipt,
        _anchor_marker=_ANCHORED_MARKER,
    )


def _require_anchored_trust_bundle(value: object) -> AnchoredTrustBundle:
    if not isinstance(value, AnchoredTrustBundle) or value._anchor_marker is not _ANCHORED_MARKER:
        raise TrustBundleError("An independently anchor-accepted trust bundle is required.")
    bundle = _require_verified_trust_bundle(value.bundle)
    if (type(value.receipt) is not CatalogAnchorState
            or value.anchor_id != _trust_bundle_anchor_id(bundle.bundle_id)
            or value.receipt.sequence != bundle.sequence
            or value.receipt.payload_sha256 != bundle.bundle_sha256):
        raise TrustBundleError("Trust bundle anchor receipt does not match the verified bundle.")
    return value


def _require_current_trust_bundle(
    trust_bundle: AnchoredTrustBundle,
    anchor: MonotonicCatalogAnchor,
    root_trust_store: Mapping[str, bytes],
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
) -> AnchoredTrustBundle:
    anchored = _require_anchored_trust_bundle(trust_bundle)
    _require_current_root_pin(anchored.bundle, root_trust_store, revoked_root_key_ids)
    if anchor is None or not callable(getattr(anchor, "read", None)):
        raise CatalogAnchorError("The current independent monotonic anchor is required for catalog verification.")
    try:
        current = anchor.read(anchored.anchor_id)
    except Exception as exc:
        raise CatalogAnchorError("The current independent trust-bundle anchor is unavailable.") from exc
    if type(current) is not CatalogAnchorState or current != anchored.receipt:
        raise CatalogAnchorError("Trust bundle receipt is stale or does not match the current independent anchor.")
    return anchored


def verify_signed_catalog_v2_with_trust_bundle(
    raw: bytes | str,
    trust_bundle: AnchoredTrustBundle,
    *,
    anchor: MonotonicCatalogAnchor,
    root_trust_store: Mapping[str, bytes],
    minimum_sequence: int,
    now: datetime | None = None,
    revoked_root_key_ids: set[str] | frozenset[str] = frozenset(),
) -> TrustBoundCatalogV2:
    """Verify a catalog only with a signer authorized by the current anchored trust bundle and root pin."""
    anchored_bundle = _require_current_trust_bundle(
        trust_bundle, anchor, root_trust_store, revoked_root_key_ids
    )
    bundle = anchored_bundle.bundle
    current = now or datetime.now(timezone.utc)
    if not isinstance(current, datetime) or current.tzinfo is None or current.utcoffset() is None:
        raise TrustBundleError("Catalog verification time must be timezone-aware.")
    current = current.astimezone(timezone.utc)
    bundle_issued = _parse_utc(bundle.issued_at, "issued_at")
    bundle_expires = _parse_utc(bundle.expires_at, "expires_at")
    if current < bundle_issued or current >= bundle_expires:
        raise TrustBundleError("The anchor-accepted trust bundle is not currently valid.")
    trust_store = {item.key_id: item.public_key for item in bundle.signers}
    catalog = verify_signed_catalog_v2(
        raw,
        trust_store,
        minimum_sequence=minimum_sequence,
        now=current,
        revoked_key_ids=frozenset(bundle.revoked_key_ids),
    )
    signer = next((item for item in bundle.signers if item.key_id == catalog.key_id), None)
    if signer is None or catalog.key_id in bundle.revoked_key_ids:
        raise TrustBundleError("Catalog signing key is not authorized by the current trust bundle.")
    if catalog.catalog_id not in signer.catalog_ids:
        raise TrustBundleError("Catalog signer is not authorized for this catalog identity.")
    catalog_issued = _parse_utc(catalog.issued_at, "catalog issued_at")
    catalog_expires = _parse_utc(catalog.expires_at, "catalog expires_at")
    signer_not_before = _parse_utc(signer.not_before, "signer not_before")
    signer_not_after = _parse_utc(signer.not_after, "signer not_after")
    if (catalog_issued < signer_not_before or catalog_issued > signer_not_after
            or catalog_expires > signer_not_after or catalog_expires > bundle_expires):
        raise TrustBundleError("Catalog validity is outside the authorized signer or trust-bundle window.")
    return TrustBoundCatalogV2(
        catalog=catalog,
        trust_bundle=anchored_bundle,
        _trust_marker=_TRUST_BOUND_CATALOG_MARKER,
    )


def _require_trust_bound_catalog(value: object) -> TrustBoundCatalogV2:
    if not isinstance(value, TrustBoundCatalogV2) or value._trust_marker is not _TRUST_BOUND_CATALOG_MARKER:
        raise TrustBundleError("Catalog v2 was not verified against an anchor-accepted trust bundle.")
    _require_verified(value.catalog)
    _require_anchored_trust_bundle(value.trust_bundle)
    return value


__all__ = [
    "AnchoredTrustBundle",
    "CatalogSigner",
    "TrustBoundCatalogV2",
    "TrustBundleError",
    "VerifiedTrustBundle",
    "accept_trust_bundle_with_anchor",
    "sign_trust_bundle",
    "verify_signed_catalog_v2_with_trust_bundle",
    "verify_signed_trust_bundle",
]
