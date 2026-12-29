"""Owner-operated delivery of inert F1 ZIPs into a trusted local directory.

The ledger is local recovery metadata. It is neither a worker trust anchor nor
authorization to execute, install, sign or publish generated code.
"""
from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat
import tempfile

from .contract import BuildState, ProjectManifest, transition_build_state
from .generator import generate_project


@dataclass(frozen=True)
class SourcePreview:
    request_id: str
    destination: Path
    manifest_sha256: str
    archive_sha256: str
    size: int


def _prepare(manifest: ProjectManifest, directory: Path):
    root = directory.resolve(strict=True)
    metadata = root.stat()
    if not stat.S_ISDIR(metadata.st_mode):
        raise NotADirectoryError(root)
    project = generate_project(manifest)
    archive = project.source_archive
    destination = root / (project.project_id + "-source.zip")
    identity = json.dumps(
        ["source-delivery-v1", str(destination), metadata.st_dev, metadata.st_ino,
         project.manifest_sha256, archive.sha256],
        separators=(",", ":"),
    ).encode("ascii")
    preview = SourcePreview(sha256(identity).hexdigest(), destination,
                            project.manifest_sha256, archive.sha256, len(archive.data))
    return preview, archive.data


def preview_source(manifest: ProjectManifest, directory: Path) -> SourcePreview:
    """No ledger or destination writes until a local owner approves the preview."""
    return _prepare(manifest, directory)[0]


def _publish(destination, data):
    # Linking a fully flushed file never replaces an existing destination.
    # Unsupported filesystems fail closed. Never fall back to a replacing rename.
    descriptor, temporary = tempfile.mkstemp(dir=destination.parent, suffix=".part")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _matches(preview):
    path = preview.destination
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or before.st_size != preview.size:
            return False
        flags = (os.O_RDONLY | getattr(os, "O_BINARY", 0) |
                 getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(os.open(path, flags), "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not os.path.samestat(before, opened):
                return False
            data = stream.read(preview.size + 1)
            after = os.fstat(stream.fileno())
            current = path.lstat()
        return (len(data) == preview.size and sha256(data).hexdigest() == preview.archive_sha256
                and all(os.path.samestat(before, item) and item.st_size == before.st_size
                        and item.st_mtime_ns == before.st_mtime_ns and item.st_ctime_ns == before.st_ctime_ns
                        for item in (opened, after, current)))
    except OSError:
        return False


def _record(db, key, current, target):
    transition_build_state(current, target)
    db.execute("INSERT INTO source_events(request_id,state) VALUES(?,?)", (key, target.value))


def _history(db, key):
    current = BuildState.DRAFT
    stages = []
    for row in db.execute("SELECT state FROM source_events WHERE request_id=? ORDER BY seq LIMIT ?",
                          (key, len(BuildState) + 1)):
        current = transition_build_state(current, BuildState(row[0]))
        stages.append(current)
    return tuple(stages)


def _latest(db, key):
    stages = _history(db, key)
    return stages[-1] if stages else None


def source_history(preview: SourcePreview, ledger: Path) -> tuple[BuildState, ...]:
    """Read historical stages only. Never open the output or settle a lost receipt."""
    if ledger.is_symlink():
        raise ValueError("Expected a private source ledger")
    if not ledger.exists():
        return ()
    with closing(sqlite3.connect(ledger.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        return _history(db, preview.request_id)


def deliver_source(manifest: ProjectManifest, directory: Path, ledger: Path, *,
                   approved_id: str, reconcile: bool = False) -> BuildState:
    """Claim once. Only explicit, read-only reconciliation can settle a lost receipt.

    The caller owns the approval UI and supplies a private, trusted ledger path.
    Repeating a request never recreates an absent or modified destination.
    """
    preview, data = _prepare(manifest, directory)
    key = preview.request_id
    if type(approved_id) is not str or approved_id != key or type(reconcile) is not bool:
        raise ValueError("Source delivery requires approval for this exact preview")
    if ledger.is_symlink() or ledger.resolve() == preview.destination:
        raise ValueError("Use a separate private ledger")
    if reconcile and not ledger.is_file():
        raise ValueError("No source delivery to reconcile")

    with closing(sqlite3.connect(ledger, timeout=5)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS source_events(
                seq INTEGER PRIMARY KEY, request_id TEXT NOT NULL, state TEXT NOT NULL,
                recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(request_id,state))""")
            state = _latest(db, key)
            if state is None:
                if reconcile:
                    raise ValueError("No source delivery to reconcile")
                if os.path.lexists(preview.destination):
                    raise FileExistsError(preview.destination)
                state = BuildState.DRAFT
                for target in (BuildState.VALIDATED, BuildState.AWAITING_APPROVAL,
                               BuildState.QUEUED, BuildState.RUNNING):
                    _record(db, key, state, target)
                    state = target
            elif state == BuildState.SUCCEEDED:
                if not _matches(preview):
                    raise ValueError("Delivered ZIP missing or changed. No write attempted.")
                return state
            elif not reconcile:
                return state
            elif state in (BuildState.RUNNING, BuildState.VERIFYING, BuildState.NEEDS_RECONCILIATION):
                if not _matches(preview):
                    raise ValueError("Cannot confirm the expected ZIP. No write attempted.")
                if state != BuildState.NEEDS_RECONCILIATION:
                    _record(db, key, state, BuildState.NEEDS_RECONCILIATION)
                _record(db, key, BuildState.NEEDS_RECONCILIATION, BuildState.SUCCEEDED)
                return BuildState.SUCCEEDED
            else:
                raise ValueError("Unexpected source delivery state")

        # The durable claim precedes the only external write.
        try:
            _publish(preview.destination, data)
        except OSError:
            with db:
                db.execute("BEGIN IMMEDIATE")
                if _latest(db, key) == BuildState.RUNNING:
                    _record(db, key, BuildState.RUNNING, BuildState.NEEDS_RECONCILIATION)
            raise
        with db:
            db.execute("BEGIN IMMEDIATE")
            current = _latest(db, key)
            if current != BuildState.RUNNING:
                return current
            _record(db, key, current, BuildState.VERIFYING)
            result = BuildState.SUCCEEDED if _matches(preview) else BuildState.NEEDS_RECONCILIATION
            _record(db, key, BuildState.VERIFYING, result)
            return result
