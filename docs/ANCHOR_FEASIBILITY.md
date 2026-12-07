# Independent Monotonic Anchor — Platform Feasibility

**Status:** Research and design decision record only. No production adapter is implemented or accepted.
**Scope:** F2.1 anti-rollback/equivocation protection for signed catalog and trust-bundle receipts.

## 1. Required security property

The anchor must provide a durable, independent sequence-and-digest state for each catalog/trust-bundle identity. It must support an atomic compare-and-set transition and return a verifiable receipt.

It must detect or reject lower-sequence rollback, same-sequence/different-digest equivocation, stale expected-state writes, concurrent writers, replay after application profile restore, ambiguous writes where the client loses the response, and missing/unavailable/corrupt/inconsistent state.

The anchor must be outside ordinary application backups and profile restore. A local encrypted SQLite ledger remains useful for crash recovery, but is not an independent monotonic anchor.

## 2. Platform findings

### Windows TPM / TBS

Microsoft describes TPM Base Services (TBS) as the API that centralizes and schedules TPM access. Microsoft recommends higher-level Key Storage APIs for cryptographic key storage/signing use cases rather than using TBS directly. The separate TBS resource-virtualization documentation explicitly says TPM counters and NV storage are not virtualized by TBS and must be cooperatively shared among software stacks.

Implications:

- TBS is a low-level TPM command transport, not an application-managed monotonic-counter service.
- A real NV-counter adapter would need a supported provisioning/authorization/retirement lifecycle, index ownership/collision handling, firmware/device compatibility and failure recovery.
- Do not infer that a present TPM, successful TBS context creation or hardware-backed signing key proves that an app-specific NV counter can be safely provisioned and used by a standard user.
- Do not ship a raw TPM command adapter as a production anchor without a documented lifecycle, hardware matrix and independent security review.

References:
- [Microsoft — TPM Base Services](https://learn.microsoft.com/en-us/windows/win32/tbs/tpm-base-services-portal)
- [Microsoft — TBS Resource Virtualization](https://learn.microsoft.com/en-us/windows/win32/tbs/resource-virtualization)
- [Microsoft — Using TBS](https://learn.microsoft.com/en-us/windows/win32/tbs/using-tbs)

### Android Keystore / StrongBox

Android Keystore can keep key material non-exportable and, where supported, bind keys to a TEE or StrongBox. The Android documentation describes StrongBox secure storage, a secure timer, reboot notification and key attestation. The public Keystore API documentation reviewed here does not expose an application-level monotonic counter or atomic compare-and-set storage API.

Implications:

- StrongBox is useful for device-bound signing/attestation keys, not a portable app-level monotonic counter.
- A hardware-backed key can protect signing operations, but it does not by itself prove that an application-supplied sequence value has not been rolled back.
- Android device capability and security level vary; feature detection and attestation are required even for the key-storage use case.
- Do not label StrongBox KeyMint as the production MonotonicCatalogAnchor implementation.

Reference:
- [Android Developers — Android Keystore system](https://developer.android.com/privacy-and-security/keystore)

## 3. Transparency-log option

Sigstore Rekor provides an append-only transparency log for signed supply-chain metadata. Its documented features include inclusion proofs, verifiable log integrity and signed Merkle tree heads/timestamps. Sigstore also documents that long-term trust requires monitoring; short windows can permit a log operator to forge timestamps, and independent monitoring is important.

Potential use:

- Publish only the catalog/trust-bundle identity, sequence, canonical envelope digest, previous receipt digest and signer/root identifiers.
- Keep user-specific data, local paths, secrets and private package inventories out of the log.
- Verify inclusion proofs, signed tree heads and consistency proofs; retain the signed tree-head evidence.
- Operate independent monitors/witnesses that compare tree heads and report equivocation.

Limitations:

- A transparency log is an append-only audit layer, not automatically an atomic compare-and-set key/value service.
- Concurrent conflicting entries may both be appended; clients must detect and reject equivocation rather than assuming the log serialized the writes.
- A cached old tree head alone does not prove freshness after a profile restore or prolonged offline period.
- Rekor should not be treated as a drop-in implementation of the existing MonotonicCatalogAnchor protocol without a separately specified serialization/consistency design and independent monitoring.

References:
- [Sigstore — Rekor overview](https://docs.sigstore.dev/logging/overview/)
- [Sigstore — Security model](https://docs.sigstore.dev/about/security/)

## 4. Candidate architecture — not yet selected

A practical cross-platform candidate is a separately operated remote witness service with:

1. An atomic compare-and-set operation for identity, sequence, payload digest and previous receipt digest.
2. A signed receipt binding the identity, new sequence/digest, previous receipt and witness transaction ID.
3. Durable storage and replication outside the app's backup/restore domain.
4. A separate operational/security boundary from the catalog signer and application profile.
5. An append-only audit trail, preferably with independent transparency-log publication and monitor/witness checks.
6. Explicit key rotation, incident recovery, availability objectives, retention and privacy policy.

The service provider is deliberately **not selected** in this document. A provider must be evaluated for atomic conditional writes, durability, operator independence, export/recovery, cost/free-tier limits, data location, account recovery and auditability before implementation.

Fail-closed policy:

- If the witness cannot provide a fresh verified state, do not authorize a new catalog/trust-bundle release.
- If a write response is lost, query and reconcile the exact transaction/receipt; never blindly replay an uncertain write.
- If two valid entries claim the same sequence with different digests, mark the identity conflicted and block release until an owner-controlled recovery procedure resolves it.
- A cached receipt may support local inspection, but cannot authorize a new release while the anchor is unavailable.

## 5. Acceptance tests required before production

- Concurrent compare-and-set with identical and conflicting replacements.
- Same sequence/same digest idempotence; same sequence/different digest rejection.
- Lost-response reconciliation and restart after each write boundary.
- App profile, SQLite and full-backup rollback.
- Device replacement, TPM clear, StrongBox unavailable and key re-enrollment.
- Witness outage, stale read, network partition, rate limiting and clock skew.
- Witness receipt signature corruption, wrong identity, wrong previous receipt and wrong digest.
- Transparency-log inclusion/consistency proof verification and monitor disagreement.
- Key rotation, root revocation and emergency recovery.
- Independent security review of the complete service, storage, operational controls and client verifier.

## 6. Decision

Do not implement a speculative Windows TPM NV or Android StrongBox counter adapter. Keep the injected MonotonicCatalogAnchor protocol and fake anchors for deterministic tests. Evaluate a provider-neutral remote atomic-CAS witness, with a transparency log as an audit layer, only after the owner selects an operational provider and the threat model/availability requirements are reviewed.

Until then, F2.1 production anti-rollback acceptance remains **OPEN**, and dependency installation/generated-code execution remain disabled.

## 7. Concrete low-cost CAS candidate — Cloudflare Durable Objects + Rekor

This is a researched candidate, **not a selected provider or deployed service**.

Cloudflare SQLite-backed Durable Objects are a technically plausible CAS engine:

- Cloudflare documents each Durable Object as a uniquely addressed, single-threaded coordination instance with private, strongly consistent, transactional storage.
- SQLite-backed storage operations are transactionally isolated; the storage API supports explicit transactions. Cloudflare recommends Durable Objects for strong coordination and serialized per-resource state.
- A deterministic Durable Object ID per catalog identity could serialize CAS updates for that identity, while different catalog identities remain independent.
- Current Workers Free documentation lists Durable Objects on the Free plan with 100,000 requests/day and 13,000 GB-seconds/day; SQLite storage includes 5 million row reads/day, 100,000 row writes/day and 5 GB total storage. Free-limit exhaustion causes operations to fail rather than silently exceeding the quota.

Important caveat:

- SQLite-backed Durable Objects expose point-in-time recovery that can restore a database to any point in the previous 30 days. Therefore a Durable Object database alone is not a sufficient independent anti-rollback anchor against privileged account/operator recovery or compromise.
- Pair it with an independently operated transparency log such as Rekor. Every accepted transition should bind the signed catalog envelope digest, identity, sequence and previous receipt digest. Clients and independent monitors must verify inclusion/consistency and detect same-sequence equivocation.
- The DO state and Rekor append are not one atomic transaction. Use a durable pending/outbox state machine: reserve the CAS transition, append/verify the log entry, then mark the transition accepted. On restart or lost response, reconcile the deterministic entry before retrying. Never report acceptance before a verifiable inclusion receipt exists.
- If Rekor is unavailable, the DO has been restored behind the latest logged receipt, or monitors disagree, fail closed. A cached old DO row must not authorize a new release.

Official references:
- [Cloudflare — What are Durable Objects?](https://developers.cloudflare.com/durable-objects/concepts/what-are-durable-objects/)
- [Cloudflare — SQLite-backed Durable Object Storage](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/)
- [Cloudflare — Durable Objects Pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/)
- [Cloudflare — Durable Objects Limits](https://developers.cloudflare.com/durable-objects/platform/limits/)
- [Sigstore — Rekor overview](https://docs.sigstore.dev/logging/overview/)
- [Sigstore — Security model](https://docs.sigstore.dev/about/security/)

### Evaluation decision

Cloudflare Durable Objects + Rekor is the strongest concrete low-cost candidate found in this research pass, but it is not yet approved. Before implementation/deployment, verify account ownership, current free-tier quotas, data location, restore/rollback controls, authentication, signing model, Rekor query strategy, monitor independence, outage policy and security review. No Cloudflare account was accessed and no service was deployed.


## 2026-12-07 — current provider-evidence review and acceptance boundary

The Cloudflare Durable Objects + Rekor pairing remains an **evaluation candidate only**; no account was accessed, provider selected, service deployed, or paid infrastructure authorized.

Current official documentation reviewed:

- Cloudflare's Durable Objects pricing page lists Free-plan limits including 100,000 requests/day and 13,000 GB-seconds/day, with SQLite-backed DO read/write/storage quotas. Free-plan overages fail requests rather than silently converting to paid usage; account plan and billing controls must still be verified before any deployment. See [Durable Objects pricing](https://developers.cloudflare.com/durable-objects/platform/pricing/).
- Cloudflare documents point-in-time recovery for SQLite-backed Durable Objects over a 30-day window. This is useful operational recovery, but it means a DO's own storage history is not a sufficient independent monotonic anti-rollback anchor. See [Durable Objects storage and recovery](https://developers.cloudflare.com/durable-objects/platform/storage-options/).
- Sigstore's security model says Rekor's append-only log needs monitoring; without third-party monitors, log misbehavior may go undetected. The public Rekor service documents 99.5% availability SLO and provides monitoring/auditing guidance. See [Sigstore security model](https://docs.sigstore.dev/about/security/) and [Rekor overview](https://docs.sigstore.dev/logging/overview/).

A viable candidate would therefore need more than a Durable Object row: an independently operated, linearizable CAS witness; append-only signed transition evidence; at least two independently operated consistency monitors/witnesses; pinned trust roots and rotation/revocation; and fail-closed reconciliation after rollback, equivocation, outage or lost responses. Rekor's public log alone is not the CAS witness, and a Durable Object restored from PITR alone is not the monotonic anchor.

### Next provider-neutral engineering gate

A reusable provider-neutral conformance helper now exists in tests/worker_run_anchor_conformance.py. It checks fresh-client visibility, exact per-nonce CAS, stale-state rejection, concurrent single-winner transitions, lost-response reconciliation, exact retry and tampered identity-field rejection. It is exercised against a persistent SQLite test-only adapter; that verifies the harness, not production independence or rollback resistance. Provider-specific acceptance must still add signed receipts, cross-process persistence, equivocation, independent rollback witness and monitor recovery.

No provider should be selected or deployed until the owner approves the operational model/cost and an independent security review accepts the full trust and recovery design.


## 8. Provider-signed worker-run receipt contract — 2026-12-07

The F3 worker-run anchor now has a provider-neutral signed-receipt schema and local verifier. A pinned Ed25519 key signs provider ID, namespace, per-nonce sequence, previous-record digest, complete record, record digest, transition digest and issue time. The verifier requires the exact three-step lifecycle chain and rejects provider/key-scope mismatch, revocation, signature/digest tampering, sequence gaps and phase/identity substitution. See `F3_ANCHOR_PROVIDER_CONFORMANCE.md` Sections 10–11 and `worker_run_anchor_receipts.py`.

This signature authenticates the provider's statement; it does not prove that the provider is independently operated, that its CAS is linearizable/durable, or that a privileged restore cannot roll it back. A separate monotonic witness/monitor, real-service concurrency/recovery tests and independent security review remain mandatory. No provider has been selected, deployed or credentialed.
