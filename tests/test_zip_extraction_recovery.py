import zipfile

import pytest

from yaa_lite.remote.files import FileError, RemoteFiles


@pytest.fixture
def archive(tmp_path):
    source = tmp_path / 'bundle.zip'
    with zipfile.ZipFile(source, 'w') as output:
        output.writestr('docs/notes.txt', 'محتوى الملف')
    return RemoteFiles(tmp_path), source


def test_already_cancelled_archive_does_not_open_or_stage(archive, monkeypatch):
    files, source = archive
    monkeypatch.setattr(zipfile, 'ZipFile', lambda *args: pytest.fail('opened a cancelled archive'))
    with pytest.raises(FileError, match='أُوقفت'):
        files.extract_zip(source.name, '', 'result', cancelled=lambda: True)
    assert list(files.root.iterdir()) == [source]


def test_source_changed_during_extraction_is_not_published(archive, monkeypatch):
    files, source = archive
    open_member = zipfile.ZipFile.open

    def edit_then_open(zipped, *args, **kwargs):
        with source.open('ab') as changed:
            changed.write(b'new archive revision')
        return open_member(zipped, *args, **kwargs)

    monkeypatch.setattr(zipfile.ZipFile, 'open', edit_then_open)
    with pytest.raises(FileError, match='تغيّر ملف ZIP أثناء القراءة'):
        files.extract_zip(source.name, '', 'result')
    assert source.read_bytes().endswith(b'new archive revision')
    assert list(files.root.iterdir()) == [source]


def test_conflicting_destination_created_during_publish_is_preserved(archive, monkeypatch):
    files, source = archive
    publish = files._publish_directory

    def create_destination_first(temporary, target):
        target.mkdir()
        publish(temporary, target)

    monkeypatch.setattr(files, '_publish_directory', create_destination_first)
    with pytest.raises(FileError):
        files.extract_zip(source.name, '', 'result')
    destination = files.root / 'result'
    assert destination.is_dir()
    assert not list(destination.iterdir())
    assert not list(files.root.glob('.yaa-extract-*'))


@pytest.mark.parametrize('paths', [
    ('café/first.txt', 'cafe\u0301/second.txt'),
    ('café.txt', 'cafe\u0301.txt'),
    ('docs//', 'docs/readme.txt'),
])
def test_zip_rejects_nonportable_path_aliases_before_staging(tmp_path, paths):
    source = tmp_path / 'bundle.zip'
    with zipfile.ZipFile(source, 'w') as output:
        for name in paths:
            output.writestr(name, '')
    with pytest.raises(FileError):
        RemoteFiles(tmp_path).extract_zip(source.name, '', 'result')
    assert list(tmp_path.iterdir()) == [source]


def test_zip_can_be_opened_edited_and_repacked_without_changing_original(archive):
    from yaa_lite.factory.source_archive import build_source_archive

    files, source = archive
    original = source.read_bytes()
    files.extract_zip(source.name, '', 'result')
    edited = files.root / 'result' / 'docs' / 'notes.txt'
    edited.write_text('النص المعدّل', encoding='utf-8')
    repacked = build_source_archive({'docs/notes.txt': edited.read_bytes()})
    updated = files.root / 'updated.zip'
    updated.write_bytes(repacked.data)
    files.extract_zip(updated.name, '', 'updated')

    assert (files.root / 'updated' / 'docs' / 'notes.txt').read_bytes() == edited.read_bytes()
    assert source.read_bytes() == original
