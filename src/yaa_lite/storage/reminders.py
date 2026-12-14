"""Durable in-app reminders. Never dispatch commands or external notifications."""
from contextlib import contextmanager
from datetime import datetime
import time
from uuid import uuid4

from ..security.manager import SecurityError


class Reminders:
    def __init__(self, db, clock=time.time):
        self.db = db
        self.security = db._memory_security
        self.epoch = getattr(self.security, 'unlock_generation', None)
        self.clock = clock

    def active(self):
        return (self.epoch is not None and self.db._encrypted_store is not None
                and self.db._memory_security is self.security and self.security.unlocked
                and self.security.unlock_generation == self.epoch and not self.db._closed)

    @contextmanager
    def _connection(self):
        with self.db._lock:
            if not self.active():
                raise SecurityError('Unlock the encrypted profile')
            with self.db._connect() as con:
                con.execute("""CREATE TABLE IF NOT EXISTS local_reminders(
                    id TEXT PRIMARY KEY, body TEXT NOT NULL, first_at INTEGER NOT NULL,
                    offset_minutes INTEGER NOT NULL, period INTEGER NOT NULL,
                    budget INTEGER NOT NULL, expires INTEGER NOT NULL,
                    badge INTEGER NOT NULL, paused INTEGER DEFAULT 0,
                    consumed INTEGER DEFAULT 0, pending INTEGER)""")
                yield con
                if not self.active():
                    raise SecurityError('Profile changed')

    def create(self, body, first, *, period=0, budget=1, grace_hours=24, badge=True):
        if (type(body) is not str or len(body) > 300 or not body.strip()
                or any(ord(c) < 32 for c in body) or type(first) is not datetime
                or first.utcoffset() is None or first.utcoffset().total_seconds() % 60
                or type(period) is not int or period not in (0, 86400, 604800)
                or type(budget) is not int or not 1 <= budget <= 365 or (not period and budget != 1)
                or type(grace_hours) is not int or not 1 <= grace_hours <= 168 or type(badge) is not bool):
            raise ValueError('Invalid reminder')
        start = int(first.timestamp())
        offset = int(first.utcoffset().total_seconds() / 60)
        expires = start + period * (budget - 1) + grace_hours * 3600
        datetime.fromtimestamp(expires, first.tzinfo)  # Ensure even the expiry can be displayed.
        token = uuid4().hex
        with self._connection() as con:
            if start <= self.clock() or con.execute('SELECT count(*) FROM local_reminders').fetchone()[0] >= 100:
                raise ValueError('Choose a future time or remove an old reminder')
            con.execute('''INSERT INTO local_reminders
                (id,body,first_at,offset_minutes,period,budget,expires,badge) VALUES(?,?,?,?,?,?,?,?)''',
                        (token, body.strip(), start, offset, period, budget, expires, int(badge)))
        return token

    def poll(self, *, details=False):
        """Advance each schedule at most once per poll. A pending occurrence survives restart."""
        with self._connection() as con:
            now = int(self.clock())
            con.execute('''UPDATE local_reminders SET pending=NULL,consumed=budget
                WHERE expires<=? AND (pending IS NOT NULL OR consumed<budget)''', (now,))
            for row in con.execute('''SELECT id,first_at,period,budget,consumed FROM local_reminders
                    WHERE paused=0 AND first_at<=? AND expires>? AND consumed<budget''', (now, now)).fetchall():
                token, start, period, budget, consumed = row
                due = min(budget, 1 + (now-start)//period) if period else 1
                if due > consumed:
                    con.execute('UPDATE local_reminders SET consumed=?,pending=? WHERE id=?',
                                (due, start + (due-1)*period, token))
            if details:
                return [dict(row) for row in con.execute(
                    'SELECT * FROM local_reminders ORDER BY pending IS NULL, first_at, id')]
            return con.execute('''SELECT count(*) FROM local_reminders
                                  WHERE pending IS NOT NULL AND paused=0 AND badge=1''').fetchone()[0]

    def acknowledge(self, token, occurrence):
        with self._connection() as con:
            return con.execute('''UPDATE local_reminders SET pending=NULL
                WHERE id=? AND paused=0 AND pending=?''', (token, occurrence)).rowcount == 1

    def pause(self, token, paused):
        if type(paused) is not bool:
            raise ValueError('Invalid pause state')
        with self._connection() as con:
            row = con.execute('SELECT first_at,period,budget,consumed FROM local_reminders WHERE id=? AND paused<>?',
                              (token, int(paused))).fetchone()
            if not row:
                return False
            start, period, budget, consumed = row
            now = int(self.clock())
            if now >= start:
                consumed = max(consumed, min(budget, 1 + (now-start)//period) if period else 1)
            con.execute('UPDATE local_reminders SET paused=?,consumed=?,pending=NULL WHERE id=?',
                        (int(paused), consumed, token))
            return True

    def delete(self, token):
        with self._connection() as con:
            return con.execute('DELETE FROM local_reminders WHERE id=?', (token,)).rowcount == 1
