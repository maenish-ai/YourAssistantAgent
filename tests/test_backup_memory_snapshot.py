import io
import sqlite3
import zipfile
from contextlib import closing

from yaa_lite.backup import crypto_backup
from yaa_lite.storage.db import ChatDB


def test_encrypted_backup_snapshots_wal_and_excludes_invalid_memory(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    config = tmp_path / "config"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: config)
    database = data / "assistant.sqlite3"
    db = ChatDB(database)
    public = db.create_session("hammer")
    private = db.create_session("hammer")
    db.update_session(private, is_private=True)
    with closing(sqlite3.connect(database)) as live:
        live.execute("PRAGMA wal_autocheckpoint=0")
        live.execute(
            "INSERT INTO memory_items(kind,content,source_session_id) VALUES('owner_note',?,?)",
            ("deleted from wal example", public),
        )
        live.commit()
        live.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        live.execute("DELETE FROM memory_items")
        live.executemany(
            "INSERT INTO memory_items(kind,content,source_session_id) VALUES('owner_note',?,?)",
            [("current public example", public), ("legacy private example", private),
             ("legacy orphan example", private + 1), ("standing unsourced example", None)],
        )
        live.commit()
        assert b"deleted from wal example" in database.read_bytes()

        backup = crypto_backup.create_backup_with_key(tmp_path / "snapshot.yaa-backup", b"K" * 32)
        with zipfile.ZipFile(io.BytesIO(crypto_backup._decrypt_plain(backup, b"K" * 32))) as archive:
            assert not any(name.endswith(("-wal", "-shm")) for name in archive.namelist())
            contents = archive.read("data/assistant.sqlite3")

        assert live.execute("SELECT COUNT(*) FROM memory_items").fetchone()[0] == 4
        assert b"legacy private example" not in contents
        assert b"legacy orphan example" not in contents
        assert b"deleted from wal example" not in contents
        restored = tmp_path / "restored.sqlite3"
        restored.write_bytes(contents)
        with closing(sqlite3.connect(restored)) as connection:
            assert [row[0] for row in connection.execute("SELECT content FROM memory_items ORDER BY id")] == [
                "current public example", "standing unsourced example",
            ]


def test_restore_streams_to_destinations_after_preflight(tmp_path, monkeypatch):
    import tempfile

    data, config = tmp_path / "data", tmp_path / "config"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: config)
    archive = io.BytesIO()
    original_db = tmp_path / "source.sqlite3"
    ChatDB(original_db)
    snapshot = crypto_backup._assistant_database_snapshot(original_db)
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data/assistant.sqlite3", snapshot)
        output.writestr("config/settings.json", b'{"synthetic":true}')

    def reject_temporary_directory(*args, **kwargs):
        raise AssertionError("restore must not extract a second plaintext copy")

    monkeypatch.setattr(tempfile, "TemporaryDirectory", reject_temporary_directory)
    crypto_backup._restore_plain(archive.getvalue(), b"K" * 32)
    assert (data / "assistant.sqlite3").read_bytes() == snapshot
    assert (config / "settings.json").read_bytes() == b'{"synthetic":true}'


def test_restore_checks_archive_crc_before_changing_existing_files(tmp_path, monkeypatch):
    import pytest

    data, config = tmp_path / "data", tmp_path / "config"
    data.mkdir()
    original = data / "assistant.sqlite3"
    original.write_bytes(b"existing")
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: config)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data/assistant.sqlite3", b"new database")
        output.writestr("config/settings.json", b"CONFIGURATION-CHECK")
    corrupt = archive.getvalue().replace(b"CONFIGURATION-CHECK", b"CONFIGURATION-BROKE")
    with pytest.raises(ValueError, match="Damaged file"):
        crypto_backup._restore_plain(corrupt, b"K" * 32)
    assert original.read_bytes() == b"existing"
    assert not config.exists()


def test_restore_rejects_file_and_directory_path_conflict_before_writing(tmp_path, monkeypatch):
    import pytest

    data = tmp_path / "data"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: tmp_path / "config")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as output:
        output.writestr("data/settings", b"file")
        output.writestr("data/settings/profile.json", b"child")
    with pytest.raises(ValueError, match="Conflicting paths"):
        crypto_backup._restore_plain(archive.getvalue(), b"K" * 32)
    assert not data.exists()


def test_protected_owner_notes_restore_on_another_profile(tmp_path, monkeypatch):
    from yaa_lite.security.manager import SecurityManager

    source = tmp_path / "combined-source"
    source.mkdir()
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: source)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: source)
    security = SecurityManager(source)
    recovery = security.setup("original synthetic passphrase")
    db = ChatDB(source / "assistant.sqlite3", memory_security=security)
    session = db.create_session("hammer")
    text = "Portable owner note after restore"
    note_id, created = db.remember_owner_note(text, session)
    assert created
    inbox = source / "mobile" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "transient.wav").write_bytes(b"local transient audio")
    archive = crypto_backup.create_backup_with_security(tmp_path / "portable.yaa-backup", security)

    with zipfile.ZipFile(io.BytesIO(crypto_backup._decrypt_plain(archive, security.master_key()))) as snapshot:
        assert "data/assistant.sqlite3" in snapshot.namelist()
        assert "config/assistant.sqlite3" not in snapshot.namelist()
        assert not any(name.endswith("transient.wav") for name in snapshot.namelist())
        assert "data/security.json" in snapshot.namelist() and "config/security.json" in snapshot.namelist()

    destination = tmp_path / "other-profile"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: destination)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: destination)
    crypto_backup.restore_backup_with_secret(archive, recovery, use_recovery=True)
    restored_security = SecurityManager(destination)
    restored_security.unlock_with_recovery(recovery)
    restored = ChatDB(destination / "assistant.sqlite3", memory_security=restored_security)
    [note] = restored.list_memory_items(kind="owner_note")
    assert (note["id"], note["content"]) == (note_id, text)


def test_foreign_note_key_and_legacy_duplicate_cannot_overwrite_good_restore(tmp_path, monkeypatch):
    import pytest

    from yaa_lite.security.manager import SecurityManager

    source = tmp_path / "source"
    source.mkdir()
    security = SecurityManager(source)
    security.setup("original synthetic passphrase")
    db = ChatDB(source / "assistant.sqlite3", memory_security=security)
    session = db.create_session("hammer")
    db.remember_owner_note("protected restore candidate", session)
    snapshot = crypto_backup._assistant_database_snapshot(db.path, security.master_key())
    destination = tmp_path / "destination"
    destination.mkdir()
    old_file = destination / "assistant.sqlite3"
    old_file.write_bytes(b"unchanged receiving profile")
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: destination)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: destination)

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("data/assistant.sqlite3", snapshot)
        archive.writestr("config/security.json", b"synthetic protected-profile metadata")
        archive.writestr("config/assistant.sqlite3", b"legacy raw duplicate")
    wrong_key = b"Z" * 32
    foreign = crypto_backup._write_container(tmp_path / "foreign.yaa-backup", wrong_key, buffer.getvalue())
    with pytest.raises(ValueError, match="does not match protected"):
        crypto_backup.restore_backup_with_key(foreign, wrong_key)
    assert old_file.read_bytes() == b"unchanged receiving profile"

    portable = crypto_backup._write_container(tmp_path / "portable.yaa-backup", security.master_key(), buffer.getvalue())
    crypto_backup.restore_backup_with_key(portable, security.master_key())
    from yaa_lite.storage.encrypted_sqlite import decrypt_database_file
    assert decrypt_database_file(security.master_key(), old_file.read_bytes()) == snapshot


def test_restore_rejects_conflicting_aliases_before_writing(tmp_path, monkeypatch):
    import pytest

    destination = tmp_path / "shared-profile"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: destination)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: destination)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("data/other-file.txt", b"should remain untouched")
        archive.writestr("data/settings.json", b"configuration A")
        archive.writestr("config/settings.json", b"configuration B")
    with pytest.raises(ValueError, match="Duplicate path"):
        crypto_backup._restore_plain(buffer.getvalue(), b"K" * 32)
    assert not destination.exists()


def test_restore_refuses_existing_sqlite_sidecars_before_any_write(tmp_path, monkeypatch):
    import pytest

    data = tmp_path / "data"
    data.mkdir()
    config = tmp_path / "config"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: config)
    original = data / "assistant.sqlite3"
    original.write_bytes(b"existing")
    source = tmp_path / "source.sqlite3"
    ChatDB(source)
    snapshot = crypto_backup._assistant_database_snapshot(source)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("data/other.txt", b"do not write")
        archive.writestr("data/assistant.sqlite3", snapshot)
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = original.with_name(original.name + suffix)
        sidecar.write_bytes(b"existing sidecar")
        with pytest.raises(ValueError, match="Close database connections"):
            crypto_backup._restore_plain(buffer.getvalue(), b"K" * 32)
        assert original.read_bytes() == b"existing"
        assert sidecar.read_bytes() == b"existing sidecar"
        assert not (data / "other.txt").exists()
        sidecar.unlink()


def test_restore_rejects_archived_sqlite_sidecars(tmp_path, monkeypatch):
    import pytest

    data = tmp_path / "data"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: data)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("data/other.txt", b"do not write")
        archive.writestr("config/assistant.sqlite3-journal", b"stale journal")
    with pytest.raises(ValueError, match="sidecar"):
        crypto_backup._restore_plain(buffer.getvalue(), b"K" * 32)
    assert not data.exists()


def test_restore_validates_legacy_shared_root_database_alias(tmp_path, monkeypatch):
    import pytest

    data = tmp_path / "data"
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: data)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: data)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("data/other.txt", b"do not write")
        archive.writestr("config/assistant.sqlite3", b"not a SQLite database")
    with pytest.raises(ValueError, match="Damaged SQLite database"):
        crypto_backup._restore_plain(buffer.getvalue(), b"K" * 32)
    assert not data.exists()


def test_restore_replaces_an_already_open_encrypted_database_store(tmp_path, monkeypatch):
    from yaa_lite.security.manager import SecurityManager
    from yaa_lite.storage.encrypted_sqlite import DATABASE_MAGIC

    profile = tmp_path / "profile"
    profile.mkdir()
    monkeypatch.setattr(crypto_backup, "data_dir", lambda: profile)
    monkeypatch.setattr(crypto_backup, "config_dir", lambda: profile)
    security = SecurityManager(profile)
    recovery = security.setup("synthetic restore passphrase")
    db = ChatDB(profile / "assistant.sqlite3", memory_security=security)
    session = db.create_session("hammer", "restored session")
    db.add_message("user", "before backup", "hammer", session)
    backup = crypto_backup.create_backup_with_security(tmp_path / "live.yaa-backup", security)
    db.add_message("assistant", "after backup only", "hammer", session)
    assert len(db.recent_messages("hammer", session_id=session)) == 2

    crypto_backup.restore_backup_with_secret(backup, recovery, use_recovery=True)

    assert db.recent_messages("hammer", session_id=session) == [
        {"role": "user", "content": "before backup"}
    ]
    raw = (profile / "assistant.sqlite3").read_bytes()
    assert raw.startswith(DATABASE_MAGIC)
    assert b"before backup" not in raw and b"after backup only" not in raw


def test_restore_preflight_rejects_wrong_key_before_writing_other_files(tmp_path, monkeypatch):
    import pytest
    from yaa_lite.security.manager import SecurityError, SecurityManager

    target = tmp_path / 'target'
    target.mkdir()
    source = tmp_path / 'source'
    source.mkdir()
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: target)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: target)
    target_security = SecurityManager(target / 'security')
    target_security.setup('target database passphrase')
    target_db = ChatDB(target / 'assistant.sqlite3', memory_security=target_security)
    target_db.create_session('hammer', 'target profile')
    source_security = SecurityManager(source / 'security')
    source_security.setup('source database passphrase')
    source_db = ChatDB(source / 'assistant.sqlite3', memory_security=source_security)
    source_db.create_session('hammer', 'source profile')
    snapshot = crypto_backup._assistant_database_snapshot(source / 'assistant.sqlite3', source_security.master_key())
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('data/other.txt', b'must not be written')
        archive.writestr('data/assistant.sqlite3', snapshot)
        archive.writestr('config/security.json', b'synthetic protected-profile metadata')
    with pytest.raises(SecurityError, match='Restore key or encryption domain'):
        crypto_backup._restore_plain(buffer.getvalue(), source_security.master_key())
    assert not (target / 'other.txt').exists()
    assert target_db.get_session(1)['title'] == 'target profile'


def test_restore_refuses_to_downgrade_an_encrypted_profile_to_plaintext(tmp_path, monkeypatch):
    import pytest
    from yaa_lite.security.manager import SecurityManager

    target = tmp_path / 'target'
    target.mkdir()
    source = tmp_path / 'source.sqlite3'
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: target)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: target)
    security = SecurityManager(target / 'security')
    security.setup('target database passphrase')
    target_db = ChatDB(target / 'assistant.sqlite3', memory_security=security)
    target_db.create_session('hammer', 'protected target')
    plain_db = ChatDB(source)
    plain_db.create_session('hammer', 'unprotected source')
    snapshot = crypto_backup._assistant_database_snapshot(source, b'K' * 32)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('data/other.txt', b'must not be written')
        archive.writestr('data/assistant.sqlite3', snapshot)
    with pytest.raises(ValueError, match='downgrade'):
        crypto_backup._restore_plain(buffer.getvalue(), b'K' * 32)
    assert not (target / 'other.txt').exists()
    assert target_db.get_session(1)['title'] == 'protected target'


def test_restore_rejects_protected_database_without_security_metadata(tmp_path, monkeypatch):
    import pytest
    from yaa_lite.security.manager import SecurityManager

    target = tmp_path / 'target'
    source = tmp_path / 'source'
    target.mkdir(); source.mkdir()
    monkeypatch.setattr(crypto_backup, 'data_dir', lambda: target)
    monkeypatch.setattr(crypto_backup, 'config_dir', lambda: target)
    security = SecurityManager(source / 'security')
    security.setup('synthetic source passphrase')
    db = ChatDB(source / 'assistant.sqlite3', memory_security=security)
    db.create_session('hammer', 'protected source')
    snapshot = crypto_backup._assistant_database_snapshot(source / 'assistant.sqlite3', security.master_key())
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('data/other.txt', b'must not be written')
        archive.writestr('data/assistant.sqlite3', snapshot)
    with pytest.raises(ValueError, match='missing its security metadata'):
        crypto_backup._restore_plain(buffer.getvalue(), security.master_key())
    assert not (target / 'other.txt').exists()
    assert not (target / 'assistant.sqlite3').exists()
