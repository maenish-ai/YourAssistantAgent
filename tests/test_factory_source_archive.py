from hashlib import sha256
from io import BytesIO
import stat
from zipfile import ZipFile

import pytest

from yaa_lite.factory.source_archive import (
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    build_source_archive,
)


def test_source_archive_reproducible_and_contains_only_supplied_files():
    files = {
        "واجهة/تحية.txt": "مرحبا".encode(),
        "run.py": b"raise AssertionError('source must not be executed')",
        "empty.txt": b"",
    }
    first = build_source_archive(files)
    second = build_source_archive(dict(reversed(list(files.items()))))
    assert first == second
    assert first.sha256 == sha256(first.data).hexdigest()
    assert first.file_count == len(files)

    with ZipFile(BytesIO(first.data)) as archive:
        assert archive.namelist() == sorted(files)
        for info in archive.infolist():
            assert archive.read(info) == files[info.filename]
            assert info.date_time == (1980, 1, 1, 0, 0, 0)
            assert info.external_attr >> 16 == stat.S_IFREG | 0o644
        assert archive.testzip() is None


@pytest.mark.parametrize("path", [
    "/", "/abs", "../escape", "nested/../escape", "nested//entry",
    "./entry", "folder\\file", "C:/file", "target.txt:stream", "nested/NUL.txt",
    "nested/COM¹.txt", "trailing./file", "trailing /file", "empty/",
    "nul\x00char", "control\nchar", "\ud800.txt", ("ع" * 121) + ".txt",
])
def test_rejects_unportable_source_paths(path):
    with pytest.raises(ValueError):
        build_source_archive({path: b"data"})


@pytest.mark.parametrize("files", [
    {"Report.txt": b"a", "report.TXT": b"b"},
    {"A/notes.txt": b"a", "a/other.txt": b"b"},
    {"settings": b"a", "settings/preferences.txt": b"b"},
    {"settings/preferences.txt": b"a", "settings": b"b"},
    {"caf\u00e9.txt": b"a", "cafe\u0301.txt": b"b"},
])
def test_rejects_case_unicode_or_file_directory_collisions(files):
    with pytest.raises(ValueError, match="collide"):
        build_source_archive(files)


def test_size_and_count_limits_are_enforced():
    with pytest.raises(ValueError, match="Supply"):
        build_source_archive({})
    with pytest.raises(ValueError, match="Supply"):
        build_source_archive({f"{number}.txt": b"" for number in range(MAX_FILES + 1)})
    with pytest.raises(ValueError, match="per-file limit"):
        build_source_archive({"x": b"x" * (MAX_FILE_BYTES + 1)})
    with pytest.raises(ValueError, match="per-file limit"):
        build_source_archive({"x": "text must be encoded by caller"})
    block = b"x" * MAX_FILE_BYTES
    files = {str(number): block for number in range(MAX_TOTAL_BYTES // MAX_FILE_BYTES)}
    assert build_source_archive(files).file_count == len(files)
    with pytest.raises(ValueError, match="Combined"):
        build_source_archive({**files, "extra": b"x"})



@pytest.mark.parametrize("path", [
    ".env", ".env.local", "app/.env.production", ".npmrc", ".pypirc",
    ".netrc", ".aws/credentials", "id_rsa", "keys/client.key",
    "certificates/client.p12", "backup/private.kdbx", ".git/config",
])
def test_rejects_credential_and_repository_metadata_paths(path):
    with pytest.raises(ValueError, match="must not include"):
        build_source_archive({path: b"placeholder"})


@pytest.mark.parametrize("secret", [
    b"-----BEGIN RSA PRIVATE KEY-----",
    b"AWS_ACCESS_KEY_ID=AKIA" + b"A" * 16,
    b"token=ghp_" + b"a" * 35,
    b"GOOGLE_API_KEY=AIza" + b"A" * 35,
    b"SLACK_TOKEN=xoxb-" + b"A" * 20,
    b"STRIPE_SECRET=sk_live_" + b"A" * 32,
    b"OPENAI_API_KEY=sk-proj-" + b"A" * 40,
])
def test_rejects_high_confidence_embedded_secrets(secret):
    with pytest.raises(ValueError, match="credential-like secret"):
        build_source_archive({"src/config.txt": secret})


def test_allows_non_secret_environment_template_and_public_certificate():
    result = build_source_archive({
        ".env.example": b"API_KEY=replace-me\n",
        "certificates/public.pem": b"-----BEGIN CERTIFICATE-----\npublic\n",
    })
    assert result.file_count == 2
    with ZipFile(BytesIO(result.data)) as archive:
        assert archive.testzip() is None
