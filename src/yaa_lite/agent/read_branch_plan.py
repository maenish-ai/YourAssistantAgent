"""Non-executing conditional read-plan normalization for S1.

The existing runtime validator intentionally rejects this schema until approval,
receipt persistence and recovery are integrated. No tool dispatch happens here.
"""
from __future__ import annotations

import hashlib
import json

from .read_predicate import parse_read_predicate
from .read_workflow import validate_read_workflow


def normalize_branch_plan(arguments: object) -> tuple[dict, ...]:
    """Validate the proposed conditional DAG with the existing five-read budget.

    The initial join slice permits only two complementary direct outcome
    predicates on the same source. Other joins require a later reviewed design.
    """
    if type(arguments) is not dict or set(arguments) != {"steps"}:
        raise ValueError("Invalid branch plan envelope")
    raw = arguments["steps"]
    if type(raw) is not list or not 1 <= len(raw) <= 5:
        raise ValueError("Invalid branch plan size")
    if any(type(step) is not dict for step in raw):
        raise ValueError("Invalid branch step")
    conditional = any("when" in step or "join" in step for step in raw)
    if conditional and any("repeat" in step and (type(step["repeat"]) is not int or step["repeat"] != 1) for step in raw):
        raise ValueError("Conditional repeats are not supported")
    plain = [{key: value for key, value in step.items() if key not in {"when", "join"}} for step in raw]
    ordered = validate_read_workflow({"steps": plain})
    if not conditional:
        return ordered
    by_id = {step["id"]: step for step in raw}
    positions = {step["id"]: index for index, step in enumerate(raw)}
    ancestors: dict[str, frozenset[str]] = {}
    predicates = {}
    result = []
    for step in ordered:
        key = step["id"]
        source = by_id[key]
        deps = step["depends_on"]
        ancestors[key] = frozenset(deps).union(*(ancestors[dep] for dep in deps))
        if "when" in source and "join" in source:
            raise ValueError("A join cannot also have a predicate")
        if "when" in source:
            predicate = parse_read_predicate(source["when"], ancestors=ancestors[key])
            if any(positions[ref] >= positions[key] for ref in predicate.references):
                raise ValueError("Forward predicate reference")
            predicates[key] = predicate
            step = {**step, "when": predicate.as_data()}
        if "join" in source:
            if source["join"] != "exclusive" or len(deps) != 2:
                raise ValueError("Only explicit two-branch exclusive joins are supported")
            first, second = (predicates.get(dep) for dep in deps)
            if (first is None or second is None or first.operator != "step_outcome"
                    or second.operator != "step_outcome" or first.step_id != second.step_id
                    or first.equals == second.equals):
                raise ValueError("Join requires complementary direct outcome predicates")
            if any(by_id[dep].get("depends_on", []) != [first.step_id] for dep in deps):
                raise ValueError("Join branches must depend directly and only on the shared source")
            step = {**step, "join": "exclusive"}
        result.append(step)
    return tuple(result)


def branch_plan_sha256(arguments: object) -> str:
    """Canonical digest of the validated graph, including predicates and joins."""
    normalized = normalize_branch_plan(arguments)
    data = json.dumps(list(normalized), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()
