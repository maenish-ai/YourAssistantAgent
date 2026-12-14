"""Check a synthetic 5.2 to 6.0 profile upgrade on a disposable Windows runner."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import os
import stat
from pathlib import Path
from secrets import token_urlsafe

from yaa_lite import __version__
from yaa_lite.config import APP_AUTHOR, APP_NAME, user_config_dir, user_data_dir
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.db import ChatDB


TITLE = 'جلسة تجريبية • Upgrade check'
MESSAGE = 'رسالة محفوظة • Stored message'
AGENT = 'hammer'


class _LegacyChatDB(ChatDB):
    # 5.2 wraps transactions but leaves connection lifetime to garbage collection.
    @contextmanager
    def _connect(self):
        with closing(super()._connect()) as connection, connection:
            yield connection


def _session_files(config: Path):
    return config / SecurityManager.SESSION_FILE, config / '.session-device-key'


def _check_session(db):
    sessions = db.list_sessions(include_archived=True)
    if len(sessions) != 1 or sessions[0]['title'] != TITLE or sessions[0]['agent'] != AGENT:
        raise RuntimeError('Synthetic session did not survive')
    messages = db.recent_messages(AGENT, session_id=sessions[0]['id'])
    if messages != [{'role': 'user', 'content': MESSAGE}]:
        raise RuntimeError('Synthetic message did not survive')


def _require_no_sidecars(database: Path):
    for suffix in ('-wal', '-shm', '-journal'):
        sidecar = database.with_name(database.name + suffix)
        _reject_redirection(sidecar)
        if sidecar.exists():
            raise RuntimeError('Unexpected SQLite sidecar')


def _hash_path(secret: Path) -> Path:
    return secret.with_name(secret.name + '.sha256')


def _reject_redirection(path: Path) -> None:
    if '..' in path.parts:
        raise RuntimeError('Unexpected parent traversal')
    for entry in (*reversed(path.parents), path):
        try:
            info = entry.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise RuntimeError('Unexpected profile or probe redirection')


def _fingerprints(config: Path, data: Path) -> bytes:
    paths = config / SecurityManager.STATE_FILE, data / 'assistant.sqlite3'
    return ''.join(f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n'
                   for path in paths).encode('ascii')


def seed(config: Path, data: Path, secret: Path) -> None:
    manifest = _hash_path(secret)
    for path in (config, data, secret, manifest):
        _reject_redirection(path)
    if secret.exists() or manifest.exists():
        raise FileExistsError('Upgrade probe files already exist')
    for root in {config, data}:
        if root.exists() and (not root.is_dir() or any(root.iterdir())):
            raise RuntimeError('Refusing to seed a nonempty or redirected profile')
    password = token_urlsafe(32)
    with secret.open('x', encoding='ascii') as stream:
        stream.write(password)
    security = SecurityManager(config)
    security.setup(password)
    if __version__ == '5.2.0' and not all(path.is_file() for path in _session_files(config)):
        raise RuntimeError('Legacy setup did not produce the expected session files')
    data.mkdir(parents=True, exist_ok=True)
    database = data / 'assistant.sqlite3'
    db = _LegacyChatDB(database) if __version__ == '5.2.0' else ChatDB(database)
    try:
        sid = db.create_session(AGENT, title=TITLE)
        db.add_message('user', MESSAGE, AGENT, session_id=sid)
        _check_session(db)
    finally:
        if hasattr(db, 'close'):
            db.close()
    _require_no_sidecars(database)
    if not database.read_bytes().startswith(b'SQLite format 3\0'):
        raise RuntimeError('Expected a legacy SQLite database')
    with manifest.open('xb') as stream:
        stream.write(_fingerprints(config, data))


def _require_files(config: Path, data: Path, secret: Path) -> None:
    for path in (secret, _hash_path(secret), config / SecurityManager.STATE_FILE, data / 'assistant.sqlite3'):
        _reject_redirection(path)
        if not path.is_file() or not path.stat().st_size or path.stat().st_nlink != 1:
            raise RuntimeError('Missing or invalid upgrade probe file')


def verify(config: Path, data: Path, secret: Path) -> None:
    _require_files(config, data, secret)
    manifest = _hash_path(secret)
    if manifest.read_bytes() != _fingerprints(config, data):
        raise RuntimeError('Profile hashes changed before verification')
    database = data / 'assistant.sqlite3'
    # Import only during verification. The pinned 5.2 checkout lacks this module.
    from yaa_lite.storage.encrypted_sqlite import is_encrypted_database

    _require_no_sidecars(database)
    for _ in range(3):  # First migration followed by two independent reopens.
        for path in _session_files(config):
            _reject_redirection(path)
        security = SecurityManager(config)
        if security.mode() != 'every_launch' or not security.should_prompt() or security.unlocked:
            raise RuntimeError('Expected a password prompt after upgrade')
        if any(path.exists() for path in _session_files(config)):
            raise RuntimeError('Legacy session cache survived startup')
        security.unlock_with_password(secret.read_text(encoding='ascii'))
        with closing(ChatDB(database, memory_security=security)) as db:
            _check_session(db)
        if any(path.exists() for path in _session_files(config)):
            raise RuntimeError('Unexpected cached session after unlock')
        _require_files(config, data, secret)
        _require_no_sidecars(database)
        if (not is_encrypted_database(database)
                or any(text.encode() in database.read_bytes() for text in (TITLE, MESSAGE))):
            raise RuntimeError('Expected encrypted profile after migration')
    manifest.write_bytes(_fingerprints(config, data))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('seed', 'verify'))
    phase = parser.parse_args().phase
    env = os.environ
    temp = Path(env.get('RUNNER_TEMP', ''))
    if (os.name != 'nt' or env.get('GITHUB_ACTIONS') != 'true' or env.get('RUNNER_OS') != 'Windows'
            or env.get('YAA_RUNNER_ENVIRONMENT') != 'github-hosted'
            or env.get('RUNNER_ENVIRONMENT', 'github-hosted') != 'github-hosted'
            or not temp.is_absolute() or not temp.is_dir()):
        raise RuntimeError('Requires a disposable GitHub-hosted Windows runner')
    if ((phase == 'seed' and __version__ != '5.2.0')
            or (phase == 'verify' and not __version__.startswith('6.0.'))):
        raise RuntimeError('Unexpected source version for upgrade phase')
    secret = temp / 'yaa-upgrade-secret'
    # Resolve the same defaults as config_dir/data_dir without creating either directory.
    config = Path(user_config_dir(APP_NAME, APP_AUTHOR))
    data = Path(user_data_dir(APP_NAME, APP_AUTHOR))
    if phase == 'verify':
        verify(config, data, secret)
    else:
        seed(config, data, secret)


if __name__ == '__main__':
    main()
