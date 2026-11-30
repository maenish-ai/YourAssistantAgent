import pytest

from yaa_lite.agent.read_workflow import (
    decode_read_workflow, encode_read_workflow, execute_read_workflow,
    remaining_read_workflow, validate_read_workflow,
)
from yaa_lite.agent.tools import ToolExecution


def step(key, tool, arguments=None, depends_on=None):
    item = {"id": key, "tool": tool, "arguments": arguments or {}}
    if depends_on is not None:
        item["depends_on"] = depends_on
    return item


@pytest.mark.parametrize("arguments", [
    None, {}, {"steps": []}, {"steps": [step("bad id", "app_status")]},
    {"steps": [step("a", "discover_facebook_groups")]},
    {"steps": [step("a", "run_facebook_rule_now")]},
    {"steps": [step("a", "app_status", {"unexpected": "x"})]},
    {"steps": [step("a", "count_facebook_groups", {"keyword": 3})]},
    {"steps": [step("a", "count_facebook_groups", {"keyword": "x" * 101})]},
    {"steps": [step("a", "app_status"), step("a", "list_tasks")]},
    {"steps": [step("a", "app_status", depends_on=["missing"])]},
    {"steps": [step("a", "app_status", depends_on=["b"]), step("b", "list_tasks", depends_on=["a"])]},
    {"steps": [step("a", "app_status")] * 6},
    {"steps": [step("a", "app_status")], "source_run_id": True},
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
    with pytest.raises(ValueError):
        execute_read_workflow({"steps": [step("a", "discover_facebook_groups")]},
                              lambda *args: calls.append(args))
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


def test_dependencies_skip_only_dependents_and_allow_independent_reads():
    calls, checkpoints = [], []
    steps = {"steps": [
        step("a", "app_status"),
        step("b", "list_tasks", depends_on=["a"]),
        step("c", "backup_status"),
    ]}
    def execute(name, args):
        calls.append(name)
        return ToolExecution(name != "app_status", "unavailable" if name == "app_status" else "ok")
    ok, _ = execute_read_workflow(steps, execute, checkpoint=lambda *args: checkpoints.append(args))
    assert not ok and calls == ["app_status", "backup_status"]
    assert checkpoints == [
        (1, "app_status", "pending"), (1, "app_status", "rejected"),
        (2, "list_tasks", "skipped"),
        (3, "backup_status", "pending"), (3, "backup_status", "returned"),
    ]


def test_cancel_or_revoked_permission_checkpoints_unstarted_steps_without_execution():
    calls, checkpoints = [], []
    ok, _ = execute_read_workflow(
        {"steps": [step("a", "app_status"), step("b", "list_tasks")]},
        lambda *args: calls.append(args) or ToolExecution(True, "ok"),
        checkpoint=lambda *args: checkpoints.append(args),
        permitted=lambda: False,
    )
    assert not ok and not calls
    assert checkpoints == [(1, "app_status", "skipped"), (2, "list_tasks", "skipped")]


def test_workflow_codec_and_remaining_steps_are_deterministic():
    steps = validate_read_workflow({"steps": [
        step("a", "app_status"),
        step("b", "list_tasks", depends_on=["a"]),
        step("c", "backup_status"),
    ]})
    assert decode_read_workflow(encode_read_workflow(steps)) == steps
    remaining = remaining_read_workflow(steps, [
        {"step": 1, "tool": "app_status", "state": "returned"},
        {"step": 2, "tool": "list_tasks", "state": "planned"},
        {"step": 3, "tool": "backup_status", "state": "pending"},
    ])
    assert remaining == (
        {"id": "b", "tool": "list_tasks", "arguments": {}, "depends_on": []},
        {"id": "c", "tool": "backup_status", "arguments": {}, "depends_on": []},
    )


def test_remaining_workflow_accepts_sqlite_rows_without_copying_result_content(tmp_path):
    import sqlite3
    steps = validate_read_workflow({"steps": [step("a", "app_status")]})
    with sqlite3.connect(tmp_path / "ledger.sqlite") as con:
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE ledger(step INTEGER, tool TEXT, state TEXT)")
        con.execute("INSERT INTO ledger VALUES(1,'app_status','returned')")
        rows = con.execute("SELECT step,tool,state FROM ledger").fetchall()
    assert remaining_read_workflow(steps, rows) == ()


def test_invalid_or_mismatched_workflow_ledger_is_rejected():
    steps = validate_read_workflow({"steps": [step("a", "app_status")]})
    with pytest.raises(ValueError):
        remaining_read_workflow(steps, [{"step": 2, "tool": "app_status", "state": "planned"}])
    with pytest.raises(ValueError):
        remaining_read_workflow(steps, [{"step": 1, "tool": "list_tasks", "state": "planned"}])

def test_dependencies_are_topologically_ordered_when_prerequisite_is_listed_later():
    calls = []
    steps = {"steps": [
        step("dependent", "list_tasks", depends_on=["status"]),
        step("independent", "backup_status"),
        step("status", "app_status"),
    ]}
    ok, _ = execute_read_workflow(
        steps, lambda name, args: calls.append(name) or ToolExecution(True, "ok"))
    assert ok and calls == ["independent" if False else "backup_status", "app_status", "list_tasks"]
