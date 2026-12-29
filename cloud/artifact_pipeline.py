"""Validate and register finished artifacts before reporting completion.

No provider or model is invoked here. A successful manifest is evidence of
file integrity, not evidence that generative AI produced the contents.
"""
import io
import zipfile
from pathlib import Path

from artifact_store import ArtifactError, ArtifactStore
from image_artifacts import verify_images


def register_images(store: ArtifactStore, job_id: str, paths):
    """Accept exactly three distinct verified PNGs; never silently fake outputs."""
    paths = list(paths)
    evidence = verify_images(paths)
    if any(item["format"] != "png" for item in evidence):
        raise ArtifactError("Full decoder verification required for JPEG/WebP")
    records = []
    for path in paths:
        records.append(store.save(job_id, Path(path).name, Path(path).read_bytes(), "image"))
    return {"status": "stored", "generated_by_ai": False, "artifacts": records}


def register_project(store: ArtifactStore, job_id: str, path):
    """Check ZIP structure and member names before storing it."""
    path = Path(path)
    if path.is_symlink() or path.suffix.lower() != ".zip" or not path.is_file():
        raise ArtifactError("Invalid project ZIP")
    data = path.read_bytes()
    if len(data) > 20 * 1024 * 1024:
        raise ArtifactError("Project ZIP too large")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
            if not names or len(names) > 100 or len(set(names)) != len(names):
                raise ArtifactError("Invalid ZIP members")
            for info in archive.infolist():
                name = info.filename
                parts = name.split("/")
                if (name.startswith("/") or "\\" in name or
                        any(part in ("", ".", "..") for part in parts) or
                        info.is_dir() or info.file_size > 5 * 1024 * 1024 or
                        (info.external_attr >> 16) & 0o170000 == 0o120000):
                    raise ArtifactError("Unsafe ZIP member")
            if sum(info.file_size for info in archive.infolist()) > 5 * 1024 * 1024:
                raise ArtifactError("Uncompressed ZIP too large")
            if archive.testzip() is not None:
                raise ArtifactError("Corrupt ZIP member")
    except (zipfile.BadZipFile, EOFError) as exc:
        raise ArtifactError("Invalid ZIP encoding") from exc
    record = store.save(job_id, path.name, data, "project")
    return {"status": "stored", "artifact": record}
