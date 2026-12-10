# F3 Backend Feasibility and Trust Gate

**Status:** No worker backend is implemented, enabled, selected for production, or security-accepted. Non-executing worker-channel and POSIX/Windows host-quarantine publisher prototypes exist; they do not satisfy F3 isolation acceptance.
**Original review baseline:** `a26b51d3b1773a6f041b3ee8a17bba34021c9b05`. See `SESSION_HANDOFF.md` for the latest source checkpoint.
**Related design:** [FACTORY_SANDBOX_DESIGN.md](FACTORY_SANDBOX_DESIGN.md).

## 1. Review finding: capability claims are not backend identity

The current F0 `BackendCapabilities` record contains fields such as `security_reviewed`, `security_review_id`, `security_review_sha256`, `isolation_level`, `network_mode` and `resource_limits_enforced`. `require_backend_ready()` validates the shape and policy values of these claims. It does not cryptographically establish who supplied them, measure the loaded backend implementation, or prove that the reported worker image and runtime controls are the ones actually executing.

The existing contract tests intentionally use a fake backend that supplies plausible capability values. This is useful for testing policy-shape validation; it is not evidence that a fake or third-party backend is trusted.

**Security consequence:** no production caller may treat `require_backend_ready()` or a backend's self-reported booleans as an authorization decision. This is not currently an exposed execution path: the default backend remains unavailable and no F3 worker is implemented. It is a mandatory design correction before any worker can be registered or execution enabled.

## 2. Required backend approval model

Before enabling a backend, implement all of the following:

1. **Code-owned backend registry:** only built-in, reviewed backend identifiers and exact implementation versions may be registered. Do not load arbitrary Python plugins or model-selected backend modules.
2. **Measured implementation identity:** bind approval to the actual packaged backend implementation digest and exact supported host/runtime versions. Verify the measured bytes at startup; do not trust a digest returned by the backend itself.
3. **Signed review attestation:** a separately controlled review key signs a canonical statement binding backend ID/version, implementation digest, worker image digest, isolation class, network policy, resource policy, supported build profiles, review report digest, issue/expiry times and revocation epoch.
4. **Pinned review trust root:** verify the attestation against a root pin distributed independently of ordinary project/profile backups. Reject unknown roots, expired attestations, revoked backend versions and rollback to an older review epoch.
5. **Runtime evidence:** the broker independently verifies the selected worker image digest and effective runtime configuration before dispatch. A declaration that networking is disabled is not proof; inspect the actual VM/vSwitch/firewall configuration and test egress denial.
6. **No self-authorization:** the backend cannot provide its own approval key, root pin, review report, expected implementation digest or revocation state. These come from the app's code-owned registry and separately managed trust configuration.
7. **Review lifecycle:** approvals have bounded validity, explicit scope and emergency revocation. Any backend/image/policy update invalidates the old attestation until re-reviewed.
8. **Fail closed:** missing measurement, unverifiable signature, unavailable revocation state, policy mismatch, host unsupported, image mismatch or uncertain worker state returns `sandbox_unavailable`; no normal host subprocess fallback.

The signed attestation proves that an identified implementation was reviewed against a stated scope. It does not prove the absence of vulnerabilities. Independent adversarial isolation tests and a security review of the exact release candidate remain mandatory.

## 3. Windows worker feasibility

### Windows Sandbox: useful prototype, not accepted production backend

Microsoft documents Windows Sandbox as a disposable, hypervisor-isolated environment, available on supported Pro, Enterprise and Education editions (not Windows Home). Its configuration file can disable networking and vGPU, set a memory limit, configure logon commands and map host folders read-only or read-write. Networking and clipboard redirection are enabled by default in the ordinary configuration; a hardened profile must explicitly disable them. Microsoft warns that mapped folders can be compromised by sandboxed applications and that writes to mapped folders persist on the host. Windows Sandbox currently does not allow multiple simultaneous instances.

Implications for this project:

- It may be evaluated as a first Windows prototype only after host edition, virtualization and policy preflight.
- Disable networking, vGPU, clipboard, audio/video input and printer redirection explicitly; do not rely on defaults.
- Map only a newly created, minimal, read-only source snapshot. Never map the user profile, repository root, app data, secrets, browser profile, SSH material or signing credentials.
- Do not expose a writable host output directory to untrusted build code. A writable mapped folder is a host-facing attack surface. Design and review a bounded export channel before using it.
- Windows Sandbox configuration exposes memory but does not by itself establish all required CPU, process-count, disk, file-count, log and wall-clock quotas. These must be independently enforced and verified, not merely declared in the manifest.
- The host-provided Sandbox image follows the host OS servicing state; do not call it a pinned reproducible worker image. Record the exact host build and toolchain, or use a separately versioned image.
- The one-instance limitation constrains parallel build scheduling.

Therefore Windows Sandbox is a candidate for constrained experiments, not a production F3 acceptance claim.

### Preferred Windows production direction: disposable, versioned VM

Evaluate a disposable Hyper-V VM created from a signed, versioned, measured base image. The host broker should:

- verify the image digest and host capability before launch;
- create a fresh VM per build (no reused mutable worker state);
- attach only a read-only source snapshot and a dedicated export mechanism;
- use an isolated virtual switch with no external uplink and verify host/LAN egress denial;
- enforce host-side memory/processor limits and guest-side process/disk/time/file/log limits;
- expose no host credentials, app profile, user folders, clipboard, shared drives or signing material;
- use a narrow, authenticated host/guest result protocol rather than a writable host folder share;
- verify all output bytes, paths, sizes and hashes on the host after transfer;
- stop and destroy the VM and confirm cleanup after success, failure, timeout or cancellation.

A Hyper-V checkpoint is a rollback/recovery feature, not an independent anti-rollback anchor or proof of a pristine worker. Recreate workers from the approved image and bind each result to the image digest and run nonce.

This direction still requires compatibility, Windows edition/hardware, lifecycle, escape testing and independent review. Do not assume it is available on every owner's PC.

## 4. Android build worker

Do not execute Gradle or package scripts on the Windows host. Evaluate a separate pinned Linux VM image containing the exact JDK, Android SDK and Gradle toolchain. It must run offline with no host mounts or secrets, use a read-only source snapshot, enforce quotas and export results through the same bounded broker protocol. The Android SDK/toolchain image digest and Gradle wrapper distribution digest must be pinned and included in provenance.

Do not treat WSL2 alone, a child process, a Job Object, or an ordinary container with broad host mounts as the required isolation boundary. A Linux container may be used only inside a separately validated disposable VM with namespaces, seccomp, mandatory-access-control policy, no privileged mode, no host socket, no host filesystem mount and no network egress.

## 5. F3 implementation sequence

1. Implement a non-executing host capability probe and explicit `sandbox_unavailable` result for unsupported hosts.
2. Implement the code-owned backend registry and signed approval-attestation verifier; add tampering, wrong-key, expiry, revocation, downgrade and implementation-digest mismatch tests.
3. Build a VM lifecycle broker with fixed profiles and no arbitrary command/path/environment inputs.
4. Add a read-only source import path and bounded authenticated export channel; test traversal, symlink, hardlink, ADS, Unicode/case collision and malformed transfer cases.
5. Enforce and measure network, CPU, memory, wall-clock, process, disk, file, output and log quotas.
6. Run adversarial host-file, secret, network, process, resource exhaustion, cancellation, crash and cleanup tests against the real VM.
7. Obtain independent security review of exact backend code, VM image, host/guest protocol and operational controls.
8. Enable only the reviewed profiles on supported hosts. All other hosts remain fail-closed.

## 6. Acceptance tests

- A fake backend with `security_reviewed=True` and a fabricated review ID/hash cannot pass the production approval verifier.
- Replacing backend module bytes, worker image bytes, review report digest, trust root, policy or profile invalidates approval.
- Expired, revoked, unknown-root and lower review-epoch attestations fail closed.
- A compromised guest cannot read host profile/app secrets/browser data or reach host/LAN/Internet.
- Source is read-only inside the guest; output transfer cannot overwrite host paths or escape its export root.
- Host broker rejects malformed, oversized, duplicate, special-file, symlink and path-traversal outputs.
- CPU, memory, time, process, disk, file, output and log limits are measured and enforced.
- VM cleanup is verified after normal exit, exception, timeout, forced termination and host restart.
- Lost result-transfer responses are reconciled by run ID/digest; they are never blindly replayed.
- The complete existing Windows/Android/file/ZIP/backup regression suite remains green.
- Independent reviewers receive the exact source commit, backend binary/image digests, threat model, test evidence and operational runbook.

## 7. Official platform references

- [Microsoft — Windows Sandbox overview, editions and isolation](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-overview)
- [Microsoft — Windows Sandbox configuration (.wsb)](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-configure-using-wsb-file)
- [Microsoft — Windows Sandbox sample configurations](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-sample-configuration)
- [Microsoft — Hyper-V checkpoints](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/checkpoints)

## 8. Decision

Keep F3 **NOT IMPLEMENTED / NOT ACCEPTED**. The current F0 backend protocol and capability-shape validator remain non-executing design contracts only. Do not register a production backend, enable dependency installation, or execute generated/package code until the approval registry, measured identity, actual VM controls, export protocol, adversarial tests and independent security review all pass.


## 9. F3 signed review-attestation verifier prototype — 2026-12-07

A non-executing verifier core now exists at `src/yaa_lite/factory/backend_attestation.py`. It verifies a strict, bounded Ed25519-signed review statement against an explicitly supplied `BackendApprovalPolicy` and pinned review public keys. The statement binds backend ID/version, implementation and worker-image SHA-256 digests, supported host platforms, isolation/network settings, resource policies, build profiles, review report digest/ID, review epoch and validity window.

The verifier rejects duplicate JSON keys, unknown/missing fields, noncanonical signatures, unknown/revoked keys, wrong implementation/image measurements, profile/policy mismatches, expired/future/overlong attestations and review epochs below the supplied floor. The verifier is intentionally not exported as a production backend or wired into `require_backend_ready()`.

**Important limitation:** callers must supply the expected digests from a trusted host measurement path and the approval policy/key set from a code-owned, independently provisioned registry. The integer epoch floor is only as trustworthy as its storage; it is not a durable monotonic anchor. The returned verified object is not an execution token. Runtime VM/network/resource measurements, production registry/trust-root lifecycle, durable anti-rollback, broker integration, safe output transfer and independent security review remain open. Keep F3 NOT ACCEPTED and execution disabled.


## 10. F3 trust-registry and monotonic review-epoch prototypes — 2026-12-07

- `backend_attestation.py` now signs/verifies the complete envelope statement (`schema_version`, `key_id`, payload). Review-key records include Ed25519 public key, backend-ID scope and a maximum one-year validity window. Attestation validity is bounded to 90 days and review epochs to signed 64-bit range.
- `backend_registry.py` defines immutable code-owned registry entries and `BUILTIN_BACKEND_REGISTRY`. The built-in registry is deliberately **empty**. A future entry binds an implementation path/digest, worker-image digest, exact policy, pinned review keys and revocations. Source measurement rejects traversal, symlinks/reparse points, non-regular/oversized files and changes during read. It does not prove loaded-code identity or VM-image/runtime identity.
- `backend_review_anchor.py` defines an injected atomic-CAS protocol for review epoch plus attestation digest. It rejects lower epochs and same-epoch/different-digest equivocation, and reconciles a lost CAS response only if a fresh read returns the exact replacement. No production adapter exists; local profile/database storage is not an independent anchor.
- `verify_and_accept_builtin_backend_attestation` requires both a compiled-in registry entry and the external anchor. Because the registry is empty, it fails closed for every backend.

## 11. Bounded worker-output archive validator prototype — 2026-12-07

`worker_output.py` validates result ZIP structure without extracting or writing files. It binds a receipt to run ID, 256-bit host nonce and project-manifest digest; checks archive SHA-256/size; requires the exact declared output-file set and per-file SHA-256/size; and streams decompression in bounded chunks.

It rejects traversal/absolute/ADS/device-name/non-NFC/control-character paths, case-fold collisions, duplicates, undeclared entries, file/directory prefix conflicts, symlinks, special files, reparse points, known Unix link metadata, unsupported ZIP extras/compression, encrypted entries, malformed/mismatched local and central headers, overlapping/unreferenced records, self-extracting prefixes, trailing polyglot bytes, multi-disk/ZIP64 metadata, ZIP bombs, excessive counts/sizes, and CRC/hash/size mismatches.

**Transport boundary:** the receipt must arrive through a separately authenticated host/guest channel. This validator does not authenticate the sender or implement that channel. Nonce and digest alone are not sender authentication. Validated output remains untrusted, must not be executed, and any nested archive needs its own format-specific validation before publication.

## 12. Read-only host capability preflight prototype — 2026-12-07

`host_capabilities.py` checks Windows edition/build, SLAT and firmware-virtualization flags, Hyper-V optional-feature/hypervisor state through a fixed bounded read-only PowerShell query, CPU and available memory. The executable path comes from `GetWindowsDirectoryW`; the query is non-interactive, uses `shell=False`, has a timeout and accepts no user/project command input. On Linux it checks accessible `/dev/kvm`, WSL, CPU and available memory. Unknown facts fail closed.

The evaluator separates `host_candidate_ready` from `sandbox_available`. It always reports `sandbox_unavailable` while no reviewed backend/runtime exists. It does not enable features, create VMs or launch project code.

Microsoft references: [IsProcessorFeaturePresent](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent), [Hyper-V overview and edition availability](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/overview), [Hyper-V installation requirements](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/get-started/install-hyper-v).

## 13. Current F3 status

Implemented/unit-tested prototypes: signed scoped review attestations, empty code-owned registry and source measurement, external review-epoch CAS protocol, read-only host preflight and non-extracting output ZIP validation.

Still **NOT IMPLEMENTED / NOT ACCEPTED**: a real independently reviewed VM backend; proof that loaded code and actual VM image/runtime match the approved digests; production registry/root custody and revocation distribution; production independent CAS witness; authenticated host/guest channel; worker lifecycle broker; source import/export; measured no-egress/resource enforcement; adversarial escape tests; independent security review. Keep dependency installation and generated-code execution disabled.


## 14. Authenticated worker-channel receipt verifier prototype — 2026-12-07

`src/yaa_lite/factory/worker_channel.py` adds a strict per-run receipt verifier. A host-generated challenge binds run ID, 256-bit nonce, project manifest digest, approved worker-image digest, backend-policy digest, transport kind, transport-binding digest and exact output-file list. A guest ephemeral Ed25519 public key must first prove possession of the one-time host session secret using HMAC-SHA-256 over the complete challenge transcript. The guest then signs the final receipt with Ed25519; the host verifies the signature, exact run/challenge/file metadata and archive digest/size before invoking `worker_output.py`.

The module does not open a Hyper-V socket or AF_VSOCK, verify VMID/CID against the hypervisor, deliver or store session secrets, persist one-use nonces, isolate the guest agent from build code, launch/destroy VMs or publish artifacts. The transport adapter must cross-check the exact VM identity from the hypervisor, deliver the secret only to the dedicated agent over the targeted channel, compute the channel-binding digest from the authenticated handshake and keep the agent key/IPC inaccessible to the build identity. Nonces must be atomically consumed before output publication.

Protocol and threat model: [F3_WORKER_CHANNEL_PROTOCOL.md](F3_WORKER_CHANNEL_PROTOCOL.md). Hyper-V sockets use VM ID/Service ID addressing without the networking stack; AF_VSOCK uses CID/port addressing independently of VM network configuration. Neither address should be treated as cryptographic peer identity without application-level authentication and host-side hypervisor identity checks.

F3 remains **NOT ACCEPTED**. No transport adapter or production worker is implemented; no generated-code execution is enabled.


## 10. POSIX host artifact quarantine writer prototype — 2026-12-07

A narrow host-side prototype now exists in `src/yaa_lite/factory/worker_artifact_publisher.py`. It accepts only the verifier-marked authenticated output object plus the exact archive bytes; verifies size and SHA-256 before touching the anchor; reserves the deterministic artifact ID in the same injected CAS journal; writes the archive as inert bytes to an existing owner-only quarantine directory; and uses no-follow directory-relative operations, exclusive pending-file creation, same-directory hard-link publication, fsync and final no-follow hash verification.

The pending filename is deterministic. A fully written pending file left by a crash is verified and reused; if a crash occurs after final hard-link creation but before pending-link removal, the retry verifies that both names refer to the same inode, removes only the pending link, fsyncs the directory and continues. Partial/stale pending files and unexplained hard links are not overwritten or auto-deleted. An already-published anchor with missing/changed bytes is a hard error.

**Platform boundary:** the implementation deliberately fails closed on Windows and on POSIX systems without `O_NOFOLLOW`, `O_DIRECTORY`, and directory-relative `open`/`link`. It requires an existing path whose every component is opened without following symlinks, and whose final directory is owned by the current user with no group/other permissions. A native Windows handle-based publisher is still required.

**Trust boundary:** tests inject an in-memory fake anchor. There is still no production independently operated linearizable CAS provider, no actual VM transport/lifecycle, no worker backend, and no production registry. The writer is not connected to the application or any user-facing build flow. It does not change the empty backend registry or enable dependency installation/code execution. F3 remains NOT IMPLEMENTED / NOT ACCEPTED.


## 11. Cross-platform test boundary

The POSIX quarantine test module is skipped on non-POSIX hosts. A separate platform test asserts the current Windows entry point rejects publication until the native CreateFileW implementation is ready. This is a fail-closed assertion, not Windows publication acceptance.


## 12. Exact-head cross-platform evidence and remaining native boundary

Exact-head `734e1c2` Windows CI passed 1,599 tests / 16 skipped, with dependency/static-security, packaged EXE and installer checks green. Android tests/lint/build/API 35 emulator passed. POSIX filesystem writer tests skip on Windows and a Windows-only test verifies fail-closed behavior. There is still no native Windows writer or production anchor provider. Hosted CI does not replace physical Windows/Android acceptance or independent security review.


## 7. Host-side quarantine publication prototypes — 2026-12-07

The host now has non-extracting publication prototypes for both POSIX and Windows. These accept only bytes from the authenticated worker-output verifier and the injected publication-anchor protocol. They do not launch, extract, install or execute worker output.

### Windows implementation boundary

`src/yaa_lite/factory/worker_artifact_publisher_windows.py` implements the Windows host writer using native APIs:

- Accept only a canonical absolute local fixed-drive path. Reject UNC/device namespaces, drive-relative paths, traversal, alternate data streams, reserved device names, trailing-dot/space components and unsupported characters.
- Open each directory component with `CreateFileW`, `FILE_FLAG_OPEN_REPARSE_POINT` and directory semantics. Keep directory handles open without delete sharing, reject reparse/device entries and volume changes, and fail closed on network/removable drives.
- Require the quarantine root and artifact files to be owned by the current user, have a protected non-null DACL, and grant full access only to that user and LocalSystem.
- Create a deterministic pending file with `CREATE_NEW` and an owner-only security descriptor. Existing pending bytes are never overwritten: exact size/SHA-256 must match or recovery stops for manual reconciliation.
- Write bounded authenticated archive bytes, call `FlushFileBuffers`, verify the file identity/link count and re-hash through the open handle.
- Publish with `MoveFileExW(MOVEFILE_WRITE_THROUGH)` without `MOVEFILE_REPLACE_EXISTING`; then reopen the final path, verify it is the same file identity and exact digest, and only then advance the publication anchor to `published`.
- An existing final file is accepted only when its owner/DACL, file type, single-link identity, size and digest all match. Conflicts, reparse points, broad ACLs, missing final bytes after a published receipt and unavailable anchor state fail closed.

Windows-only integration tests cover successful publication and exact retry, conflicting final bytes, partial pending residue, broad DACL rejection, unavailable anchor and symlinked quarantine roots. They are intentionally executed on the hosted Windows runner; Linux local runs skip those Windows API tests and still exercise the portable path parser.

**Important limits:** this is a host quarantine writer, not a sandbox or worker backend. It does not authenticate a real Hyper-V/VSOCK peer, create or manage a VM, provide a production CAS anchor, enforce VM network/resource quotas, or receive independent security review. Keep the backend registry empty and all dependency installation/generated-code execution disabled.

## 8. Workflow-run retention boundary — 2026-12-07

The cleanup script now tracks the Windows build, Android build and exact-development-checkout bootstrap workflows. It retains the newest successful evidence, newest completed non-success diagnostic and unfinished active runs for each. A run still in progress is treated as the newest successful evidence for retention only when all of its required build/test/security jobs have completed successfully; this lets cleanup remove the previous green duplicate while the final cleanup job is running. This classification is in-memory only and does not alter GitHub's workflow status.

Older completed duplicates and completed runs from the retired standalone security workflow are deleted. Bootstrap cleanup is restricted to `codex/cognitive-development`, so unrelated branches and workflows are not touched. Active runs are never deleted. The bootstrap's newest successful run is retained because it carries the exact Git bundle and pinned offline test wheelhouse.


## 9. Windows publisher preflight and hosted acceptance — 2026-12-07

The Windows host writer now checks that the caller-supplied archive is a bytes object whose exact length and SHA-256 match the authenticated output receipt before opening the quarantine directory or reserving the one-use publication anchor. A mismatched input therefore cannot consume the nonce or create a pending file. A cross-platform regression calls the Windows implementation directly and proves early rejection without invoking Windows APIs.

The Windows implementation passed exact-head hosted integration tests on c4307ef (Windows/security run 47777463829: 1,630 passed, 16 skipped, 0 failed). The preflight follow-up is a separate local patch and still requires exact-head CI. This evidence does not change the F3 boundary: no VM is launched, no dependency is installed, and no generated code is executed.


## 15. Current implementation correction — 2026-12-07

The POSIX-only publisher limitation in Section 10 and the Windows-fail-closed status in the historical `734e1c2` checkpoint describe earlier source revisions. They are superseded by the native Windows host quarantine publisher in `src/yaa_lite/factory/worker_artifact_publisher_windows.py`, which passed hosted Windows integration tests on later development commits. POSIX and Windows writers are non-executing quarantine prototypes, not worker sandboxes.

The provider-neutral signed transition-receipt verifier now lives in `src/yaa_lite/factory/worker_run_anchor_receipts.py`. It verifies pinned provider identity/key scope, Ed25519 signatures, record and transition digests, and the complete three-phase per-nonce chain. It is not connected to a real provider and does not establish remote CAS, durability, linearizability or rollback resistance.

The Hyper-V/VSOCK broker lifecycle contract is documented in `F3_WORKER_CHANNEL_PROTOCOL.md` Section 15. It remains design-only. No transport adapter, VM lifecycle broker, guest agent, production CAS/witness, no-egress/resource enforcement or independent F3 review is accepted. Keep the backend registry empty and all dependency installation/generated-code execution disabled.
