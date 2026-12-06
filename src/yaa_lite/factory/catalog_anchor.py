"""Fail-closed catalog sequence acceptance with an injected monotonic anchor.

The local ledger is encrypted at rest but remains rollbackable through profile
restore. Rollback resistance is therefore provided only by a separately
operated, atomic compare-and-set anchor supplied by the platform integration.
No production anchor implementation is included here.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re
import sqlite3
from pathlib import Path
from typing import Protocol

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ..security.manager import SecurityError, SecurityManager
from ..storage.encrypted_sqlite import EncryptedSQLiteStore
from .catalog_v2 import VerifiedCatalogV2, _require_verified

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_LEDGER_AAD = b"yaa-catalog-sequence-ledger:v1"
_LEDGER_DOMAIN = b"YAA-F2.1-catalog-sequence-ledger-v1"
_RECEIPT_MARKER = object()


class CatalogAnchorError(RuntimeError):
    """The independent monotonic anchor is missing, inconsistent or unavailable."""


@dataclass(frozen=True)
class CatalogAnchorState:
    sequence: int
    payload_sha256: str

    def __post_init__(self):
        if type(self.sequence) is not int or self.sequence < 1:
            raise CatalogAnchorError("Catalog anchor sequence is invalid.")
        if not isinstance(self.payload_sha256, str) or not _SHA256.fullmatch(self.payload_sha256):
            raise CatalogAnchorError("Catalog anchor payload digest is invalid.")


class MonotonicCatalogAnchor(Protocol):
    """External anti-rollback primitive; implementations must provide atomic CAS."""

    def read(self, catalog_id: str) -> CatalogAnchorState | None: ...

    def compare_and_set(
        self, catalog_id: str, expected: CatalogAnchorState | None,
        replacement: CatalogAnchorState,
    ) -> bool: ...


class CatalogLedgerError(RuntimeError):
    """The encrypted local catalog ledger is damaged or inconsistent."""


class EncryptedCatalogSequenceLedger:
    """Encrypted local audit ledger; deliberately not treated as a monotonic anchor."""

    def __init__(self, path: Path, *, key: bytes):
        if not isinstance(key, bytes) or len(key) != 32:
            raise CatalogLedgerError("A 32-byte application-derived ledger key is required.")
        self.path = Path(path)
        self._store = EncryptedSQLiteStore(self.path, key=key, aad=_LEDGER_AAD)
        try:
            with self._store.context() as db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS catalog_sequence_ledger ("
                    "catalog_id TEXT PRIMARY KEY, sequence INTEGER NOT NULL, "
                    "payload_sha256 TEXT NOT NULL)"
                )
                db.execute("PRAGMA user_version=1")
        except Exception:
            self._store.release()
            raise

    @classmethod
    def from_security(cls, path: Path, security: SecurityManager) -> "EncryptedCatalogSequenceLedger":
        if not isinstance(security, SecurityManager) or not security.unlocked:
            raise CatalogLedgerError("Unlock the application before opening the catalog ledger.")
        try:
            master = security.master_key()
            key = HKDF(
                algorithm=hashes.SHA256(), length=32,
                salt=b"YourAssistantAgent:F2.1:catalog-ledger:v1",
                info=_LEDGER_DOMAIN,
            ).derive(master)
        except (SecurityError, ValueError) as exc:
            raise CatalogLedgerError("Could not derive the protected catalog ledger key.") from exc
        return cls(path, key=key)

    def read(self, catalog_id: str) -> CatalogAnchorState | None:
        try:
            with self._store.context() as db:
                row = db.execute(
                    "SELECT sequence, payload_sha256 FROM catalog_sequence_ledger WHERE catalog_id=?",
                    (catalog_id,),
                ).fetchone()
            return None if row is None else CatalogAnchorState(int(row[0]), str(row[1]))
        except (sqlite3.Error, TypeError, ValueError, CatalogAnchorError) as exc:
            raise CatalogLedgerError("The encrypted catalog ledger could not be read safely.") from exc

    def compare_and_set(
        self, catalog_id: str, expected: CatalogAnchorState | None,
        replacement: CatalogAnchorState,
    ) -> bool:
        if not isinstance(catalog_id, str) or not catalog_id or len(catalog_id) > 64:
            raise CatalogLedgerError("Catalog identity is invalid.")
        if not isinstance(replacement, CatalogAnchorState):
            raise CatalogLedgerError("Replacement catalog ledger state is invalid.")
        try:
            with self._store.context() as db:
                row = db.execute(
                    "SELECT sequence, payload_sha256 FROM catalog_sequence_ledger WHERE catalog_id=?",
                    (catalog_id,),
                ).fetchone()
                current = None if row is None else CatalogAnchorState(int(row[0]), str(row[1]))
                if current != expected:
                    return False
                if expected is not None and replacement.sequence <= expected.sequence:
                    raise CatalogLedgerError("Catalog ledger sequence must advance strictly.")
                if current is None:
                    db.execute(
                        "INSERT INTO catalog_sequence_ledger(catalog_id,sequence,payload_sha256) VALUES(?,?,?)",
                        (catalog_id, replacement.sequence, replacement.payload_sha256),
                    )
                else:
                    cursor = db.execute(
                        "UPDATE catalog_sequence_ledger SET sequence=?,payload_sha256=? "
                        "WHERE catalog_id=? AND sequence=? AND payload_sha256=?",
                        (replacement.sequence, replacement.payload_sha256, catalog_id,
                         expected.sequence, expected.payload_sha256),
                    )
                    if cursor.rowcount != 1:
                        return False
            return True
        except CatalogLedgerError:
            raise
        except (sqlite3.Error, TypeError, ValueError, CatalogAnchorError) as exc:
            raise CatalogLedgerError("The encrypted catalog ledger could not be updated safely.") from exc

    def close(self) -> None:
        self._store.release()


@dataclass(frozen=True)
class AnchoredCatalogV2:
    catalog: VerifiedCatalogV2
    receipt: CatalogAnchorState
    _marker: object = field(default=None, repr=False, compare=False)


def _require_anchored(value: object) -> AnchoredCatalogV2:
    if not isinstance(value, AnchoredCatalogV2) or value._marker is not _RECEIPT_MARKER:
        raise CatalogAnchorError("Catalog v2 requires an independent anchor-accepted receipt.")
    _require_verified(value.catalog)
    if value.receipt.sequence != value.catalog.sequence or value.receipt.payload_sha256 != value.catalog.payload_sha256:
        raise CatalogAnchorError("Catalog anchor receipt does not match the verified catalog.")
    return value


def accept_catalog_v2_with_anchor(
    catalog: VerifiedCatalogV2,
    *, ledger: EncryptedCatalogSequenceLedger,
    anchor: MonotonicCatalogAnchor,
) -> AnchoredCatalogV2:
    """Accept a verified catalog only after independent monotonic CAS succeeds.

    If a crash occurs after anchor advancement but before local persistence, a
    retry with the exact anchor-matching signed catalog repairs the local ledger.
    Any missing or conflicting state fails closed.
    """
    verified = _require_verified(catalog)
    if not isinstance(ledger, EncryptedCatalogSequenceLedger):
        raise CatalogAnchorError("An encrypted local catalog ledger is required.")
    if anchor is None or not callable(getattr(anchor, "read", None)) or not callable(getattr(anchor, "compare_and_set", None)):
        raise CatalogAnchorError("An independent monotonic catalog anchor is required.")
    replacement = CatalogAnchorState(verified.sequence, verified.payload_sha256)
    try:
        anchor_state = anchor.read(verified.catalog_id)
    except Exception as exc:
        raise CatalogAnchorError("The independent catalog anchor is unavailable.") from exc
    local_state = ledger.read(verified.catalog_id)
    if anchor_state is not None and not isinstance(anchor_state, CatalogAnchorState):
        raise CatalogAnchorError("The independent catalog anchor returned malformed state.")

    # Recover an interrupted anchor-first publication or a restored older
    # profile snapshot only when the caller presents the exact signed catalog
    # already recorded by the independent anchor. The anchor remains authority.
    if anchor_state is not None and local_state != anchor_state:
        if replacement != anchor_state:
            raise CatalogAnchorError("Local catalog ledger and independent anchor disagree; present the exact anchored catalog to recover.")
        if local_state is not None and local_state.sequence >= anchor_state.sequence:
            raise CatalogAnchorError("Local catalog ledger conflicts with the independent anchor.")
        if not ledger.compare_and_set(verified.catalog_id, local_state, anchor_state):
            raise CatalogAnchorError("Could not reconcile the local catalog ledger with its anchor.")
        return AnchoredCatalogV2(verified, anchor_state, _RECEIPT_MARKER)

    if anchor_state is None and local_state is not None:
        raise CatalogAnchorError("Independent catalog anchor is missing; refusing a potentially rolled-back profile.")

    if anchor_state is None:
        try:
            advanced = anchor.compare_and_set(verified.catalog_id, None, replacement)
        except Exception as exc:
            raise CatalogAnchorError("Independent catalog anchor update failed.") from exc
        if type(advanced) is not bool or not advanced:
            raise CatalogAnchorError("Concurrent catalog acceptance changed the independent anchor.")
        if not ledger.compare_and_set(verified.catalog_id, None, replacement):
            raise CatalogAnchorError("Anchor advanced but local ledger publication failed; retry exact catalog to recover.")
        return AnchoredCatalogV2(verified, replacement, _RECEIPT_MARKER)

    assert anchor_state is not None
    if replacement.sequence < anchor_state.sequence:
        raise CatalogAnchorError("Catalog sequence is older than the independent monotonic anchor.")
    if replacement.sequence == anchor_state.sequence:
        if replacement.payload_sha256 != anchor_state.payload_sha256:
            raise CatalogAnchorError("Same catalog sequence has a different digest (equivocation).")
        return AnchoredCatalogV2(verified, anchor_state, _RECEIPT_MARKER)

    try:
        advanced = anchor.compare_and_set(verified.catalog_id, anchor_state, replacement)
    except Exception as exc:
        raise CatalogAnchorError("Independent catalog anchor update failed.") from exc
    if type(advanced) is not bool or not advanced:
        raise CatalogAnchorError("Concurrent catalog acceptance changed the independent anchor.")
    if not ledger.compare_and_set(verified.catalog_id, anchor_state, replacement):
        raise CatalogAnchorError("Anchor advanced but local ledger publication failed; retry exact catalog to recover.")
    return AnchoredCatalogV2(verified, replacement, _RECEIPT_MARKER)


__all__ = [
    "AnchoredCatalogV2", "CatalogAnchorError", "CatalogAnchorState",
    "CatalogLedgerError", "EncryptedCatalogSequenceLedger",
    "MonotonicCatalogAnchor", "accept_catalog_v2_with_anchor",
]
