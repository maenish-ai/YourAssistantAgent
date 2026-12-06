# SESSION HANDOFF — authoritative cross-chat state

**Last verified:** 2026-12-06 (UTC)  
**Repository:** `maenish-ai/YourAssistantAgent`  
**Development branch:** `codex/cognitive-development`  
**Status:** Active development; not production-ready; do not claim 100% completion.
**Canonical operating prompt:** [docs/CONTINUOUS_DEVELOPMENT_PROMPT.md](CONTINUOUS_DEVELOPMENT_PROMPT.md) — the single full master prompt; root AGENTS.md requires every new workspace session to read it.

> This file is the compact, current handoff for every new ChatGPT/Codex chat. Read it after the canonical master prompt and root `AGENTS.md`. It supersedes older status statements when they conflict, but always verify the live GitHub state before acting.

## 1. Verified repository state

- Last verified code-bearing/tested commit: [`95e1080d1387f3a1f2307649b1a73788d6ffaff5`](https://github.com/maenish-ai/YourAssistantAgent/commit/95e1080d1387f3a1f2307649b1a73788d6ffaff5). Subsequent continuity commits are documentation-only. The PR head before this master-prompt documentation batch was `265f02fdb7e2e8dec1aef04369692705066497b0`; fetch the live branch/PR head on every resume because this handoff commit itself advances the branch.
- `main` / PR #8 base: [`f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`](https://github.com/maenish-ai/YourAssistantAgent/commit/f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131).
- [PR #8](https://github.com/maenish-ai/YourAssistantAgent/pull/8) is **open and Draft**, base `main` at `f238b2d`, head `codex/cognitive-development` at `265f02f` before this documentation-only batch (verify its exact live SHA at session start). Its current scope is recovery details for long desktop tasks. The PR description reports 246 focused Python tests and a local Android `testDebugUnitTest`; physical-device acceptance remains open.
- PR #6 was merged. Verify current PR state again at every new session.
- Do not force-push, rewrite history or push directly to `main`. Follow the reviewed-PR publication policy in `AGENTS.md`.

## 2. Exact-head hosted CI evidence

The following completed runs were retrieved for the latest code-bearing commit `95e1080`; subsequent continuity commits change documentation only and do not change runtime source. Recheck exact-head CI for the live PR head on every resume:

### Windows and security

- [Workflow run 47614695366](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695366): **1,436 passed, 3 skipped, 0 failed**.
- Startup/application checks, Python suite and Windows packaging completed successfully.
- Security/static jobs: `pip-audit` reported no known vulnerabilities; Bandit reported no findings at the configured thresholds; `compileall` and `actionlint` passed.
- Windows Setup artifact: [15973131518](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695366/artifacts/15973131518), 55,228,655 bytes, GitHub artifact digest `sha256:bf4478615705b34fd01855c4a52958535ec0108ec0cb3016058d809dbbd1fd78`.

### Android

- [Workflow run 47614695333](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695333): Gradle unit tests, lint, Debug and unsigned Release builds passed; API 35 emulator installed the app and started `MainActivity`.
- Android unsigned Release artifact: [15973395198](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695333/artifacts/15973395198), 127,338,762 bytes, digest `sha256:3e4d914e361bb808b71f07920e11cdc37437abbd5cf0c1c287603aba5d993de3`.
- Android Debug artifact: [15973245845](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695333/artifacts/15973245845), 128,870,877 bytes, digest `sha256:c5e781da9c303857d06a07dabc8bdce23bb06f5489b011e04f2674ec3108cc65`.

**Evidence boundary:** These are hosted CI results for the stated SHA. The Windows installer and Android Release are not production-signed. CI/emulator success is not physical-device acceptance, live-provider acceptance, independent security review or production readiness. No local tests were run in the session that recorded this handoff.

## 3. Current implementation reality

### Existing desktop/browser/file foundation

The repository already contains observed-UI desktop control, window/application handling, browser tab/navigation actions, file/folder operations, ZIP extraction and recovery-oriented workflows. Verify each capability in source and tests before extending it; do not reimplement existing features unnecessarily.

### Software Factory

- **F0:** strict project manifest, bounded metadata, validation and build-state contract exist.
- **F1:** deterministic Python CLI template generation and source ZIP generation exist. This is a constrained template generator, not yet a general-purpose application factory.
- **F2:** manifest-bound dependency lock, in-memory digest verification and SPDX SBOM core exist.
- **F2.1:** signed-catalog verification and explicit SPDX license-policy core exist. Production catalog publishing/refresh, independent authoritative-source reconciliation, protected production key custody, durable anti-rollback state and audited key rotation/revocation remain open.
- **F3:** secure OS-isolated execution worker is not yet accepted. This is a mandatory gate.
- **F4–F6:** autonomous project orchestration, verified build/artifact delivery and complete natural-language UX remain unfinished.

**Safety invariant:** Do not download/install dependencies or execute generated project code on the host. Keep execution disabled until F3 has a real, independently reviewed isolation boundary and its acceptance tests pass. A child process, restricted folder or Windows Job Object alone is not a sufficient sandbox.

## 4. Next actions — resume here

1. Re-fetch the current branch head, PR #8, all relevant workflow runs and artifact metadata. Before this clarification, PR-head workflows `47619305686` (Windows/security) and `47619305715` (Android) were in progress for `265f02f`. The previous head `b85f8ae` completed both Windows/security workflow `47618696476` and Android workflow `47618696439` successfully. Verify the current-head workflows and the new exact-head runs created by this documentation update; never infer green status from an older SHA.
2. Review the complete PR #8 diff against its stated recovery goal. Keep it Draft until its documented acceptance criteria, including owner physical-device checks where required, are satisfied.
3. Reconcile stale entries in `DEVELOPMENT_CHECKPOINT.md`, `CODEX_PROGRESS.md`, `TEST_EVIDENCE.md`, `ACCEPTANCE_MATRIX.md` and `COGNITIVE_ROADMAP.md` without deleting historical evidence.
4. Continue the highest-priority remaining Software Factory work: finish F2.1 operational trust lifecycle, then design, implement and independently review F3 OS isolation.
5. Add focused regression and adversarial tests, run exact-head CI, fix failures and repeat verification on the corrected SHA.
6. Proceed to F4 orchestration, F5 verified ZIP/EXE/APK delivery and F6 conversational UX only behind their acceptance gates.

## 5. Session operating rules

- Start with a read-only preflight; preserve all uncommitted owner work.
- Use ChatGPT/repository tools and deterministic scripts for analysis, docs, source review and supported edits. Reserve Codex local execution for tasks that truly need its local Windows/Android/device environment.
- Do not waste credits repeating discovery or already-passing tests on the same SHA.
- Work in coherent, bounded batches. After each batch, select the next unblocked task automatically; do not wait for the owner to say "continue".
- Before stopping, write the exact next action and evidence here. Never state that development will continue in the background if no persistent worker is actually running.
- Ask the owner only for real blockers or explicit approvals for payments, external submissions, destructive changes, credentials, production signing/deployment or physical-device acceptance.

## 6. New-chat recovery and canonical prompt

The full and only master prompt is `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md`. Root `AGENTS.md` instructs Codex to read it automatically whenever the repository is opened as the active workspace. The owner should not need to paste the full prompt again.

If a new chat needs an explicit start signal, send only:

> Resume maenish-ai/YourAssistantAgent from AGENTS.md, docs/CONTINUOUS_DEVELOPMENT_PROMPT.md and docs/SESSION_HANDOFF.md. Verify the live GitHub state and continue the next unblocked task automatically. Do not ask me to repeat requirements or say "continue" between normal batches. Start working now and checkpoint before any interruption.

A repository URL pasted into a chat without workspace or connector access does not itself guarantee file access or automatic execution. The repo must be opened/connected as the active workspace, and a new chat still needs a user message to begin.

## 7. Documentation continuity commit

- Initial continuity commit [`d4f0c201c39fae69e8f9a6474dd30573b998af3f`](https://github.com/maenish-ai/YourAssistantAgent/commit/d4f0c201c39fae69e8f9a6474dd30573b998af3f) added root `AGENTS.md`, this handoff and the reusable prompt; follow-up documentation corrections were committed in [`a9bae8839e8c2646365a298a62e83c23df6a7f6a`](https://github.com/maenish-ai/YourAssistantAgent/commit/a9bae8839e8c2646365a298a62e83c23df6a7f6a).
- These continuity commits change documentation only; no application source or test code changed.
- The current PR head may move as this handoff is updated. Always fetch the live head and its CI; the successful Windows/Android evidence above remains tied to code-bearing parent `95e1080`.


**Live-head reminder:** this handoff is intentionally not self-referential. The commit that updates this file becomes the new branch head, so the exact current branch SHA must always be fetched from GitHub when a new session starts. The last verified runtime/code SHA remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`; continuity updates after it are documentation-only unless a later source diff proves otherwise.


## 8. Canonical master prompt consolidation — 2026-12-06

- Expanded `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md` into the single full master operating prompt. It consolidates the previous autonomous-development prompt with the new cross-chat bootstrap and persistent handoff rules.
- Updated root `AGENTS.md` so the master prompt is read first in every repository workspace session, followed by this handoff and the project evidence/specification documents.
- Updated `MASTER_PROJECT_SPEC.md` to reconcile the integration target with the current reviewed-PR policy: develop on `codex/cognitive-development`, integrate to `main` through reviewed PRs, and never push directly to `main`.
- This batch is documentation-only; it does not change application or test source. The last code-bearing/tested commit remains `95e1080`.
- Before this cleanup-only handoff correction, PR #8 pointed to `265f02f`; Windows/security run `47618570758` and Android run `47618570727` were in progress. Verify their conclusions and any runs for the new handoff commit.
- Next action: verify the new PR-head CI, then resume the previously recorded PR #8 review and remaining F2.1/F3 work. Do not re-plan from scratch.


## 9. Standing milestone-to-main publication instruction — 2026-12-06

The owner has explicitly instructed that every major development milestone and every independently complete feature/fix that is genuinely ready should be published to GitHub and integrated into `main` promptly. This is standing authorization for normal milestone PR merges after the exact PR-head tests, applicable acceptance criteria, required reviews and branch-protection checks all pass. Do not ask for a separate routine confirmation at each milestone.

- Never push directly to `main`; use a reviewed PR from `codex/cognitive-development`.
- Do not merge while any relevant check is pending, cancelled, failed or tied to another SHA.
- After merge, verify the new `main` SHA, post-merge CI/build/smoke checks, and record PR/merge/workflow/artifact evidence.
- Keep `main` as the latest accepted, buildable, runnable integration line.
- This authorization does not cover production release/deployment, signing, paid services, purchases, destructive actions or external submissions; separate approval remains required.
- Existing PR #8 remains Draft until its own previously documented acceptance requirements are met; this new policy does not waive them.
- This documentation-only batch does not change application or test source. Before this update, the PR head was `265f02fdb7e2e8dec1aef04369692705066497b0`; Windows/security workflow `47618696476` and Android workflow `47618696439` were still in progress. Verify the new exact-head CI after the commit.
