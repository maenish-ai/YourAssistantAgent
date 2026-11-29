"""Durable receipts for Android-originated desktop text input."""
import hashlib
import hmac
import sqlite3
from contextlib import closing


class DesktopTextReceipts:
    def __init__(self, path, pairing_token):
        self.path = path
        self.key = pairing_token.encode('utf-8')
        self.scope = hmac.digest(self.key, b'yaa-desktop-receipts-v1', hashlib.sha256)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                'CREATE TABLE IF NOT EXISTS desktop_text_receipts ('
                'scope BLOB NOT NULL, operation_id TEXT NOT NULL, fingerprint BLOB NOT NULL, state TEXT NOT NULL, '
                'PRIMARY KEY (scope, operation_id))'
            )

    def reserve(self, operation_id, fingerprint):
        """Retain the reservation before execution and reject replay across restarts."""
        digest = hmac.digest(self.key, fingerprint.encode('ascii'), hashlib.sha256)
        with closing(sqlite3.connect(self.path)) as db, db:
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
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE desktop_text_receipts SET state=? WHERE scope=? AND operation_id=? AND state='unknown'",
                       (state, self.scope, operation_id))

    def lookup(self, operation_id):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute('SELECT state FROM desktop_text_receipts WHERE scope=? AND operation_id=?',
                             (self.scope, operation_id)).fetchone()
        return {'state': row[0] if row else 'unknown'}
