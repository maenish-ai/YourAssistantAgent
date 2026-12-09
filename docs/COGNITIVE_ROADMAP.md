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

## Status snapshot — 2026-12-03 (supersedes earlier snapshots below)

| Phase | Status | Evidence / remaining boundary |
| --- | --- | --- |
| 0 — Inventory and durable records | SUBSTANTIALLY COMPLETE | Roadmap, task graph, acceptance matrix, progress log and preliminary security audit exist. |
| 1 — Decisions and evidence | PARTIAL | Allowlisted tool contracts, bounded context and task receipts exist. Recursive provider schema validation and explicit completed tool-call dispatch passed exact-head Windows/Android CI at `ec91bbd`; broader provider compatibility and real cross-platform model evaluation remain. |
| 2 — Memory | PARTIAL | Consent-gated owner notes enter bounded context only from the current source chat. An explicitly configured loopback embedding model is tried first, then local bilingual/Jordanian-Arabic lexical ranking; no cloud embedding fallback or cross-chat note loading is used. The synthetic lexical acceptance probe passes 12/12 (10 top-1 positives, 2 correct abstentions). Arabic prefix expansion is capped at three removals and note text at 8,000 characters. Shared canonical consent validation, source-session filtering, encrypted primary/auxiliary storage and migration/backup/restore regressions exist. Trusted real embedding-model relevance and broader cross-session controls remain. |
| 3 — Planning and recovery | PARTIAL | A bounded mixed read/write DAG executor supports typed outputs, encrypted checkpoints, fresh approval and safe resume. Hierarchical groups now flatten into the same DAG with inherited group barriers and up to two group levels; general loops, broader tool coverage and target-platform recovery acceptance remain open. |
| 4 — Cross-device state | PARTIAL | Android companion protocol, token-scoped encrypted desktop-text receipts and encrypted relay replay stores are implemented. Real multi-network/device acceptance remains. |
| 5 — Voice and vision | PARTIAL | Dictation, voice output and local OCR paths exist; live device quality, latency and interruption tests remain. |
| 6 — Reusable procedures | PARTIAL | Versioned owner-reviewed sequential and dependency-graph procedures support five fixed read-only observations (windows, apps, active UI, browser tabs and file metadata), exact run evidence and fresh approval. Parameterized and write procedures remain disabled. |
| 7 — Security and performance | IN PROGRESS | Primary and auxiliary SQLite files are encrypted at rest with authenticated snapshots, atomic publication, process locks, migration/restore regressions and an external master-key-authenticated marker that rejects database-only plaintext downgrade and missing-file recreation. A bounded 500-commit benchmark measured 1.75 ms per commit on this Linux container. Independent review, target-platform security tests, OS pagefile/crash-dump threat assessment and broader performance measurements remain. |
| 8 — Release candidate | PARTIAL / EXACT HEAD `ec91bbd` VERIFIED IN HOSTED CI | Windows run `47041999874` passed 1,211 tests (2 skipped), the lexical probe (12/12), source startup, UI/extension checks, cloud-only payload verification, PyInstaller, packaged EXE startup, Inno Setup, SHA-256 sidecar and artifact upload. Android run `47041999847` passed unit tests, lint, Debug and unsigned Release builds, with both APK artifacts uploaded. Artifacts remain unsigned; physical Windows/Android acceptance, trusted local-model relevance, external relay verification and independent security review remain. |

A phase is not complete merely because a code path or mocked test exists. Physical-device, independent security and signed-release requirements remain explicit blockers.

## Current branch verification status — 2026-12-02 — `5874955`

The current branch includes provider-boundary corrections, the three Windows fixture fixes, cancellation-aware staging and output hashing in mixed and legacy file workflows, shared fail-closed memory consent, and same-chat owner-note retrieval. The text-first context tries the explicitly configured local semantic ranker, falls back to local lexical ranking, restricts retrieval to the active source session, and serializes notes as bounded JSON reference data. Regression coverage asserts the JSON framing and same-chat boundary. Android run `46910857385` passed on parent `a3a88c0`; Windows run `46910857321` on that parent reported three provider-mock fixture failures, corrected in later commits. No hosted run has verified current head `5874955`. Exact-head CI, Windows packaging and release acceptance remain pending.

## Latest hosted CI checkpoint — 2026-12-02 — `3bdc490`

At that historical checkpoint, four PR checks were green. Windows run [46850477565](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477565) passed the Python test step, startup and extension checks, cloud-only payload verification, PyInstaller and packaged-EXE startup, Inno Setup, SHA-256 and artifact upload. Android run [46850477555](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477555) passed unit tests, lint, Debug and unsigned Release builds, and uploaded both APK artifacts. The nested mixed-workflow dependency-barrier fix was included in that historical head.

Those checks were green for that revision only, not 100% product acceptance and not evidence for the current branch head. Windows Setup and Android APKs were unsigned. Physical Windows/Android/browser/network/audio acceptance, trusted embedding-model relevance, independent security review, and authorized production signing remain outstanding. The draft PR is intentionally not merged.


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


## Latest integrated mixed workflow — 2026-12-01 — head 1640262

Older status snapshots below that label mixed execution as OPEN are historical. The current branch has a connected mixed planner, preview, explicit approval, durable stepwise executor, cancellation, owner reconciliation and safe resume.

| Area | Status | Evidence / remaining boundary |
|---|---|---|
| Mixed graph validation and allowlists | VERIFIED | Bounded typed graph, dependency validation and restricted read/file-write tools. |
| Preview and explicit owner approval | VERIFIED | Service integration tests confirm no mutation before approval. |
| Stepwise mixed executor | VERIFIED in hosted CI | Per-step checkpoints and permission/privacy/cancellation checks. |
| Encrypted ledger and evidence | VERIFIED in hosted CI | Redacted plaintext metadata; encrypted exact plan and write evidence. |
| Cancellation and uncertain-write reconciliation | VERIFIED in hosted CI | No automatic replay; owner verifies target and reconciles. |
| Safe resume | VERIFIED in hosted CI | Revalidates outputs; previews remaining steps; fresh approval; skips completed writes. |
| Windows packaging | VERIFIED in hosted CI | 1,086 passed, 2 skipped; packaged EXE, installer and checksum passed. Setup unsigned. |
| Android builds | VERIFIED in hosted CI | Unit tests, lint, Debug and unsigned Release passed. |
| Semantic/embedding memory | OPEN | Provider, consent, provenance, deletion and retrieval-quality evaluation. |
| Whole-database encryption | OPEN | Migration, rollback, legacy handling and destructive-failure tests. |
| Physical-device/browser/network acceptance | BLOCKED | Owner devices, browser profiles and test networks required. |
| Production signing / independent security review | BLOCKED | Authorized credentials and independent reviewer required. |

Windows [46665712021](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665712021): 1,086 passed, 2 skipped. Android [46665711981](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981): unit tests, lint and both APK builds passed. Hosted CI is not physical acceptance.

## Local consolidated batch — 2026-12-01 (not uploaded)

- Phase 2: opt-in local embedding API and explicit semantic retrieval command implemented; real model and multilingual relevance evaluation still required. Protected chat/message/log fields extend storage confidentiality but do not constitute whole-database encryption.
- Phase 6: named, owner-reviewed read-only procedures now store the exact ordered steps, revision and verified evidence. Each execution still requires fresh approval; arbitrary actions and general parameterized procedures remain open.
- Phase 7: corrected every-launch unlock caching policy; field migration and rollback regression tests added. Independent review and physical-device acceptance remain mandatory.
- No publication, merge or production signing. See `LOCAL_COGNITIVE_BATCH_AR.md` and the latest local acceptance checkpoint.

## Local continuation — 2026-12-02 (not uploaded)

- Phase 2/7: scheduled rule text, URLs and reviewed target lists use authenticated field encryption and key-gated migration/search/due-rule retrieval. Timing, status, numeric policy and other database pages remain outside that protection; no whole-database claim.
- Phase 2: synthetic bilingual embedding evaluation script now reports top-one accuracy, abstention, latency and provider failures separately; an actual model is still required. The unconfigured local probe correctly reported provider errors, not a relevance score.
- Full target-device, independent review and signing acceptance remain open; no remote publication.


## Latest local engineering checkpoint — 2026-12-02 — not yet pushed

- Primary `assistant.sqlite3` is now an authenticated AES-GCM encrypted snapshot on disk; protected SQLite runs in memory. Successful outer transactions publish encrypted snapshots atomically. Legacy migration checks integrity and active WAL readers, uses a per-process lock, and fails closed on wrong keys, symlinks or storage errors. The app closes the shared store on full shutdown.
- Backup creation reads protected database snapshots in memory; restore preflights archive/database integrity and re-encrypts protected profiles. Restore updates an already-open protected store rather than leaving a stale in-memory copy. Legacy unprotected backups without security metadata remain plaintext for compatibility; protected snapshots are re-encrypted.
- Desktop-text receipt and relay replay databases now use domain-separated keys derived from their pairing/relay secrets, token/channel-scoped paths and legacy plaintext migration.
- Named owner-reviewed procedures now support sequential and dependency-graph read-only plans across windows, installed apps, active UI counts, browser-tab titles and file metadata. Each run requires fresh approval and exact graph/revision/ledger verification. Browser foreground behavior is disclosed; no write or arbitrary-argument tools are allowed. Active-task cancellation cannot be cleared by starting another saved procedure.
- Targeted validation groups: 48 DB/backup tests, 45 mobile/relay tests, 146 remote-service tests, 56 file-action graph tests and 97 read-graph/workflow/semantic tests passed (392 focused passes). In addition, the complete 1,151-test collection was executed in 10 isolated shards: **1,139 passed, 12 skipped, 0 failed**. `compileall`, launcher `--self-test` and browser-extension `node --check` passed.
- Linux benchmark: 500 protected message commits into a ~450 KB encrypted database completed in 0.877 s (1.75 ms/commit mean in this synthetic run; not a target-device performance guarantee).
- Remaining gates: real local embedding model and multilingual relevance score; broader hierarchical/parameterized/write procedures; physical Windows/Android/browser/network/audio acceptance; fresh Windows/Android hosted CI for this local batch; production signing; independent security review; OS pagefile/memory threat assessment.

## Local follow-up — encrypted-store concurrency — 2026-12-02

- The consolidated local candidate now fixes the registry/store lock-order inversion, holds a temporary reference during restore preflight and replacement, and fails closed while releasing locks if connection-context entry cannot inspect SQLite safely.
- The new concurrency regressions pass in Linux focused tests. The previously recorded 1,139/12 full-suite run predates these three added tests; no updated complete-suite total is claimed.
- Actual semantic retrieval remains unaccepted: the 12-case evaluator currently reports 0/12 provider errors because no trusted local multilingual embedding model is configured.
- Remaining external gates are unchanged: fresh hosted Windows/Android builds of this exact candidate, target-device/browser/network/audio acceptance, authorized signing, independent cryptographic review and OS memory/pagefile threat assessment.

## Consolidated candidate verification update — 2026-12-02

The complete 1,155-test Python suite now passes in one Linux process using the CI import mode: 1,143 passed, 12 skipped, 0 failed. This includes the encrypted SQLite lifecycle, lock ordering, backup restore concurrency, lock symlink rejection and delayed mobile-worker receipt cleanup follow-ups. Compileall, launcher self-test and browser JavaScript syntax checks also pass. The local candidate patch applies cleanly to base `622f8b6`. No hosted Windows/Android run has yet tested this candidate. Real local embedding model relevance remains 0/12 due no model service; physical acceptance, production signing and independent review remain blocked.


## Authenticated database downgrade guard — 2026-12-02 — local, hosted CI pending

The primary encrypted SQLite store now has an external master-key-authenticated format marker. A database-only plaintext replacement or loss of the protected database fails closed rather than migrating/recreating silently. Existing YAADB1 stores without a marker are reauthenticated and marked; first-time legacy plaintext migration and password rotation are covered. A 77-test focused selection covering encrypted SQLite, chat, backup, security and memory regressions passed. This is not hardware anti-rollback: restoring the old security-state file together with a pre-migration database remains possible. Hosted Windows/Android CI, target Windows migration/rollback, physical-device tests, model-quality evaluation, production signing and independent review remain open.


## Provider-boundary contract hardening — 2026-12-02 — implementation, CI pending

The tool proposal boundary now recursively enforces the schema constraints used by the application's advertised tool definitions, including nested object required/additional-property rules, array item schemas/counts/uniqueness, string length/pattern rules and numeric bounds. Non-streaming tool calls require the exact provider completion status `tool_calls`; missing status is no longer treated as a complete proposal. Application-specific validators remain in place. Regression tests cover valid nested arguments, invalid nested values and incomplete provider responses. The inventory continuation path already has service-level coverage for SQLite reopen, fresh approval and skipping completed reads. This batch is not marked verified until the new hosted Windows/Android CI completes.

## Long-running file-write cancellation — 2026-12-02 — implementation, CI pending

Mixed workflow copy/move operations now carry the task cancellation callback into staged file I/O. Cancellation before atomic publication cleans the temporary file and leaves the destination untouched. If a move is stopped after its destination copy has been published but before source removal, the operation is marked ambiguous and both paths are preserved for manual reconciliation. File and extracted-tree evidence hashing also observes cancellation; interrupted post-write verification keeps the run unresolved instead of claiming safe completion. Regression coverage has been added; hosted Windows/Android CI and native Windows acceptance are not yet verified.

## Semantic-memory consent hardening — 2026-12-02 — implementation, CI pending

Semantic retrieval now rejects malformed or noncanonical enabled flags before collecting note text for the local embedding request. Only canonical integer `1` or boolean `true` flags are eligible; tests assert malformed consent rows never reach the provider. This is a privacy-boundary hardening, not evidence that the real embedding model is configured or relevance has passed.

## Shared memory consent validation — 2026-12-02 — implementation, CI pending

Lexical note ranking and local embedding retrieval now share a single fail-closed consent check. Noncanonical values (including strings, floats, `null`, collections and unexpected integers) are excluded before retrieval or embedding. Regressions cover both paths; real model relevance and hosted CI remain unverified.

## Same-chat owner-note retrieval integration — 2026-12-02 — implementation, CI pending

Owner notes are now retrieved into the model context from the active chat only. The context path uses the configured loopback embedding provider when explicitly set, then falls back to bounded local bilingual lexical ranking. It preserves the current-chat memory switch and does not load notes from other chats. Regression coverage was added; real model quality and hosted CI remain unverified.


## Latest hosted verification — 2026-12-02 — code head `00117a4`

- Windows [run 46954762734](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762734) completed successfully. The Python test step, packaged EXE startup, Inno Setup installer, checksum and artifact upload succeeded. Setup artifact: `15645907138`, 53,433,017 bytes, SHA-256 `a3c189b1cb10bc68b6c58bd9bed43c2df8c0c5e45d2e1fb518492f8246c9f7ad`.
- Android [run 46954762762](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762762) completed successfully: unit tests, lint, Debug and unsigned Release builds passed. Debug artifact `15646206407`; unsigned Release artifact `15645527050`.
- The code head includes the Android server startup-failure cleanup/retry regression and private temporary-upload handling. The POSIX file-mode assertion is conditional and was not exercised by the Windows runner; Windows ACL behavior still requires target-device review.
- Follow-up commit `110a1aa` changes CI retention to preserve the latest successful run, latest completed non-success run, and latest active attempt for each platform. Exact-head Windows/Android CI is running; do not mark that follow-up verified until both jobs complete.
- Artifacts are unsigned. Physical Windows/Android, external relay, microphone/browser and independent security acceptance remain separate gates.


## Exact-head hosted verification — 2026-12-03 — `ec91bbd`

- Windows [run 47041999874](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999874) completed successfully on this exact head: **1,211 passed, 2 skipped in 212.30 seconds**. The separate synthetic bilingual lexical-memory probe passed **12/12** (10/10 expected top results and 2/2 correct abstentions).
- Windows startup self-test, UI/extension syntax, cloud-only runtime payload check, PyInstaller app-folder build, packaged EXE startup, Inno Setup installer, SHA-256 sidecar generation and artifact upload all passed.
- Windows Setup artifact `15689475818`: 53,431,624 bytes; uploaded archive SHA-256 `81830082c46809b49ca79db65c46f3944c9070cdca5d13c19b02d579993b697b`.
- Android [run 47041999847](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999847) completed successfully on the same head: unit tests, lint, Debug and unsigned Release builds passed.
- Android Debug artifact `15688867244`: 128,869,622 bytes; archive SHA-256 `d1d67b2a5b1e688b0da763f9870d1757a1386b183e52e2fc1e616f01f3fc50b2`.
- Android unsigned Release artifact `15689900428`: 127,341,520 bytes; archive SHA-256 `71d913d6dbab543bf01c2a138cd17d3b562a909ab997e853393f5c6d8e8b4530`.
- These are hosted build and synthetic-test results only. Artifacts are unsigned. Physical-device/network/audio acceptance, real local embedding-model relevance, Render deployment verification and independent security review remain open.


## V3.0 execution status — 2026-12-03

| Phase | Current status | Evidence / next gate |
| --- | --- | --- |
| 1. Repository and architecture audit | IN PROGRESS | GitHub tree, merge state and exact-main CI inspected; complete local file-level audit awaits a current checkout matching `161c54d`. |
| 2. Three-workstream coordination | SPECIFIED | Three ownership lanes and supervisor documented; independent agent processes are not available in this session. |
| 3. Cloud intelligence and interchangeable models | NOT ACCEPTED | Preserve Groq; audit providers and perform real model/provider/Arabic benchmarks. |
| 4. Advanced reasoning and memory | PARTIAL / OPEN | Existing planning and bounded memory work retained; real embedding relevance is not accepted. |
| 5. Autonomous software factory | NOT ACCEPTED | Audit requirement-to-plan, code generation, test/debug, packaging and delivery end-to-end. |
| 6. Secure build and packaging | PARTIAL | Windows CI packaging passed; sandbox/resource/network/filesystem isolation and signed release gates remain. |
| 7. Windows and Android integration | PARTIAL | Hosted Windows and Android emulator checks passed; physical devices and cross-network pairing remain. |
| 8. Multimodal intelligence and voice | PARTIAL / OPEN | Real microphone, OCR, browser and audio route acceptance remains. |
| 9. Security and performance | PARTIAL / OPEN | Dependency/static scans passed; independent review, target-platform storage/ACL and OS-memory threat review remain. |
| 10. Integrated release candidate | NOT ACCEPTED | Requires all software and external gates. |
| 11. Real-device acceptance | NOT STARTED / BLOCKED | Owner hardware and external test environment required. |
| 12. Production readiness | NOT ACCEPTED | Signing credentials and independent acceptance evidence absent. |

The V3.0 roadmap is not complete. Continue from the exact source baseline in `docs/DEVELOPMENT_CHECKPOINT.md`; do not restart verified work or mark blocked gates complete from CI alone.


## V3.0 architecture audit findings — 2026-12-03

- The current cloud runtime is Groq-first with one optional loopback OpenAI-compatible model; provider abstraction and model discovery/selection are next architecture priorities.
- Memory currently has an opt-in local embedding endpoint and a small fixed bilingual lexical fallback; a trusted real model and measured Arabic relevance are required before semantic-memory acceptance.
- The current workflow graph is a bounded approval-gated task/file executor, not a general software factory. Project generation, isolated builds, generated-project tests and artifact delivery need a separate design and implementation.
- Existing PyInstaller/Gradle workflows package the current assistant/Android companion; they do not prove arbitrary user-requested software generation.
- Remote code review is complete for this checkpoint; local call-graph, full tests and safe implementation await a current checkout.

## أول تنفيذ محلي من d99809d

- المرحلة 3 بدأت بعقد نقل الطلبات مع Groq وloopback.
- المرحلة 5 بدأت بوحدة ZIP لمصدر مشروع مقدّم صراحةً. توليد المشاريع وعزل تشغيلها بندان مستقلان مفتوحان.
- المرحلة 7 تضم حماية الموافقة من الإرسال الصوتي التلقائي عند وصولهما في صفحة أحداث واحدة.


## V3.0 continuation — provider resilience and source archive preflight — 2026-12-03 — `39ae126`

- Provider retry policy is now bounded and provider-aware: transient HTTP 408/429/5xx responses and transport errors can retry; authentication errors do not; numeric Retry-After is capped at ten seconds; local inference never silently switches to cloud.
- The inert source ZIP utility now blocks common credential files, Git metadata, private-key markers and high-confidence API-token patterns. It still does not perform exhaustive secret detection, malware scanning, project generation or build execution.
- Exact-head Windows CI passed 1,270 tests (2 skipped), startup, lexical-memory synthetic probe (12/12), PyInstaller, packaged EXE startup, Inno Setup, SHA-256 and artifact upload. Android unit tests, lint, Debug/unsigned Release and API 35 emulator startup passed. Security checks passed. Exact workflow IDs and artifact hashes are recorded in `TEST_EVIDENCE.md`.
- Main remains unchanged at `0bbcd679`; PR #5 remains Draft and targets main. Current development head is `39ae126`, 10 commits ahead and 0 behind.
- Remaining priorities: encrypted provider credentials and user-selectable provider registry; trusted real embedding model and measured Arabic relevance; actual project-generation and OS-isolated build backend; physical device, external network, browser/audio, independent security and signing gates.

This exact-head CI is a software verification milestone, not 100% V3.0 acceptance.


## V3.0 continuation — encrypted secret-store foundation — 2026-12-03 — `935d3c2`

- Added reusable named-secret storage to `SecurityManager`: AES-GCM under the unlocked profile master key, per-name associated data, strict name validation, atomic encrypted writes, bounded values/reads, safe-path checks and delete support.
- Added regression tests for round-trip encryption, plaintext absence, name/profile-key binding, invalid names, size limits, deletion and symlink/path rejection.
- Exact-head Windows CI: 1,273 passed, 4 skipped, 0 failed; packaged EXE and Inno Setup passed. Android tests, lint, Debug/unsigned Release and API 35 MainActivity startup passed. Security audit passed. Exact run IDs and artifact hashes are in `TEST_EVIDENCE.md`.
- The secret vault is not yet connected to provider settings or runtime; no claim is made that Groq/API credentials already use it.
- Main remains `0bbcd679`; PR #5 remains Draft and unmerged.
- Next: integrate encrypted credentials with a selectable Groq/local/OpenAI-compatible provider registry and Settings UI, then add provider-specific compatibility tests. Native Responses/Anthropic/Gemini adapters, real multilingual embeddings, isolated factory builds and physical acceptance remain later gates.


## V3.0 continuation — provider registry and Anthropic adapter — 2026-12-03 — `bf71809`

- Provider registry: **PARTIAL / VERIFIED IN HOSTED CI** — GroqCloud, local loopback, OpenAI-compatible and native Anthropic are selectable. API keys use encrypted named secrets. Missing keys fail closed; custom remote URLs require HTTPS; runtime refreshes a changed secret.
- Anthropic: **IMPLEMENTED / MOCK-TESTED** — native Messages API adapter maps tool schemas, tool_use and tool_result. Live API interoperability remains unverified.
- Gemini native: **DEFERRED** — thoughtSignature/response-part persistence is needed before safe multi-turn tool continuation. Gemini's OpenAI-compatible endpoint is configurable but not live-verified.
- Exact-head Windows and Android CI passed on `bf71809`; run IDs, test count and artifact digests are recorded in `TEST_EVIDENCE.md`.
- Main remains `0bbcd679`; PR #5 remains open Draft; development branch is 22 commits ahead and 0 behind.

The next gates are real multilingual embedding evaluation, actual project generation plus OS-isolated builds, provider live acceptance, physical device/external network/audio acceptance, independent security review and production signing. The current hosted CI does not close these gates and does not constitute 100% V3.0 acceptance.


## Autonomous Software Factory — current design and implementation gates

The current factory boundary is only an inert deterministic ZIP utility with bounded path/size checks and heuristic secret preflight. It does not generate projects, resolve dependencies, execute tests/builds or provide an OS isolation boundary. The existing approved file-action graph is not a code sandbox.

See [FACTORY_SANDBOX_DESIGN.md](FACTORY_SANDBOX_DESIGN.md) for the threat model, proposed manifest, worker/backend contract, network/secret policy, artifact verification and detailed acceptance plan.

Implementation order:
1. **F0 — contract:** strict versioned manifest, fixed build-profile IDs, run states and a backend protocol that fails closed when no supported sandbox exists.
2. **F1 — generation:** deterministic output from reviewed, pinned templates; no execution.
3. **F2 — dependencies:** hash-pinned lockfiles, trusted cache, SBOM and vulnerability/license policy; no host package installation.
4. **F3 — isolation:** one target-specific disposable worker backend with proven filesystem, process, network and resource boundaries. No project execution before this gate passes.
5. **F4 — orchestration:** owner approval, cancellation, bounded logs/resources and uncertain-completion recovery.
6. **F5/F6 — delivery and UX:** verified artifacts/provenance, safe export and physical Windows/Android acceptance.

The next bounded implementation task is F0 after restoring an exact local checkout. These are design gates, not completed capabilities.

## Software Factory continuation — 2026-12-04 — F0–F2 local checkpoint

F0 manifest/backend contracts, F1 deterministic Windows Python CLI source-ZIP generation and F2 dependency lock/cache/SBOM foundation are implemented locally. Unknown registry/license/advisory metadata remains blocked. No package or generated project is executed. Next: F2.1 trusted signed catalog and authoritative provenance, then F3 independently reviewed OS isolation; F4–F6 remain open. Exact-head CI is pending publication.


## Software Factory F2.1 progress — 2026-12-04

The offline signed-catalog verification core is now implemented on the isolated review branch. It verifies Ed25519 signatures over canonical JSON, caller-provided trust roots and revocation state, mandatory anti-rollback sequence floors, catalog expiry, advisory freshness, PyPI source URLs, exact lock identities and SHA-256 values. The dependency release gate and SPDX 2.3 output can consume verified metadata; affected or unknown advisory status remains blocking and visible.

This does **not** complete F2.1 end-to-end. The authoritative PyPI/license/advisory publisher, live ingestion/refresh, production key custody, persistent sequence storage, audited rotation and emergency revocation are still open. A valid signature proves only that the configured key signed the catalog.

Next order:
1. Verify the integrated candidate on exact-head Windows/security and Android CI; merge it into the development branch only after green evidence.
2. Build and independently validate the authoritative catalog publisher and durable trust-root lifecycle.
3. Proceed to F3 only with an independently reviewed OS-isolated worker; no project or dependency execution before that gate.
4. Keep F4 orchestration, F5 verified artifact delivery and F6 platform UX separate and unaccepted until their own evidence is recorded.

The baseline `eb51cd3` CI passed, but those results do not transfer to the F2.1 staging commits. `main` remains unchanged.


### F2.1 policy hardening

Dependency release now requires an explicit caller-owned SPDX LicensePolicy allowlist. A syntactically valid or signed license expression is not automatically approved. Missing policy and any non-allowlisted identifier block release. The 20 standalone verifier/policy tests pass locally; the new integrated candidate needs fresh exact-head Windows/security and Android CI. The prior green CI head predates this change.


## F2.1 development integration — 2026-12-04

The signed-catalog verifier and explicit SPDX LicensePolicy gate are integrated into `codex/cognitive-development` at `01468df`. Exact-head Windows/security and Android CI passed. This verifies the offline verifier/policy core only; it does not complete F2.1's production operations.

Next bounded work:
1. Design and independently validate an authoritative PyPI/license/advisory catalog publisher and live ingestion/refresh.
2. Implement protected production trust-root custody, durable per-catalog sequence storage, audited key rotation and emergency revocation distribution.
3. Keep F3 OS-isolated build/test worker review mandatory before any package installation or generated-code execution.
4. Continue F4 orchestration, F5 verified artifact delivery and F6 platform UX only behind their own acceptance gates.


### SPDX metadata correctness gate

Before implementing the live publisher, strict SPDX identifier validation is required. The candidate now uses pinned `license-expression==30.4.4` / `boolean.py==5.0`, SPDX List 3.26, canonical alias normalization and exception-aware allowlisting. Custom LicenseRef/DocumentRef remains unsupported in catalog v1. Exact-head CI and pip-audit are pending.


## 2026-12-06 — Software Factory F2.1 operational design correction

The older statement that strict SPDX CI is pending is superseded for the code-bearing source `95e1080d1387f3a1f2307649b1a73788d6ffaff5`: exact-head hosted CI on `ee8eb7e65d5cccebe06d6a2896c873aae528df40` passed Windows/security (1,437 passed, 2 skipped, 0 failed) and Android tests/lint/builds/API 35 emulator startup. Later documentation-only heads must be rechecked independently.

The next F2.1 implementation gate is an artifact-aware catalog schema and live publisher. A PyPI release may contain multiple distributions with distinct file hashes and Core Metadata; `License-Expression` belongs to each distribution archive, not the project overall. The publisher must verify the per-file hash and PEP 658/714 metadata-sidecar hash, match the manifest's exact SHA-256 to one artifact, preserve unknown/ambiguous metadata as blocking, and reconcile advisory records from OSV/PyPI with freshness and source provenance.

After that, implement protected per-catalog anti-rollback state storing both sequence and payload digest (reject lower sequence and same-sequence/different-digest equivocation), offline root and protected online signing-key separation, audited rotation, emergency revocation and deterministic recovery tests. Do not enable package installation or generated-code execution. F3 remains the separate mandatory OS-isolation gate and must receive independent security review before execution is enabled.


## 2026-12-06 — software factory exact-head verification and next gate

The current documentation-only head `4c0bc9fe2d9b1a27b1ecf418785e74c675d7fece` passed exact-head Windows/security and Android hosted CI. Windows: 1,435 passed, 4 skipped, 0 failed; pip-audit, Bandit, compileall, actionlint, application startup and packaging passed. Android: Gradle tests, lint, Debug/Release builds and API 35 emulator startup passed. Exact artifact hashes are recorded in `docs/TEST_EVIDENCE.md`. The code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`.

The next implementation task remains the F2.1 artifact-aware catalog and authoritative publisher with verified per-file hashes/Core Metadata, advisory reconciliation, durable sequence-plus-payload-digest anti-rollback/equivocation state, protected trust-root lifecycle, rotation and emergency revocation. This session has no exact local checkout, so no executable source change is permitted under root `AGENTS.md`. Keep package acquisition/execution disabled and F3 OS isolation as a mandatory independent gate.

## 2026-12-06 — F2.1 artifact-specific catalog v2 development checkpoint

The artifact-specific schema-v2 verifier and its dependency-gate/SBOM integration are implemented on the development candidate and pass the focused local factory and ZIP/file/backup regression selections (201 + 136 tests). The new schema binds per-artifact hashes/Core Metadata, PyPI/OSV source provenance, exact OSV request scope and alias evidence. Exact-head hosted CI is pending. The production publisher, key custody/trust-bundle lifecycle, independent monotonic anti-rollback/equivocation anchor and F3 OS isolation/review remain mandatory; no dependency installation or generated-code execution is enabled.

## 2026-12-06 — F2.1 catalog v2 hosted CI confirmation

The artifact-specific schema-v2 implementation passed exact-head Windows/security CI (1511 passed, 3 skipped) and Android Gradle/emulator startup CI. The next dependency-security milestone is the signed trust-bundle lifecycle, protected signer-key rotation/revocation and durable ledger coordinated with an independent monotonic anchor; the dependency release gate must reject catalogs lacking an anchor-accepted receipt. Production package acquisition/execution remains disabled until F2.1 trust operations and F3 OS isolation/review are complete.


## 2026-12-06 — F2.1 sequence/digest acceptance checkpoint

The dependency release path now requires an anchor-accepted v2 catalog receipt. A local encrypted ledger records sequence and payload digest, while an injected atomic-CAS anchor is the only authority for rollback/equivocation resistance. Tests cover restart/interruption recovery and older profile-snapshot restoration. This is a protocol/ledger foundation only: there is no production hardware-backed or independently operated anchor adapter yet. Next: implement and threat-review the real anchor plus signed trust-bundle/root/signer lifecycle; keep package acquisition and execution disabled until those gates and F3 are accepted.

## 2026-12-06 — F2.1 trust-bundle lifecycle candidate

The local development worktree adds a strict offline-root-signed trust-bundle verifier and signer lifecycle: signer validity windows and catalog scopes, signer revocation/rotation, root pin fingerprint checks, out-of-band root rotation, bundle sequence+digest anchoring, crash recovery and release-gate revalidation of current bundle/catalog anchor receipts. Local regression selection passes (217 factory tests; 353 combined factory/ZIP/file/backup tests). This candidate is based on `8b8a94b` and has not yet been published or run through exact-head CI.

F2.1 remains incomplete until the authoritative PyPI/OSV/license publisher, production root custody/distribution, genuine independent monotonic-anchor adapter and independent security review are accepted. F3 OS isolation remains mandatory before package installation or generated-code execution. Keep those capabilities disabled.

## 2026-12-06 — trust-bundle CI acceptance and catalog publisher preparation

Trust-bundle lifecycle commit `3a8f46e` is now on `codex/cognitive-development`. Exact-head Windows/security CI passed 1,528 tests (2 skipped, 0 failed); exact-head Android CI passed Gradle tests/lint/build and API 35 emulator startup. A follow-on local candidate adds a typed-evidence catalog release-preparation pipeline: exact OSV coverage and duplicate checks, artifact-level catalog construction, injected-key signing, current trust-bundle verification and independent-anchor acceptance. It does not upload the catalog or enable package execution. The local candidate passes 220 factory tests and 356 combined regressions; exact-head hosted CI is pending publication.

F2.1 remains incomplete until the authoritative publication/refresh service, production root custody and signer operations, genuine independent monotonic-anchor adapter and independent security review are accepted. F3 OS isolation remains mandatory before installation or generated-code execution.


## 2026-12-07 — F3 anchor receipt and VM lifecycle design checkpoint

A provider-neutral Ed25519 verifier now checks provider-signed worker-run state transitions, key/provider/namespace scope, revocation, record and transition digests, and the complete per-nonce `consumed → publishing → published` chain. This is cryptographic verification code only. No production provider, independent witness/monitor, durable CAS, anti-rollback recovery or audit integration exists.

The Hyper-V/VSOCK lifecycle-broker contract now specifies fixed-profile requests, host-owned VM identity, per-run disposable overlays, authenticated output transfer, host/guest agent separation, external egress/resource enforcement, cancellation and host-restart reconciliation. It is design-only; no VM or worker backend is implemented.

Next gates: exact-head CI for the verifier batch; then implement the host lifecycle broker in small fail-closed slices without registering or launching a worker; evaluate production CAS/witness options only after operational approval and independent security review. Keep package acquisition/installation and generated-code execution disabled; F3 remains NOT ACCEPTED.

## 2026-12-07 — F3 signed receipt and lifecycle reducer checkpoint

The provider-signed worker-run receipt verifier and pure VM lifecycle reducer are published and exact-head Windows/security and Android CI verified on 838ce711. This closes only the local cryptographic verifier and deterministic state-reducer prototype gates. It does not establish a production provider, independent monotonic witness, Hyper-V/VSOCK transport, actual VM isolation, resource/no-egress enforcement or independent F3 review.

A reusable signed provider-adapter conformance helper with a test-only SQLite signer now covers exact signed reads/CAS, 32-client reservation races, idempotent retries and lost-response reconciliation; exact-head CI is the immediate gate. After that, host broker adapter work requires an available Windows/Hyper-V environment and separate security review. Provider selection/deployment remains a separately approved operational decision. Keep execution disabled.

## 2026-12-07 — F3 readiness checkpoint

- The provider-neutral signed-anchor conformance harness and VM lifecycle reducer remain implemented and are covered by the exact-head Windows test suite.
- The exact-head Windows/Android CI and artifact verification passed on commit `4d627b6`.
- F3 is **not accepted for execution**: a real Hyper-V host broker has not been validated on a Windows/Hyper-V host, and a production independent CAS/witness provider has not been selected or approved.
- Next unblocked implementation slice after exact-checkout bootstrap: extend Windows backend-source measurement to nested relative paths using no-follow opens for every directory component; reject directory and file reparse points; add Windows-specific tests. Keep worker execution disabled until host broker, independent witness and review gates are complete.

## 2026-12-07 — Extended T0–T5 and S0–S7 dependency roadmap

See ACCEPTANCE_MATRIX.md for the 14 new open gates and reproducible evidence requirements. Preserve existing phases and reuse existing contracts; do not create a duplicate orchestration engine.

- First safe parallelizable lanes: inventory existing provider/tool contracts for T0, existing task/receipt contracts for S0; implement both in matching authorized checkout with focused tests.
- T0 → T1 → T2 → T3 → T4 → T5. S0 → S1; S1 → S2, S3 and S5; S1 + T3 → S4; S1 + T2 → S6; S1–S6 + T5 + applicable F0–F6 → S7.
- Any execution of discovered or generated third-party code remains gated by F3. External approvals, physical-device tests and independent security review are not waived. All gates remain open until evidence is recorded.


## 2026-12-08 — T0/S0 implementation candidate

- T0 now has an offline typed capability registry and strict zero-cost eligibility evaluator. It records official-source/terms or license metadata, publisher, API/browser/local interface, supported inputs/outputs, privacy impact, account/quota requirements, bounded grant expiry, last cost verification and optional measured reliability. Unknown/paid costs and non-guaranteed or expired grants fail closed. No discovery, provider activation or external execution is included yet.
- S0 now has a unified typed goal/task contract with dependencies, approval state, step receipts, digest-bound success-criterion evidence and fail-closed recovery checks. Adapters reuse the existing read-workflow, mixed-DAG and desktop SQLite receipt contracts; no second orchestration engine or execution path was added.
- The deterministic S0 contract baseline passed 13/13 cases. Focused local integration selection now passes 295 tests / 1 skipped. Windows, Android and exact-checkout bootstrap passed for T0/S0 source commit `e6bed6a`; the current T1 commit `1480cec` has new hosted CI pending. Full local Linux suite timed out at 300 seconds after 12% and is inconclusive.
- T1 now includes exact official host allowlists, bounded redirects, HTTPS/MIME/size/hash/freshness, provider docs/pricing/terms/license/privacy evidence, pinned GitHub repository metadata, and a bounded anonymous GET-only fetcher for known allowlisted URLs. It disables credentials/cookies/proxies, manually validates redirects, and never retains or executes source bodies. A URL-only discovery boundary filters results from an injected search adapter, but no concrete search backend is wired. T1 remains open.
- Next: finish T1 read-only discovery/source acquisition and verify the current T1 head CI; then S1 should integrate the contract with the current orchestrator while retaining existing approval, encryption and recovery gates. F3 production execution remains closed.

## 2026-12-08 — T1 search adapter and S1 contract-binding slice

- T1 now includes an explicit `SearXNGSearchURLProvider` that returns URL strings only. It requires an owner-configured HTTPS endpoint and exact host; there is no default public instance or API key. Strict SafeSearch, no redirects, no credentials/cookies/proxies and bounded JSON are enforced. Live search remains disabled until the endpoint operator, upstream-query disclosure, terms and privacy are reviewed.
- `ReadOnlySourceDiscovery` remains the authority for exact publisher/terms-domain filtering; search output cannot supply titles, snippets, page text or instructions to the planner.
- S1 now projects typed goal/task/approval/receipt contracts into the existing SmartAgent read-workflow and RemoteAssistant mixed-DAG paths. The SQLite ledger and encrypted resume payload remain the source of truth. Unverified source runs and pending/unknown write receipts are rejected before replanning; fresh approval is still required.
- This is an integration slice, not S1 acceptance. Conditional branch predicates, bounded-loop semantics, durable criterion digests and broader interruption/recovery acceptance remain open. Do not create a parallel executor.
- Exact-head Windows, Android, security, bootstrap and retention CI passed on `8d85d7c`; the Windows installer ZIP and embedded EXE SHA-256 sidecar were independently verified. Next: complete T1's owner-reviewed endpoint and pricing/terms evidence. Continue S1 by specifying safe branch/loop semantics over the existing DAG, with loops restricted to bounded read-only work until explicit write-approval semantics are designed.

## 2026-12-10 — S1 iteration slice
Fixed-count read iteration now compiles to existing DAG before approval. Retain five-read total bound and explicit success dependencies. Next: typed conditional predicates and deliberate skip vs failure semantics, tested across restart/reapproval; then digest-bound criterion evidence. No writes in loops. No second executor. S1 still OPEN.
