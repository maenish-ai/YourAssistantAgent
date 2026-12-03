"""Deterministically package explicitly supplied project bytes as an inert ZIP."""
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import re
import stat
from unicodedata import normalize
from zipfile import ZIP_STORED, ZipFile, ZipInfo

MAX_FILES = 128
MAX_FILE_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 8 * 1024 * 1024
MAX_PATH_BYTES = 240
_EPOCH = (1980, 1, 1, 0, 0, 0)
_RESERVED_NAMES = frozenset({
    "CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
    *(prefix + digit for prefix in ("COM", "LPT") for digit in "123456789¹²³"),
})
_FORBIDDEN_CHARACTERS = frozenset('<>:"\\|?*')
_SECRET_BASENAMES = frozenset({
    ".env", ".npmrc", ".pypirc", ".netrc", "credentials", "credentials.json",
    "service-account.json", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa",
})
_SECRET_SUFFIXES = frozenset({".key", ".p12", ".pfx", ".jks", ".keystore", ".ppk", ".kdbx"})
_SECRET_PATTERNS = (
    re.compile(rb"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(rb"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(rb"\bAIza[0-9A-Za-z_-]{35}\b"),
    re.compile(rb"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"),
    re.compile(rb"\bsk_live_[0-9A-Za-z]{16,}\b"),
    re.compile(rb"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b"),
)



@dataclass(frozen=True)
class SourceArchive:
    data: bytes
    sha256: str
    file_count: int


def _path_components(path: str) -> tuple[str, ...]:
    if not isinstance(path, str) or not path or len(path) > MAX_PATH_BYTES:
        raise ValueError("Each source file needs a bounded relative path.")
    if any(char in _FORBIDDEN_CHARACTERS or ord(char) < 32 for char in path):
        raise ValueError("Source paths contain a forbidden character.")
    try:
        if len(path.encode("utf-8")) > MAX_PATH_BYTES:
            raise ValueError("A source path exceeds the supported byte limit.")
    except UnicodeEncodeError as exc:
        raise ValueError("Source paths must be valid UTF-8.") from exc
    parts = tuple(path.split("/"))
    for part in parts:
        if not part or part in {".", ".."} or part.endswith((" ", ".")):
            raise ValueError("Source paths must use portable relative components.")
        if part.split(".", 1)[0].rstrip(" ").upper() in _RESERVED_NAMES:
            raise ValueError("Source paths cannot use Windows device names.")
    return parts


def _reject_secret_material(path: str, content: bytes) -> None:
    """Fail closed on credential files and high-confidence embedded secrets."""
    parts = tuple(part.casefold() for part in path.split("/"))
    basename = parts[-1]
    if ".git" in parts:
        raise ValueError("Source archives must not include Git metadata.")
    if basename in _SECRET_BASENAMES:
        raise ValueError("Source archives must not include credential files.")
    if basename.startswith(".env.") and basename not in {".env.example", ".env.sample"}:
        raise ValueError("Source archives must not include environment-specific secret files.")
    if basename.endswith(".env") or any(basename.endswith(suffix) for suffix in _SECRET_SUFFIXES):
        raise ValueError("Source archives must not include credential files.")
    if any(pattern.search(content) for pattern in _SECRET_PATTERNS):
        raise ValueError("Source content contains a credential-like secret.")


def build_source_archive(files: Mapping[str, bytes]) -> SourceArchive:
    """Return a ZIP and SHA-256 for an explicit file map.

    Built-in checks reject common credential files and high-confidence token
    formats, but callers remain responsible for broader review and scanning.
    This function does not read the project filesystem, execute project files
    or publish.
    """
    if not isinstance(files, Mapping) or not 1 <= len(files) <= MAX_FILES:
        raise ValueError(f"Supply 1 to {MAX_FILES} source files.")

    entries: list[tuple[str, bytes]] = []
    paths: dict[tuple[str, ...], tuple[tuple[str, ...], bool]] = {}
    total_size = 0
    for path, content in files.items():
        if len(entries) == MAX_FILES:
            raise ValueError("Too many source files.")
        parts = _path_components(path)
        if not isinstance(content, bytes) or len(content) > MAX_FILE_BYTES:
            raise ValueError("Each file must contain bytes within the per-file limit.")
        _reject_secret_material(path, content)
        total_size += len(content)
        if total_size > MAX_TOTAL_BYTES:
            raise ValueError("Combined source content exceeds the limit.")

        portable = tuple(normalize("NFC", part).casefold() for part in parts)
        for depth in range(1, len(parts) + 1):
            key = portable[:depth]
            directory = depth < len(parts)
            observed = (parts[:depth], directory)
            previous = paths.get(key)
            if previous is not None and (not directory or previous != observed):
                raise ValueError("Source paths overlap or collide on a portable filesystem.")
            paths[key] = observed
        entries.append((path, content))

    output = BytesIO()
    with ZipFile(output, mode="w", compression=ZIP_STORED, allowZip64=False) as archive:
        for path, content in sorted(entries):
            entry = ZipInfo(path, date_time=_EPOCH)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            archive.writestr(entry, content)
    data = output.getvalue()
    return SourceArchive(data, sha256(data).hexdigest(), len(entries))
