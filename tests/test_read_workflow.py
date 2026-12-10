import pytest

from yaa_lite.agent.read_workflow import execute_read_workflow, validate_read_workflow
from yaa_lite.agent.tools import ToolExecution


def step(key, tool, arguments=None):
    return {"id": key, "tool": tool, "arguments": arguments or {}}


@pytest.mark.parametrize("arguments", [
    None, {}, {"steps": []}, {"steps": [step("bad id", "app_status")]},
    {"steps": [step("a", "discover_facebook_groups")]},
    {"steps": [step("a", "run_facebook_rule_now")]},
    {"steps": [step("a", "app_status", {"unexpected": "x"})]},
    {"steps": [step("a", "count_facebook_groups", {"keyword": 3})]},
    {"steps": [step("a", "count_facebook_groups", {"keyword": "x" * 101})]},
    {"steps": [step("a", "app_status"), step("a", "list_tasks")]},
    {"steps": [step("a", "app_status")] * 6},
])
def test_invalid_read_workflows_are_rejected(arguments):
    with pytest.raises((TypeError, ValueError)):
        validate_read_workflow(arguments)


def test_workflow_executes_bounded_reads_and_preserves_order():
    calls = []
    steps = {"steps": [step("a", "app_status"), step("b", "list_tasks")]}
    ok, result = execute_read_workflow(steps, lambda name, args: calls.append((name, args)) or ToolExecution(True, "ok"))
    assert ok and [name for name, _ in calls] == ["app_status", "list_tasks"]
    assert calls[1][1] == {}
    assert "a —" in result and "b —" in result


def test_workflow_does_not_call_unlisted_tool_even_if_callback_would_allow_it():
    calls = []
    steps = {"steps": [step("a", "discover_facebook_groups")]}
    with pytest.raises(ValueError):
        execute_read_workflow(steps, lambda *args: calls.append(args))
    assert not calls


def test_five_read_steps_are_all_executed_with_bounded_output():
    calls = []
    steps = {"steps": [
        step("a", "app_status"), step("b", "facebook_status"),
        step("c", "list_tasks"), step("d", "backup_status"),
        step("e", "app_status"),
    ]}
    ok, result = execute_read_workflow(
        steps, lambda name, args: calls.append(name) or ToolExecution(True, "x" * 2000))
    assert ok and calls == ["app_status", "facebook_status", "list_tasks", "backup_status", "app_status"]
    assert len(result) <= 4000


def test_app_read_workflow_checkpoint_survives_database_reopen_and_skips_returned_steps(tmp_path):
    from yaa_lite.storage.db import ChatDB
    path = tmp_path / "workflow.sqlite"
    db = ChatDB(path)
    session = db.create_session("hammer")
    steps = [step("app", "app_status"), step("tasks", "list_tasks")]
    run_id = db.start_app_read_workflow_run(session, steps)
    assert run_id is not None
    db.checkpoint_desktop_step(run_id, 1, "app_status", "pending")
    db.checkpoint_desktop_step(run_id, 1, "app_status", "returned")
    db.checkpoint_desktop_step(run_id, 2, "list_tasks", "pending")
    reopened = ChatDB(path)
    assert reopened.start_app_read_workflow_run(session, steps) == run_id
    stored = reopened.get_desktop_run(session, run_id)
    assert stored["kind"] == "app_read_workflow"
    assert [item["state"] for item in stored["steps"]] == ["returned", "pending"]
    calls = []
    ok, _ = execute_read_workflow(
        {"steps": steps}, lambda name, args: calls.append(name) or ToolExecution(True, "fresh"),
        completed_steps={"app"},
        checkpoint=lambda ordinal, tool, state: reopened.checkpoint_desktop_step(run_id, ordinal, tool, state),
    )
    assert ok and calls == ["list_tasks"]
    reopened.finish_desktop_run(run_id, "done")
    final = reopened.get_desktop_run(session, run_id)
    assert final["state"] == "done"
    assert [item["state"] for item in final["steps"]] == ["returned", "returned"]


def test_app_read_workflow_refuses_conflicting_live_plan(tmp_path):
    from yaa_lite.storage.db import ChatDB
    db = ChatDB(tmp_path / "workflow.sqlite")
    session = db.create_session("hammer")
    assert db.start_app_read_workflow_run(session, [step("app", "app_status")]) is not None
    assert db.start_app_read_workflow_run(session, [step("tasks", "list_tasks")]) is None


def test_workflow_dependencies_are_topologically_ordered_and_gate_dependents():
    steps = [
        step("report", "list_tasks"),
        {"id": "groups", "tool": "facebook_status", "arguments": {}, "depends_on": ["status"]},
        step("status", "app_status"),
    ]
    ordered = validate_read_workflow({"steps": steps})
    assert [item["id"] for item in ordered] == ["report", "status", "groups"]
    calls = []
    ok, result = execute_read_workflow(
        {"steps": steps},
        lambda name, args: calls.append(name) or ToolExecution(name != "app_status", "read"),
    )
    assert not ok
    assert calls == ["list_tasks", "app_status"]
    assert "groups" in result and "التخطي" in result


@pytest.mark.parametrize("steps", [
    [dict(step("a", "app_status"), depends_on=["missing"])],
    [dict(step("a", "app_status"), depends_on=["b"]), dict(step("b", "list_tasks"), depends_on=["a"])],
    [dict(step("a", "app_status"), depends_on=["a"])],
    [dict(step("a", "app_status"), depends_on=["b", "b"]), step("b", "list_tasks")],
])
def test_invalid_workflow_dependencies_are_rejected(steps):
    with pytest.raises(ValueError):
        validate_read_workflow({"steps": steps})


def test_fixed_repeat_compiles_to_serial_receipts_and_rewrites_dependencies():
    plan = {"steps": [dict(step("poll", "app_status"), repeat=3),
                      dict(step("report", "list_tasks"), depends_on=["poll"])]}
    expanded = validate_read_workflow(plan)
    assert [s["id"] for s in expanded] == ["poll_r1", "poll_r2", "poll_r3", "report"]
    assert [s["depends_on"] for s in expanded] == [[], ["poll_r1"], ["poll_r2"], ["poll_r3"]]
    assert validate_read_workflow({"steps": list(expanded)}) == expanded
    assert all("repeat" not in s for s in expanded)


@pytest.mark.parametrize("repeat", [0, -1, 4, True, False, 1.0, "2", None, [], {}])
def test_repeat_rejects_invalid_counts(repeat):
    with pytest.raises(ValueError):
        validate_read_workflow({"steps": [dict(step("a", "app_status"), repeat=repeat)]})


@pytest.mark.parametrize("steps", [
    [dict(step("a", "app_status"), repeat=3), dict(step("b", "list_tasks"), repeat=3)],
    [dict(step("a", "app_status"), repeat=2), step("a_r1", "list_tasks")],
    [dict(step("abcdefghijklmn", "app_status"), repeat=2)],
    [dict(step("a", "run_facebook_rule_now"), repeat=2)],
    [dict(step("a", "app_status"), repeat=2, depends_on=["b"]), dict(step("b", "list_tasks"), depends_on=["a"])],
    [dict(step("a", "app_status"), repeat=2, depends_on=["a_r1"])],
])
def test_repeat_rejects_budget_collisions_writes_and_cycles(steps):
    with pytest.raises(ValueError):
        validate_read_workflow({"steps": steps})


def test_repeat_stops_after_failed_iteration_and_skips_dependent():
    calls, receipts = [], []
    plan = {"steps": [dict(step("poll", "app_status"), repeat=3),
                      dict(step("report", "list_tasks"), depends_on=["poll"])]}
    def execute(name, args):
        calls.append(name)
        return ToolExecution(len(calls) == 1, "untrusted result")
    ok, _ = execute_read_workflow(plan, execute, checkpoint=lambda *args: receipts.append(args) or True)
    assert not ok and calls == ["app_status", "app_status"]
    assert receipts == [(1, "app_status", "pending"), (1, "app_status", "returned"),
                        (2, "app_status", "pending"), (2, "app_status", "rejected"),
                        (3, "app_status", "skipped"), (4, "list_tasks", "skipped")]


@pytest.mark.parametrize("state", ["pending", "returned"])
def test_checkpoint_failure_stops_dispatch(state):
    calls = []
    plan = {"steps": [dict(step("poll", "app_status"), repeat=3)]}
    with pytest.raises(ValueError, match="checkpoint"):
        execute_read_workflow(plan, lambda name, args: calls.append(name) or ToolExecution(True, "ok"),
                              checkpoint=lambda ordinal, tool, status: status != state)
    assert calls == ([] if state == "pending" else ["app_status"])


@pytest.mark.parametrize("completed", [{"poll_r2"}, {"missing"}])
def test_repeat_resume_rejects_inconsistent_completed_receipts(completed):
    calls = []
    with pytest.raises(ValueError, match="contradict"):
        execute_read_workflow({"steps": [dict(step("poll", "app_status"), repeat=3)]},
                              lambda *args: calls.append(args), completed_steps=completed)
    assert not calls
