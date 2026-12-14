# Autonomous Software Factory — Sandbox Design

**Status:** F0–F2.1 inert implementation foundations exist in the development branch; F3 isolation is not implemented or accepted. This document remains the architecture and security-acceptance specification.  
**Repository:** `maenish-ai/YourAssistantAgent`  
**Design baseline:** `b92350b02ad0271ab0fc11a8ddbe2b5a6099fb67`  
**Owner:** Autonomous Software Factory workstream, supervised by the central project integrator.

## 1. Purpose and current boundary

The V3.0 objective is to turn a natural-language software request into a reviewed project, generated source, tested build and verifiable deliverable. The current implementation does not yet provide that end-to-end factory.

Verified current building blocks:

- `src/yaa_lite/factory/source_archive.py` accepts an explicit mapping of paths to bytes and creates a deterministic, bounded ZIP. It checks portable paths, size/file-count limits, Git metadata, common credential filenames and selected high-confidence token patterns.
- That ZIP utility does **not** discover a project on disk, generate source, resolve dependencies, execute build scripts, run tests, isolate processes or produce EXE/APK artifacts.
- `src/yaa_lite/remote/file_action_graph.py` and `remote/files.py` provide a separate, owner-approved allowlist for bounded file operations. They are not a code-execution engine or a sandbox.
- `SecurityManager` provides an encrypted named-secret primitive. Build workers must not receive the app master key or provider credentials.

The source archive is an inert packaging primitive, not evidence that the software factory exists.

## 2. Security principles and threat model

Treat all of the following as untrusted: natural-language requirements, model plans, generated source, templates, archives, dependency metadata, package install hooks, compiler output and build artifacts.

Required principles:

1. **Fail closed.** If an approved isolation backend is unavailable or its health/capability checks fail, project execution and building remain disabled. Never silently fall back to a normal host subprocess.
2. **No model-authored shell.** Model output may select a reviewed template, target and fixed build profile. It must never supply an arbitrary shell command, executable path, environment variable or host path.
3. **No host credentials.** Do not mount the user's profile, application configuration, SecurityManager files, API keys, SSH keys, browser data, cloud tokens or signing keys into a worker.
4. **Least privilege.** Workers run as an unprivileged identity with a minimal read-only source mount and a dedicated writable temporary/output area.
5. **Network denied by default.** Builds are offline by default. If dependency retrieval is required, use a separately approved fetch stage, curated registries, content-addressed cache and locked hashes. A build worker must not receive unrestricted internet access.
6. **Ephemeral execution.** Each build gets a fresh workspace and disposable worker. Remove the worker and temporary state after artifact export or failure.
7. **Owner control.** Planning and source preview are distinct from execution. Require explicit approval before dependency retrieval, build/test execution, network access expansion or export to a user-selected destination.
8. **Evidence over claims.** Record exact manifest/template/lockfile/worker-image digests, fixed build profile, test outcomes and artifact SHA-256. A successful process exit alone is not acceptance.

### Threats to mitigate

- Prompt injection embedded in requirements, source comments, documentation or dependency metadata.
- Path traversal, symlink/hardlink escape, Windows device names, alternate data streams and case/Unicode path collisions.
- Malicious package install hooks, compiler plugins, build scripts and transitive dependencies.
- Credential discovery, environment leakage, network exfiltration and access to unrelated user files.
- ZIP bombs, decompression bombs, fork/process bombs, disk exhaustion, memory exhaustion and runaway builds.
- Artifact substitution, stale output reuse, ambiguous publication and replay of uncertain writes.

## 3. Proposed architecture

Use explicit interfaces; keep planning, generation, dependency acquisition, execution and delivery as separate stages.

| Component | Responsibility | Must not do |
| --- | --- | --- |
| Requirements intake | Normalize request, target platform, stack, deliverables and constraints | Execute or install anything |
| Plan validator | Validate a strict project manifest and approved template/profile IDs | Accept arbitrary commands or paths |
| Template generator | Render reviewed, versioned templates into a staging tree | Execute generated files |
| Dependency planner | Produce a pinned lockfile and dependency/SBOM report | Install packages on the host |
| Artifact scanner | Scan source, lockfiles and dependency metadata | Treat heuristic secret scanning as exhaustive |
| Sandbox broker | Select a supported isolated worker and enforce quotas/policy | Fall back to the app process |
| Worker backend | Run only fixed build/test profiles in an ephemeral isolated environment | Access user profile, app secrets or unrestricted host filesystem |
| Result verifier | Validate output tree, file types, sizes, hashes and test evidence | Trust worker-reported paths without revalidation |
| Artifact publisher | Copy approved artifacts to the user's selected destination | Overwrite existing files without a separate explicit approval |

### 3.1 Strict project manifest

Define a versioned JSON manifest with a closed schema and reject unknown keys. Initial fields should be limited to:

- schema version and project identifier;
- reviewed template ID and pinned template version/digest;
- target platform(s) and runtime/SDK profile IDs;
- declared source files and bounded generation options;
- dependency declarations plus a generated, hash-pinned lockfile;
- fixed build/test profile IDs from a repository-owned allowlist;
- requested output kinds and bounded resource/network policy identifiers.

Do not include arbitrary command strings, arbitrary executable paths, arbitrary environment variables, secrets, host absolute paths or free-form permission grants. Resolve all file paths beneath a dedicated staging root after canonicalization. Reject symlinks, hardlinks, path escapes, device names, alternate data streams, case-insensitive collisions and Unicode-normalization collisions.

### 3.2 Generation and dependency handling

- Begin with a small, reviewed set of templates and supported stacks. Unknown stacks return a clear unsupported result; do not improvise an unreviewed build pipeline.
- Render source deterministically where possible and show a file/change summary before execution.
- Generate lockfiles with exact versions and hashes. Reject floating versions for release builds.
- Prefer a trusted local cache. When retrieval is necessary, use a separate fetcher with approved registries, strict time/size limits, TLS validation, hash verification and malware/vulnerability/license checks.
- Never run package install hooks on the host. Dependency preparation and builds occur only in the isolated worker.
- Produce an SBOM and record unresolved advisories; policy determines whether a finding blocks the build.

### 3.3 Isolation backend contract

Define a backend contract such as:

- capability discovery: isolation strength, supported target profiles, network mode and resource controls;
- create disposable worker from a pinned, verified image;
- mount a read-only source snapshot and a dedicated writable output directory;
- execute a repository-owned build profile using an argument array (never shell interpolation);
- enforce wall-clock, CPU, memory, process-count, disk, file-count, output-size and log-size limits;
- expose bounded progress and cancellation;
- collect only declared outputs and a structured result;
- destroy the worker and confirm cleanup.

**Important:** a child process, Python subprocess, working directory restriction or Windows Job Object by itself is not a security sandbox. Job Objects can enforce selected resource limits but do not provide complete filesystem/network isolation. A platform backend must use a separately validated OS isolation boundary, such as a disposable VM/Windows Sandbox or a hardened rootless Linux container with namespaces, seccomp and an appropriate mandatory-access-control policy. The exact backend and supported host versions require a separate implementation and security review. If the host cannot provide the required boundary, return `sandbox_unavailable` and do not execute.

For cross-platform outputs, use target-specific workers: for example, an isolated Windows worker for Windows packaging and a pinned Linux/Android SDK worker for Android packaging. Do not assume one container can safely or correctly build every target.

### 3.4 Network and secret policy

- Default worker network mode: `none`.
- If dependencies must be fetched, retrieve them before the build into a verified cache; the build worker consumes the cache offline.
- Any exceptional network-enabled build requires a separate owner approval, domain/port allowlist, egress byte/time limits and recorded policy ID.
- Never pass provider API keys, app unlock material, SSH credentials, signing keys or cloud credentials to build workers.
- Production signing is a separate release-stage operation with explicit owner authorization and protected signing infrastructure. Normal build workers produce unsigned artifacts.

### 3.5 Artifact verification and delivery

Before an artifact leaves the worker:

- enumerate outputs from the declared output directory only;
- reject symlinks, special files, path escapes, unexpected file types and undeclared outputs;
- enforce per-file and aggregate size/count limits;
- scan artifacts and metadata, compute SHA-256 and create a provenance record;
- bind the result to the manifest digest, source/template digest, dependency-lock digest, worker-image digest, build-profile ID and test report;
- publish to a staging destination without overwrite; verify the published bytes and identity;
- request a separate approval for any overwrite, installation, deployment or signing operation.

If a worker or publication step ends ambiguously, mark the run `unknown`, preserve evidence and require reconciliation. Never automatically replay a possibly completed write.

## 4. Run lifecycle and persistent evidence

Recommended states:

`draft → validated → awaiting_approval → approved → generating → dependencies_ready → building → testing → verifying → artifact_ready → delivered`

Terminal/exception states include `rejected`, `cancelled`, `failed`, `sandbox_unavailable` and `unknown`.

Persist only the minimum required run metadata. Keep sensitive arguments out of plaintext logs; do not store credentials in the manifest. If resumable payloads are needed, bind encrypted data to the run and manifest digest using authenticated encryption. Resume must revalidate the manifest, workspace identity and completed artifact evidence and obtain fresh approval before any new execution.

## 5. Test and security acceptance plan

The test suite must include:

- schema rejection: unknown fields, wrong types, duplicate IDs, invalid target/profile IDs and oversized manifests;
- path rejection: absolute paths, traversal, symlinks, hardlinks, device names, ADS, case/Unicode collisions and nested archive escapes;
- archive/dependency controls: ZIP bombs, excessive entries, unpinned dependencies, hash mismatch, malicious metadata and install-hook attempts;
- isolation: worker cannot read user files, app config, browser profile, environment secrets, host sockets or signing material;
- network: offline default, denied egress, allowlist enforcement, DNS rebinding resistance and bounded transfer;
- resource exhaustion: timeout, memory/CPU/disk/process/file/log limits and reliable worker destruction;
- cancellation and uncertain completion: no automatic replay of ambiguous build or publication operations;
- artifact integrity: undeclared output rejection, tampering, hash mismatch, oversized output and safe no-overwrite export;
- regression: existing Windows, Android, provider, file-action and encrypted-secret functionality remains intact.

Use a fake backend for deterministic unit tests. Run adversarial integration tests only inside the actual isolated worker; never run a hostile fixture directly on the CI host. A green unit suite does not replace an independent sandbox escape review.

## 6. Incremental implementation gates

| Gate | Deliverable | Acceptance condition |
| --- | --- | --- |
| F0 — contract | Manifest schema, state model, threat model and backend protocol | Closed schema tests; no execution path |
| F1 — generation | Versioned reviewed templates and deterministic staging generator | Golden-tree tests; traversal/collision tests; no code execution |
| F2 — dependencies | Lockfile, cache, SBOM and vulnerability/license policy | Hash mismatch and malicious metadata tests; no host installation |
| F3 — sandbox | One supported, independently reviewed worker backend | Isolation tests prove host files/secrets/network are inaccessible; fail-closed behavior |
| F4 — orchestration | Approval, cancellation, limits, logs, retries and uncertain-state recovery | End-to-end tests on disposable worker; no duplicate publication |
| F5 — delivery | Verified ZIP/EXE/APK artifacts, provenance and safe export | Artifact digest verification and owner-approved delivery |
| F6 — platform UX | Progress, review, approval and error states on Windows/Android | Physical-device acceptance and accessibility/localization checks |

No gate is complete merely because its interface or documentation exists. Do not enable arbitrary project execution until F3 has passed its security acceptance.

## 7. Immediate next engineering slice

The earlier F0-only proposal below is historical and has been superseded by the F0–F2.1 implementation checkpoints recorded later in this document and in `SESSION_HANDOFF.md`.

Current next gates are production publisher/refresh operations, protected root/signer custody and a genuine independent monotonic anti-rollback anchor. F3 remains a separate mandatory OS-isolation implementation and independent security-review gate. Keep the execution backend unavailable and fail closed until those gates are accepted.

**Current decision:** F0–F2.1 development foundations are implemented, but the software factory remains **OPEN / NOT ACCEPTED**; F3–F6 and production acceptance remain incomplete.

## F0–F2 implementation checkpoint — 2026-12-04

The following inert software-factory slices are included in the current development candidate:

- **F0:** closed schema-versioned manifest, exact source/dependency pins and hashes, fixed target/runtime/build/resource/network profiles, portable-path and credential-name checks, bounded inputs, explicit state transitions and a narrow backend protocol. The default backend remains unavailable and fails closed unless a future backend proves reviewed VM/hardened-container isolation, offline networking and enforced resource limits.
- **F1:** one built-in, versioned python_cli Windows template. Generation verifies the exact template digest and manifest path/hash/size set, then emits a deterministic in-memory source ZIP with provenance. No files are written and no generated source is executed.
- **F2:** deterministic manifest-bound dependency lock, bounded in-memory SHA-256 cache verification and SPDX 2.3 output. Without a verified signed catalog, registry/license/advisory metadata remains NOASSERTION and non-empty dependency sets are blocked. With a verified catalog, release additionally requires exact lock digest matching, a caller-supplied non-empty SPDX LicensePolicy allowlist and clear, fresh advisory status.

No network access, dependency download/extraction/installation, subprocess, project build, generated-code execution or artifact delivery is enabled. F2.1 now has a signed-catalog verifier core and explicit SPDX license allowlist enforcement, but authoritative feed/publisher integration and production trust-root lifecycle remain open; F3 OS-isolated worker security review remains mandatory before execution. This candidate is local until exact-head CI passes.


## F2.1 verifier core — development acceptance

The Ed25519 signed-catalog verifier, caller-supplied SPDX LicensePolicy, exact lock hash matching, fail-closed release gate and SPDX metadata enrichment are integrated at `01468df` and passed exact-head Windows/security and Android CI. This is not an authoritative catalog service. Publisher ingestion, independent source reconciliation, production key custody, durable anti-rollback storage, audited rotation/revocation and emergency revocation remain open. F3 OS-isolated execution remains mandatory before dependency or generated-code execution.

## 2026-12-07 — source-refresh orchestration checkpoint

The development branch now contains the artifact-specific catalog v2, offline-root-signed trust-bundle lifecycle, anchor-accepted release gate and release-preparation composition. A follow-up local batch adds \`acquire_and_prepare_catalog_v2_release\`, which validates a bounded normalized package set, retrieves PyPI release/sidecar metadata, collects paginated OSV query evidence, resolves OSV vulnerability details/aliases, and feeds the evidence into the existing signer/trust/anchor pipeline. It performs no remote catalog upload, package download, installation or execution.

Local evidence on exact source base \`64aacf8\` plus the follow-up patch: 123 focused catalog/trust/source tests and 359 combined factory/ZIP/file/backup regressions passed; compileall, launcher self-test, browser-extension syntax and diff checks passed. Exact-head hosted CI is required after publishing the new source SHA.

Remaining gates: actual remote publication and operational refresh/reconciliation, production offline-root and online-signer custody/distribution, a genuine independent monotonic anchor, independent security review and F3 OS isolation. Keep package acquisition, installation and generated-code execution disabled.


## F3 backend trust-boundary review — 2026-12-07

A source review of `src/yaa_lite/factory/contract.py` found that `require_backend_ready()` validates the structure and policy values of `BackendCapabilities`, but the backend supplies the review booleans, review ID/hash and worker image digest. The existing fake-backend test deliberately demonstrates that plausible self-reported values can satisfy this shape validator. This is acceptable as a non-executing F0 contract test only; it is not proof of backend identity or independent security approval.

No F3 execution path is currently enabled: `DEFAULT_BUILD_BACKEND` remains `UnavailableBuildBackend`. Before registering any real backend, require a code-owned backend registry, measured implementation and worker-image digests, a separately signed review attestation rooted outside ordinary profile backups, runtime verification of actual isolation/network/resource settings, a bounded export protocol, and independent adversarial review.

See [F3_BACKEND_FEASIBILITY.md](F3_BACKEND_FEASIBILITY.md) for the implementation sequence and acceptance tests. Windows Sandbox is a prototype candidate only: networking and clipboard are enabled by default, mapped writable folders persist and expose host risk, it is unavailable on Windows Home, and it permits only one concurrent instance. A disposable versioned Hyper-V VM with a reviewed host/guest export channel is the preferred production direction for Windows evaluation; Android builds need a separate pinned Linux VM. Neither backend is implemented or accepted.


## F3 implementation checkpoint — 2026-12-07

Added non-executing prototypes for scoped Ed25519 review attestations, an intentionally empty code-owned backend registry with no-follow source measurement, an injected external CAS review-epoch protocol, a read-only Windows Hyper-V/Linux KVM host preflight, and a bounded non-extracting worker-output ZIP validator. The output validator assumes a separately authenticated receipt transport; it does not create one.

None of these components is wired to `DEFAULT_BUILD_BACKEND` or `require_backend_ready()`. No worker, dependency installation, package download, extraction, artifact publication or generated-code execution is enabled. F3 remains OPEN / NOT ACCEPTED until real VM isolation, authenticated transport, runtime measurement, resource/network enforcement, adversarial tests and independent review pass.


## F3 authenticated worker-channel receipt checkpoint — 2026-12-07

Added `worker_channel.py`: a host challenge binds the run, nonce, manifest, worker image/policy, transport binding and exact output manifest. The guest agent proves possession of a one-time HMAC session secret for its ephemeral Ed25519 key, then signs the output receipt. The host verifies the receipt before the existing non-extracting archive validator checks archive bytes.

The actual Hyper-V socket/AF_VSOCK adapter, VMID/CID validation, session-secret delivery, agent/build identity separation, one-use nonce store and VM lifecycle broker are not implemented. See `F3_WORKER_CHANNEL_PROTOCOL.md`. This is protocol-verifier code only; no worker is registered or executed.


## F3 source measurement and replay protection — 2026-12-07

The backend source measurement prototype uses race-resistant no-follow reads (POSIX dir_fd/O_NOFOLLOW; Windows CreateFileW/FILE_FLAG_OPEN_REPARSE_POINT with restrictive sharing and identity recheck). Windows supports only top-level implementation files at this stage. A separate worker-run replay protocol consumes validated receipt nonces through an injected atomic CAS provider before publication. Neither protocol has a production provider; neither creates or launches a worker. F3 remains blocked on real VM isolation, authenticated transport, durable independent anchors, publication reconciliation and independent security review.


## F3 output publication recovery protocol — 2026-12-07

After receipt and archive validation, the same independent linearizable CAS anchor is intended to record the run lifecycle: `consumed`, `publishing`, then `published`. The record binds the nonce, run ID, manifest, receipt and archive digests, deterministic artifact ID and final verified artifact SHA-256. Non-executing POSIX and native Windows host quarantine publisher prototypes now use exclusive no-follow/no-overwrite creation, verify existing bytes during crash recovery, and only then request the `published` transition. Exact retries are idempotent; conflicting artifact identity or bytes fail closed. No production anchor provider exists yet.


## F3 signed anchor receipt and VM lifecycle design checkpoint — 2026-12-07

A provider-neutral Ed25519 receipt verifier now authenticates a provider's immutable worker-run transition statements and verifies the exact per-nonce sequence/digest chain. It is deliberately separate from the guest's signed output receipt. This proves only that a pinned provider key signed a particular statement; it does not establish provider independence, durable CAS, linearizability or anti-rollback. No provider adapter or key is configured.

The host/guest lifecycle design is extended in [F3_WORKER_CHANNEL_PROTOCOL.md](F3_WORKER_CHANNEL_PROTOCOL.md) with a fixed-profile broker contract, host-owned VM identity, Hyper-V VMID/service-GUID and VSOCK CID/port checks, per-run disposable overlays, measured no-egress/resource policy, guest-agent/build identity separation, cancellation and host-restart reconciliation. It is a design only: no VM is created or launched, no transport adapter or guest agent exists, and no backend is registered.

The POSIX and native Windows quarantine publishers remain non-executing prototypes. The built-in backend registry stays empty; dependency acquisition/installation and generated-code execution remain disabled. F3 is OPEN / NOT ACCEPTED pending a real independently reviewed VM backend, production signed CAS provider plus witness/monitor, measured runtime controls, adversarial escape tests and independent security review.

## F3 host VM lifecycle reducer prototype — 2026-12-07

A pure state reducer now codifies the future host broker lifecycle in `src/yaa_lite/factory/worker_vm_lifecycle.py`. It validates closed event schemas, host-owned VM/overlay identity, image and profile digests, no-uplink/no-egress/resource-policy evidence, exact Hyper-V VMID/service-GUID or VSOCK CID/port binding, agent/build identity separation, frozen output, verified archive receipt and cleanup confirmation. Failures and host restart quarantine the run; quarantined VMs cannot resume. Cleanup must prove VM/overlay absence, channel closure and session-secret disposal.

This is a state-machine prototype only. It performs no hypervisor, process, socket, filesystem or network operation, and its typed events are not authenticated measurements. The future broker must source evidence from trusted OS/hypervisor adapters and persist it in the independent monotonic journal. No backend is registered and no dependency installation or generated-code execution is enabled.
