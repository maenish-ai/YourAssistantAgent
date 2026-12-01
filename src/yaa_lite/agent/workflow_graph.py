"""Shared typed contract and persistence codecs for mixed read/write plans.

The contract validates a plan and separates its public metadata from the exact
arguments/evidence that must be encrypted. Execution remains disabled until a
shared durable ledger and recovery path are implemented.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from ..remote.read_graph import READ_TOOLS
from ..remote.desktop import AmbiguousDesktopAction
from ..remote.file_action_graph import (
    FileActionNode, WRITE_TOOLS, capture_output_evidence,
    remaining_file_action_graph, validate_file_plan,
    validate_graph as validate_file_graph,
)

MAX_WORKFLOW_NODES = 8
_READ_ALIASES = frozenset(READ_TOOLS)
_FILE_TOOLS = frozenset(WRITE_TOOLS)
_ID_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789_")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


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
    if not isinstance(nodes, (list, tuple)):
        raise ValueError("A mixed workflow must be a list or tuple")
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


def encode_workflow_graph(nodes):
    """Encode metadata only; paths, names and exact arguments are excluded."""
    nodes = validate_workflow_graph(nodes)
    return json.dumps(
        [{"key": node.key, "kind": node.kind, "tool": node.tool,
          "dependencies": list(node.dependencies)} for node in nodes],
        ensure_ascii=False, separators=(",", ":"),
    )


def _validate_workflow_evidence(nodes, evidence):
    if not isinstance(evidence, dict):
        raise ValueError("Invalid mixed workflow evidence")
    by_key = {node.key: node for node in nodes}
    for key, item in evidence.items():
        if not isinstance(key, str) or key not in by_key:
            raise ValueError("Mixed workflow evidence references an unknown node")
        node = by_key[key]
        if node.kind != "file_write" or not isinstance(item, dict):
            raise ValueError("Only file-write nodes can have output evidence")
        if node.tool in {"copy_file", "move_file"}:
            if (set(item) != {"kind", "size", "sha256"} or item.get("kind") != "file"
                    or type(item.get("size")) is not int or item["size"] < 0
                    or not isinstance(item.get("sha256"), str) or not _SHA256.fullmatch(item["sha256"])):
                raise ValueError("Invalid file output evidence")
        elif node.tool == "create_folder":
            if (set(item) != {"kind", "device", "inode"} or item.get("kind") != "directory"
                    or type(item.get("device")) is not int or item["device"] < 0
                    or type(item.get("inode")) is not int or item["inode"] < 0):
                raise ValueError("Invalid directory output evidence")
        else:
            if (set(item) != {"kind", "entries", "bytes", "sha256"} or item.get("kind") != "tree"
                    or type(item.get("entries")) is not int or item["entries"] < 0
                    or type(item.get("bytes")) is not int or item["bytes"] < 0
                    or not isinstance(item.get("sha256"), str) or not _SHA256.fullmatch(item["sha256"])):
                raise ValueError("Invalid extracted-tree output evidence")
    return evidence


def encode_workflow_resume_payload(nodes, evidence=None):
    """Encode exact plan arguments and typed output evidence for encrypted storage."""
    nodes = validate_workflow_graph(nodes)
    evidence = _validate_workflow_evidence(nodes, {} if evidence is None else evidence)
    payload = {
        "version": 1,
        "nodes": [
            {"key": node.key, "kind": node.kind, "tool": node.tool,
             "arguments": node.arguments, "dependencies": list(node.dependencies)}
            for node in nodes
        ],
        "evidence": evidence,
    }
    try:
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    except (TypeError, ValueError) as exc:
        raise ValueError("Mixed workflow payload is not JSON serializable") from exc


def decode_workflow_resume_payload(raw):
    """Decode and strictly validate an encrypted mixed-workflow resume payload."""
    try:
        payload = json.loads(raw)
        if (not isinstance(payload, dict) or set(payload) != {"version", "nodes", "evidence"}
                or type(payload["version"]) is not int or payload["version"] != 1
                or not isinstance(payload["nodes"], list) or not isinstance(payload["evidence"], dict)):
            raise ValueError
        nodes = []
        for item in payload["nodes"]:
            if (not isinstance(item, dict)
                    or set(item) != {"key", "kind", "tool", "arguments", "dependencies"}
                    or not isinstance(item["arguments"], dict)
                    or not isinstance(item["dependencies"], list)
                    or not all(isinstance(dep, str) for dep in item["dependencies"])):
                raise ValueError
            nodes.append(WorkflowNode(
                item["key"], item["kind"], item["tool"], dict(item["arguments"]),
                tuple(item["dependencies"]),
            ))
        nodes = validate_workflow_graph(nodes)
        evidence = _validate_workflow_evidence(nodes, payload["evidence"])
        return nodes, evidence
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid encrypted mixed workflow resume payload") from exc



def remaining_workflow_graph(nodes, steps, files=None, evidence=None):
    """Re-run safe reads, skip verified writes, and reject uncertain mutations."""
    nodes = validate_workflow_graph(nodes)
    try:
        steps = list(steps)
    except TypeError as exc:
        raise ValueError("Mixed workflow ledger must be a sequence") from exc
    if len(steps) != len(nodes):
        raise ValueError("Mixed workflow ledger does not match its plan")
    evidence = _validate_workflow_evidence(nodes, {} if evidence is None else evidence)

    completed = set()
    states = {}
    allowed_states = {"planned", "pending", "unknown", "returned", "rejected", "skipped"}
    for ordinal, (node, step) in enumerate(zip(nodes, steps), 1):
        if not isinstance(step, dict):
            raise ValueError("Invalid mixed workflow ledger step")
        expected_tool = READ_TOOLS[node.tool] if node.kind == "read" else node.tool
        state = step.get("state")
        if (step.get("step") != ordinal or step.get("tool") != expected_tool
                or state not in allowed_states):
            raise ValueError("Mixed workflow ledger does not match its plan")
        if node.kind == "file_write" and state in {"pending", "unknown"}:
            raise ValueError("An uncertain write must be reconciled before resumption")
        if state == "returned":
            if not all(dependency in completed for dependency in node.dependencies):
                raise ValueError("A completed mixed step lacks a completed dependency")
            completed.add(node.key)
        states[node.key] = state

    file_nodes = tuple(
        FileActionNode(
            node.key, node.tool, node.arguments,
            tuple(dep for dep in node.dependencies
                  if any(candidate.key == dep and candidate.kind == "file_write" for candidate in nodes)),
        )
        for node in nodes if node.kind == "file_write"
    )
    remaining_files = ()
    if file_nodes:
        file_steps = [
            {"step": ordinal, "tool": node.tool, "state": states[node.key]}
            for ordinal, node in enumerate(file_nodes, 1)
        ]
        remaining_files = remaining_file_action_graph(file_nodes, file_steps, files, evidence)
    remaining_file_by_key = {node.key: node for node in remaining_files}

    completed_writes = {
        node.key for node in nodes
        if node.kind == "file_write" and states[node.key] == "returned"
    }
    remaining = []
    for node in nodes:
        # Read results are intentionally not persisted. Re-run every read-only
        # observation on resume so a crash cannot silently discard its result.
        if node.kind == "file_write" and node.key in completed_writes:
            continue
        if node.kind == "read":
            arguments = {}
        else:
            file_node = remaining_file_by_key.get(node.key)
            if file_node is None:
                raise ValueError("Unfinished file-write step is missing from its recovery graph")
            arguments = file_node.arguments
        dependencies = tuple(dep for dep in node.dependencies if dep not in completed_writes)
        remaining.append(WorkflowNode(node.key, node.kind, node.tool, arguments, dependencies))
    return validate_workflow_graph(remaining) if remaining else ()



def execute_mixed_workflow_graph(
    nodes, files, read, publish, checkpoint, *, permitted, cancelled, record_result
):
    """Execute one approved mixed DAG step at a time with durable evidence.

    Read results stay in memory and are never interpolated into file arguments.
    File mutations are checkpointed before dispatch. When an encrypted resume
    payload is available, output evidence is stored before a write is marked returned.
    """
    nodes = validate_workflow_graph(nodes)
    file_nodes = tuple(
        FileActionNode(
            node.key, node.tool, node.arguments,
            tuple(dep for dep in node.dependencies
                  if any(candidate.key == dep and candidate.kind == "file_write"
                         for candidate in nodes)),
        )
        for node in nodes if node.kind == "file_write"
    )
    file_plan = validate_file_plan(file_nodes, files) if file_nodes else {"targets": {}}
    outputs = {}
    returned = set()
    failed = set()
    results = []
    any_failure = False

    def checkpoint_step(ordinal, tool, state):
        try:
            return checkpoint(ordinal, tool, state) is True
        except Exception:
            return False

    def skip_suffix(start):
        for later_ordinal, later in enumerate(nodes[start:], start + 1):
            later_tool = READ_TOOLS[later.tool] if later.kind == "read" else later.tool
            checkpoint_step(later_ordinal, later_tool, "skipped")

    for ordinal, node in enumerate(nodes, 1):
        tool = READ_TOOLS[node.tool] if node.kind == "read" else node.tool
        if cancelled() or not permitted():
            checkpoint_step(ordinal, tool, "skipped")
            skip_suffix(ordinal)
            return "stopped", "توقفت الخطة قبل الخطوة التالية. راجع سجل المهمة قبل المتابعة."

        if any(dependency not in returned for dependency in node.dependencies):
            checkpoint_step(ordinal, tool, "skipped")
            failed.add(node.key)
            any_failure = True
            results.append(
                f"{node.key}: تم التخطي لأن خطوة تعتمد عليها لم تكتمل."
            )
            continue

        try:
            publish(ordinal, node)
        except Exception:
            pass
        if not checkpoint_step(ordinal, tool, "pending"):
            skip_suffix(ordinal)
            return "unverified", "تعذر تسجيل الخطوة قبل إرسالها؛ لم أبدأ هذه الخطوة. راجع سجل المهمة."

        if cancelled() or not permitted():
            checkpoint_step(ordinal, tool, "skipped")
            skip_suffix(ordinal)
            return "stopped", "توقفت الخطة قبل إرسال الإجراء. لم أبدأ هذه الخطوة."

        if node.kind == "read":
            try:
                detail = str(read(tool) or "")
            except Exception:
                checkpoint_step(ordinal, tool, "rejected")
                failed.add(node.key)
                any_failure = True
                results.append(f"{node.key}: تعذرت القراءة؛ لم تُنفّذ الخطوات المعتمدة عليها.")
                continue
            if not checkpoint_step(ordinal, tool, "returned"):
                skip_suffix(ordinal)
                return "unverified", "وصلت نتيجة القراءة لكن تعذر تثبيت سجلها. أعد فحص المهمة قبل المتابعة."
            returned.add(node.key)
            if len(detail) > 1400:
                detail = detail[:1360].rstrip() + "\n... تم اختصار نتيجة القراءة."
            results.append(f"{node.key} — {tool}:\n{detail}")
            continue

        args = node.arguments
        expected = file_plan["targets"][node.key]
        try:
            if node.tool == "create_folder":
                parent = outputs[args["parent_from"]] if "parent_from" in args else args["parent"]
                action_result = files.create_folder(parent, args["name"])
            elif node.tool in {"copy_file", "move_file"}:
                source = outputs[args["source_from"]] if "source_from" in args else args["source"]
                destination = (
                    outputs[args["destination_from"]]
                    if "destination_from" in args else args["destination_folder"]
                )
                if node.tool == "copy_file":
                    action_result = files.copy_file(source, destination, args.get("new_name", ""))
                else:
                    action_result = files.move_file(source, destination, args.get("new_name", ""))
            else:
                source = outputs[args["path_from"]] if "path_from" in args else args["path"]
                destination = (
                    outputs[args["destination_from"]]
                    if "destination_from" in args else args["destination_folder"]
                )
                action_result = files.extract_zip(
                    source, destination, args["new_name"], cancelled=cancelled
                )
            if not isinstance(action_result, dict) or action_result.get("path") != expected:
                raise AmbiguousDesktopAction(
                    "A file action returned a path outside its reviewed plan"
                )
            outputs[node.key] = action_result["path"]
        except AmbiguousDesktopAction:
            checkpoint_step(ordinal, tool, "unknown")
            skip_suffix(ordinal)
            return "unverified", (
                f"توقفت الخطة عند الخطوة {ordinal} والنتيجة غير مؤكدة. "
                "افحص الوجهة وسوِّ السجل قبل أي إعادة."
            )
        except Exception:
            checkpoint_step(ordinal, tool, "rejected")
            skip_suffix(ordinal)
            return "failed", (
                f"تعذرت الخطوة {ordinal}. أوقفت بقية الخطة ولم أرسل أي كتابة لاحقة."
            )

        try:
            evidence = capture_output_evidence(
                files,
                FileActionNode(node.key, node.tool, node.arguments, ()),
                expected,
            )
            recorded = record_result(ordinal, tool, evidence)
        except Exception:
            recorded = False
        if recorded is not True:
            # The side effect may already exist. Keep the pending receipt as an
            # unresolved mutation; never turn it into a safe retry.
            checkpoint_step(ordinal, tool, "unknown")
            skip_suffix(ordinal)
            return "unverified", (
                f"اكتملت الخطوة {ordinal} لكن تعذر حفظ دليل نتيجتها. "
                "افحص الوجهة قبل أي متابعة."
            )

        returned.add(node.key)
        results.append(f"{node.key} — {tool}: اكتملت الكتابة وتحققت بصمة الناتج.")
        if cancelled() or not permitted():
            skip_suffix(ordinal)
            return "stopped", f"اكتملت الخطوة {ordinal}. أوقفت الخطة قبل الخطوة التالية."

    state = "failed" if any_failure or len(returned) != len(nodes) else "done"
    result = "\n\n".join(results) or "اكتملت الخطة دون خطوات متبقية."
    if len(result) > 6000:
        result = result[:5960].rstrip() + "\n\n... تم اختصار بقية النتيجة."
    return state, result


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
