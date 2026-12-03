# Parallel task graph

Status vocabulary is READY, RUNNING, DEPENDENT, BLOCKED, UNDER_REVIEW, VERIFIED and COMPLETED. Acceptance status and implementation status are tracked independently.

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Inspect current branch and preserve the unrelated Render edit | Orchestrator | Existing checkout | COMPLETED |
| Validate model tool results at provider boundaries | Cognitive | Existing contracts | VERIFIED |
| Enforce durable memory privacy and preserve provenance | Memory | Existing SQLite migrations | VERIFIED |
| Improve recovery of interrupted Windows input | Windows | Existing desktop tools | VERIFIED |
| Recover event state across companion restarts and stop requests | Android | Compatible paired event protocol | VERIFIED |
| Improve a voice or visual path with measurable evidence | Multimodal | Existing permission boundaries | VERIFIED |
| Harden browser inputs and add defensive checks | Security | Existing extension protocol | VERIFIED |
| Review interfaces and run combined Linux and Android checks | Orchestrator | Agent checkpoints and toolchains | VERIFIED |
| Defensive review of event epoch transition | Security | Integrated Android event checkpoint | COMPLETED |
| Gate Android approvals while event replay catches up | Android | Defensive epoch review | VERIFIED |
| Bounded hierarchical mixed workflows (up to two group levels) and dependency barriers | Orchestrator | Shared typed DAG executor and group-scope validation | VERIFIED in hosted Windows CI at `3bdc490` |
| Broader Arabic tool use and real-model evaluation | Orchestrator | Provider compatibility and a trusted evaluation model | READY |
| Recursive advertised-schema validation and exact tool-call completion gate | Cognitive / Security | Existing provider tool schemas | IMPLEMENTED — targeted regressions added; hosted CI pending |
| One-step inventory continuation after SQLite reopen | Orchestrator / Windows | Durable run ledger and fresh owner approval | VERIFIED in service integration tests; physical Windows acceptance remains blocked |
| Android local-app tool capabilities | Android | Explicit Android permission model and device verification | DEPENDENT |
| Build Windows installer and Android Debug/unsigned Release artifacts | Orchestrator | Hosted Windows/Android CI | VERIFIED at `3bdc490` |
| Validate actual Windows, Android, browser, network and audio behavior | Orchestrator / owner | Physical devices and test network | BLOCKED |

The source audit and earlier regression checkpoints remain in the repository. This graph covers the current parallel batch. [Progress](CODEX_PROGRESS.md) · [Acceptance](ACCEPTANCE_MATRIX.md)

## Latest status — 2026-12-02

At baseline head `b556bf5`, Windows run `46878427484` and Android run `46878427497` completed successfully. The provider-boundary source batch documented below is awaiting its own hosted CI. Render deployment remains unverified because the Render check suite is queued and the Render service integration is not connected. The retained `render.yaml` has `autoDeploy: false`; the earlier HTTP 200 health response is historical, not a current deployment check. PR #2 remains Draft. Production signing, physical device/browser/network/audio acceptance, trusted embedding-model evaluation and independent security review remain external release gates.


The provider-boundary slice is now implemented: advertised nested object/array/string/numeric constraints are checked before dispatch, and tool calls require the provider's explicit `tool_calls` completion status. Regression coverage also includes the one-step inventory continuation after SQLite reopen, with fresh approval and no replay of completed reads. Hosted CI for the provider-boundary change is pending. Remaining software work depends on a trusted real model endpoint for Arabic/tool-quality evaluation; general procedures still need broader dependency and write-reconciliation contracts.

## حالة المتابعة بالعربي

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| التحقق من قيم معاملات الأداة وحالة اكتمال الرد | المنسّق | نجح الاختبار المستهدف |
| عزل المحادثات ومنع ازدواج سجل الاستئناف | `/root/security` | نجح الاختبار المستهدف |
| تحسينات الذاكرة وWindows وAndroid والصوت والصورة | التخصصات المعنية | توقفت مهام هذه الجولة عند حد الاستخدام |
| تثبيت Windows واختبار الربط الفعلي من شبكة ثانية | المنسّق | يتطلب أجهزة وبيئة Windows |

## جولة التجديد

| المهمة | الحالة |
| --- | --- |
| إعادة متابعة جرد انقطع، وحفظ إشارة الإيقاف | الاختبار المستهدف نجح |
| منع صيغ بيانات الدخول في الذاكرة | الاختبار المستهدف نجح |
| حماية اختصارات Windows عند تغيّر التركيز | الاختبار بالمحاكاة نجح |
| OCR لمنطقة يختارها المستخدم وتقييم الاستناد للأدلة | نجحت اختبارات الكود؛ قيود النموذج موثقة |
| إتاحة حالة آخر مهمة في Android بعد تفاوض الإمكانيات | نجح الاختبار والبناء |


## متابعة القبول من الالتزام 683c817

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| حفظ خطة قراءة مرتبة واستكمال الجزء غير المنفّذ | المنسّق | VERIFIED باختبار إعادة فتح SQLite وموافقة جديدة |
| توجيه طلبات فتح المواقع باللهجة الأردنية | Cognitive | VERIFIED بـ61 اختبارًا، باستخدام أدوات محاكاة |
| فتح إعدادات Wi-Fi بإجراء محلي مباشر | Android | VERIFIED بـ77 اختبار Android وlint وبناء النسختين |
| حصر OCR في المحتوى المرئي في PNG | Multimodal | VERIFIED بـ12 اختبارًا وتجربة Tesseract على Linux |
| منع قبول نتيجة جسر المتصفح قبل التسليم أو مرتين | Security | VERIFIED بـ19 اختبارًا محليًا |
| اختبار استرجاع إيصال الكتابة بعد إيقاف Android | Windows | DEPENDENT على هاتف ولابتوب فعليين. أُضيف الفحص للدليل |
| إجراء قراءة بإصدار ومعاملات تشغيل | المنسّق | VERIFIED باختبارات مراجعة الترتيب، وسجل التنفيذ، ووقت التحقق |
| تشفير محتوى الملاحظات في SQLite واستعادتها | Memory والمنسّق | تشفير حقول الملاحظات وترحيلها واختبار الاستعادة المحمولة. تشفير قاعدة البيانات بالكامل مفتوح |

## متابعة d2083ca بثلاثة وكلاء

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| جرد محكي متعدد الخطوات وقراءة الصفحة باللهجة | AI | VERIFIED باختبارات التوجيه |
| إرسال رابط إلى نافذة متصفح محددة مع مراقبة التركيز | Windows | VERIFIED بمحاكاة إدخال Windows |
| إعادة تفاوض الإمكانات بعد إعادة تشغيل Windows | Android | VERIFIED بـ78 اختبارًا وlint وبناء محلي |
| توحيد منفّذ الجرد المحكي والجرد الصريح | المنسّق | VERIFIED باسترجاع حالة الخطوات وسحب الإذن |
| القبول عبر شبكتين على أجهزة فعلية | المنسّق | BLOCKED حتى تتوفر الأجهزة |
| تثبيت نتيجة مهمة Windows بعد اعتراض استثناء | المنسّق | VERIFIED باختبار خدمة الهاتف وإعادة فتح SQLite |

## متابعة 09671a9

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| صيغ محكية لطلب قائمة النوافذ والبرامج | الذكاء | VERIFIED باختبار التوجيه |
| تمييز مسارين للملف نفسه | Windows | VERIFIED بـ87 اختبارًا موجّهًا على Linux |
| قصر إعادة الاتصال على الإقران المحفوظ | Android | VERIFIED بـ78 اختبارًا وlint وبناء محلي |
| التحقق من إذن مساعد الكمبيوتر أو التعلّم بين القراءات | المنسّق | VERIFIED باختبارات الموافقة والإيقاف |

## متابعة 862a23c

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| إبقاء فشل القراءة ظاهرًا حتى نجاح الطلب نفسه | الذكاء | VERIFIED باختبارات الأدلة |
| إعادة فحص مسار المصدر وحماية الوجهة | Windows | VERIFIED بـ89 اختبارًا على Linux |
| إلغاء معاينة الوسيط مع انتظار معرّفها | Android | VERIFIED بـ81 اختبارًا وlint وبناء محلي |
| منع نتيجة فحص قديمة بعد الإيقاف أو تبدّل المحادثة | المنسّق | VERIFIED باختبارات خدمة الهاتف |

## متابعة cc15644

| المهمة | المسؤول | حالة الاختبار |
| --- | --- | --- |
| تقليل بقايا النص بعد ترحيل الملاحظات | الذكاء | VERIFIED بملفات SQLite اصطناعية وحالة قارئ قديم |
| مراجعة هوية ملف الوجهة بعد النشر | Windows | VERIFIED بـ91 اختبارًا محليًا |
| منع رد TTS قديم من إعادة تشغيل الاستماع | Android | VERIFIED بـ82 اختبارًا وlint وبناء محلي |
| إعادة عدّ اختصارات البرامج | المنسّق | VERIFIED باختبار هاتف محاكى |

## متابعة de7dd42

| المهمة | المسؤول | حالة الاختبار |
| --- | --- | --- |
| منع إشارات متأخرة من تغيير نتيجة نهائية | الذكاء | VERIFIED بـ31 اختبارًا موجّهًا |
| رفض أسماء أجهزة Windows في مسارات الملفات | Windows | VERIFIED بـ95 اختبارًا على Linux |
| إلغاء قراءة الميكروفون عند توقف تدفق العينات | Android | VERIFIED بـ84 اختبارًا وlint وبناء محلي |
| إلغاء نقل الملف قبل التنفيذ بعد حفظ السجل | المنسّق | VERIFIED بمحاكاة الخدمة |

## استئناف 9505491

| المهمة | المسؤول | حالة الاختبار |
| --- | --- | --- |
| غياب الدليل بعد إرسال إجراء | الذكاء والمنسّق | VERIFIED بمسار الأداة المحاكى |
| ثبات إيصال الكتابة بعد إعادة الفتح | Windows والمنسّق | VERIFIED باختبار SQLite وخدمة الهاتف |
| فصل تعذّر الاتصال عن نتيجة خادم غير مؤكدة | Android | VERIFIED بـ85 اختبارًا وlint وبناء محلي |

## متابعة f921284

| المهمة | المسؤول | حالة الاختبار |
| --- | --- | --- |
| التحقق من دليل نص الصفحة | الذكاء | VERIFIED بـ19 اختبارًا موجّهًا |
| التحقق من هوية الملف بعد نقله للاسترداد | Windows | VERIFIED بـ46 اختبار ملفات |
| بوابة الاستماع أثناء المزامنة والموافقة | Android | VERIFIED بـ87 اختبارًا وlint وبناء محلي |
| حجب رد النقل المتأخر عن المحادثة الحالية | المنسّق | VERIFIED باختبارات الإيقاف وتبدّل المحادثة وسحب الإذن |

## استئناف 887d077

| المهمة | المسؤول | حالة الاختبار |
| --- | --- | --- |
| نتيجة صريحة عند بلوغ حد الخطوات أو إلغاء استدعاء النموذج | الذكاء | VERIFIED بـ44 اختبارًا موجّهًا |
| التحقق بعد استرجاع الملفات | Windows | VERIFIED بـ167 اختبارًا موجّهًا |
| تخفيف وتيرة استعلام Android عند ضغط الوسيط | Android | VERIFIED بـ88 اختبارًا وlint وبناء محلي |
| حجب نتيجة الجرد بعد سحب إذن التحكم | المنسّق | VERIFIED باختبار المحادثة |

## متابعة خطط القراءة وقدرات الهاتف

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| عدّ عناصر النافذة النشطة ضمن سجل قابل للاستئناف وإصدار مهارة جديد | الذكاء وWindows | VERIFIED — CI 2026-11-30 |
| اختصارات إعدادات النظام المحلية | Android | VERIFIED — CI 2026-11-30 |
| التخطيط العام والكتابة المسترجعة والتكامل الصوتي | المنسق | READY — not completed |
| القبول عبر أجهزة فعلية | المنسق | BLOCKED — physical devices unavailable |
| ذاكرة عرضية من سجل المهام | الذكاء والذاكرة | VERIFIED — CI 2026-11-30 |
| خطط قراءة مترابطة قابلة للاستئناف | الذكاء والمنسق | VERIFIED — CI 2026-11-30 |
| تخطيط قراءات عام لأدوات التطبيق | Cognitive | VERIFIED — CI 2026-11-30 |
| ترتيب استرجاع الملاحظات المحفوظة | Memory | VERIFIED — CI 2026-11-30 |
| تحقق بناء Windows وAndroid | المنسّق | VERIFIED — 948 passed, 3 skipped; Android lint/build passed. Signing and physical devices remain blocked. |
| استئناف سير القراءة العام للتطبيق | Cognitive / Storage | IMPLEMENTED — CI pending |

| استئناف سير القراءة بعد فشل جزئي | Orchestrator / Storage | IMPLEMENTED — CI pending; identical plan only, fresh approval, retries rejected/skipped reads and skips returned reads |


## متابعة مخطط القراءة الطبيعي — `2e871f1` — 2026-11-30

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| تحويل طلب القراءة باللغة الطبيعية إلى DAG محدود | المنسّق / Cognitive | VERIFIED — مخطط النموذج محصور في قائمة أدوات قراءة ثابتة، والتحقق يرفض الأداة المجهولة والمعاملات الإضافية والدورات |
| قراءة عناوين تبويبات المتصفح | Windows | VERIFIED بالاختبارات — قد تنتقل نافذة المتصفح للمقدمة مؤقتاً، ويُذكر ذلك قبل الموافقة |
| قراءة أسماء الملفات والبيانات الوصفية المحدودة | Windows | VERIFIED بالاختبارات — الأسماء والأحجام فقط من جذر منطقة الملفات المسموح بها، دون المسارات أو المحتوى |
| الموافقة والسجل والاستئناف | المنسّق / Storage | VERIFIED — لا تنفيذ قبل موافقة المالك؛ سجل الخطوات دائم ومحدود؛ خرج الخطة لا يتجاوز 6000 محرف |
| Windows CI | المنسّق | VERIFIED — 980 passed, 2 skipped؛ بناء EXE وSetup وSHA-256 ورفع artifact ناجحة |
| Android CI | Android | VERIFIED — unit tests وlint وDebug وUnsigned Release builds ورفع artifacts ناجحة |
| القبول على أجهزة فعلية والتوقيع | المنسّق | BLOCKED — يتطلب Windows وهاتف Android فعليين ومفاتيح توقيع معتمدة |
| استئناف خطط كتابة الملفات المحدودة | المنسّق / Storage | IMPLEMENTED — حمولة مشفرة، دليل مخرجات، تسوية يدوية للخطوات غير المؤكدة، وموافقة جديدة؛ CI على الالتزام d5821d2 ناجح |
| التخطيط الهرمي العام وتمرير مخرجات الأدوات إلى مدخلات الخطوات التالية | Cognitive / Orchestrator | READY — لم يُنفّذ بعد؛ يجب الحفاظ على موافقة المالك وسجل الاسترداد الآمن |


## CI verification — `e65200f2` — 2026-11-30

| Task | Owner | Status |
| --- | --- | --- |
| Stabilize Robolectric runtime SDK downloads | Android / Orchestrator | VERIFIED — Google Maven Central mirror; Android unit tests, lint and Debug build passed |
| Verify Windows package after intent-guard changes | Orchestrator | VERIFIED — 983 passed, 3 skipped; EXE startup and Setup artifact passed |
| Sign production artifacts and test physical devices | Orchestrator | BLOCKED — signing credentials and physical Windows/Android/browser environments required |
| General hierarchical write plans, safe write recovery and typed output-to-input dataflow | Cognitive / Orchestrator | READY — not implemented; keep owner preview and durable checkpoints as hard requirements |


## متابعة استرداد خطط الكتابة — d5821d2 — 2026-12-01

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| حفظ معاملات خطة الملفات بتشفير مرتبط بالمهمة والجلسة | Storage / المنسّق | IMPLEMENTED — حمولة AES-GCM منفصلة عن graph_json المرئي |
| حفظ دليل مخرجات لكل خطوة | Windows / Storage | IMPLEMENTED — SHA-256 للملفات، بصمة شجرة ZIP، وهوية المجلد |
| استئناف الجزء المتبقي دون إعادة الخطوات المكتملة | المنسّق | IMPLEMENTED — تسوية pending/unknown يدوياً، فحص المخرجات، معاينة وموافقة جديدة |
| منع تكرار continuation وتنظيف بيانات الاستئناف | Storage | IMPLEMENTED — متابعة واحدة لكل مصدر؛ حذف الحمولة عند إيقاف الذاكرة أو الخصوصية أو اكتمال السلسلة |
| Windows CI | المنسّق | VERIFIED — 1,029 passed, 2 skipped؛ EXE وSetup artifact ناجحان |
| Android CI | Android | VERIFIED — unit tests وlint وDebug build ناجحة |
| اختبار تكامل أمر الاستئناف في الخدمة | المنسّق | VERIFIED — 79a8cba؛ معاينة المتبقي فقط، موافقة المالك، عدم إعادة الخطوات المكتملة وتنظيف حمولة السلسلة بعد النجاح |
| التخطيط الهرمي العام وتمرير البيانات المهيكلة بين الأدوات | Cognitive / Orchestrator | OPEN — لم يُنفّذ بعد |
| القبول على الأجهزة الفعلية والتوقيع | المنسّق | BLOCKED — Windows وهاتف Android ومفاتيح توقيع مطلوبة |


## تحقق استئناف الخدمة وتنظيف السلسلة — 79a8cba — 2026-12-01

| المهمة | المسؤول | الحالة |
| --- | --- | --- |
| اختبار أمر الاستئناف من واجهة RemoteAssistant | المنسّق | VERIFIED — الخطة توقفت بعد إنشاء المجلد، ثم استؤنفت خطوة النسخ فقط بعد موافقة جديدة |
| منع إعادة الخطوات المكتملة | Windows / Storage | VERIFIED — لا يعاد إنشاء المجلد المكتمل |
| تنظيف الحمولة المشفرة عند اكتمال السلسلة | Storage | VERIFIED — حذف حمولة child وكل source ancestors |
| Windows CI | المنسّق | VERIFIED — 1,030 passed, 2 skipped؛ EXE وSetup artifact ناجحان |
| Android CI | Android | VERIFIED — unit tests وlint وDebug build ناجحة |
| typed output-to-input dataflow | Cognitive / Orchestrator | NEXT — يدعم حالياً مراجع مجلدات محدودة؛ مطلوب مراجع ملفات/مجلدات typed بين الأدوات |
| التخطيط الهرمي العام والذاكرة الدلالية | Cognitive | OPEN |
| القبول على الأجهزة الفعلية والتوقيع ومراجعة الأمان | المنسّق | BLOCKED — Windows وهاتف Android ومفاتيح توقيع ومراجع مستقل مطلوبون |


## Typed file-action graph continuation — 2026-12-01

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Typed directory outputs from folder creation and ZIP extraction | Orchestrator | Existing bounded file-action graph | IMPLEMENTED — regression coverage added; latest CI pending |
| Typed file outputs from copy/move into later copy/move/ZIP source inputs | Orchestrator | Typed output validation and encrypted resume payload | IMPLEMENTED — copy-to-copy and copied-ZIP-to-extract tests added; latest CI pending |
| Verify completed typed file outputs and resolve remaining steps on resume | Orchestrator | Encrypted evidence and explicit fresh approval | IMPLEMENTED — copy-to-copy resume regression added; latest CI pending |
| General hierarchical workflow engine spanning read and write tools | Orchestrator / Cognitive | Typed file graph, read graph, provider contracts, shared durable ledger | READY — architecture and implementation remain open |
| Expand semantic/episodic memory and evaluate relevance | Memory / Cognitive | Existing consent, provenance and correction boundaries | READY |
| Whole-database encryption and deletion/rollback review | Security / Storage | Existing owner-note and resume-payload encryption | BLOCKED — requires dedicated migration and recovery review |
| Fresh Windows and Android CI for latest head | Orchestrator | Current PR head `4890fb9` | RUNNING — Windows `46604478474`, Android `46604478184` |
| Physical-device pairing, multi-network, voice and browser acceptance | Orchestrator / Android / Multimodal | Supported Windows host and physical Android device | BLOCKED — requires owner hardware |

No workflow result is marked VERIFIED until both current CI jobs complete successfully. The pull request remains draft and no merge/release is authorized.


## Mixed workflow engine — active development queue — 2026-12-01

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Shared typed read/write graph contract | Orchestrator / Cognitive | Existing read and file graph validators | IMPLEMENTED — CI pending |
| Shared durable mixed-run ledger and encrypted write-argument payload | Storage / Security | Existing desktop_runs and desktop_run_payloads migration model | READY — design and migration review required |
| Unified executor with read/write adapters, approval, cancellation and dependency blocking | Orchestrator / Windows | Shared contract and durable ledger | BLOCKED on ledger design |
| Typed dataflow limited to declared file outputs; observations stay opaque | Cognitive / Security | Shared graph contract | PARTIAL — validation boundary implemented; executor wiring remains |
| Resume after interruption, with manual reconciliation for uncertain writes | Storage / Windows | Unified executor and output evidence | DEPENDENT — current file-only resume remains verified; mixed resume not implemented |
| Semantic memory and retrieval evaluation | Memory / Cognitive | Consent, provenance, retention and local/remote embedding decision | READY — current BM25 lexical retrieval remains baseline |
| Whole-database encryption migration and rollback | Storage / Security | Backup compatibility and recovery design | BLOCKED — requires dedicated migration review |
| Physical Windows/Android/browser/audio acceptance | Orchestrator / Android / Multimodal | Real host, phone, browser and network | BLOCKED — hardware required |


## Provider-boundary hosted-CI correction — 2026-12-02

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Align Groq, personal-assistant and local-service tool-call mocks with explicit provider completion status | Cognitive / QA | Runtime requires `finish_reason=tool_calls` before dispatch | IMPLEMENTED — three failing test fixtures corrected; new hosted CI pending |
| Re-run Windows tests, installer packaging and Android build on the correction commit | Orchestrator | Updated test fixtures and docs | PENDING — do not mark verified until exact-head runs complete |
| Render deployment check | Release / Infrastructure | Render service integration | QUEUED / NOT VERIFIED |

## Cooperative cancellation for file writes — 2026-12-02

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Cancel staged copy before atomic publish and preserve source/destination invariants | Windows / Orchestrator | Mixed workflow cancellation gate | IMPLEMENTED — regression added; exact-head hosted CI pending |
| Preserve both paths and require reconciliation when a move is cancelled after destination publication | Windows / Security | Partial-move ambiguity receipt | IMPLEMENTED — regression added; native Windows acceptance pending |
| Stop long file/tree evidence hashing without marking a published write as safely rejected | Orchestrator / Storage | Encrypted output evidence ledger | IMPLEMENTED — regression added; exact-head hosted CI pending |

## Legacy executor cancellation parity — 2026-12-02

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Propagate stop through legacy copy/move staging and evidence hashing | Windows / Orchestrator | Shared file cancellation contract | IMPLEMENTED — regressions added; exact-head CI pending |
| Preserve unresolved state when legacy output evidence is interrupted | Storage / Security | Existing mutation ledger | IMPLEMENTED — regression added; exact-head CI pending |

## Semantic-memory consent hardening — 2026-12-02

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Fail closed on malformed/noncanonical note consent flags before local embedding | Memory / Security | Existing owner-note consent and local embedding boundary | IMPLEMENTED — regressions added; exact-head CI pending |

## Shared memory consent boundary — 2026-12-02

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Apply canonical consent validation to lexical and embedding memory retrieval | Memory / Security | Shared owner-note consent model | IMPLEMENTED — regressions added; exact-head CI pending |

## Owner-note retrieval integration — 2026-12-02

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Feed relevant owner notes into bounded context from the active chat only | Memory / Cognitive | Source-session filter, consent and retrieval rankers | IMPLEMENTED — same-chat and memory-disabled regressions added; exact-head CI pending |
| Prefer explicitly configured loopback semantic ranking with local lexical fallback | Cognitive / Security | Trusted local embedding endpoint and no-cloud policy | IMPLEMENTED — mocked integration regression added; real model relevance pending |


## V3.0 continuation — 2026-12-03 — exact head `39ae126`

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Provider transient-failure retries and local/cloud isolation | Cognitive / Orchestrator | Existing provider boundary | VERIFIED in exact-head Windows CI |
| Source archive credential-file and high-confidence token preflight | Factory / Security | Explicit byte-map ZIP contract | VERIFIED in exact-head Windows CI; heuristic only |
| Windows installer and SHA-256 artifact | Orchestrator / Platforms | Exact-head Windows CI | VERIFIED — unsigned artifact |
| Android Debug/unsigned Release and API 35 startup | Android / Platforms | Exact-head Android CI | VERIFIED — unsigned artifacts |
| Encrypted provider credential vault and user-selectable provider registry | Cognitive / Security / UI | SecurityManager and Settings lifecycle | READY — next implementation slice |
| Trusted multilingual embedding model and real Arabic relevance | Cognitive / Owner | Trusted model endpoint and consent policy | BLOCKED pending configured model and evaluation |
| OS-isolated generated-project build backend | Factory / Security | Project manifest, dependency policy and sandbox backend | OPEN |
| Physical Windows/Android/network/browser/audio acceptance | Platforms / Owner | Owner hardware and external test network | BLOCKED |


## V3.0 continuation — encrypted credential foundation — 2026-12-03 — `935d3c2`

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Encrypted named-secret store | Security | Existing SecurityManager master key and AES-GCM | VERIFIED in exact-head hosted Windows CI |
| Provider runtime and Settings UI integration | Cognitive / Security / UI | Encrypted secret store | NEXT — not yet integrated |
| Groq/local/OpenAI-compatible provider selection and endpoint validation | Cognitive / UI | Provider configuration and vault integration | OPEN |
| Native OpenAI Responses, Anthropic and Gemini adapters | Cognitive | Current provider schemas and tool-call translation tests | OPEN |
| Trusted multilingual embedding model and real Arabic relevance | Cognitive / Owner | Trusted model endpoint and evaluation data | BLOCKED |
| OS-isolated generated-project build backend | Factory / Security | Project manifest, dependency policy and sandbox backend | OPEN |
| Physical Windows/Android/network/browser/audio acceptance | Platforms / Owner | Owner hardware and external test network | BLOCKED |


## V3.0 continuation — provider integration — 2026-12-03 — `bf71809`

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Encrypted named-secret store integration with provider runtime and Settings | Cognitive / Security / UI | SecurityManager vault and Settings lifecycle | VERIFIED in exact-head Windows CI |
| Groq/local/OpenAI-compatible selection and URL validation | Cognitive / UI | Provider contract and vault | VERIFIED in hosted tests; live endpoints not all verified |
| Native Anthropic Messages tool loop | Cognitive | Canonical tool contract and encrypted key store | IMPLEMENTED / MOCK-TESTED; live API unverified |
| Provider credential refresh and localized setting IDs | Cognitive / UI | Settings callback and combobox maps | VERIFIED in exact-head Windows CI |
| Native Gemini GenerateContent continuation | Cognitive | Persist/replay provider-native thoughtSignature and response parts | DEFERRED |
| Real multilingual embedding model and Arabic/Jordanian relevance | Cognitive / Owner | Trusted local model and consented evaluation corpus | BLOCKED |
| Project manifest, generation and isolated build backend | Factory / Security | Threat model, dependency policy, OS sandbox | OPEN |
| Windows/Android hosted build and emulator smoke test | Platforms | Exact-head source | VERIFIED — artifacts unsigned |
| Physical devices, external relay/network/browser/audio | Platforms / Owner | Owner hardware and external test environment | BLOCKED |
| Independent security review and production signing | Security / Owner | Review and signing credentials | OPEN / BLOCKED |

The three workstreams remain a coordination map, not a claim that independent worker processes are currently running.
