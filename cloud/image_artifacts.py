"""Validate generated image artifacts before claiming a task completed.

No network calls or paid services. Accept only real, distinct PNG/JPEG/WebP files.
"""
import hashlib
import imghdr
from pathlib import Path


class InvalidImageArtifacts(ValueError):
    pass


def verify_images(paths, expected_count=3, max_bytes=20 * 1024 * 1024):
    paths = list(paths)
    if len(paths) != expected_count:
        raise InvalidImageArtifacts(f"Expected {expected_count} images, received {len(paths)}")
    checked = []
    fingerprints = set()
    for raw_path in paths:
        path = Path(raw_path)
        if not path.is_file() or path.is_symlink():
            raise InvalidImageArtifacts("Missing image or unsafe symlink")
        size = path.stat().st_size
        if size < 32 or size > max_bytes:
            raise InvalidImageArtifacts("Invalid image size")
        data = path.read_bytes()
        kind = imghdr.what(None, data)
        if kind not in {"png", "jpeg", "webp"}:
            raise InvalidImageArtifacts("Unsupported or invalid image encoding")
        digest = hashlib.sha256(data).hexdigest()
        if digest in fingerprints:
            raise InvalidImageArtifacts("Duplicate image")
        fingerprints.add(digest)
        checked.append({"path": str(path), "format": kind, "bytes": size, "sha256": digest})
    return checked
