"""Non-extracting validation of bounded software-factory worker outputs.

This module validates archive structure, declared files, hashes and run binding.
It does not authenticate the host/guest transport, extract files, publish output,
or authorize a build. The broker must authenticate the transport separately and
must only pass a receipt received on that authenticated channel.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import io
import re
import secrets
import stat
import struct
import unicodedata
import zipfile
import zlib

MAX_OUTPUT_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_OUTPUT_FILES = 256
MAX_OUTPUT_ENTRIES = 512
MAX_OUTPUT_FILE_BYTES = 64 * 1024 * 1024
MAX_OUTPUT_TOTAL_BYTES = 256 * 1024 * 1024
MAX_OUTPUT_COMPRESSION_RATIO = 100
MAX_OUTPUT_PATH_CHARS = 240
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_NONCE = re.compile(r"^[0-9a-f]{64}$")
_PATH_COMPONENT = re.compile(r"^[^/\\:\x00-\x1f\x7f<>\"|?*]+$")
_WINDOWS_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10)),
    *(f"COM{digit}" for digit in "¹²³"), *(f"LPT{digit}" for digit in "¹²³"),
}
_ASI_UNIX_EXTRA = 0x756E
_LEGACY_UNIX_EXTRA = 0x000D
_EXTENDED_TIMESTAMP_EXTRA = 0x5455
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class WorkerOutputError(ValueError):
    """A worker output is malformed, unsafe, replayed or outside its contract."""


@dataclass(frozen=True)
class ExpectedOutputFile:
    path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class WorkerOutputRequest:
    run_id: str
    nonce: str
    manifest_sha256: str
    expected_files: tuple[ExpectedOutputFile, ...]


@dataclass(frozen=True)
class WorkerOutputReceipt:
    """Receipt metadata supplied over a separately authenticated transport."""
    run_id: str
    nonce: str
    manifest_sha256: str
    archive_sha256: str
    archive_size_bytes: int


@dataclass(frozen=True)
class VerifiedWorkerOutput:
    run_id: str
    manifest_sha256: str
    archive_sha256: str
    archive_size_bytes: int
    files: tuple[ExpectedOutputFile, ...]


def _safe_archive_path(raw_path: object, *, directory: bool = False) -> tuple[str, tuple[str, ...]]:
    if not isinstance(raw_path, str) or not raw_path or len(raw_path) > MAX_OUTPUT_PATH_CHARS:
        raise WorkerOutputError("Worker output contains an invalid or oversized path.")
    if "\\" in raw_path or "\x00" in raw_path or raw_path.startswith("/"):
        raise WorkerOutputError("Worker output path is absolute or uses a non-portable separator.")
    if directory:
        if not raw_path.endswith("/") or raw_path.endswith("//"):
            raise WorkerOutputError("Worker output directory entry is not canonical.")
        normalized_input = raw_path[:-1]
    else:
        if raw_path.endswith("/"):
            raise WorkerOutputError("Worker output file path has a directory suffix.")
        normalized_input = raw_path
    parts = normalized_input.split("/")
    if not 1 <= len(parts) <= 32:
        raise WorkerOutputError("Worker output path depth is invalid.")
    for part in parts:
        if (not part or part in {".", ".."} or not _PATH_COMPONENT.fullmatch(part)
                or part.endswith((".", " ")) or unicodedata.normalize("NFC", part) != part
                or any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"} for char in part)):
            raise WorkerOutputError("Worker output path contains an unsafe or non-canonical component.")
        if part.split(".", 1)[0].rstrip(" .").upper() in _WINDOWS_RESERVED:
            raise WorkerOutputError("Worker output path uses a reserved Windows device name.")
    canonical = "/".join(unicodedata.normalize("NFC", part).casefold() for part in parts)
    return canonical, tuple(parts)


def _validate_expected_files(files: object) -> tuple[ExpectedOutputFile, ...]:
    if not isinstance(files, tuple) or not 1 <= len(files) <= MAX_OUTPUT_FILES:
        raise WorkerOutputError("Expected worker output file list is invalid or exceeds its limit.")
    seen: dict[str, tuple[str, bool]] = {}
    normalized: list[ExpectedOutputFile] = []
    total = 0
    previous_path = None
    for item in files:
        if not isinstance(item, ExpectedOutputFile):
            raise WorkerOutputError("Expected worker output entry has an unsupported type.")
        canonical, parts = _safe_archive_path(item.path)
        if not isinstance(item.sha256, str) or not _SHA256.fullmatch(item.sha256):
            raise WorkerOutputError("Expected worker output SHA-256 is invalid.")
        if type(item.size_bytes) is not int or not 0 <= item.size_bytes <= MAX_OUTPUT_FILE_BYTES:
            raise WorkerOutputError("Expected worker output size is invalid.")
        if previous_path is not None and item.path <= previous_path:
            raise WorkerOutputError("Expected worker output paths must be strictly sorted and unique.")
        previous_path = item.path
        total += item.size_bytes
        if total > MAX_OUTPUT_TOTAL_BYTES:
            raise WorkerOutputError("Expected worker output exceeds the aggregate size limit.")
        for depth in range(1, len(parts) + 1):
            key = "/".join(unicodedata.normalize("NFC", part).casefold() for part in parts[:depth])
            is_directory = depth < len(parts)
            observed = ("/".join(parts[:depth]), is_directory)
            prior = seen.get(key)
            if prior is not None and (not is_directory or prior != observed):
                raise WorkerOutputError("Expected worker output paths collide on a portable filesystem.")
            seen[key] = observed
        normalized.append(item)
    return tuple(normalized)


def _parse_extra_fields(extra: bytes) -> None:
    offset = 0
    seen_fields: set[int] = set()
    while offset < len(extra):
        if len(extra) - offset < 4:
            raise WorkerOutputError("Worker output contains a truncated ZIP extra field.")
        field_id = int.from_bytes(extra[offset:offset + 2], "little")
        field_size = int.from_bytes(extra[offset + 2:offset + 4], "little")
        if field_id in seen_fields:
            raise WorkerOutputError("Worker output contains duplicate ZIP extra fields.")
        seen_fields.add(field_id)
        offset += 4
        if field_size > len(extra) - offset:
            raise WorkerOutputError("Worker output contains a malformed ZIP extra field.")
        if field_id in {_ASI_UNIX_EXTRA, _LEGACY_UNIX_EXTRA}:
            raise WorkerOutputError("Worker output contains unsupported legacy Unix metadata.")
        if field_id != _EXTENDED_TIMESTAMP_EXTRA:
            raise WorkerOutputError("Worker output contains an unsupported ZIP extra field.")
        if field_size < 1 or field_size > 13:
            raise WorkerOutputError("Worker output extended timestamp field has an invalid size.")
        flags = extra[offset]
        if flags & ~0x07 or field_size != 1 + 4 * (flags & 0x07).bit_count():
            raise WorkerOutputError("Worker output extended timestamp field is malformed.")
        offset += field_size


def _validate_zip_entry(info: zipfile.ZipInfo) -> tuple[str, bool]:
    original = getattr(info, "orig_filename", info.filename)
    if original != info.filename or "\x00" in original:
        raise WorkerOutputError("Worker output contains a NUL-truncated or ambiguous ZIP path.")
    is_directory = info.is_dir()
    canonical, _parts = _safe_archive_path(info.filename, directory=is_directory)
    if info.flag_bits & 0x1:
        raise WorkerOutputError("Encrypted worker output entries are not supported.")
    if info.external_attr & _FILE_ATTRIBUTE_REPARSE_POINT:
        raise WorkerOutputError("Worker output contains a reparse-point entry.")
    mode = (info.external_attr >> 16) & 0xFFFF
    file_type = stat.S_IFMT(mode)
    if is_directory:
        if file_type not in (0, stat.S_IFDIR):
            raise WorkerOutputError("Worker output directory entry has a conflicting special-file type.")
        if info.file_size != 0 or info.compress_size != 0:
            raise WorkerOutputError("Worker output directory entry unexpectedly contains data.")
    else:
        if file_type not in (0, stat.S_IFREG):
            raise WorkerOutputError("Worker output contains a symlink or special-file entry.")
    if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        raise WorkerOutputError("Worker output uses an unsupported compression method.")
    if info.file_size < 0 or info.file_size > MAX_OUTPUT_FILE_BYTES:
        raise WorkerOutputError("Worker output entry exceeds the per-file size limit.")
    if info.compress_size < 0:
        raise WorkerOutputError("Worker output compressed size is invalid.")
    if info.file_size and info.compress_size == 0:
        raise WorkerOutputError("Worker output has an invalid zero-byte compressed payload.")
    ratio = info.file_size / max(1, info.compress_size)
    if ratio > MAX_OUTPUT_COMPRESSION_RATIO:
        raise WorkerOutputError("Worker output exceeds the compression-ratio limit.")
    if info.comment:
        raise WorkerOutputError("Worker output per-entry comments are not supported.")
    _parse_extra_fields(info.extra)
    return canonical, is_directory


def _validate_local_record(bundle: zipfile.ZipFile, info: zipfile.ZipInfo) -> tuple[int, int]:
    """Validate local-header name/flags/extra fields and return its byte range."""
    fp = bundle.fp
    if fp is None or type(info.header_offset) is not int or info.header_offset < 0:
        raise WorkerOutputError("Worker output local ZIP header offset is invalid.")
    previous_position = fp.tell()
    try:
        fp.seek(info.header_offset)
        raw_header = fp.read(zipfile.sizeFileHeader)
        if len(raw_header) != zipfile.sizeFileHeader:
            raise WorkerOutputError("Worker output local ZIP header is truncated.")
        fields = struct.unpack(zipfile.structFileHeader, raw_header)
        if fields[0] != zipfile.stringFileHeader:
            raise WorkerOutputError("Worker output local ZIP header signature is invalid.")
        local_flags = fields[zipfile._FH_GENERAL_PURPOSE_FLAG_BITS]
        local_method = fields[zipfile._FH_COMPRESSION_METHOD]
        if local_flags != info.flag_bits or local_method != info.compress_type:
            raise WorkerOutputError("Worker output local and central ZIP headers disagree.")
        filename_size = fields[zipfile._FH_FILENAME_LENGTH]
        extra_size = fields[zipfile._FH_EXTRA_FIELD_LENGTH]
        if filename_size > MAX_OUTPUT_PATH_CHARS * 4 or extra_size > 4096:
            raise WorkerOutputError("Worker output local ZIP header metadata exceeds its limit.")
        filename_bytes = fp.read(filename_size)
        local_extra = fp.read(extra_size)
        if len(filename_bytes) != filename_size or len(local_extra) != extra_size:
            raise WorkerOutputError("Worker output local ZIP header metadata is truncated.")
        encoding = "utf-8" if local_flags & 0x800 else (bundle.metadata_encoding or "cp437")
        try:
            local_name = filename_bytes.decode(encoding, errors="strict")
        except (LookupError, UnicodeDecodeError) as exc:
            raise WorkerOutputError("Worker output local ZIP filename encoding is invalid.") from exc
        if local_name != getattr(info, "orig_filename", info.filename):
            raise WorkerOutputError("Worker output local and central ZIP filenames disagree.")
        _parse_extra_fields(local_extra)

        local_crc = fields[zipfile._FH_CRC]
        local_compressed = fields[zipfile._FH_COMPRESSED_SIZE]
        local_uncompressed = fields[zipfile._FH_UNCOMPRESSED_SIZE]
        uses_descriptor = bool(local_flags & 0x08)
        if uses_descriptor:
            if (local_crc not in (0, info.CRC)
                    or local_compressed not in (0, info.compress_size)
                    or local_uncompressed not in (0, info.file_size)):
                raise WorkerOutputError("Worker output data-descriptor local sizes conflict with the central directory.")
        elif (local_crc != info.CRC or local_compressed != info.compress_size
                or local_uncompressed != info.file_size):
            raise WorkerOutputError("Worker output local sizes or CRC disagree with the central directory.")

        data_start = info.header_offset + zipfile.sizeFileHeader + filename_size + extra_size
        data_end = data_start + info.compress_size
        if data_end > bundle.start_dir:
            raise WorkerOutputError("Worker output compressed data overlaps the central directory.")
        record_end = data_end
        if uses_descriptor:
            fp.seek(data_end)
            descriptor = fp.read(16)
            candidates = []
            if len(descriptor) >= 12:
                candidates.append((12, struct.unpack_from("<LLL", descriptor, 0)))
            if len(descriptor) >= 16 and descriptor[:4] == b"PK\x07\x08":
                candidates.insert(0, (16, struct.unpack_from("<LLL", descriptor, 4)))
            matching = [
                length for length, values in candidates
                if values == (info.CRC, info.compress_size, info.file_size)
            ]
            if not matching:
                raise WorkerOutputError("Worker output data descriptor is missing or inconsistent.")
            record_end += matching[0]
        if record_end > bundle.start_dir:
            raise WorkerOutputError("Worker output local record overlaps the central directory.")
        return info.header_offset, record_end
    except OSError as exc:
        raise WorkerOutputError("Worker output local ZIP record could not be read safely.") from exc
    finally:
        fp.seek(previous_position)


def _validate_archive_end(archive: bytes, infos: list[zipfile.ZipInfo]) -> None:
    """Reject self-extracting prefixes, multi-disk records and trailing polyglot bytes."""
    minimum = max(0, len(archive) - (22 + 0xFFFF))
    eocd_offset = archive.rfind(b"PK\x05\x06", minimum)
    if eocd_offset < 0 or eocd_offset + 22 > len(archive):
        raise WorkerOutputError("Worker output ZIP end record is missing or truncated.")
    try:
        signature, disk_number, central_disk, entries_on_disk, total_entries, central_size, central_offset, comment_size = struct.unpack_from(
            "<4s4H2LH", archive, eocd_offset
        )
    except struct.error as exc:
        raise WorkerOutputError("Worker output ZIP end record is malformed.") from exc
    if signature != b"PK\x05\x06" or comment_size != 0 or eocd_offset + 22 + comment_size != len(archive):
        raise WorkerOutputError("Worker output ZIP contains comments or trailing data.")
    if (disk_number != 0 or central_disk != 0 or entries_on_disk != total_entries
            or total_entries != len(infos) or central_offset + central_size != eocd_offset
            or 0xFFFF in (entries_on_disk, total_entries)
            or 0xFFFFFFFF in (central_size, central_offset)):
        raise WorkerOutputError("Worker output ZIP uses unsupported multi-disk or ZIP64 metadata.")
    if not infos or min(info.header_offset for info in infos) != 0:
        raise WorkerOutputError("Worker output ZIP contains an executable prefix or missing local header.")


def _validate_request(request: WorkerOutputRequest, receipt: WorkerOutputReceipt) -> tuple[ExpectedOutputFile, ...]:
    if not isinstance(request, WorkerOutputRequest) or not isinstance(receipt, WorkerOutputReceipt):
        raise WorkerOutputError("Worker output request and receipt are required.")
    if not isinstance(request.run_id, str) or not _RUN_ID.fullmatch(request.run_id):
        raise WorkerOutputError("Expected worker run identity is invalid.")
    if not isinstance(request.nonce, str) or not _NONCE.fullmatch(request.nonce):
        raise WorkerOutputError("Expected worker run nonce must be 256-bit lowercase hexadecimal.")
    if not isinstance(request.manifest_sha256, str) or not _SHA256.fullmatch(request.manifest_sha256):
        raise WorkerOutputError("Expected project manifest digest is invalid.")
    if receipt.run_id != request.run_id:
        raise WorkerOutputError("Worker output receipt belongs to a different run.")
    if not isinstance(receipt.nonce, str) or not secrets.compare_digest(receipt.nonce, request.nonce):
        raise WorkerOutputError("Worker output receipt nonce does not match the active run.")
    if receipt.manifest_sha256 != request.manifest_sha256:
        raise WorkerOutputError("Worker output receipt is bound to a different project manifest.")
    if not isinstance(receipt.archive_sha256, str) or not _SHA256.fullmatch(receipt.archive_sha256):
        raise WorkerOutputError("Worker output archive digest in receipt is invalid.")
    if type(receipt.archive_size_bytes) is not int or not 1 <= receipt.archive_size_bytes <= MAX_OUTPUT_ARCHIVE_BYTES:
        raise WorkerOutputError("Worker output archive size in receipt is invalid.")
    return _validate_expected_files(request.expected_files)


def verify_worker_output_archive(
    archive: bytes,
    request: WorkerOutputRequest,
    receipt: WorkerOutputReceipt,
) -> VerifiedWorkerOutput:
    """Verify run binding and every declared ZIP byte without extracting to disk.

    The receipt must come from a separately authenticated host/guest channel.
    A nonce and digest provide replay/corruption binding, not sender identity.
    """
    expected_files = _validate_request(request, receipt)
    if not isinstance(archive, bytes) or not 1 <= len(archive) <= MAX_OUTPUT_ARCHIVE_BYTES:
        raise WorkerOutputError("Worker output archive is missing or exceeds its size limit.")
    archive_digest = sha256(archive).hexdigest()
    if len(archive) != receipt.archive_size_bytes or not secrets.compare_digest(
        archive_digest, receipt.archive_sha256
    ):
        raise WorkerOutputError("Worker output archive bytes do not match the receipt metadata.")

    expected_by_path = {item.path: item for item in expected_files}
    expected_directories = {
        "/".join(item.path.split("/")[:depth])
        for item in expected_files
        for depth in range(1, len(item.path.split("/")))
    }
    observed: dict[str, tuple[str, bool]] = {}
    seen_files: set[str] = set()
    total_uncompressed = 0
    try:
        with zipfile.ZipFile(io.BytesIO(archive), mode="r") as bundle:
            if bundle.comment:
                raise WorkerOutputError("Worker output archive comments are not supported.")
            infos = bundle.infolist()
            if not 1 <= len(infos) <= MAX_OUTPUT_ENTRIES:
                raise WorkerOutputError("Worker output archive entry count is invalid or exceeds its limit.")
            _validate_archive_end(archive, infos)
            local_ranges = []
            for info in infos:
                local_ranges.append(_validate_local_record(bundle, info))
            ordered_ranges = sorted(local_ranges)
            expected_offset = 0
            for start_offset, end_offset in ordered_ranges:
                if start_offset != expected_offset:
                    raise WorkerOutputError("Worker output ZIP contains overlapping or unreferenced local-record bytes.")
                expected_offset = end_offset
            if expected_offset != bundle.start_dir:
                raise WorkerOutputError("Worker output ZIP contains unreferenced bytes before the central directory.")
            for info in infos:
                canonical, is_directory = _validate_zip_entry(info)
                prior = observed.get(canonical)
                exact_path = info.filename[:-1] if is_directory else info.filename
                if prior is not None:
                    raise WorkerOutputError("Worker output contains duplicate or case/Unicode-colliding paths.")
                observed[canonical] = (exact_path, is_directory)
                parts = exact_path.split("/")
                for depth in range(1, len(parts)):
                    ancestor = "/".join(parts[:depth])
                    ancestor_key = "/".join(unicodedata.normalize("NFC", part).casefold() for part in parts[:depth])
                    ancestor_observed = observed.get(ancestor_key)
                    if ancestor_observed is not None and not ancestor_observed[1]:
                        raise WorkerOutputError("Worker output file is also used as a parent directory.")
                if not is_directory and any(key.startswith(canonical + "/") for key in observed):
                    raise WorkerOutputError("Worker output file conflicts with an existing descendant path.")
                if is_directory:
                    if exact_path not in expected_directories:
                        raise WorkerOutputError("Worker output contains an undeclared directory.")
                    continue
                expected = expected_by_path.get(exact_path)
                if expected is None:
                    raise WorkerOutputError("Worker output contains an undeclared file.")
                if info.file_size != expected.size_bytes:
                    raise WorkerOutputError("Worker output file size differs from the declared output.")
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_OUTPUT_TOTAL_BYTES:
                    raise WorkerOutputError("Worker output archive exceeds the aggregate uncompressed size limit.")
                digest = sha256()
                actual_size = 0
                with bundle.open(info, "r") as source:
                    while True:
                        chunk = source.read(64 * 1024)
                        if not chunk:
                            break
                        actual_size += len(chunk)
                        if actual_size > expected.size_bytes or actual_size > MAX_OUTPUT_FILE_BYTES:
                            raise WorkerOutputError("Worker output expanded beyond its declared size.")
                        digest.update(chunk)
                if actual_size != expected.size_bytes or digest.hexdigest() != expected.sha256:
                    raise WorkerOutputError("Worker output file bytes do not match the declared SHA-256 and size.")
                seen_files.add(exact_path)
    except WorkerOutputError:
        raise
    except (
        zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError,
        EOFError, zlib.error, OSError, ValueError, struct.error, OverflowError,
    ) as exc:
        raise WorkerOutputError("Worker output is not a valid, fully readable supported ZIP archive.") from exc

    if seen_files != set(expected_by_path):
        raise WorkerOutputError("Worker output archive is missing one or more declared files.")
    return VerifiedWorkerOutput(
        run_id=request.run_id,
        manifest_sha256=request.manifest_sha256,
        archive_sha256=archive_digest,
        archive_size_bytes=len(archive),
        files=expected_files,
    )
