"""Literal search over one explicitly approved UTF-8 file. Never store line contents."""
from hashlib import sha256
import os
from pathlib import Path
import stat
import unicodedata

from . import file_watch

LIMIT = 256 * 1024


def _identity(info):
    if not stat.S_ISREG(info.st_mode) or not info.st_ino or info.st_size > LIMIT:
        raise ValueError('Expected a small regular file with a stable identity')
    return f'{info.st_dev}:{info.st_ino}'


def authorize(path, query):
    if (type(query) is not str or not 1 <= len(query) <= 120 or not query.strip()
            or any(unicodedata.category(c).startswith('C') for c in query)):
        raise ValueError('Invalid search phrase')
    file_watch.snapshot(path)
    if path.suffix.lower() not in ('.txt', '.md', '.csv'):
        raise ValueError('Unsupported text file')
    return _identity(path.lstat())


def _search(path, identity, query):
    if authorize(path, query) != identity:
        raise ValueError('File replaced')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(path, flags), 'rb') as stream:
        before = os.fstat(stream.fileno())
        if _identity(before) != identity:
            raise ValueError('File replaced')
        data = stream.read(LIMIT + 1)
        after = os.fstat(stream.fileno())
    if (len(data) != before.st_size or after.st_size != before.st_size or b'\x00' in data
            or before.st_mtime_ns != after.st_mtime_ns or authorize(path, query) != identity):
        raise ValueError('Unstable or binary input')
    phrase = unicodedata.normalize('NFC', query).casefold()
    count = 0
    numbers = []
    for number, line in enumerate(data.decode('utf-8-sig').splitlines(), 1):
        if phrase in unicodedata.normalize('NFC', line).casefold():
            count += 1
            if count <= 10:
                numbers.append(str(number))
    return count, ', '.join(numbers), sha256(data).hexdigest()


def sample(con, token, now):
    row = con.execute('SELECT path,identity,phrase FROM local_searches WHERE reminder_id=?', (token,)).fetchone()
    if not row:
        raise ValueError('Missing search scope')
    path, identity, phrase = row
    try:
        result = _search(Path(path), identity, phrase)
    except (OSError, ValueError):
        result = None, None, None
    con.execute('''UPDATE local_searches SET matched=?,line_numbers=?,digest=?,checked_at=?
                   WHERE reminder_id=?''', (*result, now, token))
