# Worker-run independent anchor provider conformance

**Status:** Provider-neutral acceptance contract only. No production provider is selected, deployed or accepted.

## 1. Purpose

The F3 worker publication journal requires an independent, durable anchor that prevents two different outputs from consuming the same worker nonce and prevents a previously published artifact from being rolled back or silently replaced. The current WorkerRunReceiptAnchor protocol exposes read(nonce_sha256) and atomic compare_and_set(nonce_sha256, expected, replacement). In-memory fake-anchor tests validate state-machine logic, not production durability or independence.

## 2. Required adapter semantics

Every candidate adapter must provide:

- **Linearizable per-nonce reads and CAS:** a successful compare-and-set is atomic for one nonce key; concurrent conflicting transitions have exactly one winner.
- **Durability across clients and process restarts:** a new client/process reads the committed state. A local cache or app-profile database is not authoritative.
- **Exact state binding:** bind nonce digest, run ID, manifest digest, receipt digest, archive digest, artifact ID and lifecycle phase. Reject any changed field or same-sequence/different-digest equivocation.
- **No silent TTL/eviction:** consumed/publishing/published records cannot expire or be garbage-collected while an artifact, receipt or retry can still be presented.
- **Idempotent recovery:** exact retries return/reconcile the same state. Conflicting retries fail closed. A lost response after a committed CAS is resolved by a fresh read; never assume the write failed.
- **Authenticated evidence:** each transition returns a verifiable receipt binding the previous and new state, monotonic sequence, provider identity and transition digest. Pin provider trust roots outside ordinary profile backups.
- **Independent rollback resistance:** restoring the provider's own database or backup must not roll the authoritative sequence backward. Use a separately operated monotonic witness or independently monitored append-only transparency evidence.
- **Fail-closed availability:** timeouts, stale reads, provider disagreement, invalid signatures, unknown sequence, expired trust bundle or monitor outage block publication and execution.

## 3. Required conformance tests

A provider-specific test module must run the shared conformance cases against two or more independently constructed adapter clients and, where possible, separate processes:

1. Empty key returns no state.
2. First insert-if-absent succeeds; a second insert with the same empty expectation fails.
3. Exact read-after-write returns the committed state from a different client.
4. A stale expected state cannot overwrite a newer state.
5. At least 32 independently constructed clients racing different replacements from the same expected state produce exactly one successful CAS.
6. Exact idempotent retry returns the same state/receipt; changed run, manifest, receipt or archive digest is rejected.
7. A simulated lost response after commit is reconciled by reading the committed state; no duplicate transition is created.
8. Restarting the adapter process does not lose or regress the state.
9. Same sequence with a different payload digest is rejected as equivocation.
10. Restore/rollback of the primary provider store is detected by the independent witness and blocks the operation.
11. Invalid, revoked, expired or wrong-scope provider signatures are rejected.
12. Witness/monitor disagreement or outage fails closed and produces a recoverable diagnostic, not a success result.

The suite must include adversarial race, crash-window, stale-cache, replay, equivocation and backup-restore scenarios. Fake in-memory adapters may test the harness but cannot satisfy provider acceptance.

## 4. Evaluation of the current candidate

Cloudflare SQLite-backed Durable Objects plus Rekor remains an unselected candidate only. Durable Objects provide strongly consistent per-object transactional storage, but documented 30-day point-in-time recovery means the object alone is not a monotonic anchor. Rekor provides an append-only verifiable log, but Sigstore explicitly requires third-party monitoring to detect misbehavior. A candidate must therefore pair a CAS service with independent log witnesses/monitors and test rollback recovery.

## 5. Operational approval gate

Do not deploy, create provider credentials, enable billing, choose a paid plan or claim production anti-rollback until the owner approves cost/operations and an independent security review accepts the provider, trust-root lifecycle, witness independence, monitor topology, incident response and recovery process.


## 6. Repository conformance harness

The repository includes a reusable helper at tests/worker_run_anchor_conformance.py. Provider-specific tests can call it with a factory that creates fresh clients for the same authoritative store. It checks insert-if-absent, cross-client read-after-write, stale CAS rejection, 32-client concurrent single-winner transitions, nonce-key binding, lost-response reconciliation, exact retry and rejection of tampered run/manifest/receipt/archive identity fields.

The helper is exercised by tests/test_factory_worker_run_anchor_conformance.py against a persistent SQLite test adapter that opens a new connection for each operation. This verifies the harness and state contract across independent client objects. **The SQLite adapter is test-only and is not an independent production anchor.** It does not prove external rollback resistance, signed provider receipts, witness independence or monitor recovery; those remain mandatory provider-specific acceptance tests.
