# F2.1 — Signed dependency catalog

**Status:** Cryptographic verification core implemented; production catalog operations remain open.  
**Scope:** Offline verification of signed Python/PyPI dependency metadata.  
**Safety boundary:** This module does not contact registries, download packages, install dependencies, unpack archives, launch subprocesses, build projects or execute generated code.

## Trust model

A catalog is accepted only when all of the following are true:

1. The envelope uses the supported schema and contains exactly the declared fields.
2. The key_id resolves to a 32-byte Ed25519 public key supplied by the caller's trusted-key store.
3. The key is not in the caller-supplied revocation set.
4. The Ed25519 signature verifies over canonical UTF-8 JSON for the payload.
5. The caller supplies a persisted minimum_sequence high-water mark; older catalog sequences are rejected.
6. The issue/expiry window is valid and no longer than 30 days.
7. Advisory check timestamps are no older than seven days and are not in the future.
8. Package entries are uniquely sorted after PEP 503 name normalization, pinned to exact versions and SHA-256 digests, and use the canonical HTTPS PyPI project URL.
9. License metadata is parsed with pinned license-expression 30.4.4 against SPDX License List 3.26 in strict validation mode; aliases are canonicalized and unknown identifiers are rejected. Custom LicenseRef/DocumentRef expressions are intentionally unsupported in catalog v1. Release additionally requires an explicit caller-supplied SPDX identifier allowlist; no license is implicitly approved. Advisory status is explicitly clear, affected or unknown.

The application must persist the highest accepted sequence for each catalog identity outside the catalog itself. The verifier deliberately requires the caller to provide that floor; it does not pretend that an in-memory default prevents replay across restarts. Key rotation and revocation are performed by updating the externally protected trust store and revocation set. No production public or private key is embedded in the repository.

## Application integration

- verify_signed_catalog(...) returns a VerifiedCatalog only after signature and payload validation.
- evaluate_dependency_release_gate(lock, catalog=..., license_policy=...) allows non-empty dependencies only when every locked name/version/SHA-256 tuple matches the verified catalog, the registry is approved, every SPDX identifier is in the explicit LicensePolicy allowlist and advisory status is clear. Omitting the policy blocks release.
- Missing, mismatched, affected or unknown metadata blocks the dependency release gate.
- create_spdx_sbom(..., catalog=...) includes verified source URLs and declared license expressions. Advisory status and IDs are preserved in SPDX sourceInfo, including affected findings; SBOM generation does not conceal a vulnerability finding.
- Without a verified catalog, existing fail-closed behavior remains: non-empty dependency sets are blocked and SBOM metadata stays NOASSERTION.

The initial implementation intentionally supports only pypi.org. Other ecosystems need separate registry-specific schemas and source verification; they must not be accepted by relaxing this allowlist.

## Current limitations and remaining acceptance

This is a signature-verification and policy-enforcement core, not a production catalog service. It does not yet include:

- An authoritative publisher that obtains and independently reconciles PyPI source, license and vulnerability/advisory data.
- A live ingestion pipeline, scheduled refresh, publisher signing infrastructure or protected private-key custody.
- Production trust-root provisioning, persistent anti-rollback storage, audited key rotation and emergency revocation distribution.
- Independent review of the catalog publisher, provenance process and license/advisory accuracy.

A valid signature proves that the configured key signed the payload; it does not prove that the publisher's source data is complete or correct. Do not enable dependency acquisition or execution on this basis alone. F3 OS-isolated execution remains a mandatory, separately reviewed gate before any generated project or package can run.

## Verification coverage

The 20 focused standalone verifier/policy tests use ephemeral Ed25519 test keys and cover signature tampering, unknown/revoked keys, strict JSON, canonical base64, expiry/future timestamps, sequence rollback, stale advisory data, source URL restrictions, SPDX syntax, package-name normalization, digest mismatch, missing metadata and affected/unknown advisories. The integrated verifier/policy core passed exact-head Windows/security and Android CI on development commit 01468df. Production publisher, live feed, key custody, persistent sequence storage and audited rotation/revocation remain open.


## Integrated verification record

The verifier/policy core was squash-merged into `codex/cognitive-development` at `01468df`. Windows/security and Android exact-head CI passed; see `docs/TEST_EVIDENCE.md` for run IDs, test counts, artifact IDs and digests. This does not certify a production catalog publisher or production signing.


## Strict SPDX parser hardening — pending exact-head CI

The ad-hoc grammar-only parser has been replaced by `license-expression==30.4.4` (with `boolean.py==5.0` pinned). The library's bundled SPDX License List 3.26 is newer than PEP 639's minimum 3.17 requirement. Catalog v1 deliberately rejects custom LicenseRef/DocumentRef expressions until the associated license text can be independently bound and reviewed. The exact-head CI rerun is required before this change is accepted. PyPI currently reports no provenance attestation for these parser distributions; exact versions are pinned and pip-audit must pass, but provenance remains a supply-chain caveat.


## 2026-12-06 — production publisher design gate and artifact-level metadata

The verifier/policy core remains an offline verifier. Do not implement a production publisher against the current v1 release-level record without resolving the distribution identity problem below.

### 1. Catalog v1 is not sufficient for a multi-file PyPI release

Current `CatalogPackage` represents one `(normalized_name, version)` with one SHA-256, one project-page URL and one SPDX license expression. PyPI releases can expose multiple distribution files for the same version, each with its own URL, SHA-256 and Core Metadata. The manifest/lock currently pins a version and SHA-256, so the catalog must prove that this exact digest belongs to a particular distribution.

Required schema direction for the production catalog:

- Represent a package release separately from its distribution artifacts.
- Include every accepted file as an artifact record with at least filename, package type, Python/platform compatibility metadata where available, yanked state, exact HTTPS file URL, file SHA-256, Core Metadata sidecar SHA-256 and the distribution's parsed `License-Expression`.
- Match a lock entry by normalized package name, exact version and exact file SHA-256. The artifact record supplies the filename and URL used to retrieve that exact byte stream; verify the downloaded bytes against the pinned SHA-256 before any later use.
- Treat license metadata as artifact-specific. If artifacts for the same release have different license expressions, preserve the per-artifact difference; never promote one value to the whole project.
- Reject ambiguous duplicate artifact identities, missing hashes, yanked artifacts selected for a new lock, unsupported metadata versions and missing/unverifiable license metadata. Unknown means blocked, not implicitly permissive.
- Make this a deliberate catalog schema-version change before production publication. Do not silently reinterpret existing v1 signed payloads.

PyPI's JSON API documents per-file release URLs and hashes, and explicitly warns that upload-time project metadata may not match the uploaded files. Each file may expose a `core-metadata` hash. Use the per-file metadata sidecar when advertised, verify its digest before parsing, and fail closed when it is absent or unverifiable. PEP 658/714 define the `.metadata` sidecar behavior. The Core Metadata specification states that `License-Expression` applies to the containing distribution archive, not to the project or other archives.

References:
- [PyPI JSON API](https://docs.pypi.org/api/json/)
- [Simple Repository API: core-metadata](https://packaging.python.org/en/latest/specifications/simple-repository-api/)
- [PEP 658](https://peps.python.org/pep-0658/)
- [PEP 714](https://peps.python.org/pep-0714/)
- [Core Metadata — License-Expression](https://packaging.python.org/en/latest/specifications/core-metadata/)
- [PEP 639](https://peps.python.org/pep-0639/)

### 2. Source ingestion and reconciliation

- Use the PyPI project/release JSON and per-file records as the authoritative source for registered file URLs, filenames, yanked status and SHA-256. Do not trust the project-level `info.license`, classifiers or other upload-time summary as proof of the contents of every distribution.
- When `core-metadata` provides a digest, fetch only the corresponding `.metadata` sidecar, verify the advertised digest, parse it with a bounded RFC-822/Core Metadata parser and validate exact `Name` and `Version`. Accept a license only from a valid, supported `License-Expression`; legacy free-text `License`, classifiers, missing fields or unsupported custom LicenseRef values remain unknown under catalog v1 policy.
- Query OSV using ecosystem `PyPI`, normalized package name and exact version; consume all response pages. Cross-check PyPI's release-specific vulnerability data where available. Preserve advisory IDs, source, retrieval time and response digest. API errors, incomplete pagination, stale data or source disagreement produce `unknown` and block release.
- Bound response size, redirects, timeouts, retries and concurrency. Use HTTPS and explicit host allowlists; do not install or execute downloaded packages. Any fallback that downloads an archive to inspect metadata must run in a separately reviewed, disposable parser boundary and is not part of the initial publisher.
- Record immutable source evidence: endpoint, retrieval timestamp, response SHA-256, publisher version, catalog policy version, selected artifact metadata, advisory source IDs and final payload digest.

References:
- [OSV POST /v1/query](https://github.com/google/osv.dev/blob/master/docs/api/post-v1-query.md)
- [PyPI JSON API release endpoint](https://docs.pypi.org/api/json/)

### 3. Durable anti-rollback and trust-root lifecycle

The verifier's caller-supplied `minimum_sequence` is a useful boundary, not persistent production protection. The production verifier integration must use a protected, durable, per-`catalog_id` state record containing both `last_sequence` and `last_payload_sha256`, updated atomically only after successful signature and payload validation:

- Lower sequence: reject.
- Same sequence and same payload digest: idempotent acceptance.
- Same sequence and different payload digest: reject as equivocation.
- Higher sequence: accept only after all other checks pass, then atomically advance the stored state.
- Missing, corrupt, unavailable or rolled-back trust state: fail closed; never reset the floor to zero automatically.

Trust operations must be separated from application code:

- Keep an offline owner-controlled root key for signing trust-bundle changes; use a narrowly scoped online catalog-signing key behind an HSM/KMS signing operation. No private key in source control, ordinary CI variables, application config, logs or build artifacts.
- Trust bundles must identify key ID, algorithm, role, public key, validity window and status. Rotation requires an overlap/transition period, verification of the new key before activation, audit evidence and an explicit retirement of the old key.
- Emergency revocation must be root-authenticated, versioned, quickly distributable and fail closed when the revocation state is stale or cannot be verified.
- Log signer identity, key ID, sequence, payload digest, source snapshot digests, approval receipt and rotation/revocation events without exposing key material.
- Do not provision paid signing infrastructure or publish a public feed without the owner's required approval. Test keys and fake KMS interfaces are for deterministic tests only.

### 4. Required acceptance tests before F2.1 production acceptance

- Multiple wheel/sdist files for one name/version with different hashes and license expressions; exact hash-to-artifact matching.
- Correct and incorrect PEP 658/714 sidecar hashes; absent sidecar; malformed metadata; wrong Name/Version; unsupported metadata version; missing/legacy/unknown License-Expression; conflicting artifact metadata.
- Yanked files, duplicate filenames/digests, invalid file URLs, redirects to unapproved hosts, oversized responses, timeouts, rate limits and partial PyPI responses.
- OSV positive, negative, paginated, stale, unavailable and malformed responses; PyPI/OSV disagreement; advisory status must remain unknown on incomplete evidence.
- Durable sequence restart/recovery, concurrent compare-and-swap, lower-sequence rollback, same-sequence same-digest idempotency and same-sequence different-digest equivocation rejection.
- Trust-bundle signature failure, unauthorized key role, key rotation overlap, expired key, emergency revocation, stale revocation bundle, signer outage and audit-log integrity.
- Deterministic fixtures use ephemeral keys and fake source responses. No test may use production private keys or execute packages. Independent review must cover publisher source integrity, trust-root custody, anti-rollback storage, revocation delivery and operational recovery.

F2.1 remains **OPEN / NOT PRODUCTION ACCEPTED** until the publisher, durable trust lifecycle and independent review pass. F3 remains a separate mandatory OS-isolation gate before dependency installation or generated-code execution.


## 2026-12-06 — strict SPDX parser exact-head CI reconciliation

The previous “pending exact-head CI” note above is superseded for the current code-bearing source: exact-head hosted CI completed on documentation-only development head `4c0bc9fe2d9b1a27b1ecf418785e74c675d7fece`, whose runtime/test source is unchanged from `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. Windows/security workflow `47624651731` passed 1,435 tests (4 skipped, 0 failed), pip-audit, Bandit, compileall and actionlint; Android workflow `47624651743` passed unit tests, lint, Debug/Release builds and API 35 emulator startup.

This verifies the strict SPDX parser and fail-closed license policy in hosted CI. It does **not** close F2.1 production operations: artifact-aware PyPI records, verified distribution-specific metadata, authoritative source reconciliation, durable anti-rollback/equivocation state, protected signing keys, rotation/revocation and independent review remain open.


## 2026-12-06 — profile backup rollback boundary for durable catalog trust state

A focused review of the existing persistence implementation found that profile-local encrypted storage is not, by itself, a rollback-resistant anchor:

- `SecurityManager.save_secret` stores an AES-GCM-authenticated file below `config_dir()/secrets`, binds ciphertext to the secret name, and publishes it with a same-directory atomic replace/fsync. However, the current named-secret API is capped at 8 KiB and has no compare-and-swap transaction or cross-process writer coordination. Do not use it as the sole sequence/digest ledger.
- The primary encrypted SQLite store provides encrypted-at-rest snapshots, process locking, transaction boundaries and atomic snapshot replacement. That is useful for the local trust ledger, but it remains profile data.
- `crypto_backup._zip_payload` walks both `data_dir()` and `config_dir()` (excluding documented transient paths), and `_restore_plain` restores those files plus the database snapshot. An older authenticated profile backup can therefore roll back profile-local catalog sequence/digest state and the corresponding security metadata together.
- Consequently, a sequence floor stored only in `security.json`, a named secret, or the encrypted profile database cannot honestly be called rollback-resistant against profile-backup restoration. Encryption and atomic replacement do not provide a monotonic counter.

Required F2.1 design before enabling the dependency release gate:

1. Keep a local encrypted ledger for transactional state and audit, with a per-catalog `last_sequence`, `last_payload_sha256`, trust-bundle version and update evidence. Use atomic compare-and-swap/serialized writers.
2. Bind that ledger to an **independent monotonic anchor that is not included in app backups**. Evaluate a supported hardware-backed monotonic primitive (for example, a platform TPM/secure-hardware counter) or an independently operated append-only witness with signed checkpoints. Do not assume either is available until platform feasibility and threat review prove it.
3. On every catalog verification/recovery, reconcile local state with the independent anchor. Missing, corrupt, stale, rolled-back, unavailable or inconsistent anchor state must fail closed. If no independent anchor is available, describe the feature only as tamper-evident and keep dependency release blocked; do not claim rollback resistance.
4. Preserve the sequence/digest semantics: lower sequence rejects; same sequence + same digest is idempotent; same sequence + different digest rejects as equivocation; higher sequence advances the local ledger and anchor atomically or through a recoverable two-phase protocol.
5. Add deterministic tests for restoring an older full profile backup, restoring an old database snapshot, missing/corrupt/stale anchor, concurrent writers/CAS, restart, same-sequence equivocation and interrupted anchor updates. No production keys or package execution in tests.

This is a design/acceptance finding from source review, not an implementation claim. F2.1 remains OPEN/BLOCKING for package acquisition or execution until the publisher, artifact-specific metadata, durable anti-rollback/equivocation state, trust-root lifecycle and independent review all pass. F3 remains a separate mandatory OS-isolation gate.


## 2026-12-06 — artifact-level source parsing foundation


- Code-bearing branch head: `937891687e6b08046ad65e0b15a3e864ec5814c9` (PR #8 remains Draft). Added `src/yaa_lite/factory/catalog_sources.py`, public SPDX expression normalization, factory exports, and 22 parser/collector tests.
- PyPI parser: strict bounded JSON, duplicate-key rejection, exact files.pythonhosted.org HTTPS URL validation, per-artifact file and Core Metadata SHA-256, Core Metadata 2.4–2.6, exact normalized Name/Version, mandatory SPDX License-Expression, and duplicate filename/URL/digest rejection. Legacy project-level License is not used.
- Lock matching now has a pure helper that resolves exact normalized name/version/SHA-256 to one artifact and rejects yanked artifacts.
- OSV querybatch collector validates result counts and advisory IDs, follows per-query page tokens with a 32-page cap, records response hashes, and fails closed on incomplete pagination. Reconciliation reports clear only when both complete sources are empty; mismatches or incomplete evidence remain unknown.
- The parser performs no network I/O, archive download, installation, or code execution. HTTP/TLS/redirect allowlisting, source retrieval timestamps, OSV alias-detail reconciliation, signed schema v2, publisher key custody, and an independently protected anti-rollback anchor are not implemented yet.
- Local validation: 22 new tests passed; all factory tests: 148 passed; full Linux suite: 1,448 passed, 13 skipped, 1 third-party pytest warning. `launcher.py --self-test`, browser-extension Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows and Android CI for `937891687e6b08046ad65e0b15a3e864ec5814c9` was triggered and is pending/in progress at this checkpoint. Do not claim hosted CI success until both workflows complete.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; no merge or release. Keep dependency acquisition and execution disabled until the signed artifact-level catalog, anti-rollback/equivocation protection and F3 OS isolation are implemented and accepted.


## 2026-12-06 — parser exact-head CI verification


- Code-bearing head: `c8d1c5a635219c9de44ba7090558c16e9cd31824`. `catalog_sources.py` adds bounded, strict PyPI release parsing with artifact-specific Core Metadata sidecar hash verification and SPDX License-Expression checks; exact lock name/version/SHA-256 matching rejects yanked artifacts. OSV querybatch parsing follows per-query pagination, hashes source responses, and leaves incomplete or disagreeing source evidence unknown.
- The source parser remains deliberately offline: no HTTP client, archive download, package installation or execution. Publisher timestamps/provenance envelope, redirect-safe transport, OSV alias-detail reconciliation, signed schema v2, protected signing-key custody and independent anti-rollback/equivocation anchor remain open.
- Local Linux full suite: 1,451 passed, 13 skipped. Factory suite: 151 passed. New PyPI/OSV parser and bounds tests passed. Launcher self-test, Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows run `47670350977`: success; Python suite `1,461 passed, 3 skipped`; `pip-audit --strict` reported no known vulnerabilities; Bandit reported no issues; compileall and actionlint passed; startup self-test, cloud-only check, packaged EXE startup, installer build and SHA-256 generation passed.
- Windows artifact `15996772286`, 55,225,489 bytes: archive SHA-256 `769c43a6e63402495d5481f830eeb2fd0dc0aaf6219ad315b3625743d6570a70`. Downloaded archive hash matched. Inner installer EXE SHA-256 `46f1e461d1b0b313011af1b8ab8a67030a085489b340093a5628e97c2b556215` matched its sidecar. The installer is not Authenticode-signed.
- Exact-head Android run `47670350867`: success; Gradle checks/build and Android 35 emulator startup smoke test passed. Debug artifact `15996087501`, SHA-256 `d28f60397647960b4362204584f014f1cd70c2d78a1597b276608d33bd563f8c`; unsigned Release artifact `15996965305`, SHA-256 `3d50780078a837e8786fcad8734edac8957580ca8635c9c530b83f4f1769a3d8`. Downloaded archives matched their GitHub digests and APK ZIP integrity checks passed.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains Draft. No merge or production release. Physical-device acceptance and signing remain open.
- Next: implement the redirect-safe PyPI/OSV transport and source timestamps, OSV alias resolution, artifact-specific signed catalog v2, publisher signing through managed key custody, and an independent monotonic anti-rollback/equivocation anchor. Then continue F3 OS isolation. Keep dependency acquisition and execution disabled until F2.1 and F3 are independently accepted.


## 2026-12-06 — artifact-specific signed catalog v2 candidate (hosted CI passed)

The artifact-specific schema-v2 implementation is on `codex/cognitive-development` at source SHA `53a33916bb98872a33a1b15e429470f7af0a1984`. Local evidence: 201 factory tests and 136 ZIP/file/backup regression tests passed. Exact-head Windows/security CI passed (1511 passed, 3 skipped; `pip-audit`, Bandit and `actionlint` passed); exact-head Android Gradle build and API 35 emulator startup smoke test passed.

- Schema/envelope v2 represents each PyPI release and each wheel/sdist artifact separately, retaining filename, type, compatibility fields, yanked state, exact file URL, file SHA-256, Core Metadata version, sidecar SHA-256 and artifact-specific SPDX License-Expression.
- Each release binds the PyPI release JSON digest, every artifact sidecar digest, PyPI advisory IDs, OSV query results, OSV vulnerability-detail aliases and source retrieval evidence. The verifier recomputes `clear`/`affected`/`unknown` from completeness and alias evidence rather than trusting a publisher-provided status.
- OSV query provenance records the canonical request-body SHA-256 and exact normalized package/version scope. The verifier binds each release's OSV response hashes to requests that included that release.
- Added acquisition-to-v2-record composition, canonical payload building, injected-Ed25519-key signing, strict offline signature/schema verification, exact lock artifact matching, yanked-artifact rejection, explicit SPDX allowlist enforcement and exact-artifact SPDX SBOM enrichment.
- Integrated v2 into the existing release-gate and SBOM paths while retaining v1 compatibility. The signing function accepts a caller-supplied private-key object; it does not provision, persist or retrieve production signing keys.

### Remaining production gates

This batch does **not** provide a production publisher, production key custody, signed trust-bundle lifecycle, audited signer rotation/revocation, durable sequence-plus-digest ledger transactions, or an independent monotonic anti-rollback/equivocation anchor. The local encrypted profile database/secret is rollbackable through profile restore and is not an independent anchor. The release gate must be upgraded to require an anchor-accepted catalog receipt. Physical device acceptance and F3 OS isolation/independent review remain open. Keep dependency acquisition, installation and execution blocked until those gates are accepted.


## 2026-12-06 — anchored catalog acceptance foundation (development only)

Code/test batch: 25a6f26defeeb0ab4f0389a0537cac7112c2f3e4 and its immediately preceding implementation commits on codex/cognitive-development.

- Added an encrypted local SQLite sequence/digest ledger using the existing authenticated encrypted-snapshot store, process lock, transaction boundary and atomic publication. The ledger key is derived from the unlocked application master key with HKDF and a dedicated domain/AAD.
- Added an injected MonotonicCatalogAnchor contract requiring atomic compare-and-set. No production TPM, secure-hardware counter or independent witness adapter is implemented or claimed.
- Acceptance binds catalog identity, sequence and payload SHA-256. Lower sequence rejects; same sequence/same digest is idempotent; same sequence/different digest rejects as equivocation; concurrent CAS conflicts fail closed.
- Recovery supports the exact anchor-accepted catalog after an interrupted anchor-first write or restoration of an older encrypted profile snapshot. Missing/unavailable anchor or inconsistent local state blocks acceptance.
- evaluate_dependency_release_gate now rejects raw v2 catalogs and legacy v1 catalogs. Only a v2 object carrying the module-created anchor receipt can pass the dependency release gate. Unanchored signed metadata remains available for SBOM inspection only.
- Deterministic tests cover acceptance, idempotency, rollback, same-sequence equivocation, missing/unavailable anchor, interrupted local persistence, profile-snapshot rollback recovery, encrypted-at-rest ledger data and unlock-gated key derivation.

Important boundary: this is an anchor integration contract and local encrypted ledger, not a real independent monotonic anchor. A fake anchor in tests proves protocol behavior only. Production TPM/secure-hardware or independently operated witness implementation, threat review, trust-bundle/root/signer lifecycle, audited rotation/revocation and independent security review remain open. Keep dependency acquisition, installation and execution disabled; F3 OS isolation remains mandatory.


## 2026-12-06 — platform feasibility review for an independent monotonic anchor

The protocol-level `MonotonicCatalogAnchor` remains an injected interface. This review does not establish or implement a production adapter.

### Windows TPM 2.0
- Windows TPM Base Services (TBS) exposes a command transport: `Tbsi_Context_Create` creates a context and `Tbsip_Submit_Command` submits a TPM command buffer. Microsoft explicitly notes that `TBS_SUCCESS` means the command was submitted; the TPM response buffer can still contain a TPM-level failure. Any future adapter must validate both status layers and test the actual NV command/authorization path.
- Microsoft documents that Windows automatically initializes and takes ownership of the TPM. Since Windows 10 version 1607, it does not retain the TPM owner password by default and recommends against changing that default. Therefore, the application must not assume it can provision an application NV index, obtain owner authorization, or safely manage counter lifecycle from a normal desktop process.
- References: [TPM Base Services](https://learn.microsoft.com/en-us/windows/win32/tbs/tpm-base-services-portal), [Tbsip_Submit_Command](https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsip_submit_command), [Change the TPM owner password](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/change-the-tpm-owner-password), [Troubleshoot the TPM](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/initialize-and-configure-ownership-of-the-tpm).

### Android KeyMint / Keystore
- KeyMint's `ROLLBACK_RESISTANCE` property means that once a hardware-protected key is deleted, it cannot later be restored from an old keyblob. It is a key-lifecycle property, not a general-purpose application-state monotonic counter API. KeyMint implementations are not required to support the property, and the low-level KeyMint HAL is not exposed directly to ordinary app developers.
- References: [KeyMint rollback resistance](https://source.android.com/docs/security/features/keystore/implementer-ref#rollback-resistance), [Android Keystore architecture](https://source.android.com/docs/security/features/keystore).

### Decision and acceptance boundary
- Current public platform evidence does not establish a portable, production-ready app-level monotonic counter adapter for both Windows and Android. Do not represent TPM command transport, hardware-backed key storage, key attestation, encrypted SQLite, or profile secrets as an independent monotonic anchor.
- Do not auto-provision or clear TPM NV indices, alter TPM owner-auth policy, or require privileged/device state changes without a separately reviewed provisioning design and owner authorization.
- Continue to fail closed when the independent anchor is unavailable. A separately operated witness is only a future option if its independence, authentication, availability, privacy, cost and recovery properties are designed and accepted; none is implemented here.
- Next trust-bundle design must cover offline-root authorization, key validity windows, signer rotation/revocation, emergency recovery, and trust-bundle sequence+digest anchoring. Add deterministic rollback/equivocation and rotation tests. F3 OS isolation and independent security review remain separate mandatory gates.

## Signed trust-bundle v1 and current-root acceptance — 2026-12-06

The local F2.1 candidate now adds a strict offline-root-signed trust-bundle lifecycle. This is verifier/acceptance logic only; it does not create or store production keys and does not supply a production monotonic-anchor adapter.

### Envelope and payload

- The envelope contains exactly `schema_version`, `root_key_id`, `payload` and `signature`. Ed25519 signs canonical JSON for `{schema_version, root_key_id, payload}`, so the root key identity is cryptographically bound to the signature.
- The anchored bundle digest is SHA-256 over the canonical complete envelope, including the root key ID and signature. Same-sequence re-signing under a different root therefore becomes equivocation rather than silently retaining the same digest.
- The payload contains exactly `schema_version`, `bundle_id`, `sequence`, `issued_at`, `expires_at`, `signers` and `revoked_key_ids`. Strict JSON parsing rejects duplicate keys, unknown/missing fields, invalid encodings and oversized input.
- Bundle lifetime is limited to 90 days. Signer entries contain a unique key ID, canonical 32-byte Ed25519 public key, UTC `not_before`/`not_after` window and explicit catalog-ID scope. Revoked signer IDs are sorted, unique and cannot also be active in the same bundle.
- A catalog must be signed by a currently active bundle signer, fall within that signer's validity window and catalog scope, and expire no later than either the signer or bundle.

### Root and signer lifecycle

- Root public keys are pinned out of band and passed explicitly to verification, acceptance and the release gate. The verified bundle retains a SHA-256 fingerprint of the root public key; the current root pin and root-revocation set are rechecked before catalog verification, catalog acceptance and release authorization.
- Root rotation is deliberately **not self-authorized by a bundle**. It requires an owner-controlled out-of-band root-pin update/revocation, followed by a higher-sequence bundle signed by the newly pinned root. A compromised root cannot safely authorize its own replacement.
- Normal signer rotation/emergency signer recovery uses a higher-sequence root-signed bundle that revokes the compromised/retired signer and activates its replacement. The independent anchor makes the previous bundle receipt stale immediately. If the new bundle or root policy cannot be verified, release remains blocked.

### Shared monotonic-anchor protocol

- Trust bundles use the identity namespace `trust-bundle:<bundle_id>`; catalog records use their catalog identity. Both use the same encrypted local ledger plus injected independent atomic-CAS anchor and the same sequence/digest acceptance helper.
- Lower sequences and same-sequence/different-digest equivocation are rejected. Exact same sequence/digest is idempotent. Anchor-first interruption can recover only the exact signed object already present at the independent anchor; local profile state never overrides the anchor.
- Catalog verification and acceptance require the current anchor-accepted trust bundle and current root pin. The dependency release gate re-reads both trust-bundle and catalog anchor states, rechecks root revocation/pin, signer scope/validity and catalog validity, then applies exact artifact hash and SPDX policy checks. Raw v1/v2 metadata and v2 receipts without trust-bundle context cannot authorize release.

### Acceptance boundary

Local deterministic tests cover root signature and pin changes, root rotation/revocation, signer scope/validity, signer emergency revocation, sequence rollback/equivocation, anchor-first crash recovery, stale bundle/catalog receipts and exact artifact digest mismatch. Test keys are ephemeral. No production root or signer key is embedded, and `sign_trust_bundle` accepts only an injected private-key object.

Still OPEN/BLOCKING: authoritative PyPI/OSV/license publisher and refresh operations, production offline-root custody, operational signer distribution, a real independently operated or hardware-backed monotonic-anchor adapter, independent security review and F3 OS isolation. Do not enable dependency acquisition, installation or generated-code execution.

## Catalog release-preparation pipeline — 2026-12-06 local candidate

A follow-on local candidate adds `catalog_publisher.py` and `prepare_catalog_v2_release`. It consumes completed typed PyPI release, OSV querybatch and OSV alias acquisitions; rejects duplicate package identities and OSV coverage gaps; builds artifact-level v2 records; signs with a caller-injected signer key; verifies against the current anchor-accepted trust bundle and root pin; and accepts the catalog sequence/digest through the independent anchor. The returned `PreparedCatalogV2Release` carries the signed bytes, catalog/payload/source-evidence digests, artifact/source counts and anchored receipt.

This is deliberately a **release-preparation pipeline**, not a remote publishing service. It does not fetch network data itself, upload catalog bytes, persist private keys, download package distributions, install dependencies or execute package code. The upstream acquisition layer remains separately bounded; authoritative hosted publication, refresh scheduling and operational key custody remain open.
