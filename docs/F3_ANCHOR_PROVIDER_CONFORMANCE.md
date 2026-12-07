# F3 Independent Anchor Provider Conformance Contract

**Status:** Provider-neutral requirements and test guidance. No production provider has been selected, deployed or accepted.
**Current implementation:** `backend_review_anchor.py` and `worker_run_anchor.py` define injected protocols. Existing in-memory anchors are test doubles only.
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

The repository tests now include concurrent in-memory protocol probes for one-use nonce consumption, conflicting receipts and idempotent publication reservation. These are useful algorithm tests only; they are not provider conformance evidence.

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
- The POSIX quarantine writer remains a prototype; Windows currently fails closed.
- No Hyper-V/AF_VSOCK transport adapter, VM lifecycle broker, guest agent separation, egress isolation or resource enforcement is implemented.
- No independent F3 security review has been performed.

**Decision:** keep the built-in backend registry empty, dependency acquisition/installation disabled, generated-code execution disabled, and PR #8 Draft. The next code task may implement the native Windows no-overwrite quarantine writer and its Windows-runner tests, but it must not register or execute a worker. Production anchor selection remains a separately approved operational decision.


## 9. Repository-local concurrency probes (2026-12-07)

The test suite now exercises simultaneous exact worker nonce replays, conflicting receipts sharing a nonce, concurrent artifact-publication reservations, concurrent exact backend-review acceptance, and concurrent same-epoch/different-digest review attestations. The tests use a thread-safe in-memory CAS implementation and establish state-machine race behavior only. They do not prove distributed linearizability, persistence, failover durability, retention or anti-rollback of a real provider. Production adapter acceptance must run the conformance suite against the real service as specified above.
