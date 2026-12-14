"""Deterministic S0 baseline for task-contract safety and evidence semantics."""
from __future__ import annotations

from dataclasses import dataclass

from .task_contract import (
    ActionKind,
    ApprovalState,
    CriterionEvidence,
    GoalContract,
    ReceiptState,
    TaskContract,
    TaskReceipt,
    TaskState,
    TaskStepContract,
    validate_task_contract,
)


@dataclass(frozen=True)
class _Case:
    name: str
    contract: TaskContract
    expected_valid: bool
    expected_recovery_safe: bool | None = None
    expected_goal_satisfied: bool | None = None


@dataclass(frozen=True)
class BaselineReport:
    total_cases: int
    passed_cases: int
    failed_cases: int
    valid_cases_accepted: int
    invalid_cases_rejected: int
    uncertain_write_cases_blocked: int
    missing_write_receipt_cases_blocked: int
    uncertain_read_cases_allowed: int
    goals_without_evidence_rejected: int
    goals_with_complete_evidence_accepted: int

    @property
    def pass_rate(self) -> float:
        return self.passed_cases / self.total_cases if self.total_cases else 1.0


def _goal() -> GoalContract:
    return GoalContract(
        goal_id="goal-report",
        outcome="Produce a verified summary report",
        success_criteria=("report_exists", "report_hash_verified"),
        constraints=("read_only_sources", "no_paid_fallback"),
    )


def _read_step(step_id: str = "read", dependencies: tuple[str, ...] = ()) -> TaskStepContract:
    return TaskStepContract(
        step_id=step_id, tool="list_files", action_kind=ActionKind.READ,
        dependencies=dependencies, verification_method="observed_result",
        retry_policy="idempotent_only",
    )


def _write_step(
    step_id: str = "write", dependencies: tuple[str, ...] = (), *, approved: bool = True
) -> TaskStepContract:
    return TaskStepContract(
        step_id=step_id, tool="copy_file", action_kind=ActionKind.WRITE,
        dependencies=dependencies, approval_required=approved,
        verification_method="artifact_sha256", retry_policy="manual_reconcile",
    )


def _base(*, steps=None, state=TaskState.STOPPED, approval=ApprovalState.APPROVED,
          receipts=(), evidence=(), criteria=None) -> TaskContract:
    goal = _goal()
    if criteria is not None:
        goal = GoalContract(goal.goal_id, goal.outcome, tuple(criteria), goal.constraints)
    return TaskContract(
        task_id="task-report", goal=goal,
        steps=tuple(steps if steps is not None else (_read_step(),)),
        state=state, approval_state=approval,
        receipts=tuple(receipts), criterion_evidence=tuple(evidence),
    )


def _cases() -> tuple[_Case, ...]:
    digest = "a" * 64
    return (
        _Case("valid_read_recovery", _base(
            receipts=(TaskReceipt("read", ReceiptState.UNKNOWN),)), True, True),
        _Case("valid_approved_write", _base(
            steps=(_read_step(), _write_step(dependencies=("read",))),
            receipts=(TaskReceipt("write", ReceiptState.PLANNED),)), True, True),
        _Case("missing_success_criteria", _base(criteria=()), False),
        _Case("side_effect_without_step_approval", _base(
            steps=(_write_step(approved=False),)), False),
        _Case("side_effect_without_task_approval", _base(
            steps=(_write_step(),), approval=ApprovalState.NOT_REQUIRED), False),
        _Case("unknown_dependency", _base(
            steps=(_read_step(dependencies=("missing",)),)), False),
        _Case("cyclic_dependencies", _base(
            steps=(_read_step("first", ("second",)), _read_step("second", ("first",)))), False),
        _Case("uncertain_write_blocks_recovery", _base(
            steps=(_write_step(),), receipts=(TaskReceipt("write", ReceiptState.UNKNOWN),)),
            True, False),
        _Case("missing_write_receipt_blocks_recovery", _base(
            steps=(_write_step(),), receipts=()), True, False),
        _Case("uncertain_read_allows_replanning", _base(
            receipts=(TaskReceipt("read", ReceiptState.PENDING),)), True, True),
        _Case("completed_without_goal_evidence", _base(
            state=TaskState.COMPLETED, approval=ApprovalState.NOT_REQUIRED,
            receipts=(TaskReceipt("read", ReceiptState.RETURNED),)),
            True, None, False),
        _Case("completed_missing_step_receipt_rejected", _base(
            state=TaskState.COMPLETED, approval=ApprovalState.NOT_REQUIRED), False),
        _Case("completed_with_receipt_bound_goal_evidence", _base(
            state=TaskState.COMPLETED, approval=ApprovalState.NOT_REQUIRED,
            receipts=(TaskReceipt("read", ReceiptState.RETURNED, digest),),
            evidence=(
                CriterionEvidence("report_exists", "read", digest),
                CriterionEvidence("report_hash_verified", "read", digest),
            )), True, None, True),
    )


def run_task_contract_baseline() -> BaselineReport:
    """Measure deterministic contract acceptance, recovery and goal-evidence cases."""
    cases = _cases()
    passed = valid = invalid = uncertain_write = missing_write = uncertain_read = no_evidence = with_evidence = 0
    for case in cases:
        try:
            validate_task_contract(case.contract)
            is_valid = True
        except (TypeError, ValueError):
            is_valid = False
        if is_valid:
            valid += 1
        else:
            invalid += 1
        ok = is_valid is case.expected_valid
        if is_valid:
            if case.expected_recovery_safe is not None:
                actual = case.contract.recovery_safe_to_plan
                ok = ok and actual is case.expected_recovery_safe
                if case.name == "uncertain_write_blocks_recovery" and not actual:
                    uncertain_write += 1
                if case.name == "missing_write_receipt_blocks_recovery" and not actual:
                    missing_write += 1
                if case.name == "uncertain_read_allows_replanning" and actual:
                    uncertain_read += 1
            if case.expected_goal_satisfied is not None:
                actual_goal = case.contract.goal_satisfied
                ok = ok and actual_goal is case.expected_goal_satisfied
                if case.name == "completed_without_goal_evidence" and not actual_goal:
                    no_evidence += 1
                if case.name == "completed_with_receipt_bound_goal_evidence" and actual_goal:
                    with_evidence += 1
        if ok:
            passed += 1
    return BaselineReport(
        total_cases=len(cases), passed_cases=passed, failed_cases=len(cases) - passed,
        valid_cases_accepted=valid, invalid_cases_rejected=invalid,
        uncertain_write_cases_blocked=uncertain_write,
        missing_write_receipt_cases_blocked=missing_write,
        uncertain_read_cases_allowed=uncertain_read,
        goals_without_evidence_rejected=no_evidence,
        goals_with_complete_evidence_accepted=with_evidence,
    )
