# F3 Host/Guest Worker Channel Protocol

**Status:** Protocol design plus signed-receipt verifier prototype. No Hyper-V socket, AF_VSOCK transport adapter, VM launcher or production broker is implemented or accepted.

## 1. Transport selection

- Windows Hyper-V guest: use a dedicated `AF_HYPERV` `SOCK_STREAM` service, addressed to the exact VM ID and a dedicated registered service GUID. Never listen on a wildcard VM ID for build-result traffic.
- Linux guest: use `AF_VSOCK` `SOCK_STREAM`, addressed to the exact guest CID and dedicated port. Never use `CID_ANY` for a per-run worker result endpoint.
- Do not fall back to TCP/IP, a shared folder, clipboard, guest file-copy integration service or a writable host directory mapping.

Microsoft documents Hyper-V sockets as host/guest communication that does not use the networking stack and addresses the Windows endpoint by VM ID and Service ID. The Linux VSOCK interface addresses endpoints by CID and port and is independent of the VM's network configuration. These properties make them useful transports, but **a transport address is not cryptographic peer authentication**. The host must obtain the VM ID/CID from its own hypervisor management record and bind every session to that exact instance.

## 2. Required per-run handshake

1. The host creates a fresh VM from the approved immutable image and obtains the VM ID/CID directly from the hypervisor, not from guest-provided data.
2. The host generates a 256-bit random run nonce and a one-time 256-bit session secret. It creates a challenge binding run ID, nonce, project-manifest digest, backend-policy digest, approved worker-image digest, transport kind, exact VM ID/CID, service ID/port and a host-computed channel-binding transcript digest.
3. The host connects to the exact VM endpoint. It sends the challenge and session secret over the hypervisor channel. The guest bootstrap agent runs as a dedicated service identity, separate from the untrusted build account.
4. The guest agent proves possession of the one-time session secret with an HMAC-SHA-256 response over the complete handshake transcript. The host verifies the response before accepting any guest public key or receipt. Derive a per-run session key with HKDF-SHA-256. Keep secrets memory-only; discard references and zeroize where the platform permits. Never persist them.
5. The guest agent generates an ephemeral Ed25519 key pair in memory. It binds the public key to the authenticated handshake transcript using the HMAC proof, then uses the private key only to sign the final output receipt.
6. The build runs as a separate unprivileged identity with no access to the agent's process memory, key, service pipe/socket or control IPC. The agent accepts output only after the build process exits, freezes the staging tree against further writes, hashes the exact files and creates the bounded output archive.
7. The agent signs the receipt over the run ID, nonce, manifest digest, backend-policy digest, worker-image digest, transport-binding digest, archive SHA-256/size, exact sorted file list and success result. The host verifies the Ed25519 signature using the public key authenticated in step 4, then passes the receipt and archive to `worker_channel.py` and `worker_output.py`.
8. The host atomically marks the run nonce consumed before publication. A lost response is reconciled by run ID and archive digest; it is never blindly replayed. The output archive is validated without extraction, copied into a quarantine/export area using exclusive no-follow creation and no-overwrite semantics, and made available to the user as untrusted data.
9. On success, failure, timeout, cancellation or host restart, stop and destroy the VM, close the channel, discard session secrets and invalidate the run nonce. Do not resume a partially trusted VM or reuse a session key.

## 3. Guest-agent isolation requirements

- The guest agent is part of the measured, versioned worker image and has a separate service identity from the build process.
- The agent's secret/key memory and IPC are not accessible to the build account. No shared writable control directory or environment variable contains credentials.
- The agent freezes/opens the output staging tree read-only after the build exits, rejects links/special files and constructs the archive itself. The build process cannot modify the archive after the receipt is signed.
- The guest agent does not download packages, execute generated code or enable network access. It only supervises the bounded worker job and reports outputs.
- Host-side quotas and hypervisor network policy remain authoritative; guest-reported resource values are evidence, not enforcement.

## 4. Receipt verification code

`src/yaa_lite/factory/worker_channel.py` verifies a guest public-key HMAC proof against the host challenge, then verifies the Ed25519 receipt against that key. The receipt binds run ID, nonce, project manifest, worker image/policy, transport-binding digest, archive hash/size and exact sorted file metadata. It then calls the non-extracting archive validator in `worker_output.py`.

This code does **not** create the socket, authenticate VMID/CID, perform the actual handshake transport, protect the guest-agent key from the build process, persist consumed nonces, launch/stop the VM or publish output. The host must generate and deliver the one-time secret only after connecting to the exact hypervisor-identified VM endpoint. Callers must not treat `verify_signed_worker_output_receipt()` alone as proof that the transport peer is trusted.

## 5. Required adversarial acceptance tests

- Wrong VMID/CID, service GUID/port, channel-binding digest, run ID, nonce, manifest, image digest or policy digest fails closed.
- A peer that cannot prove the one-time HMAC handshake cannot register a guest public key or submit a receipt.
- A different VM cannot replay a captured receipt or reuse the session secret; the host nonce is one-use and persisted atomically.
- The build account cannot read agent memory, session keys, guest private keys or agent IPC; it cannot impersonate the agent or modify output after freeze/signing.
- Tampered/expired/duplicate receipt, wrong public key, wrong archive hash/size, altered file list, replayed nonce, missing/extra files and path/link/special-file attacks are rejected.
- Disconnect, timeout, crash, cancellation and host restart clean up the VM and invalidate the session. A lost receipt response is reconciled by exact run ID and digest only.
- Network egress is denied by the hypervisor switch/firewall and verified from both host and guest. Hyper-V sockets/VSOCK are not a substitute for no-egress testing.

## 6. Platform references

- Microsoft Learn: [Hyper-V integration services and Hyper-V sockets](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/make-integration-service)
- Linux man-pages: [vsock(7)](https://man7.org/linux/man-pages/man7/vsock.7.html)
- Security caution: [Microsoft Q&A on AF_HYPERV permissions and peer identity assumptions](https://learn.microsoft.com/en-us/answers/questions/6025428/hyper-v-af-hyperv-permissions-and-service-isolatio)

## 7. Decision

Use Hyper-V sockets for Windows and AF_VSOCK for Linux only after the transport adapter, exact VM identity cross-check, HMAC handshake, agent/build identity separation, one-use nonce store, safe output quarantine, no-egress/resource enforcement and independent security review are implemented. Until then, F3 remains **NOT ACCEPTED**, no backend is registered and generated-code execution remains disabled.


## 9. One-use nonce consumption

`src/yaa_lite/factory/worker_run_anchor.py` defines a provider-neutral atomic insert-if-absent protocol keyed by SHA-256 of the 256-bit nonce. It binds run ID, manifest digest, signed receipt digest and archive digest. The caller must invoke it only after the signature and archive have both been verified and before publishing the output. Exact replay returns `newly_consumed=False`; it must trigger reconciliation of the publication journal, not a second publication. A different receipt for the same nonce fails closed. `worker_run_anchor.py` contains the in-process state-transition helpers; no independent production provider or durable remote publication journal is implemented.


## 10. Publication journal state machine

The worker-run anchor record is also the publication journal; do not split replay protection and publication progress across a rollbackable local database. Its monotonic phases are `consumed` (nonce accepted after receipt/archive verification), `publishing` (a deterministic artifact ID is reserved), and `published` (the host has exclusively written the output and verified the final SHA-256 against the signed archive digest). All phases retain the same nonce/run/manifest/receipt/archive identity. Exact retries return the current phase; a different receipt, artifact ID or output digest fails closed. Lost CAS responses are reconciled by reading the exact expected state.

The protocol does not create or write the artifact. The future host publisher must use a quarantine/export root, no-follow directory handles, exclusive no-overwrite creation, path/size/type validation and hash verification. If the process restarts in `publishing`, it must inspect the deterministic artifact ID: accept only an existing artifact whose bytes match the exact archive digest; if absent, create exclusively; if conflicting, stop. Mark `published` only after the verified artifact is durable. A production provider must be independently operated, durable, linearizable and rollback-resistant.


## 11. Host-side quarantine publisher prototypes — 2026-12-07

The shared publisher now dispatches to platform-specific, non-extracting quarantine writers:

- **POSIX:** directory-relative no-follow operations, owner-only directory/file modes, fsync, same-directory hard-link no-overwrite publication and exact inode/size/hash verification.
- **Windows:** CreateFileW directory/file handles with OPEN_REPARSE_POINT, local fixed-drive and volume checks, protected owner-only DACL validation, exclusive CREATE_NEW pending file, FlushFileBuffers, exact file identity/size/SHA-256 checks and MoveFileExW write-through rename without replacement.

Both paths accept only authenticated worker output and never extract or execute the ZIP. They require an already-created owner-controlled quarantine root and an injected publication-anchor adapter. Exact retries reconcile by digest; conflicting final files, stale or mismatched pending bytes, reparse points, broad ACLs and unavailable anchors fail closed.

The Windows implementation passed exact-head hosted integration tests on c4307ef. A follow-up now rejects non-bytes/wrong-size/wrong-digest archive input before root access or anchor reservation; that follow-up has local regression evidence and is awaiting its own exact-head CI.

**Important limits:** these are host-side quarantine publishers, not sandboxes or worker backends. They do not create/manage VMs, authenticate a real Hyper-V/VSOCK peer, provide a production independent CAS anchor, enforce guest network/resource quotas or receive independent security review. Keep the backend registry empty and dependency installation/generated-code execution disabled.

## 12. Exact-head cross-platform test evidence

Parent commit c4307ef644401f8105c53563d380ccbf5d3d3ad7 passed Windows/security [run 47777463829](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777463829): **1,630 passed, 16 skipped, 0 failed**. Native Windows ACL/reparse/publish/retry/conflict/pending-recovery tests ran on the Windows runner. pip-audit found no known vulnerabilities; Bandit found no issues; actionlint and Windows packaging passed.

Android [run 47777463818](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777463818) passed Gradle tests, lint, Debug/unsigned Release builds and API 35 emulator startup. Bootstrap [run 47777453729](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777453729) passed. The separate archive-preflight follow-up still requires exact-head CI.

## 13. Hyper-V/VSOCK transport security decision — 2026-12-07

Microsoft documents Hyper-V sockets as a host/guest stream that does not use the IP networking stack. The Windows host endpoint is selected by a VM ID plus a registered service GUID; a Linux guest uses AF_VSOCK with the mapped port. Registering the service requires administrator privileges. The API also documents wildcard VM IDs that accept connections from all partitions. See [Microsoft Learn: Make your own integration services](https://learn.microsoft.com/en-us/windows-server/virtualization/hyper-v/make-integration-service).

Treat VM ID and service GUID as **routing selectors, not cryptographic authentication**. The production design must:

1. Have a privileged, narrowly scoped host broker create the disposable VM and obtain its VM ID from the Hyper-V management plane.
2. Have the host initiate a connection to that exact VM ID and one registered service GUID. Do not bind a host listener to wildcard/all-partitions VM IDs, and do not permit guest-initiated host control connections.
3. Recheck the VM ID, image digest, lifecycle state and expected service binding before and after the session. Do not infer authenticated peer identity merely from a socket address.
4. Run the guest agent under a distinct service identity from the untrusted build account. Keep the per-run session secret and ephemeral Ed25519 key inaccessible to build processes; deliver only a one-use, run-bound challenge to the agent.
5. Require the existing HMAC key-binding proof and Ed25519-signed output receipt to bind the run ID, nonce, manifest, worker image/policy digests, transport binding, archive digest and exact output file list.
6. Disable external networking by default; enforce no-egress and CPU/memory/disk/process/wall-clock limits outside the untrusted build process. A private VM network is not sufficient unless the host proves there is no external route or NAT.
7. Stop the VM, revoke the one-use session and remove its differencing disk and temporary secrets after publication or failure.

For Linux workers, use a pinned Linux guest with CONFIG_VSOCKET and CONFIG_HYPERV_VSOCKETS; the host-side service GUID maps to the AF_VSOCK port as described by Microsoft. For Windows workers, use AF_HYPERV on both sides. No host transport adapter, executable broker or runtime enforcement is implemented; only the pure lifecycle reducer in Section 16 exists. This remains a design/acceptance boundary, not a claim of working transport.


## 14. Signed provider anchor receipts — 2026-12-07

The guest's Ed25519 output receipt and the provider's anchor-transition receipt are two different trust statements. The guest receipt proves the output statement was signed by the ephemeral key authenticated during the per-run channel handshake. The provider receipt proves that a pinned anchor signing key attests to a specific committed state transition. Neither substitutes for the other.

`src/yaa_lite/factory/worker_run_anchor_receipts.py` implements the provider-receipt verifier. It binds provider instance ID, `yaa-worker-run-v1` namespace, per-nonce sequence, previous-record SHA-256, complete new state, record SHA-256, transition digest, issue time and Ed25519 key ID/signature; callers may require the exact expected CAS replacement state. It validates the exact three-phase chain and fails closed on unknown/revoked keys, scope mismatch, duplicate/extra JSON fields, malformed state, digest/signature tampering, sequence gaps, phase skips, identity changes and artifact substitution.

This is verifier code only. No production provider, provider key, remote adapter, independent monotonic witness or audit monitor is configured. The verifier cannot prove that a provider actually committed the record or that a signed old receipt is not a rollback. Keep provider selection/deployment separate and require the real-service conformance suite plus independent witness/recovery review.

## 15. Hyper-V/VSOCK VM lifecycle broker contract — design only

The broker is a privileged host-side control plane. It accepts only a typed request validated against a code-owned backend registry and fixed build profiles. The request may identify a manifest digest, approved image digest, profile ID, resource-policy ID, network-policy ID and exact expected output manifest. It must not accept arbitrary shell commands, executable paths, environment variables, host paths, mount points, VM settings, network endpoints or guest-supplied identities.

### 15.1 Lifecycle state machine

`requested → preflighted → provisioned → starting → authenticated → running → quiescing → exporting → verified → destroying → destroyed`

Any failure, timeout, cancellation, disconnect or host restart enters reconciliation and then destruction. If ownership or hypervisor state cannot be established, the run becomes `quarantined` and the broker remains unavailable; it must not silently resume or reuse a partially trusted VM. A state transition is keyed by the host-generated run ID and nonce digest and is idempotent.

### 15.2 Provisioning and identity

1. Preflight the host edition/features, hypervisor service, virtualization capability, available CPU/memory/disk capacity, approved image signature/digest and fixed profile. Unsupported or ambiguous hosts return `sandbox_unavailable`.
2. Create a fresh VM and per-run disposable overlay from the exact approved immutable image. Do not reuse mutable VM state, checkpoints or prior worker disks as a trusted base. Store the VM ID/CID from the hypervisor management plane in a host-owned run handle; never accept it from the guest.
3. Attach only a minimal read-only source snapshot and the approved dedicated result channel. Do not mount the repository root, profile, application data, browser data, secrets, signing keys or writable host output directories.
4. Configure a private/no-uplink virtual switch and explicit host firewall deny rules. Verify egress denial from both host and guest. Hyper-V sockets/VSOCK carry the result channel; they do not prove network isolation.
5. Windows connects to the exact Hyper-V VM ID and registered service GUID; Linux connects to the exact hypervisor-assigned CID and dedicated VSOCK port. Wildcard VM IDs and `CID_ANY` are forbidden for per-run result traffic. Recheck the VM identity and lifecycle state immediately before and after handshake.

### 15.3 Guest identity, quotas and export

- The measured guest agent runs as a dedicated service identity. The untrusted build identity cannot read its memory, session secret, ephemeral signing key, service IPC or control socket.
- The host generates the one-time 256-bit secret and challenge only after connecting to the exact hypervisor-identified endpoint. The guest agent proves key possession with HMAC; the ephemeral Ed25519 key signs the exact output receipt. Secrets remain memory-only and are discarded after the run.
- Enforce vCPU, memory, disk and wall-clock ceilings at the host/hypervisor boundary. The guest agent additionally enforces process count, file count, staging size, output size and log size. Host measurements are authoritative; guest-reported values are not enforcement evidence.
- Export only the exact sorted output manifest through the authenticated bounded channel. Verify the signature and archive bytes before the one-use anchor consume step. Publish only inert bytes through the existing POSIX/Windows quarantine writers; never extract or execute the returned archive.

### 15.4 Cancellation, crash and recovery

- On normal completion, failure, cancellation or timeout: stop accepting output, close the channel, invalidate the nonce, request graceful guest shutdown, then hard-stop and destroy the exact VM if needed. Remove only the run-owned overlay and staging files after verifying their identity. Confirm that the VM is absent, its disk is detached and no channel/session remains.
- On a lost create/start response, reconcile by the unique host-generated run tag and exact hypervisor record before retrying. Never create a second VM while the first operation is ambiguous.
- On host restart, enumerate only VMs carrying the broker's authenticated ownership tag; compare them with the host journal and hypervisor state. Destroy stale owned VMs; never delete an unrecognized VM. Do not resume a VM from a saved checkpoint.
- If cleanup, identity verification, secret invalidation or disk removal is uncertain, mark the broker unhealthy, preserve diagnostic evidence without secrets and block new worker launches until manual reconciliation.

### 15.5 Required lifecycle tests

Test duplicate start, lost create response, wrong VM ID/CID, wildcard listener rejection, stale/replayed nonce, wrong service GUID/port, guest-agent impersonation, build-to-agent IPC access, output mutation after freeze, cancel-vs-export races, VM crash, host restart, timeout, quota breach, attempted egress, disk/overlay cleanup, stale owned-VM cleanup and refusal to delete unmanaged VMs. Run adversarial escape and no-egress tests against the actual supported VM image/hypervisor; mocks cannot establish F3 acceptance.

**Status:** this section is a design contract only. The pure reducer prototype is documented in Section 16; no VM lifecycle broker, Hyper-V socket/AF_VSOCK adapter, guest agent, VM image, network enforcement or real worker exists. Keep `BUILTIN_BACKEND_REGISTRY` empty and dependency installation/generated-code execution disabled.

## 16. Pure host VM lifecycle reducer prototype — 2026-12-07

`src/yaa_lite/factory/worker_vm_lifecycle.py` now provides a deterministic, fail-closed reducer for the broker lifecycle contract. It performs no hypervisor, socket, process, filesystem or network I/O and is not registered as a build backend. The only legal success path is:

`requested → preflighted → provisioned → starting → authenticated → running → quiescing → exporting → verified → destroying → destroyed`

The reducer binds the request to the run/nonce/manifest/image/profile and exact resource/network policy digests. Provisioning evidence must identify a fresh VM, immutable image, per-run overlay, host-generated ownership tag, no writable host mounts, no-uplink network, denied egress and enforced host resource limits. Startup rechecks the exact VM ID and rejects checkpoints or loss of those controls. Hyper-V sessions must bind the exact VM ID and service GUID; VSOCK sessions must bind the hypervisor-assigned CID and fixed port. Build and agent identities must be distinct. Output cannot advance until staging is frozen and the exact manifest/archive/receipt have been accepted by the existing output verifier.

Cancellation, timeout, disconnect, host restart, identity mismatch, policy violation, quota breach or build failure moves the record to `quarantined`; a quarantined run cannot resume. Destruction is accepted only for the exact host ownership tag and only marked complete after the VM and overlay are absent, the channel is closed and the session secret is discarded. Exact duplicate last events are idempotent; reusing an event ID with different evidence is rejected. The reducer's marker is not copied by `dataclasses.replace()`.

The typed event objects are **not authenticated evidence**. A future broker must construct them from trusted hypervisor/OS measurements and persist the state in the independent monotonic journal before using the reducer. The prototype cannot prove no-egress, quota enforcement, peer identity, cleanup or rollback resistance by itself. Its 30 local tests validate only the reducer contract. No VM, provider, credential, transport adapter, guest agent or executable backend was created; keep the built-in registry empty and execution disabled.

## 2026-12-29 — Exact endpoints and cleanup history

The non-executing reducer rejects nil UUIDs and the unsigned 32-bit wildcard for either a VSOCK guest CID or port. The ownership tag uses the domain `yaa-worker-vm-owner-v2` and the canonical complete lifecycle request, including transport, output manifest and both policy digests. A v1 tag must never authorize cleanup under v2. There is no deployed backend or migration of existing VM resources.

Each accepted event ID is reserved for the run. Only the exact immediately preceding event may be retried idempotently. Cleanup retains the most recent failure code and the ordered history of prior failures, including an interruption during cleanup. A destroyed VM can still represent a failed run. Destruction alone cannot authorize publication.

These checks cover in-memory transitions. A production broker still needs independent durable replay protection, trusted host measurements, reviewed isolation and verified cleanup on each target platform. Execution stays disabled.

## 2026-12-29 — Offline lifecycle journal replay

`worker_vm_recovery.py` accepts canonical UTF-8 JSON in the `yaa-worker-vm-journal-v1` format. The envelope holds only the protocol and the ordered events. Each accepted transition appears once. The caller supplies the original request, expected sequence and expected history SHA-256 separately. Replaying the reducer reconstructs identities and phase without trusting serialized state fields. A missing, extra, duplicated, invalid or changed transition blocks recovery.

The prototype caps input at 1 MiB and 256 events. An oversized journal or a restart that would exceed those limits requires manual reconciliation. Do not truncate history to fit. For a live phase the recovery plan proposes a deterministic host restart transition into quarantine. The broker must compare and commit this transition against the exact independently observed head before considering cleanup. An already quarantined or destroyed run needs no new transition. A lost commit response requires rereading the authoritative head.

The function performs no I/O. It does not authenticate checkpoints, persist events, inspect live VM ownership, authorize cleanup or grant execution. Matching an old log against an old checkpoint cannot reveal rollback. An independently operated current checkpoint service and trusted host measurements remain mandatory.
