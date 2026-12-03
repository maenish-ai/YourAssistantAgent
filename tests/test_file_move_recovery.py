import errno
from pathlib import Path

import pytest

from yaa_lite.remote.desktop import AmbiguousDesktopAction
from yaa_lite.remote.files import FileError, PartialFileMove, RemoteFiles, UnverifiedFilePublication


@pytest.fixture
def files(tmp_path):
    (tmp_path / 'source.txt').write_bytes(b'original')
    (tmp_path / 'target').mkdir()
    return RemoteFiles(tmp_path)


def test_upload_result_does_not_expose_internal_copy_identity(files):
    result = files.import_file(files.root / 'source.txt', 'target', 'copy.txt')
    assert result == {'ok': True, 'path': 'target/copy.txt'}


def test_disappearing_destination_preserves_source(files, monkeypatch):
    copy = files.import_file

    def copy_then_remove(source, folder, name, **kwargs):
        result = copy(source, folder, name, **kwargs)
        (files.root / result['path']).unlink()
        return result

    monkeypatch.setattr(files, 'import_file', copy_then_remove)
    with pytest.raises(PartialFileMove) as error:
        files.move_file('source.txt', 'target')
    assert isinstance(error.value, FileError)
    assert isinstance(error.value, AmbiguousDesktopAction)
    assert (files.root / 'source.txt').read_bytes() == b'original'
    assert not list((files.root / 'target').iterdir())


def test_same_sized_replacement_is_not_evidence_for_removing_source(files, monkeypatch):
    copy = files.import_file

    def copy_then_replace(source, folder, name, **kwargs):
        result = copy(source, folder, name, **kwargs)
        replacement = files.root / 'replacement'
        replacement.write_bytes(b'not copy')
        replacement.replace(files.root / result['path'])
        return result

    monkeypatch.setattr(files, 'import_file', copy_then_replace)
    with pytest.raises(PartialFileMove, match='لم أحذف المصدر'):
        files.move_file('source.txt', 'target')
    assert (files.root / 'source.txt').read_bytes() == b'original'
    assert (files.root / 'target' / 'source.txt').read_bytes() == b'not copy'


def test_source_removal_failure_reports_partial_and_keeps_both_copies(files, monkeypatch):
    source = files.root / 'source.txt'
    unlink = Path.unlink

    def fail_source_removal(path, *args, **kwargs):
        if path == source:
            raise PermissionError('simulated open file')
        return unlink(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'unlink', fail_source_removal)
    with pytest.raises(PartialFileMove, match='تعذر تأكيد إزالة المصدر'):
        files.move_file('source.txt', 'target')
    assert source.read_bytes() == (files.root / 'target' / source.name).read_bytes() == b'original'


@pytest.mark.parametrize(('source_exists', 'destination_contents', 'state'), [
    (True, b'original', 'identical'),
    (True, b'modified', 'different'),
    (True, b'short', 'different'),
    (True, None, 'source_only'),
    (False, b'original', 'destination_only'),
    (False, None, 'both_missing'),
])
def test_read_only_reconciliation_reports_present_evidence(files, source_exists, destination_contents, state):
    source = files.root / 'source.txt'
    destination = files.root / 'target' / 'copy.txt'
    if not source_exists:
        source.unlink()
    if destination_contents is not None:
        destination.write_bytes(destination_contents)
    assert files.reconcile_move('source.txt', 'target/copy.txt') == {'state': state}
    assert source.exists() is source_exists
    assert destination.exists() is (destination_contents is not None)
    if source_exists:
        assert source.read_bytes() == b'original'
    if destination_contents is not None:
        assert destination.read_bytes() == destination_contents


def test_reconciliation_rejects_outside_scope_and_directories(files):
    with pytest.raises(FileError):
        files.reconcile_move('source.txt', '../elsewhere.txt')
    with pytest.raises(FileError):
        files.reconcile_move('source.txt', 'target')


@pytest.mark.parametrize('name', ['CONIN$', 'conout$.txt', 'COM¹.txt', 'lpt² .log'])
def test_reconciliation_rejects_windows_device_names_before_resolving(files, monkeypatch, name):
    assert RemoteFiles.name('notes ' + name) == 'notes ' + name
    with pytest.raises(FileError, match='محجوز في Windows'):
        RemoteFiles.name(name)

    def no_lookup(*_args, **_kwargs):
        pytest.fail('Windows device path reached filesystem lookup')

    monkeypatch.setattr(files, 'resolve', no_lookup)
    with pytest.raises(FileError, match='محجوز في Windows'):
        files.reconcile_move(f'target/{name}/source.txt', 'target/copy.txt')


def test_reconciliation_distinguishes_same_path_from_identical_copies(files, monkeypatch):
    monkeypatch.setattr(files, '_reconcile_digest', lambda *_: pytest.fail('read the same file twice'))
    assert files.reconcile_move('source.txt', './source.txt') == {'state': 'same_file'}


def test_reconciliation_distinguishes_hard_links_from_identical_copies(files, monkeypatch):
    source = files.root / 'source.txt'
    link = files.root / 'target' / 'copy.txt'
    try:
        link.hardlink_to(source)
    except OSError as exc:
        pytest.skip(f'Hard links unavailable: {exc}')
    monkeypatch.setattr(files, '_reconcile_digest', lambda *_: pytest.fail('read a hard-linked file twice'))
    assert files.reconcile_move('source.txt', 'target/copy.txt') == {'state': 'same_file'}
    assert source.is_file() and link.is_file()


def test_reconciliation_detects_changes_after_reading(files, monkeypatch):
    destination = files.root / 'target' / 'copy.txt'
    destination.write_bytes(b'original')
    digest = files._reconcile_digest

    def digest_then_edit(snapshot, cancelled):
        evidence = digest(snapshot, cancelled)
        if snapshot[0] == destination:
            destination.write_bytes(b'changed after observation')
        return evidence

    monkeypatch.setattr(files, '_reconcile_digest', digest_then_edit)
    assert files.reconcile_move('source.txt', 'target/copy.txt') == {'state': 'unverified'}
    assert destination.read_bytes() == b'changed after observation'


def test_reconciliation_does_not_read_oversized_files_or_stopped_operation(files, monkeypatch):
    destination = files.root / 'target' / 'copy.txt'
    destination.write_bytes(b'original')
    monkeypatch.setattr('yaa_lite.remote.files.MAX_TRANSFER', 4)
    monkeypatch.setattr(files, '_reconcile_digest', lambda *_: pytest.fail('invalid reconciliation read content'))
    assert files.reconcile_move('source.txt', 'target/copy.txt') == {'state': 'unverified'}
    assert files.reconcile_move('source.txt', 'target/copy.txt', cancelled=lambda: True) == {'state': 'unverified'}


@pytest.mark.parametrize(('limit', 'expected'), [
    (8, 'حجم الملف أكبر'),
    (32, 'تغيّر حجم المصدر'),
])
def test_source_growing_during_copy_cannot_publish_bytes(files, monkeypatch, limit, expected):
    import tempfile

    source = files.root / 'source.txt'
    open_staged = tempfile.NamedTemporaryFile

    def grow_then_stage(*args, **kwargs):
        with source.open('ab') as changing:
            changing.write(b'+growth')
        return open_staged(*args, **kwargs)

    monkeypatch.setattr('yaa_lite.remote.files.MAX_TRANSFER', limit)
    monkeypatch.setattr(tempfile, 'NamedTemporaryFile', grow_then_stage)
    with pytest.raises(FileError, match=expected):
        files.import_file(source, 'target', 'copy.txt')
    assert list((files.root / 'target').iterdir()) == []
    assert source.read_bytes() == b'original+growth'


def test_same_sized_write_during_copy_prevents_publication(files, monkeypatch):
    import os
    import tempfile

    source = files.root / 'source.txt'
    open_staged = tempfile.NamedTemporaryFile

    def edit_then_stage(*args, **kwargs):
        before = source.stat()
        source.write_bytes(b'modified')
        os.utime(source, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000_000))
        return open_staged(*args, **kwargs)

    monkeypatch.setattr(tempfile, 'NamedTemporaryFile', edit_then_stage)
    with pytest.raises(FileError, match='تغيّر المصدر أثناء القراءة'):
        files.import_file(source, 'target', 'copy.txt')
    assert list((files.root / 'target').iterdir()) == []
    assert source.read_bytes() == b'modified'


def test_replaced_source_path_does_not_publish_previous_file(files, monkeypatch):
    import os
    from contextlib import contextmanager

    source = files.root / 'source.txt'
    replacement = files.root / 'replacement.txt'
    replacement.write_bytes(b'replaced')
    open_stream = os.fdopen

    @contextmanager
    def replace_after_close(*args, **kwargs):
        with open_stream(*args, **kwargs) as stream:
            yield stream
        replacement.replace(source)

    monkeypatch.setattr(os, 'fdopen', replace_after_close)
    with pytest.raises(FileError, match='تغيّر مسار المصدر'):
        files.import_file(source, 'target', 'copy.txt')
    assert source.read_bytes() == b'replaced'
    assert not list((files.root / 'target').iterdir())


def test_destination_created_during_copy_remains_intact(files, monkeypatch):
    import os

    target = files.root / 'target' / 'copy.txt'
    publication = 'rename' if os.name == 'nt' else 'link'
    publish = getattr(os, publication)

    def create_destination_first(temporary, destination):
        assert destination == target
        target.write_bytes(b'other writer')
        publish(temporary, destination)

    monkeypatch.setattr(os, publication, create_destination_first)
    with pytest.raises(FileError, match='ظهر ملف أو مجلد في الوجهة'):
        files.import_file(files.root / 'source.txt', 'target', target.name)
    assert target.read_bytes() == b'other writer'
    assert list(target.parent.iterdir()) == [target]


@pytest.mark.parametrize('replacement', [None, b'changed!'])
def test_copy_result_is_unverified_if_destination_changes_after_publication(files, monkeypatch, replacement):
    import os

    source = files.root / 'source.txt'
    target = files.root / 'target' / 'copy.txt'
    publication = 'rename' if os.name == 'nt' else 'link'
    publish = getattr(os, publication)
    other_file = files.root / 'alternate.txt'
    if replacement is not None:
        other_file.write_bytes(replacement)

    def publish_then_change(temporary, destination):
        publish(temporary, destination)
        if destination != target:
            return
        if replacement is None:
            target.unlink()
        else:
            other_file.replace(target)

    monkeypatch.setattr(os, publication, publish_then_change)
    with pytest.raises(UnverifiedFilePublication) as error:
        files.copy_file('source.txt', 'target', target.name)
    assert isinstance(error.value, AmbiguousDesktopAction)
    assert source.read_bytes() == b'original'
    assert list(target.parent.iterdir()) == ([] if replacement is None else [target])
    if replacement is not None:
        assert target.read_bytes() == replacement


@pytest.mark.parametrize('replacement', [False, True])
def test_recovery_move_result_is_uncertain_when_published_file_changes(files, monkeypatch, replacement):
    import os

    root = files.root
    source = root / 'report.txt'
    source.write_bytes(b'reviewed')
    reviewed = files.preview_recovery_move(source.name)
    rename = os.rename
    published = []

    def rename_then_change(original, target):
        rename(original, target)
        published.append(target)
        target.unlink()
        if replacement:
            target.write_bytes(b'replacement content')

    monkeypatch.setattr(os, 'rename', rename_then_change)
    with pytest.raises(PartialFileMove) as error:
        files.move_file_to_recovery(reviewed)

    [target] = published
    assert target.relative_to(root).as_posix() in str(error.value)
    assert not source.exists()
    if replacement:
        assert target.read_bytes() == b'replacement content'
    else:
        assert not target.exists()


def test_restore_returns_same_file_identity_without_a_copy(files, monkeypatch):
    moved = files.move_file_to_recovery(files.preview_recovery_move('source.txt'))
    recovery_path = files.root / moved['recovery_path']
    before = recovery_path.stat()
    reviewed = files.preview_restore(moved['recovery_path'])
    monkeypatch.setattr(files, 'import_file', lambda *args: pytest.fail('restore copied the recovery file'))
    result = files.restore_file(reviewed)
    restored = files.root / result['path']
    assert restored.read_bytes() == b'original'
    assert restored.stat().st_ino == before.st_ino
    assert not recovery_path.exists()


def test_restore_collision_at_publication_keeps_both_files(files, monkeypatch):
    moved = files.move_file_to_recovery(files.preview_recovery_move('source.txt'))
    reviewed = files.preview_restore(moved['recovery_path'])
    rename = files._rename_without_replacement

    def add_competing_file(source, destination):
        destination.write_bytes(b'foreground edit')
        rename(source, destination)

    monkeypatch.setattr(files, '_rename_without_replacement', add_competing_file)
    with pytest.raises(FileError, match='ظهر ملف في وجهة الاسترجاع'):
        files.restore_file(reviewed)
    assert (files.root / moved['recovery_path']).read_bytes() == b'original'
    assert (files.root / 'source.txt').read_bytes() == b'foreground edit'


def test_restore_does_not_claim_success_if_destination_changes_after_rename(files, monkeypatch):
    moved = files.move_file_to_recovery(files.preview_recovery_move('source.txt'))
    reviewed = files.preview_restore(moved['recovery_path'])
    rename = files._rename_without_replacement

    def replace_restored_file(source, destination):
        rename(source, destination)
        destination.write_bytes(b'concurrent change')

    monkeypatch.setattr(files, '_rename_without_replacement', replace_restored_file)
    with pytest.raises(PartialFileMove, match='تغيّر أحد المسارين بعد الاسترجاع'):
        files.restore_file(reviewed)
    assert (files.root / 'source.txt').read_bytes() == b'concurrent change'


def test_cross_volume_restore_uses_verified_copy_fallback(files, monkeypatch):
    moved = files.move_file_to_recovery(files.preview_recovery_move('source.txt'))
    reviewed = files.preview_restore(moved['recovery_path'])

    def cross_volume(*args):
        raise OSError(errno.EXDEV, 'Different filesystems')

    monkeypatch.setattr(files, '_rename_without_replacement', cross_volume)
    assert files.restore_file(reviewed)['path'] == 'source.txt'
    assert (files.root / 'source.txt').read_bytes() == b'original'
    assert not (files.root / moved['recovery_path']).exists()


@pytest.mark.parametrize('failure', [
    PermissionError(errno.EACCES, 'Destination access denied'),
    OSError(errno.ENOSYS, 'Exclusive rename unavailable'),
])
def test_restore_rejection_before_publication_is_definitive(files, monkeypatch, failure):
    moved = files.move_file_to_recovery(files.preview_recovery_move('source.txt'))
    reviewed = files.preview_restore(moved['recovery_path'])

    def deny(*args):
        raise failure

    monkeypatch.setattr(files, '_rename_without_replacement', deny)
    with pytest.raises(FileError, match='بقي ملف الاسترداد في موقعه') as error:
        files.restore_file(reviewed)
    assert not isinstance(error.value, AmbiguousDesktopAction)
    assert not (files.root / 'source.txt').exists()
    assert (files.root / moved['recovery_path']).read_bytes() == b'original'
