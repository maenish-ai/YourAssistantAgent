# Cognitive roadmap

| Phase | Deliverable |
| --- | --- |
| 0 | Inventory current code and build contracts, baseline tests, establish durable project records |
| 1 | Structured decisions and evidence, bounded context, provider interface preserving Groq |
| 2 | Persistent episodic, semantic and procedural memory with consent, provenance, retrieval, deletion and correction |
| 3 | Durable task definitions, dependencies, approvals, checkpoints and recovery rules |
| 4 | Cross-device task state, capability discovery and compatibility tests |
| 5 | Visible, controllable voice and image perception with measurable quality and physical validation |
| 6 | Owner-reviewed reusable procedures with versioning and evidence |
| 7 | Security evaluation, recurrence regression and performance measurements |
| 8 | Unsigned or test-signed release candidates, migrations, reports and remaining limitations |

See the [parallel task graph](PARALLEL_TASK_GRAPH.md) for current ownership and dependencies, and the [acceptance matrix](ACCEPTANCE_MATRIX.md) for verified evidence and physical-device gaps.

## Status snapshot — 2026-11-30

| Phase | Status | Evidence / remaining boundary |
| --- | --- | --- |
| 0 — Inventory and durable records | SUBSTANTIALLY COMPLETE | Roadmap, task graph, acceptance matrix, progress log and preliminary security audit exist. |
| 1 — Decisions and evidence | PARTIAL | Allowlisted tool contracts, bounded context and task receipts exist; broader provider compatibility and cross-platform evaluation remain. |
| 2 — Memory | PARTIAL | Consent-gated encrypted owner notes, provenance, correction/deletion, episodic task summaries and lexical BM25 retrieval exist. Semantic embeddings, whole-database encryption and broader cross-session controls remain. |
| 3 — Planning and recovery | PARTIAL | Windows read graphs and reviewed app read-only workflows exist. General write-action planning and safe write recovery remain; read-only application workflows now support bounded dependency DAGs and durable per-step checkpoints; persisted plans are restricted to no-argument tools to avoid storing free-text queries. app read-only workflows now persist per-step checkpoints and require renewed owner approval to resume after interruption. |
| 4 — Cross-device state | PARTIAL | Android companion builds in CI and mirrors task state; real multi-network/device acceptance remains. |
| 5 — Voice and vision | PARTIAL | Dictation, voice output and local OCR paths exist; live device quality, latency and interruption tests remain. |
| 6 — Reusable procedures | PARTIAL | Versioned owner-reviewed read plans and execution evidence exist; general procedures are not enabled. |
| 7 — Security and performance | IN PROGRESS | Current Windows CI passed 948 tests (3 skipped) and Android CI passed; independent review, penetration tests and performance measurements remain. |
| 8 — Release candidate | PARTIAL | Unsigned Windows Setup and Android Debug artifacts were created by CI; signed release, migration and rollback validation remain. |

A phase is not complete merely because a code path or mocked test exists. Physical-device, independent security and signed-release requirements remain explicit blockers.

| 3 — Planning and recovery | PARTIAL | Read-only workflows support bounded DAGs, durable checkpoints, interruption recovery and fresh-approval retry of failed identical plans. General write-action planning and safe write reconciliation remain open. |
