"""Check preservation of a synthetic encrypted profile on a disposable Windows runner."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import os
import stat
from pathlib import Path
from secrets import token_urlsafe

from yaa_lite.config import APP_AUTHOR, APP_NAME, user_config_dir, user_data_dir
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage.db import ChatDB
from yaa_lite.storage.encrypted_sqlite import is_encrypted_database
from yaa_lite.storage.reminders import Reminders


TITLE = 'جلسة تجريبية • Reinstall check'
MESSAGE = 'رسالة محفوظة • Stored message'
REMINDER = 'موعد تجريبي • Pending reminder'
AGENT = 'hammer'
FIRST = datetime(2030, 1, 1, tzinfo=timezone.utc)
DUE = int(FIRST.timestamp())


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
        raise FileExistsError('Reinstall probe files already exist')
    for root in {config, data}:
        if root.exists() and (not root.is_dir() or any(root.iterdir())):
            raise RuntimeError('Refusing to seed a nonempty or redirected profile')
    password = token_urlsafe(32)
    with secret.open('x', encoding='ascii') as stream:
        stream.write(password)
    security = SecurityManager(config)
    security.setup(password)
    with closing(ChatDB(data / 'assistant.sqlite3', memory_security=security)) as db:
        sid = db.create_session(AGENT, title=TITLE)
        db.add_message('user', MESSAGE, AGENT, session_id=sid)
        Reminders(db, lambda: DUE - 60).create(REMINDER, FIRST)
        if Reminders(db, lambda: DUE).poll() != 1:
            raise RuntimeError('Synthetic reminder did not become pending')
    with manifest.open('xb') as stream:
        stream.write(_fingerprints(config, data))
    verify(config, data, secret)


def _require_files(config: Path, data: Path, secret: Path) -> None:
    for path in (secret, _hash_path(secret), config / SecurityManager.STATE_FILE, data / 'assistant.sqlite3'):
        _reject_redirection(path)
        if not path.is_file() or not path.stat().st_size or path.stat().st_nlink != 1:
            raise RuntimeError('Missing or invalid reinstall probe file')


def verify(config: Path, data: Path, secret: Path) -> None:
    _require_files(config, data, secret)
    manifest = _hash_path(secret)
    if manifest.read_bytes() != _fingerprints(config, data):
        raise RuntimeError('Profile hashes changed before verification')
    database = data / 'assistant.sqlite3'
    if not is_encrypted_database(database):
        raise RuntimeError('Expected an encrypted profile')
    security = SecurityManager(config)
    security.unlock_with_password(secret.read_text(encoding='ascii'))
    with closing(ChatDB(database, memory_security=security)) as db:
        sessions = db.list_sessions(include_archived=True)
        if len(sessions) != 1 or sessions[0]['title'] != TITLE or sessions[0]['agent'] != AGENT:
            raise RuntimeError('Synthetic session did not survive')
        messages = db.recent_messages(AGENT, session_id=sessions[0]['id'])
        if messages != [{'role': 'user', 'content': MESSAGE}]:
            raise RuntimeError('Synthetic message did not survive')
        # Inspect just before due time so polling cannot recreate a lost pending notice.
        rows = Reminders(db, lambda: DUE - 1).poll(details=True)
        if (len(rows) != 1 or rows[0]['body'] != REMINDER or rows[0]['mode'] != 'reminder'
                or rows[0]['pending'] != DUE or rows[0]['first_at'] != DUE or rows[0]['paused']):
            raise RuntimeError('Synthetic pending reminder did not survive')
    # Closing the unlocked database may produce new ciphertext for the same content.
    _require_files(config, data, secret)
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
    secret = temp / 'yaa-reinstall-secret'
    # Resolve the same defaults as config_dir/data_dir without creating either directory.
    config = Path(user_config_dir(APP_NAME, APP_AUTHOR))
    data = Path(user_data_dir(APP_NAME, APP_AUTHOR))
    if phase == 'verify':
        verify(config, data, secret)
    else:
        seed(config, data, secret)


if __name__ == '__main__':
    main()
