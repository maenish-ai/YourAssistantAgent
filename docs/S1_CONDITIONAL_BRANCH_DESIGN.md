# S1 conditional-branch design

**Status:** design checkpoint only; not an implementation or acceptance claim.  
**Scope:** extend the existing approved workflow DAG and receipt ledger. Do not add a second planner, executor, persistence store, or approval path.

## 1. Current baseline

The current read-workflow validator expands fixed-count reads (1–3 repetitions, at most five expanded reads) into serial DAG nodes before preview and approval. Execution is topological, checkpoints `pending` before dispatch and `returned`/`rejected` after dispatch, and stops if a checkpoint is not durably acknowledged. A failed prerequisite causes dependent work to be recorded as skipped. The typed task contract currently has a single `SKIPPED` receipt state and requires every step to have a terminal receipt when a task is completed.

The next increment must distinguish an intentional false branch from work that could not run because a prerequisite failed. It must preserve the existing ledger, approval UI, recovery rules and normalized persisted graph.

## 2. Closed condition language

Conditions are data, never executable expressions. Reject unknown keys, operators, fields, values and references. Never use `eval`, Python expressions, arbitrary JSONPath, model-generated code, shell commands, or natural-language result parsing.

Initial version supports only these predicates:

- `step_outcome`: compare one earlier step's terminal outcome with exactly one of `returned` or `rejected`.
- `all`: a non-empty bounded list of predicates (logical AND).
- `any`: a non-empty bounded list of predicates (logical OR).
- `not`: exactly one predicate.

Limits: at most 8 workflow nodes, condition depth at most 3, at most 8 predicate leaves, and references only to declared ancestor steps. Reject forward references, cycles, duplicate/ambiguous step IDs and predicates that can never be evaluated. Do not inspect arbitrary tool-result text or expose private result content to the condition evaluator.

Example (illustrative schema, not current accepted input):

```json
{
  "when": {
    "step_outcome": {
      "step_id": "check",
      "equals": "returned"
    }
  }
}
```

A separate branch can use `equals: "rejected"`. Exactly one of the mutually exclusive branches should become runnable for a valid, terminal predecessor outcome. If the predecessor is missing, pending, unknown or unverified, neither branch may execute.

## 3. Dependency and terminal-outcome semantics

Keep the existing `depends_on` meaning as a prerequisite barrier:

- A dependent waits until every dependency has a durable terminal receipt.
- `returned` satisfies the success prerequisite.
- `skipped_condition` is a benign terminal outcome: it records that the approved predicate was false and can be crossed by a branch-join barrier.
- `rejected` does not satisfy a success prerequisite. It may be inspected only by a pre-approved `step_outcome == rejected` branch.
- `blocked_dependency` records that the step was not dispatched because a required success prerequisite failed or was itself blocked.
- `pending` and `unknown` are never terminal and never authorize a dependent or a branch.

A step with no `when` retains current behavior: all dependencies must be `returned`. A conditional step first waits for all referenced/dependency receipts to become terminal, then evaluates its closed predicate. False means `skipped_condition`; true means normal dispatch, subject to all existing approval and checkpoint gates. A failed success dependency blocks the step unless the step's explicit predicate is the approved route for that dependency's `rejected` outcome.

A join may depend on both mutually exclusive branch nodes: it waits for both terminal receipts, accepts one `returned` plus one `skipped_condition`, and rejects any `rejected`/`blocked_dependency` prerequisite. This avoids treating an intentional branch skip as an execution failure while still preventing failed work from being silently bypassed.

## 4. Receipt and recovery requirements

Use explicit typed outcomes for intentional condition skip and dependency block; do not overload one generic `SKIPPED` value. If persisted receipt schemas are extended, retain backward-compatible decoding for historical `SKIPPED` rows and map them conservatively to the legacy meaning. Never reinterpret an old skip as a verified condition evaluation.

Each terminal receipt must bind the approved plan digest, step ID, evaluated predicate digest (when present), referenced receipt identities/outcomes, and outcome. Persist no raw tool result or condition-evaluation input beyond the minimal typed outcome and digests. The condition evaluator must be deterministic and side-effect free.

On resume, recompute the condition only from durable receipts whose identities and plan digest match the approved run. If evidence is missing, inconsistent, stale, or has a pending/unknown side effect, mark the run unverified and require existing owner-controlled reconciliation and fresh approval. Never replay an uncertain write. This first increment remains read-only; writes and external actions inside conditional branches are out of scope.

## 5. Completion and goal evidence

A completed task needs a terminal receipt for every node, including both `skipped_condition` and `blocked_dependency`; however, a task with a blocked node is not successful. Intentional false-branch skips are allowed only when the predicate and its referenced receipts validate against the approved plan digest.

Goal success must not be inferred from task state alone. Each success criterion must have digest-bound evidence from a `returned` receipt. Criteria for a branch-specific result must explicitly name the successful branch/outcome; a condition skip is control-flow evidence, not evidence that the requested result was achieved. An intentionally unselected alternative branch must not make a goal fail when the selected branch satisfies the goal's criteria.

## 6. Required adversarial regression matrix

1. Accept only the documented predicate shapes; reject extra keys, unknown operators, wrong types, empty `all`/`any`, excessive depth/leaves and malformed IDs.
2. Reject forward references, non-ancestor references, duplicate IDs, cycles and ambiguous branch definitions.
3. For predecessor `returned`, run only the returned branch; record the other as `skipped_condition`.
4. For predecessor `rejected`, run only the rejected branch when explicitly approved; do not run the success branch.
5. For predecessor `pending`, `unknown`, missing or digest-mismatched receipt, run neither branch and mark the task unverified/blocked.
6. Verify joins accept `returned + skipped_condition`, but not `returned + rejected`, `blocked_dependency`, `pending` or `unknown`.
7. Verify a plain dependent retains the existing all-success dependency behavior.
8. Verify false predicates dispatch no tool and still receive a durable terminal receipt.
9. Simulate interruption before predicate checkpoint, after predicate checkpoint, before dispatch and after tool return but before result checkpoint; resume must not duplicate a read or reinterpret a missing receipt.
10. Mutate the plan, predicate, source receipt, run identity or receipt digest after approval; all mismatches fail closed.
11. Verify legacy persisted `SKIPPED` records remain readable but are not upgraded into condition proof.
12. Verify completion and criterion evidence distinguish control-flow skips from successful outcomes.
13. Verify read-only allowlists remain enforced and writes/external tools are rejected by this increment.

## 7. Implementation sequence

1. Add typed predicate and outcome models with strict validators and canonical digest functions.
2. Extend the existing read-workflow schema/normalizer; compile branch definitions into the same bounded DAG representation before preview and owner approval.
3. Extend the existing SQLite receipt/checkpoint path with the new terminal outcomes and plan/predicate/source-receipt digest binding.
4. Extend the existing executor's dependency decision only; do not introduce a new executor.
5. Adapt the typed task contract and goal-evidence checks to distinguish control flow from success.
6. Add the regression matrix above, run focused tests, then the bounded cross-workstream regression set and exact-head Windows/security + Android CI.
7. Update the handoff with exact source SHA and evidence. Keep S1 open until every required case passes; keep T1 live discovery, F3 execution and all dependency installation disabled.

## 8. Non-goals and safety boundary

No arbitrary loops, model-written predicates, result-text matching, branching writes, external actions, auto-approval, autonomous retries, new database, provider, cloud service or paid infrastructure. No generated code or dependency installation. This design does not claim that the current implementation already supports these semantics.
