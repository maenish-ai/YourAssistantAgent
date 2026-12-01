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
from .files import MAX_TRANSFER, MAX_ZIP_ENTRIES, MAX_ZIP_UNPACKED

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
    """Validate node contracts and return a stable topological ordering."""
    nodes = tuple(nodes)
    if not 1 <= len(nodes) <= _MAX_NODES:
        raise ValueError("A file action graph needs 1 to 8 nodes")
    by_key = {}
    for node in nodes:
        if (not isinstance(node, FileActionNode) or not isinstance(node.key, str)
                or not _ID.fullmatch(node.key) or node.key in by_key
                or node.tool not in WRITE_TOOLS or not isinstance(node.arguments, dict)
                or not isinstance(node.dependencies, tuple)
                or not all(isinstance(dep, str) and _ID.fullmatch(dep) for dep in node.dependencies)
                or len(set(node.dependencies)) != len(node.dependencies)):
            raise ValueError("Invalid file action graph node")
        args = node.arguments
        if node.tool == "create_folder":
            _fields(args, {"name"}, {"parent", "parent_from"})
            if ("parent" in args) == ("parent_from" in args):
                raise ValueError("A folder needs exactly one literal or referenced parent")
        elif node.tool in {"copy_file", "move_file"}:
            _fields(args, {"source"}, {"destination_folder", "destination_from", "new_name"})
            if ("destination_folder" in args) == ("destination_from" in args):
                raise ValueError("A file operation needs exactly one destination")
        elif node.tool == "extract_zip":
            _fields(args, {"path", "new_name"}, {"destination_folder", "destination_from"})
            if ("destination_folder" in args) == ("destination_from" in args):
                raise ValueError("ZIP extraction needs exactly one destination")
        by_key[node.key] = node

    for node in nodes:
        if node.key in node.dependencies or any(dep not in by_key for dep in node.dependencies):
            raise ValueError("Invalid file action dependency")
        args = node.arguments
        reference = args.get("parent_from") or args.get("destination_from")
        if reference is not None:
            if (reference not in by_key or by_key[reference].tool != "create_folder"
                    or reference not in node.dependencies):
                raise ValueError("A folder reference must depend on a create_folder node")

    ordered = []
    completed = set()
    while len(ordered) < len(nodes):
        ready = next((node for node in nodes if node.key not in completed
                      and all(dep in completed for dep in node.dependencies)), None)
        if ready is None:
            raise ValueError("Cyclic file action graph")
        ordered.append(ready)
        completed.add(ready.key)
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
        "source", "destination_folder", "destination_from", "new_name", "path",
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
                "reference a preceding create_folder node, and include that key in depends_on. "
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
                                "destination_folder": {"type": "string", "maxLength": _MAX_PATH},
                                "destination_from": {"type": "string", "pattern": "^[a-z][a-z0-9_]{0,15}$"},
                                "new_name": {"type": "string", "maxLength": 180},
                                "path": {"type": "string", "maxLength": _MAX_PATH},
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


def _node_target(node, folder_outputs, files=None):
    args = node.arguments
    if node.tool == "create_folder":
        parent = folder_outputs.get(args["parent_from"]) if "parent_from" in args else args["parent"]
        if parent is None:
            raise ValueError("A completed folder dependency is unavailable")
        name = files.name(args["name"]) if files is not None else args["name"]
        return _child(parent, name)

    reference = args.get("destination_from")
    destination = folder_outputs.get(reference) if reference else args.get("destination_folder")
    if destination is None:
        raise ValueError("A completed destination dependency is unavailable")
    if node.tool in {"copy_file", "move_file"}:
        source_name = args["source"].replace("\\", "/").rsplit("/", 1)[-1]
        name = args.get("new_name") or source_name
    else:
        name = args["new_name"]
    name = files.name(name) if files is not None else name
    return _child(destination, name)


def _hash_regular_file(path):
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
        while block := stream.read(65536):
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


def _hash_directory(path):
    """Hash a bounded extracted tree without following links or special files."""
    digest = hashlib.sha256()
    entries = 0
    total_bytes = 0
    def raise_walk_error(error):
        raise error

    for current, directories, filenames in os.walk(
        path, topdown=True, followlinks=False, onerror=raise_walk_error
    ):
        directories.sort(key=str.casefold)
        filenames.sort(key=str.casefold)
        parent = Path(current)
        for name in directories:
            item = parent / name
            if item.is_symlink() or not item.is_dir():
                raise ValueError("An extracted directory contains an unsafe entry")
            relative = item.relative_to(path).as_posix()
            digest.update(b"D\x00" + relative.encode("utf-8") + b"\x00")
            entries += 1
        for name in filenames:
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
            evidence = _hash_regular_file(item)
            digest.update(b"F\x00" + relative.encode("utf-8") + b"\x00")
            digest.update(str(evidence["size"]).encode("ascii") + b"\x00")
            digest.update(bytes.fromhex(evidence["sha256"]))
    return {"kind": "tree", "entries": entries, "bytes": total_bytes,
            "sha256": digest.hexdigest()}


def capture_output_evidence(files, node, target):
    """Capture a bounded content identity after a file action has completed."""
    if node.tool in {"copy_file", "move_file"}:
        path = files._mutation_path(target, file=True)
        return _hash_regular_file(path)
    path = files._mutation_path(target)
    if not path.is_dir():
        raise ValueError("A completed directory output is missing")
    if node.tool == "extract_zip":
        return _hash_directory(path)
    metadata = path.stat(follow_symlinks=False)
    return {"kind": "directory", "device": int(metadata.st_dev), "inode": int(metadata.st_ino)}


def _verify_completed_output(files, node, target, evidence):
    if node.tool in {"copy_file", "move_file"}:
        path = files._mutation_path(target, file=True)
        if not path.is_file():
            raise ValueError("A completed file output is missing")
        if evidence is not None:
            actual = _hash_regular_file(path)
            if evidence != actual:
                raise ValueError("A completed file output changed after the previous run")
        if node.tool == "move_file":
            try:
                files._mutation_path(node.arguments["source"], file=True)
            except FileNotFoundError:
                pass
            else:
                raise ValueError("A completed move still has its original source")
        return

    path = files._mutation_path(target)
    if not path.is_dir():
        raise ValueError("A completed directory output is missing")
    if evidence is None:
        # A manually reconciled step has explicit owner review but no captured digest.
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

    folder_outputs = {}
    for node in nodes:
        if node.tool == "create_folder":
            folder_outputs[node.key] = _node_target(node, folder_outputs, files)

    evidence = evidence or {}
    for node in nodes:
        if states[node.key] != "returned":
            continue
        target = _node_target(node, folder_outputs, files)
        if files is not None:
            _verify_completed_output(files, node, target, evidence.get(node.key))

    remaining = []
    for node in nodes:
        if node.key in completed:
            continue
        arguments = dict(node.arguments)
        if arguments.get("parent_from") in completed:
            reference = arguments.pop("parent_from")
            arguments["parent"] = folder_outputs[reference]
        if arguments.get("destination_from") in completed:
            reference = arguments.pop("destination_from")
            arguments["destination_folder"] = folder_outputs[reference]
        dependencies = tuple(dep for dep in node.dependencies if dep not in completed)
        remaining.append(FileActionNode(node.key, node.tool, arguments, dependencies))
    return validate_graph(remaining) if remaining else ()

def _child(parent, name):
    return "/".join(part for part in (str(parent).strip("/"), name) if part)


def _existing_directory(files, relative):
    path = files._mutation_path(relative)
    if not path.is_dir():
        raise ValueError("A destination must be an existing folder")
    return path


def validate_file_plan(nodes, files):
    """Validate source identity, destination scope, collisions and typed folder references."""
    if files is None:
        raise ValueError("Shared file area is unavailable")
    nodes = validate_graph(nodes)
    folder_outputs = {}
    targets = {}
    source_sizes = {}
    reserved = set()
    used_sources = set()

    for node in nodes:
        args = node.arguments
        if node.tool == "create_folder":
            planned_parent = "parent_from" in args
            parent = folder_outputs.get(args["parent_from"]) if planned_parent else args["parent"]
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
            folder_outputs[node.key] = relative
            targets[node.key] = relative
            continue

        source = args.get("source") or args.get("path")
        source_key = source.casefold()
        if source_key in used_sources:
            raise ValueError("A source file may be used only once in a write plan")
        source_path = files._mutation_path(source, file=True)
        metadata = source_path.stat(follow_symlinks=False)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_TRANSFER:
            raise ValueError("Only regular files within the transfer limit are allowed")
        used_sources.add(source_key)
        source_sizes[node.key] = metadata.st_size

        planned_destination = "destination_from" in args
        destination = (folder_outputs.get(args["destination_from"]) if planned_destination
                       else args["destination_folder"])
        if planned_destination:
            if destination is None:
                raise ValueError("Referenced destination folder is unavailable")
        else:
            _existing_directory(files, destination)

        if node.tool in {"copy_file", "move_file"}:
            name = args.get("new_name") or source_path.name
        else:
            name = args["new_name"]
        name = files.name(name)
        if planned_destination:
            relative = _child(destination, name)
        else:
            _, relative = files._destination(destination, name)
        key = relative.casefold()
        if key in reserved or len(relative) > _MAX_PATH:
            raise ValueError("Two planned operations target the same path")
        reserved.add(key)
        targets[node.key] = relative

    return {"targets": targets, "folder_outputs": folder_outputs, "source_sizes": source_sizes}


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
            lines.append(f"{ordinal}. نسخ {args['source']} إلى {target} ({plan['source_sizes'][node.key]} بايت)")
        elif node.tool == "move_file":
            lines.append(f"{ordinal}. نقل {args['source']} إلى {target} ({plan['source_sizes'][node.key]} بايت)")
        else:
            lines.append(f"{ordinal}. فك ZIP {args['path']} داخل {target} ({plan['source_sizes'][node.key]} بايت)")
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
    folder_outputs = {}
    completed = []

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
        try:
            if node.tool == "create_folder":
                parent = folder_outputs[args["parent_from"]] if "parent_from" in args else args["parent"]
                result = files.create_folder(parent, args["name"])
            elif node.tool == "copy_file":
                destination = (folder_outputs[args["destination_from"]] if "destination_from" in args
                               else args["destination_folder"])
                result = files.copy_file(args["source"], destination, args.get("new_name", ""))
            elif node.tool == "move_file":
                destination = (folder_outputs[args["destination_from"]] if "destination_from" in args
                               else args["destination_folder"])
                result = files.move_file(args["source"], destination, args.get("new_name", ""))
            else:
                destination = (folder_outputs[args["destination_from"]] if "destination_from" in args
                               else args["destination_folder"])
                result = files.extract_zip(args["path"], destination, args["new_name"], cancelled=cancelled)
        except AmbiguousDesktopAction:
            _record_checkpoint(checkpoint, ordinal, node.tool, "unknown")
            return "unverified", f"نتيجة الخطوة {ordinal} غير مؤكدة. افحص المسار قبل إعادة أي إجراء."
        except Exception:
            if not _record_checkpoint(checkpoint, ordinal, node.tool, "rejected"):
                return "unverified", f"تعذرت الخطوة {ordinal} وتعذر تسجيل نتيجتها. افحص المسار قبل المتابعة."
            return "failed", f"تعذرت الخطوة {ordinal}. توقفت الخطة ولم أرسل الخطوات التالية."

        if not isinstance(result, dict) or result.get("ok") is not True:
            if not _record_checkpoint(checkpoint, ordinal, node.tool, "rejected"):
                return "unverified", f"لم تقبل الأداة الخطوة {ordinal} وتعذر تسجيل النتيجة. افحص المسار."
            return "failed", f"لم تقبل أداة الملفات الخطوة {ordinal}. توقفت الخطة."

        expected = plan["targets"][node.key]
        if result.get("path") != expected:
            _record_checkpoint(checkpoint, ordinal, node.tool, "unknown")
            return "unverified", f"أُرسل الإجراء في الخطوة {ordinal} لكن مسار النتيجة لم يطابق المعاينة. افحصه قبل المتابعة."

        try:
            observed = files._mutation_path(expected)
            is_directory = node.tool in {"create_folder", "extract_zip"}
            if is_directory != observed.is_dir() or (not is_directory and not observed.is_file()):
                raise OSError("Unexpected output type")
        except Exception:
            _record_checkpoint(checkpoint, ordinal, node.tool, "unknown")
            return "unverified", f"تعذر التحقق من نتيجة الخطوة {ordinal}. افحص الوجهة قبل إعادة المحاولة."

        if record_result is not None:
            try:
                evidence = capture_output_evidence(files, node, expected)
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
        if node.tool == "create_folder":
            folder_outputs[node.key] = expected
        if cancelled() or not permitted():
            return "stopped", "اكتملت خطوة كتابة، ثم سُحب الإذن أو أُوقفت المهمة. راجع سجلها قبل أي متابعة."

        completed.append(f"{ordinal}. {expected}")

    return "done", "اكتملت خطة الملفات:\n" + "\n".join(completed)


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
    if copy and file:
        actions.append("copy_file")
    if move and file:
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
