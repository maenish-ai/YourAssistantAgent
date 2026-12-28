"""Owner-selected local file area, with bounded uploads and streaming downloads."""
from __future__ import annotations

import errno
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import tempfile
import threading
from unicodedata import normalize
import zipfile
from .desktop import AmbiguousDesktopAction

MAX_TRANSFER = 256 * 1024 * 1024
MAX_ZIP_ENTRIES = 2000
MAX_ZIP_UNPACKED = 300 * 1024 * 1024
MAX_ZIP_MEMBER = 100 * 1024 * 1024
_WINDOWS_DEVICE_NAMES = frozenset({
    'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$',
    *(prefix + digit for prefix in ('COM', 'LPT') for digit in '123456789¹²³'),
})


class FileError(ValueError):
    pass


class FileOperationCancelled(FileError):
    """A staged file operation stopped before its destination was published."""


def _check_cancelled(cancelled, message):
    if cancelled is None:
        return
    try:
        stopped = bool(cancelled())
    except Exception as exc:
        raise FileOperationCancelled(message) from exc
    if stopped:
        raise FileOperationCancelled(message)


class PartialFileMove(FileError, AmbiguousDesktopAction):
    """A destination was published, but the move could not be confirmed."""


class UnverifiedFilePublication(AmbiguousDesktopAction):
    """The publication syscall succeeded, but the destination changed."""


def _file_identity(metadata):
    return (metadata.st_dev, metadata.st_ino, metadata.st_size, metadata.st_mtime_ns)


def _download_identity(metadata):
    if not stat.S_ISREG(metadata.st_mode):
        raise FileError('اختر ملفًا عاديًا للتنزيل.')
    return (*_file_identity(metadata), metadata.st_ctime_ns)


def _is_windows_device_name(component):
    return component.split('.', 1)[0].rstrip(' ').upper() in _WINDOWS_DEVICE_NAMES


class RemoteFiles:
    def __init__(self, root, *, all_drives=False, roots=None):
        self.root = Path(root).expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise FileError('مجلد الملفات غير موجود.')
        self.all_drives = all_drives is True
        self.roots = {}
        self._mutation_lock = threading.RLock()
        if self.all_drives:
            if roots is None:
                roots = {}
                if os.name == 'nt':
                    import ctypes
                    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
                    kernel.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
                    kernel.GetDriveTypeW.restype = ctypes.c_uint
                    for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
                        drive = letter + ':\\'
                        if kernel.GetDriveTypeW(drive) in (2, 3):
                            roots[letter] = Path(drive)
            for label, path in roots.items():
                if not re.fullmatch('[A-Z]', label):
                    raise FileError('معرّف قرص غير صالح.')
                try:
                    area = Path(path).resolve(strict=True)
                    if area.is_dir(): self.roots[label] = area
                except OSError:
                    # An empty removable reader must not disable the companion.
                    continue

    def _area(self, relative):
        if not isinstance(relative, str) or '\x00' in relative or '\\' in relative or ':' in relative:
            raise FileError('مسار غير صالح.')
        if relative.startswith('/') or '..' in relative.split('/'):
            raise FileError('المسار خارج مجلد المشاركة.')
        if self.all_drives:
            parts = relative.split('/')
            if len(parts) < 2 or parts[0] != '@drives' or parts[1] not in self.roots:
                raise FileError('اختر قرصاً من قائمة الكمبيوتر أولاً.')
            return self.roots[parts[1]], '/'.join(parts[2:]), '@drives/' + parts[1]
        return self.root, relative, ''

    def resolve(self, relative='', *, file=False):
        root, inner, _ = self._area(relative)
        path = root.joinpath(*inner.split('/')).resolve(strict=True)
        if not path.is_relative_to(root):
            raise FileError('المسار خارج مجلد المشاركة.')
        if file and not path.is_file():
            raise FileError('الملف غير موجود.')
        return path

    def listing(self, relative=''):
        if self.all_drives and relative in ('', '@drives'):
            return {'path': '', 'root_name': 'الكمبيوتر', 'display_path': 'الكمبيوتر', 'can_upload': False, 'limit': 1000,
                    'entries': [{'name': key + ':', 'path': '@drives/' + key,
                                 'directory': True, 'size': 0} for key in sorted(self.roots)]}
        root, _, prefix = self._area(relative)
        path = self.resolve(relative)
        if not path.is_dir():
            raise FileError('اختر مجلداً.')
        entries = []
        for item in path.iterdir():
            if len(entries) >= 1000:
                break
            try:
                resolved = item.resolve(strict=True)
                if not resolved.is_relative_to(root):
                    continue
                entries.append({'name': item.name, 'path': '/'.join(p for p in (prefix, item.relative_to(root).as_posix()) if p),
                                'directory': item.is_dir(), 'size': item.stat().st_size if item.is_file() else 0})
            except OSError:
                continue
        entries.sort(key=lambda e: (not e['directory'], e['name'].casefold()))
        inner = '' if path == root else path.relative_to(root).as_posix()
        return {'path': '/'.join(p for p in (prefix, inner) if p), 'can_upload': True,
                'display_path': (prefix.split('/')[-1] + ':\\' + inner.replace('/', '\\')) if self.all_drives else str(path),
                'entries': entries, 'root_name': 'الكمبيوتر' if self.all_drives else (root.name or str(root)), 'limit': 1000}

    @staticmethod
    def name(value):
        if not isinstance(value, str) or not 1 <= len(value) <= 180 or value in {'.', '..'} or re.search(r'[\\/:*?"<>|\x00-\x1f]', value) or value.endswith((' ', '.')):
            raise FileError('اسم الملف غير صالح.')
        if _is_windows_device_name(value):
            raise FileError('اسم الملف محجوز في Windows.')
        return value

    def import_file(self, source, folder, name, *, _capture_identity=False, cancelled=None):
        _check_cancelled(cancelled, 'أُوقفت عملية نسخ الملف قبل النشر.')
        directory = self.resolve(folder)
        target = directory / self.name(name)
        if not directory.is_dir() or target.exists() or target.is_symlink():
            raise FileError('يوجد ملف بنفس الاسم أو المجلد غير صالح. غيّر الاسم أولاً.')
        temporary = None
        try:
            flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0)
            with os.fdopen(os.open(source, flags), 'rb') as input_file:
                before = os.fstat(input_file.fileno())
                if not stat.S_ISREG(before.st_mode):
                    raise FileError('يمكن نسخ الملفات العادية فقط.')
                if before.st_size > MAX_TRANSFER:
                    raise FileError('حجم الملف أكبر من 256 MiB.')
                with tempfile.NamedTemporaryFile(dir=directory, prefix='.yaa-upload-', delete=False) as output:
                    temporary = Path(output.name)
                    written = 0
                    while True:
                        _check_cancelled(cancelled, 'أُوقفت عملية نسخ الملف قبل النشر.')
                        block = input_file.read(min(65536, before.st_size - written + 1))
                        if not block:
                            break
                        written += len(block)
                        if written > MAX_TRANSFER:
                            raise FileError('حجم الملف أكبر من 256 MiB.')
                        if written > before.st_size:
                            raise FileError('تغيّر حجم المصدر أثناء القراءة. أعد اختيار الملف.')
                        output.write(block)
                    after = os.fstat(input_file.fileno())
                    if (written != before.st_size or _file_identity(before) != _file_identity(after)
                            or before.st_ctime_ns != after.st_ctime_ns):
                        raise FileError('تغيّر المصدر أثناء القراءة. أعد اختيار الملف.')
            try:
                current = Path(source).stat()
            except FileNotFoundError as exc:
                raise FileError('اختفى مسار المصدر أثناء النسخ. لم أنشر النسخة.') from exc
            if (_file_identity(current) != _file_identity(before)
                    or current.st_ctime_ns != before.st_ctime_ns):
                raise FileError('تغيّر مسار المصدر أثناء النسخ. لم أنشر النسخة.')
            _check_cancelled(cancelled, 'أُوقفت عملية نسخ الملف قبل النشر.')
            published_identity = _file_identity(temporary.stat())
            # Windows rename refuses an existing destination and works on FAT
            # as well as NTFS. POSIX rename would replace it, so use an atomic
            # exclusive hard-link there instead.
            try:
                if os.name == 'nt':
                    os.rename(temporary, target)
                else:
                    os.link(temporary, target)
            except FileExistsError as exc:
                raise FileError('ظهر ملف أو مجلد في الوجهة أثناء النسخ. بقيت الوجهة بلا تعديل.') from exc
            try:
                observed = target.stat(follow_symlinks=False)
            except OSError as exc:
                raise UnverifiedFilePublication('تعذر فحص الوجهة بعد نشر النسخة. راجع الوجهة قبل إعادة المحاولة.') from exc
            if not stat.S_ISREG(observed.st_mode) or _file_identity(observed) != published_identity:
                raise UnverifiedFilePublication('تغيّرت الوجهة بعد نشر النسخة. راجعها قبل إعادة المحاولة.')
            result = {'ok': True, 'path': '/'.join(p for p in (folder.strip('/'), target.name) if p)}
            if _capture_identity:
                result['_published_identity'] = published_identity
            return result
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)

    def _mutation_path(self, relative, *, file=False):
        """Require an actual observed path, without following shortcut links."""
        root, inner, _ = self._area(relative)
        components = inner.split('/')
        if any(_is_windows_device_name(component) for component in components):
            raise FileError('اسم الملف محجوز في Windows.')
        lexical = root.joinpath(*components)
        current = lexical
        while current != root:
            if current.is_symlink():
                raise FileError('المسار يحتوي رابطاً رمزياً؛ اختر الملف أو المجلد الأصلي.')
            current = current.parent
        return self.resolve(relative, file=file)

    def preview_recovery_move(self, relative):
        """Capture the specific regular file to be reviewed, not a folder."""
        with self._mutation_lock:
            path = self._mutation_path(relative, file=True)
            stat_result = path.stat()
            if not stat.S_ISREG(stat_result.st_mode):
                raise FileError('يمكن نقل الملفات العادية فقط إلى مجلد الاسترداد.')
            return {'path': relative, 'size': stat_result.st_size,
                    'mtime_ns': stat_result.st_mtime_ns,
                    'device': stat_result.st_dev, 'inode': stat_result.st_ino}

    def move_file_to_recovery(self, reviewed):
        """Move a reviewed file to a unique recovery folder on the same volume."""
        if not isinstance(reviewed, dict) or set(reviewed) != {'path','size','mtime_ns','device','inode'}:
            raise FileError('معاينة الملف غير صالحة. أعد تجهيز الطلب.')
        with self._mutation_lock:
            current = self.preview_recovery_move(reviewed['path'])
            if current != reviewed:
                raise FileError('تغيّر الملف بعد المعاينة؛ لم أنقله. أعد عرض الطلب.')
            path = self._mutation_path(reviewed['path'], file=True)
            relative = reviewed['path']
            parent = relative.rpartition('/')[0]
            recovery_parent = self._relative_child(parent, '.yaa-recovery')
            recovery = path.parent / '.yaa-recovery'
            if recovery.is_symlink():
                raise FileError('مجلد الاسترداد رابط رمزي؛ لم أنقل الملف.')
            recovery.mkdir(exist_ok=True)
            if not recovery.is_dir():
                raise FileError('تعذر إنشاء مجلد الاسترداد.')
            self._mutation_path(recovery_parent)
            identifier = secrets.token_hex(16)
            target_folder = recovery / identifier
            target_folder.mkdir()
            target = target_folder / path.name
            try:
                os.rename(path, target)
            except Exception:
                target_folder.rmdir()
                raise
            recovery_path = self._relative_child(self._relative_child(recovery_parent, identifier), path.name)
            expected = (reviewed['device'], reviewed['inode'], reviewed['size'], reviewed['mtime_ns'])
            try:
                observed = target.stat(follow_symlinks=False)
            except OSError as exc:
                raise PartialFileMove('تعذر التحقق من الملف بعد نقله إلى مجلد الاسترداد. افحص: ' + recovery_path) from exc
            if not stat.S_ISREG(observed.st_mode) or _file_identity(observed) != expected:
                raise PartialFileMove('تغيّر الملف في مجلد الاسترداد بعد النقل. افحص: ' + recovery_path)
            return {'ok': True, 'path': relative, 'recovery_path': recovery_path,
                    'result': 'نقلت الملف إلى مجلد الاسترداد، وليس سلة Windows. لاسترجاعه انقله من: ' + recovery_path}

    def preview_restore(self, relative):
        with self._mutation_lock:
            parts = relative.split('/') if isinstance(relative, str) else []
            if (len(parts) < 3 or parts[-3] != '.yaa-recovery' or
                    not re.fullmatch(r'[0-9a-f]{32}', parts[-2])):
                raise FileError('حدد مسار ملف داخل مجلد الاسترداد كما ظهر في النتيجة.')
            source = self.preview_recovery_move(relative)
            parent = '/'.join(parts[:-3])
            _, destination = self._destination(parent, parts[-1])
            return {'source': source, 'parent': parent, 'name': parts[-1], 'destination': destination}

    def restore_file(self, reviewed):
        if not isinstance(reviewed, dict) or set(reviewed) != {'source','parent','name','destination'}:
            raise FileError('معاينة الاسترجاع غير صالحة.')
        with self._mutation_lock:
            current = self.preview_restore(reviewed['source'].get('path', ''))
            if current != reviewed:
                raise FileError('تغيّر الملف بعد المعاينة؛ لم أسترجعه.')
            source = reviewed['source']
            original = self._mutation_path(source['path'], file=True)
            target, relative = self._destination(reviewed['parent'], reviewed['name'])
            try:
                self._rename_without_replacement(original, target)
            except FileExistsError as exc:
                raise FileError('ظهر ملف في وجهة الاسترجاع؛ بقي الملفان بلا تعديل.') from exc
            except OSError as exc:
                if exc.errno == errno.EXDEV or getattr(exc, 'winerror', None) == 17:
                    result = self.move_file(source['path'], reviewed['parent'], reviewed['name'])
                    return {'ok': True, 'path': result['path'], 'result': 'استرجعت الملف إلى: ' + result['path']}
                raise FileError('تعذر استرجاع الملف دون استبدال الوجهة. بقي ملف الاسترداد في موقعه.') from exc
            expected = (source['device'], source['inode'], source['size'], source['mtime_ns'])
            try:
                observed = target.stat(follow_symlinks=False)
                try:
                    original.lstat()
                except FileNotFoundError:
                    source_remains = False
                else:
                    source_remains = True
            except OSError as exc:
                raise PartialFileMove('تعذر التحقق من نتيجة الاسترجاع. افحص: ' + relative) from exc
            if source_remains or not stat.S_ISREG(observed.st_mode) or _file_identity(observed) != expected:
                raise PartialFileMove('تغيّر أحد المسارين بعد الاسترجاع. افحص: ' + relative)
            return {'ok': True, 'path': relative, 'result': 'استرجعت الملف إلى: ' + relative}

    @staticmethod
    def _relative_child(parent, name):
        return '/'.join(part for part in (parent.strip('/'), name) if part)

    def desktop_folder(self):
        """Resolve the user's Windows Desktop through the existing file scope."""
        if os.name == 'nt':
            import ctypes
            path = ctypes.create_unicode_buffer(32768)
            shell = ctypes.WinDLL('shell32')
            if shell.SHGetFolderPathW(None, 0x10, None, 0, path) != 0:
                raise FileError('تعذر تحديد مسار سطح المكتب في ويندوز.')
            folder = Path(path.value).resolve(strict=True)
        else:
            folder = (Path.home() / 'Desktop').resolve(strict=True)
        areas = self.roots.items() if self.all_drives else [('', self.root)]
        for drive, root in areas:
            if folder.is_relative_to(root):
                relative = folder.relative_to(root).as_posix() if folder != root else ''
                return '/'.join(part for part in (f'@drives/{drive}' if drive else '', relative) if part)
        raise FileError('سطح المكتب خارج مجلد الملفات المسموح للهاتف. اختر مجلد مشاركة يشمل سطح المكتب.')

    def _destination(self, parent, name):
        directory = self._mutation_path(parent)
        if not directory.is_dir():
            raise FileError('اختر مجلد وجهة موجوداً من قائمة الملفات.')
        name = self.name(name)
        target = directory / name
        if target.exists() or target.is_symlink():
            raise FileError('يوجد ملف أو مجلد بنفس الاسم؛ اختر اسماً آخر. لم أستبدله.')
        return target, self._relative_child(parent, name)

    def create_folder(self, parent, name):
        with self._mutation_lock:
            target, relative = self._destination(parent, name)
            target.mkdir()
            return {'ok': True, 'path': relative, 'result': 'تم إنشاء المجلد: ' + relative}

    def copy_file(self, source, destination_folder, new_name='', *, cancelled=None):
        with self._mutation_lock:
            original = self._mutation_path(source, file=True)
            target, relative = self._destination(destination_folder, new_name or original.name)
            # import_file stages bytes and publishes the destination exclusively;
            # a failed or cancelled copy never overwrites or leaves a partial visible file.
            self.import_file(original, destination_folder, target.name, cancelled=cancelled)
            return {'ok': True, 'path': relative, 'result': 'تم نسخ الملف إلى: ' + relative}

    def move_file(self, source, destination_folder, new_name='', *, cancelled=None):
        with self._mutation_lock:
            original = self._mutation_path(source, file=True)
            target, relative = self._destination(destination_folder, new_name or original.name)
            before = original.stat(follow_symlinks=False)
            published = self.import_file(
                original, destination_folder, target.name,
                _capture_identity=True, cancelled=cancelled,
            )
            # A source edited during a copy must remain intact. Keep the new
            # destination too so no completed copy is silently discarded.
            try:
                after = original.stat(follow_symlinks=False)
                destination = target.stat(follow_symlinks=False)
            except OSError as exc:
                raise PartialFileMove('نُشرت نسخة أثناء النقل وتعذر التحقق من المسارين. افحص المصدر والوجهة.') from exc
            if _file_identity(before) != _file_identity(after):
                raise PartialFileMove('تغيّر المصدر أثناء النقل. احتفظت بالمصدر والنسخة الجديدة؛ راجعهما قبل المحاولة مجدداً.')
            if _file_identity(destination) != published['_published_identity'] or destination.st_size != before.st_size:
                raise PartialFileMove('تعذر التحقق من نسخة الوجهة بعد النقل. لم أحذف المصدر؛ افحص الملفين.')
            try:
                _check_cancelled(cancelled, 'أُوقفت عملية النقل بعد نشر نسخة الوجهة.')
            except FileOperationCancelled as exc:
                raise PartialFileMove(
                    'نُشرت نسخة الوجهة لكن أُوقفت عملية النقل؛ أبقيت المصدر كما هو. '
                    'افحص الملفين قبل أي متابعة.'
                ) from exc
            try:
                original.unlink()
            except OSError as exc:
                raise PartialFileMove('تم نسخ الملف لكن تعذر تأكيد إزالة المصدر. افحص المسارين قبل إعادة المحاولة.') from exc
            return {'ok': True, 'path': relative, 'source': source, 'result': 'تم نقل الملف إلى: ' + relative}

    def _reconcile_file_snapshot(self, relative):
        try:
            path = self._mutation_path(relative)
            metadata = path.stat(follow_symlinks=False)
        except FileNotFoundError:
            return None
        if not stat.S_ISREG(metadata.st_mode):
            raise FileError('اختر مسار ملف عادي لفحص النقل.')
        return path, metadata.st_size, (*_file_identity(metadata), metadata.st_ctime_ns)

    @staticmethod
    def _reconcile_digest(snapshot, cancelled):
        path, size, signature = snapshot
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            metadata = os.fstat(stream.fileno())
            if not stat.S_ISREG(metadata.st_mode) or (*_file_identity(metadata), metadata.st_ctime_ns) != signature:
                raise OSError('File changed before reconciliation')
            digest = hashlib.sha256()
            remaining = size
            while remaining:
                if cancelled and cancelled():
                    raise InterruptedError('File reconciliation stopped')
                block = stream.read(min(64 * 1024, remaining))
                if not block:
                    raise OSError('File changed during reconciliation')
                digest.update(block)
                remaining -= len(block)
            metadata = os.fstat(stream.fileno())
            if (*_file_identity(metadata), metadata.st_ctime_ns) != signature:
                raise OSError('File changed during reconciliation')
            return digest.digest()

    def reconcile_move(self, source, destination, *, cancelled=None):
        """Compare current file evidence without completing or repeating a move."""
        with self._mutation_lock:
            if cancelled and cancelled():
                return {'state': 'unverified'}
            try:
                original = self._reconcile_file_snapshot(source)
                target = self._reconcile_file_snapshot(destination)
                if original is None:
                    state = 'both_missing' if target is None else 'destination_only'
                elif target is None:
                    state = 'source_only'
                else:
                    original_path, source_size, source_identity = original
                    target_path, target_size, target_identity = target
                    source_device, source_inode, *_ = source_identity
                    target_device, target_inode, *_ = target_identity
                    same_identity = (
                        source_inode != 0 and source_inode == target_inode
                        and source_device == target_device
                    )
                    if str(original_path) == str(target_path) or same_identity:
                        state = 'same_file'
                    elif source_size != target_size:
                        state = 'different'
                    elif source_size > MAX_TRANSFER:
                        state = 'unverified'
                    else:
                        same = self._reconcile_digest(original, cancelled) == self._reconcile_digest(target, cancelled)
                        state = 'identical' if same else 'different'
                if ((cancelled and cancelled())
                        or self._reconcile_file_snapshot(source) != original
                        or self._reconcile_file_snapshot(destination) != target):
                    state = 'unverified'
            except OSError:
                state = 'unverified'
            return {'state': state}

    def extract_zip(self, path, destination_folder, new_name, *, cancelled=None):
        """Extract into a new reviewed folder; never execute archive contents."""
        with self._mutation_lock:
            def check_cancelled():
                _check_cancelled(cancelled, 'أُوقفت مهمة فك ZIP.')

            def identity(metadata):
                return (metadata.st_dev, metadata.st_ino, metadata.st_size,
                        metadata.st_mtime_ns, metadata.st_ctime_ns)

            check_cancelled()
            archive = self._mutation_path(path, file=True)
            original = archive.stat(follow_symlinks=False)
            if original.st_size > MAX_TRANSFER:
                raise FileError('حجم ZIP أكبر من 256 MiB.')
            target, relative = self._destination(destination_folder, new_name)
            temporary = None
            try:
                with archive.open('rb') as stream, zipfile.ZipFile(stream) as zipped:
                    if identity(os.fstat(stream.fileno())) != identity(original):
                        raise FileError('تغيّر ملف ZIP قبل القراءة؛ أعد اختيار الملف.')
                    members = zipped.infolist()
                    if not members or len(members) > MAX_ZIP_ENTRIES:
                        raise FileError('ZIP فارغ أو يحتوي أكثر من 2000 عنصر.')
                    validated = []
                    seen = {}
                    path_spellings = {}
                    unpacked = 0
                    for member in members:
                        check_cancelled()
                        raw = member.orig_filename
                        if not raw or raw.startswith('/') or '\\' in raw or '\x00' in raw:
                            raise FileError('ZIP يحتوي مساراً غير صالح.')
                        parts = raw.removesuffix('/').split('/')
                        for part in parts:
                            self.name(part)
                        for size in range(1, len(parts) + 1):
                            spelling = '/'.join(parts[:size])
                            previous = path_spellings.setdefault(normalize('NFC', spelling).casefold(), spelling)
                            if previous != spelling:
                                raise FileError('ZIP يحتوي مسارات متعارضة في كتابة الأحرف أو تطبيع Unicode.')
                        mode = member.external_attr >> 16
                        kind = stat.S_IFMT(mode)
                        if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or member.flag_bits & 1:
                            raise FileError('ZIP يحتوي رابطاً أو عنصراً خاصاً أو ملفاً مشفراً غير مدعوم.')
                        directory = member.is_dir()
                        canonical = normalize('NFC', '/'.join(parts)).casefold()
                        if canonical in seen:
                            raise FileError('ZIP يحتوي أسماء مكررة قد تتعارض على Windows.')
                        seen[canonical] = directory
                        unpacked += member.file_size
                        if member.file_size > MAX_ZIP_MEMBER or unpacked > MAX_ZIP_UNPACKED:
                            raise FileError('حجم الملفات بعد فك ZIP يتجاوز الحد المسموح.')
                        if member.file_size > 1024 * 1024 and member.file_size > max(1, member.compress_size) * 1000:
                            raise FileError('نسبة ضغط ZIP مرتفعة جداً. أعد ضغط الملفات دون ضغط شديد.')
                        validated.append((member, parts, directory))
                    for _, parts, _ in validated:
                        for size in range(1, len(parts)):
                            if seen.get(normalize('NFC', '/'.join(parts[:size])).casefold()) is False:
                                raise FileError('ZIP يحتوي ملفاً ومجلداً بالمسار نفسه.')
                    temporary = Path(tempfile.mkdtemp(prefix='.yaa-extract-', dir=target.parent))
                    file_count = 0
                    for member, parts, directory in validated:
                        check_cancelled()
                        output = temporary.joinpath(*parts)
                        if directory:
                            output.mkdir(parents=True, exist_ok=True)
                            continue
                        output.parent.mkdir(parents=True, exist_ok=True)
                        written = 0
                        with zipped.open(member) as source, output.open('xb') as destination:
                            while block := source.read(65536):
                                check_cancelled()
                                written += len(block)
                                if written > member.file_size or written > MAX_ZIP_MEMBER:
                                    raise FileError('حجم أحد ملفات ZIP لا يطابق بياناته.')
                                destination.write(block)
                        if written != member.file_size:
                            raise FileError('ZIP غير مكتمل؛ لم يتم نشر مجلد فك الضغط.')
                        file_count += 1
                    check_cancelled()
                    try:
                        current = archive.stat(follow_symlinks=False)
                    except FileNotFoundError as exc:
                        raise FileError('اختفى ملف ZIP أثناء القراءة؛ لم أنشر مجلد فك الضغط.') from exc
                    if (identity(current) != identity(original)
                            or identity(os.fstat(stream.fileno())) != identity(original)):
                        raise FileError('تغيّر ملف ZIP أثناء القراءة؛ لم أنشر مجلد فك الضغط.')
                    self._publish_directory(temporary, target)
                    temporary = None
                    return {'ok': True, 'path': relative, 'files': file_count,
                            'result': f'تم فك {file_count} ملف داخل: {relative}'}
            except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as exc:
                raise FileError('تعذر قراءة ZIP. تأكد أنه ملف سليم وغير مشفر.') from exc
            except OSError as exc:
                raise FileError('تعذر حفظ مجلد ZIP الجديد؛ افحص المساحة والصلاحيات أو اختر اسماً آخر.') from exc
            finally:
                if temporary is not None:
                    shutil.rmtree(temporary, ignore_errors=True)

    @staticmethod
    def _publish_directory(temporary, target):
        try:
            RemoteFiles._rename_without_replacement(temporary, target)
        except OSError as exc:
            if os.name == 'nt':
                raise
            if exc.errno in {errno.ENOSYS, errno.EINVAL, errno.ENOTSUP}:
                raise FileError('نظام الملفات لا يدعم نشر المجلد دون استبدال؛ لم أكتب مجلد الوجهة.') from exc
            raise FileError('تعذر نشر مجلد فك الضغط؛ قد توجد وجهة بنفس الاسم.') from exc

    @staticmethod
    def _rename_without_replacement(source, target):
        if os.name == 'nt':
            # Windows rename never replaces an existing destination.
            source.rename(target)
            return
        # Linux renameat2 refuses to replace a concurrently created target.
        import ctypes
        library = ctypes.CDLL(None, use_errno=True)
        rename = getattr(library, 'renameat2', None)
        if rename is not None:
            rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
            rename.restype = ctypes.c_int
            if rename(-100, os.fsencode(source), -100, os.fsencode(target), 1) == 0:
                return
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        raise OSError(errno.ENOSYS, 'Atomic rename without replacement is unavailable')
