"""Validated, owner-reviewed multi-step workflows for read-only app tools."""
from __future__ import annotations

import json
import re

READ_TOOL_LABELS = {
    "app_status": "حالة التطبيق",
    "facebook_status": "حالة اتصال Facebook",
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
    steps, seen, repeats = [], set(), {}
    for raw in raw_steps:
        if not isinstance(raw, dict) or set(raw) - {"id", "tool", "arguments", "depends_on", "repeat"} or not {"id", "tool", "arguments"} <= set(raw):
            raise ValueError("Invalid read step")
        key, tool, args = raw["id"], raw["tool"], raw["arguments"]
        dependencies = raw.get("depends_on", [])
        if not isinstance(key, str) or not _ID.fullmatch(key) or key in seen:
            raise ValueError("Invalid or duplicate step id")
        if not isinstance(tool, str) or tool not in READ_TOOL_LABELS or not isinstance(args, dict):
            raise ValueError("Tool is not in the read-only allowlist")
        if args:
            raise ValueError("Persistent read workflows accept no free-text arguments")
        if not isinstance(dependencies, list) or len(dependencies) > 4 or not all(isinstance(dep, str) and _ID.fullmatch(dep) for dep in dependencies):
            raise ValueError("Invalid dependencies")
        if len(set(dependencies)) != len(dependencies):
            raise ValueError("Duplicate dependencies")
        repeat = raw.get("repeat", 1)
        if type(repeat) is not int or not 1 <= repeat <= 3:
            raise ValueError("Read step repeat must be an integer from 1 to 3")
        if repeat > 1 and len(key) > 13:
            raise ValueError("Repeated step ID must leave room for iteration suffix")
        repeats[key] = repeat
        seen.add(key)
        steps.append({"id": key, "tool": tool, "arguments": dict(args), "depends_on": list(dependencies)})
    by_id = {step["id"]: step for step in steps}
    if any(dep not in by_id or dep == step["id"] for step in steps for dep in step["depends_on"]):
        raise ValueError("Unknown or self dependency")
    # Compile fixed-count read loops into the existing DAG before approval. Each
    # iteration gets its own durable receipt; a dependent uses the final iteration.
    # The normalized representation is idempotent and has no runtime loop opcode.
    if sum(repeats.values()) > 5:
        raise ValueError("Expanded workflow exceeds the five-read budget")
    def iteration_ids(key):
        count = repeats[key]
        return (key,) if count == 1 else tuple(f"{key}_r{i}" for i in range(1, count + 1))
    expanded_ids = {key: iteration_ids(key) for key in repeats}
    all_ids = [item for ids in expanded_ids.values() for item in ids]
    if len(set(all_ids)) != len(all_ids):
        raise ValueError("Expanded step IDs collide")
    expanded = []
    for step in steps:
        ids = expanded_ids[step["id"]]
        dependencies = [expanded_ids[dep][-1] for dep in step["depends_on"]]
        for i, key in enumerate(ids):
            expanded.append({**step, "id": key, "depends_on": dependencies if i == 0 else [ids[i - 1]]})
    steps = expanded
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
    by_id = {step["id"]: step for step in steps}
    if not successful <= by_id.keys() or any(
        not set(by_id[key]["depends_on"]) <= successful for key in successful
    ):
        raise ValueError("Completed read receipts contradict the approved dependencies")

    def record(ordinal, tool, state):
        if checkpoint is not None and checkpoint(ordinal, tool, state) is not True:
            raise ValueError("Read workflow checkpoint was not committed")

    results, all_ok = [], True
    for ordinal, step in enumerate(steps, 1):
        if step["id"] in successful:
            continue
        if any(dependency not in successful for dependency in step["depends_on"]):
            record(ordinal, step["tool"], "skipped")
            all_ok = False
            results.append(f"{step['id']} — تم التخطي لعدم نجاح خطوة تعتمد عليها.")
            continue
        record(ordinal, step["tool"], "pending")
        try:
            result = execute(step["tool"], step["arguments"])
            ok = bool(getattr(result, "ok", False))
            detail = str(getattr(result, "text", "The tool returned no result"))
        except Exception as exc:
            ok, detail = False, f"{type(exc).__name__}: read failed"
        record(ordinal, step["tool"], "returned" if ok else "rejected")
        if ok:
            successful.add(step["id"])
        all_ok = all_ok and ok
        line = f"{step['id']} — {READ_TOOL_LABELS[step['tool']]} — {'نجح' if ok else 'تعذرت القراءة'}: "
        line += detail[:700]
        results.append(line)
    if not results and successful:
        results.append("تم استكمال جميع خطوات القراءة المسجلة سابقاً.")
    return all_ok, "\n".join(results)[:4000]
