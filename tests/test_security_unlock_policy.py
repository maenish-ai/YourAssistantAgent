import pytest

from yaa_lite.security.manager import SecurityManager, SecurityError


def test_every_launch_does_not_create_session_credentials(tmp_path):
    manager = SecurityManager(tmp_path)
    recovery = manager.setup('synthetic password', 'every_launch')
    assert not manager.session_path.exists()
    assert not (tmp_path / '.session-device-key').exists()
    reopened = SecurityManager(tmp_path)
    assert reopened.should_prompt()
    with pytest.raises(SecurityError, match='not enabled'):
        reopened.unlock_from_session()
    reopened.unlock_with_recovery(recovery)
    assert not manager.session_path.exists()


def test_switching_away_from_windows_session_invalidates_cached_unlock(tmp_path):
    manager = SecurityManager(tmp_path)
    manager.setup('synthetic password', 'windows_session')
    assert manager.session_path.exists()
    old_marker = manager.session_path.read_bytes()
    old_secret = (tmp_path / '.session-device-key').read_bytes()
    key = manager.master_key()
    manager.change_password('new password', 'every_launch')
    assert not manager.session_path.exists()
    assert not (tmp_path / '.session-device-key').exists()
    # Even a restored historical session marker is not authority to unlock.
    manager.session_path.write_bytes(old_marker)
    (tmp_path / '.session-device-key').write_bytes(old_secret)
    reopened = SecurityManager(tmp_path)
    with pytest.raises(SecurityError, match='not enabled'):
        reopened.unlock_from_session()
    assert not reopened.unlocked
    assert reopened.unlock_with_password('new password') == key
    assert not reopened.session_path.exists()
    assert not (tmp_path / '.session-device-key').exists()


def test_password_change_rejects_unknown_mode(tmp_path):
    manager = SecurityManager(tmp_path)
    manager.setup('synthetic password')
    with pytest.raises(SecurityError, match='Invalid password mode'):
        manager.change_password('new password', 'invalid')
    assert manager.mode() == 'every_launch'
