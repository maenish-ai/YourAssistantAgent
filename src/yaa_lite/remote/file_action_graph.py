"""Validated, bounded file-mutation dependency plans.

Plans are previewed and owner-approved before execution. Only a small allowlist
of no-overwrite file operations is available; model output is never executable
code. The durable ledger stores node/tool/dependency metadata, not file paths or
operation arguments.
"""
from __future__ import annotations

import json
import re
import stat
from dataclasses import dataclass

from .desktop import AmbiguousDesktopAction
from .files import MAX_TRANSFER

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


def execute_graph(nodes, files, publish, checkpoint, *, permitted, cancelled):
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

        if not _record_checkpoint(checkpoint, ordinal, node.tool, "returned"):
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
