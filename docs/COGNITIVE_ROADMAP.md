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

## Status snapshot — 2026-12-01

| Phase | Status | Evidence / remaining boundary |
| --- | --- | --- |
| 0 — Inventory and durable records | SUBSTANTIALLY COMPLETE | Roadmap, task graph, acceptance matrix, progress log and preliminary security audit exist. |
| 1 — Decisions and evidence | PARTIAL | Allowlisted tool contracts, bounded context and task receipts exist; broader provider compatibility and cross-platform evaluation remain. |
| 2 — Memory | PARTIAL | Consent-gated encrypted owner notes, provenance, correction/deletion, episodic task summaries and lexical BM25 retrieval exist. Semantic embeddings, whole-database encryption and broader cross-session controls remain. |
| 3 — Planning and recovery | PARTIAL | Read-only and bounded file-write DAGs support durable checkpoints and safe resume. The bounded file-write graph now supports typed directory outputs from folder creation/ZIP extraction and typed file outputs from copy/move as later parents, destinations, sources or ZIP inputs. Regression tests were added; latest test commit still needs fresh CI. General mixed read/write hierarchical planning remains open. |
| 4 — Cross-device state | PARTIAL | Android companion builds in CI and mirrors task state; real multi-network/device acceptance remains. |
| 5 — Voice and vision | PARTIAL | Dictation, voice output and local OCR paths exist; live device quality, latency and interruption tests remain. |
| 6 — Reusable procedures | PARTIAL | Versioned owner-reviewed read plans and execution evidence exist; general procedures are not enabled. |
| 7 — Security and performance | IN PROGRESS | Windows CI passed 980 tests (2 skipped) and Android unit tests/lint/build passed on 2026-11-30; independent review, penetration tests and performance measurements remain. |
| 8 — Release candidate | PARTIAL | Windows Setup, Android Debug and Android Unsigned Release artifacts were created by CI on 2026-11-30; Authenticode/Android release signing, migration and rollback validation remain. |

A phase is not complete merely because a code path or mocked test exists. Physical-device, independent security and signed-release requirements remain explicit blockers.

| 3 — Planning and recovery | PARTIAL | Read-only workflows and bounded file-write DAGs support durable checkpoints. Encrypted write-plan recovery verifies completed outputs, requires manual reconciliation for uncertain writes and fresh approval for remaining steps. General hierarchical action planning and typed output-to-input dataflow remain open. |

## Latest verified checkpoint — `13cca7ec` — 2026-11-30

The mixed-action negation guard is corrected and covered by regression tests. Windows push CI passed 980 tests (2 skipped) and produced the v6.0.0 Setup artifact; Android push CI passed tests, lint, Debug and unsigned Release builds and produced both artifacts. These results verify CI builds only. Physical Windows/Android acceptance, independent security review, whole-database encryption, general write-plan recovery and production signing remain open.

## Latest verified security checkpoint — `b4ed2f7d` — 2026-11-30

Browser Bridge bearer authentication is implemented and covered by Windows and Android CI. Windows passed 982 tests (4 skipped) and produced the v6.0.0 Setup artifact; Android unit tests, lint, Debug and unsigned Release builds passed. The old static bridge marker is removed. The remaining boundary is physical browser/device acceptance and resistance to malware running as the same OS user. General write-plan recovery, semantic embeddings, whole-database encryption, independent security review and production signing remain open.


## Latest verified CI checkpoint — `e65200f2` — 2026-11-30

The Android runtime SDK download now uses Google's Maven Central mirror. The Android PR run passed unit tests, lint and Debug packaging. Windows PR CI passed 983 tests with 3 skipped and produced the v6.0.0 Setup artifact. The Android artifact from this PR run is Debug only; no claim is made that this run built an unsigned Release APK. Windows Setup remains unsigned. Physical-device/browser acceptance, general write planning and recovery, semantic embeddings, whole-database encryption and independent security review remain open.


## Latest verified CI checkpoint — d5821d2 — 2026-12-01

The first encrypted file-action recovery implementation passed 1,029 Windows tests, 2 skipped. The Windows job also passed source startup, cloud-only payload verification, PyInstaller packaging, packaged EXE startup, Inno Setup, SHA-256 generation and artifact upload. Android unit tests, lint and Debug assembly passed. Windows Setup remains unsigned; the Android PR run produced Debug only. Physical Windows/Android acceptance, production signing, general hierarchical planning, typed output-to-input dataflow, semantic embeddings, whole-database encryption and independent security review remain open.


## Latest verified checkpoint — 79a8cba — 2026-12-01

The service-level resume path and encrypted-payload cleanup passed the full Windows suite: 1,030 passed, 2 skipped in 147.82 seconds. Windows PyInstaller packaging, packaged EXE startup, Inno Setup, SHA-256 and Setup artifact upload passed. Android unit tests, lint and Debug assembly passed. The only remaining gates in this area are physical Windows/Android acceptance, signing and independent security review. The next engineering milestone is typed output-to-input dataflow for bounded action graphs; general hierarchical planning remains open.


## Typed output-to-input dataflow — 2026-12-01 — CI pending

The bounded file-mutation DAG now supports directory outputs from create_folder and extract_zip as later directory parents/destinations, and file outputs from copy_file and move_file as later file sources/ZIP inputs. References are type-checked and must be declared dependencies. Preview resolves the actual source and destination paths before approval. Resume verifies completed output identity/content before converting completed references to literal paths for remaining steps. Regression coverage includes ZIP-directory chaining, copy-to-copy chaining, copied-ZIP extraction, wrong-type rejection and safe resume. Latest test commit: `4779302`; CI remains the acceptance gate. This is still a bounded file-action graph, not yet a general mixed read/write workflow engine.


A further recovery regression verifies that a completed copy output is integrity-checked and resolved into the remaining copy step after restart; the dependent write runs without replaying the first copy. Test commit `997d965`. CI is still pending for the latest branch head.


## Status update — 2026-12-01

The typed file-action graph is being verified across Windows and Android CI. The latest Windows pass uncovered two edge cases in successful output reporting and ZIP preview metadata; fixes were committed as `51ed380`. Phase 3 remains partial pending fresh CI and broader hierarchical read/write planning.


## Verified checkpoint — typed file-action dataflow — 2026-12-01 — `7650790`

| Area | Current status | Evidence / remaining work |
| --- | --- | --- |
| Typed file/directory output-to-input dataflow | VERIFIED in hosted CI | Windows suite passed 1,044 tests (2 skipped); positive chains, invalid type edges and safe resume are covered. |
| Windows candidate packaging | VERIFIED in hosted CI | PyInstaller, packaged startup self-test, Inno Setup, checksum and artifact upload passed. Installer is unsigned. |
| Android companion build | VERIFIED in hosted CI | Unit tests, lint and Debug assembly passed. This PR run did not build a signed Release APK. |
| General mixed read/write hierarchical workflow | OPEN | Current read-only and file-write planners remain separate. Need one shared typed contract and durable ledger while preserving approval and uncertain-write safety. |
| Semantic memory | OPEN | Current encrypted owner notes use lexical BM25 ranking. A semantic layer needs an explicit embedding provider, data retention policy and relevance evaluation. |
| Whole-database encryption | OPEN | Current owner notes and file-plan recovery payloads are encrypted; the remaining SQLite records are not comprehensively encrypted. Requires migration, backup compatibility and rollback plan. |
| Physical-device and external-network acceptance | BLOCKED | Requires actual Windows host, Android phone, supported browsers and test network. |
| Production signing / independent security review | BLOCKED | Requires authorized signing credentials and an independent reviewer. |

Do not infer Phase completion from code or hosted CI alone. Record physical observations and production signing separately.


## Shared workflow contract foundation — 2026-12-01 — pending test execution

`src/yaa_lite/agent/workflow_graph.py` now defines a strict common representation for bounded read and file-write steps. It validates dependency order, blocks arbitrary read-result-to-write interpolation, and reuses the current file-action argument and typed-output checks. This is a validation foundation only: execution, encrypted persistence, cancellation, approval and resume are still handled by the separate existing workflows. The shared executor and ledger are not complete. Regression tests are in `tests/test_workflow_graph.py`; fresh CI could not yet be associated with the latest connector-created commits, so this work remains **IMPLEMENTED / CI PENDING**, not verified.


## Android Release CI follow-up — 2026-12-01

The prior green Android PR run proves Debug only, not Release. The workflow now detects the PR source branch and builds/uploads an unsigned Release APK for review (commit `d773533`). Treat Release as pending until fresh CI verifies the task and artifact.


## Latest verification — mixed-workflow validation hardening — 2026-12-01 — `418c201`

The shared mixed-workflow contract's malformed typed-reference handling is now regression-covered and verified in hosted CI.

| Area | Current status | Evidence / remaining boundary |
| --- | --- | --- |
| Mixed-workflow graph validation | VERIFIED in hosted CI | Arrays/objects used as typed output references fail closed with `ValueError`; Windows suite passed 1,058 tests (3 skipped). |
| Windows candidate packaging | VERIFIED in hosted CI | Source startup, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed. Setup remains unsigned. |
| Android Debug and unsigned Release | VERIFIED in hosted CI | Unit tests, lint, Debug assembly and unsigned Release assembly passed; both APK artifacts uploaded. |
| Shared mixed-workflow execution and durable ledger | OPEN | Current mixed graph is validation-only. Unified execution, encrypted persistence, per-step evidence, cancellation and safe recovery still need implementation and tests. |
| Semantic memory and whole-database encryption | OPEN | Lexical retrieval remains current; embedding policy, deletion contract, database migration and rollback are still required. |
| Physical-device and external-network acceptance | BLOCKED | Requires actual Windows host, Android phone, supported browsers and test network. |
| Production signing / independent security review | BLOCKED | Requires authorized signing credentials and an independent reviewer. |

Windows run [46623826764](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826764) completed with 1,058 passed and 3 skipped. Android run [46623826759](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759) passed unit tests, lint, Debug and unsigned Release assembly. The cleanup jobs retained one Windows and one Android run. These are hosted CI results only; no physical-device or production-signing claim is made.


## Latest verification — mixed-workflow persistence codecs — 2026-12-01 — `3a60eb9`

The shared mixed-workflow foundation now has CI-verified metadata and encrypted-resume-payload codecs. Public graph metadata excludes exact paths and arguments. The versioned resume payload validates node definitions and operation-specific output evidence before it can be encrypted by the storage layer.

| Area | Current status | Evidence / remaining boundary |
| --- | --- | --- |
| Mixed graph validation | VERIFIED in hosted CI | Dependency order, typed references, read-result isolation and malformed input rejection are covered. |
| Mixed workflow metadata and resume codecs | VERIFIED in hosted CI | Metadata redaction, payload round-trip, tamper rejection and operation-specific evidence checks are covered. |
| Windows candidate packaging | VERIFIED in hosted CI | 1,067 passed, 3 skipped; packaged EXE, Inno Setup, checksum and artifact upload passed. Setup remains unsigned. |
| Android Debug and unsigned Release | VERIFIED in hosted CI | Unit tests, lint, Debug and unsigned Release assembly passed; both artifacts uploaded. |
| SQLite mixed-run ledger and execution | OPEN | Codecs are not yet wired to `desktop_runs`, `desktop_run_steps` or `desktop_run_payloads`. No mixed workflow is executable yet. |
| Safe mixed cancellation/recovery | OPEN | Requires per-step checkpoints, encrypted arguments/evidence, uncertain-write reconciliation and fresh approval for remaining work. |
| Semantic memory and whole-database encryption | OPEN | Embedding policy, deletion contract, database migration and rollback remain required. |
| Physical-device, external-network and browser acceptance | BLOCKED | Requires owner hardware and a test network. |
| Production signing / independent security review | BLOCKED | Requires authorized signing credentials and an independent reviewer. |

Windows run [46625413579](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413579) passed 1,067 tests with 3 skipped. Android run [46625413664](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664) passed unit tests, lint, Debug and unsigned Release assembly. These are hosted CI results only.


## Latest verification — mixed-workflow SQLite ledger foundation — 2026-12-01 — `8101933`

The mixed workflow now has a dedicated SQLite ledger and optional encrypted payload persistence. The ledger stores redacted node metadata and normalized read-only tool names; exact write arguments and output evidence are encrypted under a separate AAD namespace. Retrieval checks session privacy, memory consent, unlock state and metadata/payload consistency.

| Area | Current status | Evidence / remaining boundary |
| --- | --- | --- |
| Mixed graph validation and codecs | VERIFIED in hosted CI | Metadata redaction, payload round-trip, malformed-input rejection and operation-specific evidence validation are covered. |
| Mixed-workflow SQLite ledger | VERIFIED in hosted CI | Run creation, ordered step ledger, redacted metadata, private-session guard and unresolved-write blocking are covered. |
| Encrypted mixed payload persistence | VERIFIED in hosted CI | Separate AAD, encrypted reopen/retrieval, evidence checkpointing and memory-disable deletion are covered. |
| Windows candidate packaging | VERIFIED in hosted CI | 1,070 passed, 3 skipped; packaged EXE, Inno Setup, checksum and artifact upload passed. Setup remains unsigned. |
| Android Debug and unsigned Release | VERIFIED in hosted CI | Unit tests, lint, Debug and unsigned Release assembly passed; both artifacts uploaded. |
| Unified mixed executor and service approval path | OPEN | No mixed planner/preview/approval/dispatch path is connected yet. |
| Mixed cancellation, reconciliation and resume | OPEN | Requires deterministic remaining-graph calculation, uncertain-write handling and fresh approval for unfinished writes. |
| Semantic memory and whole-database encryption | OPEN | Embedding policy, deletion contract, database migration and rollback remain required. |
| Physical-device/browser acceptance and production signing | BLOCKED | Requires owner hardware, test network and authorized signing credentials. |

Windows [46626909996](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626909996) passed 1,070 tests with 3 skipped. Android [46626910012](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012) passed unit tests, lint, Debug and unsigned Release assembly. Hosted CI does not establish physical-device or production-signing acceptance.


## Latest verified checkpoint — mixed-workflow ledger and CI path filtering — 2026-12-01 — `60b3203`

The mixed-run ledger and encrypted payload persistence passed the latest hosted CI. Both platform workflows now ignore documentation-only changes, while source and workflow changes continue to trigger Windows and Android builds.

| Area | Current status | Evidence / remaining boundary |
| --- | --- | --- |
| Mixed graph validation, metadata and payload codecs | VERIFIED in hosted CI | Metadata redaction, payload round-trip, tamper rejection and operation-specific evidence checks are covered. |
| Mixed-workflow SQLite ledger | VERIFIED in hosted CI | Ordered steps, read-tool normalization, private-session guard and unresolved-write blocking are covered. |
| Encrypted payload lifecycle | VERIFIED in hosted CI | Separate AAD, encrypted reopen/retrieval, evidence checkpointing and memory-disable deletion are covered. |
| Windows candidate packaging | VERIFIED in hosted CI | 1,071 passed, 2 skipped; packaged EXE, Inno Setup, checksum and artifact upload passed. Setup remains unsigned. |
| Android Debug and unsigned Release | VERIFIED in hosted CI | Unit tests, lint, Debug and unsigned Release assembly passed; both artifacts uploaded. |
| Documentation-only CI filtering | IMPLEMENTED | Both workflows ignore docs/Markdown-only changes; source and workflow changes still trigger CI. |
| Unified mixed executor and service approval path | OPEN | No mixed planner/preview/approval/dispatch path is connected yet. |
| Mixed cancellation, reconciliation and resume | OPEN | Requires deterministic remaining-graph calculation, uncertain-write handling and fresh approval for unfinished writes. |
| Physical-device/browser acceptance and production signing | BLOCKED | Requires owner hardware, test network and authorized signing credentials. |

Windows [46628060612](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060612) passed 1,071 tests with 2 skipped. Android [46628060548](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548) passed unit tests, lint, Debug and unsigned Release assembly. These are hosted CI results only.


## CI path-filter behavior — 2026-12-01

The latest documentation-only commit still triggered Windows and Android CI because this pull request's aggregate diff contains source and workflow changes. GitHub evaluates PR path filters against the full PR diff, not just the latest commit. The configured ignore rules are still useful for PRs/pushes whose entire changed-file set is documentation/Markdown. Latest verification remains green: Windows 1,071 passed / 2 skipped and Android Debug plus unsigned Release passed.


## Latest verified checkpoint — mixed recovery graph — 2026-12-01 — `02d2270`

The mixed graph can now calculate a safe continuation from a step ledger. It skips returned steps only when dependencies are returned, verifies completed file outputs, resolves completed typed file references into literal paths, retries unfinished reads, and blocks pending/unknown writes pending owner reconciliation.

| Area | Current status | Evidence / remaining boundary |
| --- | --- | --- |
| Mixed graph validation and persistence codecs | VERIFIED in hosted CI | Redacted metadata, versioned payload round-trip, tamper rejection and typed evidence checks. |
| Mixed-workflow SQLite ledger | VERIFIED in hosted CI | Run/step persistence, encrypted payload retrieval, privacy and memory lifecycle checks. |
| Deterministic remaining-graph calculation | VERIFIED in hosted CI | Completed-step skipping, typed output resolution, safe read retry, dependency checks and uncertain-write refusal. |
| Windows candidate packaging | VERIFIED in hosted CI | 1,076 passed, 3 skipped; packaged EXE, Inno Setup, checksum and artifact upload passed. Setup remains unsigned. |
| Android Debug and unsigned Release | VERIFIED in hosted CI | Unit tests, lint, Debug and unsigned Release assembly passed; both artifacts uploaded. |
| Service-level mixed preview/approval/dispatch | OPEN | Planner, owner preview and explicit approval are not connected to the mixed ledger. |
| Unified one-step executor, cancellation and reconciliation | OPEN | Must dispatch one step at a time, checkpoint writes and preserve unknown-write safety. |
| Mixed continuation/resume command | OPEN | Requires source-run linkage, exact remaining-plan approval and no replay of completed writes. |
| Physical-device/browser acceptance and production signing | BLOCKED | Requires owner hardware, test network and authorized signing credentials. |

Windows [46630317076](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46630317076) passed 1,076 tests with 3 skipped. Android [46630317185](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46630317185) passed unit tests, lint, Debug and unsigned Release assembly. These are hosted CI results only.
