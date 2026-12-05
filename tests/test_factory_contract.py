import json

import pytest

from yaa_lite.factory.contract import (
    BackendCapabilities,
    BackendUnavailableError,
    BuildState,
    DEFAULT_BUILD_BACKEND,
    ManifestValidationError,
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_MANIFEST_BYTES,
    MAX_TOTAL_BYTES,
    parse_manifest,
    require_backend_ready,
    transition_build_state,
)


def valid_manifest(**overrides):
    value = {
        "schema_version": 1,
        "project_id": "sample_app",
        "template_id": "python_cli",
        "template_version": "1.0.0",
        "template_sha256": "a" * 64,
        "target_platforms": ["windows"],
        "runtime_profile_ids": ["windows-python-3.11"],
        "build_profile_ids": ["windows-installer-v1"],
        "requested_outputs": ["source_zip", "windows_installer"],
        "resource_policy_id": "standard-v1",
        "network_policy_id": "offline-v1",
        "source_files": [{
            "path": "src/main.py", "sha256": "b" * 64, "size_bytes": 128,
        }],
        "dependencies": [{"name": "requests", "version": "2.32.3", "sha256": "c" * 64}],
        "options": {"display_name": "Sample App", "description": "A test project"},
    }
    value.update(overrides)
    return value


def test_manifest_parses_into_immutable_typed_contract():
    manifest = parse_manifest(json.dumps(valid_manifest()).encode("utf-8"))
    assert manifest.project_id == "sample_app"
    assert manifest.target_platforms == ("windows",)
    assert manifest.build_profile_ids == ("windows-installer-v1",)
    assert manifest.source_files[0].path == "src/main.py"
    assert manifest.dependencies[0].version == "2.32.3"
    with pytest.raises(TypeError):
        manifest.options["display_name"] = "mutated"


def test_manifest_rejects_unknown_root_and_nested_fields():
    root = valid_manifest()
    root["command"] = "powershell.exe"
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(root))

    nested = valid_manifest()
    nested["options"]["environment"] = {"SECRET": "value"}
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(nested))


def test_manifest_rejects_duplicate_json_keys_at_any_depth():
    raw = json.dumps(valid_manifest()).replace('"project_id": "sample_app"',
                                               '"project_id": "sample_app", "project_id": "other"')
    with pytest.raises(ManifestValidationError, match="duplicate"):
        parse_manifest(raw)

    raw = json.dumps(valid_manifest()).replace('"display_name": "Sample App"',
                                               '"display_name": "Sample App", "display_name": "Other"')
    with pytest.raises(ManifestValidationError, match="duplicate"):
        parse_manifest(raw)


def test_manifest_rejects_oversize_input_and_nonstandard_numbers():
    with pytest.raises(ManifestValidationError, match="maximum encoded size"):
        parse_manifest(b" " * (MAX_MANIFEST_BYTES + 1))
    with pytest.raises(ManifestValidationError, match="strict JSON"):
        parse_manifest("{" + '"schema_version": NaN}')


@pytest.mark.parametrize("size", [True, -1, 1.5, MAX_FILE_BYTES + 1])
def test_manifest_rejects_invalid_source_file_sizes(size):
    data = valid_manifest(source_files=[{"path": "src/main.py", "sha256": "d" * 64, "size_bytes": size}])
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))


def test_manifest_enforces_source_file_count_and_combined_size_limits():
    too_many = [
        {"path": f"src/file_{index}.txt", "sha256": "a" * 64, "size_bytes": 0}
        for index in range(MAX_FILES + 1)
    ]
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(valid_manifest(source_files=too_many)))

    block_size = MAX_FILE_BYTES
    files = [
        {"path": f"src/file_{index}.bin", "sha256": "b" * 64, "size_bytes": block_size}
        for index in range(MAX_TOTAL_BYTES // block_size)
    ]
    files.append({"path": "src/overflow.bin", "sha256": "c" * 64, "size_bytes": 1})
    with pytest.raises(ManifestValidationError, match="combined size"):
        parse_manifest(json.dumps(valid_manifest(source_files=files)))


def test_manifest_rejects_bool_as_integer_and_unsupported_schema():
    data = valid_manifest(schema_version=True)
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))
    data = valid_manifest(schema_version=2)
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))


@pytest.mark.parametrize("path", [
    "../escape.py", "/absolute.py", "C:/windows.py", "folder\\file.py",
    "nested/NUL.txt", ".env", "secrets/id_rsa", "folder//file.py",
])
def test_manifest_rejects_unsafe_or_credential_source_paths(path):
    data = valid_manifest(source_files=[{"path": path, "sha256": "d" * 64, "size_bytes": 1}])
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))


def test_manifest_rejects_casefold_unicode_and_file_directory_collisions():
    files = [
        {"path": "Readme.txt", "sha256": "a" * 64, "size_bytes": 1},
        {"path": "README.TXT", "sha256": "b" * 64, "size_bytes": 1},
    ]
    with pytest.raises(ManifestValidationError, match="collide"):
        parse_manifest(json.dumps(valid_manifest(source_files=files)))

    files = [
        {"path": "café.txt", "sha256": "a" * 64, "size_bytes": 1},
        {"path": "cafe\u0301.txt", "sha256": "b" * 64, "size_bytes": 1},
    ]
    with pytest.raises(ManifestValidationError, match="collide"):
        parse_manifest(json.dumps(valid_manifest(source_files=files)))

    files = [
        {"path": "settings", "sha256": "a" * 64, "size_bytes": 1},
        {"path": "settings/app.json", "sha256": "b" * 64, "size_bytes": 1},
    ]
    with pytest.raises(ManifestValidationError, match="collide"):
        parse_manifest(json.dumps(valid_manifest(source_files=files)))


def test_manifest_rejects_invalid_profiles_targets_and_output_mismatch():
    data = valid_manifest(build_profile_ids=["arbitrary-shell"])
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))

    data = valid_manifest(target_platforms=["android"])
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))

    data = valid_manifest(requested_outputs=["source_zip"])
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))


def test_manifest_rejects_unpinned_or_duplicate_dependencies():
    data = valid_manifest(dependencies=[{"name": "requests", "version": ">=2.0", "sha256": "a" * 64}])
    with pytest.raises(ManifestValidationError):
        parse_manifest(json.dumps(data))

    duplicate = [
        {"name": "requests", "version": "2.32.3", "sha256": "a" * 64},
        {"name": "Requests", "version": "2.32.3", "sha256": "b" * 64},
    ]
    with pytest.raises(ManifestValidationError, match="duplicate dependency"):
        parse_manifest(json.dumps(valid_manifest(dependencies=duplicate)))


def test_unavailable_default_backend_fails_closed_without_execution():
    manifest = parse_manifest(json.dumps(valid_manifest()))
    capabilities = DEFAULT_BUILD_BACKEND.discover_capabilities()
    assert capabilities.available is False
    assert capabilities.supported_profiles == ()
    with pytest.raises(BackendUnavailableError, match="independently reviewed"):
        require_backend_ready(DEFAULT_BUILD_BACKEND, manifest)
    with pytest.raises(BackendUnavailableError):
        DEFAULT_BUILD_BACKEND.build(manifest, b"inert archive")


def test_backend_requires_reviewed_vm_or_hardened_container_offline_limits():
    manifest = parse_manifest(json.dumps(valid_manifest()))

    class FakeBackend:
        def __init__(self, **changes):
            values = {
                "backend_id": "fake-reviewed",
                "available": True,
                "supported_profiles": ("windows-installer-v1",),
                "isolation_level": "vm",
                "network_mode": "offline",
                "worker_image_sha256": "d" * 64,
                "security_reviewed": True,
                "security_review_id": "external-review-2026-01",
                "security_review_sha256": "e" * 64,
                "enforced_resource_policies": ("standard-v1",),
                "resource_limits_enforced": True,
            }
            values.update(changes)
            self.capabilities = BackendCapabilities(**values)

        def discover_capabilities(self):
            return self.capabilities

    accepted = require_backend_ready(FakeBackend(), manifest)
    assert accepted.backend_id == "fake-reviewed"
    for change in [
        {"security_reviewed": False},
        {"isolation_level": "none"},
        {"network_mode": "unrestricted"},
        {"resource_limits_enforced": False},
        {"supported_profiles": ()},
        {"supported_profiles": ["windows-installer-v1"]},
        {"security_reviewed": "yes"},
        {"available": 1},
        {"supported_profiles": ("arbitrary-shell",)},
        {"worker_image_sha256": "not-a-digest"},
        {"security_review_id": ""},
        {"security_review_sha256": "not-a-digest"},
        {"enforced_resource_policies": ()},
    ]:
        with pytest.raises(BackendUnavailableError):
            require_backend_ready(FakeBackend(**change), manifest)


def test_manifest_rejects_non_utf8_and_non_text_inputs():
    with pytest.raises(ManifestValidationError, match="UTF-8"):
        parse_manifest(b"\xff")
    with pytest.raises(ManifestValidationError, match="UTF-8 bytes or text"):
        parse_manifest({"schema_version": 1})


def test_build_state_machine_rejects_replay_and_terminal_restart():
    state = BuildState.DRAFT
    for next_state in [BuildState.VALIDATED, BuildState.AWAITING_APPROVAL,
                       BuildState.QUEUED, BuildState.RUNNING,
                       BuildState.NEEDS_RECONCILIATION, BuildState.SUCCEEDED]:
        state = transition_build_state(state, next_state)
    assert state is BuildState.SUCCEEDED
    with pytest.raises(ValueError):
        transition_build_state(BuildState.SUCCEEDED, BuildState.QUEUED)
    with pytest.raises(ValueError):
        transition_build_state(BuildState.RUNNING, BuildState.QUEUED)
