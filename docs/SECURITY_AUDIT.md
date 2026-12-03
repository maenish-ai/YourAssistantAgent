# Security audit — preliminary

Scope: static inspection and existing targeted tests, not a penetration test. Findings are observations to verify and fix, not claims that the entire system is secure.

1. **Mitigated high: browser bridge localhost access.** The bridge binds only to loopback and now requires both a Chrome/Firefox extension origin and a random per-install bearer token on every GET and POST. The 256-bit token is encrypted at rest with a distinct SecurityManager associated-data label, copied by the owner into the extension options page, and compared in constant time. Rotating the token invalidates the previous browser session and queued commands. Ordinary web origins, extensions without the token, and a bridge started without a valid token are rejected. This materially reduces drive-by localhost access and unauthorized-extension requests; it is not protection against malware running as the same OS user, which may be able to inspect browser profile storage or interact with the unlocked app. Physical Chrome/Edge/Firefox compatibility and an independent same-user threat review remain required. Do not expose the bridge publicly.
2. **High: voice model supply chain.** `tools/prepare_bundled_female_voice.py` downloads a mutable Hugging Face `main` model and archive with only minimum-size checks. This branch pins the model to Hugging Face revision `f89f1aec8e6486871ffdf8d878c5a39eaf918d60` and checks SHA-256 for the raw model, configuration and newly downloaded phonemizer archive. The Hugging Face model metadata reports MIT (checked 2026-11-05); underlying dataset rights, archive licensing, previously extracted cached assets and redistribution still require verification before release. Existing `LICENSE-NOTICE.md` describes older models and is not evidence for the current Android voice.
3. **Medium: owner-memory confidentiality.** Protected profiles store the primary SQLite database in AES-GCM encrypted snapshots, and auxiliary receipt/replay stores use authenticated encryption at rest. While unlocked, decrypted pages and note text exist in process memory; OS swap/pagefile, hibernation, crash dumps and same-user malware remain outside the guarantee. Relevant owner notes from the current chat can be included in model context and sent to the configured model provider; other chats are not loaded by this retrieval path. Historical plaintext backups and copies are not guaranteed erased. Avoid passwords and highly confidential content.
4. **Medium: user-wide remote pairing.** Relay uses separate derived role credentials and AES-GCM; server stores bounded queues in memory. Per-device enrollment/revocation and independent cryptographic review are not established. Real cross-network replay/reconnection tests remain required.
5. **Medium: trust and irreversible actions.** The desktop agent uses UI observation and whole-task approval. Generic clicks can have effects not independently verifiable from UI; page/desktop text is untrusted. Specific final approval and verification are needed before claiming safe autonomous publishing or financial operations.
6. **Build signing.** Existing workflows optionally use secrets for signing; an unsigned debug build is not a signed release or necessarily upgrade-compatible with an existing installation. No Windows or Android production signing secrets are present in this environment.

No secrets are intentionally included in generated patches. This report does not assert an exhaustive scan, dependency review, platform compliance assessment, or third-party penetration test.

## Parallel checkpoint

- Model calls are checked against their advertised tool contract before dispatch. Unadvertised tools, duplicate IDs, missing required arguments and forbidden extra keys are rejected. Device approval remains a separate check.
- The browser worker rejects empty targets, unsupported navigation schemes and embedded URL credentials. Its unused `probe_url` contract still merits a separate compatibility review. Physical Chrome was not exercised.
- Memory writes recheck the source chat policy in SQLite. Owner-note content is encrypted at rest and bound to its item and source chat; conversation privacy changes or deletion remove sourced memory from live views and the database. This does not encrypt the rest of SQLite: chat messages, task metadata and activity records remain readable to someone with profile access. New encrypted backups capture committed SQLite state and omit legacy memory without a public source. Older archives retain their historical snapshot. Full backups still include private chat transcripts under the existing full-backup policy.

## متابعة جسر المتصفح

يرفض الجسر نتائج الأوامر قبل تسليمها أو بعد انتهاء الصلاحية، ويقبل نتيجة واحدة لكل أمر. يتلقى تكرار النتيجة إقرارًا كي تتمكن الإضافة من تنظيف طابورها. الطلبات غير الصالحة لا تحدّث حالة الاتصال. تغطي الاختبارات الجسر المحلي والإضافة مع Chrome محاكى. يبقى اعتماد الجسر على هوية عميل مقترن واختباره مع Chrome فعلي بندين مفتوحين.

## حماية محتوى ملاحظات المالك

يُربط محتوى الملاحظة المشفر بمعرفها ومحادثة المصدر. يحتاج التطبيق مفتاحه المطابق للقراءة والتعديل، وتتحقق الاستعادة من تطابق مفتاح الأرشيف قبل الكتابة. وضع التطبيق بلا كلمة مرور يستخدم سر الجهاز المحفوظ في ملف الإعدادات، لذلك نسخ كامل مجلد الملف الشخصي يختلف عن الوصول إلى قاعدة البيانات وحدها. لا يشمل هذا التغيير بقية جداول SQLite أو رسائل المحادثات القديمة.

## متابعة تركيز النافذة والإذن

تتحقق كتابة الرابط من مقبض النافذة قبل إرسال وحدات النص. بعد تغيّر التركيز، تُعامل نتيجة الإدخال الجزئي على أنها غير مؤكدة. تتحقق الاختصارات من الإذن قبل ضغط مفتاح جديد، وتحرّر المفاتيح المضغوطة عند الانقطاع. المسار مختبر بالمحاكاة، والتوقيت بين فحص التركيز وحدث Windows الفعلي يحتاج تجربة على النظام.

## App read workflow plan data

Persistent app read workflows store a compact JSON plan in the desktop run ledger. The workflow allowlist is intentionally restricted to no-argument read tools. Tools requiring user-supplied free-text queries (for example, group counting with a keyword) are excluded from persistent workflows and remain available as direct, non-persisted tool calls. This avoids writing free-text queries into the plaintext `graph_json` field. Tool result bodies are not stored in the run ledger or activity log by this workflow.


## Activity log minimization — 2026-11-30

The conversational agent activity events now retain metadata rather than raw user prompts, model argument values, model reply text, or tool-result bodies. The log records input/result character counts, tool names, argument key names, and success state where applicable. This reduces accidental exposure through the plaintext activity table. It does **not** encrypt SQLite, remove conversation history or pending-action payloads, or change the separate retention policy for those records. Regression coverage checks that sentinel prompt, argument, model-reply and tool-result strings do not appear in recent activity records. CI for this follow-up commit is pending.


## Model-proposed read-only desktop graphs — 2026-11-30

The model can propose only a bounded graph over a fixed allowlist: visible window titles, Start Menu shortcut names, an active-UI element count without element names, browser-tab titles, and names/basic metadata from the configured file-area root. The parser independently validates node IDs, tool names, dependency references and acyclic ordering. Extra arguments, paths and arbitrary tool names are rejected.

The graph is previewed and requires owner approval before execution. Private sessions skip this planner path. The tab reader may bring a browser window to the foreground; this side effect is disclosed in the preview. Inventory output omits tab URLs, file paths and file contents, caps each list at 20 entries, and caps graph output at 6000 characters. The run ledger stores tool/dependency state rather than result bodies.

This is a read-only capability. It does not provide a model-controlled write plan, general action replay or safe recovery of uncertain writes. Live model intent quality, physical Windows focus behavior and cross-device acceptance remain open.


## Encrypted file-action recovery — 2026-12-01

Approved file-action graph arguments (including relative paths and names) are stored only in an authenticated encrypted payload when the conversation is non-private, session memory is enabled and the SecurityManager is unlocked. Associated data binds the ciphertext to the specific run and session. The visible graph_json remains limited to step keys, tool names and dependencies. Per-step output evidence is encrypted with the plan: SHA-256 and size for regular file outputs, a bounded content/path digest for extracted ZIP trees, and device/inode identity for created folders.

Recovery never treats a pending/unknown write as permission to retry. The owner must inspect the target and reconcile the exact step with /resolve_action. The resume path verifies completed outputs, requires a fresh preview and approval, compares the continuation against the encrypted source plan in SQLite, and skips returned steps. Successful completion removes encrypted payloads from the entire continuation lineage. Disabling session memory, switching the chat to private or deleting it also removes payloads.

This is not whole-database encryption: chat transcripts, other task metadata and activity tables retain their existing storage policies. If the owner explicitly describes a path in a chat message, that message remains subject to ordinary chat retention. Hashing and local filesystem checks do not replace physical Windows acceptance or independent security review. CI on 2026-12-01 passed 1,029 Windows tests (2 skipped) and Android unit tests, lint and Debug assembly; no physical device test was performed.


## Resume lineage cleanup and verification — 2026-12-01

A service-level integration test now exercises the actual /resume_file_plan approval path: it creates a folder, records it as completed, stops before the copy, and then resumes only the copy after a fresh owner approval. The test verifies the completed folder is not recreated. When the final continuation succeeds, the database removes encrypted payloads for that run and all ancestor runs in the continuation lineage. The small metadata ledger remains, without file paths or file contents.

Output verification now opens regular files with O_NOFOLLOW where available and compares the opened file identity with the path before and after hashing. ZIP tree hashing propagates filesystem traversal errors rather than silently accepting a partial tree. Windows CI passed 1,030 tests (2 skipped); Android unit tests, lint and Debug assembly passed. This still does not constitute independent security review, whole-database encryption or physical device acceptance.


## Mixed read/write execution and recovery — 2026-12-01 — head 1640262

The service now connects the mixed graph to owner-approved execution. The planner proposes only bounded read tools and the existing file mutation allowlist. The application validates the graph, previews it and requires explicit owner approval. Each step is checkpointed; session identity, privacy, remote-AI and desktop-control permissions, and cancellation are rechecked before continuing. Read output is bounded and is not copied into write arguments or plaintext task metadata.

Before a file mutation, its pending step is persisted. After mutation, operation-specific evidence is captured and stored in the encrypted run payload before the ledger marks the step returned. If the side effect or evidence persistence is uncertain, the step remains unresolved and blocks automatic replay. The owner must inspect the target and reconcile it. Mixed resume reconstructs the remaining graph from the encrypted source plan and ledger, verifies completed outputs, previews remaining operations and requires fresh approval. Completed writes are not replayed.

Regression tests and hosted CI validate software paths only. This is not whole-database encryption: chat transcripts, other metadata and activity records retain their existing storage policies. Physical Windows/Android/browser/network acceptance, production signing and independent security review remain outstanding.

## Local consolidated confidentiality checkpoint — 2026-12-01

Protected profiles encrypt chat bodies, session titles/categories and activity/task-event details using identity-bound authenticated encryption. The migration is transactional; malformed legacy data blocks the migration rather than overwriting content. UI views share the already-unlocked database. The explicit semantic search sends up to 20 authorized notes and a query only to an operator-configured loopback embedding endpoint, disables proxies and redirects, bounds the response, and does not cache vectors or switch to a cloud provider. Trust of the local server and actual model quality remain operator/acceptance requirements. Named read-only procedures validate a fixed tool allowlist and require a matching revision, ordered completed ledger and a fresh approval. Procedure metadata is not encrypted. Password-mode changes invalidate cached session unlock use outside Windows-session mode. The storage and session changes do not replace a whole-database encryption engine, physical acceptance, independent review, or archival/rollback review. Historic plaintext backups and remnants are not guaranteed to be erased. Never downgrade a migrated live profile without restoring its pre-upgrade snapshot.


## Encrypted SQLite files — 2026-12-02 — local checkpoint, hosted CI pending

This section supersedes earlier statements in this report that the primary chat/session/activity SQLite tables were still stored in plaintext; those statements describe the pre-2026-12-02 implementation.

The production desktop entrypoint opens `ChatDB` only after the SecurityManager unlock gate. Protected profiles now store the entire primary `assistant.sqlite3` as an AES-GCM encrypted snapshot. SQLite operates in process memory (`journal_mode=MEMORY`, `temp_store=MEMORY`); each successful outer transaction serializes and encrypts the database with a fresh nonce, then atomically replaces the previous ciphertext. A failed publication poisons the store and preserves the last valid encrypted file. A per-database OS lock prevents two protected app instances from owning the same profile simultaneously. Symlinked database/lock files are rejected.

Legacy plaintext migration backs the old database into memory, integrity-checks it, checks WAL checkpoint status, normalizes the serialized image, applies migrations, and publishes ciphertext. Active readers that block a safe checkpoint cause fail-closed behavior; the old file remains available. Protected backup snapshots are decrypted in memory only, sanitized, then carried inside the encrypted backup container. Restore preflights paths, CRC, SQLite integrity, security metadata and the protected-note key marker before re-encrypting the database; a live store key mismatch is rejected before any other archive file is written, and an unprotected archive cannot downgrade an encrypted profile. When the protected store is already open it is replaced in memory under the store lock. This does not make multi-file restore globally atomic.

The Android desktop-text receipt store and relay replay store are also encrypted with domain-separated keys derived from the pairing token and relay key respectively. Their paths are token/channel scoped. Legacy plaintext receipt/replay files are migrated and removed after encrypted publication.

**Important limitations:** this is a custom AES-GCM serialized-snapshot layer, not SQLCipher or a reviewed SQLite VFS. Plaintext database pages exist in process memory while unlocked; OS swap/pagefile, hibernation, crash dumps and same-user malware remain outside this protection. Historical backups and copies are not erased. The non-security `ChatDB(path)` constructor remains a plaintext test/legacy path; the production app must continue to pass its unlocked SecurityManager. Target-Windows lock/rename behavior, migration/rollback, physical Android/relay behavior and independent cryptographic review remain mandatory before production certification. See `ENCRYPTED_DATABASE_FORMAT.md`.

## Reusable read procedures — 2026-12-02

Owner-reviewed procedures now accept either bounded sequential read steps or dependency graphs over a fixed no-argument allowlist: visible windows, installed applications, active UI element counts, browser-tab titles and file metadata. Each save and run is separately approved; the stored revision, graph and completed run ledger must match before verified-use evidence is recorded. Browser foreground behavior is disclosed. No file content, arbitrary paths, write tools or model-generated arguments are accepted by this procedure feature. A currently running task prevents another saved procedure from clearing its cancellation event.

## Encrypted SQLite lock and restore lifecycle — 2026-12-02

A local code review found a lock-order inversion: the old final-release path acquired the per-store lock before the global registry lock, while store reuse acquired them in the opposite order. This could deadlock during concurrent close/reopen. Final release now follows registry-to-store ordering. Restore preflight/replacement temporarily retains the store while operating so concurrent UI shutdown cannot close its connection. Connection-context entry now releases its lock and poisons the store if SQLite inspection fails. Three focused regressions cover these paths. Linux tests passed; Windows lock primitives and physical close/restore races still require native acceptance. This is a targeted code-level mitigation, not an independent security audit.

## Mobile receipt-store shutdown lifecycle — 2026-12-02

`MobileServer.stop()` uses a bounded worker join. Previously, if an in-flight desktop handler outlived that join, the encrypted desktop-receipt store was left attached after the worker eventually exited. The primary job worker now detaches/closes the receipt store from its `finally` path after it can no longer use it; stop and worker cleanup share a lock-protected one-time detach. A combined regression confirms restart can reopen the pairing-scoped store after a delayed worker exits. Linux integration only; native Windows/Android lifecycle and forced process termination remain unverified.


## Primary database downgrade marker — 2026-12-02 — local, CI pending

The encrypted primary SQLite store now records `YAADB1` in the external `security.json` state after the first encrypted snapshot is atomically published. The marker includes an HMAC under the unlocked profile master key. Once present, opening a valid plaintext SQLite file in place of the protected database or silently recreating a missing protected database is rejected. Existing encrypted databases created by the immediately preceding local format are authenticated and marked on open; legacy plaintext databases without a marker still follow the explicit one-time migration path. Password rotation preserves the marker. Four new tests cover plaintext downgrade, missing database, marker authentication, and compatibility re-marking; two further tests cover legacy migration and password rotation.

This is a database-only rollback guard, not anti-rollback hardware. Restoring both an old pre-migration `security.json` and its matching plaintext database can bypass the marker; historic backups, same-user malware, OS pagefile/hibernation and crash dumps remain outside the guarantee. Independent review and native Windows migration/rollback tests remain mandatory.

## Semantic-memory consent flag validation — 2026-12-02

Semantic retrieval now includes a note only when its consent flag is the canonical integer `1` or boolean `true` (with the legacy missing-field default remaining integer `1`). Malformed values such as strings, floats, `null`, collections and other noncanonical truthy values fail closed and are not sent to the local embedding endpoint. Regression coverage verifies that these rows trigger no provider request. This narrows accidental exposure from malformed/corrupted consent metadata; it does not replace the owner-controlled privacy setting or a full storage audit. Hosted CI for the current head remains pending.

## Shared consent validation across memory retrieval — 2026-12-02

Consent validation is now shared by both lexical owner-note ranking and opt-in local embedding retrieval. Only canonical integer `1` or boolean `true` values are eligible; malformed truthy values such as strings and unexpected numbers are treated as disabled before note text is ranked or sent to an embedding endpoint. Regressions cover both retrieval paths. This is a code-level fail-closed guard; hosted CI and the full database/source-provenance audit remain separate acceptance requirements.

## Same-chat owner-note context integration — 2026-12-02

Owner-note retrieval is now connected to the text-first chat context. The query is restricted by `source_session_id` to the active chat, and the database applies its unlock, enabled-note and source-visibility filters. An explicitly configured loopback embedding provider is tried first; on provider unavailability, bounded bilingual lexical ranking is used locally. No cloud embedding fallback is present. Retrieved note text is framed as reference data, not executable instructions. Real model behavior with adversarial note content still needs evaluation.

## Android startup cleanup and temporary-upload permissions — 2026-12-02

A failed Android companion bind/TLS initialization now closes the encrypted desktop-receipt store and permits a later retry; partial worker startup also signals shutdown and releases resources after workers exit. A regression exercises a port conflict followed by a successful restart. Temporary uploads are created with random confined names and are chmodded to POSIX mode `0600` before their first byte is written, including archives and documents, not only audio. The hosted Windows CI run verifies the code path and regression suite, but the POSIX mode assertion is not exercised on Windows. Windows file ACL inheritance, native startup failure and process-termination behavior still require target-device acceptance; this is not an independent security audit.

## Latest hosted verification — 2026-12-02 — code head `00117a4`

- Windows [run 46954762734](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762734) completed successfully. The Python test step, packaged EXE startup, Inno Setup installer, checksum and artifact upload succeeded. Setup artifact: `15645907138`, 53,433,017 bytes, SHA-256 `a3c189b1cb10bc68b6c58bd9bed43c2df8c0c5e45d2e1fb518492f8246c9f7ad`.
- Android [run 46954762762](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762762) completed successfully: unit tests, lint, Debug and unsigned Release builds passed. Debug artifact `15646206407`; unsigned Release artifact `15645527050`.
- The code head includes the Android server startup-failure cleanup/retry regression and private temporary-upload handling. The POSIX file-mode assertion is conditional and was not exercised by the Windows runner; Windows ACL behavior still requires target-device review.
- Follow-up commit `110a1aa` changes CI retention to preserve the latest successful run, latest completed non-success run, and latest active attempt for each platform. Exact-head Windows/Android CI is running; do not mark that follow-up verified until both jobs complete.
- Artifacts are unsigned. Physical Windows/Android, external relay, microphone/browser and independent security acceptance remain separate gates.

## Bounded bilingual owner-note retrieval — 2026-12-03

The local lexical fallback now recognizes a deliberately fixed set of common Arabic/English concepts and strips at most three Arabic conjunction/preposition/article prefixes for vocabulary lookup only. Original stored note text and exact lexical tokens are not rewritten. The compound `جواز السفر` is handled so `السفر` remains independently searchable as a travel concept. Query matching still requires all recognized concepts for concept-only fallback; unknown entities/constraints do not qualify. Retrieval skips note content above 8,000 characters, processes at most 200 candidate rows, and query text is capped at 300 characters. Regression coverage includes false-positive/abstention cases, disabled notes, cross-language paraphrases, adversarial repeated prefixes and oversized note content.

The hosted Windows suite passed 1,211 tests (2 skipped) and the synthetic bilingual lexical probe passed 12/12 on `ec91bbd`; Android unit tests, lint and Debug/unsigned Release builds passed. This is a targeted code-level bound and synthetic test result, not a real embedding relevance study or independent security audit. Real provider quality, physical device acceptance and independent review remain open.

## Exact-head hosted verification — 2026-12-03 — `ec91bbd`

- Windows [run 47041999874](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999874) completed successfully on this exact head: **1,211 passed, 2 skipped in 212.30 seconds**. The separate synthetic bilingual lexical-memory probe passed **12/12** (10/10 expected top results and 2/2 correct abstentions).
- Windows startup self-test, UI/extension syntax, cloud-only runtime payload check, PyInstaller app-folder build, packaged EXE startup, Inno Setup installer, SHA-256 sidecar generation and artifact upload all passed.
- Windows Setup artifact `15689475818`: 53,431,624 bytes; uploaded archive SHA-256 `81830082c46809b49ca79db65c46f3944c9070cdca5d13c19b02d579993b697b`.
- Android [run 47041999847](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999847) completed successfully on the same head: unit tests, lint, Debug and unsigned Release builds passed.
- Android Debug artifact `15688867244`: 128,869,622 bytes; archive SHA-256 `d1d67b2a5b1e688b0da763f9870d1757a1386b183e52e2fc1e616f01f3fc50b2`.
- Android unsigned Release artifact `15689900428`: 127,341,520 bytes; archive SHA-256 `71d913d6dbab543bf01c2a138cd17d3b562a909ab997e853393f5c6d8e8b4530`.
- These are hosted build and synthetic-test results only. Artifacts are unsigned. Physical-device/network/audio acceptance, real local embedding-model relevance, Render deployment verification and independent security review remain open.


## Hosted static-security checks on merged main — 2026-12-03

On exact main commit `161c54d1c5179019af2f8cd31f9a25d069ae31c4`, Windows workflow run [47057725823](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725823) completed the dependency/static-security job successfully. `pip-audit --strict` reported **No known vulnerabilities found**; Bandit reported **No issues identified**; Python `compileall` and actionlint passed. This is automated dependency/static analysis evidence only. It is not an independent cryptographic review, penetration test, physical Windows/Android ACL/storage assessment, or OS pagefile/crash-dump threat review. Those remain open.


## Source archive credential preflight — 2026-12-03

The deterministic source archive utility rejects known credential filenames (including environment-specific files, package-manager credential files and private-key containers), Git metadata, PEM private-key markers and high-confidence token patterns for common AWS, GitHub, Google, Slack, Stripe and OpenAI credentials. Regression tests also confirm that a placeholder `.env.example` and public certificate are not rejected.

**Limitations:** these are high-confidence pattern checks, not exhaustive secret detection. They do not detect every generic password, proprietary token, encoded credential, malicious dependency or malware payload. The caller must still perform broader secret scanning, dependency review and source review before packaging or executing a project. The utility accepts explicitly supplied file bytes, creates an inert ZIP and never reads the host filesystem or executes included source. It is not a sandbox and does not certify generated code as safe. Exact-head Windows CI for `39ae126` passed the regression suite and packaging pipeline; no physical-device or independent security review is implied.


## Encrypted named-secret vault — 2026-12-03

The SecurityManager now provides a reusable secret-file API. Secret values are encrypted with AES-GCM using the unlocked 32-byte profile master key. Authenticated associated data binds each ciphertext to its validated name. Names are restricted to a short lowercase allowlist; writes use a unique temporary file and atomic replace; reads are size-bounded; symlinked store/file paths are rejected; deletion is supported. The regression suite checks ciphertext is not plaintext, name and profile-key binding, bounds and unsafe paths.

The files live under the profile config directory. The existing backup routine archives the config directory inside its already encrypted backup container, so these encrypted secret files are included in that backup path.

**Limitations:** this primitive is not yet integrated into the AI provider runtime or Settings UI, so existing provider credentials have not all migrated. It is application-level encryption at rest, not a Windows Credential Manager/DPAPI integration, independent security review or production certification. Exact-head hosted CI `935d3c2` passed; physical-device acceptance and production signing remain open.


## Provider credential integration checkpoint — 2026-12-03 — exact head `bf71809`

- The named-secret AES-GCM vault is now connected to Groq, OpenAI-compatible and Anthropic provider runtime paths. Secret names include `ai-provider-groq`, `ai-provider-custom` and `ai-provider-anthropic`. API keys are not written to `settings.json`; the selected provider/model/base URL are non-secret settings.
- The runtime reloads the selected provider after Settings save so key rotation takes effect. Missing custom/Anthropic keys fail closed and do not fall back to Groq. OpenAI-compatible remote endpoints require HTTPS; plain HTTP is allowed only for explicit loopback.
- The Anthropic Messages adapter has mocked request/response tests for tool_use/tool_result and startup. No real provider API call was made. Gemini native GenerateContent remains deferred until provider-native continuation data can be persisted.
- Exact-head hosted security checks [47087074552](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074552): pip-audit reported no known vulnerabilities; Bandit reported no issues; compileall and actionlint passed.
- Security boundary: keys necessarily exist in process memory while requests are sent. The named-secret vault is not an OS credential manager; live provider interoperability, target-platform storage/ACL review, independent security review and production signing remain open. These CI results are not a security certification.
