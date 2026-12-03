from yaa_lite.backup.crypto_backup import generate_recovery_key

def test_recovery_key_shape():
    k = generate_recovery_key()
    assert len(k) >= 40


def test_failed_backup_publication_preserves_previous_authenticated_container(tmp_path, monkeypatch):
    import pytest

    from yaa_lite.backup import crypto_backup

    destination = tmp_path / "backup.yaa-backup"
    key = b"K" * 32
    crypto_backup._write_container(destination, key, b"original snapshot")
    original = destination.read_bytes()

    def reject_publish(source, target):
        assert source.read_bytes().startswith(crypto_backup.MAGIC)
        assert b"new snapshot" not in source.read_bytes()
        assert target == destination
        raise OSError("simulated publication failure")

    monkeypatch.setattr(crypto_backup.os, "replace", reject_publish)
    with pytest.raises(OSError, match="publication failure"):
        crypto_backup._write_container(destination, key, b"new snapshot")
    assert destination.read_bytes() == original
    assert crypto_backup._decrypt_plain(destination, key) == b"original snapshot"
    assert list(tmp_path.iterdir()) == [destination]


def test_failed_backup_flush_does_not_publish_partial_container(tmp_path, monkeypatch):
    import pytest

    from yaa_lite.backup import crypto_backup

    destination = tmp_path / "backup.yaa-backup"
    def reject_flush(fd):
        raise OSError("simulated disk failure")

    monkeypatch.setattr(crypto_backup.os, "fsync", reject_flush)
    with pytest.raises(OSError, match="disk failure"):
        crypto_backup._write_container(destination, b"K" * 32, b"new snapshot")
    assert not destination.exists()
    assert list(tmp_path.iterdir()) == []


def test_successful_backup_replaces_container_without_plaintext_staging(tmp_path):
    from yaa_lite.backup import crypto_backup

    destination = tmp_path / "backup.yaa-backup"
    key = b"K" * 32
    crypto_backup._write_container(destination, key, b"original snapshot")
    crypto_backup._write_container(destination, key, b"replacement snapshot")
    assert crypto_backup._decrypt_plain(destination, key) == b"replacement snapshot"
    assert list(tmp_path.iterdir()) == [destination]
