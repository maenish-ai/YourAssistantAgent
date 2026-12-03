"""Deterministically package explicitly supplied project bytes as an inert ZIP."""
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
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


def build_source_archive(files: Mapping[str, bytes]) -> SourceArchive:
    """Return a ZIP and SHA-256 for an explicit file map.

    The caller supplies any required review or secret scanning. This function
    does not read the project filesystem, execute project files or publish.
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
