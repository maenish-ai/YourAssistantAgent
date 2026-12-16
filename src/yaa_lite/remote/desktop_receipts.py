"""Durable, encrypted receipts for Android-originated desktop text input."""
from __future__ import annotations

import hashlib
import hmac
import sqlite3
from pathlib import Path

from ..security.manager import SecurityError
from ..storage.encrypted_sqlite import (
    get_encrypted_store_with_key,
    is_encrypted_database,
    release_encrypted_store,
)

RECEIPTS_AAD = b"yaa-desktop-text-receipts:v1"


class DesktopTextReceipts:
    def __init__(self, path, pairing_token):
        base_candidate = Path(path).expanduser()
        if base_candidate.is_symlink():
            raise SecurityError("Refusing to migrate a symlink receipt database")
        base_path = base_candidate.resolve()
        if not isinstance(pairing_token, str) or not 32 <= len(pairing_token) <= 128:
            raise SecurityError("Invalid Android pairing token for receipt storage")
        self.key = pairing_token.encode("utf-8")
        self.scope = hmac.digest(self.key, b"yaa-desktop-receipts-v1", hashlib.sha256)
        self.database_key = hashlib.sha256(b"yaa-desktop-receipts-db-v1\0" + self.key).digest()
        # A new pairing token gets a separate replay namespace and encryption
        # key. Old token databases remain encrypted and cannot block re-pairing.
        suffix = base_path.suffix or ".sqlite3"
        self.path = base_path.with_name(f"{base_path.stem}-{self.scope.hex()[:16]}{suffix}")
        self._store = get_encrypted_store_with_key(self.path, self.database_key, aad=RECEIPTS_AAD)
        try:
            with self._store.context() as db:
                db.execute(
                    'CREATE TABLE IF NOT EXISTS desktop_text_receipts ('
                    'scope BLOB NOT NULL, operation_id TEXT NOT NULL, fingerprint BLOB NOT NULL, state TEXT NOT NULL, '
                    'PRIMARY KEY (scope, operation_id))'
                )
            self._migrate_legacy_plaintext(base_path)
        except BaseException:
            # A retained traceback can outlive the failed open and block a retry.
            self.close()
            raise

    def _migrate_legacy_plaintext(self, legacy_path: Path):
        if not legacy_path.exists() or legacy_path == self.path:
            return
        if legacy_path.is_symlink():
            raise SecurityError("Refusing to migrate a symlink receipt database")
        if is_encrypted_database(legacy_path):
            return
        rows = []
        source = sqlite3.connect(str(legacy_path), timeout=5)
        try:
            tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "desktop_text_receipts" in tables:
                rows = source.execute(
                    "SELECT scope,operation_id,fingerprint,state FROM desktop_text_receipts"
                ).fetchall()
            checkpoint = source.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if checkpoint and int(checkpoint[0]) != 0:
                raise SecurityError("Close other receipt database readers before migrating encrypted receipts")
        except sqlite3.Error as exc:
            raise SecurityError("Could not safely migrate legacy desktop receipts") from exc
        finally:
            source.close()
        with self._store.context() as db:
            db.executemany(
                "INSERT OR IGNORE INTO desktop_text_receipts(scope,operation_id,fingerprint,state) VALUES(?,?,?,?)",
                rows,
            )
        for suffix in ("-wal", "-shm", "-journal"):
            sidecar = legacy_path.with_name(legacy_path.name + suffix)
            if sidecar.exists():
                if sidecar.is_symlink():
                    raise SecurityError("Unsafe legacy receipt sidecar")
                try:
                    sidecar.unlink()
                except OSError as exc:
                    raise SecurityError("Could not remove legacy plaintext receipt sidecar") from exc
        try:
            legacy_path.unlink()
        except OSError as exc:
            raise SecurityError("Could not remove legacy plaintext receipt database") from exc

    def reserve(self, operation_id, fingerprint):
        """Retain the reservation before execution and reject replay across restarts."""
        digest = hmac.digest(self.key, fingerprint.encode("ascii"), hashlib.sha256)
        with self._store.context() as db:
            inserted = db.execute(
                "INSERT OR IGNORE INTO desktop_text_receipts VALUES (?, ?, ?, 'unknown')",
                (self.scope, operation_id, digest),
            )
            if inserted.rowcount:
                return 'new'
            previous = db.execute(
                'SELECT fingerprint FROM desktop_text_receipts WHERE scope=? AND operation_id=?',
                (self.scope, operation_id),
            ).fetchone()[0]
            return 'duplicate' if hmac.compare_digest(previous, digest) else 'conflict'

    def finish(self, operation_id, state):
        if state not in {'verified', 'injected', 'failed', 'unknown', 'cancelled'}:
            state = 'unknown'
        with self._store.context() as db:
            db.execute("UPDATE desktop_text_receipts SET state=? WHERE scope=? AND operation_id=? AND state='unknown'",
                       (state, self.scope, operation_id))

    def lookup(self, operation_id):
        with self._store.context() as db:
            row = db.execute('SELECT state FROM desktop_text_receipts WHERE scope=? AND operation_id=?',
                             (self.scope, operation_id)).fetchone()
        return {'state': row[0] if row else 'unknown'}

    def close(self):
        store, self._store = self._store, None
        release_encrypted_store(store)
