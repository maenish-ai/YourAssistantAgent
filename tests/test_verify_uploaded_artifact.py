from hashlib import sha256
from shutil import copyfile, copytree

import pytest

from scripts.verify_uploaded_artifact import verify


@pytest.fixture
def installer(tmp_path):
    folder = tmp_path / 'build'
    folder.mkdir()
    app = folder / 'Example Setup.exe'
    app.write_bytes(b'installer')
    checksum = sha256(b'installer').hexdigest()
    (folder / 'Example Setup.exe.sha256.txt').write_bytes(f'{checksum}  {app.name}\r\n'.encode())
    return folder, copytree(folder, tmp_path / 'copy')


def test_windows_checksum_and_download(installer):
    assert verify(*installer) == ('Example Setup.exe', sha256(b'installer').hexdigest())


@pytest.mark.parametrize('change', ['extra', 'missing', 'binary', 'checksum', 'both', 'two_exes', 'same'])
def test_reject_mismatches(installer, change):
    folder, copy = installer
    if change == 'extra':
        (copy / 'extra').write_bytes(b'extra')
    elif change == 'missing':
        (copy / 'Example Setup.exe').unlink()
    elif change == 'binary':
        (copy / 'Example Setup.exe').write_bytes(b'other')
    elif change == 'two_exes':
        (folder / 'second.exe').write_bytes(b'other')
    elif change == 'same':
        copy = folder
    else:
        (copy / 'Example Setup.exe.sha256.txt').write_text('wrong')
        if change == 'both':
            (folder / 'Example Setup.exe.sha256.txt').write_text('wrong')
    with pytest.raises(ValueError):
        verify(folder, copy)


def test_android_download(tmp_path):
    apk = tmp_path / 'app-debug.apk'
    apk.write_bytes(b'application')
    destination = tmp_path / 'copy'
    destination.mkdir()
    copyfile(apk, destination / apk.name)
    assert verify(apk, destination) == (apk.name, sha256(b'application').hexdigest())
    (destination / apk.name).write_bytes(b'')
    with pytest.raises(ValueError):
        verify(apk, destination)
