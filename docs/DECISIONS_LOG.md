# Engineering decisions log

## 2026-12-03 — V3.0 execution baseline
- **Publication destination:** the repository owner most recently directed that completed changes reach `main`. Keep `codex/cognitive-development` as the isolated development/integration branch and publish to `main` through reviewed pull requests. This reconciles the current owner instruction with the repository's no-direct-push safety rule.
- **No force-push:** preserve branch history and use expected-SHA/fast-forward checks.
- **Batch cadence:** 20-minute default, within 15–30 minutes. Only publish coherent, reviewed, tested batches; defer if validation is incomplete.
- **Three workstreams:** cognitive intelligence/memory; autonomous software factory; Windows/Android/cloud infrastructure. ChatGPT owns integration and acceptance. Independent parallel agents are claimed only when actually available and launched.
- **Local-first:** a workspace must match the current source SHA. The old mounted ZIP is stale and not a Git checkout; no executable edits are made against it.
- **Test evidence:** CI, local tests, physical-device checks, model-quality evaluation, signing and independent review are separate evidence categories.
- **Release safety:** no production signing or production release without authorized credentials and acceptance of the outstanding gates.

## Superseded historical instructions
Older repository notes that say PR #2 is still Draft describe the pre-merge state. PR #2 is merged at `161c54d1c5179019af2f8cd31f9a25d069ae31c4`; main subsequently advanced by two documentation-only commits to `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`. Historical test counts remain tied to their exact source SHAs.

## دفعة V3 المحلية الأولى

- مساحة العمل `/workspace/yaa-v3` مبنية على `d99809d`، رأس فرع التطوير، الذي يتضمن `main` عند `0bbcd67`. مساحة العمل القديمة تحتوي تغييرات محلية وتُترك خارج الدفعة.
- عقد المزوّد يختار نقل Groq أو النموذج المحلي عند إنشاء المشغّل. هذه المرحلة تخص الطلبات العادية؛ يبقى بث Groq واكتشاف واختيار مزوّدات أخرى من البنود المفتوحة.
- وحدة حزم المصدر تستقبل مسارات نسبية وبايتات محددة وتعيد ZIP وبصمته؛ هذه نقطة دخول برمجية لتجهيز المادة المصدرية. فحص المحتوى وموافقة النشر والتنفيذ المعزول شروط قبول لمسارات التسليم والبناء المستقبلية.
- طلب الدمج #2 مدموج مسبقًا. الدفعة تتجه إلى فرع التطوير وفق طلب المستخدم.


## 2026-12-03 — source archive preflight boundary

- Reject known credential files, Git metadata and high-confidence common token/private-key patterns before deterministic ZIP creation.
- Keep the scanner's guarantee narrow: it is a preflight heuristic, not an exhaustive secret scanner, malware detector or execution sandbox. Callers still own broader scanning and review.
- Keep project source inert. No archive member is executed and the module does not read arbitrary host paths.
- Exact-head code is verified at `39ae126`; PR #5 remains Draft. Main remains at `0bbcd679`.


## 2026-12-03 — encrypted named-secret storage

- Add a reusable SecurityManager secret store before expanding provider configuration. Use AES-GCM with the unlocked profile master key and bind each file to its validated secret name through associated data.
- Keep names path-safe, values and reads bounded, writes atomic, and symlinked storage paths rejected. Never log plaintext values.
- Store encrypted files under the profile config directory so the existing encrypted backup container includes them. Provider runtime/settings migration remains a separate next step.
- Exact-head hosted CI at `935d3c2`: Windows 1,273 passed, 4 skipped; Android build and API 35 emulator startup passed; dependency/static security checks passed.


## Decision — 2026-12-03 — Anthropic API version 2026-10-21 compatibility

- Evidence: official Anthropic API versioning and migration docs state `temperature`, `top_p`, and `top_k` are removed and any request containing them returns HTTP 400.
- Current adapter copies the internal temperature into its Messages API body while both runtime entry points populate that field.
- Decision: treat Anthropic provider integration as blocking / not accepted; remove unsupported sampling fields and add request-body regression tests before merge. Preserve temperature behavior for Groq and OpenAI-compatible providers.
- Mocked provider tests are insufficient for live interoperability acceptance.
- PR #5 returned to Draft. `main` remains unchanged.


## 2026-12-04 — Anthropic Messages API sampling-parameter allow-list

- The adapter uses Anthropic API version `2026-10-21`, which removes `temperature`, `top_p` and `top_k`.
- Decision: construct the Anthropic request body from supported fields only. Do not map shared OpenAI-shaped sampling parameters into the Anthropic Messages body. Preserve the existing sampling payload for Groq and OpenAI-compatible providers.
- Implementation: removed temperature forwarding in `_AnthropicProvider.post()` and added direct adapter regression coverage for all three fields plus assertions on both normal native tool-loop requests.
- Validation: 27 provider/settings regression tests, startup self-test, synthetic lexical probe 12/12, Python compilation and diff whitespace checks passed locally. Full local suite timed out and remains unclaimed.
- Required next gate: corrected exact-head Windows/security and Android hosted CI, followed by live Anthropic interoperability only with authorized credentials. PR #5 stays Draft until CI is green and review is complete.

## Decision — 2026-12-04 — F0/F1/F2 inert factory boundary

- Start with a closed manifest and a fixed reviewed template, not arbitrary model-supplied scripts or templates.
- F1 produces only an inert deterministic source ZIP. It does not write to host paths, install dependencies, launch subprocesses or execute generated code.
- F2 locks exact dependency versions and SHA-256 values, verifies cached bytes in memory, and emits SPDX 2.3. Until signed authoritative registry/license/advisory metadata exists, unknown metadata remains NOASSERTION and the release gate blocks non-empty dependency sets.
- The default backend remains unavailable. A subprocess or working-directory restriction is not an accepted sandbox; F3 independent OS-isolation review is mandatory before builds/tests.
- This candidate requires exact-head Windows/security and Android CI before acceptance. No production readiness is inferred from focused local tests.


## Decision — 2026-12-04 — development-branch-only publication and F2.1 trust boundary

- The current owner instruction is to continue on `codex/cognitive-development`, publish only coherent batches after exact-head tests, and keep `main` stable. This supersedes older wording that treated main as the routine integration destination.
- Do not write directly to `main` or merge PR #6 into main while the owner is asking to preserve it. Main remains at `8fcbeaeec2a9ccb939ed4f4011f8f8d5c775f2bd` at this checkpoint.
- F2.1 uses Ed25519 signatures over canonical JSON. Public trust keys and revoked key IDs are caller-supplied; the module embeds no production keys. The caller must persist and supply a per-catalog anti-rollback sequence floor.
- Only pypi.org is supported in this initial schema. No live publisher or authoritative feed is included. Signature verification alone does not validate source-data completeness or publisher correctness.
- Dependency release remains blocked for absent, mismatched, affected or unknown catalog metadata. SPDX output preserves advisory findings.
- F3 OS-isolated execution remains mandatory before any package installation, build, test or generated-code execution. F2.1 does not relax that boundary.
- The F2.1 staging branch is temporary review infrastructure; merge it into `codex/cognitive-development` only after exact-head Windows/security and Android CI passes. No force-push.


## Decision — 2026-12-04 — explicit dependency license policy

- A valid signature and syntactically valid SPDX expression do not themselves approve a dependency license.
- The dependency release gate requires a caller-supplied immutable LicensePolicy with a non-empty SPDX identifier allowlist. If the policy is omitted, malformed, or any identifier in a package expression is not allow-listed, the dependency gate blocks.
- The SPDX SBOM may still record verified declared-license metadata and advisory findings; SBOM generation must not hide a disallowed or affected package.
- No implicit global license allowlist is embedded. Policy ownership and review remain explicit; source-publisher correctness and authoritative feed ingestion remain separate open gates.


## Decision — 2026-12-04 — F2.1 core integrated into development only

- PR #7 was squash-merged into `codex/cognitive-development` as `01468df` after the staging candidate passed exact-head Windows/security and Android CI.
- The merged development head then passed Windows/security (1,370 passed, 3 skipped) and Android Debug/unsigned Release build plus API 35 emulator startup.
- PR #6 remains Draft. No merge to `main` is authorized; `main` remains at `8fcbeae`.
- F2.1 verifier/policy core is accepted as an engineering increment, not as a production catalog service. Authoritative publisher/feed, protected keys, persistent sequence floor, audited key rotation/revocation and F3 OS isolation remain open.
- Windows Authenticode and Android release signing were skipped. Artifacts are unsigned where indicated; do not describe them as production-signed.


## Decision — 2026-12-04 — strict SPDX identifiers for catalog v1

- A hand-written grammar-only SPDX parser is insufficient because it accepts syntactically shaped but unknown identifiers.
- Pin `license-expression==30.4.4` and `boolean.py==5.0`; parse in strict validation mode against SPDX License List 3.26, canonicalize aliases, and include WITH exception symbols in the policy allowlist check.
- Catalog v1 rejects custom LicenseRef/DocumentRef identifiers until the associated license text can be bound and independently reviewed.
- PyPI currently reports no provenance attestation for these parser distributions. Pinning and pip-audit reduce but do not eliminate this supply-chain risk; record the caveat and do not claim provenance.
- This change postdates tested code commit `01468df`; exact-head Windows/security and Android CI must pass before integration is considered verified.


## 2026-12-06 — standing milestone publication and main integration

**Decision:** Publish every independently complete major development milestone (and ready standalone feature/fix) to GitHub and integrate it into `main` promptly through a reviewed pull request, once its acceptance criteria and exact-head tests/CI pass.

**Rationale:** Keep `main` continuously updated with the latest accepted, buildable and runnable product instead of postponing all integration until the end of the project.

**Authorization:** The owner's instruction is standing authorization for routine milestone PR merges after required checks, reviews and branch-protection rules pass. Do not ask for a separate confirmation for each ordinary milestone.

**Boundaries:** Never push directly to `main` or bypass branch protection. Do not merge pending, cancelled, failed or stale-SHA checks. Verify post-merge `main` build/smoke checks and record PR/head/merge SHAs, workflows and artifacts. This is not authorization for production deployment/release, signing, purchases, paid infrastructure, destructive changes or external submissions. Existing PR #8 must meet its own acceptance criteria before merge.


### Clarification — GitHub code integration versus public release

The standing milestone authorization applies to code integration into `main` through reviewed PRs after all required checks and reviews pass. It does not grant blanket authorization for public product releases, production deployment/signing, billing, purchases or other sensitive external actions. This distinction is explicit in Section 6 and Section 9 of the canonical master prompt.


## 2026-12-06 — owner supersedes milestone merges with one final main integration

**Decision:** All development, code, tests, fixes, documentation and coherent commits remain on `codex/cognitive-development`. Do not merge individual milestones or standalone features into `main`. Integrate the complete project into `main` once only, through one final reviewed PR, after the full project definition of completion and all required acceptance gates pass.

**Authority:** This is the owner's latest explicit instruction and supersedes the earlier 2026-12-06 decision titled “standing milestone publication and main integration” and every older prompt/AGENTS/specification sentence that called for milestone-by-milestone merges. Preserve those earlier entries as historical records; do not continue applying them.

**Execution:** Keep existing PR #8 Draft as the current candidate for the single final integration PR. Continue committing/publishing coherent batches to the development branch and running exact-head tests/CI there. Do not mark PR #8 ready or merge it while any project requirement or acceptance gate remains open. At full completion, update/retitle the one final PR as needed, satisfy exact-head checks, required independent reviews and branch protection, then merge once. No direct push to `main`, no intermediate main PRs, no force-push.

**Current state at decision:** development head before this documentation batch `244bf441dc6bde7c1be9f54bedafd75d78fde682`; `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains open/Draft. The exact-head Windows/security and Android workflows for `244bf441dc6bde7c1be9f54bedafd75d78fde682` passed; evidence is recorded in `docs/TEST_EVIDENCE.md`. The latest code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`.

**Scope boundary:** One final code merge does not authorize a production release, deployment, signing, paid infrastructure, purchases, destructive actions or external submissions; those retain their separate approval gates.


## 2026-12-06 — profile-local encrypted storage is not a rollback anchor

**Finding:** Current `SecurityManager.save_secret` is an encrypted, atomically replaced profile file with an 8 KiB limit and no compare-and-swap writer coordination. The encrypted SQLite store is transactional and protected at rest, but `crypto_backup._zip_payload` backs up both config and data trees and `_restore_plain` restores them. Restoring an older authenticated profile backup can therefore roll back local catalog sequence/digest state together with its profile security metadata.

**Decision:** F2.1 must not treat a sequence stored only in the named-secret store or profile SQLite as rollback-resistant. Use a local encrypted transactional ledger **plus an independent monotonic anchor outside app backups** (hardware-backed counter or independently operated append-only witness, subject to platform feasibility and threat review). If no independent anchor is available, keep dependency release blocked and do not claim rollback resistance.

**Required semantics/tests:** persist both `last_sequence` and `last_payload_sha256`; same-sequence/same-digest is idempotent, same-sequence/different-digest is equivocation and rejected, lower sequence is rollback and rejected, higher sequence advances through a recoverable atomic protocol. Test old profile/database backup restoration, missing/corrupt/stale anchor, concurrent CAS, restart and interrupted updates. This finding is a design gate, not implemented code.


## 2026-12-06 — autonomous continuation with milestone-only owner updates

**Decision:** Continue the agreed development workflow autonomously without routine progress-only messages after small batches. Keep persistent project records current during work. Contact the owner only for a major verified milestone, a genuine blocker that requires owner action/authorization, or final completion. Never ask whether to continue or request repetition of an existing instruction.

**Authority:** This is the owner's latest explicit communication preference and supplements the one-final-main-integration decision above. It does not waive security, checkout, test, review or approval gates.



## 2026-12-06 — do not waive workflow inventory test regression
The Windows CI failure at `9d8761b...` is caused by a brittle test expecting exactly two workflow YAML files after adding a third legitimate bootstrap workflow. Keep the bootstrap workflow; update the test to assert the required Android and Windows workflows exist and are distinct, rather than asserting the directory contains exactly two files. Treat the Windows run as failed until a new exact-head run passes. Packaging did not run; do not claim a Windows artifact for this head.


## 2026-12-06 — workflow inventory test correction

Keep the independent bootstrap workflow. The platform separation test must assert the presence and distinct responsibilities of the Android and Windows build workflows, not require the workflow directory to contain exactly two files. The corrected test passed locally and exact-head Windows and Android CI passed on `b4e35a657fde6a890391ec2df9a02639b75e8fc9`. Do not merge PR #8 or promote an installer release as part of this test-only correction.


## 2026-12-06 — conservative source reconciliation

The PyPI/OSV parser foundation must never label a release clear unless both source queries completed and both returned no advisory IDs. Until OSV alias details are collected and normalized, differing non-empty ID sets remain unknown rather than being guessed as affected or clear. No package acquisition or execution is authorized by this parser alone.


## 2026-12-06 — source evidence parser boundaries

Keep the PyPI/OSV source parser non-executing and transport-injected. Do not treat parsed source data as a trusted catalog until endpoint provenance and retrieval times are captured, redirects and hosts are strictly controlled, advisory aliases are reconciled, the artifact-specific payload is signed, and an independent anti-rollback/equivocation anchor accepts it. Incomplete or conflicting advisory evidence remains unknown. No dependency acquisition or execution is authorized by the parser.

## 2026-12-07 — bounded source-refresh orchestration without remote publication

**Decision:** Add one bounded orchestration entry point that composes existing PyPI/OSV metadata acquisition, alias resolution, catalog signing and anchor acceptance. Keep remote upload, production key custody and execution out of scope. Reject duplicate normalized package/version identities before network access. The transport remains injected and allowlisted; tests use deterministic fake transport.

**Security boundary:** This entry point may retrieve metadata only. It must not download package distributions, install dependencies, execute package/generated code, persist production signing keys or claim that an injected test anchor is a production independent monotonic primitive. Exact-head CI and separate F2.1/F3 operational acceptance remain required.

## 2026-12-07 — independent monotonic-anchor platform feasibility

**Decision:** Do not implement speculative Windows TPM NV or Android StrongBox monotonic-counter adapters. Current platform documentation supports TPM access/key operations and hardware-backed signing keys, but does not establish a portable app-level monotonic-counter/CAS contract. Evaluate a provider-neutral remote atomic-CAS witness, optionally audited through a transparency log such as Rekor, only after provider selection and independent security review. See [ANCHOR_FEASIBILITY.md](ANCHOR_FEASIBILITY.md).

**Boundary:** Rekor is an append-only transparency/audit log, not automatically a linearizable compare-and-set service. Hardware-backed keys do not by themselves prove anti-rollback of application state. F2.1 production anchor remains OPEN; fail closed when no fresh accepted anchor receipt is available.

## 2026-12-07 — Cloudflare Durable Objects + Rekor evaluated as an anchor candidate

**Research result:** Cloudflare SQLite-backed Durable Objects offer a plausible atomic-CAS coordination layer and have a documented Free plan. However, their documented 30-day point-in-time recovery means their database alone is not a monotonic anchor. A viable candidate would pair per-identity Durable Object CAS with independent Rekor inclusion/consistency evidence and external monitors, using a pending/outbox reconciliation protocol. This is not selected or deployed; verify provider/account ownership, free-tier limits, data location, log query/monitoring and security controls first. See docs/ANCHOR_FEASIBILITY.md.


## 2026-12-07 — F3 trust, host preflight and output decisions

- Keep the built-in backend registry empty until a real worker has passed independent review. No project/profile/environment/model-supplied registration.
- Sign envelope schema and key ID with the backend-review payload. Review keys have explicit backend scopes and bounded validity windows.
- Treat source hashing as preflight only; it does not prove loaded-code or VM-image/runtime identity.
- Use a separately operated atomic-CAS anchor for review epochs. A local encrypted database/profile backup is not independent rollback protection.
- Validate worker output without extraction; receipt authentication must come from a separately authenticated host/guest channel. Nonce/SHA-256 alone do not authenticate the sender. Validated output remains untrusted and is never executed by the validator.
- Add read-only Windows Hyper-V/Linux KVM host preflight. Unknown facts fail closed; host capability never implies sandbox availability.
- Keep dependency installation and generated-code execution disabled until VM isolation, authenticated transport, runtime/resource/network enforcement, adversarial tests and independent review pass.


## 2026-12-07 — worker-channel authentication decision

- Use Hyper-V sockets (exact VM ID + dedicated Service ID) for Windows and AF_VSOCK (exact CID + dedicated port) for Linux only as transports; never infer cryptographic peer identity from an address alone.
- Before accepting a guest public key, require an application-level HMAC-SHA-256 proof using a host-generated one-time 256-bit session secret delivered only to the dedicated guest agent over the targeted channel. Bind the proof to run ID, nonce, manifest, image/policy, transport and channel transcript.
- The guest agent uses an ephemeral Ed25519 key to sign the final output receipt. The build process runs as a separate identity and cannot access the agent key, memory or IPC.
- The host atomically consumes the nonce before output publication and validates the signed receipt plus archive. No replay ledger, transport adapter or VM lifecycle broker is implemented yet.
- Keep all secrets memory-only; Python-level reference deletion is not a guarantee of secure zeroization. Use platform-backed key handles/zeroization where available.


## 2026-12-07 — F3 source measurement and worker-run replay

- Windows source measurement uses CreateFileW with OPEN_REPARSE_POINT, no write/delete sharing during measurement, file identity recheck and hard-link/reparse/device rejection. Only top-level Windows source files are supported; nested paths fail closed. POSIX uses no-follow directory-relative opens.
- A validated output receipt consumes a one-use nonce through an injected atomic compare-and-set protocol before publication. Exact replay is idempotently recognized but must not trigger a second publication; different receipts under the same nonce fail closed.
- No production replay-anchor adapter or artifact-publication journal is implemented. The protocol and fake tests are not independent anti-replay protection.


## 2026-12-07 — atomic worker publication journal

**Decision:** Keep nonce consumption and publication progress in one independently operated linearizable CAS record keyed by the run nonce hash. The monotonic states are `consumed`, `publishing`, and `published`; each binds the same run, manifest, receipt and archive digests, plus a deterministic artifact ID and final verified SHA-256.

Exact retries are idempotent; a different receipt, artifact ID or published digest fails closed. A publisher may move to `published` only after exclusive no-overwrite creation and independent byte-hash verification. Lost responses are reconciled from the exact CAS state. Do not treat a local SQLite/profile journal or test double as an independent anti-replay/publication anchor.


## 2026-12-07 — inert worker-output quarantine publication

- Add a POSIX-only host publisher prototype for authenticated worker ZIP bytes. It must never extract or execute the archive. The final artifact name is deterministic from the one-use nonce and signed archive digest.
- Require an existing current-user-owned directory with group/other permissions removed; open every path component with `O_NOFOLLOW` and directory-relative APIs. Require exclusive pending-file creation, fsync, atomic no-overwrite publication, final no-follow re-open/hash, and journal completion only after verification.
- Exact retries reconcile bytes; conflicts, symlinks, unexplained hard links and partial pending files fail closed. A fully written pending file and the hard-link-before-unlink crash window can be reconciled.
- This prototype deliberately rejects Windows until a native `CreateFileW` handle-based implementation is reviewed. The injected CAS anchor remains a protocol, not a production independent store. Do not enable worker execution, dependency installation or app delivery integration until F3 acceptance.


## 2026-12-07 — quarantine publisher platform-specific tests

Keep POSIX directory-descriptor/hard-link publisher tests off Windows runners. A dedicated Windows-only regression verifies the current implementation refuses use until a native reviewed CreateFileW implementation exists. This is fail-closed guard coverage, not Windows publisher acceptance.


## 2026-12-07 — POSIX quarantine prototype exact-head validation

- The POSIX no-follow/no-overwrite writer remains a prototype and fails closed on Windows. POSIX tests skip on Windows; a dedicated Windows-only guard test verifies this boundary.
- Exact-head Windows/Android CI for `734e1c2` passed; artifact hashes are recorded in `docs/TEST_EVIDENCE.md`.
- This does not authorize execution or mark F3 accepted. Production independent CAS, native Windows publisher, real VM/transport and independent review remain required.


## 2026-12-07 — no automatic redirect for credential-bearing Groq calls

The Groq adapter must set `allow_redirects=False` and reject 3xx responses before parsing them. A bearer credential must never be automatically replayed to a redirect target, including a same-host path redirect. Logs must not include the Location header or secret. Keep this invariant covered by redirect-status tests.


## 2026-12-07 — anchor conformance and CAS concurrency decision

Adopt the provider-neutral contract in `docs/F3_ANCHOR_PROVIDER_CONFORMANCE.md`. A production anchor must provide globally linearizable exact-record CAS, durability before acknowledgement, strong read-after-write, non-expiring replay tombstones, anti-rollback-aware recovery, host-only authenticated access and auditable administrative changes. An in-memory fake or encrypted local SQLite database does not satisfy these requirements. No paid provider is selected or deployed without owner authorization.

Concurrency tests now demonstrate that the local state-transition algorithms handle simultaneous exact retries and reject competing receipts/equivocating same-epoch attestations when backed by a thread-safe CAS test double. This is not provider durability or production linearizability evidence.


## 2026-12-07 — Windows host quarantine and workflow-run retention

- Add a native Windows quarantine publisher as a host-side, non-executing prototype. Require a local fixed drive, no-follow directory handles, protected owner-only DACLs, exact pending/final byte verification and atomic no-replace write-through rename. Do not treat it as a worker sandbox or F3 acceptance.
- Keep dependency installation and generated-code execution disabled until a real VM isolation backend, authenticated transport, independent production CAS, measured network/resource controls and independent security review pass.
- Extend workflow cleanup to the exact-development-checkout bootstrap workflow. Preserve the latest green evidence, latest completed non-success diagnostic and unfinished active runs for Windows, Android and development-branch bootstrap; delete older completed duplicates and retired security-workflow runs. Do not touch other branches/workflows or active runs.
- For retention only, an in-progress run may replace the older green baseline after all required build/test/security jobs are complete and successful. This is an in-memory selection rule, not a change to GitHub's actual run conclusion.


## 2026-12-07 — validate worker archive bytes before reserving publication

The Windows publisher must verify that the supplied archive is a bytes object whose exact length and SHA-256 match the authenticated output receipt before opening the quarantine root or calling the publication anchor. A bad caller-supplied buffer must not consume a one-use nonce or leave a pending artifact. Add a regression that calls the Windows implementation directly on non-Windows and proves the anchor remains empty; keep all actual Windows API integration tests on the Windows runner.


## 2026-12-07 — keep production anchor approval separate from test conformance

The reusable provider-neutral conformance harness and persistent SQLite test adapter improve repeatable protocol testing, but do not qualify a production anchor. Require provider-specific signed receipts, independent monotonic witness, monitoring and rollback-recovery evidence. Do not select or deploy a vendor, create credentials or enable billing without owner approval and independent review.
## 2026-12-07 — require 32 independent clients in anchor CAS conformance

The provider-neutral harness must test at least 32 independently constructed clients racing conflicting state replacements for one nonce, not merely 32 threads sharing one client object or a two-client race. The SQLite test adapter must also reject any mismatch between the CAS key and the nonce embedded in the expected/replacement state. This remains test-protocol evidence only; production signatures, sequence receipts, independent witness and rollback/monitor tests are separate gates.


## 2026-12-07 — require provider-signed worker-run transition receipts

Every production worker-run anchor mutation must return a provider-signed immutable receipt. The Ed25519 statement binds a separately pinned provider identity and namespace, per-nonce sequence, exact previous-record digest, complete new record/digest, transition digest and issue time. The client verifies a complete `consumed → publishing → published` chain and enforces key scope, rotation/revocation and historical issue-time validity.

This provider receipt is distinct from the guest's signed output receipt. It authenticates a provider statement only; it does not prove independent operation, durable/linearizable CAS or rollback resistance. Require a separately operated monotonic witness/monitor and real-provider conformance/recovery evidence. No provider, account, credential or paid service is selected or deployed without owner approval and independent review.

## 2026-12-07 — provider-signed adapter conformance semantics

A production worker-run anchor client must return the exact provider-signed immutable receipt for every successful CAS mutation and for an exact idempotent retry; a conflicting CAS returns no success receipt. The reusable test helper verifies the complete per-nonce receipt chain, 32-client reservation contention and lost-response reconciliation. Its SQLite signer is test-only and cannot qualify production independence, durability or anti-rollback. Keep provider selection/deployment separate and do not enable worker execution until a real service passes operational conformance and an independent witness/recovery review.

## 2026-12-07 — CI run retention semantics

The workflow cleanup policy is a **six-run completed-evidence window**, not a requirement to retain exactly six runs:
- Keep the newest green run for each required workflow (Windows, Android and exact-checkout bootstrap).
- Never delete an active run; active runs may temporarily make the retained total exceed six.
- Fill remaining slots up to six with the newest completed non-success runs across the required workflows.
- Scope cleanup strictly to this repository's `codex/cognitive-development` runs. Fork runs, other branches and unrelated workflows are outside its ownership.
- If fewer than six useful runs exist, retain fewer rather than preserving unnecessary duplicates.

The Windows test failure on commit `1aee2a7` was a stale assertion that expected only one diagnostic per platform. Commit `4d627b6` corrected that expectation; the production retention behavior was not relaxed.


## 2026-12-07 — F3 source measurement test hardening and bootstrap trigger scope

- Added a deterministic test that caller-supplied maximum source size is enforced before backend acceptance.
- Added a Windows-specific regression that rejects a hard-linked source file. Hosted Windows full suite passed with the additional tests; no skip-count increase.
- Expanded bootstrap trigger paths to include source, tests, Android, browser extension, relay, scripts/tools, installer and project build/dependency configuration. This is required so the exact local checkout can be recreated after code-only commits, not only after handoff edits.
- No runtime backend activation or production provider selection was authorized. Keep the existing fail-closed F3 boundary.


## 2026-12-08 — T0/S0 contract boundaries

- T0 provider records and zero-cost eligibility remain offline and non-executing. A capability is eligible only with explicit `verified_zero` state, current bounded cost evidence and any required active, matching, unexpired, non-trial, non-promotional, non-card-required quota grant. Unknown/paid cost, stale evidence and automatic paid fallback are rejected. T1 must verify official provenance/terms before any provider is considered for live use; T2 owns ranking/quota accounting.
- S0 is a typed adapter/validation layer over existing read-workflow, mixed-DAG and SQLite desktop-run receipts, not a second orchestrator. It never stores raw tool arguments/results. Side-effect steps require approval and receipt/artifact verification; missing or uncertain write receipts block safe recovery; unverified runs require reconciliation; a completed task needs terminal receipts; goal success needs digest-bound evidence for every success criterion. Any continuation still uses existing recovery and fresh-approval paths.
- The 13-case baseline measures contract-safety semantics only, not natural-language or model reasoning quality. Runtime wiring and live provider discovery are separate future gates.


## 2026-12-08 — T1 provenance and repository trust boundary

- Provider source trust is anchored to an explicit exact-host allowlist; subdomains must be listed individually. Source URLs must be HTTPS, credential/query/fragment-free, use the standard HTTPS port, remain within the approved host set across at most five redirects, and have a supported MIME type, bounded size, valid SHA-256 metadata and fresh retrieval timestamp. No page body is treated as instructions or executed.
- Provider provenance requires official documentation, privacy, terms/license and pricing/quota observations as applicable. A zero-cost price claim remains ineligible until T0's fresh verified-zero cost evidence and grant policy pass.
- GitHub repository metadata is accepted only for an exact allowlisted owner/repository, pinned immutable revision, approved license, verified owner/revision, dependency-lock hash and resource/freshness bounds. This does not authorize code download, installation or execution; F3 remains independent and closed.
- T1 validation is only a trust-boundary foundation. Dynamic read-only discovery/fetching and provider search remain open; do not mark T1 accepted.


## 2026-12-08 — Read-only fetcher boundary

- A source fetch is a known-URL, anonymous HTTPS GET only. The fetcher disables environment proxy/netrc use, auth, cookies and client certificates; keeps TLS verification enabled; disables automatic redirects; validates each redirect against the exact publisher host allowlist; limits redirects to five; bounds MIME and response bytes; checks declared versus streamed length; and stores only response metadata plus SHA-256. It never parses page text as instructions or executes it.
- Repository provenance is metadata-only: exact owner/repository allowlist, pinned commit SHA, approved license, owner/revision verification, bounded resource size/freshness and dependency-lock SHA-256 tied to the same revision. No source repository is cloned, installed or executed.
- This is not dynamic search. A future read-only search adapter must return candidate URLs that pass the same trust gate; do not broaden host trust or follow arbitrary redirects.


## 2026-12-08 — URL-only search result boundary

- Discovery adapters may return candidate URLs only. Search titles, snippets, page bodies and model-generated instructions are not accepted by `ReadOnlySourceDiscovery`; candidates are deduplicated and checked against exact publisher host allowlists before any fetch. A concrete search backend must itself be read-only and is not yet wired.

## 2026-12-08 — Owner-configured SearXNG adapter and S1 task-contract binding

- SearXNG is implemented as a URL-only read-only search adapter, not as an approved public search service. The endpoint and exact hostname must be supplied by owner-controlled configuration; no public instance or paid fallback is selected. Queries may be forwarded to upstream engines, so private/credential-bearing text is out of scope. JSON disabled, redirects, unexpected hosts, malformed/oversized responses and unsafe content types fail closed.
- Search output is untrusted candidate URLs only. `ReadOnlySourceDiscovery` still performs publisher/terms-domain checks before the existing bounded fetcher retrieves a source. Titles, snippets and page bodies never become planner instructions.
- The S1 contract is a validation projection over existing read and mixed-DAG workflows. SQLite receipts and encrypted resume payloads remain authoritative; no second executor or parallel persistence system is introduced. Unverified runs and pending/unknown write receipts block replanning. Goal completion is not claimed from receipt state alone; durable digest-bound criterion evidence remains an open gate.

## 2026-12-10 — Compile bounded repeats, do not add a loop executor
Repeat is a fixed integer 1–3 only for the existing app read allowlist; the five-read cap includes expanded iterations. Unique per-iteration IDs, serial success dependencies and final-iteration dependency remapping appear in the approved normalized graph. Reject collisions, cycles, invalid counts and contradictory completed receipts. Checkpoint acknowledgment must be exactly true when a persistence callback is provided; failure stops dispatch, and controller marks unverified. Output length cap does not terminate the workflow. General conditional loops and persistent goal evidence remain separate gates.

## S1 — Preserve unauthenticated ciphertext

An invalid tag may indicate a key mismatch. Never infer corruption from a generic decryption error. Offer a local stop only after both supported AAD checks specifically fail with InvalidTag, and bind approval to the exact opaque bytes and ledger snapshot. The stopped record is not a backup or a way to resume execution. Normal privacy deletion policies still apply.

## 2026-12-14 — Quarantine is distinct from repairing a ledger
A valid receipt chain can disagree with the local step table after interruption. Certifying either projection or automatically rebuilding it could hide tampering. Require matching goal, plan, run state, step numbering and tools before offering a state-only stop. Bind the confirmation to the reason and exact evidence. Leave ordinary reads and finalization strict.

### Historical evidence and local quota
Reconstruct a candidate goal solely for checking the authenticated v3 envelope. Keep live display approval checks separate. A newer unavailable result hides earlier success. Never expose the stored goal in history. Whole-profile rollback remains out of scope.

Use a single encrypted transaction for the grant balance and opaque request digest. A crash after reservation conservatively consumes the allowance. Never retry an uncertain submission or increase a remaining grant from a stale snapshot. The reservation model assumes trusted reviewed descriptors and unique grant IDs. It does not synchronize balances across devices.

### T2 — Rechecking sources
Matching the reviewed snapshot never renews a price or a grant. Changed sources require review. The source checker caps external attempts at three per selection, checks at most six sources per offer and backs off for 60 seconds on a failed or changed source. These are local policy defaults. The controller must reuse a router for its profile and supply current consent. The offline API remains separate for offline accounting. No HTTP call holds a database lock.

### CI — Download verification
Check the archive digest on the hosted runner and rehash extracted files against original output. Use immutable upload IDs and the pinned download action. Runtime downloads from this workspace are independently subject to network policy.

### T2 — Authoritative balance and alternative discovery
A trusted adapter must bind an external quota reading to the exact grant, provider, capability and unit. Limit age to 60 seconds and recheck inside the transaction. A decrease constrains subsequent local accounting even when the current request cannot fit. An increase cannot replenish the same grant ID. Offline accounting alone grants no external authority.

A separate controller approval permits one public pricing search for an explicitly trusted publisher. The query uses a fixed category and the approved publisher domain. Up to three URL results may be checked. Page content, snippets, account information, task arguments and request tokens never supply search terms. A discovered pricing page is a review candidate only. It cannot register or execute an offer.

### T3 — Translation API
Use the documented api-free.deepl.com host only. Bind credentials to the reviewed allowance and encrypted profile. Check exact source evidence and authenticated quota before the one permitted POST. Use a stable request ID, reserve before submitting, and never retry uncertain delivery. Output is plain data. Scope is explicit Arabic/English pairs with no auto-detection or tool dispatch.

## 2026-12-14 — T3 draft review and translation setup

Bind ChatGPT insertion to the reviewed frame, pairing epoch, document, focused editor and selection for at most 15 seconds. Reject stale requests without fallback or automatic replay. Provision a reviewed translation grant separately from submission using atomic create-only encrypted storage.

## 2026-12-14 — T4 translation file delivery

Use generated names and same-directory hard links for create-only publication after readback and a fresh session check. Fail on unsupported filesystems. No export by default.

## 2026-12-14 — Windows installer lookup

Use the read-only GitHub Actions REST listing for the current run and exact upload ID. Keep archive digest and installer readback mandatory even when reruns have identical artifact names.

## 2026-12-14 — T4 local document conversion

Offer offline text conversion through an empty owner-controlled editor. Keep generated packages limited to a document, content types and an internal relationship. Require explicit unencrypted export. No third-party runtime dependency.

## 2026-12-14 — Bounded installer lookup

Wait for exact non-expired ID in the current run before invoking the pinned downloader. Never fall back to a name match.

## 2026-12-14 — Generated image delivery

Reject unrecognized PNG chunks and decode only bounded pixel data. Show both hashes because the reviewed output excludes metadata. Do not infer prompt suitability from format checks.

## 2026-12-14 — Local image generation controller

Accept only a trusted preloaded local generator and policy. Never install from discovery. Require explicit single-image safety flags in the pipeline adapter. Keep quota debits after cancellation.

## 2026-12-14 — Multilingual passage retrieval

Compare lexical and local semantic retrieval with identical passage prefixes and candidate groups. Require pinned data hashes. Abort on model errors. Preserve candidate eligibility and avoid new disclosures through stemming.

## 2026-12-14 — Direct Word requests and recovery

Parse only an anchored conversion request with a clear body separator before attachment or upload routing. Preserve literal body content. Require a separate save decision. Allow manual retry after failure and disable repeat writes after success.

## 2026-12-14 — S3 profile reminders

Keep profile-local reminders independent of external action scheduling. Store one pending occurrence and consumed count per schedule. Coalesce missed intervals. Compare the displayed occurrence on acknowledgment. No automatic external writes.

## 2026-12-14 — S3 local count reports

Sample scheduled rule flags and due ordinary reminder counts in the same transaction after processing ordinary reminders. Exclude report rows from counts. Keep one measurement per schedule and distinguish scheduled time from actual sampling.

## 2026-12-14 — S3 selected file monitoring

Bind each monitor to one selected path and compare size and modification time only. Reject linked paths. Distinguish unavailable from deleted. No directory traversal or content reads.

## 2026-12-14 — Android artifact visibility

Use read-only Actions listing and bounded waits for Android uploads. Never substitute another attempt by name. Keep signing conditions and digest checks unchanged.

## 2026-12-14 — S3 scheduled local text search

Separate local search from metadata monitoring. Require explicit approval for a file identity and literal phrase. Report line numbers and digest without persisting source lines. Defer excess searches without spending their occurrence.

## 2026-12-14 — File consent after restore

Treat backup portability separately from local file consent. Strip file bindings from snapshots and again before restoration. Keep paused schedule metadata and require fresh selection via Add.

## 2026-12-14 — Direct local reminders

Reserve explicit relative reminder prefixes before upload and chat dispatch. Bind confirmation to the exact draft, session and encrypted profile generation. Store only a plain reminder using the existing scheduler. Resolve the offset at the due instant to handle changes in daylight saving time.

## 2026-12-14 — Skipped schedule occurrences

Increment the skipped count in the same transaction that consumes the latest due occurrence. Preserve pending notices on silent checks. Avoid reconstructing missed events from ambiguous historical totals. Reject ambiguous durations and revalidate the composer identity and dictation state before saving.

## 2026-12-14 — Reminder recovery after live restore

A live restore can replace a database without changing the unlock generation. Bind reminder operations to the encrypted store instance and its restore generation under the existing store lock. Allow the sidebar to reopen within the same unlock generation. Skip reserved database staging names at the profile roots on import and export. Preserve similarly named attachments.

## 2026-12-14 — Installed Windows recovery check

The installed recovery diagnostic runs before normal application startup with temporary data and configuration paths. It accepts no external profile or file path. The installer can stop a running copy by image name, so the installation script requires GitHub-hosted Windows and refuses an existing application process. Use the verified download and compare the installed EXE with the build on the same runner.

## 2026-12-14 — Windows profile preservation

Run installation on a fresh hosted Windows machine because prior tests can populate application data directories. Require an empty profile, pass the artifact ID and both SHA-256 digests from the build, and retain the previous green run while reinstall checks are pending. Keep random synthetic credentials and the hash manifest in runner temporary storage outside the profile. The source probe checks hashes before unlock and refreshes them after close because encryption can change stored bytes.

## 2026-12-14 — Windows 5.2 upgrade coverage

No published 5.2 installer was available. Rebuild commit 001415df844579bb4a8e5e4365745ae475480396 using current build dependencies on a disposable hosted Windows runner with read-only repository permissions. Install only the verified current build over that installation. Keep the historical package local to the runner. Use separate source processes for synthetic profile creation and migration to avoid mixing module versions.

## 2026-12-14 — Android offline navigation and pairing drafts

Keep the stored Android pairing separate from the editable draft. Changing an address clears its draft token. Editing a pending manual verification invalidates its callback. Disable address autofill and saved state. Require named instrumentation completions in addition to adb process success and omit raw device output from the verification report.

## 2026-12-14 — Android pinned TLS recovery

Use adb reverse only on the disposable hosted emulator. The read-only fixture listens on loopback and returns synthetic data with no remote controls. Pass the generated public certificate digest to instrumentation and remove the forwarding rule on exit. Keep the last transient HTTP status for caller classification without echoing server content.

## 2026-12-15 — Android pairing lifecycle

Disconnect retains saved credentials and disables automatic reconnect. Forget requires explicit confirmation, invalidates current callbacks, clears local pairing state and reports a preferences commit failure. Desktop token revocation and cancellation of already delivered work are separate actions.

## 2026-12-15 — Bilingual message round trip

Use a separate loopback port and temporary identity for the message server so its event queue cannot affect reconnect tests. The real server handles TLS, request identifiers, queuing and event delivery. The handler accepts a single test phrase. Clear a delivered draft only when both content and revision still match.

## 2026-12-15 — Android ZIP transfer

Discard stale picker results and require a new selection after reconnection. Hash the test upload without extracting it to keep archive processing outside the transport test.

## 2026-12-15 — Android dictation delivery and expiry

Measure dictation expiry from upload start using elapsedRealtime so deep sleep counts. Check expiry again before applying a transcript to prevent a delayed callback changing the draft.

## 2026-12-15 — Browser bridge recovery

Poll via JSON POST to carry extension Origin on Chromium. Preserve legacy GET on endpoint absence only. Validate the extension origin and token on both methods. Keep Chromium in a separate read-only hosted job with a disposable browser profile.

## 2026-12-15 — Multilingual embedding evaluation

Keep 0.75 unchanged. The MiniLM sample suggests high abstention, but dropping the threshold can introduce irrelevant notes. Calibration requires separate judged examples and model-specific evaluation.

## 2026-12-15 — Arabic threshold evaluation

Do not deploy the QRCD training threshold. It accepted 8 of 10 negative development examples. This specialized reading comprehension task only approximates note relevance.

## 2026-12-16 — Bounded recurring chat reminders

Reuse encrypted schedules and fixed 24 or 168 hour intervals. Start after the first interval and require a count from 2 through 365. Keep the label literal and revalidate the session and composer after confirmation.

## 2026-12-16 — Local calendar reminders

Resolve the requested calendar date with the system time zone. Require exactly one round-tripping timestamp before and after confirmation. Reject gaps, overlaps and changed instants. Persist the confirmed instant and offset.

## 2026-12-16 — Desktop text recovery

Retain the pending operation ID across edits but invalidate permission to clear the draft on every edit, including a replacement with identical content. Release only the failed receipt constructor’s reference to allow an immediate retry.

## 2026-12-16 — Android desktop receipt verification

Keep one manual review per pending operation. Losing foreground dismisses the review without clearing the operation. Resume queries the same ID. The test server accepts only a fixed synthetic draft and has no real input handler.

## 2026-12-17 — Staged Android downloads

Use private temporary storage with delete-on-close for downloads. A complete network transfer and unchanged listed size precede provider writes. Android may still create an empty picker entry, and a provider failure during the final copy can leave partial bytes. Source metadata checks cannot guarantee an immutable snapshot.
