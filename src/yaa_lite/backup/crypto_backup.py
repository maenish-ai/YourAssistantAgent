from __future__ import annotations

import base64
import io
import json
import os
import shutil
import sqlite3
import struct
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path, PureWindowsPath

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..config import config_dir, data_dir
from ..security.manager import SecurityError, SecurityManager
from ..storage.encrypted_sqlite import (
    decrypt_database_file, is_encrypted_database, replace_database_snapshot,
    validate_database_snapshot_target,
)

MAGIC = b"YAA3"
LEGACY_MAGIC = b"YAA2"


def generate_recovery_key() -> str:
    """Legacy helper kept for older callers/tests."""
    return base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")


def _remove_file_permissions(database, tables):
    """A portable profile cannot authorize future access to files on this host."""
    before = database.total_changes
    if {'local_reminders', 'local_schedule_reports'} <= tables:
        database.execute("""UPDATE local_reminders SET paused=1,pending=NULL
            WHERE (paused<>1 OR pending IS NOT NULL) AND id IN
            (SELECT reminder_id FROM local_schedule_reports WHERE mode IN ('file','search'))""")
    if 'local_file_watches' in tables:
        database.execute('DELETE FROM local_file_watches')
    if 'local_searches' in tables:
        database.execute('DELETE FROM local_searches')
    return database.total_changes != before


def _assistant_database_snapshot(path: Path, key: bytes | None = None) -> bytes:
    """Capture a fresh SQLite snapshot and exclude legacy memory without a public source."""
    with closing(sqlite3.connect(":memory:")) as snapshot:
        if is_encrypted_database(path):
            if key is None:
                raise ValueError("Unlock the profile before backing up its encrypted database")
            plaintext = decrypt_database_file(key, path.read_bytes())
            with closing(sqlite3.connect(":memory:")) as source:
                source.deserialize(plaintext)
                source.backup(snapshot)
        else:
            uri = path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as source:
                source.backup(snapshot)
        with snapshot:
            tables = set(row[0] for row in snapshot.execute("SELECT name FROM sqlite_master WHERE type='table'"))
            _remove_file_permissions(snapshot, tables)
            if {"memory_items", "sessions"} <= tables:
                memory_columns = {row[1] for row in snapshot.execute("PRAGMA table_info(memory_items)")}
                session_columns = {row[1] for row in snapshot.execute("PRAGMA table_info(sessions)")}
                if "source_session_id" in memory_columns and {"id", "is_private"} <= session_columns:
                    snapshot.execute(
                        "DELETE FROM memory_items WHERE source_session_id IS NOT NULL AND NOT EXISTS "
                        "(SELECT 1 FROM sessions WHERE sessions.id=memory_items.source_session_id "
                        "AND sessions.is_private=0)"
                    )
        snapshot.execute("PRAGMA temp_store=MEMORY")
        snapshot.execute("VACUUM")
        _verify_owner_note_database_key(snapshot, key)
        return snapshot.serialize()


def _verify_owner_note_database_key(database: sqlite3.Connection, key: bytes | None) -> None:
    has_marker = database.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='owner_note_security'"
    ).fetchone()
    if not has_marker:
        return
    marker = database.execute("SELECT key_check FROM owner_note_security WHERE id=1").fetchone()
    if marker is None:
        return
    if key is not None:
        try:
            check = SecurityManager.decrypt_with_key(key, marker[0], SecurityManager.OWNER_NOTE_KEY_AAD)
            if check == SecurityManager.OWNER_NOTE_KEY_CHECK:
                return
        except SecurityError:
            pass
    raise ValueError("Backup key does not match protected owner notes")


def _prepare_database_restore(snapshot: bytes, key: bytes) -> tuple[bool, bytes]:
    original = snapshot
    # Legacy backups copied a standalone database image with a WAL header.
    # The archived image has no WAL to recover, so read those pages in rollback mode.
    if snapshot.startswith(b"SQLite format 3\0") and snapshot[18:20] == b"\x02\x02":
        snapshot = snapshot[:18] + b"\x01\x01" + snapshot[20:]
    try:
        with closing(sqlite3.connect(":memory:")) as database:
            database.deserialize(snapshot)
            if database.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
                raise ValueError("Damaged SQLite database in backup")
            _verify_owner_note_database_key(database, key)
            has_key_marker = database.execute(
                "SELECT 1 FROM owner_note_security WHERE id=1"
            ).fetchone() if database.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='owner_note_security'"
            ).fetchone() else None
            tables = {row[0] for row in database.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            database.execute("PRAGMA temp_store=MEMORY")
            with database:
                changed = _remove_file_permissions(database, tables)
            if changed:
                database.execute("VACUUM")
                return bool(has_key_marker), database.serialize()
            return bool(has_key_marker), original
    except sqlite3.Error as exc:
        raise ValueError("Damaged SQLite database in backup") from exc


def _database_staging_file(name: str) -> bool:
    # encrypted_sqlite._atomic_write stages unsanitized snapshots beside the
    # live database. The backup key can also decrypt these transient copies.
    name = name.casefold()
    return name.startswith(".yaa-db-") and name.endswith(".tmp")


def _zip_payload(include_attachments: bool = True, include_facebook_credentials: bool = False, *, key: bytes | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
        manifest = {
            "format": 3,
            "created_at": datetime.now().isoformat(timespec="seconds"),
            "include_attachments": bool(include_attachments),
        }
        z.writestr("backup_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        data, config = data_dir(), config_dir()
        shared_root = data.resolve() == config.resolve()
        for base, arc in [(data, "data"), (config, "config")]:
            contains_data = arc == "data" or shared_root
            if not base.exists():
                continue
            for p in base.rglob("*"):
                if p.parent == base and _database_staging_file(p.name):
                    continue
                if (not p.is_file() or p.name.endswith(("-wal", "-shm", "-journal"))
                        or p.name.endswith(".yaa-lock")):
                    continue
                rel = p.relative_to(base)
                if contains_data and rel.parts and rel.parts[0] == "backups":
                    continue
                if contains_data and rel.parts[:2] in {("mobile", "inbox"), ("mobile", "relay")}:
                    # Partial uploads and replay-cache records are transient,
                    # not user documents to include in backup/sync payloads.
                    continue
                if not include_facebook_credentials and contains_data and rel.parts and rel.parts[0] == "facebook_profile":
                    continue
                if not include_attachments and "attachments" in rel.parts:
                    continue
                if p.name == "unlock-session.json":
                    continue
                if rel == Path("assistant.sqlite3"):
                    if arc == "data":
                        z.writestr("data/assistant.sqlite3", _assistant_database_snapshot(p, key))
                    # Windows profiles can share both roots. A second raw copy
                    # would defeat the consistent, sanitized data snapshot.
                    continue
                z.write(p, Path(arc) / rel)
    return buf.getvalue()


def _write_container(destination: Path, key: bytes, plain: bytes, envelope: dict | None = None) -> Path:
    if len(key) != 32:
        raise ValueError("Backup key must be 32 bytes")
    destination.parent.mkdir(parents=True, exist_ok=True)
    header = json.dumps({"format": 3, "key_envelope": envelope or {}}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    nonce = os.urandom(12)
    encrypted = AESGCM(key).encrypt(nonce, plain, MAGIC + header)
    # Publish only after the complete authenticated ciphertext reaches disk.
    # A failed backup must not truncate an earlier usable backup. The staging
    # file is encrypted, lives on the same filesystem, and is always cleaned up.
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix=".yaa-backup-", suffix=".tmp",
            dir=destination.parent, delete=False
        ) as target:
            temp_path = Path(target.name)
            target.write(MAGIC + struct.pack(">I", len(header)) + header + nonce + encrypted)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp_path, destination)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
    return destination


def _read_container(source: Path) -> tuple[dict, bytes, bytes]:
    blob = source.read_bytes()
    if blob.startswith(MAGIC):
        if len(blob) < 4 + 4 + 12 + 16:
            raise ValueError("Damaged Your Assistant Agent backup")
        hlen = struct.unpack(">I", blob[4:8])[0]
        if hlen <= 0 or hlen > 1_000_000 or len(blob) < 8 + hlen + 12 + 16:
            raise ValueError("Invalid backup header")
        header_raw = blob[8:8 + hlen]
        header = json.loads(header_raw.decode("utf-8"))
        nonce = blob[8 + hlen:20 + hlen]
        encrypted = blob[20 + hlen:]
        return header, nonce, encrypted
    if blob.startswith(LEGACY_MAGIC) and len(blob) >= 17:
        return {"format": 2, "key_envelope": {}}, blob[4:16], blob[16:]
    raise ValueError("Not a valid Your Assistant Agent backup")


def backup_header(source: Path) -> dict:
    header, _, _ = _read_container(source)
    return header


def create_backup_with_key(destination: Path, key: bytes, include_attachments: bool = True, envelope: dict | None = None, include_facebook_credentials: bool = False) -> Path:
    return _write_container(destination, key, _zip_payload(include_attachments=include_attachments, include_facebook_credentials=include_facebook_credentials, key=key), envelope=envelope)


def create_backup_with_security(destination: Path, security: SecurityManager, include_attachments: bool = True, include_facebook_credentials: bool = False) -> Path:
    return create_backup_with_key(destination, security.master_key(), include_attachments, security.portable_key_envelope(), include_facebook_credentials=include_facebook_credentials)


def _decrypt_plain(source: Path, key: bytes) -> bytes:
    header, nonce, encrypted = _read_container(source)
    if int(header.get("format") or 0) >= 3:
        header_raw = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        aad = MAGIC + header_raw
    else:
        aad = LEGACY_MAGIC
    return AESGCM(key).decrypt(nonce, encrypted, aad)


def _same_archive_content(archive: zipfile.ZipFile, first: zipfile.ZipInfo, second: zipfile.ZipInfo) -> bool:
    if first.file_size != second.file_size or first.CRC != second.CRC:
        return False
    with archive.open(first) as left, archive.open(second) as right:
        while True:
            block = left.read(64 * 1024)
            if block != right.read(64 * 1024):
                return False
            if not block:
                return True


def _restore_plain(plain: bytes, key: bytes) -> None:
    roots = {"data": data_dir().resolve(), "config": config_dir().resolve()}
    with zipfile.ZipFile(io.BytesIO(plain)) as archive:
        files = {"data": [], "config": []}
        seen = {}
        canonical_database = "data/assistant.sqlite3"
        has_canonical_database = canonical_database in archive.namelist()
        live_database = roots["data"] / "assistant.sqlite3"
        database_entries = []
        for entry in archive.infolist():
            parts = entry.filename.removesuffix("/").split("/")
            if ("\\" in entry.filename or "\x00" in entry.orig_filename
                    or any(part in {"", ".", ".."} for part in parts)
                    or (os.name == "nt" and any(
                        part.endswith((" ", ".")) or PureWindowsPath(part).is_reserved()
                        or any(char in '<>:"|?*' or ord(char) < 32 for char in part)
                        for part in parts))):
                raise ValueError("Unsafe path in backup")
            root = roots.get(parts[0])
            if root is None or entry.is_dir():
                continue
            if len(parts) == 2 and _database_staging_file(parts[1]):
                # Older archives may carry interrupted database writes.
                continue
            destination = root.joinpath(*parts[1:]).resolve()
            if root not in destination.parents:
                raise ValueError("Unsafe path in backup")
            if has_canonical_database and entry.filename == "config/assistant.sqlite3":
                # A legacy alias can carry an old raw copy under config.
                continue
            if destination in {live_database.with_name(live_database.name + suffix)
                               for suffix in ("-wal", "-shm", "-journal")}:
                raise ValueError("SQLite sidecar files are not supported in restore")
            if destination == live_database:
                database_entries.append(entry)
            destination_key = os.path.normcase(str(destination))
            previous = seen.get(destination_key)
            if previous is not None:
                previous_entry, previous_root = previous
                if previous_root == parts[0] or not _same_archive_content(archive, previous_entry, entry):
                    raise ValueError("Duplicate path in backup")
                continue
            seen[destination_key] = (entry, parts[0])
            files[parts[0]].append((entry, destination))

        for entries in files.values():
            for _, destination in entries:
                if any(os.path.normcase(str(parent)) in seen for parent in destination.parents):
                    raise ValueError("Conflicting paths in backup")

        # Validate before replacing any live file, then stream the authenticated
        # archive directly to its destination. No extracted archive persists in
        # a system temporary directory during or after restore.
        bad_entry = archive.testzip()
        if bad_entry is not None:
            raise ValueError("Damaged file in backup")
        database_snapshot = None
        database_has_security_config = any(
            name in archive.namelist() for name in ("data/security.json", "config/security.json")
        )
        database_requires_encryption = database_has_security_config or is_encrypted_database(live_database)
        if database_entries:
            for suffix in ("-wal", "-shm", "-journal"):
                sidecar = live_database.with_name(live_database.name + suffix)
                if sidecar.exists() or sidecar.is_symlink():
                    raise ValueError("Close database connections before restoring SQLite backup")
            if len(database_entries) != 1:
                raise ValueError("Backup contains conflicting SQLite database entries")
            database_snapshot = archive.read(database_entries[0])
            protected_marker, database_snapshot = _prepare_database_restore(database_snapshot, key)
            if protected_marker and not database_has_security_config:
                raise ValueError("Protected database backup is missing its security metadata")
            database_requires_encryption = protected_marker or database_requires_encryption
            if is_encrypted_database(live_database) and not (protected_marker or database_has_security_config):
                raise ValueError("Refusing to downgrade an encrypted profile with an unprotected backup")
            if database_requires_encryption:
                validate_database_snapshot_target(live_database, key)
        for entries in files.values():
            for entry, destination in entries:
                if destination == live_database:
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(entry) as source, destination.open("wb") as target:
                    shutil.copyfileobj(source, target)
        if database_snapshot is not None:
            if database_requires_encryption:
                replace_database_snapshot(live_database, key, database_snapshot)
            else:
                live_database.parent.mkdir(parents=True, exist_ok=True)
                with live_database.open("wb") as target:
                    target.write(database_snapshot)


def restore_backup_with_key(source: Path, key: bytes) -> None:
    _restore_plain(_decrypt_plain(source, key), key)


def restore_backup_with_secret(source: Path, secret: str, use_recovery: bool = False) -> None:
    header, _, _ = _read_container(source)
    envelope = header.get("key_envelope") if isinstance(header, dict) else {}
    if not isinstance(envelope, dict) or not envelope:
        raise ValueError("This backup does not contain portable recovery metadata")
    key = SecurityManager.master_from_portable_envelope(envelope, secret, use_recovery=use_recovery)
    _restore_plain(_decrypt_plain(source, key), key)


# Backward-compatible helpers for callers passing a raw 32-byte base64 key.
def _legacy_key_bytes(key: str) -> bytes:
    raw = base64.urlsafe_b64decode(key.encode("ascii"))
    if len(raw) != 32:
        raise ValueError("Recovery key must decode to 32 bytes")
    return raw


def create_backup(destination: Path, recovery_key: str) -> Path:
    return create_backup_with_key(destination, _legacy_key_bytes(recovery_key))


def restore_backup(source: Path, recovery_key: str) -> None:
    restore_backup_with_key(source, _legacy_key_bytes(recovery_key))
