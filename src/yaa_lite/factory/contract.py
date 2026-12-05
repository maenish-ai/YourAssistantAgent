"""Strict, non-executing contracts for the autonomous software factory.

F0 deliberately defines validation, state transitions and a backend boundary
only. The default backend is unavailable; this module does not launch
subprocesses, install dependencies, access the filesystem or execute projects.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType
from typing import Callable, Mapping, Protocol
import unicodedata

from .source_archive import (
    MAX_FILE_BYTES,
    MAX_FILES,
    MAX_TOTAL_BYTES,
    _path_components,
    _reject_secret_material,
)

MAX_MANIFEST_BYTES = 64 * 1024
MAX_DEPENDENCIES = 128
MAX_OPTIONS = 3
MAX_DESCRIPTION_CHARS = 500
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PROJECT_ID = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")
_TEMPLATE_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(?:[-+][A-Za-z0-9.-]+)?$")
_DEPENDENCY_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
# Exact numeric release pins only: reject ranges, wildcards, tags such as "latest",
# and other mutable dependency selectors. Optional PEP 440 pre/post/dev/local
# segments remain available for reproducible package versions.
_PINNED_VERSION = re.compile(
    r"^(?:[0-9]+!)?[0-9]+(?:\.[0-9]+)*(?:(?:a|b|rc)[0-9]+)?"
    r"(?:\.post[0-9]+)?(?:\.dev[0-9]+)?"
    r"(?:\+[A-Za-z0-9]+(?:[.-][A-Za-z0-9]+)*)?$"
)
_PACKAGE_NAME = re.compile(r"^[a-z][a-z0-9]*(?:\.[a-z][a-z0-9]*){1,5}$")
_BACKEND_ID = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
_REVIEW_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$")


class ManifestValidationError(ValueError):
    """A project manifest violates the closed F0 schema or its bounds."""


class BackendUnavailableError(RuntimeError):
    """No independently reviewed, sufficiently isolated backend is available."""


@dataclass(frozen=True)
class RuntimeProfile:
    profile_id: str
    target_platform: str


@dataclass(frozen=True)
class BuildProfile:
    profile_id: str
    target_platform: str
    runtime_profile_id: str
    output_kind: str
    resource_policy_id: str
    network_policy_id: str


# These identifiers are contracts, not proof that a corresponding worker
# exists. The F0 backend below remains unavailable until F3 security review.
RUNTIME_PROFILES: Mapping[str, RuntimeProfile] = MappingProxyType({
    "windows-python-3.11": RuntimeProfile("windows-python-3.11", "windows"),
    "android-sdk-35-gradle-8.9": RuntimeProfile("android-sdk-35-gradle-8.9", "android"),
})

BUILD_PROFILES: Mapping[str, BuildProfile] = MappingProxyType({
    "windows-installer-v1": BuildProfile(
        "windows-installer-v1", "windows", "windows-python-3.11",
        "windows_installer", "standard-v1", "offline-v1",
    ),
    "android-debug-apk-v1": BuildProfile(
        "android-debug-apk-v1", "android", "android-sdk-35-gradle-8.9",
        "android_apk", "standard-v1", "offline-v1",
    ),
    "android-unsigned-release-apk-v1": BuildProfile(
        "android-unsigned-release-apk-v1", "android", "android-sdk-35-gradle-8.9",
        "android_apk", "standard-v1", "offline-v1",
    ),
})

RESOURCE_POLICIES: Mapping[str, Mapping[str, int]] = MappingProxyType({
    "standard-v1": MappingProxyType({
        "cpu_count": 2,
        "memory_bytes": 4 * 1024 * 1024 * 1024,
        "wall_seconds": 900,
        "disk_bytes": 512 * 1024 * 1024,
        "process_count": 64,
        "log_bytes": 5 * 1024 * 1024,
    }),
})
NETWORK_POLICIES: Mapping[str, str] = MappingProxyType({
    "offline-v1": "deny_all_egress",
})


@dataclass(frozen=True)
class SourceFileSpec:
    path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class DependencySpec:
    name: str
    version: str
    sha256: str


@dataclass(frozen=True)
class ProjectManifest:
    schema_version: int
    project_id: str
    template_id: str
    template_version: str
    template_sha256: str
    target_platforms: tuple[str, ...]
    runtime_profile_ids: tuple[str, ...]
    build_profile_ids: tuple[str, ...]
    requested_outputs: tuple[str, ...]
    resource_policy_id: str
    network_policy_id: str
    source_files: tuple[SourceFileSpec, ...]
    dependencies: tuple[DependencySpec, ...]
    options: Mapping[str, str]


class BuildState(str, Enum):
    DRAFT = "draft"
    VALIDATED = "validated"
    AWAITING_APPROVAL = "awaiting_approval"
    QUEUED = "queued"
    RUNNING = "running"
    VERIFYING = "verifying"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NEEDS_RECONCILIATION = "needs_reconciliation"


_STATE_TRANSITIONS: Mapping[BuildState, frozenset[BuildState]] = MappingProxyType({
    BuildState.DRAFT: frozenset({BuildState.VALIDATED, BuildState.CANCELLED}),
    BuildState.VALIDATED: frozenset({BuildState.AWAITING_APPROVAL, BuildState.CANCELLED}),
    BuildState.AWAITING_APPROVAL: frozenset({BuildState.QUEUED, BuildState.CANCELLED}),
    BuildState.QUEUED: frozenset({BuildState.RUNNING, BuildState.CANCELLED}),
    BuildState.RUNNING: frozenset({
        BuildState.VERIFYING, BuildState.FAILED, BuildState.CANCELLED,
        BuildState.NEEDS_RECONCILIATION,
    }),
    BuildState.VERIFYING: frozenset({
        BuildState.SUCCEEDED, BuildState.FAILED, BuildState.NEEDS_RECONCILIATION,
    }),
    BuildState.NEEDS_RECONCILIATION: frozenset({
        BuildState.SUCCEEDED, BuildState.FAILED, BuildState.CANCELLED,
    }),
    BuildState.SUCCEEDED: frozenset(),
    BuildState.FAILED: frozenset(),
    BuildState.CANCELLED: frozenset(),
})


def transition_build_state(current: BuildState, next_state: BuildState) -> BuildState:
    """Validate one explicit state transition; terminal states cannot restart."""
    if not isinstance(current, BuildState) or not isinstance(next_state, BuildState):
        raise ValueError("Build states must use the declared BuildState values.")
    if next_state not in _STATE_TRANSITIONS[current]:
        raise ValueError(f"Invalid build-state transition: {current.value} -> {next_state.value}.")
    return next_state


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ManifestValidationError("Manifest JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_json_constant(_value):
    raise ManifestValidationError("Manifest is not valid strict JSON: non-standard numeric value.")


def _check_json_shape(value, depth: int = 0) -> None:
    if depth > 8:
        raise ManifestValidationError("Manifest nesting exceeds the supported depth.")
    if isinstance(value, dict):
        if len(value) > 32:
            raise ManifestValidationError("Manifest object contains too many fields.")
        for key, child in value.items():
            if not isinstance(key, str):
                raise ManifestValidationError("Manifest object keys must be strings.")
            _check_json_shape(child, depth + 1)
    elif isinstance(value, list):
        if len(value) > MAX_FILES:
            raise ManifestValidationError("Manifest array exceeds the supported item limit.")
        for child in value:
            _check_json_shape(child, depth + 1)
    elif value is None or type(value) in {str, int, bool}:
        if isinstance(value, str) and len(value) > 2048:
            raise ManifestValidationError("Manifest string exceeds the supported length.")
    else:
        # Floats are deliberately excluded: resource counts and sizes must be
        # exact integers, and policy values are fixed identifiers.
        raise ManifestValidationError("Manifest contains an unsupported JSON value type.")


def _exact_fields(value, required: set[str], optional: set[str] = frozenset()) -> None:
    if not isinstance(value, dict) or not required <= set(value) or set(value) - required - optional:
        raise ManifestValidationError("Manifest contains missing or unsupported fields.")


def _bounded_text(value, *, field: str, maximum: int, pattern: re.Pattern | None = None) -> str:
    if not isinstance(value, str) or not value or len(value) > maximum:
        raise ManifestValidationError(f"Manifest field {field} is invalid.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ManifestValidationError(f"Manifest field {field} contains control characters.")
    if pattern is not None and not pattern.fullmatch(value):
        raise ManifestValidationError(f"Manifest field {field} has an invalid format.")
    return value


def _sha256(value, *, field: str) -> str:
    return _bounded_text(value, field=field, maximum=64, pattern=_SHA256)


def _unique_string_list(value, *, field: str, allowed: set[str], minimum: int = 1,
                        maximum: int = MAX_FILES) -> tuple[str, ...]:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ManifestValidationError(f"Manifest field {field} has an invalid item count.")
    items = tuple(_bounded_text(item, field=field, maximum=80) for item in value)
    if len(set(items)) != len(items) or any(item not in allowed for item in items):
        raise ManifestValidationError(f"Manifest field {field} contains a duplicate or unsupported value.")
    return items


def _validate_source_files(value) -> tuple[SourceFileSpec, ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= MAX_FILES:
        raise ManifestValidationError("Manifest source_files must contain a bounded, non-empty array.")
    entries = []
    observed_paths: dict[tuple[str, ...], tuple[tuple[str, ...], bool]] = {}
    total_size = 0
    for item in value:
        _exact_fields(item, {"path", "sha256", "size_bytes"})
        path = _bounded_text(item["path"], field="source_files.path", maximum=240)
        try:
            parts = _path_components(path)
            _reject_secret_material(path, b"")
        except ValueError as exc:
            raise ManifestValidationError("Manifest source path is unsafe or non-portable.") from exc
        digest = _sha256(item["sha256"], field="source_files.sha256")
        size = item["size_bytes"]
        if type(size) is not int or not 0 <= size <= MAX_FILE_BYTES:
            raise ManifestValidationError("Manifest source file size is invalid.")
        total_size += size
        if total_size > MAX_TOTAL_BYTES:
            raise ManifestValidationError("Manifest source files exceed the combined size limit.")
        portable = tuple(unicodedata.normalize("NFC", part).casefold() for part in parts)
        for depth in range(1, len(parts) + 1):
            key = portable[:depth]
            directory = depth < len(parts)
            observed = (parts[:depth], directory)
            previous = observed_paths.get(key)
            if previous is not None and (not directory or previous != observed):
                raise ManifestValidationError("Manifest source paths collide on a portable filesystem.")
            observed_paths[key] = observed
        entries.append(SourceFileSpec(path, digest, size))
    return tuple(entries)


def _validate_dependencies(value) -> tuple[DependencySpec, ...]:
    if not isinstance(value, list) or len(value) > MAX_DEPENDENCIES:
        raise ManifestValidationError("Manifest dependencies must be a bounded array.")
    dependencies = []
    seen = set()
    for item in value:
        _exact_fields(item, {"name", "version", "sha256"})
        name = _bounded_text(item["name"], field="dependencies.name", maximum=128,
                             pattern=_DEPENDENCY_NAME)
        version = _bounded_text(item["version"], field="dependencies.version", maximum=64,
                                pattern=_PINNED_VERSION)
        digest = _sha256(item["sha256"], field="dependencies.sha256")
        normalized = name.casefold()
        if normalized in seen:
            raise ManifestValidationError("Manifest contains a duplicate dependency.")
        seen.add(normalized)
        dependencies.append(DependencySpec(name, version, digest))
    return tuple(dependencies)


def _validate_options(value) -> Mapping[str, str]:
    if not isinstance(value, dict) or len(value) > MAX_OPTIONS:
        raise ManifestValidationError("Manifest options must be a small object.")
    allowed = {"display_name", "package_name", "description"}
    if set(value) - allowed:
        raise ManifestValidationError("Manifest options contain unsupported fields.")
    result = {}
    if "display_name" in value:
        result["display_name"] = _bounded_text(value["display_name"], field="options.display_name", maximum=80)
    if "package_name" in value:
        result["package_name"] = _bounded_text(
            value["package_name"], field="options.package_name", maximum=120, pattern=_PACKAGE_NAME,
        )
    if "description" in value:
        result["description"] = _bounded_text(value["description"], field="options.description",
                                               maximum=MAX_DESCRIPTION_CHARS)
    return MappingProxyType(result)


def validate_manifest(value: dict) -> ProjectManifest:
    """Validate a decoded manifest against the closed F0 schema."""
    _exact_fields(value, {
        "schema_version", "project_id", "template_id", "template_version", "template_sha256",
        "target_platforms", "runtime_profile_ids", "build_profile_ids", "requested_outputs",
        "resource_policy_id", "network_policy_id", "source_files", "dependencies", "options",
    })
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ManifestValidationError("Unsupported manifest schema version.")
    project_id = _bounded_text(value["project_id"], field="project_id", maximum=48, pattern=_PROJECT_ID)
    template_id = _bounded_text(value["template_id"], field="template_id", maximum=64, pattern=_TEMPLATE_ID)
    template_version = _bounded_text(value["template_version"], field="template_version", maximum=80,
                                      pattern=_VERSION)
    template_sha = _sha256(value["template_sha256"], field="template_sha256")
    targets = _unique_string_list(value["target_platforms"], field="target_platforms",
                                  allowed={"windows", "android"}, maximum=2)
    runtime_ids = _unique_string_list(value["runtime_profile_ids"], field="runtime_profile_ids",
                                      allowed=set(RUNTIME_PROFILES), maximum=2)
    build_ids = _unique_string_list(value["build_profile_ids"], field="build_profile_ids",
                                    allowed=set(BUILD_PROFILES), minimum=0, maximum=4)
    outputs = _unique_string_list(value["requested_outputs"], field="requested_outputs",
                                  allowed={"source_zip", "windows_installer", "android_apk"}, maximum=3)
    resource_policy = _bounded_text(value["resource_policy_id"], field="resource_policy_id", maximum=40)
    network_policy = _bounded_text(value["network_policy_id"], field="network_policy_id", maximum=40)
    if resource_policy not in RESOURCE_POLICIES or network_policy not in NETWORK_POLICIES:
        raise ManifestValidationError("Manifest resource or network policy is not allow-listed.")

    runtime_targets = {RUNTIME_PROFILES[item].target_platform for item in runtime_ids}
    if runtime_targets != set(targets):
        raise ManifestValidationError("Runtime profiles must exactly match the declared target platforms.")
    profile_targets = set()
    profile_outputs = set()
    for profile_id in build_ids:
        profile = BUILD_PROFILES[profile_id]
        profile_targets.add(profile.target_platform)
        profile_outputs.add(profile.output_kind)
        if (profile.runtime_profile_id not in runtime_ids
                or profile.resource_policy_id != resource_policy
                or profile.network_policy_id != network_policy):
            raise ManifestValidationError("Build profile is incompatible with the manifest policies.")
    if not profile_targets <= set(targets) or not profile_outputs <= set(outputs):
        raise ManifestValidationError("Build profiles do not match declared targets and outputs.")
    if any(output != "source_zip" and output not in profile_outputs for output in outputs):
        raise ManifestValidationError("Every requested build output needs an allow-listed build profile.")

    source_files = _validate_source_files(value["source_files"])
    dependencies = _validate_dependencies(value["dependencies"])
    options = _validate_options(value["options"])
    return ProjectManifest(
        1, project_id, template_id, template_version, template_sha, targets, runtime_ids,
        build_ids, outputs, resource_policy, network_policy, source_files, dependencies, options,
    )


def parse_manifest(raw: bytes | str) -> ProjectManifest:
    """Decode bounded UTF-8 JSON with duplicate-key rejection, then validate."""
    if isinstance(raw, bytes):
        if len(raw) > MAX_MANIFEST_BYTES:
            raise ManifestValidationError("Manifest exceeds the maximum encoded size.")
        try:
            text = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise ManifestValidationError("Manifest must be valid UTF-8 JSON.") from exc
    elif isinstance(raw, str):
        try:
            encoded = raw.encode("utf-8", errors="strict")
        except UnicodeEncodeError as exc:
            raise ManifestValidationError("Manifest must be valid UTF-8 JSON.") from exc
        if len(encoded) > MAX_MANIFEST_BYTES:
            raise ManifestValidationError("Manifest exceeds the maximum encoded size.")
        text = raw
    else:
        raise ManifestValidationError("Manifest input must be UTF-8 bytes or text.")
    try:
        value = json.loads(text, object_pairs_hook=_unique_object, parse_constant=_reject_json_constant)
    except ManifestValidationError:
        raise
    except (json.JSONDecodeError, RecursionError, TypeError, ValueError) as exc:
        raise ManifestValidationError("Manifest is not valid strict JSON.") from exc
    _check_json_shape(value)
    return validate_manifest(value)


@dataclass(frozen=True)
class BackendCapabilities:
    backend_id: str
    available: bool
    supported_profiles: tuple[str, ...]
    isolation_level: str
    network_mode: str
    worker_image_sha256: str
    security_reviewed: bool
    security_review_id: str
    security_review_sha256: str
    enforced_resource_policies: tuple[str, ...]
    resource_limits_enforced: bool


@dataclass(frozen=True)
class ArtifactMetadata:
    name: str
    output_kind: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class BuildResult:
    build_id: str
    final_state: BuildState
    artifacts: tuple[ArtifactMetadata, ...]


class BuildBackend(Protocol):
    """Narrow backend contract; callers cannot provide commands or host paths."""

    def discover_capabilities(self) -> BackendCapabilities: ...

    def build(
        self,
        manifest: ProjectManifest,
        source_archive: bytes,
        *,
        cancelled: Callable[[], bool] | None = None,
        progress: Callable[[str], None] | None = None,
    ) -> BuildResult: ...


class UnavailableBuildBackend:
    """Default fail-closed backend. It never executes source or starts a process."""

    def discover_capabilities(self) -> BackendCapabilities:
        return BackendCapabilities(
            backend_id="unavailable",
            available=False,
            supported_profiles=(),
            isolation_level="none",
            network_mode="denied",
            worker_image_sha256="",
            security_reviewed=False,
            security_review_id="",
            security_review_sha256="",
            enforced_resource_policies=(),
            resource_limits_enforced=False,
        )

    def build(self, manifest, source_archive, *, cancelled=None, progress=None):
        raise BackendUnavailableError(
            "No independently reviewed isolated build backend is configured; project execution is disabled."
        )


def require_backend_ready(backend: BuildBackend, manifest: ProjectManifest) -> BackendCapabilities:
    """Fail closed unless every selected profile has a reviewed isolated backend."""
    try:
        capabilities = backend.discover_capabilities()
    except Exception as exc:
        raise BackendUnavailableError("Build backend capability discovery failed.") from exc
    if not isinstance(capabilities, BackendCapabilities) or not isinstance(manifest, ProjectManifest):
        raise BackendUnavailableError("Build backend or manifest returned invalid capability evidence.")
    profiles = capabilities.supported_profiles
    resource_policies = capabilities.enforced_resource_policies
    if (not isinstance(capabilities.backend_id, str) or not _BACKEND_ID.fullmatch(capabilities.backend_id)
            or type(capabilities.available) is not bool
            or not isinstance(profiles, tuple) or len(profiles) > len(BUILD_PROFILES)
            or any(not isinstance(item, str) or item not in BUILD_PROFILES for item in profiles)
            or len(set(profiles)) != len(profiles)
            or not isinstance(capabilities.isolation_level, str)
            or not isinstance(capabilities.network_mode, str)
            or not isinstance(capabilities.worker_image_sha256, str)
            or not isinstance(capabilities.security_review_id, str)
            or not isinstance(capabilities.security_review_sha256, str)
            or not isinstance(resource_policies, tuple)
            or any(not isinstance(item, str) or item not in RESOURCE_POLICIES for item in resource_policies)
            or len(set(resource_policies)) != len(resource_policies)
            or type(capabilities.security_reviewed) is not bool
            or type(capabilities.resource_limits_enforced) is not bool):
        raise BackendUnavailableError("Build backend returned malformed capability evidence.")
    required = set(manifest.build_profile_ids)
    if (not capabilities.available
            or not required <= set(profiles)
            or capabilities.isolation_level not in {"vm", "hardened_container"}
            or capabilities.network_mode != "offline"
            or not _SHA256.fullmatch(capabilities.worker_image_sha256)
            or capabilities.security_reviewed is not True
            or not _REVIEW_ID.fullmatch(capabilities.security_review_id)
            or not _SHA256.fullmatch(capabilities.security_review_sha256)
            or manifest.resource_policy_id not in resource_policies
            or capabilities.resource_limits_enforced is not True):
        raise BackendUnavailableError(
            "Build backend is unavailable or lacks independently reviewed isolation, offline network and resource limits."
        )
    return capabilities


DEFAULT_BUILD_BACKEND: BuildBackend = UnavailableBuildBackend()
