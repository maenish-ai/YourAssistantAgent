"""Validated, bounded, owner-reviewed read-only application workflows."""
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
_STATES = {"planned", "pending", "returned", "rejected", "unknown", "skipped"}


def validate_read_workflow(arguments):
    if not isinstance(arguments, dict) or set(arguments) - {"steps", "source_run_id"} or "steps" not in arguments:
        raise ValueError("Invalid workflow envelope")
    source = arguments.get("source_run_id")
    if source is not None and (type(source) is not int or source < 1):
        raise ValueError("Invalid source workflow id")
    raw_steps = arguments["steps"]
    if not isinstance(raw_steps, list) or not 1 <= len(raw_steps) <= 5:
        raise ValueError("A workflow needs 1 to 5 read steps")
    steps, seen = [], set()
    for raw in raw_steps:
        if not isinstance(raw, dict) or set(raw) not in (
            {"id", "tool", "arguments"}, {"id", "tool", "arguments", "depends_on"}
        ):
            raise ValueError("Invalid read step")
        key, tool, args = raw["id"], raw["tool"], raw["arguments"]
        dependencies = raw.get("depends_on", [])
        if not isinstance(key, str) or not _ID.fullmatch(key) or key in seen:
            raise ValueError("Invalid or duplicate step id")
        if tool not in READ_TOOL_LABELS or not isinstance(args, dict):
            raise ValueError("Tool is not in the read-only allowlist")
        if (not isinstance(dependencies, list) or len(dependencies) > 4
                or not all(isinstance(dep, str) and _ID.fullmatch(dep) for dep in dependencies)
                or len(set(dependencies)) != len(dependencies) or key in dependencies):
            raise ValueError("Invalid read dependencies")
        if tool == "count_facebook_groups":
            if set(args) != {"keyword"} or not isinstance(args["keyword"], str) or len(args["keyword"]) > 100:
                raise ValueError("Invalid group count query")
        elif args:
            raise ValueError("This read tool accepts no arguments")
        seen.add(key)
        steps.append({"id": key, "tool": tool, "arguments": dict(args), "depends_on": list(dependencies)})
    by_key = {step["id"]: step for step in steps}
    if any(dep not in by_key for step in steps for dep in step["depends_on"]):
        raise ValueError("Unknown read dependency")
    ordered, completed = [], set()
    while len(ordered) < len(steps):
        ready = next((step for step in steps if step["id"] not in completed
                      and all(dep in completed for dep in step["depends_on"])), None)
        if ready is None:
            raise ValueError("Cyclic read workflow")
        ordered.append(ready)
        completed.add(ready["id"])
    return tuple(ordered)


def encode_read_workflow(steps):
    return json.dumps(validate_read_workflow({"steps": list(steps)}), ensure_ascii=False,
                      separators=(",", ":"), sort_keys=True)


def decode_read_workflow(raw):
    try:
        items = json.loads(raw)
        if not isinstance(items, list):
            raise ValueError
        return validate_read_workflow({"steps": items})
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("Invalid stored read workflow") from exc


def remaining_read_workflow(steps, ledger):
    steps = validate_read_workflow({"steps": list(steps)})
    if len(ledger) != len(steps):
        raise ValueError("Workflow ledger does not match its definition")
    completed = set()
    for ordinal, (step, row) in enumerate(zip(steps, ledger), 1):
        if (type(row.get("step")) is not int or row["step"] != ordinal
                or row.get("tool") != step["tool"] or row.get("state") not in _STATES):
            raise ValueError("Invalid workflow ledger row")
        if row["state"] == "returned":
            if not all(dep in completed for dep in step["depends_on"]):
                raise ValueError("Completed workflow step lacks its dependencies")
            completed.add(step["id"])
    return tuple({**step, "depends_on": [dep for dep in step["depends_on"] if dep not in completed]}
                 for step in steps if step["id"] not in completed)


def execute_read_workflow(arguments, execute, *, checkpoint=None, permitted=None,
                          cancelled=None, state_callback=None):
    """Run allowlisted reads in dependency order and checkpoint before/after each call."""
    steps = validate_read_workflow(arguments)
    checkpoint = checkpoint or (lambda *_: None)
    permitted = permitted or (lambda: True)
    cancelled = cancelled or (lambda: False)
    completed, output = set(), []
    failed = stopped = False
    remaining = 4000

    def allowed():
        try:
            return bool(permitted()) and not bool(cancelled())
        except Exception:
            return False

    for ordinal, step in enumerate(steps, 1):
        if stopped or not allowed():
            checkpoint(ordinal, step["tool"], "skipped")
            stopped = True
            continue
        if any(dep not in completed for dep in step["depends_on"]):
            checkpoint(ordinal, step["tool"], "skipped")
            output.append(f"{step['id']} — تخطيت الخطوة لعدم اكتمال اعتماد سابق.")
            failed = True
            continue
        checkpoint(ordinal, step["tool"], "pending")
        if not allowed():
            checkpoint(ordinal, step["tool"], "skipped")
            stopped = True
            continue
        try:
            result = execute(step["tool"], step["arguments"])
            ok = bool(getattr(result, "ok", False))
            detail = str(getattr(result, "text", "The tool returned no result"))
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: read failed"
        checkpoint(ordinal, step["tool"], "returned" if ok else "rejected")
        if ok:
            completed.add(step["id"])
        else:
            failed = True
        line = f"{step['id']} — {READ_TOOL_LABELS[step['tool']]} — {'نجح' if ok else 'تعذرت القراءة'}: "
        line += detail[:min(700, max(0, remaining))]
        output.append(line)
        remaining -= len(line)
        if not allowed():
            stopped = True
    state = "stopped" if stopped else ("failed" if failed else "done")
    if state_callback:
        state_callback(state)
    return state == "done", "\n".join(output)
