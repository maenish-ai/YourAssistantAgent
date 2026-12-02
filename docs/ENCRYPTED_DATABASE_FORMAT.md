# Encrypted SQLite storage format v1 — 2026-12-02

## Scope

Protected production profiles encrypt the complete primary `assistant.sqlite3` file at rest. The two auxiliary SQLite stores are also encrypted: Android desktop-text receipts and outbound relay replay protection. The Android companion itself does not host the primary desktop database.

This is an authenticated encrypted-snapshot design around SQLite's in-memory database API, not SQLCipher or a page-level SQLite VFS.

## File format and key separation

- Every encrypted file begins with the six-byte `YAADB1` format marker, followed by a fresh 96-bit AES-GCM nonce and the authenticated ciphertext/tag.
- The primary profile database uses `SecurityManager.master_key()` and AAD `yaa-primary-sqlite:v1`.
- Desktop-text receipts use a SHA-256-derived key from the current pairing token and AAD `yaa-desktop-text-receipts:v1`. The filename is scoped by a non-secret hash of the pairing scope.
- Relay replay protection uses `RelayKeys.key` and AAD `yaa-relay-replay-database:v1`. The filename is scoped by the derived relay channel.
- Key fingerprints and AAD domains are checked when an already-open store is reused. A wrong key, wrong domain, malformed marker or failed GCM tag is rejected; no plaintext fallback is attempted.

## Runtime and commit behavior

- Protected SQLite databases are deserialized into a process-local `:memory:` connection. `journal_mode=MEMORY`, `temp_store=MEMORY`, `secure_delete=ON` and `synchronous=FULL` are set. No plaintext SQLite database, WAL or SHM file is intentionally written to disk.
- The outermost successful database context commits, serializes the in-memory database, encrypts it with a fresh nonce, writes a same-directory temporary ciphertext, flushes it, and atomically replaces the previous encrypted file. The containing directory is fsynced where supported.
- If encrypted publication fails, the store is poisoned and refuses further access. The previous encrypted file remains intact; the failed operation does not report success.
- A per-database OS lock prevents two protected app processes from owning the same store simultaneously. The lock file contains no database content and is excluded from backups.
- After the first encrypted snapshot is atomically published, `security.json` records the `YAADB1` database format and a master-key-authenticated HMAC marker. If this marker exists, a valid plaintext SQLite replacement or a missing database is rejected rather than silently migrated or recreated. An already-encrypted database without the marker is authenticated and marked on first open for compatibility with the immediately preceding local format. Password rotation preserves the marker.

## Legacy migration and restore

- On first protected open, a legacy plaintext SQLite file is backed up into memory, integrity-checked, WAL-checkpointed and normalized before schema/data migrations. An active reader that prevents a safe checkpoint causes migration to fail closed. Symlinked databases and sidecars are rejected.
- The old plaintext file is replaced only after the in-memory migrations complete and an authenticated encrypted snapshot is successfully published. A failed migration leaves the original database available for recovery.
- Backup creation decrypts the live database only in memory, applies existing privacy filtering, and places the SQLite snapshot inside the encrypted backup container. Restore validates archive paths, CRC, SQLite integrity and protected-note key markers before publishing. Protected profiles are re-encrypted at rest; an already-open protected store is replaced under its process lock so the running `ChatDB` instance does not continue using a stale snapshot.
- Legacy plaintext desktop-receipt and relay-replay databases are copied into token/channel-scoped encrypted stores and removed only after the encrypted copy commits.

## Explicit limitations

- SQLite plaintext exists in process memory while the app is unlocked. OS swap/pagefile, hibernation images, crash dumps, malware running as the same OS user and physical memory inspection are outside this format's protection; use full-disk encryption and OS account controls.
- This is a custom AES-GCM snapshot layer, not a reviewed SQLCipher implementation. It needs independent cryptographic/security review and target-Windows acceptance before production certification.
- The external marker detects a database-only plaintext rollback while the current `security.json` is retained. It does not prevent an attacker or operator from rolling back both the database and the entire security-state file to a pre-migration backup; historic backups and copies remain a separate rollback/remanence risk.
- Multi-file backup restore is preflighted but is not a single atomic transaction across every restored file. Historic backups and copies created before migration are not erased.
- The test/legacy `ChatDB(path)` constructor without a `SecurityManager` remains a plaintext SQLite path. The production desktop entrypoint creates `ChatDB(memory_security=self.security)` only after the security gate has unlocked the manager. Keep that production wiring mandatory.
- Pairing-token rotation creates a new auxiliary receipt database namespace; old token-scoped encrypted files may remain until a separately reviewed retention cleanup is performed.
- Physical Windows/Android/browser/network testing, signed installers/APKs and independent security review remain release gates.
