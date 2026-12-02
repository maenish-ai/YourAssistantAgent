import pytest

from yaa_lite.security.manager import SecurityError, SecurityManager
from yaa_lite.storage.db import ChatDB
from yaa_lite.storage import encrypted_sqlite


def test_plaintext_connections_release_file_handles_after_each_operation(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    db = ChatDB(path)
    db.create_session("hammer", "legacy title")

    # The ChatDB object itself does not own a live plaintext SQLite handle.
    # This matters on Windows, where an unclosed connection prevents atomic
    # replacement during the encryption migration.
    moved = tmp_path / "assistant-legacy.sqlite3"
    path.replace(moved)
    assert moved.exists()
    db.close()


def test_primary_profile_database_is_encrypted_at_rest_and_key_gated(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    db = ChatDB(path, memory_security=security)
    session = db.create_session("hammer", "private database title")
    db.add_message("user", "private database transcript", "hammer", session)

    stored = path.read_bytes()
    assert stored.startswith(encrypted_sqlite.DATABASE_MAGIC)
    assert b"private database title" not in stored
    assert b"private database transcript" not in stored
    assert not path.with_name(path.name + "-wal").exists()
    assert not path.with_name(path.name + "-shm").exists()

    with pytest.raises(SecurityError):
        ChatDB(path)
    wrong = SecurityManager(tmp_path / "wrong-security")
    wrong.setup("different database passphrase")
    with pytest.raises(SecurityError):
        ChatDB(path, memory_security=wrong)

    reopened = ChatDB(path, memory_security=security)
    assert reopened.get_session(session)["title"] == "private database title"
    assert reopened.recent_messages("hammer", session_id=session) == [
        {"role": "user", "content": "private database transcript"}
    ]


def test_database_authentication_failure_does_not_create_a_plaintext_fallback(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    ChatDB(path, memory_security=security).create_session("hammer", "secret")
    corrupted = bytearray(path.read_bytes())
    corrupted[-1] ^= 0x40
    path.write_bytes(corrupted)
    with pytest.raises(SecurityError):
        ChatDB(path, memory_security=security)
    assert path.read_bytes() == bytes(corrupted)


def test_failed_encrypted_database_publication_preserves_last_valid_snapshot(tmp_path, monkeypatch):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    db = ChatDB(path, memory_security=security)
    db.create_session("hammer", "last valid snapshot")
    original = path.read_bytes()

    def fail_replace(source, target):
        assert source.read_bytes().startswith(encrypted_sqlite.DATABASE_MAGIC)
        raise OSError("simulated disk publication failure")

    monkeypatch.setattr(encrypted_sqlite.os, "replace", fail_replace)
    with pytest.raises(SecurityError, match="persist the encrypted database"):
        db.create_session("hammer", "unpublished snapshot")
    assert path.read_bytes() == original
    with pytest.raises(SecurityError):
        db.list_sessions()
    db.close()


def test_encrypted_database_process_lock_rejects_a_second_process_owner(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    lock = encrypted_sqlite._acquire_file_lock(path)
    try:
        with pytest.raises(SecurityError, match="Another process"):
            ChatDB(path, memory_security=security)
    finally:
        encrypted_sqlite._release_file_lock(lock)
    db = ChatDB(path, memory_security=security)
    assert db.list_sessions() == []


def test_domain_scoped_encrypted_store_binds_auxiliary_database_key_and_aad(tmp_path):
    from yaa_lite.storage.encrypted_sqlite import get_encrypted_store_with_key, release_encrypted_store

    path = tmp_path / 'receipts.sqlite3'
    key = b'R' * 32
    aad = b'yaa-test-receipts-domain:v1'
    store = get_encrypted_store_with_key(path, key, aad=aad)
    with store.context() as db:
        db.execute('CREATE TABLE receipts(value TEXT)')
        db.execute('INSERT INTO receipts VALUES(?)', ('private receipt value',))
    stored = path.read_bytes()
    assert stored.startswith(encrypted_sqlite.DATABASE_MAGIC)
    assert b'private receipt value' not in stored
    reopened = get_encrypted_store_with_key(path, key, aad=aad)
    with reopened.context() as db:
        assert db.execute('SELECT value FROM receipts').fetchone()[0] == 'private receipt value'
    with pytest.raises(SecurityError):
        get_encrypted_store_with_key(path, b'W' * 32, aad=aad)
    with pytest.raises(SecurityError):
        get_encrypted_store_with_key(path, key, aad=b'yaa-other-domain:v1')
    release_encrypted_store(reopened)
    release_encrypted_store(store)


def test_primary_database_symlink_is_rejected_before_open(tmp_path):
    target = tmp_path / 'target.sqlite3'
    target.write_bytes(b'not a database')
    link = tmp_path / 'assistant.sqlite3'
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip('Symlinks are unavailable on this platform')
    security = SecurityManager(tmp_path / 'security')
    security.setup('synthetic database passphrase')
    with pytest.raises(SecurityError, match='symlink'):
        ChatDB(link, memory_security=security)
    assert target.read_bytes() == b'not a database'


def test_failed_connection_context_entry_releases_lock_and_poisons_store(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    db = ChatDB(path, memory_security=security)
    store = db._encrypted_store
    store.connection.close()

    with pytest.raises(SecurityError, match="begin an encrypted database operation"):
        with db._connect():
            pass

    assert store.poisoned
    assert store.lock.acquire(timeout=0.2)
    store.lock.release()
    db.close()


def test_store_registry_and_reference_release_use_one_lock_order(tmp_path, monkeypatch):
    import threading

    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    db = ChatDB(path, memory_security=security)
    store = db._encrypted_store

    class ObservedRLock:
        def __init__(self):
            self.inner = threading.RLock()
            self.release_attempted = threading.Event()

        def acquire(self, blocking=True, timeout=-1):
            if threading.current_thread().name == "database-final-release":
                self.release_attempted.set()
            if timeout == -1:
                return self.inner.acquire(blocking)
            return self.inner.acquire(blocking, timeout)

        def release(self):
            self.inner.release()

        def __enter__(self):
            self.acquire()
            return self

        def __exit__(self, *_args):
            self.release()

    registry_lock = ObservedRLock()
    monkeypatch.setattr(encrypted_sqlite, "_registry_lock", registry_lock)
    registry_lock.acquire()
    worker = threading.Thread(target=db.close, name="database-final-release")
    worker.start()
    try:
        assert registry_lock.release_attempted.wait(1)
        # If final release held store.lock while waiting for the registry, this
        # bounded acquisition fails and exposes the old lock-order inversion.
        assert store.lock.acquire(timeout=0.2)
        store.lock.release()
    finally:
        registry_lock.release()
        worker.join(timeout=2)
    assert not worker.is_alive()
    assert store.connection is None


def test_restore_holds_a_store_reference_while_database_owner_closes(tmp_path, monkeypatch):
    import sqlite3
    import threading

    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    db = ChatDB(path, memory_security=security)
    db.create_session("hammer", "before restore")
    store = db._encrypted_store

    candidate = sqlite3.connect(":memory:")
    candidate.execute("CREATE TABLE restored(value TEXT)")
    candidate.execute("INSERT INTO restored VALUES('after restore')")
    snapshot = candidate.serialize()
    candidate.close()

    entered = threading.Event()
    resume = threading.Event()
    original = store.replace_snapshot

    def delayed_replace(key, data):
        entered.set()
        assert resume.wait(2)
        return original(key, data)

    monkeypatch.setattr(store, "replace_snapshot", delayed_replace)
    errors = []

    def restore():
        try:
            encrypted_sqlite.replace_database_snapshot(path, security.master_key(), snapshot)
        except Exception as exc:  # surfaced in the main test thread
            errors.append(exc)

    worker = threading.Thread(target=restore, name="database-restore")
    worker.start()
    assert entered.wait(1)
    db.close()
    # The restore operation's temporary reference must keep the shared store
    # alive after the UI/database owner closes its own reference.
    assert store.connection is not None
    resume.set()
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert errors == []
    assert store.connection is None

    reopened = ChatDB(path, memory_security=security)
    with reopened._connect() as con:
        assert con.execute("SELECT value FROM restored").fetchone()[0] == "after restore"
    reopened.close()


def test_database_lock_symlink_is_rejected_without_touching_target(tmp_path):
    target = tmp_path / "unrelated.txt"
    target.write_bytes(b"do not modify")
    database = tmp_path / "assistant.sqlite3"
    lock_path = database.with_name(database.name + ".yaa-lock")
    try:
        lock_path.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable on this platform")

    with pytest.raises(SecurityError, match="Unsafe database lock file"):
        encrypted_sqlite._acquire_file_lock(database)
    assert target.read_bytes() == b"do not modify"


def test_protected_database_rejects_valid_plaintext_downgrade(tmp_path):
    import sqlite3

    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    db = ChatDB(path, memory_security=security)
    db.create_session("hammer", "must not be silently replaced")
    db.close()
    assert security.database_encryption_status() == "YAADB1"

    # A valid SQLite file is not an acceptable fallback after the profile has
    # committed to encrypted-at-rest storage.
    replacement = tmp_path / "replacement.sqlite3"
    raw = sqlite3.connect(replacement)
    raw.execute("CREATE TABLE sessions(id INTEGER PRIMARY KEY, title TEXT)")
    raw.execute("INSERT INTO sessions(title) VALUES('plaintext rollback')")
    raw.commit()
    raw.close()
    original_encrypted = path.read_bytes()
    path.write_bytes(replacement.read_bytes())
    plaintext = path.read_bytes()

    with pytest.raises(SecurityError, match="replaced with plaintext"):
        ChatDB(path, memory_security=security)
    assert path.read_bytes() == plaintext
    assert path.read_bytes() != original_encrypted


def test_protected_database_refuses_silent_empty_recreation_when_missing(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    ChatDB(path, memory_security=security).create_session("hammer", "existing data")
    path.unlink()

    with pytest.raises(SecurityError, match="database is missing"):
        ChatDB(path, memory_security=security)
    assert not path.exists()


def test_encrypted_database_reauthenticates_missing_legacy_marker_on_open(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    ChatDB(path, memory_security=security).create_session("hammer", "protected")
    state = security._load()
    state.pop("database_encryption")
    state.pop("database_encryption_check")
    security._save(state)

    reopened = ChatDB(path, memory_security=security)
    assert reopened.get_session(1)["title"] == "protected"
    assert security.database_encryption_status() == "YAADB1"


def test_database_encryption_marker_is_authenticated_by_profile_key(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    ChatDB(path, memory_security=security).create_session("hammer", "protected")
    state = security._load()
    state["database_encryption_check"] = "0" * 64
    security._save(state)

    with pytest.raises(SecurityError, match="does not match this profile key"):
        ChatDB(path, memory_security=security)
    assert path.read_bytes().startswith(encrypted_sqlite.DATABASE_MAGIC)


def test_legacy_plaintext_database_migrates_then_commits_external_marker(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    legacy = ChatDB(path)
    session_id = legacy.create_session("hammer", "legacy profile title")
    legacy.add_message("user", "legacy message", "hammer", session_id)
    legacy.close()

    security = SecurityManager(tmp_path / "security")
    security.setup("synthetic database passphrase")
    protected = ChatDB(path, memory_security=security)
    assert path.read_bytes().startswith(encrypted_sqlite.DATABASE_MAGIC)
    assert security.database_encryption_status() == "YAADB1"
    assert protected.get_session(session_id)["title"] == "legacy profile title"
    assert protected.recent_messages("hammer", session_id=session_id)[0]["content"] == "legacy message"


def test_database_encryption_marker_survives_password_rotation(tmp_path):
    path = tmp_path / "assistant.sqlite3"
    security = SecurityManager(tmp_path / "security")
    recovery = security.setup("first password")
    db = ChatDB(path, memory_security=security)
    db.create_session("hammer", "protected profile")
    db.close()

    security.change_password("second password", "every_launch", recovery_key=recovery)
    assert security.database_encryption_status() == "YAADB1"
    reopened = ChatDB(path, memory_security=security)
    assert reopened.get_session(1)["title"] == "protected profile"
