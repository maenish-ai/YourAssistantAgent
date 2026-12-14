from dataclasses import replace

import pytest

from yaa_lite.agent.read_branch_plan import branch_plan_sha256
from yaa_lite.agent.read_branch_receipt import next_branch_receipt, validate_branch_receipts


def plan():
    def step(key, deps=(), **extra):
        return dict(id=key, tool="app_status", arguments={}, depends_on=list(deps), **extra)
    def pred(state):
        return {"step_outcome": {"step_id": "check", "equals": state}}
    return {"steps": [step("check"), step("yes", ["check"], when=pred("returned")),
                      step("no", ["check"], when=pred("rejected")),
                      step("join", ["yes", "no"], join="exclusive")]}


def append(raw, receipts, state):
    return (*receipts, next_branch_receipt(raw, run_id=1, approved_sha256=branch_plan_sha256(raw),
                                          receipts=receipts, state=state))


def validate(raw, receipts, **kwargs):
    return validate_branch_receipts(raw, **dict(run_id=1, approved_sha256=branch_plan_sha256(raw),
                                              receipts=receipts, **kwargs))


@pytest.mark.parametrize("outcome,states", [
    ("returned", ("pending", "returned", "skipped_condition")),
    ("rejected", ("skipped_condition", "pending", "returned")),
])
def test_complementary_branches_and_join(outcome, states):
    raw, receipts = plan(), ()
    for state in ("pending", outcome, *states, "pending", "returned"):
        receipts = append(raw, receipts, state)
    assert validate(raw, receipts) == "complete"
    assert receipts[-1].sources == (("no", receipts[4].sha256), ("yes", receipts[3 if outcome == "returned" else 2].sha256))
    assert receipts[-1].previous_sha256 == receipts[-2].sha256


@pytest.mark.parametrize("bad", ["returned", "rejected", "skipped", "unknown", "skipped_condition", "blocked_dependency"])
def test_initial_step_requires_pending(bad):
    with pytest.raises(ValueError):
        append(plan(), (), bad)


def test_unknown_or_pending_cannot_authorize_another_step():
    raw = plan()
    pending = append(raw, (), "pending")
    assert validate(raw, pending) == "pending"
    with pytest.raises(ValueError):
        append(raw, pending, "pending")
    unknown = append(raw, pending, "unknown")
    assert validate(raw, unknown) == "unverified"
    with pytest.raises(ValueError):
        append(raw, unknown, "pending")


@pytest.mark.parametrize("field,value", [("run_id", 2), ("run_id", True), ("plan_sha256", "0"*64),
    ("step_id", "no"), ("predicate_sha256", "0"*64), ("previous_sha256", "0"*64), ("sources", ())])
def test_binding_mutation_fails(field, value):
    raw = plan()
    receipts = ()
    for state in ("pending", "returned", "pending"):
        receipts = append(raw, receipts, state)
    with pytest.raises(ValueError):
        validate(raw, (*receipts[:-1], replace(receipts[-1], **{field: value})))


def test_changed_plan_or_missing_receipt_fails():
    raw = plan()
    receipts = append(raw, append(raw, (), "pending"), "returned")
    raw["steps"][0]["tool"] = "list_tasks"
    with pytest.raises(ValueError):
        validate(raw, receipts)
    with pytest.raises(ValueError):
        validate(plan(), receipts[1:])


def test_failed_selected_branch_blocks_join():
    raw, receipts = plan(), ()
    for state in ("pending", "returned", "pending", "rejected", "skipped_condition"):
        receipts = append(raw, receipts, state)
    with pytest.raises(ValueError):
        append(raw, receipts, "pending")
    assert validate(raw, append(raw, receipts, "blocked_dependency")) == "complete"


def test_compound_condition_cannot_bypass_rejection():
    raw = {"steps": [dict(id="a", tool="app_status", arguments={}, depends_on=[]),
                     dict(id="b", tool="app_status", arguments={}, depends_on=[]),
                     dict(id="c", tool="app_status", arguments={}, depends_on=["a", "b"], when={"any": [
                         {"step_outcome": {"step_id": "a", "equals": "rejected"}},
                         {"step_outcome": {"step_id": "b", "equals": "returned"}}]})]}
    receipts = ()
    for state in ("pending", "rejected", "pending", "returned"):
        receipts = append(raw, receipts, state)
    with pytest.raises(ValueError):
        append(raw, receipts, "pending")
    assert validate(raw, append(raw, receipts, "blocked_dependency")) == "complete"
