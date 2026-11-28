from pathlib import Path

import pytest

from yaa_lite.remote.desktop import AmbiguousDesktopAction
from yaa_lite.remote.files import FileError, PartialFileMove, RemoteFiles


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
