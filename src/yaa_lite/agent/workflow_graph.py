"""Shared typed contract for mixed read and file-write workflow plans.

This module validates a plan only. Existing read-graph and file-action executors
remain the execution boundary until a shared durable ledger and recovery model
are implemented. Read results are deliberately opaque: plans cannot interpolate
arbitrary observations into write arguments.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..remote.read_graph import READ_TOOLS
from ..remote.file_action_graph import FileActionNode, WRITE_TOOLS, validate_graph as validate_file_graph

MAX_WORKFLOW_NODES = 8
_READ_ALIASES = frozenset(READ_TOOLS)
_FILE_TOOLS = frozenset(WRITE_TOOLS)
_ID_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_")


@dataclass(frozen=True)
class WorkflowNode:
    key: str
    kind: str
    tool: str
    arguments: dict
    dependencies: tuple[str, ...] = ()


def _valid_id(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 16
        and value[0] in "abcdefghijklmnopqrstuvwxyz"
        and all(char in _ID_CHARS for char in value)
    )


def validate_workflow_graph(nodes):
    """Validate mixed read/write nodes, dependency order and typed file edges."""
    nodes = tuple(nodes)
    if not 1 <= len(nodes) <= MAX_WORKFLOW_NODES:
        raise ValueError("A mixed workflow needs 1 to 8 nodes")

    by_key = {}
    file_nodes = {}
    for node in nodes:
        if (not isinstance(node, WorkflowNode) or not _valid_id(node.key)
                or node.key in by_key or not isinstance(node.kind, str)
                or node.kind not in {"read", "file_write"}
                or not isinstance(node.tool, str) or not isinstance(node.arguments, dict)
                or not isinstance(node.dependencies, tuple)
                or any(not _valid_id(dep) for dep in node.dependencies)
                or len(set(node.dependencies)) != len(node.dependencies)):
            raise ValueError("Invalid mixed workflow node")
        if node.kind == "read":
            if node.tool not in READ_TOOLS or node.arguments:
                raise ValueError("Read steps must use an allowlisted no-argument observation")
        else:
            if node.tool not in _FILE_TOOLS:
                raise ValueError("File-write step is not allowlisted")
            file_nodes[node.key] = node
        by_key[node.key] = node

    for node in nodes:
        if node.key in node.dependencies or any(dep not in by_key for dep in node.dependencies):
            raise ValueError("Unknown, self-referential or invalid workflow dependency")

    # Check typed references before delegating file-argument validation. A read
    # step can gate a write step, but its free-form observations are opaque.
    reference_fields = {
        "parent_from": "directory",
        "destination_from": "directory",
        "source_from": "file",
        "path_from": "file",
    }
    for node in file_nodes.values():
        for field, expected in reference_fields.items():
            producer_key = node.arguments.get(field)
            if producer_key is None:
                continue
            # Validate the key before dictionary lookup: model proposals may
            # contain arrays/objects here, which are unhashable in Python.
            if not _valid_id(producer_key):
                raise ValueError("Typed file references must name a file-write dependency")
            producer = by_key.get(producer_key)
            if producer_key not in node.dependencies or producer is None or producer.kind != "file_write":
                raise ValueError("Typed file references must name a file-write dependency")
            allowed = {"create_folder", "extract_zip"} if expected == "directory" else {"copy_file", "move_file"}
            if producer.tool not in allowed:
                raise ValueError("Typed file reference has an incompatible output type")

    # Reuse the existing strict file-argument validator. Read dependencies are
    # ordering gates only, so they are removed from this file-only projection.
    projected = []
    for node in file_nodes.values():
        projected.append(FileActionNode(
            node.key, node.tool, node.arguments,
            tuple(dep for dep in node.dependencies if dep in file_nodes),
        ))
    if projected:
        validate_file_graph(projected)

    ordered = []
    completed = set()
    while len(ordered) < len(nodes):
        ready = next((node for node in nodes if node.key not in completed
                      and all(dep in completed for dep in node.dependencies)), None)
        if ready is None:
            raise ValueError("Mixed workflow contains a cycle")
        ordered.append(ready)
        completed.add(ready.key)
    return tuple(ordered)


def parse_workflow_graph(arguments):
    """Parse a strict model proposal. No execution or filesystem access occurs."""
    if not isinstance(arguments, dict) or set(arguments) != {"nodes"}:
        raise ValueError("Invalid mixed workflow envelope")
    raw_nodes = arguments["nodes"]
    if not isinstance(raw_nodes, list) or not 1 <= len(raw_nodes) <= MAX_WORKFLOW_NODES:
        raise ValueError("A mixed workflow needs 1 to 8 nodes")

    nodes = []
    for raw in raw_nodes:
        if (not isinstance(raw, dict)
                or set(raw) - {"key", "kind", "tool", "arguments", "depends_on"}
                or not {"key", "kind", "tool", "arguments"} <= set(raw)):
            raise ValueError("Invalid mixed workflow node fields")
        dependencies = raw.get("depends_on", [])
        if not isinstance(dependencies, list) or not all(isinstance(dep, str) for dep in dependencies):
            raise ValueError("Invalid mixed workflow dependencies")
        args = raw["arguments"]
        if not isinstance(args, dict):
            raise ValueError("Workflow arguments must be an object")
        nodes.append(WorkflowNode(
            raw["key"], raw["kind"], raw["tool"], dict(args), tuple(dependencies)
        ))
    return validate_workflow_graph(nodes)


def planner_tool_schema():
    """Constrain planning to read observations and the existing safe file-write allowlist."""
    read_aliases = list(_READ_ALIASES)
    return {
        "type": "function",
        "function": {
            "name": "prepare_mixed_workflow",
            "description": (
                "Propose a bounded dependency graph only. Kinds: read or file_write. "
                "Read tools are fixed no-argument observations. File-write tools are "
                "create_folder, copy_file, move_file and extract_zip with their existing "
                "strict arguments. Read results are opaque and must never be copied into "
                "write paths or arguments. Typed references may point only to compatible "
                "file_write outputs and must also appear in depends_on. Never propose "
                "delete, overwrite, shell, arbitrary code, browser writes or publishing. "
                "The application must preview and obtain owner approval before execution."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "nodes": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": MAX_WORKFLOW_NODES,
                        "items": {
                            "type": "object",
                            "properties": {
                                "key": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                "kind": {"type": "string", "enum": ["read", "file_write"]},
                                "tool": {"type": "string", "enum": sorted(read_aliases) + sorted(_FILE_TOOLS)},
                                "arguments": {"type": "object"},
                                "depends_on": {
                                    "type": "array", "maxItems": MAX_WORKFLOW_NODES - 1,
                                    "items": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                },
                            },
                            "required": ["key", "kind", "tool", "arguments"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["nodes"],
                "additionalProperties": False,
            },
        },
    }
