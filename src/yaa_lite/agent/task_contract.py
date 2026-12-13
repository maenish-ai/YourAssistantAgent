"""Unified, non-executing goal/task contract over existing workflow receipts.

This is an adapter and validation layer, not a second planner or executor. Existing
workflow validators, approval gates, encrypted payloads and SQLite run ledgers remain
the authorities for execution and recovery.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import re

from .read_workflow import READ_TOOL_LABELS, validate_read_workflow
from .workflow_graph import WorkflowNode, validate_workflow_graph
from ..remote.file_action_graph import WRITE_TOOLS
from ..remote.read_graph import READ_TOOLS


_ID = re.compile(r"^[a-z][a-z0-9_-]{0,47}$")
_TOOL = re.compile(r"^[a-z][a-z0-9_.-]{0,63}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_STEPS = 8
_MAX_CRITERIA = 8
_MAX_CONSTRAINTS = 12


class TaskState(str, Enum):
    DRAFT = "draft"
    AWAITING_APPROVAL = "awaiting_approval"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"
    UNVERIFIED = "unverified"


class ApprovalState(str, Enum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ActionKind(str, Enum):
    READ = "read"
    WRITE = "write"
    EXTERNAL = "external"
    COMPUTE = "compute"


class ReceiptState(str, Enum):
    PLANNED = "planned"
    PENDING = "pending"
    RETURNED = "returned"
    REJECTED = "rejected"
    UNKNOWN = "unknown"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class GoalContract:
    goal_id: str
    outcome: str
    success_criteria: tuple[str, ...]
    constraints: tuple[str, ...] = ()
    privacy_scope: str = "session"


@dataclass(frozen=True)
class TaskStepContract:
    step_id: str
    tool: str
    action_kind: ActionKind
    dependencies: tuple[str, ...] = ()
    approval_required: bool = False
    verification_method: str = "observed_result"
    retry_policy: str = "idempotent_only"


@dataclass(frozen=True)
class TaskReceipt:
    step_id: str
    state: ReceiptState
    result_sha256: str | None = None


@dataclass(frozen=True)
class CriterionEvidence:
    criterion: str
    source_step_id: str
    evidence_sha256: str


@dataclass(frozen=True)
class TaskContract:
    task_id: str
    goal: GoalContract
    steps: tuple[TaskStepContract, ...]
    state: TaskState = TaskState.DRAFT
    approval_state: ApprovalState = ApprovalState.PENDING
    receipts: tuple[TaskReceipt, ...] = ()
    criterion_evidence: tuple[CriterionEvidence, ...] = ()
    source_kind: str = "proposal"
    source_id: int | None = None
    parent_source_id: int | None = None

    @property
    def goal_satisfied(self) -> bool:
        try:
            validate_task_contract(self)
        except (TypeError, ValueError):
            return False
        return (
            self.state is TaskState.COMPLETED
            and not self.recovery_blockers
            and {item.criterion for item in self.criterion_evidence}
            == set(self.goal.success_criteria)
        )

    @property
    def recovery_blockers(self) -> tuple[str, ...]:
        by_step = {step.step_id: step for step in self.steps}
        receipts = {receipt.step_id: receipt for receipt in self.receipts}
        blockers = []
        for step_id, step in by_step.items():
            if step.action_kind not in {ActionKind.WRITE, ActionKind.EXTERNAL}:
                continue
            receipt = receipts.get(step_id)
            if receipt is None or receipt.state in {ReceiptState.PENDING, ReceiptState.UNKNOWN}:
                blockers.append(step_id)
        return tuple(sorted(blockers))

    @property
    def recovery_safe_to_plan(self) -> bool:
        """Whether a fresh, owner-approved continuation may be planned safely.

        This is not permission to execute or replay anything. Uncertain writes must
        first be reconciled through the existing owner-controlled receipt workflow.
        """
        try:
            validate_task_contract(self)
        except (TypeError, ValueError):
            return False
        return (
            self.state in {TaskState.FAILED, TaskState.STOPPED}
            and not self.recovery_blockers
        )


def _text(value: object, *, label: str, limit: int) -> None:
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or "\x00" in value):
        raise ValueError(f"Invalid {label}")


def goal_contract_for_steps(
    outcome: str,
    step_ids: tuple[str, ...] | list[str],
    *,
    constraints: tuple[str, ...] = (),
    privacy_scope: str = "session",
) -> GoalContract:
    """Create a deterministic, bounded goal envelope for an existing workflow plan."""
    if isinstance(step_ids, str):
        raise ValueError("Workflow step IDs must be a sequence")
    try:
        ids = tuple(step_ids)
    except TypeError as exc:
        raise ValueError("Workflow step IDs must be a sequence") from exc
    if (not 1 <= len(ids) <= _MAX_STEPS
            or any(not isinstance(item, str) or not _ID.fullmatch(item) for item in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError("Workflow goal needs 1 to 8 unique valid step IDs")
    if not isinstance(constraints, tuple) or len(constraints) > _MAX_CONSTRAINTS:
        raise ValueError("Workflow goal constraints must be a bounded tuple")
    _text(outcome, label="goal outcome", limit=500)
    for constraint in constraints:
        _text(constraint, label="goal constraint", limit=300)
    if len(set(constraints)) != len(constraints):
        raise ValueError("Workflow goal constraints must be unique")
    if (not isinstance(privacy_scope, str)
            or privacy_scope not in {"private", "session", "project", "public"}):
        raise ValueError("Unsupported goal privacy scope")
    criteria = tuple(f"step_{step_id}_receipt_returned" for step_id in ids)
    identity = json.dumps(
        {
            "outcome": outcome.strip(),
            "steps": ids,
            "constraints": constraints,
            "privacy_scope": privacy_scope,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    digest = hashlib.sha256(identity).hexdigest()[:24]
    return GoalContract(
        goal_id=f"goal-{digest}",
        outcome=outcome.strip(),
        success_criteria=criteria,
        constraints=constraints,
        privacy_scope=privacy_scope,
    )


def task_id_for_goal(goal: GoalContract) -> str:
    """Derive a stable task ID for an ephemeral contract projection."""
    if (not isinstance(goal, GoalContract) or not isinstance(goal.goal_id, str)
            or not re.fullmatch(r"goal-[0-9a-f]{24}", goal.goal_id)):
        raise ValueError("Invalid goal contract identity")
    return "task-" + goal.goal_id[5:]


def validate_task_contract(contract: TaskContract) -> TaskContract:
    """Validate IDs, goal criteria, typed steps, approval and receipt references."""
    if (not isinstance(contract, TaskContract) or not isinstance(contract.task_id, str)
            or not _ID.fullmatch(contract.task_id)):
        raise ValueError("Invalid task contract identity")
    goal = contract.goal
    if not isinstance(goal, GoalContract) or not isinstance(goal.goal_id, str) or not _ID.fullmatch(goal.goal_id):
        raise ValueError("Invalid goal contract identity")
    _text(goal.outcome, label="goal outcome", limit=500)
    if (not isinstance(goal.success_criteria, tuple)
            or not 1 <= len(goal.success_criteria) <= _MAX_CRITERIA):
        raise ValueError("A goal needs 1 to 8 unique success criteria")
    for criterion in goal.success_criteria:
        _text(criterion, label="success criterion", limit=300)
    if len(set(goal.success_criteria)) != len(goal.success_criteria):
        raise ValueError("Goal success criteria must be unique")
    if not isinstance(goal.constraints, tuple) or len(goal.constraints) > _MAX_CONSTRAINTS:
        raise ValueError("Goal constraints must be a bounded unique tuple")
    for constraint in goal.constraints:
        _text(constraint, label="goal constraint", limit=300)
    if len(set(goal.constraints)) != len(goal.constraints):
        raise ValueError("Goal constraints must be unique")
    if (not isinstance(goal.privacy_scope, str)
            or goal.privacy_scope not in {"private", "session", "project", "public"}):
        raise ValueError("Unsupported goal privacy scope")
    if not isinstance(contract.state, TaskState) or not isinstance(contract.approval_state, ApprovalState):
        raise ValueError("Task and approval states must use the typed enums")
    if not isinstance(contract.source_kind, str) or contract.source_kind not in {
        "proposal", "mixed_workflow", "read_workflow", "desktop_run", "app_tool", "scheduler", "external_service"
    }:
        raise ValueError("Unsupported task source kind")
    for label, value in (("source", contract.source_id), ("parent source", contract.parent_source_id)):
        if value is not None and (type(value) is not int or value < 1):
            raise ValueError(f"Invalid {label} record ID")
    if contract.source_kind == "desktop_run" and contract.source_id is None:
        raise ValueError("A desktop-run adapter must retain its source record ID")

    if not isinstance(contract.steps, tuple) or not 1 <= len(contract.steps) <= _MAX_STEPS:
        raise ValueError("A task needs 1 to 8 typed steps")
    by_id: dict[str, TaskStepContract] = {}
    for step in contract.steps:
        if (not isinstance(step, TaskStepContract) or not isinstance(step.step_id, str)
                or not _ID.fullmatch(step.step_id) or step.step_id in by_id
                or not isinstance(step.tool, str) or not _TOOL.fullmatch(step.tool)
                or not isinstance(step.action_kind, ActionKind)
                or type(step.approval_required) is not bool
                or not isinstance(step.dependencies, tuple)
                or len(step.dependencies) > _MAX_STEPS - 1):
            raise ValueError("Invalid typed task step")
        if any(not isinstance(dep, str) or not _ID.fullmatch(dep) for dep in step.dependencies):
            raise ValueError("Invalid task dependency ID")
        if len(set(step.dependencies)) != len(step.dependencies):
            raise ValueError("Duplicate task dependency")
        if not isinstance(step.verification_method, str) or step.verification_method not in {
            "observed_result", "tool_receipt", "external_receipt", "artifact_sha256",
            "owner_reconciliation", "deterministic_check",
        }:
            raise ValueError("Unsupported task verification method")
        if (not isinstance(step.retry_policy, str)
                or step.retry_policy not in {"never", "idempotent_only", "manual_reconcile"}):
            raise ValueError("Unsupported task retry policy")
        if step.action_kind in {ActionKind.WRITE, ActionKind.EXTERNAL}:
            if not step.approval_required:
                raise ValueError("Side-effecting steps must require owner approval")
            if step.retry_policy not in {"never", "manual_reconcile"}:
                raise ValueError("Side-effecting steps cannot use automatic retry policy")
            if not isinstance(step.verification_method, str) or step.verification_method not in {
                "tool_receipt", "external_receipt", "artifact_sha256", "owner_reconciliation"
            }:
                raise ValueError("Side-effecting steps need receipt or artifact verification")
        by_id[step.step_id] = step

    for step in contract.steps:
        if any(dep == step.step_id or dep not in by_id for dep in step.dependencies):
            raise ValueError("Task dependency is missing or self-referential")
    completed: set[str] = set()
    while len(completed) < len(by_id):
        ready = next((step for step in contract.steps if step.step_id not in completed
                      and all(dep in completed for dep in step.dependencies)), None)
        if ready is None:
            raise ValueError("Task dependency graph contains a cycle")
        completed.add(ready.step_id)

    has_side_effect = any(step.action_kind in {ActionKind.WRITE, ActionKind.EXTERNAL} for step in contract.steps)
    if has_side_effect and contract.approval_state is ApprovalState.NOT_REQUIRED:
        raise ValueError("A task with side effects cannot waive approval")
    if (has_side_effect and contract.state in {TaskState.RUNNING, TaskState.COMPLETED}
            and contract.approval_state is not ApprovalState.APPROVED):
        raise ValueError("A running or completed side-effect task needs recorded approval")
    if (contract.approval_state is ApprovalState.REJECTED
            and contract.state in {TaskState.RUNNING, TaskState.COMPLETED}):
        raise ValueError("A rejected task cannot be running or completed")

    if not isinstance(contract.receipts, tuple) or len(contract.receipts) > _MAX_STEPS:
        raise ValueError("Task receipts exceed the step limit")
    receipt_by_step: dict[str, TaskReceipt] = {}
    for receipt in contract.receipts:
        if (not isinstance(receipt, TaskReceipt) or not isinstance(receipt.step_id, str)
                or receipt.step_id not in by_id or receipt.step_id in receipt_by_step
                or not isinstance(receipt.state, ReceiptState)):
            raise ValueError("Invalid or duplicate task receipt")
        if receipt.result_sha256 is not None:
            if (receipt.state is not ReceiptState.RETURNED or not isinstance(receipt.result_sha256, str)
                    or not _SHA256.fullmatch(receipt.result_sha256)):
                raise ValueError("Receipt digest must bind a returned result")
        receipt_by_step[receipt.step_id] = receipt

    if contract.state is TaskState.COMPLETED:
        for step in contract.steps:
            receipt = receipt_by_step.get(step.step_id)
            if receipt is None or receipt.state not in {ReceiptState.RETURNED, ReceiptState.SKIPPED}:
                raise ValueError("A completed task needs a terminal receipt for every step")

    if not isinstance(contract.criterion_evidence, tuple) or len(contract.criterion_evidence) > _MAX_CRITERIA:
        raise ValueError("Goal evidence exceeds the criterion limit")
    evidence_by_criterion: dict[str, CriterionEvidence] = {}
    for evidence in contract.criterion_evidence:
        if (not isinstance(evidence, CriterionEvidence)
                or not isinstance(evidence.criterion, str)
                or evidence.criterion not in goal.success_criteria
                or evidence.criterion in evidence_by_criterion
                or not isinstance(evidence.source_step_id, str)
                or evidence.source_step_id not in by_id
                or not isinstance(evidence.evidence_sha256, str)
                or not _SHA256.fullmatch(evidence.evidence_sha256)):
            raise ValueError("Invalid or duplicate success-criterion evidence")
        receipt = receipt_by_step.get(evidence.source_step_id)
        if (receipt is None or receipt.state is not ReceiptState.RETURNED
                or receipt.result_sha256 != evidence.evidence_sha256):
            raise ValueError("Success-criterion evidence must match a returned step receipt digest")
        evidence_by_criterion[evidence.criterion] = evidence
    return contract


def task_contract_from_read_workflow(
    goal: GoalContract,
    task_id: str,
    arguments: dict,
) -> TaskContract:
    """Adapt the existing read-only workflow plan; does not execute or persist it."""
    steps = validate_read_workflow(arguments)
    contract = TaskContract(
        task_id=task_id,
        goal=goal,
        steps=tuple(TaskStepContract(
            step_id=step["id"], tool=step["tool"], action_kind=ActionKind.READ,
            dependencies=tuple(step["depends_on"]), approval_required=False,
            verification_method="observed_result", retry_policy="idempotent_only",
        ) for step in steps),
        state=TaskState.AWAITING_APPROVAL,
        approval_state=ApprovalState.PENDING,
        source_kind="read_workflow",
    )
    return validate_task_contract(contract)


def task_contract_from_workflow(
    goal: GoalContract,
    task_id: str,
    nodes: tuple[WorkflowNode, ...] | list[WorkflowNode],
) -> TaskContract:
    """Adapt the existing mixed read/file-write DAG without creating an executor."""
    ordered = validate_workflow_graph(nodes)
    contract = TaskContract(
        task_id=task_id,
        goal=goal,
        steps=tuple(TaskStepContract(
            step_id=node.key,
            tool=node.tool,
            action_kind=ActionKind.READ if node.kind == "read" else ActionKind.WRITE,
            dependencies=node.dependencies,
            approval_required=node.kind == "file_write",
            verification_method=(
                "observed_result" if node.kind == "read"
                else "tool_receipt" if node.tool == "create_folder"
                else "artifact_sha256"
            ),
            retry_policy="idempotent_only" if node.kind == "read" else "manual_reconcile",
        ) for node in ordered),
        state=TaskState.AWAITING_APPROVAL,
        approval_state=ApprovalState.PENDING,
        source_kind="mixed_workflow",
    )
    return validate_task_contract(contract)


_READ_ONLY_TOOLS = frozenset(READ_TOOLS.values()) | frozenset({
    "app_status", "facebook_status", "list_tasks", "backup_status", "count_facebook_groups",
})

_RUN_STATES = {
    "running": TaskState.RUNNING,
    "done": TaskState.COMPLETED,
    "failed": TaskState.FAILED,
    "stopped": TaskState.STOPPED,
    "unverified": TaskState.UNVERIFIED,
}
_RECEIPT_STATES = {state.value: state for state in ReceiptState}


def _stored_step_metadata(run: dict, stored_steps: list[dict]) -> list[dict]:
    """Read only the redacted graph metadata already stored by existing ledgers."""
    raw = run.get("graph_json")
    run_kind = run.get("kind")
    graph_kinds = {"mixed_workflow", "read_graph", "file_action_graph", "app_read_workflow"}
    ledger_kinds = {"general", "inventory"}
    if raw is None:
        if run_kind not in ledger_kinds:
            raise ValueError("Desktop run is missing its required graph metadata")
        return [
            {"step_id": f"s{item['step']}", "tool": item["tool"], "dependencies": (), "kind": None}
            for item in stored_steps
        ]
    if run_kind not in graph_kinds or not isinstance(raw, str) or not raw.strip():
        raise ValueError("Stored task graph metadata is invalid")
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("Stored task graph metadata is invalid") from exc
    if not isinstance(parsed, list) or len(parsed) != len(stored_steps):
        raise ValueError("Stored task graph does not match its step ledger")
    metadata = []
    for item, receipt in zip(parsed, stored_steps):
        if not isinstance(item, dict):
            raise ValueError("Stored task graph node is invalid")
        if run_kind == "app_read_workflow":
            if (set(item) != {"id", "tool", "arguments", "depends_on"}
                    or not isinstance(item.get("tool"), str)
                    or item.get("tool") not in READ_TOOL_LABELS
                    or item.get("arguments") != {}):
                raise ValueError("Stored app-read workflow metadata is invalid")
            step_id = item["id"]
            dependencies = item["depends_on"]
            kind = "read"
        elif run_kind == "mixed_workflow":
            if set(item) != {"key", "kind", "tool", "dependencies"}:
                raise ValueError("Stored mixed-workflow metadata is invalid")
            step_id = item["key"]
            dependencies = item["dependencies"]
            kind = item["kind"]
            if (not isinstance(kind, str) or not isinstance(item.get("tool"), str)
                    or (kind == "read" and item.get("tool") not in READ_TOOLS)
                    or (kind == "file_write" and item.get("tool") not in WRITE_TOOLS)):
                raise ValueError("Stored mixed-workflow tool is not allowlisted")
        else:
            if set(item) != {"key", "tool", "dependencies"}:
                raise ValueError("Stored graph metadata is invalid")
            step_id = item["key"]
            dependencies = item["dependencies"]
            kind = None
            allowed_tools = READ_TOOLS.values() if run_kind == "read_graph" else WRITE_TOOLS
            if item.get("tool") not in allowed_tools:
                raise ValueError("Stored graph tool is not allowlisted")
        tool = item.get("tool")
        if run_kind == "mixed_workflow" and kind == "read" and isinstance(tool, str):
            # The encrypted graph stores the stable read alias; the existing
            # SQLite ledger stores the concrete allowlisted tool name.
            tool = READ_TOOLS[tool]
        if (not isinstance(step_id, str) or not isinstance(tool, str)
                or tool != receipt.get("tool") or not isinstance(dependencies, list)
                or not all(isinstance(dep, str) for dep in dependencies)):
            raise ValueError("Stored task graph metadata differs from its receipt ledger")
        if kind is not None and (not isinstance(kind, str) or kind not in {"read", "file_write"}):
            raise ValueError("Stored task graph action kind is unsupported")
        metadata.append({
            "step_id": step_id, "tool": tool,
            "dependencies": tuple(dependencies), "kind": kind,
        })
    return metadata


def task_contract_from_desktop_run(
    goal: GoalContract,
    run: dict,
    *,
    task_id: str | None = None,
) -> TaskContract:
    """Adapt an existing desktop run/receipt snapshot for review and safe planning.

    The returned contract contains no raw tool arguments, paths or result text. It
    never resumes a run; any continuation must use the existing recovery path and
    obtain fresh owner approval.
    """
    if (not isinstance(run, dict) or type(run.get("id")) is not int or run["id"] < 1
            or not isinstance(run.get("kind"), str)):
        raise ValueError("Invalid desktop run snapshot")
    raw_run_state = run.get("state")
    state = _RUN_STATES.get(raw_run_state) if isinstance(raw_run_state, str) else None
    if state is None:
        raise ValueError("Unsupported desktop run state")
    stored_steps = run.get("steps")
    if not isinstance(stored_steps, list) or not 1 <= len(stored_steps) <= _MAX_STEPS:
        raise ValueError("Desktop run snapshot needs 1 to 8 step receipts")
    if any(not isinstance(item, dict) or type(item.get("step")) is not int
           or not isinstance(item.get("tool"), str) or not isinstance(item.get("state"), str)
           for item in stored_steps):
        raise ValueError("Invalid desktop step receipt")
    ordered_receipts = sorted(stored_steps, key=lambda item: item["step"])
    if [item.get("step") for item in ordered_receipts] != list(range(1, len(ordered_receipts) + 1)):
        raise ValueError("Desktop step receipt ordinals must be contiguous")
    metadata = _stored_step_metadata(run, ordered_receipts)
    steps: list[TaskStepContract] = []
    receipts: list[TaskReceipt] = []
    for item, meta in zip(ordered_receipts, metadata):
        tool = meta["tool"]
        kind = meta["kind"]
        if kind == "read" or (kind is None and tool in _READ_ONLY_TOOLS):
            action_kind = ActionKind.READ
        elif kind == "file_write" or tool not in _READ_ONLY_TOOLS:
            action_kind = ActionKind.WRITE if kind == "file_write" or tool in {
                "create_folder", "copy_file", "move_file", "extract_zip"
            } else ActionKind.EXTERNAL
        else:
            action_kind = ActionKind.READ
        side_effect = action_kind in {ActionKind.WRITE, ActionKind.EXTERNAL}
        steps.append(TaskStepContract(
            step_id=meta["step_id"], tool=tool, action_kind=action_kind,
            dependencies=meta["dependencies"], approval_required=side_effect,
            verification_method=("observed_result" if not side_effect else "owner_reconciliation"),
            retry_policy=("idempotent_only" if not side_effect else "manual_reconcile"),
        ))
        raw_state = item.get("state")
        receipt_state = _RECEIPT_STATES.get(raw_state) if isinstance(raw_state, str) else None
        if receipt_state is None:
            raise ValueError("Unsupported desktop step receipt state")
        receipts.append(TaskReceipt(step_id=meta["step_id"], state=receipt_state))
    parent_id = run.get("source_run_id")
    if parent_id is not None and (type(parent_id) is not int or parent_id < 1):
        raise ValueError("Invalid desktop run lineage ID")
    contract = TaskContract(
        task_id=task_id if task_id is not None else f"desktop-{run['id']}",
        goal=goal,
        steps=tuple(steps),
        state=state,
        approval_state=ApprovalState.APPROVED,
        receipts=tuple(receipts),
        source_kind="desktop_run",
        source_id=run["id"],
        parent_source_id=parent_id,
    )
    return validate_task_contract(contract)


def branch_goal_sha256(arguments: dict, goal: GoalContract) -> str:
    """Bind explicit returned-step criteria and the goal to the reviewed plan.

    This is a digest, not approval. A future trusted preview must present and
    bind this value before dispatch; the existing plan-only preview cannot
    authorize goal completion by itself.
    """
    from dataclasses import asdict
    from .read_branch_plan import branch_plan_sha256, normalize_branch_plan

    steps = normalize_branch_plan(arguments)
    if not any("when" in step or "join" in step for step in steps):
        raise ValueError("Not a conditional read plan")
    contract = TaskContract(
        task_id=task_id_for_goal(goal), goal=goal,
        steps=tuple(TaskStepContract(
            step_id=step["id"], tool=step["tool"], action_kind=ActionKind.READ,
            dependencies=tuple(step["depends_on"]), approval_required=True,
            retry_policy="never",
        ) for step in steps),
        state=TaskState.AWAITING_APPROVAL, approval_state=ApprovalState.PENDING,
        source_kind="read_workflow",
    )
    validate_task_contract(contract)
    allowed = {f"step_{step['id']}_receipt_returned" for step in steps}
    if not set(goal.success_criteria) <= allowed:
        raise ValueError("Conditional criteria must name a returned step explicitly")
    data = json.dumps({"version": 1, "plan_sha256": branch_plan_sha256(arguments),
                       "goal": asdict(goal)}, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def branch_criterion_evidence(arguments: dict, goal: GoalContract, *, run_id: int,
                              approved_plan_sha256: str, approved_goal_sha256: str,
                              receipts: tuple) -> tuple[CriterionEvidence, ...]:
    """Validate terminal branch evidence, without marking a task/run done.

    The caller must obtain both approved digests and receipts from trusted,
    authenticated state. No raw result text is used. A rejected prerequisite
    must have a successful explicit recovery route; a blocked node always
    prevents success. Legacy generic skips are never accepted as branch proof.
    """
    from .read_branch_plan import normalize_branch_plan
    from .read_branch_receipt import validate_branch_receipts
    from .read_predicate import predicate_requires_rejection

    if (type(approved_goal_sha256) is not str
            or branch_goal_sha256(arguments, goal) != approved_goal_sha256):
        raise ValueError("Approved conditional goal digest mismatch")
    if validate_branch_receipts(arguments, run_id=run_id, approved_sha256=approved_plan_sha256,
                                receipts=receipts) != "complete":
        raise ValueError("Conditional receipt chain is not terminal")
    steps = normalize_branch_plan(arguments)
    terminal = {receipt.step_id: receipt for receipt in receipts}
    if any(receipt.state == "blocked_dependency" for receipt in terminal.values()):
        raise ValueError("Blocked dependency prevents goal success")
    ancestors = {}
    handled = set()
    for step in steps:
        key, deps = step["id"], step["depends_on"]
        ancestors[key] = frozenset(deps).union(*(ancestors[dep] for dep in deps))
        if "when" in step and terminal[key].state == "returned":
            for dep in deps:
                if terminal[dep].state == "rejected" and predicate_requires_rejection(
                    step["when"], ancestors=ancestors[key], step_id=dep
                ):
                    handled.add(dep)
    if any(receipt.state == "rejected" and key not in handled for key, receipt in terminal.items()):
        raise ValueError("Rejected step has no successful explicit recovery")
    sources = {f"step_{key}_receipt_returned": receipt for key, receipt in terminal.items()}
    evidence = []
    for criterion in goal.success_criteria:
        receipt = sources[criterion]
        if receipt.state != "returned":
            raise ValueError("Success criterion lacks a returned branch receipt")
        evidence.append(CriterionEvidence(criterion, receipt.step_id, receipt.sha256))
    return tuple(evidence)
