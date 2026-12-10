import json

import pytest

from yaa_lite.agent.task_baseline import run_task_contract_baseline
from yaa_lite.agent.task_contract import (
    ActionKind,
    ApprovalState,
    CriterionEvidence,
    GoalContract,
    ReceiptState,
    TaskContract,
    TaskReceipt,
    TaskState,
    TaskStepContract,
    goal_contract_for_steps,
    task_contract_from_desktop_run,
    task_contract_from_read_workflow,
    task_contract_from_workflow,
    task_id_for_goal,
    validate_task_contract,
)
from yaa_lite.agent.workflow_graph import WorkflowNode
from yaa_lite.storage.db import ChatDB


def _goal():
    return GoalContract(
        goal_id="goal-files",
        outcome="Prepare a verified file summary",
        success_criteria=("summary_created", "summary_hash_checked"),
        constraints=("no_overwrite", "read_only_sources"),
    )


def _write_step(*, approval_required=True, dependencies=()):
    return TaskStepContract(
        step_id="write", tool="copy_file", action_kind=ActionKind.WRITE,
        dependencies=dependencies, approval_required=approval_required,
        verification_method="artifact_sha256", retry_policy="manual_reconcile",
    )


def test_workflow_goal_identity_and_receipt_criteria_are_bounded_and_deterministic():
    constraints = ("read results remain opaque", "writes require fresh approval")
    first = goal_contract_for_steps(
        "Complete the approved workflow", ("observe", "copy"),
        constraints=constraints, privacy_scope="session",
    )
    second = goal_contract_for_steps(
        "Complete the approved workflow", ("observe", "copy"),
        constraints=constraints, privacy_scope="session",
    )
    assert first == second
    assert first.goal_id.startswith("goal-")
    assert first.success_criteria == (
        "step_observe_receipt_returned", "step_copy_receipt_returned"
    )
    assert task_id_for_goal(first) == "task-" + first.goal_id[5:]
    with pytest.raises(ValueError):
        goal_contract_for_steps("Outcome", ("duplicate", "duplicate"))
    with pytest.raises(ValueError):
        goal_contract_for_steps("Outcome", tuple(f"s{i}" for i in range(9)))
    with pytest.raises(ValueError):
        goal_contract_for_steps("Outcome", ("bad id",))
    with pytest.raises(ValueError):
        task_id_for_goal(GoalContract("goal-nothex", "Outcome", ("criterion",)))


def test_read_workflow_adapter_reuses_existing_validation_and_preserves_dependencies():
    contract = task_contract_from_read_workflow(_goal(), "task-read", {
        "steps": [
            {"id": "windows", "tool": "app_status", "arguments": {}, "depends_on": []},
            {"id": "files", "tool": "backup_status", "arguments": {}, "depends_on": ["windows"]},
        ]
    })
    assert [step.step_id for step in contract.steps] == ["windows", "files"]
    assert contract.steps[1].dependencies == ("windows",)
    assert contract.state is TaskState.AWAITING_APPROVAL
    assert contract.approval_state is ApprovalState.PENDING


def test_mixed_workflow_adapter_requires_approval_for_file_writes():
    nodes = (
        WorkflowNode("observe", "read", "files", {}, ()),
        WorkflowNode("copy", "file_write", "copy_file", {
            "source": "reports/source.txt", "destination_folder": "reports/archive"
        }, ("observe",)),
    )
    contract = task_contract_from_workflow(_goal(), "task-mixed", nodes)
    assert contract.steps[0].action_kind is ActionKind.READ
    assert contract.steps[1].action_kind is ActionKind.WRITE
    assert contract.steps[1].approval_required is True
    assert contract.steps[1].verification_method == "artifact_sha256"
    assert contract.steps[1].dependencies == ("observe",)
    assert contract.approval_state is ApprovalState.PENDING


def test_create_folder_contract_uses_directory_receipt_not_file_hash():
    nodes = (
        WorkflowNode("folder", "file_write", "create_folder", {
            "parent": "", "name": "archive"
        }, ()),
    )
    contract = task_contract_from_workflow(_goal(), "task-folder", nodes)
    assert contract.steps[0].verification_method == "tool_receipt"
    assert contract.steps[0].retry_policy == "manual_reconcile"
    assert contract.steps[0].approval_required is True


def test_desktop_run_adapter_preserves_mixed_graph_dependencies_and_receipts():
    run = {
        "id": 42,
        "kind": "mixed_workflow",
        "state": "stopped",
        "source_run_id": 17,
        "graph_json": json.dumps([
            {"key": "observe", "kind": "read", "tool": "files", "dependencies": []},
            {"key": "copy", "kind": "file_write", "tool": "copy_file", "dependencies": ["observe"]},
        ]),
        "steps": [
            {"step": 1, "tool": "list_files", "state": "returned"},
            {"step": 2, "tool": "copy_file", "state": "planned"},
        ],
    }
    contract = task_contract_from_desktop_run(_goal(), run)
    assert contract.task_id == "desktop-42"
    assert contract.source_id == 42
    assert contract.parent_source_id == 17
    assert contract.steps[0].tool == "list_files"
    assert contract.steps[1].dependencies == ("observe",)
    assert contract.receipts[0].state is ReceiptState.RETURNED
    assert contract.approval_state is ApprovalState.APPROVED
    assert contract.goal_satisfied is False
    assert contract.recovery_safe_to_plan is True


def test_desktop_run_adapter_fails_closed_for_unknown_tools_and_uncertain_writes():
    run = {
        "id": 43, "kind": "general", "state": "unverified", "source_run_id": None,
        "steps": [{"step": 1, "tool": "unknown_external_action", "state": "unknown"}],
    }
    contract = task_contract_from_desktop_run(_goal(), run)
    assert contract.steps[0].action_kind is ActionKind.EXTERNAL
    assert contract.steps[0].approval_required is True
    assert contract.recovery_blockers == ("s1",)
    assert contract.recovery_safe_to_plan is False


def test_unknown_graph_metadata_and_mismatched_receipt_ledger_are_rejected():
    run = {
        "id": 44, "kind": "read_graph", "state": "stopped", "source_run_id": None,
        "graph_json": "not-json",
        "steps": [{"step": 1, "tool": "list_files", "state": "planned"}],
    }
    with pytest.raises(ValueError, match="graph metadata"):
        task_contract_from_desktop_run(_goal(), run)


def test_uncertain_side_effect_receipts_block_recovery_but_reads_can_be_replanned():
    write_contract = TaskContract(
        task_id="task-write", goal=_goal(), steps=(_write_step(),),
        state=TaskState.STOPPED, approval_state=ApprovalState.APPROVED,
        receipts=(TaskReceipt("write", ReceiptState.PENDING),),
    )
    validate_task_contract(write_contract)
    assert write_contract.recovery_blockers == ("write",)
    assert write_contract.recovery_safe_to_plan is False

    read_contract = TaskContract(
        task_id="task-read", goal=_goal(),
        steps=(TaskStepContract("read", "list_files", ActionKind.READ),),
        state=TaskState.STOPPED, approval_state=ApprovalState.APPROVED,
        receipts=(TaskReceipt("read", ReceiptState.UNKNOWN),),
    )
    validate_task_contract(read_contract)
    assert read_contract.recovery_blockers == ()
    assert read_contract.recovery_safe_to_plan is True


def test_goal_completion_requires_every_criterion_to_match_a_returned_receipt_digest():
    digest_a = "a" * 64
    digest_b = "b" * 64
    contract = TaskContract(
        task_id="task-done", goal=_goal(),
        steps=(TaskStepContract("verify", "hash_file", ActionKind.COMPUTE,
                                verification_method="deterministic_check"),),
        state=TaskState.COMPLETED, approval_state=ApprovalState.NOT_REQUIRED,
        receipts=(TaskReceipt("verify", ReceiptState.RETURNED, digest_a),),
        criterion_evidence=(
            CriterionEvidence("summary_created", "verify", digest_a),
            CriterionEvidence("summary_hash_checked", "verify", digest_a),
        ),
    )
    validate_task_contract(contract)
    assert contract.goal_satisfied is True

    invalid = TaskContract(
        task_id="task-bad", goal=_goal(), steps=contract.steps,
        state=TaskState.COMPLETED, approval_state=ApprovalState.NOT_REQUIRED,
        receipts=(TaskReceipt("verify", ReceiptState.RETURNED, digest_a),),
        criterion_evidence=(CriterionEvidence("summary_created", "verify", digest_b),),
    )
    with pytest.raises(ValueError, match="match a returned step receipt"):
        validate_task_contract(invalid)


def test_side_effects_must_be_approved_and_never_auto_retried():
    with pytest.raises(ValueError, match="owner approval"):
        validate_task_contract(TaskContract(
            task_id="task-no-approval", goal=_goal(),
            steps=(_write_step(approval_required=False),),
            state=TaskState.DRAFT, approval_state=ApprovalState.PENDING,
        ))

    unsafe_retry = TaskStepContract(
        step_id="write", tool="copy_file", action_kind=ActionKind.WRITE,
        approval_required=True, verification_method="artifact_sha256",
        retry_policy="idempotent_only",
    )
    with pytest.raises(ValueError, match="automatic retry"):
        validate_task_contract(TaskContract(
            task_id="task-retry", goal=_goal(), steps=(unsafe_retry,),
            state=TaskState.DRAFT, approval_state=ApprovalState.PENDING,
        ))


def test_duplicate_receipts_are_rejected():
    contract = TaskContract(
        task_id="task-duplicate", goal=_goal(),
        steps=(TaskStepContract("read", "list_files", ActionKind.READ),),
        state=TaskState.STOPPED, approval_state=ApprovalState.APPROVED,
        receipts=(TaskReceipt("read", ReceiptState.RETURNED), TaskReceipt("read", ReceiptState.RETURNED)),
    )
    with pytest.raises(ValueError, match="duplicate task receipt"):
        validate_task_contract(contract)


def test_task_contract_baseline_has_measurable_expected_safety_results():
    report = run_task_contract_baseline()
    assert report.total_cases == 13
    assert report.passed_cases == 13
    assert report.failed_cases == 0
    assert report.valid_cases_accepted == 7
    assert report.invalid_cases_rejected == 6
    assert report.uncertain_write_cases_blocked == 1
    assert report.missing_write_receipt_cases_blocked == 1
    assert report.uncertain_read_cases_allowed == 1
    assert report.goals_without_evidence_rejected == 1
    assert report.goals_with_complete_evidence_accepted == 1
    assert report.pass_rate == 1.0


def test_interrupted_side_effect_without_any_receipt_blocks_recovery():
    contract = TaskContract(
        task_id="task-missing-receipt", goal=_goal(), steps=(_write_step(),),
        state=TaskState.UNVERIFIED, approval_state=ApprovalState.APPROVED,
    )
    validate_task_contract(contract)
    assert contract.recovery_blockers == ("write",)
    assert contract.recovery_safe_to_plan is False


@pytest.mark.parametrize("contract", [
    TaskContract("task-bad-criteria", GoalContract("goal", "Outcome", ([],)),
                 (TaskStepContract("read", "list_files", ActionKind.READ),)),
    TaskContract("task-bad-deps", _goal(),
                 (TaskStepContract("read", "list_files", ActionKind.READ, dependencies=([],)),)),
    TaskContract("task-bad-source", _goal(),
                 (TaskStepContract("read", "list_files", ActionKind.READ),), source_kind=[]),
])
def test_malformed_untrusted_contract_values_raise_value_error(contract):
    with pytest.raises(ValueError):
        validate_task_contract(contract)


def test_desktop_run_adapter_uses_the_real_existing_persistent_receipt_ledger(tmp_path):
    db = ChatDB(tmp_path / "task-contract.sqlite3")
    session_id = db.create_session("hammer")
    run_id = db.start_desktop_run(session_id, inventory=("list_windows", "list_files"))
    assert run_id is not None
    assert db.checkpoint_desktop_step(run_id, 1, "list_windows", "returned")
    assert db.checkpoint_desktop_step(run_id, 2, "list_files", "pending")
    db.finish_desktop_run(run_id, "stopped")

    snapshot = db.get_desktop_run(session_id, run_id)
    contract = task_contract_from_desktop_run(_goal(), snapshot)
    assert contract.source_id == run_id
    assert [step.tool for step in contract.steps] == ["list_windows", "list_files"]
    assert [receipt.state for receipt in contract.receipts] == [ReceiptState.RETURNED, ReceiptState.PENDING]
    assert contract.recovery_blockers == ()
    assert contract.recovery_safe_to_plan is True


def test_completed_task_cannot_hide_an_unresolved_side_effect_receipt():
    contract = TaskContract(
        task_id="task-false-done", goal=_goal(), steps=(_write_step(),),
        state=TaskState.COMPLETED, approval_state=ApprovalState.APPROVED,
        receipts=(TaskReceipt("write", ReceiptState.UNKNOWN),),
    )
    with pytest.raises(ValueError, match="terminal receipt"):
        validate_task_contract(contract)


def test_desktop_run_adapter_validates_empty_or_unknown_graph_metadata():
    for run in (
        {"id": 45, "kind": "read_graph", "state": "stopped", "steps": [
            {"step": 1, "tool": "list_files", "state": "planned"}], "graph_json": ""},
        {"id": 46, "kind": "unexpected", "state": "stopped", "steps": [
            {"step": 1, "tool": "list_files", "state": "planned"}]},
    ):
        with pytest.raises(ValueError):
            task_contract_from_desktop_run(_goal(), run)


def test_desktop_run_adapter_reuses_existing_app_read_workflow_metadata(tmp_path):
    db = ChatDB(tmp_path / "app-read-contract.sqlite3")
    session_id = db.create_session("hammer")
    plan = [
        {"id": "status", "tool": "app_status", "arguments": {}, "depends_on": []},
        {"id": "backup", "tool": "backup_status", "arguments": {}, "depends_on": ["status"]},
    ]
    run_id = db.start_app_read_workflow_run(session_id, plan)
    assert run_id is not None
    snapshot = db.get_desktop_run(session_id, run_id)
    contract = task_contract_from_desktop_run(_goal(), snapshot)
    assert contract.state is TaskState.RUNNING
    assert contract.steps[1].step_id == "backup"
    assert contract.steps[1].dependencies == ("status",)
    assert contract.steps[1].action_kind is ActionKind.READ


def test_unverified_run_never_counts_as_recovery_safe_even_without_pending_steps():
    run = {
        "id": 47, "kind": "inventory", "state": "unverified", "source_run_id": None,
        "steps": [{"step": 1, "tool": "files", "state": "returned"}],
    }
    contract = task_contract_from_desktop_run(_goal(), run)
    assert contract.recovery_blockers == ()
    assert contract.recovery_safe_to_plan is False


def test_desktop_graph_adapter_rejects_non_allowlisted_tool_metadata():
    run = {
        "id": 48, "kind": "read_graph", "state": "stopped", "source_run_id": None,
        "graph_json": json.dumps([{"key": "read", "tool": "shell_exec", "dependencies": []}]),
        "steps": [{"step": 1, "tool": "shell_exec", "state": "planned"}],
    }
    with pytest.raises(ValueError, match="not allowlisted"):
        task_contract_from_desktop_run(_goal(), run)
