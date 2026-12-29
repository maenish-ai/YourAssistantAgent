from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from ..config import data_dir
from ..security.manager import SecurityError, SecurityManager
from .encrypted_sqlite import get_encrypted_store, is_encrypted_database, release_encrypted_store


# These tools are read-only only within the validated app-read ledger kinds.
# Do not globally exempt a tool name from desktop mutation reconciliation.
_APP_READ_KINDS = "('app_read_workflow','app_read_branch')"
_APP_READ_TOOLS = "('app_status','facebook_status','list_tasks','backup_status')"

_DESKTOP_READ_ONLY_TOOLS = (
    "observe_desktop", "wait_for_ui", "list_files", "find_recent_uploads",
    "list_windows", "list_browser_tabs", "list_applications",
)


@contextmanager
def _closing_sqlite_connection(connection: sqlite3.Connection):
    """Preserve sqlite transaction semantics and always release OS file handles."""
    try:
        with connection:
            yield connection
    finally:
        connection.close()


class ChatDB:
    """Single lightweight SQLite store for chat, activity and Smart Agent state.

    The schema is migrated in place so users upgrading from v1.5 keep their
    conversation history. WAL + short transactions keep the Tk UI responsive.
    """

    def __init__(self, path: Path | None = None, *, memory_security: SecurityManager | None = None):
        candidate = Path(path or (data_dir() / "assistant.sqlite3")).expanduser()
        if candidate.is_symlink():
            raise SecurityError("Refusing to open a symlink as the assistant database")
        self.path = candidate.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._memory_security = memory_security
        self._encrypted_store = None
        self._read_only = False
        self._lock = threading.RLock()
        if memory_security is not None:
            self._encrypted_store = get_encrypted_store(self.path, memory_security)
            self._lock = self._encrypted_store.lock
        elif is_encrypted_database(self.path):
            raise SecurityError("Unlock the app before opening its encrypted database")
        self._closed = False
        self._branch_preview_epoch = uuid.uuid4().hex
        try:
            if self._encrypted_store is not None:
                self._verify_existing_security_marker()
            self._init()
        except Exception:
            self.close()
            raise

    def _verify_existing_security_marker(self):
        if self._encrypted_store is None:
            return
        con = self._encrypted_store.connection
        try:
            marker = con.execute("SELECT 1 FROM owner_note_security WHERE id=1").fetchone()
        except sqlite3.OperationalError:
            marker = None
        if marker and not self._owner_note_policy(con)[1]:
            raise SecurityError("Database security key does not match")

    def attach_security(self, security: SecurityManager) -> None:
        """Attach an unlocked manager and migrate the entire SQLite file at rest."""
        if not security.unlocked:
            self._read_only = True
            raise SecurityError("Unlock before attaching database security")
        if self._encrypted_store is not None:
            if not self._encrypted_store.matches(security):
                raise SecurityError("Database security key does not match")
            self._memory_security = security
            self._init()
            return
        previous = self._memory_security
        previous_lock = self._lock
        try:
            store = get_encrypted_store(self.path, security)
        except Exception:
            # Preserve read access for recovery, but never permit further
            # plaintext writes after a failed security upgrade.
            self._read_only = True
            raise
        self._encrypted_store = store
        self._lock = store.lock
        self._memory_security = security
        try:
            self._verify_existing_security_marker()
            self._init()
        except Exception:
            self._encrypted_store = None
            self._lock = previous_lock
            self._memory_security = previous
            self._read_only = True
            release_encrypted_store(store)
            raise

    def _connect(self):
        if self._closed:
            raise SecurityError("The database has been closed")
        if self._encrypted_store is not None:
            return self._encrypted_store.context()
        if self._read_only:
            uri = self.path.as_uri() + "?mode=ro"
            con = sqlite3.connect(uri, uri=True, timeout=5)
        else:
            con = sqlite3.connect(self.path, timeout=5)
        try:
            con.row_factory = sqlite3.Row
            # SQLite clears deleted/overwritten record bytes in pages it rewrites.
            con.execute("PRAGMA secure_delete=ON")
        except Exception:
            con.close()
            raise
        return _closing_sqlite_connection(con)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        store, self._encrypted_store = self._encrypted_store, None
        release_encrypted_store(store)

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    @staticmethod
    def _columns(con: sqlite3.Connection, table: str) -> set[str]:
        return {str(r[1]) for r in con.execute(f"PRAGMA table_info({table})").fetchall()}

    def _init(self):
        with self._lock, self._connect() as con:
            con.execute("PRAGMA journal_mode=MEMORY" if self._encrypted_store is not None else "PRAGMA journal_mode=WAL")
            con.execute("PRAGMA synchronous=FULL" if self._encrypted_store is not None else "PRAGMA synchronous=NORMAL")
            con.execute("PRAGMA foreign_keys=ON")
            con.execute(
                "CREATE TABLE IF NOT EXISTS sessions ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, agent TEXT NOT NULL, "
                "created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            # v2 conversation organization/privacy fields are added in-place.
            session_cols = self._columns(con, "sessions")
            for col, spec in {
                "pinned": "INTEGER NOT NULL DEFAULT 0",
                "archived": "INTEGER NOT NULL DEFAULT 0",
                "category": "TEXT NOT NULL DEFAULT ''",
                "is_private": "INTEGER NOT NULL DEFAULT 0",
                "memory_enabled": "INTEGER NOT NULL DEFAULT 1",
            }.items():
                if col not in session_cols:
                    con.execute(f"ALTER TABLE sessions ADD COLUMN {col} {spec}")
            con.execute(
                "CREATE TABLE IF NOT EXISTS messages ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL, content TEXT NOT NULL, "
                "agent TEXT NOT NULL, session_id INTEGER, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            if "session_id" not in self._columns(con, "messages"):
                con.execute("ALTER TABLE messages ADD COLUMN session_id INTEGER")
            con.execute(
                "CREATE TABLE IF NOT EXISTS activity ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, detail TEXT NOT NULL, "
                "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS facebook_groups ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, url TEXT NOT NULL UNIQUE, "
                "tags TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1, "
                "discovered_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS smart_rules ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, command_text TEXT NOT NULL, "
                "source_page_url TEXT NOT NULL, weekdays TEXT NOT NULL DEFAULT '[]', run_time TEXT NOT NULL, "
                "run_once_at TEXT NOT NULL DEFAULT '', post_mode TEXT NOT NULL DEFAULT 'fixed', "
                "post_offset INTEGER NOT NULL DEFAULT 0, group_keyword TEXT NOT NULL DEFAULT '', "
                "max_groups INTEGER NOT NULL DEFAULT 100, interval_seconds INTEGER NOT NULL DEFAULT 60, "
                "no_repeat_days INTEGER NOT NULL DEFAULT 14, share_mode TEXT NOT NULL DEFAULT 'native_share', "
                "next_run_at TEXT, enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            rule_cols = self._columns(con, "smart_rules")
            for col, spec in {
                "post_count": "INTEGER NOT NULL DEFAULT 1",
                "post_urls": "TEXT NOT NULL DEFAULT '[]'",
                "selected_groups": "TEXT NOT NULL DEFAULT '[]'",
                "approval_snapshot": "INTEGER NOT NULL DEFAULT 0",
            }.items():
                if col not in rule_cols:
                    con.execute(f"ALTER TABLE smart_rules ADD COLUMN {col} {spec}")
            con.execute(
                "CREATE TABLE IF NOT EXISTS share_history ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, rule_id INTEGER, group_id INTEGER NOT NULL, "
                "post_url TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', "
                "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS pending_actions ("
                "session_id INTEGER PRIMARY KEY, tool_name TEXT NOT NULL, arguments_json TEXT NOT NULL, "
                "summary TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS memory_items ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, content TEXT NOT NULL, "
                "source_session_id INTEGER, enabled INTEGER NOT NULL DEFAULT 1, "
                "created_at TEXT DEFAULT CURRENT_TIMESTAMP, updated_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS task_events ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, rule_id INTEGER, event TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', "
                "created_at TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS desktop_runs ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL, "
                "state TEXT NOT NULL DEFAULT 'running', kind TEXT NOT NULL DEFAULT 'general', source_run_id INTEGER)"
            )
            run_columns = self._columns(con, "desktop_runs")
            if "kind" not in run_columns:
                con.execute("ALTER TABLE desktop_runs ADD COLUMN kind TEXT NOT NULL DEFAULT 'general'")
            if "source_run_id" not in run_columns:
                con.execute("ALTER TABLE desktop_runs ADD COLUMN source_run_id INTEGER")
            # Legacy task timestamps are unknown, not the migration time.
            if "started_at" not in run_columns:
                con.execute("ALTER TABLE desktop_runs ADD COLUMN started_at TEXT")
            if "finished_at" not in run_columns:
                con.execute("ALTER TABLE desktop_runs ADD COLUMN finished_at TEXT")
            if "graph_json" not in run_columns:
                con.execute("ALTER TABLE desktop_runs ADD COLUMN graph_json TEXT")
            con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_desktop_run_source ON desktop_runs(source_run_id)")
            con.execute(
                "CREATE TABLE IF NOT EXISTS desktop_run_steps ("
                "run_id INTEGER NOT NULL, step INTEGER NOT NULL, tool TEXT NOT NULL, "
                "state TEXT NOT NULL, PRIMARY KEY(run_id, step))"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS desktop_run_payloads ("
                "run_id INTEGER PRIMARY KEY, payload BLOB NOT NULL)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS reviewed_skills ("
                "session_id INTEGER NOT NULL, name TEXT NOT NULL, version INTEGER NOT NULL, "
                "successful_runs INTEGER NOT NULL DEFAULT 0, last_verified_at TEXT, last_window_count INTEGER, "
                "PRIMARY KEY(session_id,name))"
            )
            if "last_window_count" not in self._columns(con, "reviewed_skills"):
                con.execute("ALTER TABLE reviewed_skills ADD COLUMN last_window_count INTEGER")
            con.execute(
                "CREATE TABLE IF NOT EXISTS reviewed_skill_run_evidence ("
                "run_id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, "
                "name TEXT NOT NULL, version INTEGER NOT NULL)"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS reviewed_procedures ("
                "session_id INTEGER NOT NULL, name TEXT NOT NULL, version INTEGER NOT NULL, "
                "revision TEXT NOT NULL, steps_json TEXT NOT NULL, successful_runs INTEGER NOT NULL DEFAULT 0, "
                "last_verified_at TEXT, PRIMARY KEY(session_id,name))"
            )
            con.execute(
                "CREATE TABLE IF NOT EXISTS reviewed_procedure_runs ("
                "run_id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, name TEXT NOT NULL, revision TEXT NOT NULL)"
            )
            con.execute("CREATE INDEX IF NOT EXISTS idx_skill_evidence_session ON reviewed_skill_run_evidence(session_id)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_desktop_runs_session ON desktop_runs(session_id,id)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id, id)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_rules_due ON smart_rules(enabled, next_run_at)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_share_lookup ON share_history(group_id, post_url, created_at)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_sessions_sidebar ON sessions(archived,pinned,updated_at)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_memory_enabled ON memory_items(enabled,updated_at)")
            con.execute("CREATE INDEX IF NOT EXISTS idx_memory_source ON memory_items(source_session_id)")
            # Serialize privacy cleanup and key-marker migration with other writers.
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM memory_items WHERE source_session_id IN "
                        "(SELECT id FROM sessions WHERE is_private=1)")
            con.execute(
                "CREATE TABLE IF NOT EXISTS owner_note_security ("
                "id INTEGER PRIMARY KEY CHECK(id=1), key_check BLOB NOT NULL)"
            )
            migrated_owner_notes = self._migrate_owner_note_encryption(con)
            migrated_other_memory = self._migrate_other_memory_encryption(con)
            migrated_pending = self._migrate_pending_action_encryption(con)
            migrated_chat = self._migrate_chat_content(con)
            migrated_logs = self._migrate_log_content(con)
            migrated_rules = self._migrate_rule_content(con)
            if migrated_owner_notes or migrated_other_memory or migrated_pending or migrated_chat or migrated_logs or migrated_rules:
                con.commit()
                # Old frames may contain plaintext from before the migration.
                # Do not delay startup if another connection still needs them.
                con.execute("PRAGMA busy_timeout=0")
                try:
                    con.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
                except sqlite3.OperationalError:
                    pass

    @staticmethod
    def _chat_aad(kind, *identity):
        return b"yaa-chat-content:v1:" + json.dumps([kind, *identity], ensure_ascii=False,
                                                      separators=(",", ":")).encode("utf-8")

    def _chat_encrypt(self, kind, value, *identity):
        return self._memory_security.encrypt(value.encode("utf-8"), self._chat_aad(kind, *identity))

    def _chat_decode(self, protected, kind, value, *identity):
        if not protected:
            return value if isinstance(value, str) else None
        if not isinstance(value, bytes):
            return None
        try:
            return self._memory_security.decrypt(value, self._chat_aad(kind, *identity)).decode("utf-8")
        except (SecurityError, UnicodeError):
            return None

    def _migrate_chat_content(self, con):
        con.execute("CREATE TABLE IF NOT EXISTS chat_content_migration (version INTEGER PRIMARY KEY)")
        protected, unlocked = self._owner_note_policy(con)
        if not protected or not unlocked or con.execute(
            "SELECT 1 FROM chat_content_migration WHERE version=1"
        ).fetchone():
            return False
        changed = False
        for row in con.execute("SELECT id,title,category FROM sessions").fetchall():
            if not isinstance(row["title"], str) or not isinstance(row["category"], str):
                raise SecurityError("Unrecognized legacy session content")
            con.execute("UPDATE sessions SET title=?,category=? WHERE id=?", (
                self._chat_encrypt("title", row["title"], row["id"]),
                self._chat_encrypt("category", row["category"], row["id"]), row["id"]))
            changed = True
        for row in con.execute("SELECT id,session_id,role,agent,content FROM messages").fetchall():
            if not isinstance(row["content"], str):
                raise SecurityError("Unrecognized legacy message content")
            con.execute("UPDATE messages SET content=? WHERE id=?", (
                self._chat_encrypt("message", row["content"], row["id"], row["session_id"],
                                   row["role"], row["agent"]), row["id"]))
            changed = True
        con.execute("INSERT INTO chat_content_migration(version) VALUES(1)")
        return changed

    def _session_content(self, row, protected):
        result = dict(row)
        for field in ("title", "category"):
            value = self._chat_decode(protected, field, row[field], row["id"])
            if value is None:
                return None
            result[field] = value
        return result

    def _chat_search_functions(self, con, protected):
        # SQLite evaluates LIKE over transient decrypted strings; no plaintext
        # index, temporary file or persisted search cache is introduced.
        con.execute("PRAGMA temp_store=MEMORY")
        con.create_function("yaa_title", 2, lambda value, sid:
                            self._chat_decode(protected, "title", value, sid))
        con.create_function("yaa_message", 5, lambda value, mid, sid, role, agent:
                            self._chat_decode(protected, "message", value, mid, sid, role, agent))

    # ---------------- Chat sessions ----------------
    def create_session(self, agent: str, title: str = "محادثة جديدة", category: str = "") -> int:
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                raise SecurityError("Unlock before creating a chat session")
            cur = con.execute("INSERT INTO sessions(title,agent,category) VALUES(?,?,?)",
                              ("" if protected else title[:120], agent, "" if protected else category[:60]))
            sid = int(cur.lastrowid)
            if protected:
                con.execute("UPDATE sessions SET title=?,category=? WHERE id=?", (
                    self._chat_encrypt("title", title[:120], sid),
                    self._chat_encrypt("category", category[:60], sid), sid))
            return sid

    def ensure_session(self, agent: str) -> int:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT id FROM sessions WHERE agent=? ORDER BY updated_at DESC, id DESC LIMIT 1", (agent,)).fetchone()
            if row:
                return int(row["id"])
        return self.create_session(agent)

    def list_sessions(self, limit: int = 50, include_archived: bool = False) -> list[dict]:
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return []
            if include_archived:
                rows = con.execute(
                    "SELECT * FROM sessions ORDER BY pinned DESC, updated_at DESC, id DESC LIMIT ?",
                    (max(1, int(limit)),),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM sessions WHERE archived=0 ORDER BY pinned DESC, updated_at DESC, id DESC LIMIT ?",
                    (max(1, int(limit)),),
                ).fetchall()
            return [item for r in rows if (item := self._session_content(r, protected)) is not None]

    def get_session(self, session_id: int) -> dict | None:
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return None
            row = con.execute("SELECT * FROM sessions WHERE id=?", (int(session_id),)).fetchone()
            return self._session_content(row, protected) if row else None

    def rename_session_from_first_message(self, session_id: int, text: str) -> None:
        title = " ".join((text or "").strip().split())[:48] or "محادثة جديدة"
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                raise SecurityError("Unlock before renaming a chat")
            sid = int(session_id)
            row = con.execute("SELECT title FROM sessions WHERE id=?", (sid,)).fetchone()
            if row and self._chat_decode(protected, "title", row["title"], sid) in {"محادثة جديدة", "New chat"}:
                stored = self._chat_encrypt("title", title, sid) if protected else title
                con.execute("UPDATE sessions SET title=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (stored, sid))

    def update_session(self, session_id: int, *, title: str | None = None, pinned: bool | None = None,
                       archived: bool | None = None, category: str | None = None,
                       is_private: bool | None = None, memory_enabled: bool | None = None) -> None:
        fields, values = [], []
        for name, value in (("title", title), ("pinned", None if pinned is None else int(pinned)),
                            ("archived", None if archived is None else int(archived)),
                            ("category", category), ("is_private", None if is_private is None else int(is_private)),
                            ("memory_enabled", None if memory_enabled is None else int(memory_enabled))):
            if value is not None:
                fields.append(f"{name}=?")
                values.append(value)
        if not fields:
            return
        sid = int(session_id)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked and (title is not None or category is not None):
                raise SecurityError("Unlock before changing chat content")
            if protected:
                for index, field in enumerate(fields):
                    if field in {"title=?", "category=?"}:
                        values[index] = self._chat_encrypt(field[:-2], values[index], sid)
            values.append(sid)
            con.execute(f"UPDATE sessions SET {', '.join(fields)}, updated_at=CURRENT_TIMESTAMP WHERE id=?", values)
            if is_private:
                con.execute("DELETE FROM memory_items WHERE source_session_id=?", (int(session_id),))
                self._delete_desktop_runs(con, int(session_id))
                con.execute("DELETE FROM reviewed_skills WHERE session_id=?", (int(session_id),))
                con.execute("DELETE FROM reviewed_procedures WHERE session_id=?", (int(session_id),))
            if is_private or memory_enabled is False:
                con.execute("DELETE FROM pending_actions WHERE session_id=? AND tool_name='approve_app_read_branch'", (sid,))
            if memory_enabled is False:
                # Revocation is an explicit stop, never a successful run. No
                # pending conditional read may be resumed after consent returns.
                con.execute("UPDATE desktop_run_steps SET state='unknown' WHERE state='pending' AND run_id IN "
                            "(SELECT id FROM desktop_runs WHERE session_id=? AND kind='app_read_branch' "
                            "AND state IN ('running','unverified'))", (sid,))
                con.execute("UPDATE desktop_runs SET state='stopped',finished_at=CURRENT_TIMESTAMP,graph_json=NULL "
                            "WHERE session_id=? AND kind='app_read_branch' AND state IN ('running','unverified','done','failed')", (sid,))
                con.execute("DELETE FROM desktop_run_payloads WHERE run_id IN "
                            "(SELECT id FROM desktop_runs WHERE session_id=?)", (int(session_id),))

    @staticmethod
    def _delete_desktop_runs(con, session_id):
        con.execute("DELETE FROM desktop_run_payloads WHERE run_id IN "
                    "(SELECT id FROM desktop_runs WHERE session_id=?)", (session_id,))
        con.execute("DELETE FROM reviewed_skill_run_evidence WHERE session_id=?", (session_id,))
        con.execute("DELETE FROM reviewed_procedure_runs WHERE session_id=?", (session_id,))
        con.execute("DELETE FROM desktop_run_steps WHERE run_id IN "
                    "(SELECT id FROM desktop_runs WHERE session_id=?)", (session_id,))
        con.execute("DELETE FROM desktop_runs WHERE session_id=?", (session_id,))

    def delete_session(self, session_id: int) -> None:
        with self._lock, self._connect() as con:
            con.execute("DELETE FROM messages WHERE session_id=?", (int(session_id),))
            con.execute("DELETE FROM pending_actions WHERE session_id=?", (int(session_id),))
            con.execute("DELETE FROM memory_items WHERE source_session_id=?", (int(session_id),))
            self._delete_desktop_runs(con, int(session_id))
            con.execute("DELETE FROM reviewed_skills WHERE session_id=?", (int(session_id),))
            con.execute("DELETE FROM reviewed_procedures WHERE session_id=?", (int(session_id),))
            con.execute("DELETE FROM sessions WHERE id=?", (int(session_id),))

    def search_sessions(self, query: str, limit: int = 50) -> list[dict]:
        q = f"%{query.strip()}%"
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return []
            self._chat_search_functions(con, protected)
            rows = con.execute(
                "SELECT DISTINCT s.* FROM sessions s LEFT JOIN messages m ON m.session_id=s.id "
                "WHERE s.archived=0 AND (yaa_title(s.title,s.id) LIKE ? OR "
                "yaa_message(m.content,m.id,m.session_id,m.role,m.agent) LIKE ?) "
                "ORDER BY s.pinned DESC,s.updated_at DESC LIMIT ?",
                (q, q, max(1, int(limit))),
            ).fetchall()
            return [item for r in rows if (item := self._session_content(r, protected)) is not None]

    def touch_session(self, session_id: int) -> None:
        with self._lock, self._connect() as con:
            con.execute("UPDATE sessions SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (int(session_id),))

    def add_message(self, role: str, content: str, agent: str, session_id: int | None = None):
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                raise SecurityError("Unlock before storing chat messages")
            cur = con.execute(
                "INSERT INTO messages(role,content,agent,session_id) VALUES(?,?,?,?)",
                (role, "" if protected else content, agent, session_id),
            )
            if protected:
                mid = int(cur.lastrowid)
                con.execute("UPDATE messages SET content=? WHERE id=?", (
                    self._chat_encrypt("message", content, mid, session_id, role, agent), mid))
            if session_id:
                con.execute("UPDATE sessions SET updated_at=CURRENT_TIMESTAMP WHERE id=?", (int(session_id),))

    def recent_messages(self, agent: str, limit: int = 30, session_id: int | None = None) -> list[dict]:
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return []
            if session_id:
                rows = con.execute(
                    "SELECT * FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
                    (int(session_id), limit),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM messages WHERE agent=? ORDER BY id DESC LIMIT ?",
                    (agent, limit),
                ).fetchall()
            result = []
            for row in reversed(rows):
                content = self._chat_decode(protected, "message", row["content"], row["id"],
                                            row["session_id"], row["role"], row["agent"])
                if content is not None:
                    result.append({"role": row["role"], "content": content})
            return result

    def clear_messages(self, agent: str | None = None, session_id: int | None = None) -> None:
        with self._lock, self._connect() as con:
            if session_id:
                con.execute("DELETE FROM messages WHERE session_id=?", (int(session_id),))
            elif agent:
                con.execute("DELETE FROM messages WHERE agent=?", (agent,))
            else:
                con.execute("DELETE FROM messages")

    def _migrate_log_content(self, con):
        protected, unlocked = self._owner_note_policy(con)
        if not protected or not unlocked:
            return False
        changed = False
        # Fixed table/column names only. Preserve timestamps and identifiers.
        for table, identity in (("activity", "kind"), ("task_events", "event")):
            for row in con.execute(f"SELECT id,{identity},detail FROM {table} WHERE typeof(detail)='text'").fetchall():
                stored = self._chat_encrypt(table, row["detail"], row["id"], row[identity])
                con.execute(f"UPDATE {table} SET detail=? WHERE id=?", (stored, row["id"]))
                changed = True
        return changed

    # ---------------- Activity ----------------
    def add_activity(self, kind: str, detail: str):
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return
            content = (detail or "")[:8000]
            cur = con.execute("INSERT INTO activity(kind,detail) VALUES(?,?)", (kind, "" if protected else content))
            if protected:
                rid = int(cur.lastrowid)
                con.execute("UPDATE activity SET detail=? WHERE id=?", (
                    self._chat_encrypt("activity", content, rid, kind), rid))

    def recent_activity(self, limit: int = 200) -> list[dict]:
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return []
            rows = con.execute(
                "SELECT id,created_at,kind,detail FROM activity ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            result = []
            for row in rows:
                detail = self._chat_decode(protected, "activity", row["detail"], row["id"], row["kind"])
                if detail is not None:
                    result.append({**dict(row), "detail": detail})
            return result

    def clear_activity(self) -> None:
        with self._lock, self._connect() as con:
            con.execute("DELETE FROM activity")

    # ---------------- Pending agent actions ----------------
    @staticmethod
    def _pending_action_aad(session_id, tool_name):
        binding = json.dumps([session_id, tool_name], ensure_ascii=False, separators=(",", ":"))
        return b"yaa-pending-action:v1:" + binding.encode("utf-8")

    def _encrypt_pending_action(self, session_id, tool_name, arguments, summary):
        payload = json.dumps({"arguments": arguments, "summary": summary}, ensure_ascii=False)
        return self._memory_security.encrypt(
            payload.encode("utf-8"), self._pending_action_aad(session_id, tool_name)
        )

    def _migrate_pending_action_encryption(self, con):
        protected, unlocked = self._owner_note_policy(con)
        if not protected or not unlocked:
            return False
        rows = con.execute(
            "SELECT * FROM pending_actions WHERE typeof(arguments_json)='text'"
        ).fetchall()
        for row in rows:
            # Legacy approval previews are not durable execution authority.
            # Require a fresh preview rather than carrying approval state across
            # a security migration, including malformed legacy arguments.
            con.execute("DELETE FROM pending_actions WHERE session_id=?", (row["session_id"],))
        return bool(rows)

    def set_pending_action(self, session_id: int, tool_name: str, arguments: dict, summary: str) -> None:
        if not isinstance(arguments, dict) or not isinstance(summary, str):
            raise ValueError("Invalid pending action payload")
        session_id = int(session_id)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                raise SecurityError("Unlock before storing a pending action")
            stored = (self._encrypt_pending_action(session_id, tool_name, arguments, summary)
                      if protected else json.dumps(arguments, ensure_ascii=False))
            con.execute(
                "INSERT INTO pending_actions(session_id,tool_name,arguments_json,summary) VALUES(?,?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET tool_name=excluded.tool_name, arguments_json=excluded.arguments_json, "
                "summary=excluded.summary, created_at=CURRENT_TIMESTAMP",
                (session_id, tool_name, stored, "" if protected else summary),
            )

    def get_pending_action(self, session_id: int) -> dict | None:
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return None
            row = con.execute("SELECT * FROM pending_actions WHERE session_id=?", (int(session_id),)).fetchone()
            if not row:
                return None
            data = dict(row)
            stored = data.pop("arguments_json")
            try:
                if protected:
                    if not isinstance(stored, bytes):
                        return None
                    plaintext = self._memory_security.decrypt(
                        stored, self._pending_action_aad(row["session_id"], row["tool_name"])
                    )
                    payload = json.loads(plaintext)
                    if not isinstance(payload, dict) or not isinstance(payload.get("summary"), str):
                        return None
                    data["summary"] = payload["summary"]
                    arguments = payload.get("arguments")
                else:
                    if not isinstance(stored, str):
                        return None
                    arguments = json.loads(stored)
                if not isinstance(arguments, dict):
                    return None
                data["arguments"] = arguments
            except (SecurityError, ValueError, UnicodeError):
                return None
            return data

    def clear_pending_action(self, session_id: int) -> None:
        with self._lock, self._connect() as con:
            con.execute("DELETE FROM pending_actions WHERE session_id=?", (int(session_id),))

    # ---------------- Facebook groups ----------------
    def upsert_groups(self, groups: list[dict]) -> int:
        count = 0
        with self._lock, self._connect() as con:
            for g in groups:
                name = str(g.get("name") or "").strip()
                url = str(g.get("url") or "").strip()
                if not name or not url:
                    continue
                con.execute(
                    "INSERT INTO facebook_groups(name,url,tags,enabled) VALUES(?,?,?,1) "
                    "ON CONFLICT(url) DO UPDATE SET name=excluded.name, tags=excluded.tags, enabled=1, discovered_at=CURRENT_TIMESTAMP",
                    (name, url, str(g.get("tags") or "")),
                )
                count += 1
        return count

    @staticmethod
    def _norm(value: str) -> str:
        import re
        import unicodedata
        text = unicodedata.normalize("NFKC", value or "")
        text = re.sub(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]", "", text).replace("ـ", "")
        text = text.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ؤ": "و", "ئ": "ي"}))
        return " ".join(text.split()).casefold()

    def list_groups(self, keyword: str = "", limit: int = 500, enabled_only: bool = True) -> list[dict]:
        with self._lock, self._connect() as con:
            if enabled_only:
                rows = con.execute("SELECT * FROM facebook_groups WHERE enabled=1 ORDER BY name LIMIT ?", (max(1, int(limit)),)).fetchall()
            else:
                rows = con.execute("SELECT * FROM facebook_groups ORDER BY name LIMIT ?", (max(1, int(limit)),)).fetchall()
        result = [dict(r) for r in rows]
        if keyword:
            n = self._norm(keyword)
            result = [g for g in result if n in self._norm(f"{g['name']} {g.get('tags','')}")]
        return result

    def count_groups(self, keyword: str = "") -> int:
        return len(self.list_groups(keyword=keyword, limit=5000))

    # ---------------- Smart rules ----------------
    _RULE_CONTENT_FIELDS = ("name", "command_text", "source_page_url", "group_keyword",
                            "weekdays", "post_urls", "selected_groups")

    def _migrate_rule_content(self, con):
        protected, unlocked = self._owner_note_policy(con)
        if not protected or not unlocked:
            return False
        con.execute("CREATE TABLE IF NOT EXISTS rule_content_migration (version INTEGER PRIMARY KEY)")
        if con.execute("SELECT 1 FROM rule_content_migration WHERE version=1").fetchone():
            return False
        rows = con.execute("SELECT * FROM smart_rules").fetchall()
        for row in rows:
            if any(not isinstance(row[field], str) for field in self._RULE_CONTENT_FIELDS):
                raise SecurityError("Unrecognized legacy rule content")
            self._encrypt_rule_content(con, row["id"], row)
        con.execute("INSERT INTO rule_content_migration(version) VALUES(1)")
        return bool(rows)

    def _encrypt_rule_content(self, con, rule_id, values):
        fields = self._RULE_CONTENT_FIELDS
        encrypted = [self._chat_encrypt("rule:" + field, values[field], rule_id) for field in fields]
        con.execute("UPDATE smart_rules SET " + ",".join(field + "=?" for field in fields) + " WHERE id=?",
                    (*encrypted, rule_id))

    def _decode_rule(self, row, protected):
        if row is None:
            return None
        result = dict(row)
        if protected:
            for field in self._RULE_CONTENT_FIELDS:
                value = self._chat_decode(True, "rule:" + field, row[field], row["id"])
                if value is None:
                    return None
                result[field] = value
        elif any(isinstance(row[field], bytes) for field in self._RULE_CONTENT_FIELDS):
            # Never interpret ciphertext as a legacy plaintext schedule.
            return None
        for field in ("weekdays", "post_urls", "selected_groups"):
            try:
                value = json.loads(result[field] or "[]")
                if not isinstance(value, list):
                    raise ValueError("Expected list")
                result[field] = value
            except (ValueError, TypeError):
                if protected:
                    return None
                result[field] = []
        return result

    def add_rule(self, plan: Any) -> int:
        weekdays = list(getattr(plan, "weekdays", []) or [])
        run_once_at = str(getattr(plan, "run_once_at", "") or "")
        if run_once_at:
            next_run = run_once_at
        else:
            from ..agent.legacy_smart import calculate_next_run
            next_run = calculate_next_run(weekdays, str(getattr(plan, "run_time", "20:00")))
        fields = {
            "name": str(plan.name), "command_text": str(plan.command_text),
            "source_page_url": str(plan.source_page_url), "weekdays": json.dumps(weekdays),
            "group_keyword": str(plan.group_keyword),
            "post_urls": json.dumps(getattr(plan, "post_urls", []) or [], ensure_ascii=False),
            "selected_groups": json.dumps(getattr(plan, "selected_groups", []) or [], ensure_ascii=False),
        }
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                raise SecurityError("Unlock before storing a scheduled rule")
            stored = {field: "" if protected else value for field, value in fields.items()}
            cur = con.execute(
                "INSERT INTO smart_rules(name,command_text,source_page_url,weekdays,run_time,run_once_at,post_mode,post_offset,"
                "group_keyword,max_groups,interval_seconds,no_repeat_days,share_mode,next_run_at,post_count,post_urls,selected_groups,approval_snapshot,enabled) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
                (stored["name"], stored["command_text"], stored["source_page_url"], stored["weekdays"],
                 str(plan.run_time), run_once_at, str(plan.post_mode), int(plan.post_offset),
                 stored["group_keyword"], int(plan.max_groups), int(plan.interval_seconds), int(plan.no_repeat_days),
                 str(plan.share_mode), next_run, max(1, min(4, int(getattr(plan, "post_count", 1)))),
                 stored["post_urls"], stored["selected_groups"], int(bool(getattr(plan, "approval_snapshot", False)))),
            )
            rule_id = int(cur.lastrowid)
            if protected:
                self._encrypt_rule_content(con, rule_id, fields)
            return rule_id

    def list_rules(self, limit: int = 100) -> list[dict]:
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return []
            rows = con.execute("SELECT * FROM smart_rules ORDER BY id DESC LIMIT ?", (max(1, int(limit)),)).fetchall()
            return [item for row in rows if (item := self._decode_rule(row, protected)) is not None]

    def get_rule(self, rule_id: int) -> dict | None:
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return None
            return self._decode_rule(con.execute("SELECT * FROM smart_rules WHERE id=?", (int(rule_id),)).fetchone(), protected)

    def due_rules(self, now_iso: str | None = None) -> list[dict]:
        now_iso = now_iso or datetime.now().replace(microsecond=0).isoformat()
        with self._lock, self._connect() as con:
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return []
            rows = con.execute(
                "SELECT * FROM smart_rules WHERE enabled=1 AND next_run_at IS NOT NULL AND next_run_at<=? ORDER BY next_run_at,id",
                (now_iso,),
            ).fetchall()
            return [item for row in rows if (item := self._decode_rule(row, protected)) is not None]

    def advance_rule(self, rule_id: int) -> None:
        rule = self.get_rule(rule_id)
        if not rule:
            return
        if rule.get("run_once_at"):
            with self._lock, self._connect() as con:
                con.execute("UPDATE smart_rules SET enabled=0,next_run_at=NULL WHERE id=?", (int(rule_id),))
            return
        from ..agent.legacy_smart import calculate_next_run
        # Move the reference one second beyond now to avoid reselecting the same slot.
        next_run = calculate_next_run(rule.get("weekdays") or [], rule.get("run_time") or "20:00", datetime.now() + timedelta(seconds=1))
        with self._lock, self._connect() as con:
            con.execute("UPDATE smart_rules SET next_run_at=? WHERE id=?", (next_run, int(rule_id)))

    def set_rule_enabled(self, rule_id: int, enabled: bool) -> None:
        with self._lock, self._connect() as con:
            con.execute("UPDATE smart_rules SET enabled=? WHERE id=?", (1 if enabled else 0, int(rule_id)))

    def delete_rule(self, rule_id: int) -> None:
        with self._lock, self._connect() as con:
            con.execute("DELETE FROM smart_rules WHERE id=?", (int(rule_id),))

    def add_task_event(self, rule_id: int | None, event: str, detail: str = "") -> None:
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return
            content = detail[:4000]
            cur = con.execute("INSERT INTO task_events(rule_id,event,detail) VALUES(?,?,?)", (rule_id, event, "" if protected else content))
            if protected:
                rid = int(cur.lastrowid)
                con.execute("UPDATE task_events SET detail=? WHERE id=?", (
                    self._chat_encrypt("task_events", content, rid, event), rid))

    _MEMORY_SOURCE_VISIBLE = (
        "(source_session_id IS NULL OR EXISTS (SELECT 1 FROM sessions "
        "WHERE sessions.id=memory_items.source_session_id AND sessions.is_private=0))"
    )
    _MEMORY_SOURCE_WRITABLE = "SELECT 1 FROM sessions WHERE id=? AND is_private=0 AND memory_enabled=1"

    _MEMORY_CREDENTIAL = re.compile(
        r"\b(?:sk-|gsk_|gh[pousr]_|github_pat_)[A-Za-z0-9_-]{15,}\b"
        r"|-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"
        r"""|https?://[^\s/:"'@]+:[^\s/"'@]+@"""
        r"|\bbearer[ \t]+[A-Za-z0-9._~+/-]{12,}={0,2}"
        r"|(?:\b(?:[A-Za-z0-9]{1,24}_)?(?:password|passphrase|api[ _-]?key|"
        r"access[ _-]?token|refresh[ _-]?token|client[ _-]?secret|token)\b"
        r"|كلمة[ \t]*(?:المرور|السر))[\"']?[ \t]*[:=][ \t]*[\"']?[^\s\"',;}]+",
        re.IGNORECASE,
    )

    @staticmethod
    def _owner_note_aad(memory_id, source_session_id):
        return f"yaa-owner-note:v1:{memory_id}:{source_session_id}".encode("ascii")

    def _owner_note_policy(self, con):
        """Return whether encryption is required and whether the active key matches."""
        marker = con.execute("SELECT key_check FROM owner_note_security WHERE id=1").fetchone()
        security = self._memory_security
        if marker is None:
            return security is not None, False
        if security is None or not security.unlocked or not isinstance(marker["key_check"], bytes):
            return True, False
        try:
            return True, security.decrypt(marker["key_check"], SecurityManager.OWNER_NOTE_KEY_AAD) == SecurityManager.OWNER_NOTE_KEY_CHECK
        except SecurityError:
            return True, False

    def _migrate_owner_note_encryption(self, con) -> bool:
        security = self._memory_security
        if security is None or not security.unlocked:
            return False
        marker = con.execute("SELECT 1 FROM owner_note_security WHERE id=1").fetchone()
        if marker is not None:
            return False
        rows = con.execute("SELECT id,content,source_session_id FROM memory_items WHERE kind='owner_note'").fetchall()
        for row in rows:
            plaintext = row["content"]
            if not isinstance(plaintext, str):
                raise SecurityError("Unrecognized owner note format")
            con.execute(
                "UPDATE memory_items SET content=? WHERE id=?",
                (self._encrypt_owner_note(row["id"], row["source_session_id"], plaintext), row["id"]),
            )
        con.execute(
            "INSERT INTO owner_note_security(id,key_check) VALUES(1,?)",
            (security.encrypt(SecurityManager.OWNER_NOTE_KEY_CHECK, SecurityManager.OWNER_NOTE_KEY_AAD),),
        )
        return bool(rows)

    @staticmethod
    def _other_memory_aad(memory_id, source_session_id, kind):
        # JSON encodes the tuple unambiguously, including an unsourced row.
        metadata = json.dumps([memory_id, source_session_id, kind], ensure_ascii=False, separators=(",", ":"))
        return b"yaa-memory-content:v1:" + metadata.encode("utf-8")

    def _encrypt_other_memory(self, memory_id, source_session_id, kind, content):
        return self._memory_security.encrypt(
            content.encode("utf-8"), self._other_memory_aad(memory_id, source_session_id, kind)
        )

    def _migrate_other_memory_encryption(self, con):
        # Reuse the authenticated owner-note key marker. Never migrate under
        # a wrong or locked key, and never reinterpret existing ciphertext.
        protected, unlocked = self._owner_note_policy(con)
        if not protected or not unlocked:
            return False
        rows = con.execute(
            "SELECT id,source_session_id,kind,content FROM memory_items "
            "WHERE kind<>'owner_note' AND typeof(content)='text'"
        ).fetchall()
        for row in rows:
            content = self._encrypt_other_memory(
                row["id"], row["source_session_id"], row["kind"], row["content"]
            )
            con.execute("UPDATE memory_items SET content=? WHERE id=?", (content, row["id"]))
        return bool(rows)

    def _read_other_memory(self, row, protected):
        content = row["content"]
        if not protected:
            return content if isinstance(content, str) else None
        if not isinstance(content, bytes):
            return None
        try:
            return self._memory_security.decrypt(
                content, self._other_memory_aad(row["id"], row["source_session_id"], row["kind"])
            ).decode("utf-8")
        except (SecurityError, UnicodeError):
            return None

    def _encrypt_owner_note(self, memory_id, source_session_id, content):
        return self._memory_security.encrypt(content.encode("utf-8"), self._owner_note_aad(memory_id, source_session_id))

    def _read_owner_note(self, row, protected):
        content = row["content"]
        if not protected:
            return content if isinstance(content, str) else None
        if not isinstance(content, bytes):
            return None
        try:
            return self._memory_security.decrypt(
                content, self._owner_note_aad(row["id"], row["source_session_id"])
            ).decode("utf-8")
        except (SecurityError, UnicodeError):
            return None

    def add_memory_item(self, kind: str, content: str, source_session_id: int | None = None) -> int | None:
        if self._MEMORY_CREDENTIAL.search(content):
            return None
        kind = kind[:40]
        content = content[:8000]
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return None
            cur = con.execute(
                "INSERT INTO memory_items(kind,content,source_session_id) "
                "SELECT ?,?,? WHERE ? IS NULL OR EXISTS (" + self._MEMORY_SOURCE_WRITABLE + ")",
                (kind, "" if protected else content, source_session_id, source_session_id, source_session_id),
            )
            if not cur.rowcount:
                return None
            memory_id = int(cur.lastrowid)
            if protected:
                stored = (self._encrypt_owner_note(memory_id, source_session_id, content)
                          if kind == "owner_note" else
                          self._encrypt_other_memory(memory_id, source_session_id, kind, content))
                con.execute("UPDATE memory_items SET content=? WHERE id=?", (stored, memory_id))
            return memory_id

    def save_reviewed_skill(self, session_id: int, name: str, version: int) -> bool:
        with self._lock, self._connect() as con:
            cursor = con.execute(
                "INSERT INTO reviewed_skills(session_id,name,version) "
                "SELECT id,?,? FROM sessions WHERE id=? AND is_private=0 AND memory_enabled=1 "
                "ON CONFLICT(session_id,name) DO UPDATE SET version=excluded.version, "
                "successful_runs=0, last_verified_at=NULL, last_window_count=NULL "
                "WHERE reviewed_skills.version<>excluded.version",
                (name, version, session_id),
            )
            return bool(cursor.rowcount)

    def reviewed_skills(self, session_id: int) -> list[dict]:
        with self._lock, self._connect() as con:
            rows = con.execute(
                "SELECT reviewed_skills.* FROM reviewed_skills JOIN sessions ON sessions.id=reviewed_skills.session_id "
                "WHERE session_id=? AND is_private=0 AND memory_enabled=1 ORDER BY name",
                (session_id,),
            ).fetchall()
            return [dict(row) for row in rows]

    def record_reviewed_skill_success(self, session_id: int, name: str, version: int, *, window_count: int | None = None,
                                      completed_run_id: int | None = None) -> None:
        with self._lock, self._connect() as con:
            # The evidence claim and counter update form one transaction.
            # A completed inventory run can certify at most one skill execution.
            con.execute("BEGIN IMMEDIATE")
            if completed_run_id is not None:
                claimed = con.execute(
                    "INSERT OR IGNORE INTO reviewed_skill_run_evidence(run_id,session_id,name,version) "
                    "SELECT desktop_runs.id,desktop_runs.session_id,?,? FROM desktop_runs "
                    "JOIN sessions ON sessions.id=desktop_runs.session_id "
                    "JOIN reviewed_skills ON reviewed_skills.session_id=sessions.id "
                    "WHERE desktop_runs.id=? AND sessions.id=? AND desktop_runs.kind='inventory' "
                    "AND desktop_runs.state='done' AND sessions.is_private=0 AND sessions.memory_enabled=1 "
                    "AND reviewed_skills.name=? AND reviewed_skills.version=? "
                    "AND EXISTS (SELECT 1 FROM desktop_run_steps WHERE run_id=desktop_runs.id) "
                    "AND NOT EXISTS (SELECT 1 FROM desktop_run_steps WHERE run_id=desktop_runs.id AND state<>'returned')",
                    (name, version, completed_run_id, session_id, name, version),
                )
                if not claimed.rowcount:
                    return
            elif name != "count_windows" or type(window_count) is not int or window_count < 0:
                return
            con.execute(
                "UPDATE reviewed_skills SET successful_runs=successful_runs+1, last_verified_at=CURRENT_TIMESTAMP, "
                "last_window_count=? WHERE session_id=? AND name=? AND version=? AND EXISTS "
                "(SELECT 1 FROM sessions WHERE id=? AND is_private=0 AND memory_enabled=1)",
                (window_count, session_id, name, version, session_id),
            )

    def delete_reviewed_skill(self, session_id: int, name: str) -> bool:
        with self._lock, self._connect() as con:
            cursor = con.execute("DELETE FROM reviewed_skills WHERE session_id=? AND name=?", (session_id, name))
            return bool(cursor.rowcount)

    def reviewed_procedures(self, session_id):
        from ..agent.procedures import validate_procedure, validate_procedure_graph

        with self._lock, self._connect() as con:
            rows = con.execute(
                "SELECT p.* FROM reviewed_procedures p JOIN sessions s ON s.id=p.session_id "
                "WHERE p.session_id=? AND s.is_private=0 AND s.memory_enabled=1 ORDER BY p.name",
                (session_id,),
            ).fetchall()
            result = []
            for row in rows:
                item = dict(row)
                try:
                    definition = json.loads(item.pop("steps_json"))
                    if isinstance(definition, list):
                        item["steps"] = validate_procedure(item["name"], definition)
                        item["definition_kind"] = "sequence"
                    elif (isinstance(definition, dict) and set(definition) == {"type", "nodes"}
                          and definition.get("type") == "read_graph_v1"):
                        from ..remote.read_graph import decode_graph
                        nodes = validate_procedure_graph(
                            item["name"], decode_graph(json.dumps(definition["nodes"], ensure_ascii=False))
                        )
                        item["nodes"] = nodes
                        item["steps"] = tuple(node.tool for node in nodes)
                        item["definition_kind"] = "graph"
                    else:
                        continue
                except (ValueError, TypeError, KeyError):
                    continue
                result.append(item)
            return result

    def save_reviewed_procedure(self, session_id, name, steps, expected_revision):
        from ..agent.procedures import validate_procedure

        steps = validate_procedure(name, steps)
        return self._save_reviewed_procedure_definition(
            session_id, name, list(steps), expected_revision
        )

    def save_reviewed_graph_procedure(self, session_id, name, nodes, expected_revision):
        from ..agent.procedures import validate_procedure_graph
        from ..remote.read_graph import encode_graph

        nodes = validate_procedure_graph(name, nodes)
        definition = {
            "type": "read_graph_v1",
            "nodes": json.loads(encode_graph(nodes)),
        }
        return self._save_reviewed_procedure_definition(
            session_id, name, definition, expected_revision
        )

    def _save_reviewed_procedure_definition(self, session_id, name, definition, expected_revision):
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute(self._MEMORY_SOURCE_WRITABLE, (session_id,)).fetchone():
                return False
            current = con.execute(
                "SELECT version,revision FROM reviewed_procedures WHERE session_id=? AND name=?",
                (session_id, name),
            ).fetchone()
            if (current["revision"] if current else None) != expected_revision:
                return False
            if current is None and con.execute(
                "SELECT count(*) FROM reviewed_procedures WHERE session_id=?", (session_id,)
            ).fetchone()[0] >= 20:
                return False
            con.execute(
                "INSERT INTO reviewed_procedures(session_id,name,version,revision,steps_json) VALUES(?,?,?,?,?) "
                "ON CONFLICT(session_id,name) DO UPDATE SET version=excluded.version,revision=excluded.revision, "
                "steps_json=excluded.steps_json,successful_runs=0,last_verified_at=NULL",
                (session_id, name, current["version"] + 1 if current else 1, uuid.uuid4().hex,
                 json.dumps(definition, ensure_ascii=False, separators=(",", ":"))),
            )
            return True

    def delete_reviewed_procedure(self, session_id, name):
        with self._lock, self._connect() as con:
            return bool(con.execute("DELETE FROM reviewed_procedures WHERE session_id=? AND name=?",
                                    (session_id, name)).rowcount)

    def start_reviewed_procedure_run(self, session_id, name, revision, steps):
        from ..agent.procedures import validate_procedure

        steps = validate_procedure(name, steps)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute(self._MEMORY_SOURCE_WRITABLE, (session_id,)).fetchone():
                return None
            recipe = con.execute("SELECT steps_json FROM reviewed_procedures WHERE session_id=? AND name=? AND revision=?",
                                 (session_id, name, revision)).fetchone()
            try:
                if not recipe or validate_procedure(name, json.loads(recipe["steps_json"])) != steps:
                    return None
            except (TypeError, ValueError):
                return None
            run_id = int(con.execute("INSERT INTO desktop_runs(session_id,kind,started_at) "
                                     "VALUES(?,'inventory',CURRENT_TIMESTAMP)", (session_id,)).lastrowid)
            con.executemany("INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,'planned')",
                            ((run_id, i, tool) for i, tool in enumerate(steps, 1)))
            con.execute("INSERT INTO reviewed_procedure_runs(run_id,session_id,name,revision) VALUES(?,?,?,?)",
                        (run_id, session_id, name, revision))
            return run_id

    def start_reviewed_graph_procedure_run(self, session_id, name, revision, nodes):
        from ..agent.procedures import validate_procedure_graph
        from ..remote.read_graph import encode_graph, decode_graph

        nodes = validate_procedure_graph(name, nodes)
        encoded = encode_graph(nodes)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute(self._MEMORY_SOURCE_WRITABLE, (session_id,)).fetchone():
                return None
            recipe = con.execute(
                "SELECT steps_json FROM reviewed_procedures WHERE session_id=? AND name=? AND revision=?",
                (session_id, name, revision),
            ).fetchone()
            try:
                definition = json.loads(recipe["steps_json"]) if recipe else None
                if (not isinstance(definition, dict) or set(definition) != {"type", "nodes"}
                        or definition.get("type") != "read_graph_v1"
                        or encode_graph(validate_procedure_graph(
                            name, decode_graph(json.dumps(definition["nodes"], ensure_ascii=False))
                        )) != encoded):
                    return None
            except (TypeError, ValueError, KeyError):
                return None
            row = con.execute(
                "INSERT INTO desktop_runs(session_id,kind,started_at,graph_json) "
                "SELECT id,'read_graph',CURRENT_TIMESTAMP,? FROM sessions "
                "WHERE id=? AND is_private=0 AND memory_enabled=1",
                (encoded, session_id),
            )
            if not row.rowcount:
                return None
            run_id = int(row.lastrowid)
            con.executemany(
                "INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,'planned')",
                ((run_id, ordinal, node.tool) for ordinal, node in enumerate(nodes, 1)),
            )
            con.execute(
                "INSERT INTO reviewed_procedure_runs(run_id,session_id,name,revision) VALUES(?,?,?,?)",
                (run_id, session_id, name, revision),
            )
            return run_id

    def record_reviewed_procedure_success(self, session_id, name, revision, run_id):
        from ..agent.procedures import validate_procedure, validate_procedure_graph

        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if not con.execute(self._MEMORY_SOURCE_WRITABLE, (session_id,)).fetchone():
                return False
            procedure = con.execute(
                "SELECT * FROM reviewed_procedures WHERE session_id=? AND name=? AND revision=?",
                (session_id, name, revision),
            ).fetchone()
            if not procedure:
                return False
            try:
                definition = json.loads(procedure["steps_json"])
                if isinstance(definition, list):
                    steps = validate_procedure(name, definition)
                    run = con.execute(
                        "SELECT 1 FROM desktop_runs r JOIN reviewed_procedure_runs p ON p.run_id=r.id "
                        "WHERE r.id=? AND r.session_id=? AND p.session_id=r.session_id "
                        "AND p.name=? AND p.revision=? AND r.kind='inventory' "
                        "AND r.state='done' AND r.source_run_id IS NULL",
                        (run_id, session_id, name, revision),
                    ).fetchone()
                    expected = [(i, tool, "returned") for i, tool in enumerate(steps, 1)]
                elif (isinstance(definition, dict) and set(definition) == {"type", "nodes"}
                      and definition.get("type") == "read_graph_v1"):
                    from ..remote.read_graph import encode_graph, decode_graph
                    nodes = validate_procedure_graph(
                        name, decode_graph(json.dumps(definition["nodes"], ensure_ascii=False))
                    )
                    encoded = encode_graph(nodes)
                    run = con.execute(
                        "SELECT 1 FROM desktop_runs r JOIN reviewed_procedure_runs p ON p.run_id=r.id "
                        "WHERE r.id=? AND r.session_id=? AND p.session_id=r.session_id "
                        "AND p.name=? AND p.revision=? AND r.kind='read_graph' "
                        "AND r.graph_json=? AND r.state='done' AND r.source_run_id IS NULL",
                        (run_id, session_id, name, revision, encoded),
                    ).fetchone()
                    expected = [(i, node.tool, "returned") for i, node in enumerate(nodes, 1)]
                else:
                    return False
            except (TypeError, ValueError, KeyError):
                return False
            actual = con.execute(
                "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step", (run_id,)
            ).fetchall()
            if not run or [tuple(row) for row in actual] != expected:
                return False
            claimed = con.execute(
                "INSERT OR IGNORE INTO reviewed_skill_run_evidence(run_id,session_id,name,version) VALUES(?,?,?,?)",
                (run_id, session_id, "procedure:" + name, procedure["version"]),
            )
            if not claimed.rowcount:
                return False
            con.execute(
                "UPDATE reviewed_procedures SET successful_runs=successful_runs+1, "
                "last_verified_at=CURRENT_TIMESTAMP WHERE session_id=? AND name=? AND revision=?",
                (session_id, name, revision),
            )
            return True

    def start_desktop_run(self, session_id: int, *, inventory=(), source_run_id=None) -> int | None:
        with self._lock, self._connect() as con:
            row = con.execute(
                "INSERT OR IGNORE INTO desktop_runs(session_id,kind,source_run_id,started_at) "
                "SELECT id,?,?,CURRENT_TIMESTAMP FROM sessions WHERE id=? AND is_private=0 "
                "AND (? IS NULL OR EXISTS (SELECT 1 FROM desktop_runs AS source "
                "WHERE source.id=? AND source.session_id=sessions.id AND source.kind='inventory'))",
                ("inventory" if inventory else "general", source_run_id, session_id, source_run_id, source_run_id),
            )
            if not row.rowcount:
                return None
            run_id = int(row.lastrowid)
            con.executemany(
                "INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,'planned')",
                ((run_id, ordinal, name) for ordinal, name in enumerate(inventory, 1)),
            )
            return run_id

    def start_app_read_workflow_run(self, session_id: int, steps) -> int | None:
        """Persist an allowlisted app read plan and reuse an interrupted identical run."""
        from ..agent.read_workflow import encode_read_workflow, validate_read_workflow
        steps = validate_read_workflow({"steps": list(steps)})
        encoded = encode_read_workflow(steps)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            existing = con.execute(
                "SELECT id,graph_json FROM desktop_runs WHERE session_id=? AND kind='app_read_workflow' "
                "AND state='running' ORDER BY id DESC LIMIT 1", (int(session_id),)
            ).fetchone()
            if existing is not None:
                return int(existing["id"]) if existing["graph_json"] == encoded else None

            # A failed read workflow may contain successful reads plus rejected or
            # dependency-skipped steps. Reuse only an identical plan; the caller
            # creates a fresh approval before this method is reached again.
            retry = con.execute(
                "SELECT id FROM desktop_runs WHERE session_id=? AND kind='app_read_workflow' "
                "AND graph_json=? AND state IN ('failed','stopped') ORDER BY id DESC LIMIT 1",
                (int(session_id), encoded),
            ).fetchone()
            if retry is not None:
                run_id = int(retry["id"])
                con.execute(
                    "UPDATE desktop_runs SET state='running',finished_at=NULL WHERE id=? "
                    "AND state IN ('failed','stopped')", (run_id,)
                )
                return run_id
            row = con.execute(
                "INSERT INTO desktop_runs(session_id,kind,started_at,graph_json) "
                "SELECT id,'app_read_workflow',CURRENT_TIMESTAMP,? FROM sessions WHERE id=? AND is_private=0",
                (encoded, int(session_id)),
            )
            if not row.rowcount:
                return None
            run_id = int(row.lastrowid)
            con.executemany(
                "INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,'planned')",
                ((run_id, ordinal, step["tool"]) for ordinal, step in enumerate(steps, 1)),
            )
            return run_id

    def start_read_graph_run(self, session_id: int, nodes, *, source_run_id=None) -> int | None:
        from ..remote.read_graph import decode_graph, encode_graph, remaining_graph, validate_graph

        nodes = validate_graph(nodes)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if source_run_id is not None:
                source = con.execute(
                    "SELECT graph_json,state FROM desktop_runs WHERE id=? AND session_id=? AND kind='read_graph'",
                    (source_run_id, session_id),
                ).fetchone()
                if source is None or source["state"] not in {"running", "stopped", "failed"}:
                    return None
                steps = con.execute("SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step",
                                    (source_run_id,)).fetchall()
                try:
                    expected = remaining_graph(decode_graph(source["graph_json"]), steps)
                except (ValueError, TypeError):
                    return None
                if expected != nodes:
                    return None
            row = con.execute(
                "INSERT OR IGNORE INTO desktop_runs(session_id,kind,source_run_id,started_at,graph_json) "
                "SELECT id,'read_graph',?,CURRENT_TIMESTAMP,? FROM sessions WHERE id=? AND is_private=0",
                (source_run_id, encode_graph(nodes), session_id),
            )
            if not row.rowcount:
                return None
            run_id = int(row.lastrowid)
            con.executemany(
                "INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,'planned')",
                ((run_id, ordinal, node.tool) for ordinal, node in enumerate(nodes, 1)),
            )
            return run_id

    @staticmethod
    def _file_action_resume_aad(run_id: int, session_id: int) -> bytes:
        return f"yaa-file-action-resume:v1:{int(run_id)}:{int(session_id)}".encode("ascii")

    def _encrypt_file_action_resume(self, run_id, session_id, nodes, evidence=None):
        security = self._memory_security
        if security is None or not security.unlocked:
            return None
        from ..remote.file_action_graph import encode_resume_payload
        try:
            payload = encode_resume_payload(nodes, evidence).encode("utf-8")
            return security.encrypt(payload, self._file_action_resume_aad(run_id, session_id))
        except (SecurityError, ValueError, TypeError):
            return None

    def start_file_action_graph_run(self, session_id: int, nodes, *, source_run_id=None) -> int | None:
        """Persist a write-plan ledger and, when unlocked, its encrypted resume payload."""
        from ..remote.file_action_graph import (
            decode_resume_payload, encode_graph, remaining_file_action_graph, validate_graph,
        )

        nodes = validate_graph(nodes)
        graph_json = encode_graph(nodes)
        read_only = _DESKTOP_READ_ONLY_TOOLS
        placeholders = ",".join("?" for _ in read_only)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            session = con.execute(
                "SELECT is_private,memory_enabled FROM sessions WHERE id=?", (int(session_id),)
            ).fetchone()
            if not session or session["is_private"]:
                return None

            if source_run_id is None:
                unresolved = con.execute(
                    "SELECT s.tool FROM desktop_runs r "
                    "JOIN desktop_run_steps s ON s.run_id=r.id "
                    f"WHERE r.session_id=? AND s.state IN ('pending','unknown') "
                    f"AND s.tool NOT IN ({placeholders}) LIMIT 1",
                    (int(session_id), *read_only),
                ).fetchone()
                if unresolved:
                    return None
            else:
                unresolved = con.execute(
                    "SELECT s.tool FROM desktop_runs r "
                    "JOIN desktop_run_steps s ON s.run_id=r.id "
                    f"WHERE r.session_id=? AND s.state IN ('pending','unknown') "
                    f"AND s.tool NOT IN ({placeholders}) LIMIT 1",
                    (int(session_id), *read_only),
                ).fetchone()
                if unresolved:
                    return None
                security = self._memory_security
                if not session["memory_enabled"] or security is None or not security.unlocked:
                    return None
                source = con.execute(
                    "SELECT id,state,kind,graph_json FROM desktop_runs "
                    "WHERE id=? AND session_id=?",
                    (int(source_run_id), int(session_id)),
                ).fetchone()
                if (source is None or source["kind"] != "file_action_graph"
                        or source["state"] not in {"running", "stopped", "failed", "unverified"}):
                    return None
                if con.execute(
                    "SELECT 1 FROM desktop_runs WHERE source_run_id=? LIMIT 1",
                    (int(source_run_id),),
                ).fetchone():
                    return None
                payload_row = con.execute(
                    "SELECT payload FROM desktop_run_payloads WHERE run_id=?",
                    (int(source_run_id),),
                ).fetchone()
                if payload_row is None:
                    return None
                try:
                    decoded = security.decrypt(
                        payload_row["payload"],
                        self._file_action_resume_aad(source_run_id, session_id),
                    ).decode("utf-8")
                    source_nodes, _ = decode_resume_payload(decoded)
                except (SecurityError, UnicodeError, ValueError, TypeError):
                    return None
                if encode_graph(source_nodes) != source["graph_json"]:
                    return None
                source_steps = [dict(step) for step in con.execute(
                    "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step",
                    (int(source_run_id),),
                ).fetchall()]
                if any(step["state"] in {"pending", "unknown"} for step in source_steps):
                    return None
                try:
                    expected = remaining_file_action_graph(source_nodes, source_steps)
                except (ValueError, TypeError):
                    return None
                if expected != nodes:
                    return None
                con.execute(
                    "UPDATE desktop_runs SET state='stopped',finished_at=CURRENT_TIMESTAMP "
                    "WHERE id=? AND state='running'",
                    (int(source_run_id),),
                )

            cursor = con.execute(
                "INSERT INTO desktop_runs(session_id,kind,source_run_id,started_at,graph_json) "
                "VALUES(?,'file_action_graph',?,CURRENT_TIMESTAMP,?)",
                (int(session_id), source_run_id, graph_json),
            )
            run_id = int(cursor.lastrowid)
            con.executemany(
                "INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,'planned')",
                ((run_id, ordinal, node.tool) for ordinal, node in enumerate(nodes, 1)),
            )
            if session["memory_enabled"]:
                encrypted = self._encrypt_file_action_resume(run_id, session_id, nodes)
                if encrypted is not None:
                    con.execute(
                        "INSERT INTO desktop_run_payloads(run_id,payload) VALUES(?,?)",
                        (run_id, encrypted),
                    )
            return run_id

    def checkpoint_file_action_step(self, run_id: int, step: int, tool: str, evidence: dict, *, reconcile: bool = False) -> bool:
        """Atomically persist encrypted output evidence and mark one write as returned."""
        from ..remote.file_action_graph import decode_resume_payload, encode_graph, encode_resume_payload

        if type(reconcile) is not bool or type(step) is not int or step < 1 or not isinstance(evidence, dict):
            return False
        security = self._memory_security
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            run = con.execute(
                "SELECT session_id,graph_json FROM desktop_runs WHERE id=? AND kind='file_action_graph' "
                "AND (state='running' OR (? AND state IN ('stopped','failed','unverified')))",
                (int(run_id), reconcile),
            ).fetchone()
            if run is None:
                return False
            payload_row = con.execute(
                "SELECT payload FROM desktop_run_payloads WHERE run_id=?", (int(run_id),)
            ).fetchone()
            if reconcile and payload_row is None:
                return False
            encrypted = None
            if payload_row is not None:
                if security is None or not security.unlocked:
                    return False
                try:
                    decoded = security.decrypt(
                        payload_row["payload"],
                        self._file_action_resume_aad(run_id, run["session_id"]),
                    ).decode("utf-8")
                    nodes, evidence_map = decode_resume_payload(decoded)
                    if (encode_graph(nodes) != run["graph_json"]
                            or step > len(nodes) or nodes[step - 1].tool != tool):
                        return False
                    evidence_map[nodes[step - 1].key] = evidence
                    encrypted = security.encrypt(
                        encode_resume_payload(nodes, evidence_map).encode("utf-8"),
                        self._file_action_resume_aad(run_id, run["session_id"]),
                    )
                except (SecurityError, UnicodeError, ValueError, TypeError):
                    return False
            cursor = con.execute(
                "UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=? "
                "AND tool=? AND state IN ('pending',?)",
                (int(run_id), step, tool, 'unknown' if reconcile else 'planned'),
            )
            if not cursor.rowcount:
                return False
            if encrypted is not None:
                con.execute(
                    "UPDATE desktop_run_payloads SET payload=? WHERE run_id=?",
                    (encrypted, int(run_id)),
                )
            return True

    def get_file_action_graph_resume(self, session_id: int, run_id: int) -> dict | None:
        """Return decrypted resume data only for an unlocked, non-private memory-enabled session."""
        from ..remote.file_action_graph import decode_resume_payload, encode_graph

        security = self._memory_security
        if security is None or not security.unlocked:
            return None
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT r.state,r.kind,r.graph_json,r.source_run_id,s.is_private,s.memory_enabled "
                "FROM desktop_runs r JOIN sessions s ON s.id=r.session_id "
                "WHERE r.id=? AND r.session_id=?",
                (int(run_id), int(session_id)),
            ).fetchone()
            if (row is None or row["kind"] != "file_action_graph"
                    or row["is_private"] or not row["memory_enabled"]):
                return None
            payload_row = con.execute(
                "SELECT payload FROM desktop_run_payloads WHERE run_id=?", (int(run_id),)
            ).fetchone()
            if payload_row is None:
                return None
            steps = con.execute(
                "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step",
                (int(run_id),),
            ).fetchall()
        try:
            decoded = security.decrypt(
                payload_row["payload"], self._file_action_resume_aad(run_id, session_id)
            ).decode("utf-8")
            nodes, evidence = decode_resume_payload(decoded)
            if encode_graph(nodes) != row["graph_json"]:
                return None
        except (SecurityError, UnicodeError, ValueError, TypeError):
            return None
        return {
            "state": row["state"], "source_run_id": row["source_run_id"],
            "nodes": nodes, "evidence": evidence,
            "steps": [dict(step) for step in steps],
        }


    @staticmethod
    def _mixed_workflow_resume_aad(run_id: int, session_id: int) -> bytes:
        return f"yaa-mixed-workflow-resume:v1:{int(run_id)}:{int(session_id)}".encode("ascii")

    def _encrypt_mixed_workflow_resume(self, run_id, session_id, nodes, evidence=None):
        security = self._memory_security
        if security is None or not security.unlocked:
            return None
        from ..agent.workflow_graph import encode_workflow_resume_payload
        try:
            payload = encode_workflow_resume_payload(nodes, evidence).encode("utf-8")
            return security.encrypt(payload, self._mixed_workflow_resume_aad(run_id, session_id))
        except (SecurityError, ValueError, TypeError):
            return None

    def start_mixed_workflow_run(self, session_id: int, nodes, *, source_run_id=None) -> int | None:
        """Persist a redacted mixed ledger and validate any approved continuation."""
        from ..agent.workflow_graph import (
            decode_workflow_resume_payload, encode_workflow_graph,
            remaining_workflow_graph, validate_workflow_graph,
        )
        from ..remote.read_graph import READ_TOOLS

        nodes = validate_workflow_graph(nodes)
        graph_json = encode_workflow_graph(nodes)
        if source_run_id is not None and (type(source_run_id) is not int or source_run_id < 1):
            return None
        read_only = tuple(READ_TOOLS.values())
        placeholders = ",".join("?" for _ in read_only)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            session = con.execute(
                "SELECT is_private,memory_enabled FROM sessions WHERE id=?", (int(session_id),)
            ).fetchone()
            if not session or session["is_private"]:
                return None

            unresolved = con.execute(
                "SELECT s.tool FROM desktop_runs r "
                "JOIN desktop_run_steps s ON s.run_id=r.id "
                f"WHERE r.session_id=? AND s.state IN ('pending','unknown') "
                f"AND s.tool NOT IN ({placeholders}) LIMIT 1",
                (int(session_id), *read_only),
            ).fetchone()
            if unresolved:
                return None

            if source_run_id is not None:
                security = self._memory_security
                if not session["memory_enabled"] or security is None or not security.unlocked:
                    return None
                source = con.execute(
                    "SELECT id,state,kind,graph_json FROM desktop_runs "
                    "WHERE id=? AND session_id=?",
                    (int(source_run_id), int(session_id)),
                ).fetchone()
                if (source is None or source["kind"] != "mixed_workflow"
                        or source["state"] not in {"running", "stopped", "failed", "unverified"}):
                    return None
                if con.execute(
                    "SELECT 1 FROM desktop_runs WHERE source_run_id=? LIMIT 1",
                    (int(source_run_id),),
                ).fetchone():
                    return None
                payload_row = con.execute(
                    "SELECT payload FROM desktop_run_payloads WHERE run_id=?",
                    (int(source_run_id),),
                ).fetchone()
                if payload_row is None:
                    return None
                try:
                    decoded = security.decrypt(
                        payload_row["payload"],
                        self._mixed_workflow_resume_aad(source_run_id, session_id),
                    ).decode("utf-8")
                    source_nodes, evidence = decode_workflow_resume_payload(decoded)
                    if encode_workflow_graph(source_nodes) != source["graph_json"]:
                        return None
                    source_steps = [dict(step) for step in con.execute(
                        "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step",
                        (int(source_run_id),),
                    ).fetchall()]
                    expected = remaining_workflow_graph(
                        source_nodes, source_steps, evidence=evidence
                    )
                except (SecurityError, UnicodeError, ValueError, TypeError, KeyError):
                    return None
                if expected != nodes:
                    return None
                con.execute(
                    "UPDATE desktop_runs SET state='stopped',finished_at=CURRENT_TIMESTAMP "
                    "WHERE id=? AND state='running'",
                    (int(source_run_id),),
                )

            active = con.execute(
                "SELECT 1 FROM desktop_runs WHERE session_id=? AND state='running' "
                "AND (? IS NULL OR id<>?) LIMIT 1",
                (int(session_id), source_run_id, source_run_id),
            ).fetchone()
            if active:
                return None

            cursor = con.execute(
                "INSERT OR IGNORE INTO desktop_runs(session_id,kind,source_run_id,started_at,graph_json) "
                "VALUES(?,'mixed_workflow',?,CURRENT_TIMESTAMP,?)",
                (int(session_id), source_run_id, graph_json),
            )
            if not cursor.rowcount:
                return None
            run_id = int(cursor.lastrowid)
            con.executemany(
                "INSERT INTO desktop_run_steps(run_id,step,tool,state) VALUES(?,?,?,'planned')",
                ((run_id, ordinal, READ_TOOLS[node.tool] if node.kind == "read" else node.tool)
                 for ordinal, node in enumerate(nodes, 1)),
            )
            if session["memory_enabled"]:
                encrypted = self._encrypt_mixed_workflow_resume(run_id, session_id, nodes)
                if encrypted is not None:
                    con.execute(
                        "INSERT INTO desktop_run_payloads(run_id,payload) VALUES(?,?)",
                        (run_id, encrypted),
                    )
            return run_id

    def checkpoint_mixed_workflow_step(
        self, run_id: int, step: int, tool: str, evidence: dict, *, reconcile: bool = False
    ) -> bool:
        """Store encrypted write evidence; reconciliation requires an explicit owner approval."""
        from ..agent.workflow_graph import (
            decode_workflow_resume_payload, encode_workflow_graph,
            encode_workflow_resume_payload,
        )

        if (type(step) is not int or step < 1 or not isinstance(evidence, dict)
                or type(reconcile) is not bool):
            return False
        security = self._memory_security
        run_state_clause = (
            "state IN ('running','stopped','failed','unverified')"
            if reconcile else "state='running'"
        )
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            run = con.execute(
                "SELECT session_id,graph_json FROM desktop_runs "
                f"WHERE id=? AND kind='mixed_workflow' AND {run_state_clause}",
                (int(run_id),),
            ).fetchone()
            if run is None:
                return False
            try:
                metadata = json.loads(run["graph_json"])
                item = metadata[step - 1]
                if (not isinstance(item, dict) or item.get("kind") != "file_write"
                        or item.get("tool") != tool):
                    return False
            except (IndexError, TypeError, ValueError, json.JSONDecodeError):
                return False

            payload_row = con.execute(
                "SELECT payload FROM desktop_run_payloads WHERE run_id=?", (int(run_id),)
            ).fetchone()
            encrypted = None
            if payload_row is not None:
                if security is None or not security.unlocked:
                    return False
                try:
                    decoded = security.decrypt(
                        payload_row["payload"],
                        self._mixed_workflow_resume_aad(run_id, run["session_id"]),
                    ).decode("utf-8")
                    nodes, evidence_map = decode_workflow_resume_payload(decoded)
                    if (encode_workflow_graph(nodes) != run["graph_json"]
                            or step > len(nodes) or nodes[step - 1].kind != "file_write"
                            or nodes[step - 1].tool != tool):
                        return False
                    evidence_map[nodes[step - 1].key] = evidence
                    encrypted = security.encrypt(
                        encode_workflow_resume_payload(nodes, evidence_map).encode("utf-8"),
                        self._mixed_workflow_resume_aad(run_id, run["session_id"]),
                    )
                except (SecurityError, UnicodeError, ValueError, TypeError, KeyError):
                    return False

            cursor = con.execute(
                "UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=? "
                "AND tool=? AND state IN ('pending','unknown')",
                (int(run_id), step, tool),
            )
            if not cursor.rowcount:
                return False
            if encrypted is not None:
                con.execute(
                    "UPDATE desktop_run_payloads SET payload=? WHERE run_id=?",
                    (encrypted, int(run_id)),
                )
            return True

    def get_mixed_workflow_resume(self, session_id: int, run_id: int) -> dict | None:
        """Decrypt a mixed plan only for an unlocked, memory-enabled non-private session."""
        from ..agent.workflow_graph import decode_workflow_resume_payload, encode_workflow_graph

        security = self._memory_security
        if security is None or not security.unlocked:
            return None
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT r.state,r.kind,r.graph_json,r.source_run_id,s.is_private,s.memory_enabled "
                "FROM desktop_runs r JOIN sessions s ON s.id=r.session_id "
                "WHERE r.id=? AND r.session_id=?",
                (int(run_id), int(session_id)),
            ).fetchone()
            if (row is None or row["kind"] != "mixed_workflow"
                    or row["is_private"] or not row["memory_enabled"]):
                return None
            payload_row = con.execute(
                "SELECT payload FROM desktop_run_payloads WHERE run_id=?", (int(run_id),)
            ).fetchone()
            if payload_row is None:
                return None
            steps = con.execute(
                "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step",
                (int(run_id),),
            ).fetchall()
        try:
            decoded = security.decrypt(
                payload_row["payload"],
                self._mixed_workflow_resume_aad(run_id, session_id),
            ).decode("utf-8")
            nodes, evidence = decode_workflow_resume_payload(decoded)
            if encode_workflow_graph(nodes) != row["graph_json"]:
                return None
        except (SecurityError, UnicodeError, ValueError, TypeError):
            return None
        return {
            "state": row["state"], "source_run_id": row["source_run_id"],
            "nodes": nodes, "evidence": evidence,
            "steps": [dict(step) for step in steps],
        }

    def checkpoint_desktop_step(self, run_id: int, step: int, tool: str, state: str) -> bool:
        if step < 1 or state not in {"pending", "returned", "rejected", "unknown", "skipped"}:
            return False
        # Claim desktop and file mutations in the INSERT itself. Two callers may have
        # both observed an empty ledger before either one reached dispatch.
        guard = ""
        bindings = ()
        if state == "pending" and tool not in _DESKTOP_READ_ONLY_TOOLS:
            placeholders = ",".join("?" for _ in _DESKTOP_READ_ONLY_TOOLS)
            guard = (
                "AND (kind NOT IN ('general','file_action_graph','mixed_workflow') OR NOT EXISTS ("
                "SELECT 1 FROM desktop_runs r JOIN desktop_run_steps s ON s.run_id=r.id "
                "WHERE r.session_id=desktop_runs.session_id AND s.state IN ('pending','unknown') "
                f"AND s.tool NOT IN ({placeholders}) "
                f"AND NOT (r.kind IN {_APP_READ_KINDS} AND s.tool IN {_APP_READ_TOOLS}))) "
            )
            bindings = _DESKTOP_READ_ONLY_TOOLS
        with self._lock, self._connect() as con:
            cursor = con.execute(
                "INSERT INTO desktop_run_steps(run_id,step,tool,state) "
                "SELECT id,?,?,? FROM desktop_runs WHERE id=? AND state='running' AND kind<>'app_read_branch' "
                "AND (kind='general' OR EXISTS (SELECT 1 FROM desktop_run_steps "
                "WHERE run_id=desktop_runs.id AND step=? AND tool=?)) "
                f"{guard}"
                "ON CONFLICT(run_id,step) DO UPDATE SET state=excluded.state "
                "WHERE desktop_run_steps.tool=excluded.tool "
                "AND (desktop_run_steps.state IN ('planned','pending') OR (desktop_run_steps.state IN ('rejected','skipped') AND EXISTS (SELECT 1 FROM desktop_runs AS retry WHERE retry.id=excluded.run_id AND retry.kind='app_read_workflow')))",
                (step, tool, state, run_id, step, tool, *bindings),
            )
            return bool(cursor.rowcount)

    def finish_desktop_run(self, run_id: int, state: str) -> None:
        with self._lock, self._connect() as con:
            cursor = con.execute(
                "UPDATE desktop_runs SET state=?,finished_at=CURRENT_TIMESTAMP WHERE id=? AND state='running' AND kind<>'app_read_branch'",
                (state, run_id),
            )
            if cursor.rowcount and state == "done":
                run = con.execute(
                    "SELECT kind FROM desktop_runs WHERE id=?", (int(run_id),)
                ).fetchone()
                if run and run["kind"] in {"file_action_graph", "mixed_workflow"}:
                    # A successful continuation completes the whole lineage.
                    # Remove encrypted paths/arguments once they are no longer needed.
                    con.execute(
                        "WITH RECURSIVE lineage(id) AS ("
                        "SELECT id FROM desktop_runs WHERE id=? "
                        "UNION ALL "
                        "SELECT r.source_run_id FROM desktop_runs r "
                        "JOIN lineage l ON r.id=l.id WHERE r.source_run_id IS NOT NULL"
                        ") DELETE FROM desktop_run_payloads "
                        "WHERE run_id IN (SELECT id FROM lineage)",
                        (int(run_id),),
                    )

    def resolve_desktop_step(self, session_id: int, run_id: int, step: int, outcome: str) -> bool:
        """Record an owner-reviewed outcome for one pending/unknown desktop mutation.

        This changes only the ledger. It never retries or dispatches the desktop action.
        """
        if outcome not in {"completed", "not_done"} or type(step) is not int or step < 1:
            return False
        state = "returned" if outcome == "completed" else "rejected"
        read_only = _DESKTOP_READ_ONLY_TOOLS
        placeholders = ",".join("?" for _ in read_only)
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            cursor = con.execute(
                "UPDATE desktop_run_steps SET state=? WHERE run_id=? AND step=? "
                "AND state IN ('pending','unknown') "
                f"AND tool NOT IN ({placeholders}) AND EXISTS ("
                "SELECT 1 FROM desktop_runs r JOIN sessions ON sessions.id=r.session_id "
                "WHERE r.id=desktop_run_steps.run_id AND r.session_id=? "
                "AND sessions.is_private=0 AND r.kind<>'app_read_branch' "
                f"AND NOT (r.kind IN {_APP_READ_KINDS} AND desktop_run_steps.tool IN {_APP_READ_TOOLS}) "
                "AND r.state IN ('running','failed','stopped','unverified'))",
                (state, int(run_id), step, *read_only, int(session_id)),
            )
            return bool(cursor.rowcount)

    def unresolved_desktop_mutation(self, session_id: int) -> dict | None:
        """Return the newest dispatched desktop mutation without a definitive outcome.

        Read-only observations do not block later work. A pending/unknown mutation
        does, because replaying it may duplicate an external or filesystem action.
        """
        read_only = _DESKTOP_READ_ONLY_TOOLS
        placeholders = ",".join("?" for _ in read_only)
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT r.id AS run_id,s.step,s.tool,s.state FROM desktop_runs r "
                "JOIN desktop_run_steps s ON s.run_id=r.id "
                "JOIN sessions ON sessions.id=r.session_id "
                f"WHERE r.session_id=? AND sessions.is_private=0 AND s.state IN ('pending','unknown') "
                f"AND s.tool NOT IN ({placeholders}) "
                f"AND NOT (r.kind IN {_APP_READ_KINDS} AND s.tool IN {_APP_READ_TOOLS}) "
                "ORDER BY r.id DESC,s.step DESC LIMIT 1",
                (int(session_id), *read_only),
            ).fetchone()
            return dict(row) if row is not None else None

    def recent_desktop_episodes(self, session_id: int, *, limit: int = 10, outcome: str = "all") -> list[dict]:
        """A bounded, consent-gated view of existing task evidence, not task content."""
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("Episode limit must be between 1 and 20")
        filters = {"all": "", "completed": "AND r.state='done' ",
                   "review": "AND r.state IN ('stopped','failed','unverified') "}
        if outcome not in filters:
            raise ValueError("Unknown episode outcome filter")
        with self._lock, self._connect() as con:
            rows = con.execute(
                "SELECT r.id,r.kind,r.state,r.started_at,r.finished_at,r.source_run_id,"
                "(SELECT count(*) FROM desktop_run_steps s WHERE s.run_id=r.id) AS step_count,"
                "(SELECT count(*) FROM desktop_run_steps s WHERE s.run_id=r.id AND s.state='returned') AS returned_count "
                "FROM desktop_runs r JOIN sessions ON sessions.id=r.session_id "
                "WHERE r.session_id=? AND sessions.is_private=0 AND sessions.memory_enabled=1 "
                + filters[outcome] + "ORDER BY r.id DESC LIMIT ?", (session_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def desktop_recovery_queue(self, session_id: int, *, limit: int = 10) -> list[dict]:
        """List recent unfinished runs without decrypting or loading task contents."""
        if type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("Recovery queue limit must be between 1 and 20")
        placeholders = ",".join("?" for _ in _DESKTOP_READ_ONLY_TOOLS)
        with self._lock, self._connect() as con:
            rows = con.execute(
                "SELECT r.id,r.kind,r.state,r.source_run_id,"
                "(SELECT min(step) FROM desktop_run_steps s WHERE s.run_id=r.id "
                f"AND s.state IN ('pending','unknown') AND s.tool NOT IN ({placeholders}) "
                f"AND NOT (r.kind IN {_APP_READ_KINDS} AND s.tool IN {_APP_READ_TOOLS})) AS uncertain_step "
                "FROM desktop_runs r JOIN sessions ON sessions.id=r.session_id "
                "WHERE r.session_id=? AND sessions.is_private=0 "
                "AND r.state IN ('running','failed','stopped','unverified') "
                "AND NOT EXISTS (SELECT 1 FROM desktop_runs child "
                "WHERE child.source_run_id=r.id AND child.session_id=r.session_id) "
                "ORDER BY (uncertain_step IS NULL), r.id DESC LIMIT ?",
                (*_DESKTOP_READ_ONLY_TOOLS, session_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def desktop_run_checkpoint(self, session_id: int, run_id: int, *, before: int | None = None) -> dict | None:
        """Read bounded recovery metadata without loading plan inputs or outputs."""
        placeholders = ",".join("?" for _ in _DESKTOP_READ_ONLY_TOOLS)
        with self._lock, self._connect() as con:
            con.execute("BEGIN")
            run = con.execute(
                "SELECT r.id,r.kind,r.state,r.source_run_id,"
                "EXISTS (SELECT 1 FROM desktop_run_payloads p WHERE p.run_id=r.id) AS has_resume_payload,"
                "(SELECT child.id FROM desktop_runs child WHERE child.source_run_id=r.id "
                "AND child.session_id=r.session_id) AS continuation_id "
                "FROM desktop_runs r JOIN sessions ON sessions.id=r.session_id "
                "WHERE r.session_id=? AND r.id=? AND sessions.is_private=0",
                (session_id, run_id),
            ).fetchone()
            if run is None:
                return None
            counts = con.execute(
                "SELECT count(*) AS step_count, count(CASE WHEN state='returned' THEN 1 END) AS returned_count,"
                f"min(CASE WHEN state IN ('pending','unknown') AND tool NOT IN ({placeholders}) "
                f"AND NOT (? IN {_APP_READ_KINDS} AND tool IN {_APP_READ_TOOLS}) "
                "THEN step END) AS uncertain_step FROM desktop_run_steps WHERE run_id=?",
                (*_DESKTOP_READ_ONLY_TOOLS, run['kind'], run_id),
            ).fetchone()
            recent = con.execute(
                "SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? "
                "AND (? IS NULL OR step<?) ORDER BY step DESC LIMIT 9",
                (run_id, before, before),
            ).fetchall()
            return {
                **dict(run), **dict(counts),
                'steps': [dict(step) for step in reversed(recent[:8])],
                'before': recent[7]['step'] if len(recent) > 8 else None,
            }

    def latest_desktop_run(self, session_id: int) -> dict | None:
        return self.get_desktop_run(session_id)

    def get_desktop_run(self, session_id: int, run_id: int | None = None) -> dict | None:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT desktop_runs.*, (SELECT continuation.id FROM desktop_runs AS continuation "
                              "WHERE continuation.source_run_id=desktop_runs.id) AS continuation_id "
                              "FROM desktop_runs JOIN sessions "
                              "ON sessions.id=desktop_runs.session_id "
                              "WHERE desktop_runs.session_id=? AND sessions.is_private=0 "
                              "AND (? IS NULL OR desktop_runs.id=?) "
                              "ORDER BY desktop_runs.id DESC LIMIT 1", (session_id, run_id, run_id)).fetchone()
            if row is None:
                return None
            steps = con.execute("SELECT step,tool,state FROM desktop_run_steps WHERE run_id=? ORDER BY step",
                                (row['id'],)).fetchall()
            return {**dict(row), 'steps': [dict(step) for step in steps]}

    def remember_owner_note(self, content: str, source_session_id: int) -> tuple[int | None, bool]:
        """Insert one explicit note, or reuse its ID without changing provenance."""
        from ..agent.intent import normalized_command

        if self._MEMORY_CREDENTIAL.search(content):
            return None, False

        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute(self._MEMORY_SOURCE_WRITABLE, (source_session_id,)).fetchone() is None:
                return None, False
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return None, False
            notes = con.execute(
                "SELECT id,content,enabled,source_session_id FROM memory_items WHERE kind='owner_note' AND "
                + self._MEMORY_SOURCE_VISIBLE + " ORDER BY enabled DESC,id"
            ).fetchall()
            normalized = normalized_command(content)
            for note in notes:
                existing = self._read_owner_note(note, protected)
                if existing is None:
                    return None, False
                if normalized_command(existing) == normalized:
                    return int(note["id"]), False
            if sum(bool(note["enabled"]) for note in notes) >= 20:
                return None, False
            row = con.execute(
                "INSERT INTO memory_items(kind,content,source_session_id) VALUES('owner_note',?,?)",
                ("" if protected else content, source_session_id),
            )
            memory_id = int(row.lastrowid)
            if protected:
                con.execute(
                    "UPDATE memory_items SET content=? WHERE id=?",
                    (self._encrypt_owner_note(memory_id, source_session_id, content), memory_id),
                )
            return memory_id, True

    def correct_owner_note(self, memory_id: int, content: str, source_session_id: int) -> str:
        from ..agent.intent import normalized_command

        if self._MEMORY_CREDENTIAL.search(content):
            return 'sensitive'

        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute(self._MEMORY_SOURCE_WRITABLE, (source_session_id,)).fetchone() is None:
                return 'blocked'
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return 'blocked'
            rows = con.execute(
                "SELECT id,content,enabled,source_session_id FROM memory_items WHERE kind='owner_note' AND "
                + self._MEMORY_SOURCE_VISIBLE
            ).fetchall()
            if not any(row['id'] == memory_id and row['enabled'] for row in rows):
                return 'missing'
            normalized = normalized_command(content)
            for row in rows:
                existing = self._read_owner_note(row, protected)
                if existing is None:
                    return 'blocked'
                if row['id'] != memory_id and normalized_command(existing) == normalized:
                    return 'duplicate'
            stored = self._encrypt_owner_note(memory_id, source_session_id, content) if protected else content
            con.execute("UPDATE memory_items SET content=?, source_session_id=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
                        (stored, source_session_id, memory_id))
            return 'updated'

    def list_memory_items(self, limit: int = 200, enabled_only: bool = True, *, kind: str | None = None,
                          source_session_id: int | None = None) -> list[dict]:
        with self._lock, self._connect() as con:
            filters = [self._MEMORY_SOURCE_VISIBLE]
            args = []
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return []
            if enabled_only:
                filters.append("enabled=1")
            if kind is not None:
                filters.append("kind=?")
                args.append(kind)
            if source_session_id is not None:
                filters.append("source_session_id=?")
                args.append(int(source_session_id))
            sql = "SELECT * FROM memory_items WHERE " + " AND ".join(filters) + " ORDER BY updated_at DESC,id DESC LIMIT ?"
            args.append(max(1, int(limit)))
            rows = con.execute(sql, args).fetchall()
            items = []
            for row in rows:
                item = dict(row)
                content = (self._read_owner_note(row, protected) if row["kind"] == "owner_note"
                           else self._read_other_memory(row, protected))
                if content is None:
                    continue
                item["content"] = content
                items.append(item)
            return items

    def set_memory_enabled(self, memory_id: int, enabled: bool) -> None:
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return
            con.execute(
                "UPDATE memory_items SET enabled=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                (int(enabled), int(memory_id)),
            )

    def delete_memory_item(self, memory_id: int) -> None:
        with self._lock, self._connect() as con:
            con.execute("BEGIN IMMEDIATE")
            protected, unlocked = self._owner_note_policy(con)
            if protected and not unlocked:
                return
            con.execute("DELETE FROM memory_items WHERE id=?", (int(memory_id),))

    def global_search(self, query: str, limit: int = 50) -> list[dict]:
        term = query.strip()
        if not term:
            return []
        q = f"%{term}%"
        results: list[dict] = []
        with self._lock, self._connect() as con:
            chat_protected, chat_unlocked = self._owner_note_policy(con)
            if not chat_protected or chat_unlocked:
                self._chat_search_functions(con, chat_protected)
                for r in con.execute("SELECT id,yaa_title(title,id) AS title,updated_at FROM sessions "
                                     "WHERE yaa_title(title,id) LIKE ? LIMIT ?", (q, limit)).fetchall():
                    results.append({"type": "chat", "id": r["id"], "title": r["title"], "detail": r["updated_at"]})
            if not chat_protected or chat_unlocked:
                con.create_function("yaa_rule_text", 3, lambda field, value, rid:
                                    self._chat_decode(chat_protected, "rule:" + field, value, rid))
                for row in con.execute("SELECT * FROM smart_rules WHERE "
                                       "yaa_rule_text('name',name,id) LIKE ? OR "
                                       "yaa_rule_text('command_text',command_text,id) LIKE ? LIMIT ?", (q, q, limit)):
                    r = self._decode_rule(row, chat_protected)
                    if r is not None:
                        results.append({"type": "task", "id": r["id"], "title": r["name"], "detail": r["next_run_at"] or ""})
            for r in con.execute("SELECT id,name,url FROM facebook_groups WHERE name LIKE ? OR tags LIKE ? LIMIT ?", (q, q, limit)).fetchall():
                results.append({"type": "facebook", "id": r["id"], "title": r["name"], "detail": r["url"]})
            protected, unlocked = self._owner_note_policy(con)
            if not protected:
                for r in con.execute(
                    "SELECT id,kind,content FROM memory_items WHERE enabled=1 AND kind<>'owner_note' "
                    "AND typeof(content)='text' AND content LIKE ? AND "
                    + self._MEMORY_SOURCE_VISIBLE + " LIMIT ?", (q, limit)
                ).fetchall():
                    results.append({"type": "memory", "id": r["id"], "title": r["kind"], "detail": r["content"][:240]})
            elif unlocked and len(results) < limit:
                # Decrypt only a bounded, visible set in memory; no plaintext SQL index.
                needle = term.casefold()
                rows = con.execute(
                    "SELECT * FROM memory_items WHERE enabled=1 AND kind<>'owner_note' AND "
                    + self._MEMORY_SOURCE_VISIBLE + " ORDER BY updated_at DESC,id DESC LIMIT 2000"
                )
                for row in rows:
                    content = self._read_other_memory(row, True)
                    if content is not None and needle in content.casefold():
                        results.append({"type": "memory", "id": row["id"], "title": row["kind"], "detail": content[:240]})
                        if len(results) >= limit:
                            break
        if len(results) < limit:
            needle = term.casefold()
            for r in self.list_memory_items(limit=max(20, limit), kind="owner_note"):
                if needle in r["content"].casefold():
                    results.append({"type": "memory", "id": r["id"], "title": r["kind"], "detail": r["content"][:240]})
        return results[:limit]

    # ---------------- Share history ----------------
    def was_shared_recently(self, group_id: int, post_url: str, days: int) -> bool:
        if int(days) <= 0:
            return False
        cutoff = (datetime.now() - timedelta(days=int(days))).strftime("%Y-%m-%d %H:%M:%S")
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT 1 FROM share_history WHERE group_id=? AND post_url=? AND created_at>=? AND status IN ('published','submitted','pending_approval') LIMIT 1",
                (int(group_id), post_url, cutoff),
            ).fetchone()
        return bool(row)

    def record_share(self, rule_id: int | None, group_id: int, post_url: str, status: str, detail: str = "") -> None:
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO share_history(rule_id,group_id,post_url,status,detail) VALUES(?,?,?,?,?)",
                (rule_id, int(group_id), post_url, status, (detail or "")[:4000]),
            )

    def submitted_share_count(self, since: datetime) -> int:
        """Count accepted submissions for the existing hourly/daily caps."""
        with self._lock, self._connect() as con:
            row = con.execute(
                "SELECT COUNT(*) FROM share_history WHERE created_at>=? "
                "AND status IN ('published','submitted','pending_approval')",
                (since.strftime("%Y-%m-%d %H:%M:%S"),),
            ).fetchone()
        return int(row[0])
