# Acceptance matrix

| Capability | Evidence required | Current status |
| --- | --- | --- |
| Baseline | Startup, browser syntax and existing regression results | Linux baseline passed 585, skipped 12. Launcher and browser syntax passed. |
| Model and reasoning | Groq compatibility tests, structured evidence and real local-provider probe when configured | Opt-in local text inference verified with llama.cpp on Linux; Groq request regression passes. Qwen3-0.6B missed both Jordanian Arabic inventory prompts. The companion now handles both via approved direct Windows reads in regression tests. Broader dialect recognition and structured planning remain open. |
| Provider tool boundary | Validate every model-proposed argument against the advertised tool schema and accept dispatch only after a completed provider tool-call response | Recursive nested-object/array/string/numeric validation and exact `finish_reason=tool_calls` checks are implemented with targeted regressions. Exact-head Windows and Android CI passed on `ec91bbd`; provider/model behavior beyond the synthetic tests remains separate. |
| Memory | Consent, relevance, corrections, deletion and persistence after database reopen | Same-chat owner notes feed bounded model context using opt-in local semantic ranking first and local bilingual lexical fallback; source-session filtering prevents cross-chat loading. Consent validation is shared and fail-closed. A synthetic bilingual/Jordanian-Arabic lexical probe now passes 12/12, with 10/10 expected top results and 2/2 correct abstentions. Arabic concept expansion is capped at three prefix/article removals and note text at 8,000 characters. Primary profile and auxiliary SQLite files are AES-GCM encrypted at rest with migration/backup/restore regressions. Real embedding-model relevance and broader cross-session evaluation remain open. |
| Task recovery | Restart mid-task and distinguish safe read retry from uncertain write | Desktop receipts and model-step evidence survive encrypted SQLite reopen. Read-only and bounded mixed file-write DAGs resume with fresh approval. Typed outputs, manual reconciliation of uncertain writes, and lineage cleanup are covered. General nested/hierarchical plans and broad tool coverage remain open. |
| Cross-device | Authenticated Android/Windows protocol interoperability and physical transfer | Authenticated capability response drives Android desktop control availability. Local relay, event epoch restart and approval catch-up regressions pass. Android desktop-text receipts and relay replay SQLite stores are encrypted at rest. Physical transfer and production relay behavior remain unverified. |
| Voice and vision | Real microphone, screen, speech round trip, language accuracy and measurable latency | Android audio cancellation and editable transcript lifecycle covered by simulated regressions. WASAPI endpoint selection and two-tone capture detection pass with a simulated backend. Direct HTTPS preview tested with simulated WASAPI. Local OCR recognized synthetic Arabic and English images. Physical cable routing, browser audio, latency, relay streaming and application OCR remain open. |
| Learning | Versioned procedure, verified outcome and owner review | Versioned sequential and dependency-graph procedures support fixed read-only windows/apps/active UI/browser tabs/file metadata tools. Fresh approval and exact completed ledger evidence are required. Parameterized and write procedures remain disabled. |
| Security | Adversarial input, authorization, replay and leakage regressions | Primary and auxiliary SQLite files are AES-GCM encrypted at rest; wrong-key, tamper, atomic-publication, process-lock, legacy-migration, authenticated downgrade-marker and missing-database fail-closed tests pass. Provider tool contracts, browser target validation, source-chat privacy and partial Windows input regressions pass. Independent review, memory/pagefile threat review and physical tests remain open. |
| Builds | Fresh supported Windows and Android artifacts for the exact development revision | VERIFIED on exact code head `ec91bbd`: Windows run `47041999874` passed 1,211 tests (2 skipped), lexical probe 12/12, packaged startup, Inno Setup, SHA-256 sidecar and artifact upload; Android run `47041999847` passed unit tests, lint, Debug and unsigned Release builds. Windows Setup and both Android APK artifacts were uploaded. Artifacts remain unsigned; physical-device acceptance and production signing remain open. |

## آخر نتائج القبول بالعربي

| الميزة | المتحقق | المتبقي |
| --- | --- | --- |
| متابعة المهام | قراءة متابعة منقطعة بموافقة جديدة؛ الإيقاف يمنع القراءة إذا وصل بين الموافقة والبدء | استئناف الخطط العامة التي تحتوي على كتابة |
| حماية الذاكرة | قاعدة SQLite مشفرة بالكامل أثناء التخزين، مع علامة HMAC خارجية ترفض استبدالها بملف SQLite نصي أو إنشاء قاعدة فارغة بعد فقدانها؛ اختبارات الترحيل وتدوير كلمة المرور والمفتاح الخاطئ ناجحة على Linux | اختبار الترحيل/التراجع على Windows فعلي، مراجعة النسخ التاريخية والذاكرة/pagefile، وتدقيق تشفيري مستقل |
| Windows | محاكاة تغيّر التركيز أثناء اختصارات المتصفح | تثبيت وتشغيل النسخة والتحقق من المتصفح على Windows |
| فهم الصور | قراءة منطقة مختارة من صورة اصطناعية باستخدام Tesseract فعلي على Linux | التحقق داخل تطبيقات Windows وAndroid |
| الربط | اختبار محلي للربط والاسترجاع، وزر حالة المهمة عبر Android | الهاتف والكمبيوتر الفعليان عبر شبكتين، واختبار الصوت في المتصفح |
| سحب إذن الصوت | معاينة الصوت في اتصال HTTPS مباشر أو عبر وسيط محلي تتوقف عند تعطيل تحكم الكمبيوتر أثناء التشغيل، مع مخرج صوت محاكى | تجربة الصوت على هاتف ولابتوب فعليين عبر Render |
| خادم Render | في نقطة تحقق سابقة استجاب مسار الصحة العام `/health` بـ HTTP 200 وأعلن إصدار البروتوكول 1 | حالة النشر والصحة الحالية غير معاد التحقق منها؛ `autoDeploy: false`، واختبار اقتران وتحكم وصوت من شبكة خارجية ما زال مطلوباً |
| خطة قراءة متعددة الخطوات | `/read_plan` يقبل 2 إلى 8 خطوات جرد. `/resume_inventory` يعرض الجزء المتبقي ويحتاج موافقة بعد إعادة فتح السجل | التخطيط الهرمي العام واسترجاع خطوات الكتابة |
| Android المحلي | زر فتح إعدادات Wi-Fi يطلق إجراء نظام ثابتًا بعد نقرة. 77 اختبارًا وlint وبناء | القدرات المحلية الأوسع، وتشغيل الزر على هاتف فعلي |
| OCR والشفافية | تجربة Tesseract الفعلية على صورة اصطناعية استخرجت النص المرئي فقط | تشغيل OCR داخل Windows الفعلي |
| اختيار أداة فتح موقع | صيغ أردنية إضافية تحافظ على الرابط وتستخدم معاينة موجودة | اختبار متصفح فعلي وتوسيع تقييم النموذج |
| نتائج جسر المتصفح | اختبارات محلية تؤكد قبول نتيجة واحدة بعد التسليم وقبل انتهاء الصلاحية | اقتران الجسر ببيانات اعتماد واختبار Chrome فعلي |
| إجراء قراءة قابل لإعادة الاستخدام | حفظ الإصدار، معاينة الخطوات الدقيقة عند كل تشغيل، وعدّ التنفيذ الكامل فقط بالرجوع إلى السجل | تعلّم إجراءات عامة من النتائج ومراجعتها |
| تشفير ملاحظات المالك | تشفير AES-GCM للمحتوى تحت مفتاح التطبيق وترحيل الصفوف، مع استعادة محمولة وفحص المفتاح قبل الكتابة | مراجعة مستقلة لصيغة AES-GCM، وفحص النسخ التاريخية والذاكرة/pagefile، وقبول Windows فعلي |
| الجرد المحكي | عبارات أردنية متعددة الخطوات تستعمل سجل القراءة المشترك، وتتوقف عند سحب إذن التحكم | تعميم الخطط على أدوات أخرى وإثبات السلوك على جهاز فعلي |
| حراسة إدخال الرابط | محاكاة تبديل التركيز أثناء كتابة الرابط تثبت توقف الإدخال قبل إرسال بقية النص أو Enter | اختبار متصفح وWindows فعليين |
| إعادة تفاوض Android | بعد إعادة تشغيل Windows يعاد تطبيق إذن التحكم والملفات والصوت والمهام | اختبار إعادة تشغيل فعلية عبر شبكتين |
| خطأ التنفيذ العام | عند اعتراض خطأ بعد تسجيل المهمة تظهر النتيجة غير مؤكدة، وتبقى الخطوة المعلقة في السجل | التحقق من أثر الكتابة فعليًا قبل تقديم استئناف عام |
| صلاحية خطوات الجرد | يتوقف الجرد الصريح عند تعطيل مساعد الكمبيوتر، والإجراء المحفوظ عند تعطيل التعلّم | تحقق الإعدادات في تجربة على جهاز Windows فعلي |
| فحص مسارين للملف نفسه | تمييز مسار مكرر أو رابط صلب من ملفين منفصلين متطابقي المحتوى | تجربة نظام ملفات Windows الفعلي |
| إعادة الاتصال التلقائية | تستخدم بيانات الاقتران المحفوظة عند وجود مسودة مختلفة في حقول الاتصال | تجربة انقطاع فعلي بين شبكتين |
| أدلة قراءة النموذج | فشل القائمة أو الوصول يظهر في السجل. نجاح قراءة أخرى لا يمحو فشل القراءة الأصلية | اختبار أدوات Windows الفعلية |
| التحقق قبل نشر نسخة | رفض مصدر استُبدل أو اختفى، وحفظ الوجهة التي تظهر أثناء النسخ | التحقق على NTFS فعلي |
| إلغاء معاينة الصوت | يوقف التطبيق التسجيل محليًا، ويستخدم معرّف المعاينة لإرسال طلب إيقاف إذا وصل رد الوسيط | توقيت الإلغاء عبر Render على هاتف وWindows فعليين |
| نتيجة فحص المسارات | يسقط التطبيق الرد إذا تغيرت المحادثة أو تم الإيقاف أو سحب الإذن | تحقق عبر أجهزة فعلية |
| بقايا النص بعد ترحيل الملاحظات | SQLite يمسح سجلات الصفحات المعاد كتابتها، ويحاول تفريغ WAL بعد ترحيل ملاحظات المالك | تشفير قاعدة البيانات بالكامل، وبقايا قارئ نشط أو نسخة تاريخية |
| إعادة فحص اختصارات البرامج | يعرض عدد الاختصارات في الصفحة وما إذا كان الفحص جزئيًا، دون تغيير حالة المهمة الأصلية | تجربة Windows الفعلي |
| التحقق بعد نشر نسخة | تغيّر هوية الوجهة بعد النشر يعطي نتيجة غير مؤكدة، وتبقى الملفات الموجودة | اختبار NTFS على Windows |
| نهاية نطق Android | رد TTS قديم وعينة صوت لا يكملان الرد الجاري ولا يعيدان الاستماع | تجربة محرك TTS وميكروفون هاتف فعلي |
| سلامة سجل التنفيذ | نتيجة نهائية تبقى ثابتة، وخطوات الجرد محصورة بالترتيب والأدوات المراجعة | تعميم تعريفات مهام الكتابة |
| إلغاء نقل ملف بعد تسجيله | إذا وصل الإيقاف قبل بدء العملية، تنتقل الخطوة من معلقة إلى متخطاة ويبقى الملف في مكانه | تجربة نظام الملفات الفعلي |
| أسماء أجهزة Windows | تُرفض الأسماء المحجوزة في أي جزء من مسار تعديل أو مقارنة، قبل فتح الملف | اختبار Windows الفعلي |
| إيقاف تسجيل Android | فحص الإلغاء قبل قراءة الميكروفون وبعدها، وتفريغ مخزن PCM عند الخروج. نجحت محاكاة الإيقاف أثناء القراءة | قياس الإيقاف أثناء الصوت المباشر على هاتف فعلي |
| دليل الإجراء بعد الإرسال | إذا تعذّر تفسير رد أداة غيّرت حالة الكمبيوتر، تُسجّل النتيجة غير مؤكدة ويتوقف التنفيذ | تجربة Windows الفعلي |
| نتيجة إيصال الكتابة | تحافظ قاعدة البيانات على أول نتيجة نهائية بعد إعادة الاتصال | اختبار Windows وAndroid على شبكتين |
| استعلام إيصال Android | غياب الاتصال أو الرد غير الصالح يبقي الإيصال محفوظًا، وتُعرض المراجعة اليدوية بعد ردود فعلية متكررة | قطع الشبكة وإعادتها بين هاتف وWindows فعليين |
| قراءة نص الصفحة | يرفض نوع بيانات غير صالح ويسجّل محاولة القراءة، ويهمل الرد بعد الإلغاء | تجربة إضافة متصفح فعلية على Windows |
| فحص مجلد الاسترداد | مقارنة هوية الوجهة بعد النقل تميّز النتيجة غير المؤكدة عند تبدّلها أو اختفائها | تجربة NTFS وWindows الفعليين |
| نتيجة نقل بعد تبدّل المحادثة | يبقى سجل نتيجة النقل صحيحًا وتُحجب رسالة النتيجة بعد الإيقاف أو تبدّل الجلسة أو سحب الإذن | قبول فعلي عبر جهازين |
| بدء استماع Android | لا يبدأ أثناء استعادة أحداث الاتصال أو وجود موافقة، ويعيد فحص إذن الإملاء | اختبار هاتف فعلي |
| حدود التخطيط | بلوغ حد الخطوات يسجّل النتيجة غير مؤكدة. الإيقاف أثناء انتظار النموذج يستبعد رده | اختبار Windows فعلي |
| نتيجة الجرد بعد سحب الإذن | سحب إذن التحكم أثناء إعادة الفحص يمنع ظهور الرصد في المحادثة | تجربة جهاز فعلي |
| استرجاع الملفات | نقل داخل الوحدة دون استبدال، والتحقق من الوجهة بعده، واستخدام النسخ الموثّق عبر الوحدات | إعادة التحقق على Windows وNTFS فعليين |
| استعلامات Android عند ضغط الوسيط | زيادة مهلة إعادة قراءة الأحداث بعد 429، مع حفظ الاقتران والعودة إلى التحديث المعتاد عند النجاح | اختبار حمل Render وهاتف فعلي |
| سلامة اقتراحات النموذج المتدفقة وغير المتدفقة | رفض مفاتيح JSON المكررة والقيم غير المنتهية ومنع خلط خيارات الاستجابة؛ أضيفت اختبارات انحدار | نتائج CI للالتزام الجديد مطلوبة؛ لا يثبت ذلك قبول الأجهزة الفعلية |
| صلاحية نتيجة المهارة وخطة القراءة | حراسة بعد قراءة العدّ والخطوة الأخيرة؛ فصل دليل رجوع الأداة عن نجاح الخطة وحجب المحتوى عند سحب الإذن | نتائج CI واختبار جهاز فعلي |
| التعلّم من دليل تنفيذ فريد | إضافة حجز ذري لدليل نجاح الجرد ومنع العدّ المتكرر ورفض النجاح دون دليل | نتائج CI؛ العدادات القديمة لا تتضمن سجل أدلة تاريخي |
| توسيع خطط القراءة | خيار active لعدّ عناصر الواجهة، مع الاسترجاع وإعادة الفحص ومراجعة إصدار المهارة 2 | نتائج CI والرصد الفعلي؛ التخطيط العام غير مكتمل |
| إجراءات هاتف محلية | اختصارات Bluetooth والبطارية بنقرة المستخدم دون اقتران | نتائج CI وقبول هاتف فعلي؛ ليست تحكمًا شاملاً بالتطبيقات |
| ذاكرة عرضية محدودة | /episodes يعرض بيانات التنفيذ والوقت والمتابعة ضمن المحادثة وبإذن التعلم؛ وقت قديم مجهول يبقى مجهولًا | نتائج CI؛ توسيع الذاكرة والتشفير الكامل غير مكتملين |
| تخطيط اعتماد صريح | /read_graph و/resume_graph مع رسم محفوظ، تحقق الدورات، فروع مستقلة، موافقة جديدة واستئناف القراءة الناقصة | نتائج CI؛ التخطيط العام وإجراءات الكتابة وتخطيط النموذج التلقائي غير مكتملة |
| موضع اختبار تكامل الرسم | نقل اختبار /read_graph إلى ملف الخدمة الذي يعرّف Fixture المحادثة | إعادة CI بعد الإصلاح |
| تخطيط قراءات عام داخل التطبيق | prepare_read_workflow يعرض 1–5 أدوات قراءة مسموحة ويطلب موافقة؛ يستمر بعد فشل قراءة مستقلة | نتائج CI؛ لا يدعم الكتابة أو الاستئناف الدائم |
| ترتيب استرجاع ملاحظات الذاكرة | BM25 محلي مؤقت، تطابق عبارة وتغطية كلمات وتطبيع عربي، دون فهرس نصي دائم | نتائج CI؛ ليس بحثًا دلاليًا بالتضمينات |
| ملكية اختبارات سير القراءة | اختبارات تكامل الموافقة والإلغاء في ملف اختبارات الوكيل، واختبارات التحقق الخالص في ملف مستقل | إعادة Windows CI بعد إزالة النسخ المكررة |
| Windows CI — `bec8131` | 948 اختبارًا ناجحًا و3 متخطية؛ PyInstaller وEXE startup وInno Setup وSHA-256 ورفع artifact ناجحة | بناء غير موقع؛ قبول Windows فعلي ما زال مطلوبًا |
| Android CI — `bec8131` | اختبارات التطبيق وlint والبناء ورفع artifact ناجحة | Debug غير موقع؛ قبول هاتف فعلي مطلوب |
| استئناف سير القراءة العام | سجل دائم لكل خطوة؛ يعاد استخدام الخطة المطابقة بعد إعادة فتح SQLite وتُتخطى القراءات المكتملة | نتائج CI؛ لا يدعم إعادة تشغيل الكتابة أو الاستئناف التلقائي دون موافقة جديدة |
| اعتماد خطوات سير القراءة | تحقق DAG، ترتيب طوبولوجي، منع الدورات والمراجع المفقودة، تخطي التابع عند فشل المتطلب | نتائج CI؛ لا يوجد تمرير بيانات مخرجات بين الخطوات |
| خصوصية مدخلات سير القراءة الدائم | رفض المعاملات النصية الحرة في الخطط المخزنة؛ السماح فقط بأدوات قراءة بلا معاملات | نتائج CI؛ استدعاءات البحث النصية تبقى خارج الخطة الدائمة |

| استئناف سير قراءة فشل جزئيًا | إعادة استخدام سجل مطابق بحالة failed/stopped، وتجاوز الخطوات الناجحة وإعادة المحاولة للخطوات المرفوضة/المتخطاة بعد معاينة وموافقة جديدتين | CI على الالتزام `3cf84d4` قيد التشغيل؛ قراءة فقط، لا يشمل استئناف الكتابة |


## Natural-language read-only desktop graph — 2026-11-30

| Capability | Evidence | Current status |
| --- | --- | --- |
| Model-assisted read planning | Natural-language requests are converted into a maximum-eight-node DAG. The parser accepts only windows, apps, active UI count, browser-tab titles, and permitted file-area metadata; it rejects unknown tools, extra arguments, duplicate IDs and cycles. | VERIFIED by Windows CI on `2e871f1`; live model quality still needs physical acceptance |
| Approval and execution | The proposed graph is previewed before execution. No graph read runs before owner approval. Private sessions do not use this persistent graph path. | VERIFIED by service regression tests |
| Data minimization | Tab URLs, file paths and file contents are not returned by these inventory readers. Each list is capped at 20 entries and graph output at 6000 characters. | VERIFIED by regression tests |
| Cross-device and physical acceptance | Windows and Android builds pass in CI. Browser foreground behavior, real file-area scope, Android task display, relay and voice still need physical-device checks. | BLOCKED on actual devices |
| General write planning | This graph cannot click, type, publish, delete, move or write. General write-action planning and safe write recovery remain separate open work. | OPEN |

## Mixed-action negative intent guard — `13cca7ec` — 2026-11-30

| Check | Evidence | Status |
| --- | --- | --- |
| Ordinary Arabic colloquial read request | `ورجيني الملفات بس` remains eligible for read planning | VERIFIED |
| Arabic exclusion | `اعرض التبويبات بس مش الملفات` is rejected by the read-only planner | VERIFIED |
| English conjunction with exclusion | `but not`, `except`, `but don't`, `and don't`, `but do not`, and `but never` are rejected | VERIFIED by regression tests |
| Windows CI | 980 passed, 2 skipped; source self-test, packaged EXE startup, installer build, SHA-256 and artifact upload succeeded | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941128) |
| Android CI | Gradle unit tests, lint, Debug and unsigned Release build succeeded; both artifacts uploaded | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941155) |
| Real Windows / Android behavior | Browser foreground behavior, physical pairing, file-area scope, voice routing and network switching | BLOCKED — physical-device acceptance required |
| Production signing | Authenticode and Android production signing | BLOCKED — approved signing certificates and credentials are not configured |

## Browser Bridge bearer authentication — verified on 2026-11-30

| Check | Evidence | Status |
| --- | --- | --- |
| Encrypted token at rest | Separate SecurityManager AAD and encrypted file; tests cover ciphertext, unlock persistence and corrupt-token handling | VERIFIED |
| Extension-origin and token gate | Every GET/POST requires an extension origin plus constant-time bearer-token match; empty token fails closed | VERIFIED |
| Rotation | Rotating the encrypted token invalidates the previous session and queued commands | VERIFIED |
| Extension setup | Options page saves token in extension storage; service worker attaches it to every bridge request | VERIFIED by Node worker tests and syntax check |
| Windows CI | 982 passed, 4 skipped; packaged EXE startup, Inno Setup, SHA-256 and artifact upload succeeded | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46507772023) |
| Android CI | Unit tests, lint, Debug and unsigned Release builds succeeded; both artifacts uploaded | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46507772016) |
| Physical browser acceptance | Chrome/Edge/Firefox origin and preflight behavior, extension reload and token rotation | BLOCKED — physical browsers required |
| Same-user threat boundary | Token storage reduces drive-by and unrelated-extension access, not malware with same OS-user access | RESIDUAL RISK — documented |


## Robolectric mirror and latest PR CI — `e65200f2` — 2026-11-30

| Check | Evidence | Status |
| --- | --- | --- |
| Robolectric runtime SDK download | Runtime repository changed to Google's Maven Central mirror after the previous run failed in `MavenArtifactFetcher`; no definitive HTTP status was logged | VERIFIED by next Android CI run |
| Android PR unit tests and lint | `:app:testDebugUnitTest`, `:app:lintDebug` and `:app:assembleDebug` completed successfully | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834600) |
| Android Debug artifact | Debug v1.8.10 uploaded; ZIP SHA-256 `f64668990d6382667a28fe7832c8a4c741bb7a9df21d8fdcc31ae59e9aa6a8bb` | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834600/artifacts/15426362675) |
| Windows regression and installer | 983 passed, 3 skipped; packaged EXE startup, Inno Setup, SHA-256 and upload succeeded | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834580) |
| Windows Setup artifact | v6.0.0 uploaded; ZIP SHA-256 `72518a67ca3f046b6bbef85125002e660c53c7388e86ec47f9bf9f48386b7714` | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834580/artifacts/15427160009) |
| Production signing and physical acceptance | Authenticode signing, production Android signing, real device pairing, external network and browser acceptance | BLOCKED — credentials and physical devices required |


## Encrypted file-action recovery — d5821d2 — 2026-12-01

| Check | Evidence | Status |
| --- | --- | --- |
| Encrypted plan persistence | Exact file-action arguments are encrypted with SecurityManager; AAD binds the run and session. Plaintext graph metadata contains only keys, tools and dependencies. | VERIFIED by SQLite regression tests |
| Completed-output verification | File copies/moves use SHA-256 and size; ZIP output uses a bounded tree digest; created folders retain identity evidence. Changed or missing outputs block continuation. | VERIFIED by regression tests |
| Safe continuation | Pending/unknown writes require explicit /resolve_action; returned steps are skipped; completed folder references are rewritten to validated destinations; a new owner approval is required. | VERIFIED by service-level resume integration test in 79a8cba |
| Retention | No encrypted resume payload when memory is disabled or SecurityManager is locked; private/delete cleanup removes it; successful completion removes payloads in the continuation lineage. | VERIFIED by lineage cleanup integration test in 79a8cba |
| Windows CI | 1,029 passed, 2 skipped; EXE startup, installer, SHA-256 and artifact upload succeeded. | VERIFIED — [run 46591532508](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532508) |
| Windows Setup artifact | v6.0.0 Setup uploaded; ZIP SHA-256 058db58b0cd053093a0ef834e7eb601d7621a8980942c85202d2e43c0ffba462. | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532508/artifacts/15458909364) |
| Android CI | Unit tests, lint and Debug build succeeded; this PR run did not produce an unsigned Release APK. | VERIFIED — [run 46591532509](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532509) |
| Android Debug artifact | Debug v1.8.10 uploaded; ZIP SHA-256 42b15df359df2b70375b17896b87cd7b7c206dc27c30367771b0fba21b9acf95. | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532509/artifacts/15459751088) |
| Physical device acceptance and production signing | Actual Windows/Android file operations, external network, Authenticode and Android production signing. | BLOCKED — devices and signing credentials required |


## Service-level resume and retention verification — 79a8cba — 2026-12-01

| Check | Evidence | Status |
| --- | --- | --- |
| Resume command to execution | Integration test creates the first folder, stops before copy, requests /resume_file_plan, approves the preview and verifies only the copy step runs. | VERIFIED |
| Completed-step non-replay | The completed folder is present before resume; the continuation graph contains only copy_file and succeeds without attempting create_folder again. | VERIFIED |
| Encrypted retention cleanup | Successful child completion removes encrypted resume payloads from the child and parent source run; concise task ledgers remain. | VERIFIED |
| Windows regression | 1,030 passed, 2 skipped in 147.82 seconds; packaged EXE, Setup, SHA-256 and upload succeeded. | VERIFIED — [run 46592573753](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573753) |
| Windows Setup artifact | Setup v6.0.0 uploaded; ZIP SHA-256 b3b3f50a5f8a2c0aaf0ece5642fd648367dcf1c02e3ad4a23b0c4b64eeb4f84b. | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573753/artifacts/15459314778) |
| Android CI | Unit tests, lint and Debug build passed. | VERIFIED — [run 46592573756](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573756) |
| Android Debug artifact | Debug v1.8.10 uploaded; ZIP SHA-256 5f79d21f22934a88a8f3a9abbc54205e87ed66019dcef653fe9b772ddd05bf38. | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573756/artifacts/15459643379) |


## Typed file-action dataflow — CI pending — 2026-12-01

- Directory outputs: `create_folder` and `extract_zip` may feed later `parent_from` and `destination_from` references.
- File outputs: `copy_file` and `move_file` may feed later `source_from` and `path_from` references.
- Every typed reference must point to a declared dependency; a file output cannot satisfy a directory input and vice versa.
- Plan preview resolves the actual source paths and destinations before owner approval. Resume verifies previously completed outputs and substitutes verified paths into only the remaining steps.
- Regression coverage includes extracted-directory chaining, copy-to-copy, copied-ZIP-to-extract, wrong-type rejection and tamper detection during resume.
- Latest regression commit: `4779302`. Windows/Android CI for the latest head has not been confirmed. This does not yet establish a general mixed read/write workflow engine.


### Verified-copy resume regression — CI pending

A copy-to-copy plan is interrupted after its first step. Resume verifies the completed output using its recorded size and SHA-256 evidence, resolves the typed file reference into a concrete source path for the remaining step, removes the completed dependency and executes only the unfinished copy. Regression test: `997d965`. Fresh Windows and Android CI remains required.


## Windows follow-up — 2026-12-01

The first CI pass after typed file-output repairs completed 1,040 tests, 4 failed and 2 skipped. Failures were in success receipt detail (three assertions expected the completed paths) and ZIP preview metadata (missing archive source size). Both code defects were fixed in `51ed380`; fresh CI is required. Do not claim the Windows build is green until the new run completes.


## Latest typed file-action verification — 2026-12-01 — head `7650790`

| Check | Evidence | Status |
| --- | --- | --- |
| Windows regression suite | 1,044 passed, 2 skipped in 178.63 seconds | VERIFIED — [run 46614887758](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887758) |
| Windows source and packaged startup | Source self-test and packaged EXE `--self-test` succeeded | VERIFIED — run 46614887758 |
| Windows installer | PyInstaller app folder, Inno Setup compile, SHA-256 file and upload succeeded | VERIFIED — [Setup artifact 15470047272](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887758/artifacts/15470047272) |
| Android companion | Gradle unit tests, lint and Debug APK assembly succeeded (`BUILD SUCCESSFUL`) | VERIFIED — [run 46614887743](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887743) |
| Android Debug artifact | Uploaded as artifact 15468094869 | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887743/artifacts/15468094869) |
| Typed file/directory dataflow and recovery | Covered by current Windows regression suite, including positive chains, type rejection and resume verification | VERIFIED by current CI |
| Physical Windows/Android, real Chrome/Edge/Firefox, external network, live audio | No physical device observations are available from hosted CI | BLOCKED — requires owner hardware and test network |
| Production signing and independent security review | Signing secrets and independent reviewer are not available to this workflow | BLOCKED — do not label artifacts production-signed |


## Android release CI condition — 2026-12-01 — pending verification

The previous PR workflow run `46616512139` passed unit tests, lint and Debug assembly, but logs confirmed the PR condition selected the Debug-only branch. It did not execute `assembleRelease` and did not upload an unsigned Release APK. Workflow condition and artifact upload were corrected in commit `d773533`; fresh CI and an actual unsigned Release artifact are required before marking the Release build verified.


## Mixed-workflow validation hardening — 2026-12-01 — head `418c201`

| Check | Evidence | Status |
| --- | --- | --- |
| Malformed typed-reference handling | Array/object reference values are rejected as invalid IDs before lookup; regression tests assert `ValueError` instead of an unhandled `TypeError`. | VERIFIED |
| Windows regression suite | 1,058 passed, 3 skipped in 201.59 seconds. | VERIFIED — [run 46623826764](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826764) |
| Windows source and packaged startup | Source self-test, packaged EXE `--self-test`, cloud-only payload and extension syntax succeeded. | VERIFIED — run 46623826764 |
| Windows installer | Inno Setup compile, SHA-256 generation and artifact upload succeeded. Setup remains unsigned. | VERIFIED — [artifact 15474342407](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826764/artifacts/15474342407) |
| Android Debug and unsigned Release | Unit tests, lint, `:app:assembleDebug` and `:app:assembleRelease` succeeded. | VERIFIED — [run 46623826759](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759) |
| Android artifacts | Debug artifact 15473563064 and unsigned Release artifact 15473877605 uploaded. | VERIFIED — [Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759/artifacts/15473563064) · [Unsigned Release](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759/artifacts/15473877605) |
| Workflow-run retention | Both cleanup jobs succeeded; exactly one current Windows run and one Android run remain. | VERIFIED |
| Shared mixed workflow execution/recovery | Current contract validates proposals only; no shared executor or durable mixed-plan recovery is active. | OPEN |
| Physical device, browser, external-network and live-audio acceptance | Hosted CI does not provide these observations. | BLOCKED |
| Production signing and independent security review | Windows Setup and Android Release are unsigned; no independent review has been completed. | BLOCKED |


## Mixed-workflow persistence codecs — 2026-12-01 — head `3a60eb9`

| Check | Evidence | Status |
| --- | --- | --- |
| Metadata-only graph encoding | Encoded graph contains keys, kinds, tool aliases and dependencies only; source paths and arguments are absent. | VERIFIED |
| Encrypted resume-payload codec | Versioned payload round-trips exact plan arguments and operation-specific output evidence. | VERIFIED |
| Evidence type validation | File, created-directory and extracted-tree evidence must match the producing operation; read nodes cannot carry write evidence. | VERIFIED |
| Tamper and malformed-input rejection | Unknown tool and non-sequence graph input are rejected with controlled validation errors. | VERIFIED |
| Windows regression suite | 1,067 passed, 3 skipped in 169.59 seconds. | VERIFIED — [run 46625413579](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413579) |
| Windows Setup artifact | PyInstaller, packaged EXE startup, Inno Setup, SHA-256 and upload passed; installer remains unsigned. | VERIFIED — [artifact 15473603978](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413579/artifacts/15473603978) |
| Android Debug and unsigned Release | Unit tests, lint, Debug and unsigned Release assembly succeeded. | VERIFIED — [run 46625413664](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664) |
| Android artifacts | Debug 15474563636; Unsigned Release 15474838066. | VERIFIED — [Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664/artifacts/15474563636) · [Unsigned Release](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664/artifacts/15474838066) |
| SQLite integration and mixed execution | No mixed-run ledger or shared executor is connected yet. | OPEN |
| Cancellation, unknown-write reconciliation and resume | Must preserve current file-action safety guarantees before mixed execution is enabled. | OPEN |
| Physical-device/browser acceptance and production signing | Hosted CI does not cover these requirements; artifacts are unsigned. | BLOCKED |


## Mixed-workflow SQLite ledger foundation — 2026-12-01 — head `8101933`

| Check | Evidence | Status |
| --- | --- | --- |
| Redacted mixed-run ledger | Stores node key/kind/tool/dependency metadata only; file paths and arguments are excluded. Read aliases are normalized to read-only tool names. | VERIFIED |
| Private-session protection | Private sessions cannot start mixed workflow runs. | VERIFIED |
| Unresolved-write protection | Pending mixed file mutations appear in the unresolved ledger and block a new file-action plan until owner reconciliation. | VERIFIED |
| Encrypted mixed resume payload | Separate AAD namespace; exact plan and output evidence survive database reopen only for unlocked, memory-enabled, non-private sessions. | VERIFIED |
| Write evidence checkpoint | Evidence type must match the file-write tool; invalid evidence does not mark the step returned. | VERIFIED |
| Memory lifecycle | Disabling memory deletes mixed encrypted payloads; successful mixed-run completion clears payloads in its lineage. | VERIFIED |
| Windows regression suite | 1,070 passed, 3 skipped in 197.26 seconds. | VERIFIED — [run 46626909996](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626909996) |
| Windows Setup artifact | Packaged startup, Inno Setup, SHA-256 and upload passed; Setup remains unsigned. | VERIFIED — [artifact 15476851559](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626909996/artifacts/15476851559) |
| Android Debug and unsigned Release | Unit tests, lint, Debug and unsigned Release assembly succeeded. | VERIFIED — [run 46626910012](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012) |
| Android artifacts | Debug 15476771168; Unsigned Release 15476975978. | VERIFIED — [Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012/artifacts/15476771168) · [Unsigned Release](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012/artifacts/15476975978) |
| Unified mixed execution and recovery | No service-level planner/preview/approval/executor or safe continuation path is connected yet. | OPEN |
| Physical device/browser acceptance and production signing | Hosted CI does not cover these requirements; artifacts are unsigned. | BLOCKED |


## Latest mixed-workflow ledger and workflow filtering — 2026-12-01 — head `60b3203`

| Check | Evidence | Status |
| --- | --- | --- |
| Mixed-run SQLite ledger and encrypted payload lifecycle | Run creation, redacted metadata, read-tool normalization, encrypted reopen/retrieval, evidence checkpoint and memory/private cleanup covered. | VERIFIED |
| Windows regression suite | 1,071 passed, 2 skipped in 181.65 seconds. | VERIFIED — [run 46628060612](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060612) |
| Windows Setup artifact | Packaged startup, Inno Setup, SHA-256 and upload passed; Setup remains unsigned. | VERIFIED — [artifact 15479370622](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060612/artifacts/15479370622) |
| Android Debug and unsigned Release | Unit tests, lint, Debug and unsigned Release assembly succeeded. | VERIFIED — [run 46628060548](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548) |
| Android artifacts | Debug 15479485483; Unsigned Release 15478205530. | VERIFIED — [Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548/artifacts/15479485483) · [Unsigned Release](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548/artifacts/15478205530) |
| Documentation-only workflow filtering | `paths-ignore` excludes `docs/**` and Markdown files on push/PR; code and workflow changes still run CI. | IMPLEMENTED |
| Unified mixed execution and safe resume | Service-level planner/preview/approval/executor and deterministic continuation are not connected yet. | OPEN |
| Physical device/browser acceptance and production signing | Hosted CI does not cover these requirements; artifacts are unsigned. | BLOCKED |


## CI path-filter behavior — 2026-12-01

The workflows include `paths-ignore` for documentation and Markdown. GitHub evaluates this against the full PR diff: a documentation-only commit added to an existing code-bearing PR still triggers CI. A PR/push whose entire changed-file set is documentation/Markdown is the case expected to be skipped. Do not interpret the filter as commit-level suppression inside a code-bearing PR.


## Latest integrated mixed workflow — 2026-12-01 — head 1640262

| Acceptance check | Evidence | Status |
|---|---|---|
| Bounded mixed graph | Strict allowlists and typed dependency validation. | VERIFIED |
| Preview before mutation | Integration test confirms explicit approval is required. | VERIFIED |
| Stepwise execution | Per-step checkpoints and permission/privacy/cancellation rechecks. | VERIFIED |
| Encrypted recovery | Redacted plaintext ledger; encrypted plan and operation-specific output evidence. | VERIFIED |
| Uncertain writes | Pending/unknown writes block automatic replay; owner reconciliation required. | VERIFIED |
| Safe resume | Revalidates source/evidence, previews remaining work, obtains fresh approval and skips completed writes. | VERIFIED |
| Windows CI | 1,086 passed, 2 skipped; package and installer checks passed. | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665712021) |
| Windows Setup | Unsigned artifact 15495999580. | VERIFIED — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665712021/artifacts/15495999580) |
| Android CI | Unit tests, lint, Debug and unsigned Release passed. | VERIFIED — [run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981) |
| Android APKs | Debug 15496234810; unsigned Release 15497360509. | VERIFIED — [artifacts](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981) |
| Semantic memory / embeddings | Design and evaluation outstanding. | OPEN |
| Whole-database encryption | Not implemented; encrypted records do not encrypt all SQLite tables. | OPEN |
| Physical Windows/Android/browser/network acceptance | Owner hardware and test network required. | BLOCKED |
| Production signing / independent security review | Authorized credentials and independent reviewer required. | BLOCKED |

## Local consolidated batch — 2026-12-01 — not uploaded

| Acceptance item | Result | Boundary |
| --- | --- | --- |
| Full Python regression suite, Linux | 1,115 passed, 12 skipped, zero failed, five isolated shards | Automated software checks; not Windows or Android native build |
| Source startup, compile, JavaScript syntax | Passed | No physical installer or browser acceptance |
| Chat messages, titles/categories, log details | Verified locally | Authenticated field encryption, key gating, search, transactional legacy migration, rollback on malformed row, portable encrypted backup round-trip |
| Local semantic memory | API contract and consent tests passed | Mock loopback provider; no real model relevance or latency claim |
| Named read-only procedures | Verified locally | Fresh save/run approval, exact revision/run binding, ordered evidence, stale approval and privacy rejection |
| Every-launch password policy | Verified locally | Rejects cached unlock outside windows-session mode; historical copies and OS access not covered |
| Whole-database encryption | OPEN | Other tables, indexes and metadata remain; no verified native encryption engine |
| Physical Windows/Android/browser/network/voice | BLOCKED | Real devices and test environment required |
| Production signing and independent security review | BLOCKED | Authorized credentials and independent reviewer required |

Remote base `622f8b6` Windows run 46736554941 and Android run 46736554802 succeeded; those results do not validate this new local batch. The new batch is not a production release.

## Local continuation — 2026-12-02 (not uploaded)

| Check | Evidence | Status |
| --- | --- | --- |
| Scheduled rule confidentiality | Four new regressions cover field encryption, key-gated due-rule retrieval, tampering, failed migration rollback and portable backup restoration. | VERIFIED in focused Linux tests |
| Legacy scheduling behavior | Existing smart-agent, Facebook batch/planning and chat encryption tests passed after preserving nullable legacy read behavior. | VERIFIED in focused Linux tests |
| Semantic evaluation harness | Two new tests verify top-one/abstention and provider-error classification; actual 12-case run returned provider errors because no model is configured. | HARNESS VERIFIED; MODEL QUALITY OPEN |
| Whole-page encryption, physical devices, independent review, signing | No SQLCipher engine, target devices, signing keys or independent reviewer in this environment. | OPEN / BLOCKED |

Full local regression suite (2026-12-02): **1,121 passed, 12 skipped, 0 failed**, five isolated Linux shards, all exit codes 0. This supersedes the previous local count and is not Windows/Android CI or device acceptance.


## Local encrypted-storage and reusable-procedure checkpoint — 2026-12-02 — not yet pushed

| Area | Verified locally | Remaining acceptance |
| --- | --- | --- |
| Primary profile SQLite | Entire `assistant.sqlite3` file is AES-GCM encrypted at rest; SQLite runs in memory; wrong-key/tamper fail closed; outer transactions publish atomic ciphertext; process lock and symlink checks pass. | Windows filesystem/lock/migration acceptance; independent cryptographic review; OS pagefile/crash-dump threat assessment. |
| Auxiliary SQLite | Android desktop-text receipts and relay replay databases use token/channel-derived keys and distinct AAD; legacy plaintext migration and restart/replay tests pass. | Pairing rotation/retention policy, physical Android/relay acceptance. |
| Backup/restore | Protected database snapshots are decrypted only in memory during backup; restore preflights archive/SQLite integrity and re-encrypts protected profiles; an active store is updated in place. | Multi-file restore is not one atomic transaction; cross-version/rollback acceptance on Windows. |
| Reusable procedures | Owner-reviewed sequential and dependency-graph read procedures cover windows, apps, active UI, tabs and file metadata; each run needs fresh approval and exact evidence. | Parameterized, write-capable and nested hierarchical procedures remain disabled. |
| Test evidence | 1,151 collected tests executed in 10 isolated shards: 1,139 passed, 12 skipped, 0 failed. Five focused groups also passed (392 tests). `compileall`, launcher self-test and JS syntax checks passed. | Fresh hosted Windows/Android CI and target-device acceptance are still required. |
| Release | No local changes pushed, merged or released in this checkpoint. | Fresh hosted CI, physical devices, authorized signing and independent security review. |

## Encrypted-store concurrency follow-up — 2026-12-02 — local, not uploaded

| Check | Result | Boundary |
| --- | --- | --- |
| Encrypted SQLite concurrency | 9 tests passed, including registry/store lock-order, failed context entry and restore/close race. | Linux-only regression; Windows process-lock behavior still needs hosted/native acceptance. |
| Encrypted chat and backup | 30 tests passed in combined focused run. | Does not validate multi-file restore atomicity or historical external copies. |
| Relay/mobile | 45 tests passed after the shared-store reference changes. | Physical Android, pairing and cross-network acceptance remain open. |
| Remote service | 146 tests passed. | Model quality and real desktop/device acceptance remain open. |
| Semantic embedding quality | Actual evaluator: 0/12, all cases `provider_error` because no trusted local embedding server/model is configured. | API contract tests pass; semantic model quality is NOT accepted. |
| Full suite after latest follow-up | Not rerun; the earlier 1,139 passed / 12 skipped checkpoint predates these 3 concurrency regressions. | Do not carry forward the earlier total as the latest full-suite result. |

## Mobile shutdown lifecycle follow-up — 2026-12-02 — local, not uploaded

| Check | Result | Boundary |
| --- | --- | --- |
| Encrypted SQLite + chat + backup + relay + mobile server | 76 passed in one combined `--import-mode=importlib` process. | Linux-only; no physical Android/Windows test. |
| Delayed worker shutdown | Regression now waits for the in-flight primary worker to exit and verifies its encrypted receipt store is released before restart. | Does not prove device-level reconnect timing or force-stop behavior. |

## Complete local regression — 2026-12-02 — consolidated candidate, not uploaded

| Check | Evidence | Status |
| --- | --- | --- |
| Full Python test suite, CI import mode | 1,143 passed, 12 skipped, 0 failed; 1,155 collected; one-process run, exit 0, 318.40 s. | VERIFIED — Linux source tests only |
| Encrypted-store concurrency | Lock-order, failed context entry, restore/close race and lock symlink tests included in full run. | VERIFIED — Linux |
| Mobile delayed-worker cleanup | Graceful shutdown/restart test included in full run and verifies receipt-store release after worker exit. | VERIFIED — Linux |
| Python compile / launcher self-test / JS syntax | `compileall`, `launcher.py --self-test`, and all browser-extension JavaScript `node --check` passed. | VERIFIED — Linux |
| Patch reproducibility | Final 44-file patch applies cleanly to reconstructed base `622f8b6` and reproduces the consolidated tree. | VERIFIED — local |
| Hosted Windows/Android CI | No run exists for this local candidate. | OPEN |
| Semantic embedding relevance | Real evaluator 0/12 provider errors without a configured local model. | OPEN / BLOCKED |
| Physical device/browser/network/audio acceptance, signing, independent review | Requires target hardware, signing credentials and independent reviewer. | BLOCKED |


## Current hosted acceptance — 2026-12-02 — head `3bdc4905577a1341dc86700ca5567a9517b4783d`

| Check | Evidence | Status |
| --- | --- | --- |
| Windows source tests and startup | The Windows CI test step, launcher self-test and browser-extension syntax check completed successfully. | VERIFIED — [run 46850477565](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477565) |
| Windows installer | PyInstaller build, packaged EXE self-test, Inno Setup compilation, SHA-256 generation and artifact upload passed. | VERIFIED — unsigned Setup artifact [15588232835](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477565) |
| Android | Unit tests, lint, Debug assembly and unsigned Release assembly passed. | VERIFIED — [run 46850477555](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477555) |
| Android artifacts | Debug [15588102945](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477555) and unsigned Release [15589470775](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477555) uploaded. | VERIFIED |
| PR status | Four checks (Windows, Android and both cleanup jobs) completed successfully; PR remains draft and mergeable. | VERIFIED — [PR #2](https://github.com/maenish-ai/YourAssistantAgent/pull/2) |
| Nested mixed-workflow group barriers | Dependent child-group root steps inherit all prerequisite-group terminal dependencies; nested regression tests are included in the passing Windows suite. | VERIFIED in hosted CI |
| Production signing | Windows Authenticode and Android signing steps were skipped because signing secrets are not configured. | BLOCKED — owner credentials required |
| Physical acceptance | Real Windows host, Android phone, browser, external network and microphone/audio route are not exercised by hosted CI. | BLOCKED — owner hardware/test network required |
| Semantic memory relevance | A real trusted embedding model/endpoint has not been configured; previous 12-case evaluation produced provider errors. | OPEN / BLOCKED |
| Independent security review | No independent cryptographic/security reviewer has completed the review. | BLOCKED |

**Interpretation:** hosted CI for this exact head is 100% green. Overall product acceptance is not 100%; the blocked external gates above remain explicit and must not be marked complete based on CI alone.


## Provider-boundary hardening — exact-head hosted CI — 2026-12-02 — `a3a88c0`

| Check | Evidence | Status |
| --- | --- | --- |
| Android CI | Run [46910857385](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46910857385) completed successfully: unit tests, lint, Debug and unsigned Release builds, and artifact upload. | VERIFIED |
| Android artifacts | Debug [15622251208](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46910857385) and unsigned Release [15622571004](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46910857385) uploaded. | VERIFIED |
| Windows CI | Run [46910857321](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46910857321): **1,176 passed, 2 skipped, 3 failed** on parent `a3a88c0`. All three failures were test doubles missing the required `finish_reason=tool_calls`. Fixtures were corrected and pushed in `46f7136` / `48ec9c2`; exact-correction-head CI is not yet recorded. | FAILED on tested parent; correction committed, re-test pending |
| Windows packaging | Installer, packaged EXE self-test and SHA-256 steps were skipped because the test step failed first. | NOT RUN |
| Render | Render check suite remained queued at the latest check. | PENDING |
| Production signing / physical acceptance / independent security review | Credentials, target devices and independent reviewer remain external prerequisites. | BLOCKED |

The runtime's strict completion gate is retained. The three mocks now match the provider protocol; the safety check was not weakened. The connected GitHub controls have not produced a new hosted run for the corrected head, so exact-head CI is still pending.

## Cooperative cancellation for long-running file writes — 2026-12-02

- File staging copies check the active cancellation callback between bounded read blocks and immediately before atomic publication. A pre-publication stop removes the temporary file and leaves the destination absent.
- Mixed-workflow copy and move actions pass the same cancellation callback into the file layer. A move stopped after publishing its destination but before deleting the source is reported as an ambiguous partial move; both paths are preserved for owner reconciliation.
- File and extracted-tree evidence hashing also checks cancellation. If a destination has already been published but its evidence cannot be completed, the run remains unresolved (`unknown`) rather than being marked as safely rejected or replayable.
- Regression cases were added for pre-publication copy cancellation, post-publication move cancellation and cancellation during evidence hashing. Exact-head hosted CI and native Windows filesystem behavior remain pending.

## Legacy file-action cancellation — 2026-12-02 — implementation, CI pending

The older file-action graph executor now also passes cancellation into staged copy/move and evidence hashing. It records a safe pre-publication stop as rejected/stopped, preserves ambiguous post-publication moves for reconciliation, and keeps the write unresolved if output hashing is interrupted. Regression tests cover both the legacy executor and the mixed executor. Hosted CI has not yet run on this exact head.

## Semantic-memory consent filtering — 2026-12-02 — implementation, CI pending

Only canonical enabled values (integer `1` or boolean `true`) are passed to the local embedding endpoint. Malformed or noncanonical consent values fail closed before any request. Regression cases cover string, float, null, collection and unexpected numeric flags, plus the canonical boolean-enabled case. Current-head hosted CI remains pending.

## Shared memory consent boundary — 2026-12-02 — implementation, CI pending

Both lexical and embedding-based retrieval now share one strict consent validator. Only canonical integer `1` or boolean `true` flags are accepted; malformed truthy values cannot cause a disabled note to be returned or embedded. Regressions cover both paths. Exact-head hosted CI remains pending.

## Same-chat memory context integration — 2026-12-02 — implementation, CI pending

Relevant owner notes are now included in bounded text-chat context only when sourced from the active session. Opt-in loopback semantic ranking is preferred when configured; local bilingual lexical ranking is the fallback. Regression coverage checks relevance, same-chat isolation and the memory-disabled boundary. Real embedding-model relevance and exact-head hosted CI remain pending.


## Current branch note — 2026-12-02

Same-chat owner-note context integration, strict shared consent validation and cooperative cancellation changes have been committed after the last recorded hosted CI runs. These additions have regression coverage in source, but the current head has not yet received a new hosted Windows/Android workflow result. Do not infer a current pass count from the historical green checkpoint.

## Latest exact-head CI and follow-up — 2026-12-02

- Windows run [46938669837](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46938669837), on head `2a8eaf28150a2e8fa673ba9dddf9e0dc73e166c0`: **1,198 passed, 3 skipped, 3 failed**. All three failures shared one root cause: `FileOperationCancelled` was referenced in `src/yaa_lite/remote/file_action_graph.py` but was not imported. The test step stopped the Windows packaging jobs.
- Android run [46938669649](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46938669649), on the same head: unit tests, lint, Debug and unsigned Release builds passed; Debug and unsigned Release APK artifacts were uploaded.
- Follow-up commit [`bcf37c8`](https://github.com/maenish-ai/YourAssistantAgent/commit/bcf37c8edcc1397f555e5c7cbe6eb3771ab564c7) imports `FileOperationCancelled` in the file-action graph. The exact follow-up commit does not yet have a recorded hosted CI run; do not claim the Windows fix or installer build is verified until a fresh run completes.
- The development PR remains Draft. `main` is unchanged. No production release or signing is claimed.


## Latest hosted verification — 2026-12-02 — code head `00117a4`

- Windows [run 46954762734](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762734) completed successfully. The Python test step, packaged EXE startup, Inno Setup installer, checksum and artifact upload succeeded. Setup artifact: `15645907138`, 53,433,017 bytes, SHA-256 `a3c189b1cb10bc68b6c58bd9bed43c2df8c0c5e45d2e1fb518492f8246c9f7ad`.
- Android [run 46954762762](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762762) completed successfully: unit tests, lint, Debug and unsigned Release builds passed. Debug artifact `15646206407`; unsigned Release artifact `15645527050`.
- The code head includes the Android server startup-failure cleanup/retry regression and private temporary-upload handling. The POSIX file-mode assertion is conditional and was not exercised by the Windows runner; Windows ACL behavior still requires target-device review.
- Follow-up commit `110a1aa` changes CI retention to preserve the latest successful run, latest completed non-success run, and latest active attempt for each platform. Exact-head Windows/Android CI is running; do not mark that follow-up verified until both jobs complete.
- Artifacts are unsigned. Physical Windows/Android, external relay, microphone/browser and independent security acceptance remain separate gates.


## Exact-head hosted verification — 2026-12-03 — `ec91bbd`

- Windows [run 47041999874](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999874) completed successfully on this exact head: **1,211 passed, 2 skipped in 212.30 seconds**. The separate synthetic bilingual lexical-memory probe passed **12/12** (10/10 expected top results and 2/2 correct abstentions).
- Windows startup self-test, UI/extension syntax, cloud-only runtime payload check, PyInstaller app-folder build, packaged EXE startup, Inno Setup installer, SHA-256 sidecar generation and artifact upload all passed.
- Windows Setup artifact `15689475818`: 53,431,624 bytes; uploaded archive SHA-256 `81830082c46809b49ca79db65c46f3944c9070cdca5d13c19b02d579993b697b`.
- Android [run 47041999847](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999847) completed successfully on the same head: unit tests, lint, Debug and unsigned Release builds passed.
- Android Debug artifact `15688867244`: 128,869,622 bytes; archive SHA-256 `d1d67b2a5b1e688b0da763f9870d1757a1386b183e52e2fc1e616f01f3fc50b2`.
- Android unsigned Release artifact `15689900428`: 127,341,520 bytes; archive SHA-256 `71d913d6dbab543bf01c2a138cd17d3b562a909ab997e853393f5c6d8e8b4530`.
- These are hosted build and synthetic-test results only. Artifacts are unsigned. Physical-device/network/audio acceptance, real local embedding-model relevance, Render deployment verification and independent security review remain open.


## Exact-main acceptance after PR #2 merge — 2026-12-03 — `161c54d1c5179019af2f8cd31f9a25d069ae31c4`

| Gate | Evidence | Status |
| --- | --- | --- |
| Windows automated suite | Run [47057725823](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725823): 1,218 passed, 2 skipped, 0 failed | VERIFIED — hosted CI |
| Windows startup and extension syntax | Launcher self-test and browser-extension syntax steps passed | VERIFIED — hosted CI |
| Windows package and installer | PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed | VERIFIED — unsigned artifact |
| Android automated build | Run [47057725909](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725909): unit tests, lint, Debug build passed | VERIFIED — hosted CI |
| Android API 35 startup | Emulator boot, install and MainActivity startup passed | VERIFIED — emulator smoke test |
| Dependency/static security | pip-audit no known vulnerabilities; Bandit no issues; compileall and actionlint passed | VERIFIED — hosted CI only |
| Production signing | Windows certificate unavailable; Android signed Release step skipped | BLOCKED |
| Real local embedding / Arabic semantic relevance | No accepted real-model evaluation evidence for this exact main baseline | OPEN / BLOCKED |
| Physical Windows/Android/browser/network/audio | Requires owner hardware and real external-network tests | BLOCKED |
| Live Render relay | `autoDeploy: false`; live health/control path not verified | OPEN |
| Independent security review / OS memory threat review | No independent review evidence | BLOCKED |
| Release acceptance | CI does not satisfy the external gates above | NOT ACCEPTED |

Interpretation: the exact merged main commit is green for the recorded hosted Windows, Android and static-security checks. This is not 100% product acceptance or production readiness.


## V3.0 architecture gap audit — 2026-12-03

| Capability | Current repository evidence | V3.0 status |
| --- | --- | --- |
| Groq chat runtime | `ai/runtime.py` hard-codes Groq endpoint/model; local option is a loopback OpenAI-compatible server | EXISTING — provider abstraction gap |
| Multi-provider cloud brain | No provider registry/discovery/selection found in inspected AI module tree | OPEN |
| Semantic memory | Opt-in loopback embeddings plus bounded fixed bilingual lexical fallback | PARTIAL — real model/relevance unverified |
| Hierarchical task execution | Bounded DAG (8 nodes, nested depth 2), approval and recovery | EXISTING — not a general software factory |
| Arbitrary project generation | No dedicated factory/project-generator/codegen module found in repository tree | OPEN |
| Sandboxed build execution | No dedicated build sandbox module found in repository tree | OPEN |
| Existing app packaging | PyInstaller spec packages current launcher/application | VERIFIED for existing app packaging only |
| Physical platform acceptance | Hosted Windows and Android emulator checks only | BLOCKED — real devices/network/browser/audio required |

These are scoped findings from the inspected tree/files, not a complete proof that no related helper exists elsewhere. Revalidate during the full local checkout audit.

## أول دفعة V3 المحلية

| الميزة | المتحقق | المتبقي |
| --- | --- | --- |
| فصل نقل المزوّد | اختبارات اختيار Groq أو loopback والتحقق من عدم الرجوع إلى Groq عند فشل المحلي | مزوّدات سحابية إضافية، اكتشاف النماذج، القياس الفعلي والبث عبر العقد |
| حزمة مصدر | ZIP متكرر البايتات لنفس المدخل وبصمة SHA-256، وحدود ملفات ومسارات قابلة للنقل | واجهة تسليم وفحص محتوى وأسرار، توليد المشاريع، التنفيذ المعزول وبناء التطبيقات |
| الإملاء والموافقة | معالجة الموافقة في صفحة الأحداث قبل تحويل الإملاء إلى أمر، والإبقاء على النص قابلًا للتعديل | تجربة هاتف فعلي عبر شبكة خارجية |


## Exact-head V3.0 acceptance update — 2026-12-03 — `39ae126`

| Capability | Evidence | Status / remaining boundary |
| --- | --- | --- |
| Provider transient-failure handling | Groq and loopback retry regressions cover 408/429/5xx, bounded numeric Retry-After, auth no-retry and no local-to-cloud fallback; Windows suite passed | VERIFIED in hosted CI; additional real provider/model compatibility and latency tests remain |
| Source archive credential preflight | Credential-file, Git metadata, private-key and common API-token patterns rejected; environment template and public certificate allowed | VERIFIED in hosted Windows CI; high-confidence heuristic only, not exhaustive secret scanning or malware review |
| Windows build | 1,270 passed, 2 skipped; startup, lexical probe, PyInstaller, packaged EXE, Inno Setup, SHA-256 and artifact upload | VERIFIED on exact head `39ae126`; Setup unsigned |
| Android build / emulator | Unit tests, lint, Debug and unsigned Release builds; API 35 emulator launched MainActivity | VERIFIED on exact head `39ae126`; APKs unsigned |
| Dependency/static security | pip-audit no known vulnerabilities, Bandit no issues, compileall and actionlint | VERIFIED in hosted CI only |
| Real embedding-model relevance | No trusted real multilingual model evaluation | OPEN / BLOCKED |
| Physical Windows/Android/browser/network/audio | Requires owner hardware and external network | BLOCKED |
| Live relay and independent security review | No current end-to-end or independent review evidence | OPEN / BLOCKED |
| Production signing | Authorized signing credentials are not configured | BLOCKED |
| Integrated V3.0 / production readiness | Multiple core capabilities and external acceptance gates remain open | NOT ACCEPTED |

Do not infer full software-factory completion from source ZIP packaging or secret-pattern checks. Arbitrary project generation, dependency policy, isolated execution, generated-project test/debug loops and artifact delivery remain open.


## Exact-head encrypted secret-store update — 2026-12-03 — `935d3c2`

| Capability | Evidence | Status / remaining boundary |
| --- | --- | --- |
| Encrypted named-secret storage | AES-GCM with profile master key, AAD name binding, allowlisted names, atomic write, size limits, deletion and unsafe-path rejection; Windows suite passed | VERIFIED as a reusable primitive; not yet integrated into provider runtime or Settings UI |
| Provider credential migration | Groq still uses current environment/config path; no selectable provider UI or vault-backed credential loading yet | OPEN |
| Windows / Android hosted builds | Windows 1,273 passed, 4 skipped; Android unit tests, lint, Debug/unsigned Release and API 35 startup passed | VERIFIED on exact head `935d3c2`; artifacts unsigned |
| Dependency/static security | pip-audit no known vulnerabilities, Bandit no issues, compileall and actionlint | VERIFIED in hosted CI only |

Do not treat the encrypted secret-store primitive as proof that all app credentials are now encrypted. Provider settings integration, migration of existing secrets, OS-level hardening, independent security review and production signing remain open.


## Latest exact-head acceptance update — 2026-12-03 — `bf71809`

| Gate | Latest evidence | Status |
| --- | --- | --- |
| Provider registry and encrypted credentials | Groq/local/OpenAI-compatible/Anthropic selection; named-secret vault; key refresh; URL validation; mocked regression suite | PARTIAL / HOSTED TESTS PASSED |
| Native Anthropic tool loop | Messages API adapter; tool_use/tool_result translation and startup probe mocked tests | IMPLEMENTED / LIVE API NOT VERIFIED |
| Native Gemini tool loop | Provider-native thoughtSignature persistence/replay not implemented | DEFERRED |
| Windows build | [Workflow 47087074552](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074552): 1,290 passed, 3 skipped; EXE startup, installer, SHA and upload passed | VERIFIED on exact head `bf71809`; unsigned |
| Android build / emulator | [Workflow 47087074561](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074561): tests, lint, Debug/unsigned Release and API 35 MainActivity startup passed | VERIFIED on exact head `bf71809`; unsigned |
| Dependency/static security | pip-audit no known vulnerabilities, Bandit no issues, compileall and actionlint passed | VERIFIED in hosted CI only |
| Real embedding-model relevance | Only synthetic bilingual lexical probe (12/12); no trusted real model evaluation | OPEN / BLOCKED |
| Software factory generation and isolated builds | Current source archive is inert packaging/preflight, not project generation or sandbox execution | OPEN |
| Physical Windows/Android/browser/network/audio | Requires owner hardware and external test network | BLOCKED |
| Live provider interoperability / independent review | No live API validation or independent security review | OPEN / BLOCKED |
| Production signing | Authorized signing credentials are not configured | BLOCKED |
| Integrated V3.0 / production readiness | Core capabilities and external acceptance gates remain open | NOT ACCEPTED |

Do not infer 100% completion from hosted CI, mocked provider tests, or successful unsigned package generation.


## Autonomous Software Factory — explicit acceptance status

| Capability | Required evidence | Current status |
| --- | --- | --- |
| Inert source archive | Deterministic ZIP, explicit file map, bounded entries/bytes, portable paths, common credential-file and high-confidence token preflight | PARTIAL / HOSTED-TESTED; not a project generator or exhaustive secret scanner |
| Requirements and project manifest | Closed, versioned schema; unknown fields/types rejected; approved template/target/profile IDs only | OPEN |
| Project generation | Reviewed pinned templates; deterministic staging tree; traversal/symlink/collision tests | OPEN |
| Dependency resolution | Exact versions and hashes, trusted cache/registries, SBOM, vulnerability/license policy | OPEN |
| Host-isolated build/test worker | Separate validated OS boundary; no host credentials/filesystem; network denied by default; resource quotas | OPEN / BLOCKING |
| Build orchestration | Owner approval, cancellation, run ledger, fail-closed unavailable backend, uncertain-completion recovery | OPEN |
| Artifact verification and delivery | Declared outputs only, safe path/type/size validation, SHA-256 provenance, no-overwrite export and owner approval | OPEN |
| Production signing | Separate protected signing stage and authorized credentials | BLOCKED |
| Factory execution safety | Adversarial tests prove generated code cannot run on the host and worker cleanup/resource controls hold | NOT ACCEPTED |

Do not enable generated-source execution until the isolated worker passes the F3 security gate. A subprocess, working-directory restriction or Windows Job Object alone is not an accepted sandbox.


## Latest exact PR-head CI — 2026-12-03 — `3f4f02d`

| Gate | Latest evidence | Status |
| --- | --- | --- |
| Windows hosted build and test | [Run 47181377812](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377812); Windows build/test, security and cleanup jobs succeeded | VERIFIED IN HOSTED CI; unchanged executable suite: 1,290 passed, 3 skipped |
| Android hosted build and emulator | [Run 47181377766](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377766); tests, lint, Debug/unsigned Release and API 35 startup succeeded | VERIFIED IN HOSTED CI |
| Current PR source delta | `bf71809` to `3f4f02d` is documentation-only | NO EXECUTABLE SOURCE DELTA |
| Factory F0–F6 | F0 contract and F1–F6 implementation/acceptance not delivered | OPEN / NOT ACCEPTED |
| Real embedding relevance / live providers / Gemini continuation | No trusted real-model evaluation or live provider acceptance | OPEN / BLOCKED |
| Physical Windows/Android/browser/network/audio | Requires owner hardware and external test environment | BLOCKED |
| Independent security review / OS storage review / signing | Not completed; signing credentials absent | OPEN / BLOCKED |
| Integrated V3.0 / production readiness | Core implementation and external acceptance gates remain open | NOT ACCEPTED |

The latest green hosted CI is not 100% product acceptance. Do not merge the Draft PR or claim production readiness without the required source review and acceptance evidence.


## Exact PR-head verification — 2026-12-03 — `9225e3b`

| Gate | Evidence | Status |
| --- | --- | --- |
| Windows tests/build/package | [Run 47189811574](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47189811574): 1,289 passed, 4 skipped, 0 failed; app folder, packaged startup, Inno Setup and artifact upload passed | VERIFIED IN HOSTED CI |
| Windows dependency/static security | Same workflow: pip-audit, Bandit, compileall and actionlint passed | VERIFIED IN HOSTED CI |
| Synthetic bilingual lexical probe | 12/12; 10/10 positive Top-1 and 2/2 abstentions | SYNTHETIC ONLY; real embedding quality OPEN |
| Android tests/lint/build/emulator | [Run 47189811654](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47189811654): Gradle tests, lint, Debug/unsigned Release and API 35 startup passed | VERIFIED IN HOSTED CI |
| Production signing | Authenticode steps skipped; Android Release unsigned | BLOCKED |
| Factory generation and OS-isolated execution | No generator or accepted sandbox implementation | OPEN / NOT ACCEPTED |
| Live provider / real embedding quality / physical device and network acceptance | No live/physical evidence | OPEN / BLOCKED |
| Independent security review and integrated V3.0 readiness | Not completed | OPEN / NOT ACCEPTED |


## Latest CI and blocker — 2026-12-03 — `12d3a4c`

| Gate | Evidence | Status |
| --- | --- | --- |
| Windows test/build/package | [Run 47191371184](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47191371184): 1,291 passed, 2 skipped, 0 failed; app folder, startup, installer and artifact upload passed | VERIFIED IN HOSTED CI |
| Windows dependency/static security | Same run: pip-audit no known vulnerabilities; Bandit no issues; compileall/actionlint passed | VERIFIED IN HOSTED CI |
| Android tests/lint/build/emulator | [Run 47191371179](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47191371179): unit tests, lint, Debug/unsigned Release and API 35 startup passed | VERIFIED IN HOSTED CI |
| Anthropic Messages API 2026-10-21 | Adapter forwards `temperature`, a removed request parameter; mocks fail to detect HTTP 400 | BLOCKING / NOT ACCEPTED |
| Live provider interoperability | No live API evidence; mock-only tests | OPEN / BLOCKED |
| Production signing | Authenticode skipped; Android Release unsigned | BLOCKED |
| Factory generation and OS-isolated execution | No generator or accepted sandbox implementation | OPEN / NOT ACCEPTED |
| Real embedding relevance, physical devices, network/audio, independent security review, OS credential storage | Not externally validated | OPEN / BLOCKED |
| Integrated V3.0 readiness | Above blocker and acceptance gates remain open | NOT ACCEPTED |

Do not merge PR #5 until the Anthropic request body is compatible with the pinned API version and exact-head CI is green after the fix.


## Anthropic API version 2026-10-21 compatibility fix — 2026-12-04

| Gate | Evidence | Status |
| --- | --- | --- |
| Exact-source recovery | Supplied ZIP Git tree `6999cb427ec11499cff6b2c01489a5a6eb3979d1` equals source commit `115f4f11327653a069a0dd560e64ada521a1e579` tree | VERIFIED |
| Anthropic removed sampling fields | Adapter no longer forwards `temperature`; strict body construction excludes `temperature`, `top_p`, `top_k` | IMPLEMENTED LOCALLY |
| Regression coverage | Direct adapter test supplies all three removed fields and asserts absence; native tool-loop asserts both turns omit them | VERIFIED LOCALLY |
| Provider/settings regression group | 27 passed | VERIFIED LOCALLY |
| Startup and lexical probes | Startup self-test passed; synthetic lexical probe 12/12 | VERIFIED LOCALLY |
| Full local suite | Execution exceeded the container's 300-second limit; no final result | INCOMPLETE / NOT CLAIMED |
| Corrected exact-head hosted Windows/security and Android CI | Must run after publishing the corrected commit | PENDING |
| Live Anthropic interoperability | No authorized live API request performed | OPEN / BLOCKED |
| Remaining V3.0 gates | Real embedding relevance, Gemini continuation, project generation, OS-isolated backend, physical-device/external service tests, independent security review, OS storage review and production signing | OPEN / BLOCKED |

Do not merge or claim production readiness until the corrected exact-head CI is green and the remaining external gates are explicitly accepted.

## Software Factory F0–F2 — local implementation status — 2026-12-04

| Gate | Evidence | Status |
| --- | --- | --- |
| F0 contract | Closed manifest, fixed profiles/policies, bounds, portable path checks, state model and unavailable default backend | IMPLEMENTED LOCALLY; CI pending |
| F1 generation | Pinned python_cli Windows template; deterministic in-memory source ZIP; exact source/template hashes | IMPLEMENTED LOCALLY; CI pending |
| F2 dependencies | Manifest-bound lock, in-memory SHA-256 cache verification and SPDX 2.3 baseline | IMPLEMENTED LOCALLY; unknown metadata blocks dependencies |
| F2.1 trusted catalog | No signed production catalog publisher or authoritative source integration in this candidate | OPEN |
| F3 sandbox | No independently reviewed OS-isolated build/test worker | OPEN / BLOCKING before execution |
| F4 orchestration | Approval, cancellation, limits, run ledger and uncertain-state recovery | OPEN |
| F5 artifact delivery | Verified EXE/APK provenance and safe delivery | OPEN |
| F6 platform UX | Factory review/approval/progress UI and physical-device acceptance | OPEN |

The focused local factory/provider/settings suite passed 124 tests. Exact-head Windows/security and Android CI are pending; the factory is not production-ready or 100% accepted.


## Development-branch baseline and F2.1 staging — 2026-12-04

| Gate | Exact evidence | Status |
| --- | --- | --- |
| PR #6 head Windows tests/build | [Run 47283035432](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47283035432), source `eb51cd3ec5a7b571431426cca354fbaa565d8f4b`: **1,346 passed, 3 skipped, 0 failed**; packaged EXE, installer and artifact upload passed | VERIFIED IN HOSTED CI |
| PR #6 head security | Same Windows/security workflow: pip-audit found no known vulnerabilities; Bandit reported no issues at configured high-severity/high-confidence threshold; compileall and actionlint passed | VERIFIED IN HOSTED CI |
| PR #6 head Android | [Run 47283035411](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47283035411): Gradle tests, lint, Debug and unsigned Release builds, and API 35 emulator MainActivity startup passed | VERIFIED IN HOSTED CI |
| F2.1 signed catalog verifier | Ed25519 verifier, strict catalog parsing, PyPI-only source policy, sequence/expiry/advisory freshness checks, exact lock hash matching, explicit SPDX license allowlist enforcement and fail-closed gate/SBOM integration staged on `codex/f2.1-trusted-catalog-staging` | IMPLEMENTED; VERIFIED ON 01468df, STRICT SPDX PARSER UPDATE PENDING CI |
| F2.1 standalone verifier tests | 20 focused tests passed locally on Python 3.13.5; integrated suite passed on development head 01468df; compileall passed | VERIFIED LOCALLY; PINNED-ENV CI PENDING |
| Authoritative catalog publisher/feed | No live PyPI/license/advisory ingestion or publisher signing service exists yet | OPEN / NOT ACCEPTED |
| Production trust-root lifecycle | Persistent anti-rollback storage, protected key custody, audited rotation and emergency revocation distribution remain external responsibilities | OPEN / BLOCKING |
| F3 sandbox | No independently reviewed OS-isolated build/test worker | OPEN / BLOCKING BEFORE EXECUTION |
| F4–F6 | Orchestration, verified artifact delivery and physical-platform UX remain incomplete | OPEN |

The exact-head green baseline above belongs to `eb51cd3`, not the newer F2.1 staging candidate. Do not transfer those test results to the staging branch. Keep PR #6 Draft and keep `main` unchanged until the owner explicitly authorizes a release after the remaining acceptance gates.


### F2.1 pre-policy hosted candidate evidence

The earlier staging head `c4da6e5eb27da41a2051cb0eb688c414a6ddbd1e` passed Windows **1,368 passed / 3 skipped / 0 failed**, security checks, and Android Debug/API 35 emulator smoke. Artifact evidence is in `TEST_EVIDENCE.md`. That SHA predates the explicit SPDX LicensePolicy requirement. The current staging head is a different candidate and remains **CI PENDING**; do not reuse the earlier green status as acceptance for it.


### F2.1 development-branch acceptance boundary

The Ed25519 verifier, explicit SPDX LicensePolicy gate, exact lock digest matching and SPDX metadata integration are implemented and passed exact-head hosted CI on `01468df`. This accepts the verifier/policy core only. The authoritative publisher, live source reconciliation, production trust-root custody, durable anti-rollback persistence, audited rotation/revocation and F3 OS isolation remain OPEN and BLOCKING for package execution.


### Strict SPDX identifier validation follow-up

The catalog parser now uses the pinned SPDX-aware `license-expression` library, validates identifiers against SPDX License List 3.26 and canonicalizes aliases. Custom LicenseRef/DocumentRef is deliberately rejected in schema v1. This is a code/dependency change after `01468df`; the earlier CI result is not evidence for this new head. Exact-head Windows/security and Android CI must pass before this follow-up is accepted.

### إعداد النموذج المحلي من ويندوز

الإعدادات المحفوظة للأمر `/local` مطبقة ومختبرة على `39f0789`. نجح بناء ويندوز وأندرويد لهذا التعديل. يبقى الاقتران على أجهزة فعلية واختبار الكتابة والصوت عبر شبكة خارجية مفتوحًا. راجع `TEST_EVIDENCE.md` لنتائج البناء.

### تبديل مزوّد الذكاء أثناء تجهيز الطلب

يرتبط تجهيز الطلب بالمزوّد المحدد عند بدايته. إذا اكتُشف تغييره عند فحص الجاهزية قبل الإرسال، يطلب التطبيق إعادة الإرسال. اختُبر المساران العادي والمتدفّق بتغيير الإعداد فعليًا مع اعتراض طلبات HTTP. الطلبات التي بدأت بالفعل قد تكمل لدى مزوّدها الأصلي.

### طلبات حساب بصياغة عربية وأردنية

عبارات الحساب الرقمية المباشرة مدعومة محليًا من مدخل محادثة الهاتف، ونجحت اختبارات التكامل دون استدعاء نموذج. فهم الطلبات المركبة وتحويل الصوت إلى نص يحتاجان فحوصًا مستقلة.

### إدخال مسودة ChatGPT من الهاتف

تدعم إضافة المتصفح 2.0.5 نوعين من خانة ChatGPT، وتتحقق من التركيز والمهلة قبل إجراء الكتابة. نجحت اختبارات المحاكاة وخدمة الهاتف. يبقى القبول على المتصفح الحي والأجهزة الفعلية مفتوحًا، وكذلك التحقق من الصوت المباشر.

### نتيجة بث ميكروفون Android إلى ويندوز

يحصل المستخدم على تأكيد تشغيل المقطع المباشر عند تطابق عدد البايتات في إيصال ويندوز، وتظهر رسالة بحسب خطأ الاتصال أو إعداد الصوت. اختبار وصول الصوت إلى تطبيق بعينه، مثل ChatGPT، ما زال يتطلب قبولًا على أجهزة فعلية.

### التحقق من مخرج الصوت قبل تسجيل الميكروفون

في الاتصال المباشر عبر HTTPS، يفحص الهاتف قدرة ويندوز على فتح مخرج WASAPI المحدد قبل بدء التسجيل. النسخ الأقدم من ويندوز تظل تدعم المسار المباشر الأصلي. قبول سماع الصوت داخل ChatGPT أو عبر شبكة خارجية يتطلب تجربة فعلية.

### جاهزية معاينة الصوت عبر الوسيط

تُفحص جاهزية مخرج الصوت قبل فتح مايك أندرويد عندما يدعم ويندوز الفحص. الإصدارات الأقدم تظل تستخدم مسار المعاينة الأصلي. المعاينة عبر الوسيط مقطع محدود، ويبقى التحقق من وصوله إلى مدخل تطبيق فعلي من شبكة ثانية مفتوحًا.

### ضبط مخرج صوت الهاتف في ويندوز

من «التحكم بالكمبيوتر من الهاتف»، يُحفظ اسم مخرج الكابل الصوتي ويُفعّل إذن المعاينة عبر الوسيط إذا اختاره المستخدم. عند ترك الاسم فارغًا تبقى إعدادات البيئة السابقة قابلة للاستخدام. اختبار الإعداد في واجهة جهاز فعلي وسماع المقطع في التطبيق المستهدف ما زالا مفتوحين.

### اختيار وفحص الكابل من شاشة واحدة

يمكن عرض مخارج WASAPI الفريدة واختيار الكابل وفحص فتحه ثم حفظه من شاشة «ميكروفون الهاتف». نجح اختبار الواجهة بشاشة افتراضية وجهاز صوت محاكى. توصيل الكابل إلى المتصفح والقبول عبر شبكة خارجية باقيان مفتوحين.

### فحص مدخل ومخرج الكابل من الإعدادات

فحص «وصول الصوت عبر الكابل» يولّد إشارتين ويبحث عنهما عبر المدخل المختار بتردد أخذ عينات 48 كيلوهرتز. لا يحفظ عينات الصوت. الاختبار الآلي يغطي الواجهة والكشف بمحاكاة، وتجربة الكابل والمتصفح والهاتف على أجهزة فعلية ما زالت مطلوبة.

### توجيه أسئلة الرأي إلى النموذج المحلي

إعداد اختياري يوجّه أسئلة الرأي والنصيحة من الهاتف إلى النموذج المحلي دون أمر خاص. يغطي المسار الأسئلة التي يتعرّف عليها التطبيق كطلب نقاش ويحتاج ضبط نموذج محلي فعّال. تقييم تكلفة وجودة عدة نماذج واختيار الأفضل للمهام العامة ما زالا مفتوحين.

### فحص مسار النموذج المحلي

الأمر `/local_check` من الهاتف يختبر استجابة النموذج المحلي قبل الاعتماد عليه لأسئلة الرأي. تغطي الاختبارات رسالة الفحص الثابتة، ورفض النص الإضافي، والحفاظ على المعاينة المعلقة. تقييم جودة الإجابات ما زال منفصلًا.

### احترام مهلة النموذج المحلي

يحترم المسار المحلي مهلة `Retry-After` عند انشغال الخادم. تبقى المحادثة على مسارها المحلي ويظهر تنبيه بالانتظار، بينما يعمل المزوّد المعتاد باستقلال. لا تشمل النتيجة تقييم جودة النموذج المحلي على جهاز فعلي.

### التلخيص والترجمة المحليان من الهاتف

يدعم النموذج المحلي النص الذي يرسله المستخدم عبر `/local_summary` و`/local_translate ar:` أو `/local_translate en:`. تختبر المحاكاة فصل تعليمات المهمة عن النص، وتجاوز أدوات الكمبيوتر والمزوّد السحابي وعدم حفظ النتيجة. تعتمد جودة الترجمة والتلخيص على النموذج المختار.

### التلخيص والترجمة بصياغة محادثة

عند تفعيل التوجيه المحلي في الإعدادات، يعالج الهاتف صيغًا مثل «لخّصلي هالنص: …» و«ترجملي للإنجليزي: …» عبر النموذج المحلي. يتطلب المسار نصًا محددًا بعد النقطتين، وتبقى الطلبات العامة وأوامر الملفات في مساراتها المعتادة.

### عرض مسار المحادثة من الهاتف

الأمر `/route` يعرض آخر مسار مسجّل في المحادثة الحالية وحالة التوجيه المحلي. يميّز بين الحاسبة، والنموذج المحلي، وفحصه، والمحادثة المعتادة. لا يقيس استخدام الرموز أو الكلفة ولا يحفظ محتوى الطلب.

### الحساب التجاري وإعادة صياغة النص محليًا

تحسب الحاسبة النسبة من قيمة رقمية مباشرة، مثل «احسب ١٥٪ من ٢٠٠». يتيح `/local_rewrite` إعادة الصياغة، ويقبل «عيد صياغة هالنص:» عند تفعيل التوجيه المحلي. عملية الحساب لا تحتاج نموذجًا، أما جودة إعادة الصياغة فتعتمد على النموذج المحلي الذي يختاره المستخدم.

### مراجعة المهام واسترجاع سجل النتائج

يعرض `/task_queue` المهام غير المكتملة في المحادثة الحالية، ويقدّم الحالات ذات إجراء غير محسوم، ويربط سجل المتابعة بمصدره. تتيح قائمة «مراجعة المهام» على أندرويد فتح القائمة أو عرض آخر مهمة عند توفر دعم ويندوز. يصفي `/episodes completed` و`/episodes review` الذاكرة العرضية حسب النتيجة مع استمرار شروط التعلم والخصوصية. القوائم للقراءة، وتظل متابعة كل خطة خاضعة لمعاينتها وموافقتها.

### مراجعة المهام أثناء انشغال طابور التنفيذ

أندرويد يطلب لقطة من قائمة المهام عبر اتصال مقترن، ويعرضها في نافذة مستقلة. القراءة تستخدم المحادثة الحالية وتعمل خارج طابور الأوامر. تحتفظ النسخ الأقدم بمسار المراجعة من المحادثة. أي استئناف أو تسوية لنتيجة غير مؤكدة يتطلب الإجراء المقصود ومراجعته.

### فتح تفاصيل المهمة من شاشة المراجعة

يمكن اختيار سجل من نافذة «المهام التي تحتاج مراجعة» لعرض حالته وآخر ثماني خطوات مسجّلة. عند وجود متابعة يمكن فتح سجلها من النافذة نفسها. يرفض الخادم أرقام المهام التابعة لمحادثات أخرى؛ الطلب يقرأ السجل دون تحميل معاملات الخطوات أو إعادة تنفيذها.

### لقطة استرجاع المهام الطويلة

تعرض تفاصيل المهمة أول إجراء غير محسوم حتى لو سبق آخر ثماني خطوات، وعدد الخطوات التي رجعت منها الأداة بنتيجة، ورقم المهمة الأصلية عند فتح متابعة. تُقرأ الحقول في لقطة واحدة من قاعدة البيانات، من دون تحميل بيانات الإدخال أو إخراج الأدوات. القبول على هاتف فعلي ما زال مفتوحًا.

### قراءة الخطوات الأقدم في سجل المهمة

يمكن التنقل إلى الصفحات الأقدم من نافذة تفاصيل المهمة. تقرأ كل صفحة ثماني خطوات كحد أقصى حسب ترتيب السجل، مع إبقاء عدّاد المهمة وأقدم إجراء غير محسوم ظاهرين. نطاق القراءة هو المحادثة الحالية.

### طلب معاينة الاستئناف من تفاصيل المهمة

يظهر زر طلب المعاينة لمرشحي الاستئناف من أنواع الحصر والقراءة المترابطة وخطط الملفات والخطط المختلطة. يُخفى عن السجلات النشطة، ذات متابعة، أو ذات نتيجة كتابة غير محسومة. طلب المعاينة يمر عبر التحقق المعتاد في ويندوز، وبعدها تحتاج أي متابعة موافقة المستخدم.


## 2026-12-06 — F2.1 strict SPDX acceptance evidence reconciliation

The older entries above that mark the pinned strict SPDX parser update as awaiting CI are superseded for the current code-bearing source. Exact PR-head hosted CI on documentation-only head `ee8eb7e65d5cccebe06d6a2896c873aae528df40` exercised the unchanged code-bearing source `95e1080d1387f3a1f2307649b1a73788d6ffaff5`: Windows/security run `47619391505` passed with 1,437 tests passed, 2 skipped and 0 failed; Android run `47619391466` passed Gradle tests, lint, Debug/unsigned Release builds and API 35 emulator startup. This verifies the strict SPDX parser/policy code in hosted CI; it does not accept the production catalog lifecycle.

F2.1 remains **OPEN / BLOCKING FOR PACKAGE EXECUTION**: artifact-level PyPI distribution records, live source ingestion/reconciliation, publisher signing, protected production trust-root custody, durable sequence-plus-payload-digest state, audited rotation and emergency revocation remain unimplemented/unaccepted. The artifact-specific metadata and fail-closed publisher requirements are in `docs/FACTORY_TRUSTED_CATALOG.md`. F3 OS isolation remains a separate mandatory gate. The later documentation-only branch head must still pass its own exact-head CI before being described as green.


## 2026-12-06 — exact-head acceptance evidence for `4c0bc9fe`

- PR #8 remains open/Draft and mergeable against `main`, but has no submitted reviews or review threads. The owner physical-device acceptance for the recovery UI remains open; do not merge.
- Exact-head Windows/security workflow `47624651731` passed on `4c0bc9fe2d9b1a27b1ecf418785e74c675d7fece`: 1,435 passed, 4 skipped, 0 failed; security/static checks and Windows packaging passed.
- Exact-head Android workflow `47624651743` passed Gradle unit tests, lint, Debug/Release builds and API 35 emulator startup. Artifacts and digests are in `docs/TEST_EVIDENCE.md`.
- The head is documentation-only relative to code-bearing source `95e1080d1387f3a1f2307649b1a73788d6ffaff5`; no local or physical-device test is claimed.
- F2.1 strict SPDX verifier/policy core is hosted-CI verified. Production publisher, artifact-specific metadata, durable anti-rollback/equivocation state, protected key custody, rotation/revocation and independent review remain OPEN/BLOCKING. F3 OS isolation remains mandatory before dependency installation or generated-code execution.


## 2026-12-06 — F2.1 anti-rollback storage threat review

F2.1 remains **OPEN / BLOCKING FOR PACKAGE ACQUISITION AND EXECUTION**. The current profile named-secret store is encrypted/atomically replaced but bounded to 8 KiB and lacks compare-and-swap; the encrypted SQLite store is transactional but its data and config are included in restorable profile backups. Therefore neither is an independent monotonic anti-rollback anchor. Require a local encrypted sequence+payload-digest ledger plus an independent monotonic anchor outside app backups, with fail-closed behavior and tests for backup/database rollback, concurrency, restart, stale/missing/corrupt anchor and same-sequence equivocation. See `docs/FACTORY_TRUSTED_CATALOG.md`.

Exact-head hosted CI on `36502651588c7458168c746a43b50824b928d93e` passed: Windows/security workflow `47628369982` (1,436 passed, 3 skipped, 0 failed) and Android workflow `47628369981` (Gradle tests/lint/Debug/Release and API 35 emulator startup). This does not close physical-device, production-signing, live-provider or independent security acceptance. F3 OS isolation remains mandatory before any package installation or generated-code execution.

## 2026-12-06 — F2.1 artifact-specific catalog v2 (local tests passed; hosted CI pending)

- Implemented a schema-v2 artifact-specific verifier that binds PyPI release JSON, each artifact's SHA-256 and Core Metadata sidecar, OSV query request/response provenance, OSV alias detail, SPDX expression and exact dependency-lock artifact selection.
- v2 is integrated into the existing release-gate/SBOM APIs while v1 compatibility remains. Local tests: **201 factory tests** and **136 ZIP/file/backup regression tests** passed; compileall, launcher self-test, browser-extension syntax and diff checks passed.
- Status remains **PARTIAL / NOT PRODUCTION ACCEPTED**. Hosted exact-head Windows/security and Android CI are pending; production publisher, protected signing-key custody, trust-bundle rotation/revocation, independent monotonic anti-rollback/equivocation anchor and F3 OS isolation/review remain open. Package acquisition and execution remain disabled.

## 2026-12-06 — F2.1 catalog v2 hosted verification update

- Artifact-specific schema-v2 verifier and release-gate/SBOM integration: **implemented; local focused tests passed** (201 factory + 136 ZIP/file/backup).
- Exact-head Windows/security CI: **PASS** (1511 passed, 3 skipped; `pip-audit`, Bandit, `actionlint`, packaged startup self-test passed).
- Exact-head Android CI: **PASS** (Gradle build and API 35 emulator startup smoke test passed; physical-device validation remains open).
- Production acceptance remains **PARTIAL / BLOCKED** pending signed trust-bundle lifecycle, protected key custody, independent monotonic anti-rollback/equivocation anchor, anchor-accepted release-gate receipt, F3 OS isolation and independent security review. Dependency acquisition and execution remain disabled.


## 2026-12-06 — F2.1 anchor-acceptance gate update

- Verified in code/tests: encrypted local sequence/digest ledger; injected atomic-CAS anchor interface; idempotency, rollback/equivocation rejection and recovery from interrupted writes/profile rollback; v2 dependency release gate requires an anchor-accepted receipt; v1/raw-v2 catalogs cannot authorize release.
- Not accepted / blocked: no production monotonic anchor adapter exists. Hardware-backed TPM/secure-element feasibility, independent witness alternative, protected root/signer trust-bundle lifecycle, key rotation/revocation, operational publisher and independent security review remain open.
- Safety: dependency download/acquisition, installation and generated-code execution remain disabled. F3 OS isolation is a separate mandatory gate.
- Local focused evidence on matching source changes: factory tests 206 passed; ZIP/file/backup regression selection 136 passed; compileall, launcher self-test, browser-extension syntax and git diff check passed. Full Linux suite timed out at the 300-second tool limit and is not claimed.


## 2026-12-06 — F2.1 anchor-accepted release-gate regression coverage

- The dependency release gate continues to reject legacy v1 and raw v2 catalogs; only a module-created anchor-accepted v2 receipt can authorize a dependency release.
- Regression coverage now explicitly distinguishes v1 metadata digest inspection from release authorization and verifies that an anchor-accepted v2 catalog still fails when its artifact SHA-256 does not uniquely match the lock.
- This is test-contract hardening, not production trust acceptance. A production trust-bundle lifecycle, protected signer/root custody, independent monotonic anchor adapter and independent review remain OPEN/BLOCKING. F3 OS isolation remains mandatory; dependency acquisition/installation/generated-code execution stay disabled.

## 2026-12-06 — signed trust-bundle candidate (local, not yet hosted-accepted)

- The local candidate implements an offline-root-signed trust bundle with strict canonical envelope verification, signer key validity windows/scopes, signer revocation, root pin fingerprint revalidation and out-of-band root rotation.
- Trust-bundle sequence plus canonical envelope digest is accepted under a namespaced identity through the same encrypted-ledger/independent-CAS protocol as catalog v2. Release authorization now requires current anchor receipts for both the bundle and catalog, current root pin/revocation policy, active signer scope/validity and exact artifact hash/license policy.
- Deterministic local regression selection: **353 passed**; factory-only selection: **217 passed**. These results are from an uncommitted local worktree based on `8b8a94b`; hosted CI for this candidate is pending publication and must be checked on its exact new head.
- F2.1 remains **OPEN / BLOCKING FOR PACKAGE EXECUTION**: authoritative publisher/refresh, production root custody, operational key distribution, genuine independent monotonic-anchor adapter and independent security review are not complete. F3 OS isolation remains a separate mandatory gate. No dependency acquisition, installation or generated-code execution is enabled.

## 2026-12-06 — exact-head trust-bundle CI and publisher-preparation candidate

- Trust-bundle commit `3a8f46ecc46f62ec3a19d731d114607b5854c2ee` is published to `codex/cognitive-development` (PR #8 remains Draft; `main` unchanged).
- Exact-head Windows/security CI [47699219185](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219185) passed **1,528 tests, 2 skipped, 0 failed**; security/dependency checks and Windows build/installer completed successfully.
- Exact-head Android CI [47699219251](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219251) passed Gradle tests/lint/build and API 35 emulator startup.
- A separate local publisher-preparation candidate now consumes typed PyPI/OSV evidence, validates exact package/advisory coverage, signs and verifies the catalog against the current anchored trust bundle, and accepts the catalog anchor. It is based on `3a8f46` and remains uncommitted/unhosted.
- Local publisher candidate: **220 factory tests passed; 356 combined factory/ZIP/file/backup tests passed**; compileall, launcher self-test, Node syntax checks and diff check passed.
- F2.1 remains **OPEN / BLOCKING FOR PACKAGE EXECUTION**: actual remote publication/refresh, production root custody, operational signer distribution, genuine independent monotonic-anchor adapter and independent security review remain outstanding. F3 OS isolation is separate and mandatory.

## F2.1 software-factory trust and refresh checkpoint — 2026-12-07

| Capability | Current verified implementation | Remaining acceptance boundary |
| --- | --- | --- |
| Artifact-specific catalog v2 | Per-release wheel/sdist artifact URL, SHA-256, Core Metadata sidecar digest/version and SPDX License-Expression; exact lock artifact matching and yanked rejection | Production catalog publication and independent source reconciliation |
| PyPI/OSV evidence acquisition | Bounded HTTPS allowlist transport, no redirects, strict response bounds, retrieval timestamps/digests, paginated OSV querybatch and OSV detail alias reconciliation | Live operational refresh/reconciliation service and independent review |
| Catalog publisher preparation | Typed evidence composition, normalized package identity checks, signed catalog preparation, current trust-bundle/root/signer checks and anchor acceptance | Production root/signer custody and actual remote publishing |
| Trust bundle | Offline-root-signed bundle, root pin/revocation checks, signer scope/validity/revocation and sequence/digest anchoring protocol | Genuine independent production monotonic anchor and audited operations |
| F3 execution isolation | Not implemented/accepted | Independent OS-isolation backend and security review; all package and generated-code execution remains disabled |

Local source-refresh orchestration evidence on the `64aacf8` exact checkout plus patch: 123 focused tests and 359 combined factory/ZIP/file/backup regressions passed. Exact-head Windows/security and Android CI must be run on the new published source SHA; these local results do not replace platform CI or physical-device acceptance.

## F2.1 exact-head CI and public API export follow-up — 2026-12-07

- Source-refresh orchestration commit `2b05ff2`: Windows/security **1,533 passed, 3 skipped, 0 failed**; Android Gradle tests/lint/build and API 35 emulator startup passed. Artifacts are unsigned; no physical-device acceptance is implied.
- A local follow-up re-exports `acquire_and_prepare_catalog_v2_release` from `yaa_lite.factory` and adds a package-level API regression plus a no-fetch-before-duplicate-rejection assertion. Local verification: 124 focused catalog/trust/source tests and 360 combined factory/ZIP/file/backup regressions passed. This follow-up requires a new exact-head CI run after publication.

## F2.1 public catalog-refresh API — exact-head acceptance 2026-12-07

- `a26b51d` exports `acquire_and_prepare_catalog_v2_release` from the public `yaa_lite.factory` package. Regression tests cover public import identity and prove duplicate normalized package identities are rejected before source transport calls.
- Exact-head Windows/security: **1,534 passed, 3 skipped, 0 failed**; pip-audit found no known vulnerabilities; Bandit reported no issues; actionlint and installer/startup checks passed.
- Exact-head Android Gradle tests/lint/build and API 35 emulator startup passed. Physical-device acceptance and production signing remain open.
- Local exact-head validation: 124 focused catalog/trust/source tests and 360 combined factory/ZIP/file/backup regressions passed.
- Still open: actual remote catalog publisher, production root/signer custody, genuine independent monotonic anchor, independent security review and F3 OS isolation. Keep dependency installation and generated-code execution disabled.

## F2.1 production-anchor feasibility — 2026-12-07

- Windows TBS is a low-level TPM interface; Microsoft documents that counters/NV storage are not TBS-virtualized and must be cooperatively shared. Do not claim a generic app NV-counter lifecycle.
- Android Keystore/StrongBox provides protected keys and attestation, but the public API documentation reviewed does not expose app-level monotonic counter/CAS storage.
- Rekor offers append-only transparency proofs and signed tree heads, but needs independent monitoring and is not itself atomic CAS.
- Candidate for further evaluation: separate remote atomic-CAS witness plus transparency-log audit. No provider selected; no production adapter accepted. See docs/ANCHOR_FEASIBILITY.md.
- Production anti-rollback remains OPEN; keep package installation and generated-code execution disabled.

## Remote anchor candidate assessment — 2026-12-07

- Cloudflare SQLite-backed Durable Objects: promising atomic/strongly consistent per-identity CAS layer; documented Workers Free quotas currently include 100k DO requests/day and 13k GB-s/day, plus SQLite read/write/storage quotas.
- Critical caveat: Durable Object SQLite storage supports 30-day point-in-time recovery, so it is not a sufficient monotonic anchor by itself.
- Candidate pairing: Durable Object CAS + Rekor append-only transition evidence + independently operated monitors, with a durable pending/outbox state machine and fail-closed reconciliation.
- Not selected, deployed or accepted. No provider credentials were accessed. See docs/ANCHOR_FEASIBILITY.md.


## F3 backend authenticity and isolation — review checkpoint 2026-12-07

- Source review found that F0 `require_backend_ready()` validates capability field shape/policy, but the backend itself supplies the review boolean, review identifier/hash and worker-image digest. A fake backend can satisfy this validator by design; that is not an authenticated trust decision.
- This is not an enabled execution vulnerability today: `DEFAULT_BUILD_BACKEND` is still unavailable and no worker backend exists. It is a mandatory pre-F3 implementation gate.
- Required correction: code-owned backend registry; measured backend implementation and worker-image digests; separately signed, scoped, expiring and revocable review attestation; pinned trust root outside profile backups; independent runtime verification of effective network/resource controls; bounded safe output export; adversarial VM tests and independent review.
- Windows Sandbox is only a prototype candidate, not accepted production isolation. Explicitly disable default networking/clipboard and other unnecessary redirection; do not use writable host folder mappings as an export channel. Windows Home is unsupported and only one Sandbox instance can run at a time.
- Preferred Windows evaluation path: disposable versioned Hyper-V VM with isolated networking and a narrow authenticated export protocol. Android builds require a separate pinned Linux VM. No backend is implemented.
- Detailed gates: [docs/F3_BACKEND_FEASIBILITY.md](F3_BACKEND_FEASIBILITY.md).


## F3 attestation verifier prototype — acceptance 2026-12-07

- Added non-executing `src/yaa_lite/factory/backend_attestation.py` with strict Ed25519 verification against an injected pinned review-key mapping and code-owned expected policy. It binds backend/version, implementation/image hashes, platform, isolation/network, resource/build profiles, review evidence, epoch and expiry.
- Added `tests/test_factory_backend_attestation.py`: valid signature, unknown/wrong/revoked key, implementation/image mismatch, backend/profile/policy mismatch, epoch rollback, expiry/future/validity bounds, duplicate/extra JSON fields, payload tampering and malformed policy.
- This is a verifier core only. It is not wired into `require_backend_ready()`, does not measure actual runtime state, does not supply a code-owned registry or persistent anti-rollback store, and does not authorize execution. F3 remains NOT ACCEPTED.


## 2026-12-07 — F3 prototype status (not production acceptance)

| Slice | Evidence | Status |
| --- | --- | --- |
| Signed backend review | Envelope-bound Ed25519, scoped/expiring review keys, bounded epoch | IMPLEMENTED / UNIT TESTED |
| Code-owned backend registry | Immutable registry, no-follow source measurement; registry intentionally empty | PROTOTYPE / FAIL-CLOSED |
| Review epoch anti-rollback | Injected atomic-CAS protocol rejects rollback/equivocation | PROTOCOL TESTED; no production anchor |
| Worker output boundary | Non-extracting ZIP validator checks run/nonce/manifest, paths, local/central records, links, sizes and hashes | IMPLEMENTED / UNIT TESTED; no transport authentication |
| Host capability preflight | Windows Hyper-V and Linux KVM facts; unknown values fail closed | IMPLEMENTED / UNIT TESTED; no VM created |
| F3 OS isolation | Real disposable VM, authenticated broker, no-egress/resource proof, adversarial escape tests | NOT IMPLEMENTED / NOT ACCEPTED |
| Independent review | Exact backend/image/protocol review by independent reviewer | NOT STARTED |

A host candidate being suitable does not mean a sandbox is available. No backend is registered.


## 2026-12-07 — worker-channel receipt verifier prototype (not transport acceptance)

| Slice | Evidence | Status |
| --- | --- | --- |
| Guest key binding | One-time session-secret HMAC proof binds ephemeral Ed25519 key to run and transport transcript | IMPLEMENTED / UNIT TESTED |
| Signed output receipt | Ed25519 signature binds run, nonce, manifest, image/policy, transport binding, archive and exact files | IMPLEMENTED / UNIT TESTED |
| Hypervisor transport | Exact VMID/CID peer validation, Hyper-V socket/AF_VSOCK adapter, secret delivery and channel lifecycle | NOT IMPLEMENTED |
| Agent/build separation | Dedicated agent identity, key/IPC protection, immutable output staging | NOT IMPLEMENTED |
| Replay/publish control | Durable one-use nonce consumption and safe quarantine/no-overwrite publication | NOT IMPLEMENTED |

The receipt verifier assumes the future transport adapter has already authenticated the exact VM endpoint. It is not a substitute for that adapter.


## 2026-12-07 — F3 source measurement and run-replay prototype

| Slice | Evidence | Status |
| --- | --- | --- |
| Windows source measurement | CreateFileW open-reparse-point, deny write/delete sharing, identity recheck, top-level-only path policy | IMPLEMENTED / WINDOWS CI PENDING FOR THIS NEW PATCH |
| POSIX source measurement | directory-relative openat/O_NOFOLLOW traversal | IMPLEMENTED / UNIT TESTED |
| One-use run nonce | atomic insert-if-absent protocol binds nonce hash, run, manifest, receipt and archive digests | PROTOCOL / UNIT TESTED; no production provider |
| Output publication journal | durable idempotent publication/reconciliation after consumed nonce | NOT IMPLEMENTED |

No real VM worker is registered. Host capability and cryptographic receipts do not establish runtime isolation.


## 2026-12-07 — F3 worker publication journal protocol

| Slice | Evidence | Status |
| --- | --- | --- |
| One-use nonce consumption | Independent atomic insert-if-absent protocol binds nonce/run/manifest/receipt/archive | PROTOCOL / UNIT TESTED; no production provider |
| Publication state | Monotonic consumed → publishing → published transitions on the same CAS anchor | PROTOCOL / UNIT TESTED; no production provider |
| Crash/replay handling | Exact retries and lost CAS responses reconcile by immutable receipt/archive/artifact identity | PROTOCOL / UNIT TESTED |
| Host artifact publication | POSIX no-follow writer plus Windows CreateFileW/owner-only DACL/no-replace quarantine writer; exact output type/size/SHA-256 preflight and publication journal | IMPLEMENTED PROTOTYPES; exact-head Windows CI accepted on `192e2a2`; production CAS and VM integration OPEN |

A test double does not establish durability, linearizability or rollback resistance. Do not publish artifacts through this protocol until a production independent anchor and host-side no-overwrite publisher are reviewed.

## 2026-12-07 — exact-head CI for source measurement and worker replay batch

- Windows workflow [47759603796](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603796): **1,593 passed, 3 skipped, 0 failed**; security checks, source startup, packaged EXE startup and installer passed. Windows artifact [16034126610](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603796/artifacts/16034126610) SHA-256 `c4945d48f7f6a27e79c5abc651c2874e83fc2ce5ac86c1480c78d6f6845d3044`.
- Android workflow [47759603791](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603791): Gradle tests/lint/build and API 35 emulator startup passed. Debug artifact [16033559070](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603791/artifacts/16033559070), SHA-256 `cff32723419d5b8a87d820e543475af59116afe9883035b50c9397eb1107c048`; unsigned Release artifact [16033856111](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603791/artifacts/16033856111), SHA-256 `d9c5a6b3c40c485cf28acf6667e3b0c12c390636fe1e34ab3e8f38b20bc1a29f`.
- All three artifacts were downloaded and their outer SHA-256 digests rechecked locally. Windows installer inner SHA-256 `76bad37ebd4b63174a1c81f53ec1e3047c54a94fadad409dab64fc234d67c651` matched its embedded manifest; Android APK hashes: Debug `9addd6c51c3c9dc8eef5e8383f13fb4590603cce24101b40480a5844cc38acec`, unsigned Release `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`.
- These are hosted CI/emulator and artifact-integrity results, not physical-device acceptance or production signing.


## 2026-12-07 — POSIX worker artifact quarantine writer prototype

- Added a POSIX-only no-follow/no-overwrite publisher for verifier-marked authenticated worker ZIP bytes. It verifies the archive digest, reserves the deterministic artifact ID through the existing CAS protocol, writes inert ZIP bytes into an existing 0700 quarantine root, fsyncs, verifies the final inode/size/hash and only then marks publication complete.
- Crash recovery covers complete pending files and the hard-link-before-unlink window; partial pending files, symlinks, unexplained hard links, conflicts and unavailable anchors fail closed. No extraction or execution occurs.
- Local exact-checkout results after the prototype: 13 publisher-specific tests; 32 focused worker-channel/anchor/publisher tests; 300 factory tests (1 skipped); 436 combined factory/ZIP/file/backup regressions (1 skipped). Compileall, launcher self-test, browser-extension Node syntax, pip check and diff checks passed.
- The writer deliberately rejects Windows pending a native reviewed handle-based implementation. The injected test anchor is not production durability or anti-rollback. Actual Hyper-V/AF_VSOCK adapter, VM lifecycle, independent CAS provider, network/resource enforcement, production registry and independent review remain open. F3 NOT ACCEPTED; execution stays disabled.


## 2026-12-07 — POSIX writer platform test correction

- POSIX-only publication tests now skip on Windows; a dedicated Windows-only test asserts fail-closed behavior until native handle-based publication exists.
- Exact Linux local results after this correction: 300 factory tests passed, 2 skipped; 436 combined factory/ZIP/file/backup regressions passed, 2 skipped. Windows CI must still verify the fail-closed platform test on the exact new head.


## 2026-12-07 — F3 quarantine writer exact-head result

- `734e1c2` resolves the Windows test-scope issue from `e6fe031`: POSIX writer tests skip on Windows; a separate Windows-only test asserts fail-closed behavior.
- Exact-head Windows/security: **1,599 passed, 16 skipped, 0 failed**; pip-audit, Bandit, actionlint, source startup, lexical probe, packaged EXE, installer and SHA sidecar passed.
- Exact-head Android: Gradle tests/lint/Debug/unsigned Release and API 35 emulator startup passed.
- Windows/Android artifact SHA-256 values and local exact-source regression are recorded in `docs/TEST_EVIDENCE.md`.
- This is still a POSIX prototype only. Native Windows writer, independent production CAS, real VM, egress/resource enforcement and independent review remain open; F3 NOT ACCEPTED.


## 2026-12-07 — provider credential redirect protection

- Groq credential-bearing requests now disable HTTP redirects and fail closed on 3xx responses. This aligns Groq with the already stricter OpenAI-compatible and Anthropic adapters.
- Added 5 tests for redirect status codes 301, 302, 303, 307 and 308. Local provider/runtime selection: 67 passed; factory 300 passed / 2 skipped; combined ZIP/file/backup regression 436 passed / 2 skipped.
- Exact-head CI for the provider patch remains pending; do not transfer the previous `734e1c2` green CI result to this new code.


## 2026-12-07 — F3 anchor contract and concurrent CAS regression additions

- Added `docs/F3_ANCHOR_PROVIDER_CONFORMANCE.md` defining linearizable atomic CAS, durable-before-acknowledgement writes, strong read-after-write, no-expiry nonce tombstones, anti-rollback/restore detection, authenticated host-only access, auditability and fail-closed lost-response reconciliation.
- Added concurrent worker-run tests for 32 exact replays, conflicting receipts, and idempotent publication reservations; added concurrent backend-review tests for exact acceptance and same-epoch equivocation. The fake anchor is thread-safe but remains a test double.
- Groq bearer-token requests now disable redirects and reject 3xx. Five status-code tests cover 301/302/303/307/308.
- Local exact-head regression: 305 factory passed / 2 skipped; 441 combined file/ZIP/backup regressions passed / 2 skipped. Exact-head Windows/Android CI passed on `c0c836d` (details in TEST_EVIDENCE).
- Production provider selection, deployment, native Windows writer, VM lifecycle and independent review remain open. No worker execution is enabled.


## 2026-12-07 — native Windows quarantine publisher and workflow-run cleanup candidate

- Added a Windows-specific host publisher using local-fixed-volume path validation, no-follow directory handles, protected owner-only DACL checks, exclusive pending-file creation, write-through flush, exact SHA-256/file-identity verification and atomic no-replace `MoveFileExW` publication. It never extracts or executes the ZIP.
- Added Windows-only integration coverage for successful publication/exact retry, conflicting final bytes, partial pending residue, broad ACL rejection, unavailable anchor and symlinked root. These Windows API tests are skipped on Linux and require exact-head Windows CI.
- Extended workflow retention to include the exact-development-checkout bootstrap runs. It retains the latest green evidence, latest completed non-success diagnostic and unfinished active runs for Windows, Android and bootstrap; old completed duplicates and retired security-workflow runs are removed. Bootstrap cleanup is scoped to `codex/cognitive-development`; other branches/workflows and active runs are preserved.
- Local exact-checkout regression: **464 passed, 7 skipped** across factory, worker-channel/anchor/publisher, cleanup, ZIP, file-action and backup suites. Compileall, launcher self-test, browser-extension Node syntax, pip check, wheelhouse checksums and diff checks passed.
- This is not F3 acceptance: no production independent CAS provider, real Hyper-V/AF_VSOCK transport or VM lifecycle, enforced egress/resource quotas, independent security review or physical-device acceptance exists. Keep execution and dependency installation disabled.


## 2026-12-07 — Windows quarantine writer exact-head acceptance and preflight follow-up

- Exact-head Windows/security [run 47777463829](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777463829): **1,630 passed, 16 skipped, 0 failed**. Native Windows quarantine publish/retry, no-overwrite conflict, pending-file recovery, owner-only ACL, symlink-root and path validation tests passed on the Windows runner.
- Dependency/static security [job 146488053792](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777463829): pip-audit reported no known vulnerabilities; Bandit reported no issues; actionlint and the Windows build/package checks passed.
- Exact-head Android [run 47777463818](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777463818): Gradle tests, lint, Debug/unsigned Release builds and API 35 emulator startup passed. Exact-checkout bootstrap [run 47777453729](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777453729) passed.
- Workflow cleanup reduced the development-branch history from 36 runs to **6 protected runs**. Thirty older completed duplicates/retired-security runs were deleted across the Android and Windows cleanup jobs. Active runs and unrelated branches/workflows were preserved.
- A local follow-up now validates archive type, exact size and SHA-256 **before** opening the quarantine root or reserving the publication anchor; a regression proves a tampered archive cannot consume the nonce or create files. This is a safety correction beyond the c4307ef hosted result and requires its own exact-head CI.
- F3 remains NOT ACCEPTED: production independent CAS, real Hyper-V/AF_VSOCK transport and VM lifecycle, enforced egress/resource quotas and independent security review remain open. Dependency installation and generated-code execution stay disabled.


## 2026-12-07 — 192e2a2 exact-head acceptance and provider conformance follow-up

- Windows/security [run 47780080540](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47780080540): **1,632 passed, 15 skipped, 0 failed**. Android [run 47780080543](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47780080543) and bootstrap [run 47780072647](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47780072647) passed. Six protected workflow runs remain.
- Exact-head Windows Setup and Android Debug/unsigned Release artifacts downloaded; outer/inner SHA-256 values recorded in TEST_EVIDENCE. Windows embedded checksum sidecar matched.
- Provider-neutral conformance helper and SQLite test adapter are local; focused 60 passed / 6 skipped, broad 467 passed / 7 skipped. Production provider acceptance remains OPEN.
## 2026-12-07 — 32-client worker-run anchor conformance hardening (local follow-up)

| Slice | Evidence | Status |
| --- | --- | --- |
| Concurrent CAS conformance | 32 separately constructed SQLite test clients race conflicting terminal states; exactly one CAS wins | LOCAL TESTED; exact-head hosted CI pending |
| Nonce-key binding | Test adapter rejects a replacement/expected state stored under a different nonce key | LOCAL TESTED; provider-specific acceptance still open |

The SQLite adapter is a persistent test double only. It does not establish independent rollback resistance, signed provider receipts or production durability.
## 2026-12-07 — workflow retention safety correction

| Slice | Evidence | Status |
| --- | --- | --- |
| Active-run preservation | Green in-progress runs retain their true GitHub status; only a separate in-memory marker participates in green-evidence selection | IMPLEMENTED / LOCAL TESTED |
| Cross-branch active-run regression | An older active Windows run remains outside the deletion set even when a newer successful run exists on another branch | LOCAL TESTED |
| Exact-head Windows/security | 1,634 passed, 15 skipped, 0 failed; pip-audit no known vulnerabilities; Bandit no issues; actionlint passed | HOSTED ACCEPTED on d6255d0 |
| Exact-head Android | Gradle tests/lint/build and API 35 emulator startup passed | HOSTED ACCEPTED on d6255d0 |
| Workflow retention | Five older completed runs removed; six protected runs remain | HOSTED ACCEPTED |

Windows Setup and Android APK artifact hashes, and the Windows embedded sidecar match, are recorded in TEST_EVIDENCE.md. Production signing remains skipped. This correction does not change the F3 boundary: no production independent CAS provider, transparency witness/monitor, VM lifecycle or independent security review is accepted.


## 2026-12-07 — provider-signed worker-run anchor receipt verifier (local; exact-head CI pending)

| Slice | Evidence | Status |
| --- | --- | --- |
| Provider receipt signature | Pinned Ed25519 key, provider ID/namespace scope, revocation and issue-time key validity | IMPLEMENTED / 17 UNIT TESTS |
| Record and transition binding | Canonical record SHA-256, transition digest, exact predecessor digest and per-nonce sequence | IMPLEMENTED / UNIT TESTED |
| Lifecycle chain | Requires `consumed → publishing → published`, immutable run/manifest/receipt/archive identity and fixed artifact ID | IMPLEMENTED / UNIT TESTED |
| Production anchor | Real remote provider, signed response integration, linearizable CAS, durable tombstones and independent rollback witness/monitor | OPEN / NOT ACCEPTED |
| Hyper-V/VSOCK broker | Fixed-profile lifecycle contract, host-owned VM identity, bounded authenticated channel, cancellation and cleanup design | DESIGN ONLY |
| Real F3 isolation | Disposable measured VM, enforced no-egress/resource controls, guest-agent separation, adversarial escape tests and independent review | NOT IMPLEMENTED / NOT ACCEPTED |

Local focused selection: 112 passed / 7 skipped; broad factory/worker/ZIP/file/backup selection: 472 passed / 7 skipped. Parent `920ef86` hosted Windows/security and Android results are recorded in TEST_EVIDENCE; this follow-up still requires exact-head CI. The provider verifier is not a provider or anti-rollback witness. Do not register a worker or enable dependency/generated-code execution.

## 2026-12-07 — host VM lifecycle reducer prototype

| Slice | Evidence | Status |
| --- | --- | --- |
| Provider-signed anchor receipts | Ed25519 key/provider/namespace scope, revocation, signed state/transition digest and monotonic three-phase chain | VERIFIER PROTOTYPE / LOCAL TESTED; no provider or independent witness |
| Host VM lifecycle reducer | Closed event schemas, host-owned VM/overlay identity, policy/no-egress/resource gates, Hyper-V/VSOCK peer binding, separate agent/build identities, quarantine and cleanup | PURE REDUCER PROTOTYPE / LOCAL TESTED; no host adapter or VM |
| Production VM isolation | Real disposable Hyper-V/VSOCK worker, measured agent, independent no-egress/resource enforcement and escape review | NOT IMPLEMENTED / NOT ACCEPTED |
| Backend execution registration | Code-owned backend registry with independent attestation and runtime enforcement | DISABLED; registry remains empty |

## 2026-12-07 — F3 receipt and VM lifecycle prototype status after exact-head CI

| Capability | Current evidence | Acceptance boundary |
| --- | --- | --- |
| Provider-signed worker-run receipt verifier | Ed25519 signature, key/provider/namespace scope, revocation, strict JSON, record/transition digest and full three-phase chain; exact-head Windows/security CI passed | VERIFIER IMPLEMENTED / HOSTED-CI VERIFIED; no production provider or independent rollback witness |
| Host VM lifecycle reducer | Pure fail-closed reducer, exact VM/overlay/transport identity, policy/output gates, quarantine and cleanup; exact-head Windows/security and Android CI passed | REDUCER IMPLEMENTED / HOSTED-CI VERIFIED; no host adapter, VM or runtime enforcement |
| Signed provider adapter conformance helper | Test-only signed client contract, 32-client race, retry and timeout reconciliation | SOURCE PUBLISHED / EXACT-HEAD CI PENDING; SQLite is not a production anchor |
| Production independent anchor | Real provider, signed mutation responses, durable linearizable CAS and independent witness/rollback recovery | OPEN / NOT ACCEPTED |
| Real F3 isolation | Disposable measured VM, authenticated host broker, external no-egress/resource enforcement, guest-agent separation, escape tests and independent review | NOT IMPLEMENTED / NOT ACCEPTED |

Physical Windows/Android acceptance and production signing remain open. Keep the built-in backend registry empty and dependency/generated-code execution disabled.

## 2026-12-07 — CI and artifact acceptance checkpoint

| Area | Result | Evidence / remaining boundary |
|---|---|---|
| Windows full test suite | PASS | 1,686 passed, 17 skipped, 0 failed on commit 4d627b6 |
| Windows packaged startup | PASS | Source and packaged EXE self-tests passed |
| Windows installer | PASS | v6.0.0 installer built; SHA-256 sidecar matched |
| Python dependency/security gate | PASS | pip-audit no known vulnerabilities; Bandit high/high blocking threshold clear |
| GitHub Actions validation | PASS | actionlint v1.7.12 |
| Android build and tests | PASS | Gradle tests, lint, Debug and unsigned Release builds |
| Android emulator smoke test | PASS | Android 35 startup smoke test |
| Android signed distribution | NOT CONFIGURED | Requires owner-provided signing key/secret |
| F3 Hyper-V worker broker | NOT ACCEPTED | Requires real Windows/Hyper-V host testing and independent review |
| Production CAS/witness provider | NOT ACCEPTED | Provider, credentials and deployment require explicit owner approval |

The PR remains Draft and no merge to `main` is authorized by this checkpoint.


## 2026-12-07 — F3 source measurement and CI bootstrap acceptance update

- Source-size ceiling regression: passed locally and in hosted Windows full suite.
- Windows hard-link rejection regression: passed in hosted Windows full suite (Windows test skip count did not increase).
- Exact-head hosted Windows full suite: 1,694 passed, 15 skipped, 0 failed; Windows packaging, EXE self-test, installer and checksum succeeded.
- Exact-head Android CI: unit tests, lint, Debug/unsigned Release packaging and API 35 emulator startup succeeded.
- Exact-checkout bootstrap now covers source/test/platform/build paths and produced a verified bundle for the current head.
- Acceptance level: hosted CI verified. F3 production execution, Hyper-V integration, independent anchor/witness, independent security review and physical-device acceptance remain NOT ACCEPTED.

## 2026-12-08 — T0–T5 and S0–S7 acceptance mapping

Canonical requirements: CONTINUOUS_DEVELOPMENT_PROMPT.md sections 6.1 and 6.2. T0/S0 passed exact-head hosted CI on `e6bed6a`. T1 now has provenance validation, URL-only discovery, a bounded GET fetcher and an explicit SearXNG JSON search adapter; no public instance is selected by default, so live discovery still requires owner-controlled endpoint configuration and source-terms review. S1 now binds the unified task contract to the existing read and mixed-workflow orchestrators; branching, bounded loops and durable criterion evidence remain open. Existing components are reused; no duplicate orchestration engine is introduced.

| Gate | Required evidence | Prerequisites | Current state |
| --- | --- | --- | --- |
| T0 | Typed registry and cost-state contracts; reject unknown/paid costs and expired grants | Existing provider/tool contracts | IMPLEMENTED / TESTED; Windows, Android and bootstrap CI passed on `e6bed6a` |
| T1 | Read-only discovery, official provenance and terms validation; malicious-source rejection | T0 | PROVENANCE + URL-ONLY DISCOVERY + OWNER-CONFIGURED SEARXNG GET/JSON ADAPTER IMPLEMENTED / TESTED; LIVE ENDPOINT, TERMS EVIDENCE AND CURRENT-HEAD ACCEPTANCE OPEN |
| T2 | Quota/expiry accounting, ranking and bounded fallback tests | T0, T1 | OPEN / NOT ACCEPTED |
| T3 | Reviewed API/browser adapters, scoped credentials, upload/approval checks | T2; existing security and browser contracts | OPEN / NOT ACCEPTED |
| T4 | Authorized live zero-cost image, translation and one additional category; verified output delivery | T3 | OPEN / NOT ACCEPTED |
| T5 | Adversarial, recovery and physical Windows/Android acceptance | T4; applicable F3 gates for code execution | OPEN / NOT ACCEPTED |
| S0 | Unified task/goal contract and measured baseline evaluation | Existing workflow and receipt inventory | IMPLEMENTED / TESTED; baseline 13/13; Windows, Android and bootstrap CI passed on `e6bed6a` |
| S1 | Verified branching, bounded loops, interruption and recovery without replaying uncertain writes | S0; existing approval contracts | PARTIAL RUNTIME CONTRACT BINDING IMPLEMENTED / TESTED; BRANCHES, LOOPS, DURABLE CRITERION EVIDENCE AND FULL ACCEPTANCE OPEN |
| S2 | Consent-scoped memory, correction/deletion and reviewed reusable skills without privilege escalation | S0, S1 | OPEN / NOT ACCEPTED |
| S3 | Durable scheduler, restart/missed-run semantics, deduplication, cancellation and notifications | S1 | OPEN / NOT ACCEPTED |
| S4 | Scoped service adapters and approved multi-service orchestration | S1, T3 | OPEN / NOT ACCEPTED |
| S5 | Real Arabic/English multimodal quality, capture consent and physical-device continuity | S1; existing platform and privacy contracts | OPEN / NOT ACCEPTED |
| S6 | Measured quality/cost routing, citations, independent checks and bounded worker coordination | S1, T2; actual isolated worker for agent delegation | OPEN / NOT ACCEPTED |
| S7 | Integrated maintenance, backup/rollback, adversarial evaluation and owner acceptance | S1–S6, T5, applicable F0–F6 | OPEN / NOT ACCEPTED |

### 2026-12-08 — T0/S0 hosted acceptance and T1 provenance-validation foundation

- **T0:** Added an offline typed capability registry with provider/publisher/source, interface, supported I/O, terms or license expression, privacy impact, optional measured reliability, explicit cost state, verification window and bounded usage grant. Zero-cost eligibility rejects unknown/paid pricing, stale/future evidence, missing account/quota grants, mismatched/expired/exhausted grants, trials, promotional credits, card requirements and automatic paid fallback. No provider discovery, account creation, credential acquisition, network call or execution is part of this slice.
- **S0:** Added typed goal/task/step/approval/receipt/evidence contracts and adapters for existing read workflows, mixed DAGs and SQLite desktop-run receipts. Existing validators and ledgers remain authoritative. Unknown tools fail closed as side-effecting; missing/uncertain write receipts block recovery; unverified runs are never considered recovery-safe; completion requires terminal receipts; goal success requires receipt-digest-bound evidence for every criterion.
- **Measured baseline:** 13/13 deterministic contract cases passed: 7 valid cases accepted, 6 invalid cases rejected, uncertain and missing write receipts blocked, uncertain read-only work allowed for replanning, and completion without full evidence rejected. This is a contract-safety baseline, not a language-model reasoning-quality score.
- **T1 provenance/fetch foundation:** added read-only metadata/hash observations, exact host allowlists, bounded same-trust redirects, HTTPS-only URLs, MIME/size/digest/freshness checks, provider docs/pricing/terms/license/privacy evidence binding, exact GitHub repository allowlists with pinned revision, approved license, dependency-lock hash bound to that revision, owner/revision verification and resource limits. Added an anonymous GET-only fetcher for known allowlisted URLs: TLS verification stays enabled, environment proxies/netrc, auth and cookies are disabled, redirects are checked manually, response size/type are bounded, and raw bodies are not retained or interpreted as instructions. The URL-only `ReadOnlySourceDiscovery` filters candidates from an injected search adapter and fetches only allowlisted URLs; no concrete search backend is wired, so T1 remains open.
- **Local regression:** 307 passed, 1 skipped across T0/T1/S0 and existing provider/workflow/receipt/recovery integration selections. The S0 baseline remains 13/13. Compileall, `pip check`, launcher self-test and `git diff --check` passed. The full Linux suite did not finish within the 300-second local limit (stopped at 12%, no final summary); this is inconclusive, not a pass or failure.
- **Hosted CI:** Windows, Android and exact-checkout bootstrap all passed on T0/S0 source commit `e6bed6a`. The current T1 source commit `1480cec` has new Windows, Android and bootstrap runs pending/in progress. T1 dynamic discovery, T2–T5 and S1–S7 remain open. No provider/account/paid service, third-party code execution, generated-code installation or F3 worker execution was enabled. PR #8 remains Draft and `main` is unchanged.

Final acceptance scenarios must cover research/report, free image/translation, multi-service interrupted recovery, recurring monitoring cancellation, reviewed procedure learning and physical cross-device voice/file execution. Keep F3 production execution closed until its independent gates are accepted. Next safe implementation: finish T1 read-only discovery/source acquisition and verify the current T1 head CI, then S1 integration of the unified contract with existing orchestration; no new provider/account or host execution is authorized by this mapping.

### 2026-12-08 — T1 SearXNG adapter and S1 runtime-contract integration

- **T1 search adapter:** added `SearXNGSearchURLProvider`, an anonymous GET-only JSON adapter. The endpoint and exact hostname must come from owner-controlled configuration; no public instance, API key, provider account or paid fallback is selected by default. It uses HTTPS, strict SafeSearch, no redirects, no auth/cookies/environment proxies, bounded JSON responses and URL-only output. Titles, snippets, answer text and page bodies are ignored.
- **T1 safety boundary:** candidate URLs still pass through `ReadOnlySourceDiscovery` exact publisher/terms-domain checks before the bounded fetcher runs. A configured SearXNG operator may forward queries to upstream engines; do not send private or credential-bearing text. JSON API availability and the instance's terms/privacy must be reviewed before configuration. No live endpoint was configured or queried in this batch.
- **S1 integration slice:** read workflows and mixed desktop DAG workflows now create deterministic goal/task contracts before approval and execution, validate the approved transition, and project the existing SQLite receipt ledger back into the typed contract. Mixed-workflow recovery rechecks the source contract and rejects `unverified` runs or pending/unknown write receipts. Existing encrypted resume payloads, fresh owner approval and current executors remain authoritative; no second executor was added.
- **S0 adapter correction:** mixed-workflow read-node aliases are mapped to the concrete tool names stored in SQLite receipts. `create_folder` uses a tool receipt rather than claiming a file SHA-256; copy/move/extract retain artifact-hash verification.
- **Local evidence:** 425 tests passed in the focused cross-workstream regression selection; the final S0/S1-focused selection also passed. The deterministic S0 baseline remains 13/13. Compileall, `pip check`, launcher self-test and `git diff --check` passed. This is targeted evidence, not a claim that every repository test ran locally.
- **Hosted evidence:** Windows full tests, packaged EXE startup, installer build, dependency/static-security audit, Android build/smoke and exact-checkout bootstrap all passed on `8d85d7c`. Retention cleanup retained required evidence and deleted one obsolete completed run. Windows artifact ZIP SHA-256 `359705c3a2b594d0ffd85f33229c497b1ab3de47950c2e796d6246d5bca27e3f` and installer sidecar SHA-256 `659ca73fef9242dc72044bd1e755a818252229e232f56ae1a405fae4286650b2` were independently verified.
- **Release boundary:** PR #8 remains Draft and `main` is unchanged. T1 is not accepted until a reviewed endpoint is configured and source pricing/terms evidence is complete. S1 is not accepted until conditional branching, bounded-loop semantics, digest-bound goal evidence and adversarial recovery tests pass. T2–T5, S2–S7 and F3 remain open.

### 2026-12-10 — S1 fixed-count read loop subset
PARTIAL / NOT ACCEPTED: existing app read workflow accepts fixed counts 1–3, compiles to serial DAG steps before approval, five-read total cap, durable per-step state and fail-closed checkpoint acknowledgment. Verified local controller interruption/reapproval and dependency consistency; 493 passed, 1 skipped. Exact new-head CI pending. General conditional branches, data-driven loops, durable criterion evidence and broader recovery acceptance remain open. No changes to T1 or F3 gates.


### 2026-12-14 — S1 goal-bound receipt payload primitive
PARTIAL / NOT ACCEPTED: goal and existing receipt chain encrypted together with separate v2 AEAD context; downgrade and changed approved goal rejected. 168 targeted tests and S0 baseline 13/13 passed locally; broader regression incomplete, exact-head CI required. Preview/SQLite run integration, explicit approval, atomic goal finalization, interruption/revocation and dispatch acceptance remain open. No execution enabled. See SESSION_HANDOFF.md and TEST_EVIDENCE.md.


### 2026-12-14 — S1 goal-bound preview and receipt store
PARTIAL / NOT ACCEPTED: encrypted preview identity and goal digest bind atomic v2 run creation, receipt read/append/retire. Legacy/v2 cross-access rejected. 237 local targeted/regression tests passed in completed groups. Broader tests incomplete; base Android failed voice download HTTP 429; fresh CI pending. Trusted review transport, atomic criterion finalization, dispatch safety and final acceptance remain open.


### 2026-12-14 — S1 authenticated finalization
PARTIAL / NOT ACCEPTED: canonical encrypted v3 terminal evidence and outcome committed atomically; authenticated readback, failed criteria, rollback, replay, tampering, revocation and lock-generation tested. 256 local tests passed; base Windows/security and Android CI passed. Fresh exact-head CI and trusted controller/UI integration remain required; execution disabled. See SESSION_HANDOFF.md.


### 2026-12-14 — S1 reviewed goal and cancellation
PARTIAL / NOT ACCEPTED: local exact goal review, remote goal withheld, atomic displayed-preview cancellation. Fixed previous Windows importlib collection error; 263 targeted local tests passed under importlib; base Android and static security passed. New CI and trusted approval/controller integration required. No execution enabled.


### 2026-12-14 — S1 reviewed-signature claim
PARTIAL / NOT ACCEPTED: transactional exact reviewed-signature claim reconstructs authenticated goal and plan and rejects legacy review, replay, stale identity and revoked consent. 276 local targeted tests passed; base platform CI pending. Trusted UI/controller, missing-payload retirement, dispatch and final acceptance remain open.


### 2026-12-14 — S1 missing-payload retirement
PARTIAL / NOT ACCEPTED: exact reviewed missing-payload snapshot can be stopped transactionally, all unverified projections become unknown. Restored or present payloads, stale snapshots, revoked consent and identity changes rejected. 289 local targeted tests passed, base Android passed, Windows pending. Explicit trusted UI/controller integration and execution acceptance remain open.


### 2026-12-14 — S1 bounded reviewed runner
PARTIAL / NOT ACCEPTED: integrated authenticated claim, conditional decision, durable read checkpoints and goal finalization in a non-UI runner with injected read callbacks. 267 local targeted tests passed; base Windows and Android green. Fresh CI, trusted UI/controller and real local tool dispatch acceptance, privacy and concurrency review remain open.


### 2026-12-14 — S1 strict local controller dispatch
PARTIAL / NOT ACCEPTED: bootstrapped real controller/registry local read path integrated, shared process dispatch slot, same-instance DB check/read boundary, uncertain errors fail closed and raw result text withheld. 287 unique local tests passed; base Windows and Android green. Fresh CI and desktop review/approval/cancellation/recovery integration required. No live provider or device acceptance.


### 2026-12-14 — S1 desktop reviewed approval
PARTIAL / NOT ACCEPTED: actual text-first Tk goal-bound approval starts strict local reads only; stale/legacy previews rejected, no chat/model approval, cancellation prevents subsequent reads and transient status only. 286 local tests passed under Xvfb; base Windows and Android CI green. Fresh CI, explicit recovery UI, broader lifecycle and final acceptance remain open.


### 2026-12-14 — S1 desktop missing-payload recovery
PARTIAL / NOT ACCEPTED: desktop exact-snapshot confirmation for absent receipt payload, no replay or outcome certification; local Tk tests run in isolated subprocesses and legacy send compatibility fixed. 304 tests passed in CI order; base Windows failed 13 tests (2039 passed, 16 skipped), Android and static security passed. Fresh CI and present-payload recovery/remaining acceptance required.


### 2026-12-14 — S1 authenticated interrupted-read recovery
PARTIAL / NOT ACCEPTED: exact authenticated present-payload review and owner-confirmed transactional retirement; stale/corrupt/busy records rejected; outcomes unknown, no replay. Desktop confirmation discloses removal of evidence. 176 local branch tests passed; wider suite timed out; base Android passed, Windows pending. Fresh CI and remaining lifecycle/security/device acceptance required.


### 2026-12-14 — S1 desktop lifecycle and display verification
PARTIAL / NOT ACCEPTED: reauthenticate terminal receipt evidence at display time, reject revoked or changed evidence, test close and replacement chat isolation. 290 local targeted tests passed; base Windows/Android green. Fresh CI, corrupt-payload recovery, remaining security and physical-device acceptance required.

### S1 — Unauthenticated interrupted reads
Local only. Cover explicit cancel/confirm, changed bytes and steps, busy dispatch, stale session, invalid format, oversized or missing payload, rollback, retained ciphertext and refusal to verify. Physical Windows validation and independent review remain outstanding.

### S1 — Authenticated step-state disagreement
Local tests cover the separate stop prompt, cancellation, concurrent confirmations, stale approval, ciphertext retention, unknown outcomes, new review and rejection of structural changes. No physical-device acceptance.

### 2026-12-14 — S1 and T2 evidence update
- S1 conditional reads have encrypted criterion evidence and a local history check. Restart, failure, consent revocation, modified ledger, lock changes and no fallback to older successful reads covered. This does not certify mixed writes or physical devices.
- T2 local ranking and encrypted quota reservations tested. At most 16 reviewed offers, explicit external provider scope, deterministic pre-dispatch fallback and request deduplication. Live refresh, actual provider balances, circuit breakers and end-to-end adapter tests are outstanding.

### T2 — Source checks and bounded pre-dispatch fallback
Injected response tests cover cost expiry during refresh, duplicate requests, consent, unlock changes, altered source content or redirects, cooldown and scoped fallback. Each external offer needs current reviewed evidence. No live service balance or submission acceptance. Platform workflows now require download and comparison for uploaded APK and installer files.

### T2 — Mocked provider evidence
Ranking, lower quota ceilings, expiry, concurrent debit, bounded fallback and optional request-time discovery covered with synthetic sources. Tests reject incorrect scope and unit, old and future readings, duplicates, revoked consent and untrusted search domains. Disabled by default without a trusted reader and approved search configuration. Live adapter and device results remain unverified.

### T3 — API adapter evidence
Scoped Free translation API covered by simulated TLS responses. Negative cases include changed pricing documents, private sessions, exhausted quota, missing credentials, rotation, cancellation during connection, redirection, invalid responses, timeout, duplicate attempts and post-send revocation. No live quality or billing acceptance. The optional Tk review window is covered using synthetic requests. Trusted provider provisioning, permitted browser workflows and T4 live delivery remain open.

## 2026-12-14 — T3 draft review and translation setup

Partial evidence for T3 covers synthetic editor changes, expiry, replay, revocation and create-only credential races. Physical Android to Windows browser acceptance and live translation remain unverified.

## 2026-12-14 — T4 translation file delivery

T4 partial translation delivery verified with synthetic responses through desktop review and UTF-8 export. Covers cancellation, privacy revocation during folder selection, collision, digest mismatch and disk errors. Live interoperability and other categories remain open.

## 2026-12-14 — Windows installer lookup

Windows download verification failed on df088de. A successful build alone does not qualify. Retest the complete hosted path.

## 2026-12-14 — T4 local document conversion

T4 additional category partial evidence covers local text to DOCX conversion, file readback, cancellation, privacy revocation and independent parser compatibility. Native Word rendering and live provider acceptance remain open.

## 2026-12-14 — Bounded installer lookup

A failed installer download blocks verification even if the REST listing later shows the artifact. Test delayed publication and missing IDs.

## 2026-12-14 — Generated image delivery

T4 partial output stage and T5 malformed PNG tests. Synthetic results only. Transport, authorized live generation and Windows/Android acceptance remain open.

## 2026-12-14 — Local image generation controller

T4 synthetic Arabic prompt through reservation, generation callback, desktop preview and PNG save. T5 replay, cancellation, missing safety results and expired review. Live model and device acceptance remain open.

## 2026-12-14 — Multilingual passage retrieval

Real public multilingual corpus evaluated with lexical ranking only. [Protocol](XQUAD_MEMORY.md). Model and embedding evaluation remains open.

## 2026-12-14 — Direct Word requests and recovery

Partial natural-language desktop task evidence for Arabic and English text to Word. Configured Tk chat saved a reviewed DOCX and recovered from a simulated disk error. Native Windows and Word remain unverified.

## 2026-12-14 — S3 profile reminders

S3 partial evidence covers encrypted persistence, restart, fixed offsets, bounded repeats, stale acknowledgment, concurrent polls, pause, delete, silent mode, expiry and rollback. Real host sleep, reports, research and monitoring remain open.

## 2026-12-14 — S3 local count reports

S3 partial report acceptance covers local snapshots, changed counts, restart, pause, expiry, stale acknowledgment and absence of report reads by default. External monitoring and scheduled research remain open.

## 2026-12-14 — S3 selected file monitoring

S3 partial file monitoring evidence covers explicit selection and confirmation, decline, changes, unavailable and recovered paths, pause, restart, deletion and expiry. Native file picker and host sleep remain unverified.

## 2026-12-14 — Android artifact visibility

Android debug lookup failed after #25 despite later REST visibility. Retest current run lookup, APK readback and emulator startup. Physical Android acceptance remains open.

## 2026-12-14 — S3 scheduled local text search

S3 partial local search evidence includes Arabic matching, consent, encrypted restart, pause, replacement, size, encoding and expiry. Online research and native device trials remain open.

## 2026-12-14 — File consent after restore

S3 backup scope tests cover legacy and new snapshots, withheld file access after restore, blocked resume, unchanged live schedules and ordinary reminder retention. Installed device restore and independent review remain open.

## 2026-12-14 — Direct local reminders

Partial S1/S3 desktop evidence in test_reminder_request and the isolated configured desktop case. A command-like label remains inert. Installed device checks and wider proactive acceptance remain pending.

## 2026-12-14 — Skipped schedule occurrences

Partial S3 evidence includes restart, simultaneous polling, deferred search, paused dates, legacy upgrade and localized schedule details. Configured desktop tests cover cancellation and changes to the active session or unlock generation during confirmation. Physical Windows acceptance remains pending.

## 2026-12-14 — Reminder recovery after live restore

S3 partial restore acceptance covers encrypted backup, recovery, reopen, clock rollback, old action rejection, sidebar reopening, file access consent and Tk window closure. Linux Xvfb and hosted checks do not establish installed Windows acceptance or an independent security review.

## 2026-12-14 — Installed Windows recovery check

Hosted Windows installation requires a successful Install verified setup and test reminder recovery step. It exercises silent install, EXE hash equality, packaged startup and encrypted reminder recovery checks, silent uninstall and removal of the install directory. This leaves interactive setup, upgrade, physical hardware and independent security review open.

## 2026-12-14 — Windows profile preservation

The Windows reinstall and profile preservation job exercises same-version repair, installed EXE startup and separate source-level profile reads after repair and uninstall. A successful result supports silent installation on hosted Windows. It does not prove different-version migration, interactive desktop acceptance, ACL review or physical device readiness.

## 2026-12-14 — Windows 5.2 upgrade coverage

Windows 5.2 upgrade and encrypted migration covers two installer versions in one location, installed executable digest checks, current startup and source-level migration of bilingual history. The probe requires a password prompt, removal of obsolete session cache files and an encrypted database after migration and two reopens. Historical release binary equivalence, interactive unlock, hardware and independent security acceptance remain open.

## 2026-12-14 — Android offline navigation and pairing drafts

S5 Android 35 instrumentation covers unpaired screen navigation and recreation, draft endpoint changes, desktop controls and files while offline. It exercises view actions on an emulator. Physical input, paired network sessions, real microphone capture and external relay validation remain separate.

## 2026-12-14 — Android pinned TLS recovery

Partial S5 network coverage exercises HomeProfile, actual Android HTTPS requests, pin mismatch rejection, closed clients, a synthetic 503 and cursor continuity after reconnect. The fixture uses desktop TLS and scripted events. Real desktop sessions, physical networks, interactive pairing and relay remain separate.

## 2026-12-15 — Android pairing lifecycle

S5 pairing coverage uses a synthetic TLS endpoint with controls disabled. Check MainActivity recreation and explicit disconnect on API 35 and confirmation versus cancellation in Robolectric. Physical QR scanning, LAN recovery and desktop-side revocation require separate evidence.

## 2026-12-15 — Bilingual message round trip

Android message coverage exercises the paired activity, desktop HTTP server, queued receipt, single reply and restoration after activity recreation. Repeated request IDs are tested separately in Python. The fixed reply provides no model, real LAN or physical-device evidence.

## 2026-12-15 — Android ZIP transfer

Android ZIP transport | API 35 via adb reverse and pinned TLS | Require matching SHA-256 event and upload receipt | Physical picker and LAN pending.

## 2026-12-15 — Android dictation delivery and expiry

Android dictation | API 35 with synthetic AAC over pinned TLS | Require matching digest and request ID | Microphone and live transcription pending.

## 2026-12-15 — Browser bridge recovery

Chromium extension | Run YAA_TEST_CHROMIUM=1 python -m pytest tests/test_chromium_bridge.py on an isolated host with Playwright Chromium and free loopback port 8765 | Require an Arabic form round trip before and after token rotation and restart. Physical browser matrix remains open.

## 2026-12-15 — Multilingual embedding evaluation

Real multilingual embeddings | [MiniLM on public XQuAD](XQUAD_MEMORY.md) | Measured nine directions and removal controls | Quality acceptance, generation and held-out calibration pending.

## 2026-12-15 — Arabic threshold evaluation

Arabic abstention | [QRCD v1.2](QRCD_RETRIEVAL.md) | Held-out confusion counts recorded | Quality gate remains open.

## 2026-12-16 — Bounded recurring chat reminders

Recurring desktop requests | [Local reminders](LOCAL_REMINDERS.md) | English and Arabic syntax, encrypted reopen, budget, stale confirmation and local routing tested | Physical desktop trial pending.

## 2026-12-16 — Local calendar reminders

Calendar reminders | [Local reminders](LOCAL_REMINDERS.md) | Send routing, invalid dates, expiry during review and Linux seasonal transitions tested | Windows local transition and physical desktop trials pending.

## 2026-12-16 — Desktop text recovery

Android desktop text | Encrypted reservation and completion survive process loss | Original operation IDs cannot repeat the write and changed payloads conflict | Real device and Windows field verification pending.

## 2026-12-16 — Android desktop receipt verification

Android text recovery | CompanionDesktopTextTest.pendingReceiptSurvivesReconnect | Require original pairing-scoped ID, one synthetic write event and explicit resolution | Physical input and network loss pending.

## 2026-12-17 — Staged Android downloads

Desktop downloads | CompanionDownloadTest.downloadMatchesListedFile | Check listing, Arabic filename with plus sign, 172032 exact bytes and missing file | Physical provider failure and network trials pending.

## 2026-12-29 — Source-only delivery

F4/F5 partial. The [local exporter](FACTORY_SOURCE_DELIVERY_AR.md) accepts a validated Python CLI manifest, obtains explicit approval, records a durable local claim, links a staged ZIP without replacement and checks the published bytes. The source-only ledger has no worker privileges. Independent F3 review, execution isolation, arbitrary project generation, signing, distribution and conversational integration remain separate acceptance work.

## 2026-12-29 — F5 and F6 source-only delivery checkpoint

| Capability | Evidence | Remaining |
| --- | --- | --- |
| F5 offline Python starter ZIP | tests/test_factory_generator.py, tests/test_relay.py and Android StagedDownloadTest cover reviewed delivery, ledger recovery and digest checks before provider writes | Provider readback, broader provenance and executable outputs remain open |
| F6 mobile chat | tests/test_remote_service.py covers Arabic preview, cancellation, fresh consent after service restart and changed archives. CompanionDownloadTest covers transport staging on API 35 | Physical paired device, full task timeline and broader outcome descriptions remain open |

F3 independent review remains mandatory before any generated-code execution. No production acceptance is implied.
