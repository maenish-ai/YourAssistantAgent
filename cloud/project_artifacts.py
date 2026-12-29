"""Build and verify a real, offline ZIP project without executing user code.

This is a deterministic starter-project exporter, not an autonomous coding model.
"""
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path


class InvalidProject(ValueError):
    pass


def validate_files(files):
    if not isinstance(files, dict) or not 1 <= len(files) <= 100:
        raise InvalidProject("Expected 1-100 files")
    total = 0
    clean = {}
    for name, data in files.items():
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", name):
            raise InvalidProject("Unsafe project path")
        if any(part in (".", "..") for part in name.split("/")) or len(name) > 180:
            raise InvalidProject("Unsafe project path")
        if not isinstance(data, (str, bytes)):
            raise InvalidProject("File content must be text or bytes")
        encoded = data.encode("utf-8") if isinstance(data, str) else data
        total += len(encoded)
        if total > 5 * 1024 * 1024:
            raise InvalidProject("Project too large")
        clean[name] = encoded
    return clean


def build_project_zip(files, destination):
    """Produce deterministic ZIP, verify its members, and return evidence."""
    clean = validate_files(files)
    destination = Path(destination)
    if destination.is_symlink():
        raise InvalidProject("Unsafe destination")
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(clean.items()):
            info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    blob = output.getvalue()
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        if archive.testzip() is not None or set(archive.namelist()) != set(clean):
            raise InvalidProject("ZIP verification failed")
        for name, data in clean.items():
            if archive.read(name) != data:
                raise InvalidProject("ZIP content mismatch")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(blob)
    return {"path": str(destination), "files": len(clean), "bytes": len(blob),
            "sha256": hashlib.sha256(blob).hexdigest()}


def starter_project(name, destination):
    """Export a small runnable Python project; does not invoke an LLM."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}", name):
        raise InvalidProject("Invalid project name")
    files = {
        "README.md": f"# {name}\n\nOffline Python starter project.\n\nRun: python main.py\nTest: python -m unittest discover -s tests\n",
        "main.py": "def greet(name='world'):\n    return f'Hello, {name}!'\n\nif __name__ == '__main__':\n    print(greet())\n",
        "tests/test_main.py": "import unittest\nfrom main import greet\n\nclass TestGreet(unittest.TestCase):\n    def test_greet(self):\n        self.assertEqual(greet('agent'), 'Hello, agent!')\n",
    }
    return build_project_zip(files, destination)
