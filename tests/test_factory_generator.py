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
