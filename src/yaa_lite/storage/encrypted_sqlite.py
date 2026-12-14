"""Authenticated whole-file encryption for the primary SQLite profile.

SQLite runs in memory for protected profiles. Each successful outer transaction
publishes an AES-GCM-encrypted serialized snapshot with an atomic same-directory
replace. No decrypted SQLite file or WAL is written to disk.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import sqlite3
import stat
import tempfile
import threading
import weakref
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..security.manager import SecurityError, SecurityManager

DATABASE_MAGIC = b"YAADB1"
DATABASE_AAD = b"yaa-primary-sqlite:v1"

_registry_lock = threading.RLock()
_stores: weakref.WeakValueDictionary[str, "EncryptedSQLiteStore"] = weakref.WeakValueDictionary()


def is_encrypted_database(path: Path) -> bool:
    path = Path(path)
    try:
        with path.open("rb") as source:
            return source.read(len(DATABASE_MAGIC)) == DATABASE_MAGIC
    except FileNotFoundError:
        return False


def encrypt_database_snapshot(key: bytes, snapshot: bytes, aad: bytes = DATABASE_AAD) -> bytes:
    if not isinstance(key, bytes) or len(key) != 32:
        raise SecurityError("Invalid database encryption key")
    if not isinstance(snapshot, bytes) or not snapshot.startswith(b"SQLite format 3\0"):
        raise SecurityError("Invalid SQLite snapshot")
    nonce = os.urandom(12)
    return DATABASE_MAGIC + nonce + AESGCM(key).encrypt(nonce, snapshot, aad)


def decrypt_database_file(key: bytes, blob: bytes, aad: bytes = DATABASE_AAD) -> bytes:
    if not isinstance(key, bytes) or len(key) != 32:
        raise SecurityError("Invalid database decryption key")
    if not isinstance(blob, bytes) or not blob.startswith(DATABASE_MAGIC) or len(blob) < len(DATABASE_MAGIC) + 12 + 16:
        raise SecurityError("Invalid encrypted database file")
    offset = len(DATABASE_MAGIC)
    nonce, ciphertext = blob[offset:offset + 12], blob[offset + 12:]
    try:
        snapshot = AESGCM(key).decrypt(nonce, ciphertext, aad)
    except Exception as exc:
        raise SecurityError("Could not decrypt the database") from exc
    if not snapshot.startswith(b"SQLite format 3\0"):
        raise SecurityError("Decrypted database has an invalid SQLite header")
    return snapshot


def open_database_snapshot(path: Path, key: bytes, aad: bytes = DATABASE_AAD) -> sqlite3.Connection:
    """Open an encrypted database snapshot in memory for backup/test inspection."""
    path = Path(path)
    snapshot = decrypt_database_file(key, path.read_bytes(), aad)
    connection = sqlite3.connect(":memory:")
    try:
        connection.deserialize(snapshot)
        connection.execute("PRAGMA temp_store=MEMORY")
        if connection.serialize()[18:20] == b"\x02\x02":
            connection.execute("VACUUM")
        check = connection.execute("PRAGMA quick_check(1)").fetchone()
        if check is None or check[0] != "ok":
            raise SecurityError("Encrypted database failed SQLite integrity check")
        return connection
    except Exception:
        connection.close()
        raise


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", prefix=".yaa-db-", suffix=".tmp", dir=path.parent, delete=False
        ) as target:
            temporary = Path(target.name)
            target.write(payload)
            target.flush()
            os.fsync(target.fileno())
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, path)
        try:
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            # Directory fsync is unavailable on some supported platforms.
            pass
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _acquire_file_lock(path: Path):
    lock_path = Path(path).with_name(Path(path).name + ".yaa-lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    if lock_path.is_symlink() or getattr(lock_path, "is_junction", lambda: False)():
        raise SecurityError("Unsafe database lock file")
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_CLOEXEC"):
        flags |= os.O_CLOEXEC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        descriptor = os.open(lock_path, flags, 0o600)
    except OSError as exc:
        raise SecurityError("Could not safely open the database lock file") from exc
    try:
        # Recheck after open on platforms without O_NOFOLLOW, and reject FIFOs,
        # devices or other special files before reading or writing any byte.
        if lock_path.is_symlink() or getattr(lock_path, "is_junction", lambda: False)():
            raise SecurityError("Unsafe database lock file")
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            raise SecurityError("Database lock path is not a regular file")
        handle = os.fdopen(descriptor, "r+b", buffering=0)
        descriptor = -1
    except Exception:
        if descriptor >= 0:
            os.close(descriptor)
        raise
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (OSError, BlockingIOError) as exc:
        handle.close()
        raise SecurityError("Another process is using this assistant database") from exc
    return handle


def _release_file_lock(handle):
    if handle is None:
        return
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    try:
        handle.close()
    except OSError:
        pass


class _ConnectionContext:
    def __init__(self, store: "EncryptedSQLiteStore"):
        self.store = store

    def __enter__(self):
        store = self.store
        store.lock.acquire()
        if store.poisoned:
            store.lock.release()
            raise SecurityError("The encrypted database is unavailable after a storage error")
        try:
            if store.connection is None:
                raise SecurityError("The encrypted database connection is closed")
            depth = getattr(store._local, "depth", 0)
            if depth == 0:
                store._local.failed = False
                store._local.changes = store.connection.total_changes
                store._local.schema = store.connection.execute("PRAGMA schema_version").fetchone()[0]
            store._local.depth = depth + 1
            return store.connection
        except Exception as error:
            # A failed entry must never strand the re-entrant lock. Mark the
            # store unusable because the transaction boundary is uncertain.
            store.poisoned = True
            store.lock.release()
            if isinstance(error, SecurityError):
                raise
            raise SecurityError("Could not safely begin an encrypted database operation") from error

    def __exit__(self, exc_type, exc, tb):
        store = self.store
        if exc_type is not None:
            store._local.failed = True
        depth = getattr(store._local, "depth", 1) - 1
        store._local.depth = depth
        try:
            if depth == 0:
                if getattr(store._local, "failed", False):
                    store.connection.rollback()
                else:
                    store.connection.commit()
                    schema = store.connection.execute("PRAGMA schema_version").fetchone()[0]
                    dirty = (store.connection.total_changes != store._local.changes
                             or schema != store._local.schema or store.needs_persist)
                    if dirty:
                        store.persist()
                store._local.failed = False
        except Exception as error:
            store.poisoned = True
            try:
                store.connection.rollback()
            except sqlite3.Error:
                pass
            raise SecurityError("Could not safely persist the encrypted database") from error
        finally:
            store.lock.release()
        return False


class EncryptedSQLiteStore:
    def __init__(self, path: Path, security: SecurityManager | None = None, *, key: bytes | None = None,
                 aad: bytes = DATABASE_AAD):
        candidate = Path(path).expanduser()
        if candidate.is_symlink():
            raise SecurityError("Refusing to open a symlink as an encrypted database")
        self.path = candidate.resolve()
        if (security is None) == (key is None):
            raise SecurityError("Supply exactly one encrypted database key source")
        if security is not None and not security.unlocked:
            raise SecurityError("Unlock the app before opening its encrypted database")
        if key is not None and (not isinstance(key, bytes) or len(key) != 32):
            raise SecurityError("Invalid encrypted database key")
        if not isinstance(aad, bytes) or not aad or len(aad) > 128:
            raise SecurityError("Invalid encrypted database domain")
        self.security = security
        self.restore_generation = 0
        self._raw_key = key
        self._aad = aad
        key_bytes = security.master_key() if security is not None else key
        self._key_fingerprint = hashlib.sha256(key_bytes).digest()
        self.lock = threading.RLock()
        self._local = threading.local()
        self.connection: sqlite3.Connection | None = None
        self.poisoned = False
        self.needs_persist = False
        self._references = 1
        self._process_lock = None
        self._acquire_process_lock()
        try:
            self.connection = sqlite3.connect(":memory:", timeout=5, check_same_thread=False)
            self.connection.row_factory = sqlite3.Row
            database_marker = security.database_encryption_status() if security is not None else None
            self._database_marker_ready = database_marker == DATABASE_MAGIC.decode("ascii")
            if self.path.exists():
                raw = self.path.read_bytes()
                if raw.startswith(DATABASE_MAGIC):
                    snapshot = decrypt_database_file(self._key_bytes(), raw, self._aad)
                    self.connection.deserialize(snapshot)
                    self._check_integrity()
                    if security is not None and not self._database_marker_ready:
                        security.mark_database_encrypted()
                        self._database_marker_ready = True
                else:
                    if database_marker is not None:
                        raise SecurityError(
                            "Protected database was replaced with plaintext; restore an encrypted backup"
                        )
                    self._load_legacy_sqlite()
                    self.needs_persist = True
            else:
                if database_marker is not None:
                    raise SecurityError(
                        "Protected database is missing; restore an encrypted backup instead of creating an empty profile"
                    )
                self.needs_persist = True
            self._configure_connection()
        except Exception:
            self._close_resources()
            raise

    def _acquire_process_lock(self):
        self._process_lock = _acquire_file_lock(self.path)

    def _load_legacy_sqlite(self):
        source = sqlite3.connect(str(self.path), timeout=5)
        try:
            source.backup(self.connection)
            self.connection.execute("PRAGMA temp_store=MEMORY")
            integrity = source.execute("PRAGMA quick_check(1)").fetchone()
            if integrity is None or integrity[0] != "ok":
                raise SecurityError("Legacy SQLite database failed integrity check")
            # sqlite3.Connection.backup preserves the source WAL header even
            # for an in-memory target. VACUUM normalizes the serialized image.
            if self.connection.serialize()[18:20] == b"\x02\x02":
                self.connection.execute("VACUUM")
            # A busy reader must not be silently discarded during conversion.
            checkpoint = source.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if checkpoint:
                busy, log_frames, checkpointed_frames = (int(value) for value in checkpoint)
                if busy or (log_frames >= 0 and checkpointed_frames >= 0
                            and checkpointed_frames < log_frames):
                    raise SecurityError("Close other database readers before enabling database encryption")
        finally:
            source.close()
        # A TRUNCATE checkpoint can report success when a reader has no
        # outstanding WAL frames. The reader still holds the WAL-index shared
        # memory file open, however, so replacing the database at this point
        # would invalidate its snapshot (and Windows refuses to unlink -shm).
        # The last SQLite connection removes -shm on close; its presence here
        # therefore means another connection still owns the legacy database.
        sidecars = {
            suffix: self.path.with_name(self.path.name + suffix)
            for suffix in ("-wal", "-shm", "-journal")
        }
        for sidecar in sidecars.values():
            if sidecar.is_symlink():
                raise SecurityError("Legacy database sidecar is unsafe; close the app and retry migration")
        wal_path = sidecars["-wal"]
        shm_path = sidecars["-shm"]
        if shm_path.exists():
            raise SecurityError("Close other database readers before enabling database encryption")
        if wal_path.exists() and wal_path.stat().st_size:
            raise SecurityError("Close other database readers before enabling database encryption")
        for sidecar in sidecars.values():
            if sidecar.exists():
                try:
                    sidecar.unlink()
                except OSError as exc:
                    raise SecurityError(
                        "Close other database readers or connections before enabling encryption"
                    ) from exc

    def _configure_connection(self):
        assert self.connection is not None
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=MEMORY")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA secure_delete=ON")
        self.connection.execute("PRAGMA temp_store=MEMORY")

    def _check_integrity(self):
        assert self.connection is not None
        self.connection.execute("PRAGMA temp_store=MEMORY")
        if self.connection.serialize()[18:20] == b"\x02\x02":
            self.connection.execute("VACUUM")
        row = self.connection.execute("PRAGMA quick_check(1)").fetchone()
        if row is None or row[0] != "ok":
            raise SecurityError("Encrypted database failed SQLite integrity check")

    def _key_bytes(self) -> bytes:
        if self.security is not None:
            return self.security.master_key()
        assert self._raw_key is not None
        return self._raw_key

    def matches(self, security: SecurityManager) -> bool:
        if self._aad != DATABASE_AAD or not security.unlocked:
            return False
        try:
            fingerprint = hashlib.sha256(security.master_key()).digest()
        except SecurityError:
            return False
        return hmac.compare_digest(self._key_fingerprint, fingerprint)

    def matches_key(self, key: bytes, aad: bytes) -> bool:
        return (self._aad == aad and isinstance(key, bytes) and len(key) == 32
                and hmac.compare_digest(self._key_fingerprint, hashlib.sha256(key).digest()))

    def retain(self):
        with self.lock:
            if self.poisoned or self.connection is None or self._process_lock is None:
                raise SecurityError("The encrypted database is unavailable")
            self._references += 1

    def release(self):
        # Keep the registry -> store lock order used by get_encrypted_store.
        # The inverse order can deadlock when one thread reopens a shared
        # store while another releases the final ChatDB reference.
        with _registry_lock:
            with self.lock:
                if self._references > 0:
                    self._references -= 1
                if self._references == 0:
                    self._close_resources()
                    if _stores.get(str(self.path)) is self:
                        _stores.pop(str(self.path), None)

    def context(self):
        return _ConnectionContext(self)

    def persist(self):
        if self.poisoned or self.connection is None:
            raise SecurityError("The encrypted database is unavailable")
        encrypted = encrypt_database_snapshot(self._key_bytes(), self.connection.serialize(), self._aad)
        _atomic_write(self.path, encrypted)
        if self.security is not None and not self._database_marker_ready:
            # The authenticated external marker is written only after the
            # encrypted snapshot has been atomically published. If marker
            # persistence fails, the encrypted file still fails closed by magic.
            self.security.mark_database_encrypted()
            self._database_marker_ready = True
        self.needs_persist = False

    def replace_snapshot(self, key: bytes, snapshot: bytes):
        with self.lock:
            if not self.matches_key(key, self._aad):
                raise SecurityError("Restore key does not match the open database")
            if getattr(self._local, "depth", 0):
                raise SecurityError("Cannot restore while a database transaction is active")
            candidate = sqlite3.connect(":memory:")
            try:
                candidate.deserialize(snapshot)
                if candidate.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
                    raise SecurityError("Restored SQLite snapshot failed integrity check")
                self.connection.deserialize(snapshot)
                self.restore_generation += 1
                self._configure_connection()
                self.persist()
            except Exception:
                self.poisoned = True
                raise
            finally:
                candidate.close()

    def _close_resources(self):
        if self.connection is not None:
            try:
                self.connection.close()
            except sqlite3.Error:
                pass
            self.connection = None
        if self._process_lock is not None:
            _release_file_lock(self._process_lock)
            self._process_lock = None

    def __del__(self):
        try:
            self._close_resources()
        except Exception:
            pass


def get_encrypted_store(path: Path, security: SecurityManager) -> EncryptedSQLiteStore:
    candidate = Path(path).expanduser()
    if candidate.is_symlink():
        raise SecurityError("Refusing to open a symlink as an encrypted database")
    path = candidate.resolve()
    registry_key = str(path)
    with _registry_lock:
        existing = _stores.get(registry_key)
        if existing is not None:
            if not existing.matches(security):
                raise SecurityError("Database security key does not match or is locked")
            existing.retain()
            return existing
        store = EncryptedSQLiteStore(path, security)
        _stores[registry_key] = store
        return store


def get_encrypted_store_with_key(path: Path, key: bytes, *, aad: bytes) -> EncryptedSQLiteStore:
    candidate = Path(path).expanduser()
    if candidate.is_symlink():
        raise SecurityError("Refusing to open a symlink as an encrypted database")
    path = candidate.resolve()
    registry_key = str(path)
    with _registry_lock:
        existing = _stores.get(registry_key)
        if existing is not None:
            if not existing.matches_key(key, aad):
                raise SecurityError("Database key or encryption domain does not match")
            existing.retain()
            return existing
        store = EncryptedSQLiteStore(path, key=key, aad=aad)
        _stores[registry_key] = store
        return store


def release_encrypted_store(store: EncryptedSQLiteStore | None) -> None:
    if store is not None:
        store.release()


def validate_database_snapshot_target(path: Path, key: bytes, aad: bytes = DATABASE_AAD) -> None:
    """Fail before a multi-file restore writes anything if the DB target is busy or mismatched."""
    candidate = Path(path).expanduser()
    if candidate.is_symlink():
        raise SecurityError("Refusing to replace a symlink database")
    path = candidate.resolve()
    with _registry_lock:
        store = _stores.get(str(path))
        if store is not None:
            store.retain()
    if store is not None:
        try:
            with store.lock:
                if not store.matches_key(key, aad):
                    raise SecurityError("Restore key or encryption domain does not match the open database")
                if getattr(store._local, "depth", 0):
                    raise SecurityError("Cannot restore while a database transaction is active")
            return
        finally:
            release_encrypted_store(store)
    lock = _acquire_file_lock(path)
    _release_file_lock(lock)


def replace_database_snapshot(path: Path, key: bytes, snapshot: bytes, aad: bytes = DATABASE_AAD) -> None:
    candidate = Path(path).expanduser()
    if candidate.is_symlink():
        raise SecurityError("Refusing to replace a symlink database")
    path = candidate.resolve()
    with _registry_lock:
        store = _stores.get(str(path))
        if store is not None:
            store.retain()
    if store is not None:
        try:
            if not store.matches_key(key, aad):
                raise SecurityError("Restore key or encryption domain does not match the open database")
            store.replace_snapshot(key, snapshot)
        finally:
            release_encrypted_store(store)
    else:
        lock = _acquire_file_lock(path)
        try:
            encrypted = encrypt_database_snapshot(key, snapshot, aad)
            _atomic_write(path, encrypted)
        finally:
            _release_file_lock(lock)
