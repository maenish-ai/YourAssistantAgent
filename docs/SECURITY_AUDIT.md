# Security audit — preliminary

Scope: static inspection and existing targeted tests, not a penetration test. Findings are observations to verify and fix, not claims that the entire system is secure.

1. **Mitigated high: browser bridge localhost access.** The bridge binds only to loopback and now requires both a Chrome/Firefox extension origin and a random per-install bearer token on every GET and POST. The 256-bit token is encrypted at rest with a distinct SecurityManager associated-data label, copied by the owner into the extension options page, and compared in constant time. Rotating the token invalidates the previous browser session and queued commands. Ordinary web origins, extensions without the token, and a bridge started without a valid token are rejected. This materially reduces drive-by localhost access and unauthorized-extension requests; it is not protection against malware running as the same OS user, which may be able to inspect browser profile storage or interact with the unlocked app. Physical Chrome/Edge/Firefox compatibility and an independent same-user threat review remain required. Do not expose the bridge publicly.
2. **High: voice model supply chain.** `tools/prepare_bundled_female_voice.py` downloads a mutable Hugging Face `main` model and archive with only minimum-size checks. This branch pins the model to Hugging Face revision `f89f1aec8e6486871ffdf8d878c5a39eaf918d60` and checks SHA-256 for the raw model, configuration and newly downloaded phonemizer archive. The Hugging Face model metadata reports MIT (checked 2026-11-05); underlying dataset rights, archive licensing, previously extracted cached assets and redistribution still require verification before release. Existing `LICENSE-NOTICE.md` describes older models and is not evidence for the current Android voice.
3. **Medium: mobile memory confidentiality.** Owner-note content is encrypted at rest with the application-managed key and source binding. However, other SQLite tables (including conversation transcripts and episodic task metadata) remain unencrypted, and eligible owner notes can be included in model context and sent to the configured model provider. This is not whole-database encryption or a guarantee that sensitive information never leaves the device. Avoid passwords and highly confidential content.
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
