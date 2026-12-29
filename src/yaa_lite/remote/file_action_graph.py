"""Validated, bounded file-mutation dependency plans.

Plans are previewed and owner-approved before execution. Only a small allowlist
of no-overwrite file operations is available; model output is never executable
code. The visible ledger stores node/tool/dependency metadata only. Exact write arguments
are retained separately only as an authenticated encrypted resume payload.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path
from dataclasses import dataclass

from .desktop import AmbiguousDesktopAction
from .files import (
    FileOperationCancelled,
    MAX_TRANSFER,
    MAX_ZIP_ENTRIES,
    MAX_ZIP_UNPACKED,
    _check_cancelled,
)

WRITE_TOOLS = ("create_folder", "copy_file", "move_file", "extract_zip")
_ID = re.compile(r"[a-z][a-z0-9_]{0,15}")
_MAX_PATH = 500
_MAX_NODES = 8


@dataclass(frozen=True)
class FileActionNode:
    key: str
    tool: str
    arguments: dict
    dependencies: tuple[str, ...] = ()


def _fields(arguments, required, optional):
    if not isinstance(arguments, dict) or not required <= set(arguments) or set(arguments) - required - optional:
        raise ValueError("Invalid file action arguments")
    for key, value in arguments.items():
        if not isinstance(value, str) or len(value) > _MAX_PATH or "\x00" in value:
            raise ValueError("Invalid file action argument value")


def validate_graph(nodes):
    if not isinstance(nodes, (list, tuple)) or not 1 <= len(nodes) <= _MAX_NODES:
        raise ValueError("A file action graph must contain between one and eight nodes")
    by_key = {}
    for node in nodes:
        if not isinstance(node, FileActionNode) or not _ID.fullmatch(node.key) or node.key in by_key:
            raise ValueError("Invalid or duplicate file action key")
        if node.tool not in WRITE_TOOLS or not isinstance(node.arguments, dict):
            raise ValueError("Unsupported file action")
        args = node.arguments
        if node.tool == "create_folder":
            _fields(args, {"name"}, {"parent", "parent_from"})
            if ("parent" in args) == ("parent_from" in args):
                raise ValueError("A folder needs exactly one literal or referenced parent")
            if "parent_from" in args and len(args["parent_from"]) > 32:
                raise ValueError("Invalid parent reference")
            if len(args["name"]) > 180:
                raise ValueError("Invalid folder name")
        elif node.tool in {"copy_file", "move_file"}:
            _fields(args, set(), {"source", "source_from", "destination_folder",
                                  "destination_from", "new_name"})
            if ("source" in args) == ("source_from" in args):
                raise ValueError("A file action needs exactly one literal or referenced source")
            if ("destination_folder" in args) == ("destination_from" in args):
                raise ValueError("A file action needs exactly one literal or referenced destination")
            if "source_from" in args and len(args["source_from"]) > 32:
                raise ValueError("Invalid source reference")
            if "destination_from" in args and len(args["destination_from"]) > 32:
                raise ValueError("Invalid destination reference")
            if "new_name" in args and len(args["new_name"]) > 180:
                raise ValueError("Invalid file name")
        else:
            _fields(args, {"new_name"}, {"path", "path_from", "destination_folder",
                                         "destination_from"})
            if ("path" in args) == ("path_from" in args):
                raise ValueError("ZIP extraction needs exactly one literal or referenced archive")
            if ("destination_folder" in args) == ("destination_from" in args):
                raise ValueError("ZIP extraction needs exactly one literal or referenced destination")
            if "path_from" in args and len(args["path_from"]) > 32:
                raise ValueError("Invalid archive reference")
            if "destination_from" in args and len(args["destination_from"]) > 32:
                raise ValueError("Invalid destination reference")
            if len(args["new_name"]) > 180:
                raise ValueError("Invalid extraction folder name")
        if not isinstance(node.dependencies, tuple) or len(set(node.dependencies)) != len(node.dependencies):
            raise ValueError("Invalid file action dependencies")
        if any(not isinstance(dep, str) or not _ID.fullmatch(dep) for dep in node.dependencies):
            raise ValueError("Invalid file action dependency")
        by_key[node.key] = node

    ordered = []
    pending = list(nodes)
    emitted = set()
    while pending:
        ready = next((node for node in pending if all(dep in emitted for dep in node.dependencies)), None)
        if ready is None:
            raise ValueError("File action graph has a missing dependency or cycle")
        if any(dep not in by_key for dep in ready.dependencies):
            raise ValueError("File action graph references an unknown dependency")
        pending.remove(ready)
        ordered.append(ready)
        emitted.add(ready.key)

    for node in ordered:
        args = node.arguments
        references = (
            ("parent_from", "directory"),
            ("destination_from", "directory"),
            ("source_from", "file"),
            ("path_from", "file"),
        )
        for field, expected_type in references:
            reference = args.get(field)
            if reference is None:
                continue
            if reference not in by_key or reference not in node.dependencies:
                raise ValueError("Typed output reference must name a declared dependency")
            producer = by_key[reference]
            if expected_type == "directory" and producer.tool not in {"create_folder", "extract_zip"}:
                raise ValueError("Directory references must come from create_folder or extract_zip")
            if expected_type == "file" and producer.tool not in {"copy_file", "move_file"}:
                raise ValueError("File references must come from copy_file or move_file")
    return tuple(ordered)


def parse_model_graph(arguments):
    """Parse a strict model proposal; filesystem checks happen in validate_file_plan."""
    if not isinstance(arguments, dict) or set(arguments) != {"nodes"}:
        raise ValueError("Invalid file action graph envelope")
    raw_nodes = arguments["nodes"]
    if not isinstance(raw_nodes, list) or not 1 <= len(raw_nodes) <= _MAX_NODES:
        raise ValueError("A file action graph needs 1 to 8 nodes")

    allowed = {
        "key", "tool", "depends_on", "parent", "parent_from", "name",
        "source", "source_from", "destination_folder", "destination_from", "new_name", "path", "path_from",
    }
    nodes = []
    for raw in raw_nodes:
        if (not isinstance(raw, dict) or set(raw) - allowed
                or not {"key", "tool"} <= set(raw)):
            raise ValueError("Invalid model file action node")
        tool = raw["tool"]
        dependencies = raw.get("depends_on", [])
        if tool not in WRITE_TOOLS or not isinstance(dependencies, list) or not all(
                isinstance(dep, str) for dep in dependencies):
            raise ValueError("Tool or dependencies are not allowed")
        node_arguments = {key: value for key, value in raw.items()
                          if key not in {"key", "tool", "depends_on"}}
        nodes.append(FileActionNode(raw["key"], tool, node_arguments, tuple(dependencies)))
    return validate_graph(nodes)


def planner_tool_schema():
    """Expose only bounded file operations; no shell, delete, overwrite or arbitrary UI tools."""
    return {
        "type": "function",
        "function": {
            "name": "prepare_file_action_graph",
            "description": (
                "Propose a small owner-reviewable plan using only create_folder, copy_file, "
                "move_file and extract_zip. Use relative paths supplied by the owner or shown "
                "in the shared-folder inventory. Use parent_from/destination_from only to "
                "reference a preceding create_folder or extract_zip directory output. Use source_from/path_from only "
                "to reference a preceding copy_file or move_file output. Include every "
                "referenced key in depends_on. "
                "Never invent paths or propose deletion, overwrite, shell commands, upload, "
                "publishing, clicks, typing, passwords or unrelated actions."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "nodes": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": _MAX_NODES,
                        "items": {
                            "type": "object",
                            "properties": {
                                "key": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                "tool": {"type": "string", "enum": list(WRITE_TOOLS)},
                                "depends_on": {
                                    "type": "array", "maxItems": _MAX_NODES - 1,
                                    "items": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                },
                                "parent": {"type": "string", "maxLength": _MAX_PATH},
                                "parent_from": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                "name": {"type": "string", "maxLength": 180},
                                "source": {"type": "string", "maxLength": _MAX_PATH},
                                "source_from": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                "destination_folder": {"type": "string", "maxLength": _MAX_PATH},
                                "destination_from": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                "new_name": {"type": "string", "maxLength": 180},
                                "path": {"type": "string", "maxLength": _MAX_PATH},
                                "path_from": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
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
    """Persist graph structure only; never persist paths, names or file arguments."""
    return json.dumps(
        [{"key": node.key, "tool": node.tool, "dependencies": list(node.dependencies)}
         for node in validate_graph(nodes)],
        ensure_ascii=False, separators=(",", ":"),
    )



def encode_resume_payload(nodes, evidence=None):
    """Encode the exact approved plan for encrypted, owner-consented resumption."""
    nodes = validate_graph(nodes)
    evidence = evidence or {}
    keys = {node.key for node in nodes}
    if not isinstance(evidence, dict) or set(evidence) - keys:
        raise ValueError("Invalid file action evidence")
    return json.dumps({
        "version": 1,
        "nodes": [
            {"key": node.key, "tool": node.tool, "arguments": node.arguments,
             "dependencies": list(node.dependencies)}
            for node in nodes
        ],
        "evidence": evidence,
    }, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def decode_resume_payload(raw):
    """Decode and strictly validate an encrypted file-action resume payload."""
    try:
        payload = json.loads(raw)
        if (not isinstance(payload, dict) or set(payload) != {"version", "nodes", "evidence"}
                or payload["version"] != 1 or not isinstance(payload["nodes"], list)
                or not isinstance(payload["evidence"], dict)):
            raise ValueError
        nodes = []
        for item in payload["nodes"]:
            if (not isinstance(item, dict)
                    or set(item) != {"key", "tool", "arguments", "dependencies"}
                    or not isinstance(item["dependencies"], list)):
                raise ValueError
            nodes.append(FileActionNode(
                item["key"], item["tool"], item["arguments"], tuple(item["dependencies"])
            ))
        nodes = validate_graph(nodes)
        evidence = payload["evidence"]
        if set(evidence) - {node.key for node in nodes}:
            raise ValueError
        for item in evidence.values():
            if not isinstance(item, dict) or item.get("kind") not in {"directory", "file", "tree"}:
                raise ValueError
        return nodes, evidence
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("Invalid encrypted file action resume payload") from exc


def _node_target(node, outputs, files=None):
    args = node.arguments
    if node.tool == "create_folder":
        parent = outputs.get(args["parent_from"]) if "parent_from" in args else args["parent"]
        if parent is None:
            raise ValueError("A completed folder dependency is unavailable")
        name = files.name(args["name"]) if files is not None else args["name"]
        return _child(parent, name)

    if node.tool in {"copy_file", "move_file"}:
        source = outputs.get(args["source_from"]) if "source_from" in args else args["source"]
        destination = (outputs.get(args["destination_from"]) if "destination_from" in args
                       else args["destination_folder"])
        if source is None or destination is None:
            raise ValueError("A completed file dependency is unavailable")
        name = args.get("new_name") or source.replace("\\", "/").rsplit("/", 1)[-1]
    else:
        source = outputs.get(args["path_from"]) if "path_from" in args else args["path"]
        destination = (outputs.get(args["destination_from"]) if "destination_from" in args
                       else args["destination_folder"])
        if source is None or destination is None:
            raise ValueError("A completed ZIP dependency is unavailable")
        name = args["new_name"]
    name = files.name(name) if files is not None else name
    return _child(destination, name)


def _hash_regular_file(path, *, cancelled=None):
    _check_cancelled(cancelled, 'أُوقف التحقق من الملف.')
    before = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_TRANSFER:
        raise ValueError("A completed file output is not a supported regular file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags)
    digest = hashlib.sha256()
    with os.fdopen(descriptor, "rb") as stream:
        opened = os.fstat(stream.fileno())
        identity_before = (
            before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns
        )
        identity_opened = (
            opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns
        )
        if identity_before != identity_opened or not stat.S_ISREG(opened.st_mode):
            raise ValueError("A completed file changed before it could be verified")
        while True:
            _check_cancelled(cancelled, 'أُوقف التحقق من الملف.')
            block = stream.read(65536)
            if not block:
                break
            digest.update(block)
        after_open = os.fstat(stream.fileno())
    after_path = path.stat(follow_symlinks=False)
    identity_after_open = (
        after_open.st_dev, after_open.st_ino, after_open.st_size,
        after_open.st_mtime_ns, after_open.st_ctime_ns,
    )
    identity_after_path = (
        after_path.st_dev, after_path.st_ino, after_path.st_size,
        after_path.st_mtime_ns, after_path.st_ctime_ns,
    )
    if identity_before != identity_after_open or identity_before != identity_after_path:
        raise ValueError("A completed file changed while it was being verified")
    return {"kind": "file", "size": int(before.st_size), "sha256": digest.hexdigest()}


def _hash_directory(path, *, cancelled=None):
    """Hash a bounded extracted tree without following links or special files."""
    _check_cancelled(cancelled, 'أُوقف التحقق من مجلد الملفات.')
    digest = hashlib.sha256()
    entries = 0
    total_bytes = 0
    def raise_walk_error(error):
        raise error

    for current, directories, filenames in os.walk(
        path, topdown=True, followlinks=False, onerror=raise_walk_error
    ):
        _check_cancelled(cancelled, 'أُوقف التحقق من مجلد الملفات.')
        directories.sort(key=str.casefold)
        filenames.sort(key=str.casefold)
        parent = Path(current)
        for name in directories:
            _check_cancelled(cancelled, 'أُوقف التحقق من مجلد الملفات.')
            item = parent / name
            if item.is_symlink() or not item.is_dir():
                raise ValueError("An extracted directory contains an unsafe entry")
            relative = item.relative_to(path).as_posix()
            digest.update(b"D\x00" + relative.encode("utf-8") + b"\x00")
            entries += 1
        for name in filenames:
            _check_cancelled(cancelled, 'أُوقف التحقق من مجلد الملفات.')
            item = parent / name
            if item.is_symlink():
                raise ValueError("An extracted directory contains a symbolic link")
            metadata = item.stat(follow_symlinks=False)
            if not stat.S_ISREG(metadata.st_mode):
                raise ValueError("An extracted directory contains a special file")
            total_bytes += metadata.st_size
            entries += 1
            if entries > MAX_ZIP_ENTRIES or total_bytes > MAX_ZIP_UNPACKED:
                raise ValueError("An extracted directory exceeds the verification limit")
            relative = item.relative_to(path).as_posix()
            evidence = _hash_regular_file(item, cancelled=cancelled)
            digest.update(b"F\x00" + relative.encode("utf-8") + b"\x00")
            digest.update(str(evidence["size"]).encode("ascii") + b"\x00")
            digest.update(bytes.fromhex(evidence["sha256"]))
    return {"kind": "tree", "entries": entries, "bytes": total_bytes,
            "sha256": digest.hexdigest()}


def capture_output_evidence(files, node, target, *, cancelled=None):
    """Capture a bounded content identity after a file action has completed."""
    _check_cancelled(cancelled, 'أُوقف التحقق من ناتج العملية.')
    if node.tool in {"copy_file", "move_file"}:
        path = files._mutation_path(target, file=True)
        return _hash_regular_file(path, cancelled=cancelled)
    path = files._mutation_path(target)
    if not path.is_dir():
        raise ValueError("A completed directory output is missing")
    if node.tool == "extract_zip":
        return _hash_directory(path, cancelled=cancelled)
    metadata = path.stat(follow_symlinks=False)
    return {"kind": "directory", "device": int(metadata.st_dev), "inode": int(metadata.st_ino)}


def _require_move_source_absent(files, node, outputs):
    """Only a missing final component under an accessible directory proves absence."""
    args = node.arguments
    source = outputs[args["source_from"]] if "source_from" in args else args["source"]
    parent, _, name = source.rpartition("/")
    directory = files._mutation_path(parent)
    before = directory.stat(follow_symlinks=False)
    if not stat.S_ISDIR(before.st_mode):
        raise ValueError("Cannot verify the original source directory")
    name = files.name(name)
    try:
        (directory / name).stat(follow_symlinks=False)
    except FileNotFoundError:
        # A disconnected volume or a renamed directory can also produce ENOENT.
        current = files._mutation_path(parent)
        after = current.stat(follow_symlinks=False)
        if current == directory and stat.S_ISDIR(after.st_mode) and os.path.samestat(before, after):
            return
        raise ValueError("Cannot verify the original source directory")
    raise ValueError("A completed move still has its original source")


def capture_reconciled_output(files, node, outputs, prior_evidence):
    """Capture the current output without replaying an interrupted action."""
    evidence = capture_output_evidence(files, node, outputs[node.key])
    if node.tool == "move_file":
        _require_move_source_absent(files, node, outputs)
        source_key = node.arguments.get("source_from")
        if source_key is not None and prior_evidence.get(source_key) != evidence:
            raise ValueError("Moved content does not match the previous output")
    return evidence


def _verify_completed_output(files, node, target, evidence, outputs):
    if node.tool in {"copy_file", "move_file"}:
        path = files._mutation_path(target, file=True)
        if not path.is_file():
            raise ValueError("A completed file output is missing")
        if evidence is not None:
            actual = _hash_regular_file(path)
            if evidence != actual:
                raise ValueError("A completed file output changed after the previous run")
        if node.tool == "move_file":
            _require_move_source_absent(files, node, outputs)
        return

    path = files._mutation_path(target)
    if not path.is_dir():
        raise ValueError("A completed directory output is missing")
    if evidence is None:
        return
    if node.tool == "extract_zip":
        if evidence != _hash_directory(path):
            raise ValueError("An extracted directory changed after the previous run")
    elif evidence.get("kind") != "directory":
        raise ValueError("A completed folder identity is invalid")
    else:
        metadata = path.stat(follow_symlinks=False)
        if (evidence.get("device") != int(metadata.st_dev)
                or evidence.get("inode") != int(metadata.st_ino)):
            raise ValueError("A completed folder was replaced after the previous run")


def remaining_file_action_graph(nodes, steps, files=None, evidence=None):
    """Return only unfinished writes; verify and never replay completed outputs."""
    nodes = validate_graph(nodes)
    steps = list(steps)
    if len(steps) != len(nodes):
        raise ValueError("File action ledger does not match its plan")
    completed = set()
    states = {}
    for ordinal, (node, step) in enumerate(zip(nodes, steps), 1):
        state = step.get("state")
        if (step.get("step") != ordinal or step.get("tool") != node.tool
                or state not in {"planned", "pending", "unknown", "returned", "rejected", "skipped"}):
            raise ValueError("Invalid file action ledger")
        if state in {"pending", "unknown"}:
            raise ValueError("An uncertain write must be reconciled before resumption")
        states[node.key] = state
        if state == "returned":
            if not all(dependency in completed for dependency in node.dependencies):
                raise ValueError("A completed write lacks a completed dependency")
            completed.add(node.key)

    outputs = {}
    for node in nodes:
        outputs[node.key] = _node_target(node, outputs, files)

    evidence = evidence or {}
    consumed_by_completed_move = {}
    for node in nodes:
        if (node.tool == "move_file" and states[node.key] == "returned"
                and "source_from" in node.arguments):
            consumed_by_completed_move[node.arguments["source_from"]] = node.key
    for source_key, move_key in consumed_by_completed_move.items():
        source_evidence = evidence.get(source_key)
        move_evidence = evidence.get(move_key)
        if source_evidence is not None and move_evidence is not None and source_evidence != move_evidence:
            raise ValueError("A moved file no longer matches its completed source output")

    for node in nodes:
        if states[node.key] != "returned" or node.key in consumed_by_completed_move:
            continue
        if files is not None:
            _verify_completed_output(files, node, outputs[node.key], evidence.get(node.key), outputs)

    remaining = []
    reference_fields = (
        ("parent_from", "parent"),
        ("destination_from", "destination_folder"),
        ("source_from", "source"),
        ("path_from", "path"),
    )
    for node in nodes:
        if node.key in completed:
            continue
        arguments = dict(node.arguments)
        for reference_field, literal_field in reference_fields:
            reference = arguments.get(reference_field)
            if reference in completed:
                arguments.pop(reference_field)
                arguments[literal_field] = outputs[reference]
        dependencies = tuple(dep for dep in node.dependencies if dep not in completed)
        remaining.append(FileActionNode(node.key, node.tool, arguments, dependencies))
    return validate_graph(remaining) if remaining else ()


def _child(parent, name):
    return "/".join(part for part in (str(parent).strip("/"), name) if part)


def _existing_file(files, relative):
    """Resolve an existing regular file inside the shared area without following links."""
    path = files._mutation_path(relative, file=True)
    metadata = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(metadata.st_mode):
        raise ValueError("A source must be an existing regular file")
    return path


def _existing_directory(files, relative):
    path = files._mutation_path(relative)
    if not path.is_dir():
        raise ValueError("A destination must be an existing folder")
    return path


def validate_file_plan(nodes, files):
    """Validate source identity, destination scope, collisions and typed output references."""
    if files is None:
        raise ValueError("Shared file area is unavailable")
    nodes = validate_graph(nodes)
    outputs = {}
    folder_outputs = {}
    sources = {}
    targets = {}
    source_sizes = {}
    reserved = set()
    used_sources = set()

    for node in nodes:
        args = node.arguments
        if node.tool == "create_folder":
            planned_parent = "parent_from" in args
            parent = outputs.get(args["parent_from"]) if planned_parent else args["parent"]
            if planned_parent:
                if parent is None:
                    raise ValueError("Referenced folder output is unavailable")
            else:
                _existing_directory(files, parent)
            name = files.name(args["name"])
            if planned_parent:
                relative = _child(parent, name)
            else:
                _, relative = files._destination(parent, name)
            key = relative.casefold()
            if key in reserved or len(relative) > _MAX_PATH:
                raise ValueError("Two planned operations target the same path")
            reserved.add(key)
            outputs[node.key] = relative
            folder_outputs[node.key] = relative
            targets[node.key] = relative
            continue

        if node.tool in {"copy_file", "move_file"}:
            source_reference = args.get("source_from")
            source = outputs.get(source_reference) if source_reference else args.get("source")
        else:
            source_reference = args.get("path_from")
            source = outputs.get(source_reference) if source_reference else args.get("path")
        if source is None:
            raise ValueError("A referenced file output is unavailable")
        sources[node.key] = source
        if source_reference:
            source_size = source_sizes.get(source_reference)
            if source_size is None:
                raise ValueError("A referenced output is not a file")
        else:
            source_path = _existing_file(files, source)
            metadata = source_path.stat(follow_symlinks=False)
            if metadata.st_size > MAX_TRANSFER:
                raise ValueError("A source file exceeds 256 MiB")
            source_size = metadata.st_size
        source_key = source.casefold()
        if source_key in used_sources:
            raise ValueError("A source file cannot be consumed more than once in one plan")
        used_sources.add(source_key)

        destination_reference = args.get("destination_from")
        destination = outputs.get(destination_reference) if destination_reference else args.get("destination_folder")
        if destination is None:
            raise ValueError("A referenced destination folder is unavailable")
        if not destination_reference:
            _existing_directory(files, destination)

        if node.tool in {"copy_file", "move_file"}:
            source_name = source.replace("\\", "/").rsplit("/", 1)[-1]
            name = files.name(args.get("new_name") or source_name)
        else:
            name = files.name(args["new_name"])
        if destination_reference:
            relative = _child(destination, name)
        else:
            _, relative = files._destination(destination, name)
        key = relative.casefold()
        if key in reserved or len(relative) > _MAX_PATH:
            raise ValueError("Two planned operations target the same path")
        reserved.add(key)
        outputs[node.key] = relative
        targets[node.key] = relative
        if node.tool in {"copy_file", "move_file"}:
            source_sizes[node.key] = source_size
        elif node.tool == "extract_zip":
            source_sizes[node.key] = source_size
            folder_outputs[node.key] = relative

    return {"targets": targets, "folder_outputs": folder_outputs,
            "outputs": outputs, "sources": sources, "source_sizes": source_sizes}


def preview_graph(nodes, files):
    nodes = validate_graph(nodes)
    plan = validate_file_plan(nodes, files)
    lines = ["خطة ملفات مقترحة — لا يبدأ أي تغيير قبل موافقتك:"]
    for ordinal, node in enumerate(nodes, 1):
        args = node.arguments
        target = plan["targets"][node.key]
        if node.tool == "create_folder":
            lines.append(f"{ordinal}. إنشاء مجلد: {target}")
        elif node.tool == "copy_file":
            lines.append(f"{ordinal}. نسخ {plan['sources'][node.key]} إلى {target} ({plan['source_sizes'][node.key]} بايت)")
        elif node.tool == "move_file":
            lines.append(f"{ordinal}. نقل {plan['sources'][node.key]} إلى {target} ({plan['source_sizes'][node.key]} بايت)")
        else:
            lines.append(f"{ordinal}. فك ZIP {plan['sources'][node.key]} داخل {target} ({plan['source_sizes'][node.key]} بايت)")
        if node.dependencies:
            lines.append("   بعد: " + "، ".join(node.dependencies))
    lines.append("لن أستبدل ملفاً أو مجلداً موجوداً. عند نتيجة كتابة غير مؤكدة سأتوقف ولن أعيد الإجراء تلقائياً. هل توافق؟")
    result = "\n".join(lines)
    return result if len(result) <= 5000 else result[:4960].rstrip() + "\n... تم اختصار المعاينة."


def _record_checkpoint(checkpoint, ordinal, tool, state):
    try:
        return checkpoint(ordinal, tool, state) is True
    except Exception:
        return False


def execute_graph(nodes, files, publish, checkpoint, *, permitted, cancelled, record_result=None):
    """Run approved file actions in order; stop on the first failed or uncertain write."""
    nodes = validate_graph(nodes)
    plan = validate_file_plan(nodes, files)
    outputs = {}

    for ordinal, node in enumerate(nodes, 1):
        if cancelled() or not permitted():
            checkpoint(ordinal, node.tool, "skipped")
            return "stopped", "توقفت الخطة قبل الخطوة التالية. راجع سجل المهمة."
        publish(ordinal, node)
        if not _record_checkpoint(checkpoint, ordinal, node.tool, "pending"):
            return "failed", "تعذر تسجيل الخطوة قبل التنفيذ؛ لم أرسل أي تغيير."
        if cancelled() or not permitted():
            checkpoint(ordinal, node.tool, "skipped")
            return "stopped", "توقفت الخطة قبل إرسال الإجراء. لم أبدأ هذه الخطوة."

        args = node.arguments
        expected = plan["targets"][node.key]
        try:
            if node.tool == "create_folder":
                parent = outputs[args["parent_from"]] if "parent_from" in args else args["parent"]
                result = files.create_folder(parent, args["name"])
            elif node.tool == "copy_file":
                source = outputs[args["source_from"]] if "source_from" in args else args["source"]
                destination = (outputs[args["destination_from"]] if "destination_from" in args
                               else args["destination_folder"])
                result = files.copy_file(
                    source, destination, args.get("new_name", ""), cancelled=cancelled
                )
            elif node.tool == "move_file":
                source = outputs[args["source_from"]] if "source_from" in args else args["source"]
                destination = (outputs[args["destination_from"]] if "destination_from" in args
                               else args["destination_folder"])
                result = files.move_file(
                    source, destination, args.get("new_name", ""), cancelled=cancelled
                )
            else:
                path = outputs[args["path_from"]] if "path_from" in args else args["path"]
                destination = (outputs[args["destination_from"]] if "destination_from" in args
                               else args["destination_folder"])
                result = files.extract_zip(path, destination, args["new_name"], cancelled=cancelled)
            if result.get("path") != expected:
                # The mutation may already have happened. Treat a mismatched
                # post-write receipt as uncertain, never as a safe rejection.
                raise AmbiguousDesktopAction("A file action returned a path outside its reviewed plan")
            outputs[node.key] = result["path"]
        except FileOperationCancelled:
            if not _record_checkpoint(checkpoint, ordinal, node.tool, "rejected"):
                return "unverified", "أُوقفت عملية الملف قبل النشر، لكن تعذر تثبيت سجل الإيقاف."
            return "stopped", "أُوقفت عملية الملف قبل نشر الوجهة؛ بقي المصدر دون تغيير."
        except AmbiguousDesktopAction as exc:
            checkpoint(ordinal, node.tool, "unknown")
            return "unverified", f"توقفت الخطة عند الخطوة {ordinal} والنتيجة غير مؤكدة: {exc}"
        except Exception as exc:
            checkpoint(ordinal, node.tool, "rejected")
            return "failed", f"فشلت الخطوة {ordinal} بأمان: {exc}"

        if record_result is not None:
            try:
                evidence = capture_output_evidence(files, node, expected, cancelled=cancelled)
            except Exception:
                _record_checkpoint(checkpoint, ordinal, node.tool, "unknown")
                return "unverified", f"اكتملت الخطوة {ordinal} لكن تعذر تثبيت بصمة آمنة لنتيجتها. افحص الوجهة قبل أي متابعة."
            try:
                recorded = record_result(ordinal, node.tool, evidence)
            except Exception:
                recorded = False
            if recorded is not True:
                return "unverified", f"اكتملت الخطوة {ordinal} لكن تعذر حفظ سجل نتيجتها. افحص الوجهة قبل أي متابعة."
        elif not _record_checkpoint(checkpoint, ordinal, node.tool, "returned"):
            return "unverified", f"اكتملت الخطوة {ordinal} لكن تعذر تسجيل نجاحها. افحص الوجهة قبل أي إعادة."

        if cancelled() or not permitted():
            return "stopped", f"اكتملت الخطوة {ordinal}. أوقفت الخطة قبل الخطوة التالية."

    completed_paths = [outputs[node.key] for node in nodes]
    summary = "، ".join(completed_paths)
    return "done", f"اكتملت خطة الملفات: {summary}"


def requested_tools(text):
    """Return the exact operation types explicitly requested by the owner."""
    from ..agent.intent import explicit_example_only, normalized_command

    raw = str(text or "").strip()
    if not raw or explicit_example_only(raw):
        return ()
    value = normalized_command(raw).strip()
    if re.match(r"^(?:كيف|شو يعني|ما هو|ما هي|what is|how to|can you explain|why)\b", value):
        return ()
    if re.search(
        r"\b(?:don't|do not|never|not|delete|remove|upload|download|publish|share|send|email|open|click|type|press|rename|install)\b|"
        r"(?:لا|مش|بدون|احذف|احذفي|امسح|ارفع|انشر|شارك|ابعث|ابعت|افتح|اضغط|اكتب|غير اسم|اعد تسمية)",
        value,
    ):
        return ()

    create = bool(re.search(r"\b(?:create|make)\b|(?:انشئ|انشي|اعمل|سوي|جهز)", value))
    copy = bool(re.search(r"\bcopy\b|(?:انسخ|انسخي)", value))
    move = bool(re.search(r"\bmove\b|(?:انقل|انقلي)", value))
    extract = bool(re.search(r"\b(?:extract|unzip)\b|(?:فك|فكي|استخرج|استخرجي)", value))
    folder = bool(re.search(r"\b(?:folder|directory)\b|(?:مجلد|فولدر)", value))
    file = bool(re.search(r"\bfile\b|ملف", value))
    archive = bool(re.search(r"\b(?:zip|archive)\b|(?:زيب|ضغط)", value))
    new_folder = bool(re.search(r"\bnew\s+(?:folder|directory)\b|(?:مجلد|فولدر)\s+جديد(?:ة)?", value))

    actions = []
    if (create and folder) or (new_folder and file and (copy or move)):
        actions.append("create_folder")
    if copy and (file or archive):
        actions.append("copy_file")
    if move and (file or archive):
        actions.append("move_file")
    if extract and (file or archive):
        actions.append("extract_zip")
    return tuple(actions)


def validate_graph_for_request(text, nodes):
    """Reject extra or omitted mutation types relative to the owner's explicit request."""
    ordered = validate_graph(nodes)
    required = set(requested_tools(text))
    actual = {node.tool for node in ordered}
    if not required or actual != required:
        raise ValueError("The proposed operations do not match the owner's request")
    return ordered


def is_file_action_candidate(text):
    return bool(requested_tools(text))
