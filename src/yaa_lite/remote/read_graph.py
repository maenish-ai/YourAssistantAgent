"""Validated, bounded read-only dependency plans.

A node only requires its dependencies to have completed; no private result
content is persisted or interpolated into another node's arguments.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

READ_TOOLS = {"windows": "list_windows", "apps": "list_applications",
              "active": "observe_desktop"}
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
    return ("failed" if failed else "done"), "\n\n".join(output)
