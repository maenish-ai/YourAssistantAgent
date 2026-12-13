import copy

import pytest

from yaa_lite.agent.read_branch_plan import branch_plan_sha256, normalize_branch_plan
from yaa_lite.agent.read_workflow import execute_read_workflow, validate_read_workflow


def node(key, deps=(), **extra):
    return {"id": key, "tool": "app_status", "arguments": {}, "depends_on": list(deps), **extra}


def pred(key, outcome):
    return {"step_outcome": {"step_id": key, "equals": outcome}}


def plan():
    return {"steps": [node("check"), node("yes", ["check"], when=pred("check", "returned")),
                      node("no", ["check"], when=pred("check", "rejected")),
                      node("report", ["yes", "no"], join="exclusive")]}


def test_normalizes_join_and_canonical_digest():
    raw = plan()
    result = normalize_branch_plan(raw)
    assert list(result) == raw["steps"]
    assert normalize_branch_plan({"steps": list(result)}) == result
    assert branch_plan_sha256(raw) == branch_plan_sha256(copy.deepcopy(raw))
    changed = plan()
    changed["steps"][1]["tool"] = "list_tasks"
    assert branch_plan_sha256(changed) != branch_plan_sha256(raw)
    changed = plan()
    changed["steps"][1]["when"], changed["steps"][2]["when"] = changed["steps"][2]["when"], changed["steps"][1]["when"]
    assert branch_plan_sha256(changed) != branch_plan_sha256(raw)


def test_ordinary_workflows_still_normalize_identically():
    raw = {"steps": [node("check", repeat=2), node("report", ["check"])]}
    assert normalize_branch_plan(raw) == validate_read_workflow(raw)


@pytest.mark.parametrize("steps", [
    [node("a"), node("b", when=pred("a", "returned"))],
    [node("b", ["a"], when=pred("a", "returned")), node("a")],
    [node("a"), node("b", ["a"], when=pred("a", "returned"), repeat=2)],
    [node("a", repeat=2), node("b", ["a"], when=pred("a", "returned"))],
    [node("a", repeat=True), node("b", ["a"], when=pred("a", "returned"))],
    [node("a"), node("b", ["a"], join="exclusive")],
    [node("a"), node("b", ["a"], when=pred("a", "returned"), join="exclusive")],
    [node("a", ["b"]), node("b", ["a"], when=pred("a", "returned"))],
    [node("a"), node("b", ["a"], when=pred("a", "returned"), tool="run_facebook_rule_now")],
    [node("a"), node("b", ["a"], when=pred("a", "returned"), arguments={"private": "x"})],
    [node("a"), node("b", ["a"], when=None)],
    [node("a"), node("b", ["a"], when=pred("a", "returned")), node("b")],
    [node("a"), node("b"), node("c", ["a"], when=pred("b", "returned"))],
])
def test_invalid_plans(steps):
    with pytest.raises(ValueError):
        normalize_branch_plan({"steps": steps})


@pytest.mark.parametrize("change", ["same_outcome", "different_source", "compound", "extra_dep", "unknown_join"])
def test_join_rejects_ambiguous_branches(change):
    raw = plan()
    if change == "same_outcome":
        raw["steps"][2]["when"] = pred("check", "returned")
    elif change == "different_source":
        raw["steps"].insert(1, node("other"))
        raw["steps"][3] = node("no", ["other"], when=pred("other", "rejected"))
    elif change == "compound":
        raw["steps"][2]["when"] = {"not": pred("check", "returned")}
    elif change == "extra_dep":
        raw["steps"].insert(1, node("other"))
        raw["steps"][3]["depends_on"].append("other")
    else:
        raw["steps"][-1]["join"] = "anything"
    with pytest.raises(ValueError):
        normalize_branch_plan(raw)


def test_runtime_still_refuses_conditional_dispatch():
    raw = plan()
    assert normalize_branch_plan(raw)
    calls = []
    with pytest.raises(ValueError):
        execute_read_workflow(raw, lambda *args: calls.append(args))
    assert calls == []
