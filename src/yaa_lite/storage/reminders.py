"""Durable in-app reminders. Never dispatch commands or external notifications."""
from contextlib import contextmanager
from datetime import datetime
import time
from uuid import uuid4

from ..security.manager import SecurityError
from . import file_watch, scheduled_search


class Reminders:
    def __init__(self, db, clock=time.time):
        self.db = db
        self.security = db._memory_security
        self.epoch = getattr(self.security, 'unlock_generation', None)
        self.database = db._encrypted_store
        self.generation = getattr(self.database, "restore_generation", None)
        self.clock = clock

    def active(self):
        return (self.epoch is not None and self.database is not None
                and self.db._encrypted_store is self.database and not self.database.poisoned
                and self.database.restore_generation == self.generation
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
                    consumed INTEGER DEFAULT 0, pending INTEGER,
                    coalesced INTEGER NOT NULL DEFAULT 0)""")
                if not any(col[1] == 'coalesced' for col in con.execute('PRAGMA table_info(local_reminders)')):
                    # Old consumed totals include paused slots, so history cannot be reconstructed.
                    con.execute('ALTER TABLE local_reminders ADD COLUMN coalesced INTEGER NOT NULL DEFAULT 0')
                con.execute("""CREATE TABLE IF NOT EXISTS local_schedule_reports(
                    reminder_id TEXT PRIMARY KEY, mode TEXT NOT NULL, sampled_at INTEGER,
                    enabled_rules INTEGER, disabled_rules INTEGER, due_reminders INTEGER)""")
                con.execute("""CREATE TABLE IF NOT EXISTS local_file_watches(
                    reminder_id TEXT PRIMARY KEY, path TEXT NOT NULL, signature TEXT,
                    event TEXT, observed_at INTEGER)""")
                con.execute("""CREATE TABLE IF NOT EXISTS local_searches(
                    reminder_id TEXT PRIMARY KEY, path TEXT NOT NULL, identity TEXT NOT NULL,
                    phrase TEXT NOT NULL, matched INTEGER, line_numbers TEXT, digest TEXT, checked_at INTEGER)""")
                yield con
                if not self.active():
                    raise SecurityError('Profile changed')

    @staticmethod
    def _counts(con):
        enabled, disabled = con.execute("""SELECT count(CASE WHEN enabled=1 THEN 1 END),
            count(CASE WHEN enabled=0 THEN 1 END) FROM smart_rules""").fetchone()
        pending = con.execute("""SELECT count(*) FROM local_reminders r
            WHERE r.pending IS NOT NULL AND r.paused=0 AND NOT EXISTS
            (SELECT 1 FROM local_schedule_reports s WHERE s.reminder_id=r.id)""").fetchone()[0]
        return enabled, disabled, pending

    def create(self, body, first, *, period=0, budget=1, grace_hours=24, badge=True, mode='reminder',
               file=None, confirmed=False, phrase=None):
        if mode != 'search' and phrase is not None:
            raise ValueError('Unexpected search phrase')
        if mode in ('file', 'search'):
            if confirmed is not True or file is None:
                raise ValueError('Explicit file selection required')
        elif file is not None:
            raise ValueError('Unexpected file')
        if mode not in ('reminder', 'report', 'changes', 'file', 'search') or (mode == 'changes' and budget == 1):
            raise ValueError('Change alerts need at least two scheduled checks')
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
            if mode == 'file':
                signature = file_watch.snapshot(file)
                con.execute('INSERT INTO local_file_watches(reminder_id,path,signature,observed_at) VALUES(?,?,?,?)',
                            (token, str(file), signature, int(self.clock())))
            if mode == 'search':
                identity = scheduled_search.authorize(file, phrase)
                con.execute('INSERT INTO local_searches(reminder_id,path,identity,phrase) VALUES(?,?,?,?)',
                            (token, str(file), identity, phrase))
            if mode != 'reminder':
                con.execute('INSERT INTO local_schedule_reports(reminder_id,mode) VALUES(?,?)', (token, mode))
        return token

    def poll(self, *, details=False):
        """Advance each schedule at most once per poll. A pending occurrence survives restart."""
        with self._connection() as con:
            now = int(self.clock())
            con.execute('''UPDATE local_reminders SET pending=NULL,consumed=budget
                WHERE expires<=? AND (pending IS NOT NULL OR consumed<budget)''', (now,))
            con.execute("""UPDATE local_schedule_reports SET sampled_at=NULL, enabled_rules=NULL,
                disabled_rules=NULL, due_reminders=NULL WHERE sampled_at IS NOT NULL AND reminder_id IN
                (SELECT id FROM local_reminders WHERE expires<=?)""", (now,))
            con.execute("""DELETE FROM local_file_watches WHERE reminder_id IN
                (SELECT id FROM local_reminders WHERE expires<=?)""", (now,))
            con.execute("""DELETE FROM local_searches WHERE reminder_id IN
                (SELECT id FROM local_reminders WHERE expires<=?)""", (now,))
            # Advance ordinary reminders first so simultaneous reports see the same inbox.
            counts = None
            searches_left = 4
            rows = con.execute("""SELECT r.id,first_at,period,budget,consumed,s.mode,
                s.enabled_rules,s.disabled_rules,s.due_reminders FROM local_reminders r
                LEFT JOIN local_schedule_reports s ON s.reminder_id=r.id
                WHERE paused=0 AND first_at<=? AND expires>? AND consumed<budget
                ORDER BY s.mode IS NOT NULL""", (now, now)).fetchall()
            for token, start, period, budget, consumed, mode, *previous in rows:
                due = min(budget, 1 + (now-start)//period) if period else 1
                if due <= consumed:
                    continue
                notify = True
                if mode == 'file':
                    if not self.active():
                        raise SecurityError('Profile changed')
                    notify = file_watch.sample(con, token, now)
                elif mode == 'search':
                    if not searches_left:
                        continue
                    searches_left -= 1
                    if not self.active():
                        raise SecurityError('Profile changed')
                    scheduled_search.sample(con, token, now)
                elif mode is not None:
                    if counts is None:
                        counts = self._counts(con)
                    unchanged = mode == 'changes' and tuple(previous) == counts
                    if not unchanged:
                        con.execute("""UPDATE local_schedule_reports SET sampled_at=?, enabled_rules=?,
                            disabled_rules=?, due_reminders=? WHERE reminder_id=?""", (now, *counts, token))
                    notify = mode != 'changes' or (not unchanged and previous[0] is not None)
                # Only the latest due slot ran. A silent check preserves an older unread event.
                occurrence = start + (due-1)*period if notify else None
                con.execute("""UPDATE local_reminders SET consumed=?,coalesced=coalesced+?,
                    pending=coalesce(?,pending) WHERE id=?""", (due, due-consumed-1, occurrence, token))
            if details:
                return [dict(row) for row in con.execute("""
                    SELECT r.*,coalesce(s.mode,'reminder') AS mode,s.sampled_at,s.enabled_rules,
                           s.disabled_rules,s.due_reminders,w.path,w.event,w.observed_at,
                           q.path AS search_path,q.phrase,q.matched,q.line_numbers,q.digest,q.checked_at
                    FROM local_reminders r
                    LEFT JOIN local_searches q ON q.reminder_id=r.id
                    LEFT JOIN local_file_watches w ON w.reminder_id=r.id
                    LEFT JOIN local_schedule_reports s ON s.reminder_id=r.id
                    ORDER BY pending IS NULL, first_at, id""")]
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
            if not paused and con.execute("""SELECT 1 FROM local_schedule_reports s
                    WHERE s.reminder_id=? AND (
                    (s.mode='file' AND NOT EXISTS (SELECT 1 FROM local_file_watches WHERE reminder_id=?))
                    OR (s.mode='search' AND NOT EXISTS (SELECT 1 FROM local_searches WHERE reminder_id=?)))""",
                    (token, token, token)).fetchone():
                return False
            start, period, budget, consumed = row
            now = int(self.clock())
            if now >= start:
                consumed = max(consumed, min(budget, 1 + (now-start)//period) if period else 1)
            con.execute('UPDATE local_reminders SET paused=?,consumed=?,pending=NULL WHERE id=?',
                        (int(paused), consumed, token))
            if paused:
                con.execute("""UPDATE local_searches SET matched=NULL,line_numbers=NULL,digest=NULL,
                    checked_at=NULL WHERE reminder_id=?""", (token,))
                con.execute('UPDATE local_file_watches SET signature=NULL,event=NULL,observed_at=NULL WHERE reminder_id=?',
                            (token,))
                con.execute("""UPDATE local_schedule_reports SET sampled_at=NULL,enabled_rules=NULL,
                    disabled_rules=NULL,due_reminders=NULL WHERE reminder_id=?""", (token,))
            return True

    def delete(self, token):
        with self._connection() as con:
            con.execute('DELETE FROM local_searches WHERE reminder_id=?', (token,))
            con.execute('DELETE FROM local_file_watches WHERE reminder_id=?', (token,))
            con.execute('DELETE FROM local_schedule_reports WHERE reminder_id=?', (token,))
            return con.execute('DELETE FROM local_reminders WHERE id=?', (token,)).rowcount == 1
