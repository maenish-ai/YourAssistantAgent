from dataclasses import replace
import json

import pytest

from yaa_lite.agent.read_branch_payload import (
    _goal_aad, open_branch_receipts, open_goal_bound_branch_receipts,
    seal_branch_receipts, seal_goal_bound_branch_receipts,
)
from yaa_lite.agent.read_branch_plan import branch_plan_sha256
from yaa_lite.agent.read_branch_receipt import next_branch_receipt
from yaa_lite.agent.task_contract import branch_goal_sha256, goal_contract_for_steps
from yaa_lite.security.manager import SecurityManager


@pytest.fixture(scope="module")
def security(tmp_path_factory):
    manager = SecurityManager(tmp_path_factory.mktemp("goal-bound-payload"))
    manager.setup("synthetic goal binding test passphrase")
    return manager


def context():
    plan = {"steps": [
        {"id": "check", "tool": "app_status", "arguments": {}, "depends_on": []},
        {"id": "next", "tool": "list_tasks", "arguments": {}, "depends_on": ["check"],
         "when": {"step_outcome": {"step_id": "check", "equals": "returned"}}},
    ]}
    goal = goal_contract_for_steps("تحقق من المهمة", ("next",), constraints=("read only",))
    return plan, dict(session_id=7, run_id=3, approved_sha256=branch_plan_sha256(plan),
                      goal=goal, approved_goal_sha256=branch_goal_sha256(plan, goal))


def test_goal_and_chain_roundtrip(security):
    plan, ctx = context()
    pending = next_branch_receipt(plan, run_id=3, approved_sha256=ctx["approved_sha256"],
                                  receipts=(), state="pending")
    for receipts in ((), (pending,)):
        payload = seal_goal_bound_branch_receipts(security, plan, **ctx, receipts=receipts)
        assert open_goal_bound_branch_receipts(security, plan, **ctx, payload=payload) == receipts
        assert ctx["goal"].outcome.encode() not in payload
        assert ctx["approved_goal_sha256"].encode() not in payload


@pytest.mark.parametrize("change", ["session", "run", "plan", "goal", "criteria", "constraints", "digest", "ciphertext"])
def test_goal_payload_rejects_changed_bindings(security, change):
    plan, ctx = context()
    payload = seal_goal_bound_branch_receipts(security, plan, **ctx, receipts=())
    if change == "session":
        ctx["session_id"] = 8
    elif change == "run":
        ctx["run_id"] = 4
    elif change == "plan":
        plan["steps"][0]["tool"] = "list_tasks"
        ctx["approved_sha256"] = branch_plan_sha256(plan)
    elif change == "goal":
        ctx["goal"] = replace(ctx["goal"], outcome="Another goal")
    elif change == "criteria":
        ctx["goal"] = replace(ctx["goal"], success_criteria=("step_check_receipt_returned",))
    elif change == "constraints":
        ctx["goal"] = replace(ctx["goal"], constraints=())
    elif change == "digest":
        ctx["approved_goal_sha256"] = "0" * 64
    else:
        payload = payload[:-1] + bytes([payload[-1] ^ 1])
    if change in {"plan", "goal", "criteria", "constraints"}:
        ctx["approved_goal_sha256"] = branch_goal_sha256(plan, ctx["goal"])
    with pytest.raises(ValueError):
        open_goal_bound_branch_receipts(security, plan, **ctx, payload=payload)


def test_no_downgrade_or_cross_version_open(security):
    plan, ctx = context()
    legacy = {key: ctx[key] for key in ("session_id", "run_id", "approved_sha256")}
    v1 = seal_branch_receipts(security, plan, **legacy, receipts=())
    v2 = seal_goal_bound_branch_receipts(security, plan, **ctx, receipts=())
    with pytest.raises(ValueError):
        open_goal_bound_branch_receipts(security, plan, **ctx, payload=v1)
    with pytest.raises(ValueError):
        open_branch_receipts(security, plan, **legacy, payload=v2)
    with pytest.raises(ValueError):
        seal_goal_bound_branch_receipts(security, plan, **{**ctx, "approved_goal_sha256": "0" * 64}, receipts=())


@pytest.mark.parametrize("change", ["extra", "version", "goal", "digest", "chain", "duplicate", "whitespace"])
def test_authenticated_malformed_goal_payload_rejected(security, change):
    plan, ctx = context()
    aad = _goal_aad(7, 3)
    payload = seal_goal_bound_branch_receipts(security, plan, **ctx, receipts=())
    data = security.decrypt(payload, aad)
    obj = json.loads(data)
    if change == "extra":
        obj["extra"] = "unreviewed"
    elif change == "version":
        obj["version"] = True
    elif change == "goal":
        obj["goal"]["outcome"] = "Unreviewed"
    elif change == "digest":
        obj["goal_sha256"] = "0" * 64
    elif change == "chain":
        obj["chain"]["receipts"] = [{"state": "returned"}]
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    if change == "duplicate":
        data = b'{"version":2,' + data[1:]
    elif change == "whitespace":
        data += b" "
    with pytest.raises(ValueError):
        open_goal_bound_branch_receipts(security, plan, **ctx, payload=security.encrypt(data, aad))
