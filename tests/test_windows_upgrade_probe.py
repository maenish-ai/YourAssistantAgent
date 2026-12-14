"""Local migration checks. Hosted Windows separately builds the pinned old source."""
from pathlib import Path

import pytest

from scripts import windows_upgrade_probe as probe
from yaa_lite.storage.encrypted_sqlite import is_encrypted_database


@pytest.mark.parametrize('shared', [True, False])
def test_migration_protects_history_and_reopens(tmp_path, shared):
    config = tmp_path / 'config'
    data = config if shared else tmp_path / 'data'
    secret = tmp_path / 'secret'
    probe.seed(config, data, secret)
    db = data / 'assistant.sqlite3'
    assert db.read_bytes().startswith(b'SQLite format 3\0')
    assert probe.MESSAGE.encode() in db.read_bytes()
    probe.verify(config, data, secret)
    assert is_encrypted_database(db)
    assert probe.MESSAGE.encode() not in db.read_bytes()
    assert not (config / 'unlock-session.json').exists()
    assert not (config / '.session-device-key').exists()


@pytest.mark.parametrize('file', ['security.json', 'assistant.sqlite3', 'assistant.sqlite3-wal'])
def test_unexpected_change_stops_before_migration(tmp_path, file):
    root, secret = tmp_path / 'existing', tmp_path / 'secret'
    probe.seed(root, root, secret)
    with (root / file).open('ab') as stream:
        stream.write(b'unexpected')
    db = root / 'assistant.sqlite3'
    before = db.read_bytes()
    with pytest.raises(RuntimeError):
        probe.verify(root, root, secret)
    assert db.read_bytes() == before


def test_seed_never_overwrites_user_profile(tmp_path):
    root = tmp_path / 'existing'
    root.mkdir()
    sentinel = root / 'settings.json'
    sentinel.write_bytes(b'preserve')
    with pytest.raises(RuntimeError):
        probe.seed(root, root, tmp_path / 'secret')
    assert list(root.iterdir()) == [sentinel]
    assert sentinel.read_bytes() == b'preserve'


def test_pinned_build_matches_workflow():
    root = Path(__file__).resolve().parents[1]
    revision = '001415df844579bb4a8e5e4365745ae475480396'
    script = (root / 'scripts/test_windows_upgrade.ps1').read_text(encoding='utf-8')
    workflow = (root / '.github/workflows/build-windows.yml').read_text(encoding='utf-8')
    assert f"ref: {revision}" in workflow and f"$pin = '{revision}'" in script
