# F3 Independent Anchor Provider Conformance Contract

**Status:** Provider-neutral requirements and test guidance. No production provider has been selected, deployed or accepted.
**Current implementation:** `backend_review_anchor.py` and `worker_run_anchor.py` define injected protocols; `worker_run_anchor_receipts.py` verifies provider-signed transition receipts and their per-nonce chain. Existing in-memory/SQLite anchors are test doubles only.
**Security gate:** No dependency installation or generated-code execution is permitted until F2.1 and F3 are independently accepted.

## 1. Required trust boundary

The anchor is a separately operated, independently administered state service. It must not be:
- The same local SQLite/profile database as the assistant.
- A file in the project workspace, user profile, backup archive or VM disk.
- A service credential, signing key or writable endpoint available to the guest build process.
- An eventually consistent cache, object-store overwrite, or best-effort log without atomic conditional updates.

The host broker alone receives a narrowly scoped credential. The guest receives neither the anchor credential nor network access to the anchor. Anchor administrators and recovery credentials must be separated from the assistant host's normal user/admin boundary. Provider selection and deployment require a separate threat review and explicit approval if any paid service or new account is involved.

## 2. Minimum storage API semantics

An adapter must implement the existing provider-neutral operations:

- `read(key)`: return the current complete immutable record or absence.
- `compare_and_set(key, expected, replacement)`: atomically replace only if the current record is exactly equal to `expected` (or absent when expected is null), returning a real boolean.

The provider must offer all of these properties:

1. **Linearizability:** every successful read/CAS appears in one global total order for a key. Concurrent writers cannot both successfully replace the same expected state.
2. **Durability before acknowledgement:** after a successful CAS response, the exact replacement survives process restart, service restart and ordinary failover.
3. **Strong read-after-write:** a subsequent read through any serving replica returns the committed value or a newer value, never a stale earlier state.
4. **Exact conditional write:** compare every identity and digest field, not only an integer revision or phase label.
5. **No silent expiry:** anti-replay tombstones and highest-epoch records do not expire while their associated challenge, signer or review trust remains valid. Prefer indefinite compact tombstones. Any retention policy must be formally proven not to reopen a replay or rollback window.
6. **No unobserved rollback:** backup restore, region failover and administrative recovery must preserve the high-water mark or be detected by an independently controlled witness. A service that can silently restore an old snapshot does not satisfy the contract.
7. **Fail closed:** unavailable, malformed, timed-out or ambiguous responses are not success. Reconcile by reading the exact key and compare the full expected record before retrying.
8. **Bounded records:** enforce a small documented record-size limit, strict schema/version validation, key namespace separation and bounded request deadlines.
9. **Authenticated transport:** TLS with certificate validation; preferably mutually authenticated service identity. Credentials rotate and are stored only by the host broker.
10. **Auditability:** append-only administrative and mutation audit evidence with actor, time, key digest, before/after record digests and request correlation ID. Do not log raw nonce/session secrets.

A provider with only per-region eventual consistency, last-write-wins semantics, expiring keys or best-effort writes is not acceptable.

## 3. Worker nonce and artifact publication record

The key is a domain-separated digest, never the raw nonce:

`key = SHA256("yaa-worker-run-v1:" || nonce)`

The immutable identity fields are:
- nonce SHA-256;
- run ID;
- project manifest SHA-256;
- signed receipt SHA-256;
- validated archive SHA-256.

The monotonic phase is exactly:

`consumed → publishing → published`

The `publishing` record binds a deterministic artifact ID. The `published` record additionally binds the final verified artifact SHA-256, which must equal the authenticated archive SHA-256. No transition may move backward. A different receipt, manifest, archive digest, artifact ID or final digest under the same nonce is a hard conflict.

The existing state dataclass and transition helpers enforce local shape and state transitions; only a real provider can establish global atomicity/durability. The provider must preserve tombstones for consumed nonces indefinitely or for a formally justified period exceeding all possible replay sources, backups, queued jobs and receipt validity. A finite short TTL is not acceptable by default.

## 4. Backend review anti-rollback record

Use a separate key namespace:

`key = "yaa-backend-review-v1:" || backend_id`

The record binds backend ID, monotonic review epoch and exact signed-attestation digest. Rules:
- Lower epochs are rejected.
- Same epoch + same digest is idempotent.
- Same epoch + different digest is equivocation and is rejected.
- Higher epochs advance only through atomic CAS.
- Revocation and emergency recovery must never lower the accepted epoch.
- Trust-root rotation must be authorized out-of-band and logged; ordinary profile restore cannot reset the root pin or epoch.

Catalog sequence/digest anchoring is a separate namespace and policy. Do not accidentally share epoch counters or schemas across catalog, backend review and worker-run records.

## 5. Lost-response and retry protocol

For every mutation:
1. Read the current complete record.
2. Validate the allowed state transition locally.
3. CAS the exact expected record to the exact replacement.
4. If the response is lost or times out, read again.
5. Treat the operation as successful only if the observed record exactly equals the intended replacement or a valid later state for the same immutable identity.
6. Treat any conflicting identity, older state, malformed record or unavailable read as unresolved/fail-closed. Do not issue a new nonce, create a second artifact or replay an external side effect blindly.

The host publisher must independently verify final artifact bytes before advancing `publishing → published`. The anchor does not itself prove that a file was written correctly; the host-side publisher and final digest check supply that evidence.

## 6. Mandatory adapter conformance suite

Every production adapter must pass the same provider-neutral suite on its real service instance, not only a fake:
- insert-if-absent: exactly one winner across at least 32 simultaneous clients;
- exact-value CAS: stale expected records cannot overwrite a newer record;
- cross-process and cross-region read-after-write;
- concurrent phase transitions cannot skip or reverse states;
- same-epoch/different-digest and same-nonce/different-receipt conflicts fail;
- lost response after commit reconciles to the exact committed record;
- timeout before commit remains unresolved and does not claim success;
- service restart/failover preserves the high-water mark;
- expired credentials, wrong tenant, guest identity and unauthorized principal are rejected;
- backup/restore to a prior snapshot is detected or impossible under the provider's accepted recovery design;
- tombstones remain after ordinary retention/cleanup jobs;
- audit evidence is emitted without raw nonce, session secret, private key or user data;
- provider outage prevents new worker dispatch and artifact publication.

The repository tests include 32 independently constructed clients racing conflicting CAS transitions, nonce-key/state binding checks, and strict signed-receipt/chain verification. These are useful algorithm and cryptographic-verifier tests only; they are not provider conformance evidence.

## 7. Provider evaluation and deployment gate

Before selecting a provider, compare:
- documented consistency/CAS guarantees and failure modes;
- durability, replication, recovery/restore and anti-rollback properties;
- regional behavior and cross-region linearizability;
- retention/tombstone controls;
- identity, key management, audit export and administrator separation;
- rate limits, availability, data residency, privacy and total cost;
- operational ownership, incident response and exit/export plan.

Do not infer these guarantees from product marketing or a successful demo. Review authoritative provider documentation and test the actual account/region/configuration. Do not incur charges or create paid infrastructure without owner approval. If no provider satisfies the contract, keep the anchor unavailable and F3 disabled.

## 8. Current status and next implementation boundary

- Protocols and local state-machine helpers exist.
- In-memory fake anchors and race tests are not independent durability or linearizability evidence.
- No production CAS adapter, account, service credential, retention configuration, audit integration or recovery procedure exists.
- POSIX and native Windows host quarantine publishers exist as non-executing prototypes; Windows-native integration tests have passed hosted CI. Neither publisher is a sandbox or a production worker backend.
- `worker_run_anchor_receipts.py` verifies pinned-provider Ed25519 receipts, provider/namespace scope, record and transition digests, per-nonce sequence continuity and the exact `consumed → publishing → published` chain. No provider signs or serves these receipts yet.
- No production CAS adapter, account, service credential, independent witness/monitor, retention configuration, audit integration or rollback-recovery procedure exists.
- No Hyper-V/AF_VSOCK transport adapter, VM lifecycle broker, guest-agent separation, measured egress isolation or resource enforcement is implemented.
- No independent F3 security review has been performed.

**Decision:** keep the built-in backend registry empty, dependency acquisition/installation disabled, generated-code execution disabled, and PR #8 Draft. The Hyper-V/VSOCK lifecycle contract and pure state reducer now exist, but no host transport adapter, broker, VM or worker exists. The next host-side implementation slice requires an available Windows/Hyper-V environment and independent security review; it must remain fail-closed and must not register or launch a worker before those gates. Production anchor selection remains a separately approved operational decision.


## 9. Repository-local concurrency probes (2026-12-07)

The test suite now exercises simultaneous exact worker nonce replays, conflicting receipts sharing a nonce, concurrent artifact-publication reservations, concurrent exact backend-review acceptance, and concurrent same-epoch/different-digest review attestations. The tests use a thread-safe in-memory CAS implementation and establish state-machine race behavior only. They do not prove distributed linearizability, persistence, failover durability, retention or anti-rollback of a real provider. Production adapter acceptance must run the conformance suite against the real service as specified above.


## 10. Provider-signed worker-run transition receipts — 2026-12-07

Every successful production worker-run anchor mutation must return a signed immutable receipt. A boolean CAS result or an unsigned state snapshot is insufficient evidence for a remote provider adapter. The receipt is provider evidence only: it does not prove provider independence, linearizability, durability or rollback resistance.

### 10.1 Envelope and payload

The strict UTF-8 JSON envelope has exactly these fields:

```json
{
  "schema_version": 1,
  "key_id": "provider-signing-key-id",
  "payload": {
    "schema_version": 1,
    "provider_id": "pinned-provider-instance",
    "namespace": "yaa-worker-run-v1",
    "sequence": 1,
    "previous_record_sha256": null,
    "record": {
      "nonce_sha256": "<sha256>",
      "run_id": "<run-id>",
      "manifest_sha256": "<sha256>",
      "receipt_sha256": "<sha256>",
      "archive_sha256": "<sha256>",
      "phase": "consumed",
      "artifact_id": null,
      "published_sha256": null
    },
    "record_sha256": "<sha256-of-canonical-record>",
    "transition": "consume",
    "transition_sha256": "<sha256-of-canonical-transition>",
    "issued_at": "2026-12-07T05:00:00Z"
  },
  "signature": "<canonical-ed25519-base64>"
}
```

The signature covers canonical JSON of `{schema_version, key_id, payload}` using sorted keys, UTF-8 and compact separators. Duplicate JSON keys, unknown fields, non-standard numeric constants, noncanonical timestamps/base64, oversized envelopes and malformed state records are rejected. The key ID is part of the signed statement.

`record_sha256` is SHA-256 over the canonical complete `WorkerRunReceiptState`. `transition_sha256` is SHA-256 over canonical JSON binding protocol identifier, provider ID, namespace, nonce digest, sequence, previous-record digest, new-record digest and transition name. The raw nonce and session secret are never included.

### 10.2 Sequence and lifecycle rules

Sequence is monotonic per nonce key, not a provider-global counter:

| Sequence | Previous record | Transition | Required new phase |
| --- | --- | --- | --- |
| 1 | `null` | `consume` | `consumed` |
| 2 | Exact sequence-1 record digest | `reserve_publication` | `publishing` |
| 3 | Exact sequence-2 record digest | `publish` | `published` |

Each transition must preserve nonce/run/manifest/worker-receipt/archive identity. The publishing transition chooses one artifact ID; the final transition must preserve that ID and set `published_sha256` exactly to the authenticated archive digest. No fourth transition, phase skip, rollback, identity change or artifact substitution is valid. Exact retries return the existing signed receipt rather than minting another sequence.

### 10.3 Key trust and verification

- Pin Ed25519 public keys outside the project/profile/backup trust boundary. Each key has a bounded validity window and explicit provider-ID and namespace scopes.
- Pin the expected provider instance identity separately from the receipt. A provider-controlled `provider_id` is not self-authenticating.
- Reject unknown and revoked keys. Historical receipts may be verified after key expiry only when `issued_at` was inside that key's validity window; emergency revocation invalidates the key immediately.
- `verify_signed_worker_anchor_receipt()` checks the signature, provider/key scope, canonical fields, record digest, transition digest, bounded sequence and (when supplied) the exact expected CAS replacement state. `verify_worker_anchor_receipt_transition()` checks one predecessor edge; `verify_worker_anchor_receipt_chain()` requires a complete chain from the initial consume record.
- The client must retain/obtain the last independently trusted sequence checkpoint. A valid signature over an older receipt does not itself prove that the provider has not rolled back. A separate monotonic witness/monitor and provider recovery evidence remain mandatory.

The current verifier is implemented in `src/yaa_lite/factory/worker_run_anchor_receipts.py` and covered by `tests/test_factory_worker_run_anchor_receipts.py`. It is not connected to a production adapter and does not authorize worker dispatch or publication.

## 11. Provider adapter acceptance additions

In addition to Section 6, the real provider adapter must prove that every successful mutation returns a signed receipt whose sequence and previous digest match the committed record; exact retries return the same committed receipt; conflicting concurrent writes cannot produce two valid successors; key rotation preserves historical verification; emergency revocation blocks the revoked key; and provider restore/failover cannot return an older receipt without an independently detected witness alarm. The 32-client race and signature-verifier tests in this repository remain local algorithm tests until run against a real, independently operated provider.

## 12. Reusable signed-adapter conformance helper — 2026-12-07

`tests/worker_run_anchor_signed_conformance.py` defines the provider-neutral test client contract:

- `read_signed(nonce_sha256)` returns the latest immutable signed receipt or `None` when the nonce is absent.
- `compare_and_set_signed(nonce_sha256, expected, replacement)` returns the exact committed signed receipt on success or exact idempotent retry, and `None` on a CAS conflict. It must not mint a new sequence for an exact retry.

The helper verifies the initial consume receipt, exact cross-client read-after-write, stale expected-state rejection, 32 independently constructed clients competing to reserve distinct artifact identities, exactly one winning sequence-2 signed receipt, the final sequence-3 publish receipt, exact retry byte identity, conflicting reservation rejection, lost-response-after-commit reconciliation and timeout-before-commit non-success. It verifies the complete signed receipt chain with the pinned verifier.

`tests/test_factory_worker_run_anchor_signed_conformance.py` supplies a persistent SQLite signer/adapter solely as a local test double. It does **not** establish independent administration, distributed linearizability, cross-region visibility, failover durability, anti-rollback, audit retention or protected key custody. A real provider-specific test must run the same helper against the actual service and separately pass every operational/recovery requirement in Sections 6–7 and 11.

The helper is not connected to application runtime, does not select a vendor, create credentials or authorize worker dispatch/publication. Keep production provider selection and deployment separate, and keep F3 execution disabled.
