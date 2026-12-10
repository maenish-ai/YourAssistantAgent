"""No-overwrite quarantine publication for authenticated worker ZIP outputs.

POSIX uses no-follow directory-relative operations. Windows uses a native
CreateFileW/handle-based implementation with owner-only ACL checks and an
atomic no-replace rename. Neither path extracts or executes an archive.
"""
from __future__ import annotations

from dataclasses import dataclass
import errno
import hashlib
import os
from pathlib import Path
import stat

from .worker_channel import AuthenticatedVerifiedWorkerOutput, _VERIFIED_OUTPUT_MARKER
from .worker_output import MAX_OUTPUT_ARCHIVE_BYTES
from .worker_run_anchor import (
    WorkerRunAnchorError,
    WorkerRunReceiptAnchor,
    WorkerRunReceiptState,
    begin_worker_output_publication,
    mark_worker_output_published,
)

_CHUNK_SIZE = 1024 * 1024


class WorkerArtifactPublishError(RuntimeError):
    """Worker artifact could not be safely quarantined or reconciled."""


@dataclass(frozen=True)
class PublishedWorkerArtifact:
    artifact_id: str
    path: Path
    sha256: str
    size_bytes: int
    state: WorkerRunReceiptState
    newly_written: bool


def _artifact_id(output: AuthenticatedVerifiedWorkerOutput) -> str:
    return f"yaa-{output.nonce_sha256[:32]}-{output.output.archive_sha256[:16]}"


def _open_quarantine_root(root: str | os.PathLike[str]) -> int:
    """Open an existing absolute POSIX directory without following symlinks."""
    if os.name != "posix":
        raise WorkerArtifactPublishError("Native no-follow quarantine publication is unavailable on this platform.")
    if (not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY")
            or os.open not in os.supports_dir_fd or os.link not in os.supports_dir_fd):
        raise WorkerArtifactPublishError("This POSIX platform lacks required no-follow directory-relative APIs.")
    try:
        raw = os.fspath(root)
    except TypeError as exc:
        raise WorkerArtifactPublishError("Quarantine root must be a filesystem path.") from exc
    if not isinstance(raw, str) or not raw or not os.path.isabs(raw) or "\x00" in raw:
        raise WorkerArtifactPublishError("Quarantine root must be an absolute path.")
    parts = Path(raw).parts
    if not parts or parts[0] != "/" or any(part in {".", ".."} for part in parts[1:]):
        raise WorkerArtifactPublishError("Quarantine root path is not canonical.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = -1
    try:
        fd = os.open("/", flags)
        for component in parts[1:]:
            next_fd = os.open(component, flags, dir_fd=fd)
            os.close(fd)
            fd = next_fd
        info = os.fstat(fd)
        if not stat.S_ISDIR(info.st_mode):
            raise WorkerArtifactPublishError("Quarantine root is not a directory.")
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            raise WorkerArtifactPublishError("Quarantine root must be owned by the current user and inaccessible to group/others.")
        return fd
    except WorkerArtifactPublishError:
        if fd >= 0:
            os.close(fd)
        raise
    except OSError as exc:
        if fd >= 0:
            os.close(fd)
        raise WorkerArtifactPublishError("Quarantine root could not be opened without following links.") from exc


def _hash_existing(fd: int, expected_size: int, expected_sha256: str, *, allowed_links: tuple[int, ...] = (1,)) -> bool:
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink not in allowed_links
            or info.st_uid != os.geteuid() or info.st_size != expected_size
            or info.st_mode & 0o077):
        return False
    digest = hashlib.sha256()
    total = 0
    while True:
        block = os.read(fd, _CHUNK_SIZE)
        if not block:
            break
        total += len(block)
        if total > expected_size:
            return False
        digest.update(block)
    return total == expected_size and digest.hexdigest() == expected_sha256


def _existing_matches(root_fd: int, name: str, size: int, digest: str, *, allowed_links: tuple[int, ...] = (1,)) -> bool:
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(name, flags, dir_fd=root_fd)
    except FileNotFoundError:
        return False
    except OSError as exc:
        if exc.errno in {errno.ELOOP, errno.EACCES, errno.EPERM}:
            raise WorkerArtifactPublishError("A conflicting or unsafe quarantine entry already exists.") from exc
        raise WorkerArtifactPublishError("Existing quarantine artifact could not be inspected safely.") from exc
    try:
        return _hash_existing(fd, size, digest, allowed_links=allowed_links)
    finally:
        os.close(fd)


def _same_inode(root_fd: int, left_name: str, right_name: str) -> bool:
    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    left = right = -1
    try:
        left = os.open(left_name, flags, dir_fd=root_fd)
        right = os.open(right_name, flags, dir_fd=root_fd)
        a, b = os.fstat(left), os.fstat(right)
        return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)
    except OSError:
        return False
    finally:
        if left >= 0:
            os.close(left)
        if right >= 0:
            os.close(right)


def _prepare_temp(root_fd: int, name: str, data: bytes, expected_sha256: str) -> None:
    """Create a deterministic pending inode or verify one left by a crash."""
    flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    fd = -1
    created = False
    try:
        try:
            fd = os.open(name, flags, 0o600, dir_fd=root_fd)
            created = True
        except FileExistsError:
            read_flags = os.O_RDWR | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
            fd = os.open(name, read_flags, dir_fd=root_fd)
            if not _hash_existing(fd, len(data), expected_sha256, allowed_links=(1, 2)):
                raise WorkerArtifactPublishError("A stale or conflicting pending quarantine file exists; it was not overwritten.")
            return

        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
            raise WorkerArtifactPublishError("Temporary quarantine file failed identity checks.")
        view = memoryview(data)
        offset = 0
        while offset < len(view):
            written = os.write(fd, view[offset:offset + _CHUNK_SIZE])
            if written <= 0:
                raise WorkerArtifactPublishError("Quarantine write made no forward progress.")
            offset += written
        os.fsync(fd)
        os.lseek(fd, 0, os.SEEK_SET)
        verify = hashlib.sha256()
        while True:
            block = os.read(fd, _CHUNK_SIZE)
            if not block:
                break
            verify.update(block)
        if verify.hexdigest() != expected_sha256:
            raise WorkerArtifactPublishError("Temporary quarantine artifact failed SHA-256 verification.")
        after = os.fstat(fd)
        if (after.st_dev, after.st_ino, after.st_size, after.st_nlink) != (info.st_dev, info.st_ino, len(data), 1):
            raise WorkerArtifactPublishError("Temporary quarantine artifact identity changed during verification.")
    except OSError as exc:
        raise WorkerArtifactPublishError("Worker artifact could not be written safely to quarantine.") from exc
    except Exception:
        if created:
            try:
                os.unlink(name, dir_fd=root_fd)
            except FileNotFoundError:
                pass
        raise
    finally:
        if fd >= 0:
            os.close(fd)


def publish_authenticated_worker_output(
    output: AuthenticatedVerifiedWorkerOutput,
    archive: bytes,
    *,
    quarantine_root: str | os.PathLike[str],
    anchor: WorkerRunReceiptAnchor,
) -> PublishedWorkerArtifact:
    """Quarantine exact authenticated archive bytes without extracting them."""
    if (not isinstance(output, AuthenticatedVerifiedWorkerOutput)
            or output._verification_marker is not _VERIFIED_OUTPUT_MARKER):
        raise WorkerArtifactPublishError("A verifier-produced authenticated worker output is required.")
    if not isinstance(archive, bytes) or not 1 <= len(archive) <= MAX_OUTPUT_ARCHIVE_BYTES:
        raise WorkerArtifactPublishError("Worker archive bytes are missing or outside the size limit.")
    expected_size = output.output.archive_size_bytes
    expected_digest = output.output.archive_sha256
    if len(archive) != expected_size or hashlib.sha256(archive).hexdigest() != expected_digest:
        raise WorkerArtifactPublishError("Worker archive bytes differ from the authenticated receipt.")

    artifact_id = _artifact_id(output)
    if os.name == "nt":
        from .worker_artifact_publisher_windows import publish_windows_authenticated_worker_output

        return publish_windows_authenticated_worker_output(
            output, archive, quarantine_root=quarantine_root, anchor=anchor,
            artifact_id=artifact_id,
        )
    if os.name != "posix":
        raise WorkerArtifactPublishError("Native no-follow quarantine publication is unavailable on this platform.")
    final_name = artifact_id + ".zip"
    root_fd = _open_quarantine_root(quarantine_root)
    try:
        try:
            state = begin_worker_output_publication(output, anchor=anchor, artifact_id=artifact_id)
        except WorkerRunAnchorError as exc:
            raise WorkerArtifactPublishError("Independent publication anchor is unavailable or inconsistent.") from exc
        if state.phase == "published":
            if not _existing_matches(root_fd, final_name, expected_size, expected_digest):
                raise WorkerArtifactPublishError("Anchor says artifact is published but exact bytes are absent or changed.")
            return PublishedWorkerArtifact(artifact_id, Path(quarantine_root) / final_name, expected_digest, expected_size, state, False)

        newly_written = False
        if not _existing_matches(root_fd, final_name, expected_size, expected_digest):
            temp_name = f".pending-{artifact_id}.part"
            _prepare_temp(root_fd, temp_name, archive, expected_digest)
            try:
                try:
                    os.link(temp_name, final_name, src_dir_fd=root_fd, dst_dir_fd=root_fd, follow_symlinks=False)
                    newly_written = True
                except FileExistsError:
                    final_matches = _existing_matches(root_fd, final_name, expected_size, expected_digest, allowed_links=(1, 2))
                    if not final_matches:
                        raise WorkerArtifactPublishError("A conflicting final quarantine artifact already exists; it was not overwritten.")
                    if (not _existing_matches(root_fd, final_name, expected_size, expected_digest)
                            and not _same_inode(root_fd, temp_name, final_name)):
                        raise WorkerArtifactPublishError("Final artifact has an unexplained hard link; publication stopped.")
            except OSError as exc:
                raise WorkerArtifactPublishError("Atomic no-overwrite publication is unavailable on this filesystem.") from exc
            finally:
                try:
                    os.unlink(temp_name, dir_fd=root_fd)
                except FileNotFoundError:
                    pass
            os.fsync(root_fd)

        if not _existing_matches(root_fd, final_name, expected_size, expected_digest):
            raise WorkerArtifactPublishError("Final quarantine artifact failed no-follow SHA-256 verification.")
        try:
            final_state = mark_worker_output_published(
                output, anchor=anchor, artifact_id=artifact_id, actual_sha256=expected_digest
            )
        except WorkerRunAnchorError as exc:
            raise WorkerArtifactPublishError("Artifact is quarantined but publication-anchor completion needs reconciliation.") from exc
        return PublishedWorkerArtifact(artifact_id, Path(quarantine_root) / final_name, expected_digest, expected_size, final_state, newly_written)
    finally:
        os.close(root_fd)
