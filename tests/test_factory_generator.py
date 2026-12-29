from dataclasses import replace
import hashlib
import json
from zipfile import ZipFile
from io import BytesIO

import pytest

from yaa_lite.factory.contract import ManifestValidationError, parse_manifest
from yaa_lite.factory.generator import (
    TEMPLATES,
    TemplateMismatchError,
    TemplateNotFoundError,
    generate_project,
)


def manifest_for_template(template=None, **overrides):
    template = template or TEMPLATES["python_cli"]
    options = {"display_name": "Sample App", "description": "A deterministic starter."}
    options.update(overrides.pop("options", {}))
    generated = {}
    replacements = {
        b"{{DISPLAY_NAME}}": options["display_name"].encode(),
        b"{{DESCRIPTION}}": options["description"].encode(),
        b"{{PROJECT_ID}}": b"sample_app",
    }
    for path, source in template.files.items():
        content = source
        for marker, value in replacements.items():
            content = content.replace(marker, value)
        generated[path] = content
    value = {
        "schema_version": 1,
        "project_id": "sample_app",
        "template_id": template.template_id,
        "template_version": template.version,
        "template_sha256": template.sha256,
        "target_platforms": ["windows"],
        "runtime_profile_ids": ["windows-python-3.11"],
        "build_profile_ids": [],
        "requested_outputs": ["source_zip"],
        "resource_policy_id": "standard-v1",
        "network_policy_id": "offline-v1",
        "source_files": [
            {"path": path, "sha256": hashlib.sha256(content).hexdigest(), "size_bytes": len(content)}
            for path, content in sorted(generated.items())
        ],
        "dependencies": [],
        "options": options,
    }
    value.update(overrides)
    return parse_manifest(json.dumps(value))


def test_generation_is_deterministic_and_returns_verified_source_archive():
    manifest = manifest_for_template()
    first = generate_project(manifest)
    second = generate_project(manifest)
    assert first.source_archive.data == second.source_archive.data
    assert first.source_archive.sha256 == second.source_archive.sha256
    assert first.source_archive.file_count == 4
    assert len(first.manifest_sha256) == 64
    with ZipFile(BytesIO(first.source_archive.data)) as archive:
        assert archive.namelist() == ["README.md", "main.py", "pyproject.toml", "tests/test_main.py"]
        readme = archive.read("README.md").decode()
        assert "# Sample App" in readme
        assert "A deterministic starter." in readme
        assert "{{" not in readme


def test_generated_file_metadata_matches_manifest():
    manifest = manifest_for_template()
    result = generate_project(manifest)
    actual = {item.path: (item.sha256, item.size_bytes) for item in result.files}
    expected = {item.path: (item.sha256, item.size_bytes) for item in manifest.source_files}
    assert actual == expected


def test_generation_rejects_unreviewed_template():
    manifest = manifest_for_template(template=TEMPLATES["python_cli"])
    manifest = replace(manifest, template_id="unreviewed_template")
    with pytest.raises(TemplateNotFoundError):
        generate_project(manifest)


def test_generation_rejects_wrong_template_digest_or_version():
    manifest = manifest_for_template()
    manifest = replace(manifest, template_sha256="f" * 64)
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)

    manifest = manifest_for_template()
    manifest = replace(manifest, template_version="9.9.9")
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)


def test_generation_rejects_targets_not_supported_by_template():
    manifest = manifest_for_template()
    manifest = replace(manifest, target_platforms=("android",))
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)


def test_generation_rejects_build_outputs_and_profiles_in_f1():
    manifest = manifest_for_template()
    manifest = replace(manifest, requested_outputs=("source_zip", "windows_installer"))
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)


def test_generation_rejects_dependency_installation_in_f1():
    manifest = manifest_for_template()
    manifest = replace(manifest, dependencies=(object(),))
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)


def test_generation_rejects_manifest_source_set_and_hash_mismatch():
    manifest = manifest_for_template()
    manifest = replace(manifest, source_files=())
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)

    manifest = manifest_for_template()
    item = replace(manifest.source_files[0], sha256="0" * 64)
    manifest = replace(manifest, source_files=(item, *manifest.source_files[1:]))
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)


def test_generation_rejects_unsupported_template_option():
    manifest = manifest_for_template(options={"package_name": "com.example.app"})
    with pytest.raises(TemplateMismatchError):
        generate_project(manifest)


def test_generation_requires_validated_manifest_type():
    with pytest.raises(TemplateMismatchError):
        generate_project({"template_id": "python_cli"})


def test_generation_revalidates_directly_constructed_manifest_objects():
    manifest = manifest_for_template()
    invalid = replace(manifest, source_files=(object(),))
    with pytest.raises(TemplateMismatchError, match="F0 validation"):
        generate_project(invalid)


def test_delivery_requires_exact_approval_and_never_overwrites(tmp_path):
    from yaa_lite.factory.source_delivery import deliver_source, preview_source

    manifest = manifest_for_template()
    preview = preview_source(manifest, tmp_path)
    ledger = tmp_path / "runs.sqlite"
    assert not list(tmp_path.iterdir())
    for changed, folder in [(manifest_for_template(options={"description": "changed"}), tmp_path),
                            (manifest, tmp_path.parent)]:
        with pytest.raises(ValueError, match="approval"):
            deliver_source(changed, folder, ledger, approved_id=preview.request_id)
    assert not ledger.exists()
    preview.destination.write_bytes(b"owner file")
    with pytest.raises(FileExistsError):
        deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id)
    assert preview.destination.read_bytes() == b"owner file"


def test_concurrent_delivery_claims_once_and_does_not_restore_a_deleted_zip(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from yaa_lite.factory import source_delivery as delivery

    manifest = manifest_for_template()
    preview = delivery.preview_source(manifest, tmp_path)
    ledger = tmp_path / "runs.sqlite"
    started, release = Event(), Event()
    publish = delivery._publish

    def hold(path, data):
        started.set()
        assert release.wait(10)
        publish(path, data)

    def deliver():
        return delivery.deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id)

    monkeypatch.setattr(delivery, "_publish", hold)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(deliver)
        try:
            assert started.wait(10)
            assert deliver().value == "running"
        finally:
            release.set()
        assert first.result().value == "succeeded"
    monkeypatch.setattr(delivery, "_publish", lambda *_: pytest.fail("unexpected replay"))
    assert deliver().value == "succeeded"
    assert preview.destination.read_bytes() == generate_project(manifest).source_archive.data
    assert b"Sample App" not in ledger.read_bytes()
    preview.destination.rename(tmp_path / "moved.zip")
    with pytest.raises(ValueError, match="missing or changed"):
        deliver()
    assert not preview.destination.exists()


@pytest.mark.parametrize("after_write", [False, True])
def test_interrupted_delivery_only_reconciles_matching_bytes(tmp_path, monkeypatch, after_write):
    from yaa_lite.factory import source_delivery as delivery

    manifest = manifest_for_template()
    preview = delivery.preview_source(manifest, tmp_path)
    ledger = tmp_path / "runs.sqlite"
    publish = delivery._publish

    def interrupt(path, data):
        if after_write:
            publish(path, data)
        raise SystemExit

    def deliver(reconcile=False):
        return delivery.deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id,
                                       reconcile=reconcile)

    monkeypatch.setattr(delivery, "_publish", interrupt)
    with pytest.raises(SystemExit):
        deliver()
    monkeypatch.setattr(delivery, "_publish", lambda *_: pytest.fail("unexpected replay"))
    assert deliver().value == "running"
    if after_write:
        assert deliver(True).value == "succeeded"
    else:
        with pytest.raises(ValueError, match="Cannot confirm"):
            deliver(True)
        assert not preview.destination.exists()
        preview.destination.write_bytes(b"x" * preview.size)
        with pytest.raises(ValueError, match="Cannot confirm"):
            deliver(True)
        assert preview.destination.read_bytes() == b"x" * preview.size


def test_delivery_racing_destination_is_preserved(tmp_path, monkeypatch):
    from yaa_lite.factory import source_delivery as delivery

    manifest = manifest_for_template()
    preview = delivery.preview_source(manifest, tmp_path)
    ledger = tmp_path / "runs.sqlite"
    publish = delivery._publish

    def race(path, data):
        path.write_bytes(b"concurrent owner file")
        publish(path, data)

    monkeypatch.setattr(delivery, "_publish", race)
    with pytest.raises(FileExistsError):
        delivery.deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id)
    assert not list(tmp_path.glob("*.part"))
    assert preview.destination.read_bytes() == b"concurrent owner file"
    state = delivery.deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id)
    assert state.value == "needs_reconciliation"


def test_owner_export_cli_cancel_then_approve(tmp_path, monkeypatch):
    from tools import export_factory_source
    from pathlib import Path

    manifest = manifest_for_template()
    path = Path(__file__).resolve().parents[1] / "docs" / "factory-example.json"
    args = [str(path), str(tmp_path)]
    monkeypatch.setattr(export_factory_source, "data_dir", lambda: tmp_path)
    replies = iter(["", "نعم", "نعم"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    assert export_factory_source.main(args) == 1
    assert not list(tmp_path.iterdir())
    assert export_factory_source.main(args) == 0
    assert export_factory_source.main(args + ["--reconcile"]) == 0
    assert (tmp_path / "sample_app-source.zip").read_bytes() == generate_project(manifest).source_archive.data


def test_source_preview_rejects_replaced_destination_directory(tmp_path):
    from yaa_lite.factory.source_delivery import deliver_source, preview_source

    folder = tmp_path / "out"
    folder.mkdir()
    manifest = manifest_for_template()
    preview = preview_source(manifest, folder)
    folder.rename(tmp_path / "old")
    folder.mkdir()
    with pytest.raises(ValueError, match="approval"):
        deliver_source(manifest, folder, tmp_path / "runs.sqlite", approved_id=preview.request_id)
    assert not list(folder.iterdir())


def test_source_delivery_recovers_after_process_exit_with_lost_receipt(tmp_path):
    import os
    from pathlib import Path
    import subprocess
    import sys
    from yaa_lite.factory.source_delivery import deliver_source, preview_source

    root = Path(__file__).resolve().parents[1]
    # The subprocess runs only the repository's exporter, never any ZIP member.
    worker = """
import os, sys
from pathlib import Path
from yaa_lite.factory import source_delivery as delivery
from yaa_lite.factory.contract import parse_manifest
out = Path(sys.argv[1])
manifest = parse_manifest(Path('docs/factory-example.json').read_bytes())
preview = delivery.preview_source(manifest, out)
publish = delivery._publish
def lose_receipt(path, data):
    publish(path, data)
    os._exit(71)
delivery._publish = lose_receipt
delivery.deliver_source(manifest, out, out / 'runs.sqlite', approved_id=preview.request_id)
"""
    result = subprocess.run([sys.executable, "-c", worker, str(tmp_path)], cwd=root,
                            env={**os.environ, "PYTHONPATH": str(root / "src")}, timeout=30)
    assert result.returncode == 71
    manifest = manifest_for_template()
    preview = preview_source(manifest, tmp_path)
    original = preview.destination.stat()
    ledger = tmp_path / "runs.sqlite"
    assert deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id).value == "running"
    state = deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id, reconcile=True)
    assert state.value == "succeeded"
    assert os.path.samestat(original, preview.destination.stat())


def test_delivery_history_rejects_missing_stages_and_never_republishes(tmp_path):
    from contextlib import closing
    import sqlite3
    from yaa_lite.factory import source_delivery as delivery

    manifest = manifest_for_template()
    preview = delivery.preview_source(manifest, tmp_path)
    ledger = tmp_path / 'source ledger #1.sqlite'
    assert delivery.source_history(preview, ledger) == ()
    assert not ledger.exists()
    delivery.deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id)
    assert delivery.source_history(preview, ledger)[-1].value == 'succeeded'
    with closing(sqlite3.connect(ledger)) as db, db:
        db.execute("DELETE FROM source_events WHERE state='running'")
    with pytest.raises(ValueError, match="Invalid build-state transition"):
        delivery.source_history(preview, ledger)
    with pytest.raises(ValueError, match="Invalid build-state transition"):
        delivery.deliver_source(manifest, tmp_path, ledger, approved_id=preview.request_id)
