from dataclasses import replace

import pytest

from yaa_lite.agent.read_branch_plan import branch_plan_sha256
from yaa_lite.agent.read_branch_receipt import next_branch_receipt
from yaa_lite.agent.task_contract import (
    branch_criterion_evidence, branch_goal_sha256, goal_contract_for_steps,
)


def plan():
    def step(key, deps=(), **extra):
        return dict(id=key, tool="app_status", arguments={}, depends_on=list(deps), **extra)
    def pred(state):
        return {"step_outcome": {"step_id": "check", "equals": state}}
    return {"steps": [step("check"), step("yes", ["check"], when=pred("returned")),
                      step("no", ["check"], when=pred("rejected")),
                      step("join", ["yes", "no"], join="exclusive")]}


def chain(raw, states):
    receipts = ()
    for state in states:
        receipts += (next_branch_receipt(raw, run_id=1, approved_sha256=branch_plan_sha256(raw),
                                         receipts=receipts, state=state),)
    return receipts


def goal_for(*steps):
    return goal_contract_for_steps("Read and verify the selected branch", steps)


def evidence(raw, goal, receipts, **overrides):
    ctx = dict(run_id=1, approved_plan_sha256=branch_plan_sha256(raw),
               approved_goal_sha256=branch_goal_sha256(raw, goal), receipts=receipts)
    return branch_criterion_evidence(raw, goal, **{**ctx, **overrides})


@pytest.mark.parametrize("outcome,states,selected", [
    ("returned", ("pending", "returned", "skipped_condition"), "yes"),
    ("rejected", ("skipped_condition", "pending", "returned"), "no"),
])
def test_join_and_explicit_selected_branch_have_bound_evidence(outcome, states, selected):
    raw = plan()
    receipts = chain(raw, ("pending", outcome, *states, "pending", "returned"))
    result = evidence(raw, goal_for(selected, "join"), receipts)
    assert [item.source_step_id for item in result] == [selected, "join"]
    assert result[-1].evidence_sha256 == receipts[-1].sha256
    other = "no" if selected == "yes" else "yes"
    with pytest.raises(ValueError):
        evidence(raw, goal_for(other, "join"), receipts)


@pytest.mark.parametrize("states", [("pending",), ("pending", "unknown"),
    ("pending", "returned", "pending", "rejected", "skipped_condition", "blocked_dependency"),
    ("pending", "returned", "pending", "returned", "skipped_condition", "pending", "rejected")])
def test_incomplete_unknown_blocked_and_unhandled_failure_cannot_satisfy_goal(states):
    raw = plan()
    with pytest.raises(ValueError):
        evidence(raw, goal_for("check"), chain(raw, states))


def test_all_steps_skipped_after_rejection_cannot_prove_success():
    raw = plan()
    raw["steps"] = raw["steps"][:2]
    receipts = chain(raw, ("pending", "rejected", "skipped_condition"))
    with pytest.raises(ValueError):
        evidence(raw, goal_for("yes"), receipts)


def test_goal_digest_binds_criteria_outcome_plan_and_constraints():
    raw = plan()
    original = goal_for("join")
    digest = branch_goal_sha256(raw, original)
    assert digest != branch_goal_sha256(raw, goal_for("yes"))
    assert digest != branch_goal_sha256(raw, replace(original, outcome="Different goal"))
    assert digest != branch_goal_sha256(raw, replace(original, constraints=("read only",)))
    changed = plan()
    changed["steps"][0]["tool"] = "list_tasks"
    assert digest != branch_goal_sha256(changed, original)
    with pytest.raises(ValueError):
        branch_goal_sha256(raw, goal_for("missing"))
    with pytest.raises(ValueError):
        branch_goal_sha256(raw, replace(original, success_criteria=("anything",)))


@pytest.mark.parametrize("change", ["goal", "plan", "run", "receipt", "legacy"])
def test_forged_binding_never_produces_evidence(change):
    raw = plan()
    goal = goal_for("join")
    receipts = chain(raw, ("pending", "returned", "pending", "returned", "skipped_condition", "pending", "returned"))
    kwargs = {}
    if change == "goal":
        kwargs["approved_goal_sha256"] = branch_goal_sha256(raw, goal_for("yes"))
    elif change == "plan":
        kwargs["approved_plan_sha256"] = "0" * 64
    elif change == "run":
        kwargs["run_id"] = 2
    elif change == "receipt":
        receipts = (*receipts[:-1], replace(receipts[-1], previous_sha256="0" * 64))
    else:
        receipts = (*receipts[:4], replace(receipts[4], state="skipped"), *receipts[5:])
    with pytest.raises(ValueError):
        evidence(raw, goal, receipts, **kwargs)
