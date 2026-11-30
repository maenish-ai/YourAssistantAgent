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
    steps = {"steps": [step("a", "app_status"), step("b", "count_facebook_groups", {"keyword": "north"})]}
    ok, result = execute_read_workflow(steps, lambda name, args: calls.append((name, args)) or ToolExecution(True, "ok"))
    assert ok and [name for name, _ in calls] == ["app_status", "count_facebook_groups"]
    assert calls[1][1] == {"keyword": "north"}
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
        step("e", "count_facebook_groups", {"keyword": ""}),
    ]}
    ok, result = execute_read_workflow(
        steps, lambda name, args: calls.append(name) or ToolExecution(True, "x" * 2000))
    assert ok and calls == ["app_status", "facebook_status", "list_tasks", "backup_status", "count_facebook_groups"]
    assert len(result) <= 4000
