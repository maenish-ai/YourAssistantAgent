"""Atomic, private artifact storage for an authenticated single-owner agent.

The caller must authenticate before using this store. This module never exposes
an unauthenticated HTTP route and does not create or generate media.
"""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

ID_PATTERN = re.compile(r"[a-f0-9-]{36}\Z")
KINDS = {"image", "video", "project"}
SUFFIXES = {".png": "image", ".jpg": "image", ".jpeg": "image",
            ".webp": "image", ".mp4": "video", ".zip": "project"}


class ArtifactError(ValueError):
    pass


def _safe_id(value):
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ArtifactError("Invalid job identifier")
    return value


class ArtifactStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.root.is_dir():
            raise ArtifactError("Invalid artifact root")

    def _directory(self, job_id):
        _safe_id(job_id)
        directory = self.root / job_id
        if directory.is_symlink():
            raise ArtifactError("Unsafe job directory")
        return directory

    def save(self, job_id, filename, payload, kind):
        """Store bytes under a generated digest name; reject unsupported kinds."""
        directory = self._directory(job_id)
        if kind not in KINDS or not isinstance(payload, bytes) or not payload:
            raise ArtifactError("Invalid artifact kind or payload")
        if not isinstance(filename, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", filename):
            raise ArtifactError("Unsafe filename")
        extension = Path(filename).suffix.lower()
        if SUFFIXES.get(extension) != kind:
            raise ArtifactError("Extension does not match artifact kind")
        if len(payload) > 20 * 1024 * 1024:
            raise ArtifactError("Artifact exceeds size limit")
        digest = hashlib.sha256(payload).hexdigest()
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        stored_name = digest + extension
        target = directory / stored_name
        if target.is_symlink():
            raise ArtifactError("Unsafe artifact target")
        if not target.exists():
            fd, temp_name = tempfile.mkstemp(prefix=".artifact-", dir=directory)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.chmod(temp_name, 0o600)
                os.replace(temp_name, target)
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)
        return {"job_id": job_id, "name": stored_name, "kind": kind,
                "bytes": len(payload), "sha256": digest}

    def read(self, job_id, name):
        directory = self._directory(job_id)
        if not isinstance(name, str) or not re.fullmatch(r"[a-f0-9]{64}\.(?:png|jpg|jpeg|webp|mp4|zip)", name):
            raise ArtifactError("Invalid stored name")
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 20 * 1024 * 1024:
            raise ArtifactError("Missing or unsafe artifact")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != name.split(".")[0]:
            raise ArtifactError("Artifact integrity mismatch")
        return data

    def manifest(self, job_id):
        directory = self._directory(job_id)
        if not directory.exists():
            return []
        result = []
        for path in sorted(directory.iterdir()):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 20 * 1024 * 1024:
                continue
            try:
                data = self.read(job_id, path.name)
            except ArtifactError:
                continue
            result.append({"name": path.name, "bytes": len(data),
                           "sha256": path.name.split(".")[0],
                           "kind": SUFFIXES[path.suffix]})
        return result
