"""Exercise the reinstall probe with disposable directories on every platform."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import windows_profile_probe as probe
from yaa_lite.storage.encrypted_sqlite import is_encrypted_database


@pytest.mark.parametrize('shared', [True, False])
def test_reopen_twice(tmp_path, shared):
    config = tmp_path / 'config'
    data = config if shared else tmp_path / 'data'
    secret = tmp_path / 'secret'
    config.mkdir()
    data.mkdir(exist_ok=True)
    probe.seed(config, data, secret)
    database = data / 'assistant.sqlite3'
    assert is_encrypted_database(database)
    for text in (probe.TITLE, probe.MESSAGE, probe.REMINDER):
        assert text.encode() not in database.read_bytes()
    for _ in range(2):
        probe.verify(config, data, secret)


@pytest.mark.parametrize('existing', ['data', 'config', 'secret'])
def test_refuses_existing_content(tmp_path, existing):
    config, data, secret = [tmp_path / name for name in ('config', 'data', 'secret')]
    data.mkdir()
    config.mkdir()
    sentinel = secret if existing == 'secret' else tmp_path / existing / 'personal.txt'
    sentinel.write_bytes(b'preserve')
    with pytest.raises((RuntimeError, FileExistsError)):
        probe.seed(config, data, secret)
    assert sentinel.read_bytes() == b'preserve'
    assert not (config / 'security.json').exists()
    assert not (data / 'assistant.sqlite3').exists()


@pytest.mark.parametrize('missing', ['assistant.sqlite3', 'security.json', 'secret'])
def test_verification_cannot_recreate_lost_profile(tmp_path, missing):
    profile = tmp_path / 'profile'
    profile.mkdir()
    secret = tmp_path / 'secret'
    probe.seed(profile, profile, secret)
    target = secret if missing == 'secret' else profile / missing
    target.unlink()
    with pytest.raises((RuntimeError, FileNotFoundError)):
        probe.verify(profile, profile, secret)
    assert not target.exists()


def test_command_refuses_non_hosted_environment(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / 'src'), RUNNER_TEMP=str(tmp_path),
               YAA_RUNNER_ENVIRONMENT='self-hosted', GITHUB_ACTIONS='true')
    result = subprocess.run([sys.executable, str(root / 'scripts/windows_profile_probe.py'), 'seed'],
                            env=env, cwd=tmp_path, capture_output=True, timeout=60)
    assert result.returncode != 0
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('changed', ['assistant.sqlite3', 'security.json'])
def test_detects_changed_bytes_before_unlock(tmp_path, changed):
    profile = tmp_path / 'profile'
    secret = tmp_path / 'secret'
    probe.seed(profile, profile, secret)
    path = profile / changed
    altered = path.read_bytes() + b' '
    path.write_bytes(altered)
    with pytest.raises(RuntimeError, match='hashes changed'):
        probe.verify(profile, profile, secret)
    assert path.read_bytes() == altered


def test_rejects_linked_profile_ancestor(tmp_path):
    real = tmp_path / 'real'
    real.mkdir()
    link = tmp_path / 'link'
    try:
        link.symlink_to(real, target_is_directory=True)
    except OSError:
        pytest.skip('Directory links unavailable')
    with pytest.raises(RuntimeError):
        probe.seed(link / 'config', link / 'data', tmp_path / 'secret')
    assert not list(real.iterdir())
