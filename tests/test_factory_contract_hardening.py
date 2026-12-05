import json

import pytest

from yaa_lite.factory.contract import (
    ManifestValidationError,
    parse_manifest,
)


def _manifest(**changes):
    value = {
        "schema_version": 1,
        "project_id": "sample_app",
        "template_id": "python_cli",
        "template_version": "1.0.0",
        "template_sha256": "a" * 64,
        "target_platforms": ["windows"],
        "runtime_profile_ids": ["windows-python-3.11"],
        "build_profile_ids": ["windows-installer-v1"],
        "requested_outputs": ["windows_installer"],
        "resource_policy_id": "standard-v1",
        "network_policy_id": "offline-v1",
        "source_files": [{"path": "main.py", "sha256": "b" * 64, "size_bytes": 1}],
        "dependencies": [],
        "options": {},
    }
    value.update(changes)
    return value


def test_empty_source_file_lists_are_rejected():
    with pytest.raises(ManifestValidationError, match="non-empty"):
        parse_manifest(json.dumps(_manifest(source_files=[])))


@pytest.mark.parametrize("version", [">=2.0", "latest", "1.2.*", "2.0.0+*", "^2.0.0"])
def test_mutable_dependency_selectors_are_rejected(version):
    dependencies = [{"name": "requests", "version": version, "sha256": "c" * 64}]
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(_manifest(dependencies=dependencies)))


def test_exact_prerelease_and_local_versions_are_allowed():
    dependencies = [
        {"name": "requests", "version": "2.32.3rc1", "sha256": "c" * 64},
        {"name": "urllib3", "version": "2.2.1+vendor.4", "sha256": "d" * 64},
    ]
    manifest = parse_manifest(json.dumps(_manifest(dependencies=dependencies)))
    assert [item.version for item in manifest.dependencies] == ["2.32.3rc1", "2.2.1+vendor.4"]


