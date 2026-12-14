"""Compare a fresh GitHub artifact download with the actual build outputs."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path


def digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file() or path.stat().st_size == 0:
        raise ValueError("Expected a nonempty regular build file")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(original: Path, downloaded: Path) -> tuple[str, str]:
    if downloaded.is_symlink() or not downloaded.is_dir():
        raise ValueError("Missing download directory")
    if original.is_dir():
        installers = list(original.glob("*.exe"))
        if len(installers) != 1:
            raise ValueError("Expected exactly one Windows installer")
        target = installers[0]
        checksum = target.with_name(target.name + ".sha256.txt")
        files = [target, checksum]
    elif original.suffix == ".apk":
        target = original
        files = [target]
    else:
        raise ValueError("Unsupported build output")
    if {f.name for f in downloaded.iterdir()} != {f.name for f in files}:
        raise ValueError("Downloaded file set differs from build")
    expected = {}
    for source in files:
        copy = downloaded / source.name
        expected[source] = digest(source)
        if digest(copy) != expected[source] or source.samefile(copy):
            raise ValueError("Artifact round-trip mismatch")
    if len(files) == 2:
        if checksum.stat().st_size > 1024 or checksum.read_text(encoding="utf-8-sig").rstrip("\r\n") != (
            expected[target] + "  " + target.name
        ):
            raise ValueError("Installer checksum manifest mismatch")
    return target.name, expected[target]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("downloaded", type=Path)
    args = parser.parse_args()
    name, sha = verify(args.original, args.downloaded)
    print(f"Verified {name} SHA256 {sha}")
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            summary.write(f"Verified downloaded file `{name}` SHA256 `{sha}`\n")
