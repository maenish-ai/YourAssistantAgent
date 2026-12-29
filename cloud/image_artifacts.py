"""Validate actual, distinct image files before reporting delivery success.

PNG is structurally checked with CRCs and decompressed scanline size. JPEG and
WebP use a signature gate only; they require decoder validation downstream.
"""
import hashlib
import struct
import zlib
from pathlib import Path


class InvalidImageArtifacts(ValueError):
    pass


def valid_png(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False
    pos, width, height, depth, color, compressed = 8, 0, 0, 0, 0, bytearray()
    seen_ihdr = seen_idat = seen_iend = False
    while pos + 12 <= len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        if length > 20 * 1024 * 1024 or pos + 12 + length > len(data):
            return False
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        crc = struct.unpack_from(">I", data, pos + 8 + length)[0]
        if zlib.crc32(kind + payload) != crc:
            return False
        pos += 12 + length
        if kind == b"IHDR":
            if seen_ihdr or length != 13 or pos != 33:
                return False
            width, height, depth, color, compression, filtering, interlace = struct.unpack(">IIBBBBB", payload)
            if not (0 < width <= 8192 and 0 < height <= 8192):
                return False
            if (depth, color) != (8, 6) or compression or filtering or interlace:
                return False  # Conservative RGBA8 non-interlaced subset.
            seen_ihdr = True
        elif kind == b"IDAT":
            if not seen_ihdr or seen_iend:
                return False
            seen_idat = True
            compressed.extend(payload)
        elif kind == b"IEND":
            if not seen_idat or length or pos != len(data):
                return False
            seen_iend = True
            break
    if not seen_iend:
        return False
    try:
        decoder = zlib.decompressobj()
        expected = height * (1 + width * 4)
        output = decoder.decompress(bytes(compressed), expected + 1)
        output += decoder.flush(expected + 1 - len(output))
        if len(output) != expected or not decoder.eof or decoder.unused_data:
            return False
        stride = 1 + width * 4
        return all(output[row * stride] <= 4 for row in range(height))
    except (zlib.error, ValueError):
        return False


def detect_format(data):
    if valid_png(data):
        return "png"
    if data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        return "jpeg"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP" and len(data) >= 20:
        return "webp"
    return None


def verify_images(paths, expected_count=3, max_bytes=20 * 1024 * 1024):
    paths = list(paths)
    if len(paths) != expected_count:
        raise InvalidImageArtifacts(f"Expected {expected_count} images, received {len(paths)}")
    checked, fingerprints = [], set()
    for raw_path in paths:
        path = Path(raw_path)
        if not path.is_file() or path.is_symlink():
            raise InvalidImageArtifacts("Missing image or unsafe symlink")
        size = path.stat().st_size
        if size < 32 or size > max_bytes:
            raise InvalidImageArtifacts("Invalid image size")
        data = path.read_bytes()
        kind = detect_format(data)
        if kind not in {"png", "jpeg", "webp"}:
            raise InvalidImageArtifacts("Unsupported or invalid image encoding")
        digest = hashlib.sha256(data).hexdigest()
        if digest in fingerprints:
            raise InvalidImageArtifacts("Duplicate image")
        fingerprints.add(digest)
        checked.append({"path": str(path), "format": kind, "bytes": size, "sha256": digest})
    return checked
