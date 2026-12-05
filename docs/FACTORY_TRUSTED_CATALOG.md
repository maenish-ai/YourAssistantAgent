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
