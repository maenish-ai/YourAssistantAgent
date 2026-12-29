"""Deterministic, non-executing generation from reviewed built-in templates.

F1 creates inert source archives only. It never writes to the host filesystem,
installs dependencies, launches a process or builds an executable.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from types import MappingProxyType
from typing import Mapping

from .contract import _PROJECT_ID, ProjectManifest, validate_manifest
from .source_archive import SourceArchive, build_source_archive


class TemplateNotFoundError(ValueError):
    """The requested template is not in the reviewed registry."""


class TemplateMismatchError(ValueError):
    """The manifest does not match the pinned template contract."""


@dataclass(frozen=True)
class ProjectTemplate:
    template_id: str
    version: str
    target_platforms: tuple[str, ...]
    files: Mapping[str, bytes]
    sha256: str


@dataclass(frozen=True)
class GeneratedFile:
    path: str
    sha256: str
    size_bytes: int


@dataclass(frozen=True)
class GeneratedProject:
    project_id: str
    template_id: str
    template_version: str
    template_sha256: str
    manifest_sha256: str
    files: tuple[GeneratedFile, ...]
    source_archive: SourceArchive


def _template_digest(template_id: str, version: str, targets: tuple[str, ...], files: Mapping[str, bytes]) -> str:
    """Hash a canonical, length-prefixed template descriptor and its file bytes."""
    digest = sha256()
    digest.update(b"YAA-TEMPLATE-V1\0")
    for part in (template_id.encode("ascii"), version.encode("ascii"), b"\0".join(x.encode("ascii") for x in targets)):
        digest.update(len(part).to_bytes(8, "big"))
        digest.update(part)
    for path, content in sorted(files.items()):
        for part in (path.encode("utf-8"), content):
            digest.update(len(part).to_bytes(8, "big"))
            digest.update(part)
    return digest.hexdigest()


def _make_template(template_id: str, version: str, targets: tuple[str, ...], files: dict[str, bytes]) -> ProjectTemplate:
    frozen_files = MappingProxyType(dict(files))
    return ProjectTemplate(
        template_id=template_id,
        version=version,
        target_platforms=targets,
        files=frozen_files,
        sha256=_template_digest(template_id, version, targets, frozen_files),
    )


_PYTHON_CLI = _make_template(
    "python_cli",
    "1.0.0",
    ("windows",),
    {
        "README.md": (
            "# {{DISPLAY_NAME}}\n\n{{DESCRIPTION}}\n\n"
            "## Run\n\nUse Python 3.11 or newer: `python main.py`.\n"
        ).encode("utf-8"),
        "main.py": (
            '"""Entry point for a generated command-line project."""\n\n'
            "def greeting() -> str:\n"
            '    return "Hello from your generated project."\n\n\n'
            "def main() -> int:\n"
            "    print(greeting())\n"
            "    return 0\n\n\n"
            'if __name__ == "__main__":\n'
            "    raise SystemExit(main())\n"
        ).encode("utf-8"),
        "pyproject.toml": (
            "[project]\n"
            'name = "{{PROJECT_ID}}"\n'
            'version = "0.1.0"\n'
            'description = "Generated project; see README.md"\n'
            'requires-python = ">=3.11"\n'
            "dependencies = []\n"
        ).encode("utf-8"),
        "tests/test_main.py": (
            "import unittest\n\n"
            "from main import greeting\n\n\n"
            "class GreetingTests(unittest.TestCase):\n"
            "    def test_greeting_is_non_empty(self):\n"
            "        self.assertTrue(greeting())\n"
        ).encode("utf-8"),
    },
)

TEMPLATES: Mapping[str, ProjectTemplate] = MappingProxyType({
    _PYTHON_CLI.template_id: _PYTHON_CLI,
})


def _manifest_payload(manifest: ProjectManifest) -> dict:
    return {
        "schema_version": manifest.schema_version,
        "project_id": manifest.project_id,
        "template_id": manifest.template_id,
        "template_version": manifest.template_version,
        "template_sha256": manifest.template_sha256,
        "target_platforms": list(manifest.target_platforms),
        "runtime_profile_ids": list(manifest.runtime_profile_ids),
        "build_profile_ids": list(manifest.build_profile_ids),
        "requested_outputs": list(manifest.requested_outputs),
        "resource_policy_id": manifest.resource_policy_id,
        "network_policy_id": manifest.network_policy_id,
        "source_files": [
            {"path": item.path, "sha256": item.sha256, "size_bytes": item.size_bytes}
            for item in manifest.source_files
        ],
        "dependencies": [
            {"name": item.name, "version": item.version, "sha256": item.sha256}
            for item in manifest.dependencies
        ],
        "options": dict(manifest.options),
    }


def _validated_manifest(manifest: ProjectManifest) -> ProjectManifest:
    """Revalidate even typed objects; callers can instantiate dataclasses directly."""
    try:
        return validate_manifest(_manifest_payload(manifest))
    except Exception as exc:
        raise TemplateMismatchError("Project manifest failed F0 validation.") from exc


def _manifest_digest(manifest: ProjectManifest) -> str:
    encoded = json.dumps(
        _manifest_payload(manifest), sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


def manifest_digest(manifest: ProjectManifest) -> str:
    """Return the canonical SHA-256 identity of an F0-validated manifest."""
    if not isinstance(manifest, ProjectManifest):
        raise TemplateMismatchError("Manifest digest requires a validated project manifest.")
    return _manifest_digest(_validated_manifest(manifest))


def _render(template: ProjectTemplate, project_id: str, options: Mapping[str, str]) -> dict[str, bytes]:
    display_name = options.get("display_name", project_id.replace("_", " ").title())
    description = options.get("description", "A generated command-line project.")
    values = {
        b"{{DISPLAY_NAME}}": display_name.encode("utf-8"),
        b"{{DESCRIPTION}}": description.encode("utf-8"),
        b"{{PROJECT_ID}}": project_id.encode("ascii"),
    }
    generated = {}
    for path, source in template.files.items():
        content = source
        for marker, replacement in values.items():
            content = content.replace(marker, replacement)
        if b"{{" in content or b"}}" in content:
            raise TemplateMismatchError("Reviewed template contains an unresolved placeholder.")
        generated[path] = content
    return generated


def python_cli_manifest(project_id: str) -> ProjectManifest:
    """Prepare the closed, offline starter with no user-supplied template options."""
    if not isinstance(project_id, str) or not _PROJECT_ID.fullmatch(project_id):
        raise ValueError("Invalid project ID")
    template = _PYTHON_CLI
    files = _render(template, project_id, {})
    return validate_manifest({
        "schema_version": 1, "project_id": project_id,
        "template_id": template.template_id, "template_version": template.version,
        "template_sha256": template.sha256, "target_platforms": list(template.target_platforms),
        "runtime_profile_ids": ["windows-python-3.11"], "build_profile_ids": [],
        "requested_outputs": ["source_zip"], "resource_policy_id": "standard-v1",
        "network_policy_id": "offline-v1", "dependencies": [], "options": {},
        "source_files": [
            {"path": path, "sha256": sha256(data).hexdigest(), "size_bytes": len(data)}
            for path, data in sorted(files.items())
        ],
    })


def generate_project(manifest: ProjectManifest) -> GeneratedProject:
    """Generate a deterministic inert source ZIP from one reviewed template.

    The function accepts only a previously validated manifest and the closed
    built-in template registry. F1 supports source ZIP output only; executable
    builds and dependency preparation belong to later gated phases.
    """
    if not isinstance(manifest, ProjectManifest):
        raise TemplateMismatchError("Project generation requires a validated project manifest.")
    manifest = _validated_manifest(manifest)
    template = TEMPLATES.get(manifest.template_id)
    if template is None:
        raise TemplateNotFoundError("The requested project template is not supported.")
    if (manifest.template_version != template.version
            or manifest.template_sha256 != template.sha256
            or not set(manifest.target_platforms) <= set(template.target_platforms)):
        raise TemplateMismatchError("Manifest template version, digest or target does not match the reviewed template.")
    if manifest.requested_outputs != ("source_zip",) or manifest.build_profile_ids:
        raise TemplateMismatchError("F1 generation supports source ZIP output only; build profiles are not executed.")
    if manifest.dependencies:
        raise TemplateMismatchError("F1 templates do not resolve or install dependencies.")
    if "package_name" in manifest.options:
        raise TemplateMismatchError("The selected template does not support a package_name option.")

    generated = _render(template, manifest.project_id, manifest.options)
    expected = {item.path: item for item in manifest.source_files}
    if set(generated) != set(expected):
        raise TemplateMismatchError("Manifest source file list does not match the reviewed template output.")
    for path, content in generated.items():
        item = expected[path]
        if len(content) != item.size_bytes or sha256(content).hexdigest() != item.sha256:
            raise TemplateMismatchError("Generated source file digest or size does not match the manifest.")

    archive = build_source_archive(generated)
    files = tuple(
        GeneratedFile(path, sha256(content).hexdigest(), len(content))
        for path, content in sorted(generated.items())
    )
    return GeneratedProject(
        project_id=manifest.project_id,
        template_id=template.template_id,
        template_version=template.version,
        template_sha256=template.sha256,
        manifest_sha256=_manifest_digest(manifest),
        files=files,
        source_archive=archive,
    )


__all__ = [
    "GeneratedFile",
    "GeneratedProject",
    "ProjectTemplate",
    "TEMPLATES",
    "TemplateMismatchError",
    "TemplateNotFoundError",
    "generate_project",
    "manifest_digest",
    "python_cli_manifest",
]
