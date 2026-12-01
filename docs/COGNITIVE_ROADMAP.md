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
| 3 — Planning and recovery | PARTIAL | Read-only and bounded file-write DAGs now support durable checkpoints. File-write plans can resume from encrypted arguments after restart, verify completed file/tree outputs, require manual reconciliation for uncertain writes and obtain fresh approval before running only the remaining steps. General hierarchical action planning and typed output-to-input dataflow remain open. |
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
