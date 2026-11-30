# Security audit — preliminary

Scope: static inspection and existing targeted tests, not a penetration test. Findings are observations to verify and fix, not claims that the entire system is secure.

1. **High: browser bridge is reachable by arbitrary web origins.** `src/yaa_lite/browser_bridge/server.py` binds loopback but responds with `Access-Control-Allow-Origin: *`, accepts unauthenticated `/hello`, `/next-command`, and `/command-result`, and has no request body bound in `_json_body`. A malicious web page able to reach localhost can potentially read queued commands, impersonate an extension, or submit fabricated results. Localhost is not an authentication boundary. Mitigation in this branch rejects ordinary web origins, requires a custom header, bounds request bodies and sets socket timeouts. This is not authentication: another extension or local process can still impersonate the bridge client. A paired credential and a real-browser compatibility test remain required. Reload the updated extension after upgrading. Do not expose bridge publicly.
2. **High: voice model supply chain.** `tools/prepare_bundled_female_voice.py` downloads a mutable Hugging Face `main` model and archive with only minimum-size checks. This branch pins the model to Hugging Face revision `f89f1aec8e6486871ffdf8d878c5a39eaf918d60` and checks SHA-256 for the raw model, configuration and newly downloaded phonemizer archive. The Hugging Face model metadata reports MIT (checked 2026-11-05); underlying dataset rights, archive licensing, previously extracted cached assets and redistribution still require verification before release. Existing `LICENSE-NOTICE.md` describes older models and is not evidence for the current Android voice.
3. **Medium: mobile memory confidentiality.** Owner-note content is encrypted at rest with the application-managed key and source binding. However, other SQLite tables (including conversation transcripts and episodic task metadata) remain unencrypted, and eligible owner notes can be included in model context and sent to the configured model provider. This is not whole-database encryption or a guarantee that sensitive information never leaves the device. Avoid passwords and highly confidential content.
4. **Medium: user-wide remote pairing.** Relay uses separate derived role credentials and AES-GCM; the broker stores bounded queues in memory and now persists hashed revoked pairing channels when `RELAY_STATE_PATH` is configured. Windows can revoke a QR-derived channel before rotating its token. All phones that scanned the same QR are revoked together; independent per-device enrollment, cryptographic review and real cross-network replay/reconnection tests remain required.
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

## إلغاء اقتران Relay

- يدعم الخادم الآن `POST /relay/v1/revoke` بمفتاح التسجيل الخاص، ويحذف القناة النشطة ويوقظ الطلبات المنتظرة.
- تُحفظ بصمة SHA-256 للقناة الملغاة في SQLite داخل volume دائم، ويُرفض تسجيل القناة نفسها بعد إعادة تشغيل الخادم. لا تُحفظ رموز الهاتف أو مفاتيح AES.
- إعدادات Windows تلغي القناة على الخادم قبل تدوير رمز QR. إذا تعذر الوصول للخادم أو كان إصدار الخادم قديماً، يفشل تدوير الرمز بأمان ولا يدّعي الإلغاء.
- الإلغاء على مستوى QR/channel، وليس لكل جهاز على حدة إذا شاركت عدة أجهزة الرمز نفسه.
