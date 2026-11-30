"""Validated, owner-reviewed multi-step workflows for read-only app tools."""
from __future__ import annotations

import json
import re

READ_TOOL_LABELS = {
    "app_status": "حالة التطبيق",
    "facebook_status": "حالة اتصال Facebook",
    "count_facebook_groups": "عدد مجموعات Facebook المطابقة",
    "list_tasks": "قائمة المهام المجدولة",
    "backup_status": "حالة النسخ الاحتياطي",
}
_ID = re.compile(r"[a-z][a-z0-9_]{0,15}")


def validate_read_workflow(arguments):
    if not isinstance(arguments, dict) or set(arguments) != {"steps"}:
        raise ValueError("Invalid workflow envelope")
    raw_steps = arguments["steps"]
    if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= 5:
        raise ValueError("A workflow needs 1 to 5 read steps")
    steps, seen = [], set()
    for raw in raw_steps:
        if not isinstance(raw, dict) or set(raw) - {"id", "tool", "arguments", "depends_on"} or not {"id", "tool", "arguments"} <= set(raw):
            raise ValueError("Invalid read step")
        key, tool, args = raw["id"], raw["tool"], raw["arguments"]
        dependencies = raw.get("depends_on", [])
        if not isinstance(key, str) or not _ID.fullmatch(key) or key in seen:
            raise ValueError("Invalid or duplicate step id")
        if tool not in READ_TOOL_LABELS or not isinstance(args, dict):
            raise ValueError("Tool is not in the read-only allowlist")
        if tool == "count_facebook_groups":
            if set(args) != {"keyword"} or not isinstance(args["keyword"], str) or len(args["keyword"]) > 100:
                raise ValueError("Invalid group count query")
        elif args:
            raise ValueError("This read tool accepts no arguments")
        if not isinstance(dependencies, list) or len(dependencies) > 4 or not all(isinstance(dep, str) and _ID.fullmatch(dep) for dep in dependencies):
            raise ValueError("Invalid dependencies")
        if len(set(dependencies)) != len(dependencies):
            raise ValueError("Duplicate dependencies")
        seen.add(key)
        steps.append({"id": key, "tool": tool, "arguments": dict(args), "depends_on": list(dependencies)})
    by_id = {step["id"]: step for step in steps}
    if any(dep not in by_id or dep == step["id"] for step in steps for dep in step["depends_on"]):
        raise ValueError("Unknown or self dependency")
    ordered, completed = [], set()
    while len(ordered) < len(steps):
        ready = next((step for step in steps if step["id"] not in completed and all(dep in completed for dep in step["depends_on"])), None)
        if ready is None:
            raise ValueError("Cyclic workflow dependencies")
        ordered.append(ready)
        completed.add(ready["id"])
    return tuple(ordered)


def encode_read_workflow(steps):
    steps = validate_read_workflow({"steps": list(steps)})
    return json.dumps(list(steps), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def execute_read_workflow(arguments, execute, *, completed_steps=(), checkpoint=None):
    """Execute bounded read steps in dependency order; failed prerequisites block dependents."""
    steps = validate_read_workflow(arguments)
    successful = set(completed_steps)
    results, all_ok = [], True
    remaining = 4000
    for ordinal, step in enumerate(steps, 1):
        if step["id"] in successful:
            continue
        if any(dependency not in successful for dependency in step["depends_on"]):
            if checkpoint:
                checkpoint(ordinal, step["tool"], "skipped")
            all_ok = False
            results.append(f"{step['id']} — تم التخطي لعدم نجاح خطوة تعتمد عليها.")
            continue
        if checkpoint:
            checkpoint(ordinal, step["tool"], "pending")
        try:
            result = execute(step["tool"], step["arguments"])
            ok = bool(getattr(result, "ok", False))
            detail = str(getattr(result, "text", "The tool returned no result"))
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: read failed"
        if checkpoint:
            checkpoint(ordinal, step["tool"], "returned" if ok else "rejected")
        if ok:
            successful.add(step["id"])
        all_ok = all_ok and ok
        line = f"{step['id']} — {READ_TOOL_LABELS[step['tool']]} — {'نجح' if ok else 'تعذرت القراءة'}: "
        line += detail[:min(700, remaining)]
        results.append(line)
        remaining -= len(line)
        if remaining <= 0:
            break
    if not results and successful:
        results.append("تم استكمال جميع خطوات القراءة المسجلة سابقاً.")
    return all_ok, "\n".join(results)
