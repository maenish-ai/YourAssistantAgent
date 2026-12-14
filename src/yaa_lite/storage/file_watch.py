"""Metadata only for one explicitly selected file path."""
import os
from pathlib import Path
import stat


def snapshot(path):
    if (not isinstance(path, Path) or not path.is_absolute() or '..' in path.parts
            or str(path).startswith(('//', '\\\\')) or len(str(path)) > 1024
            or any(ord(c) < 32 for c in str(path))):
        raise ValueError('Select a local absolute path')
    if os.name == 'nt':
        import ctypes
        if len(path.drive) != 2 or ':' in str(path)[2:] or path.is_reserved():
            raise ValueError('Unsupported drive or stream')
        drive_type = ctypes.WinDLL('kernel32').GetDriveTypeW
        drive_type.argtypes = [ctypes.c_wchar_p]
        drive_type.restype = ctypes.c_uint
        if drive_type(path.anchor) != 3:
            raise ValueError('Fixed drive required')
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError('Linked path')
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('Regular file required')
    return f'{info.st_size}:{info.st_mtime_ns}'


def sample(con, token, now):
    row = con.execute('SELECT path,signature FROM local_file_watches WHERE reminder_id=?', (token,)).fetchone()
    if not row:
        return False
    path, previous = row
    try:
        signature = snapshot(Path(path))
    except (OSError, ValueError):
        signature = 'unavailable'
    if signature == previous:
        return False
    if signature == 'unavailable':
        event = 'unavailable'
    elif previous == 'unavailable':
        event = 'restored'
    elif previous is None:
        event = None
    else:
        event = 'changed'
    con.execute('UPDATE local_file_watches SET signature=?,event=?,observed_at=? WHERE reminder_id=?',
                (signature, event, now, token))
    return event is not None
