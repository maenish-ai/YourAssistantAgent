"""Exercise the installed diagnostic entry point without a user's profile."""
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
FLAG = '--self-test-reminder-recovery'


def test_recovery_launcher(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'), PYTHONUTF8='1')
    result = subprocess.run([sys.executable, str(ROOT / 'launcher.py'), FLAG],
                            cwd=tmp_path, env=env, timeout=90, capture_output=True)
    assert result.returncode == 0
    assert not list(tmp_path.iterdir())


def test_recovery_uses_only_temporary_profile(monkeypatch):
    from yaa_lite import config, reminder_self_test
    from yaa_lite.backup import crypto_backup

    def forbidden():
        pytest.fail('Diagnostic accessed normal profile')

    for module in (config, crypto_backup):
        for name in ('data_dir', 'config_dir'):
            monkeypatch.setattr(module, name, forbidden)
    reminder_self_test.run()
    assert crypto_backup.data_dir is forbidden and crypto_backup.config_dir is forbidden


def test_recovery_failure_and_unexpected_args(monkeypatch):
    from yaa_lite import main, reminder_self_test

    def fail():
        raise RuntimeError('Recovery failed')

    monkeypatch.setattr(reminder_self_test, 'run', fail)
    monkeypatch.setattr(sys, 'argv', ['app', FLAG])
    assert main.main() == 1
    monkeypatch.setattr(sys, 'argv', ['app', FLAG, '--self-test'])
    assert main.main() == 2


@pytest.mark.parametrize('operation', ['create_backup_with_security', 'restore_backup_with_secret'])
def test_failure_releases_temp_profile(operation, monkeypatch):
    from yaa_lite import reminder_self_test
    from yaa_lite.backup import crypto_backup

    original = crypto_backup.data_dir, crypto_backup.config_dir
    roots = []

    def fail(*args, **kwargs):
        roots.append(crypto_backup.data_dir().parent.parent)
        raise OSError('Synthetic disk failure')

    monkeypatch.setattr(crypto_backup, operation, fail)
    with pytest.raises(OSError, match='Synthetic disk failure'):
        reminder_self_test.run()
    assert original == (crypto_backup.data_dir, crypto_backup.config_dir)
    assert len(roots) == 1 and not roots[0].exists()
