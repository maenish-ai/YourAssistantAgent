"""Validated, bounded read-only dependency plans.

A node only requires its dependencies to have completed; no private result
content is persisted or interpolated into another node's arguments.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

READ_TOOLS = {
    "windows": "list_windows",
    "apps": "list_applications",
    "active": "observe_desktop",
    "tabs": "list_browser_tabs",
    "files": "list_files",
}
_ID = re.compile(r"[a-z][a-z0-9_]{0,15}")


@dataclass(frozen=True)
class ReadNode:
    key: str
    tool: str
    dependencies: tuple[str, ...] = ()


def validate_graph(nodes):
    nodes = tuple(nodes)
    if not 1 <= len(nodes) <= 8:
        raise ValueError("A read graph needs 1 to 8 nodes")
    by_key = {}
    for node in nodes:
        if (not isinstance(node, ReadNode) or not isinstance(node.key, str)
                or not _ID.fullmatch(node.key) or node.key in by_key
                or node.tool not in READ_TOOLS.values()
                or not isinstance(node.dependencies, tuple)
                or not all(isinstance(dep, str) and _ID.fullmatch(dep)
                           for dep in node.dependencies)
                or len(set(node.dependencies)) != len(node.dependencies)):
            raise ValueError("Invalid read graph node")
        by_key[node.key] = node
    for node in nodes:
        if node.key in node.dependencies or any(dep not in by_key for dep in node.dependencies):
            raise ValueError("Invalid read graph dependency")
    ordered = []
    completed = set()
    while len(ordered) < len(nodes):
        ready = next((node for node in nodes if node.key not in completed
                      and all(dep in completed for dep in node.dependencies)), None)
        if ready is None:
            raise ValueError("Cyclic read graph")
        ordered.append(ready)
        completed.add(ready.key)
    return tuple(ordered)


def parse_graph(spec):
    nodes = []
    for token in spec.casefold().split():
        fields = token.split(":")
        if len(fields) not in (2, 3) or fields[1] not in READ_TOOLS:
            raise ValueError("Use id:tool or id:tool:dependency,dependency")
        dependencies = tuple(fields[2].split(",")) if len(fields) == 3 else ()
        nodes.append(ReadNode(fields[0], READ_TOOLS[fields[1]], dependencies))
    return validate_graph(nodes)


def parse_model_graph(arguments):
    """Validate a model-proposed graph against the fixed read-only tool allowlist."""
    if not isinstance(arguments, dict) or set(arguments) != {"nodes"}:
        raise ValueError("Invalid model graph envelope")
    raw_nodes = arguments["nodes"]
    if not isinstance(raw_nodes, list) or not 1 <= len(raw_nodes) <= 8:
        raise ValueError("A model read graph needs 1 to 8 nodes")
    nodes = []
    for raw in raw_nodes:
        if (not isinstance(raw, dict) or set(raw) - {"key", "tool", "depends_on"}
                or not {"key", "tool"} <= set(raw)):
            raise ValueError("Invalid model graph node")
        alias = raw["tool"]
        dependencies = raw.get("depends_on", [])
        if not isinstance(alias, str) or alias not in READ_TOOLS:
            raise ValueError("Tool is not in the read-only graph allowlist")
        if not isinstance(dependencies, list) or not all(isinstance(dep, str) for dep in dependencies):
            raise ValueError("Invalid model graph dependencies")
        nodes.append(ReadNode(raw["key"], READ_TOOLS[alias], tuple(dependencies)))
    return validate_graph(nodes)


def planner_tool_schema():
    """A narrow tool schema: no paths, free text, or action arguments can be proposed."""
    return {
        "type": "function",
        "function": {
            "name": "prepare_read_graph",
            "description": (
                "Propose a bounded dependency graph for read-only Windows inventory. "
                "Allowed aliases: windows, apps, active, tabs, files. "
                "Do not propose clicks, typing, navigation, file changes, or any write action."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "nodes": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 8,
                        "items": {
                            "type": "object",
                            "properties": {
                                "key": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                "tool": {"type": "string", "enum": list(READ_TOOLS)},
                                "depends_on": {
                                    "type": "array",
                                    "maxItems": 7,
                                    "items": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                },
                            },
                            "required": ["key", "tool"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["nodes"],
                "additionalProperties": False,
            },
        },
    }


def encode_graph(nodes):
    return json.dumps([{"key": node.key, "tool": node.tool, "dependencies": node.dependencies}
                       for node in validate_graph(nodes)], separators=(",", ":"))


def decode_graph(raw):
    try:
        items = json.loads(raw)
        if not isinstance(items, list) or not 1 <= len(items) <= 8:
            raise ValueError
        nodes = []
        for item in items:
            if (not isinstance(item, dict) or set(item) != {"key", "tool", "dependencies"}
                    or not isinstance(item["dependencies"], list)):
                raise ValueError
            nodes.append(ReadNode(item["key"], item["tool"], tuple(item["dependencies"])))
        return validate_graph(nodes)
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("Invalid stored read graph") from exc


def remaining_graph(nodes, steps):
    nodes = validate_graph(nodes)
    if len(steps) != len(nodes):
        raise ValueError("Graph ledger does not match the definition")
    completed = set()
    for ordinal, (node, step) in enumerate(zip(nodes, steps), 1):
        if (step["step"] != ordinal or step["tool"] != node.tool
                or step["state"] not in {"planned", "pending", "returned", "rejected", "skipped"}):
            raise ValueError("Invalid graph ledger step")
        if step["state"] == "returned":
            if not all(dep in completed for dep in node.dependencies):
                raise ValueError("Returned node lacks completed dependencies")
            completed.add(node.key)
    return tuple(ReadNode(node.key, node.tool, tuple(dep for dep in node.dependencies if dep not in completed))
                 for node in nodes if node.key not in completed)


def execute_graph(nodes, read, publish, checkpoint, *, permitted, cancelled):
    """Execute validated reads in stable order; independent branches can survive failure."""
    nodes = validate_graph(nodes)
    returned = set()
    output = []
    failed = False
    stopped = False
    for ordinal, node in enumerate(nodes, 1):
        if stopped or cancelled() or not permitted():
            stopped = True
            checkpoint(ordinal, node.tool, "skipped")
            continue
        if any(dep not in returned for dep in node.dependencies):
            checkpoint(ordinal, node.tool, "skipped")
            output.append(f"{node.key}: تخطيت القراءة بسبب عدم اكتمال اعتماد سابق.")
            failed = True
            continue
        publish(ordinal, node)
        checkpoint(ordinal, node.tool, "pending")
        if cancelled() or not permitted():
            stopped = True
            checkpoint(ordinal, node.tool, "skipped")
            continue
        try:
            result = read(node.tool)
        except Exception:
            checkpoint(ordinal, node.tool, "rejected")
            output.append(f"{node.key}: تعذرت القراءة.")
            failed = True
            continue
        checkpoint(ordinal, node.tool, "returned")
        returned.add(node.key)
        if cancelled() or not permitted():
            stopped = True
            continue
        output.append(f"{node.key}: {result}")
    if stopped or cancelled() or not permitted():
        return "stopped", "توقفت الخطة. راجع سجل المهمة قبل الاستئناف."
    result = "\n\n".join(output)
    if len(result) > 6000:
        result = result[:5960].rstrip() + "\n\n... تم اختصار بقية النتيجة."
    return ("failed" if failed else "done"), result
