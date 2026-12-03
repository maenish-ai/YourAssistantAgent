# Test report — development branch

Date 2026-11-05; base `fce07d0` plus this branch's changes. These are local results, not GitHub Actions results.

| Check | Result | Evidence / scope |
|---|---|---|
| Full Python suite | Passed | `PYTHONPATH=src python -m pytest -q tests --import-mode=importlib`: **504 passed, 8 skipped, 1 warning**; Linux, mocks and local fixtures included. |
| Bridge/asset/build targeted tests | Passed | 18 passed for bridge transport, mocked extension worker, build separation and asset verification. Does not test an installed real extension. |
| JavaScript syntax | Passed | `node --check browser_extension/background.js`. |
| Workflow syntax | Passed | Both YAML files parsed using PyYAML BaseLoader and contain separate `android` and `build` jobs; GitHub Actions execution not performed. |
| Android Gradle local | Passed | JDK 17, SDK 35: `:app:testDebugUnitTest :app:lintDebug :app:assembleDebug`. 33 JVM/Robolectric tests, lint **0 errors / 21 warnings**, build successful. Some tasks were up to date from the preceding verified local build. |
| Android APK inspection | Passed | `aapt dump badging`: package `ai.maenish.yourassistant`, versionName 1.8.10, versionCode 11. `apksigner verify`: Android Debug signing certificate, not production-signed. Not installed or exercised on a physical phone. |
| Windows build / startup / runtime | Not tested | Environment is Linux; no Windows EXE or installer created, no Windows device. |
| Relay reconnect and transport | Passed / partial | After adding backoff: `tests/test_relay.py tests/test_mobile_server.py tests/test_home_hosting.py`: **36 passed, 3 skipped**. Includes local broker restart/replay tests; does not verify external networks. |
| Device/network/account/performance acceptance | Not tested | No physical Android, Windows host, external relay, real social/GitHub account actions or target 4 GB performance measurements. See `FEATURE_GAP_ANALYSIS.md` for all 15 acceptance scenarios. |

A successful tool call or mock test is not proof of task completion on a real account. Hosted GitHub Actions have run on earlier commits in this branch; the latest recorded Windows and Android runs are listed below. No release has been created, and the current head has no recorded hosted run.

## Cognitive development baseline and first checkpoint

- Baseline source 4940b44, Linux Python 3.12. Launcher self-test and browser worker syntax passed. Existing suite passed 585 and skipped 12 (11 without Tk display, one requiring Windows RichEdit).
- Focused cognitive checkpoint: 132 passed across general navigation, remote routing, remote service and mobile progress. This validates unverified browser dispatch reporting and persistence, deduplication, search and deletion of explicit notes.
- Windows and Android cognitive release artifacts and physical-device tests have not run at this checkpoint.

## Desktop text recovery checkpoint

- Mobile, relay, desktop and remote service regression selection passed 122 tests.
- The restart and interrupted-reservation tests passed. They verify retained outcomes, no duplicate execution after reopening, request conflict detection, pairing scoping, and absence of raw draft bytes in the receipt database.
- Targeted memory tests passed with a synthetic credential rejection case.
- Full Linux regression with Xvfb after the receipt changes passed 600 and skipped one Windows-only RichEdit test. The synthetic credential case was also checked separately.

## Desktop step evidence checkpoint

- Linux focused regression passed 130 tests across remote service, navigation recovery, general computer tools, remote routing and mobile progress.
- New cases exercised an approved multi-step model stub and inspected SQLite before dispatch and after reopening. They also verified that an interrupted record does not run again when inspected and that private sessions exclude checkpoint records.

## Memory, interrupted input and Android build verification

- The focused Linux memory and workflow selection passed 76 tests and skipped one Tk display test. It covers search ranking, correction after reopening the database, duplicate prevention and credential filtering.
- The Linux suite under Xvfb passed 603 tests and skipped the Windows RichEdit case. This run started before the raw Windows input patch. The launcher self-test and browser worker syntax check also exited successfully.
- Android Gradle tasks :app:testDebugUnitTest, :app:lintDebug and :app:assembleDebug succeeded. Gradle XML reports 51 unit tests with no failures, errors or skips. The local debug APK SHA-256 is 9e4050c99c572a36b33e9c54a8970182ba8e48b535512b7d346fdaff007dad61. Physical Android and Windows integration remains unverified.
- After the raw Windows input patch, 60 focused desktop and navigation tests passed. A mocked Windows input API accepted key-down and rejected key-up. The run recorded an unknown outcome and made no second model or input attempt.

## Read-only recovery and audio portability

- 90 focused remote service and computer tests passed. The recovery regression opens the database again, inspects an older run, denies click replay, permits a new window count and verifies that disabled desktop settings or a private chat prevent another read.
- 12 focused voice tests passed, including PCM silence, rounding and signed 16-bit amplitude extremes. All 12 also passed using Python 3.13.5. No microphone was exercised.
- The combined remote and voice selection passed 103 tests, including a simulated Windows inventory proving that previously observed target IDs stay usable after the read-only recheck.
- The replacement RMS matched the previous calculation across 1,000 deterministic 1,600-frame PCM blocks. The voice service also imported with audioop deliberately unavailable.
- Final Linux regression with Xvfb passed 607 tests and skipped the Windows-only RichEdit integration. Launcher self-test and browser worker syntax check passed on the same source revision.

## Paired desktop capability checkpoint

- 114 focused remote service, computer and relay tests passed. The new test separates desktop draft insertion capability from chat dictation and checks the Windows and remote-control conditions.
- Android screen regression covers disabled window selection, files and draft insertion controls alongside enabled draft dictation and command review.
- Android `:app:testDebugUnitTest`, `:app:lintDebug`, and `:app:assembleDebug` succeeded. Gradle reports 52 tests with no failures, errors or skips. Debug APK SHA-256 is 1f26d8f59b410450370cf28dd3b92cf58a6ddf66a835784b28e2e1d1d1a20089.
- The Linux environment cannot produce the repository's supported Windows installer. The build needs Windows for PyInstaller, a packaged EXE startup check, and Inno Setup. Physical pairing, cross-network operation, browser input, and microphone transfer also need an Android device and a Windows desktop session.
- Full Linux regression with Xvfb passed 608 tests and skipped one Windows-only RichEdit case.
- Android `:app:assembleRelease` and its release lint task succeeded without production signing variables. The unsigned APK SHA-256 is e65a4cdb8b61132592328d2737898f1515298157fe87fbb3bdc6ca8e4c19e231. APK verification confirmed the debug artifact uses the Android Debug certificate and the release artifact has no signature. Neither artifact was published or installed on a device.

## Android voice cancellation checkpoint

- Added lifecycle regressions for late microphone permission after disconnect, call recording exclusion from saved activity state, temporary audio deletion, late transcript suppression, and blocking automatic submission of manual dictation.
- These tests use simulated Android APIs. Physical Android audio capture, provider latency and a Windows application consuming real-time audio remain unverified.
- Final Android debug unit tests, debug lint, debug APK and unsigned release APK all succeeded. Gradle reports 58 tests with zero failures or skips.
- APK SHA-256 for this checkpoint: debug 4de910cfba679108511945215e6e3c9c2d64672ca6467aae8f7f08fad6e974d5, unsigned release 2e2ce80b455a4d1b7981515ec16839ce4ece145470c63b8b2e7eea1f2b720834. Python source was unchanged since its recorded 608-test run.

## Quiet-call timeout and audio transport research

- Android debug unit tests, debug lint, debug APK and unsigned release APK succeeded. Gradle reports 60 tests with no failures or skips. The quiet-call regression ran against simulated API 28 and API 35 and verified microphone teardown, local file deletion and absence of a pending upload.
- APK SHA-256: debug 4f12abe71f7364bd052d270cd6842bd17f6a665109e52e0ad8167ce78b350e7d, unsigned release c118c4db68c93a9e10afbfce73c96ec668d4470cdb109fa3240d379d19c3d13c.
- The live audio route is a documented proposal. Physical microphone, Windows capture endpoint, browser delivery and cross-network latency have not been exercised.

## Windows audio route diagnostic

- Five focused Linux tests with a simulated WASAPI backend passed. The stream spy verified the selected endpoint index, stereo PCM payload and no device opened for missing, partial, input-only or ambiguous names.
- Verified CLI help and rejection of execution on Linux. No virtual audio device, physical microphone, browser capture or Windows audio driver was exercised.
- Full Linux regression with Xvfb passed 613 tests and skipped the Windows-only RichEdit integration. Launcher self-test and browser worker syntax check passed.

## Windows duplex audio route diagnostic

- Nine focused audio route tests passed. Duplex fixtures check explicit device IDs, a delayed PCM loop including a short final buffer, missing input rejection, silence and wrong-tone ordering.
- Real WASAPI duplex compatibility, browser microphone selection, and phone-to-Windows latency remain unverified. Android source and build inputs were unchanged at this checkpoint.
- Full Linux regression with Xvfb passed 617 tests and skipped the Windows-only RichEdit integration.

## Direct HTTPS microphone preview

- Focused Linux run passed 15 tests and skipped five Tk display tests. The HTTPS integration uses a real local TLS listener and simulated Windows playback. Tested authorization, framing, maximum length, exact output selection and PCM channel conversion.
- Android tests cover capability-gated microphone controls and idle startup. Actual Android microphone capture and the Windows browser's capture endpoint require hardware validation.
- Android debug unit tests, debug lint, debug APK and unsigned release APK succeeded. Gradle reports 61 tests with no failures or skips.
- APK SHA-256: debug f36ecc3006efeb9567baeef4146cfa713ea7dac7bd778109a8ab0e8ccf7d46db, unsigned release 2cb7132a7134d6b0ad51e7ab251a8c8d96e055bb852f78ed42c51e1349e74c8c.
- Full Linux regression with Xvfb passed 619 tests and skipped the Windows-only RichEdit integration.

## Reviewed procedure checkpoint

- 94 focused remote service and computer tests passed. Regression cases cover approval before save, persistence after reopening the database, per-run approval, cancellation, replay rejection, version review and privacy cleanup.
- Windows access uses a simulated inventory in the new tests. Android source and build inputs were unchanged at this checkpoint.
- Final Linux regression with Xvfb passed 621 tests and skipped one Windows-only RichEdit test. Launcher self-test and browser worker syntax passed. The final procedure regression also confirms an unavailable desktop does not increment the verification count.

## Last verified observation checkpoint

- Migration regression reopens a database with a version 1 reviewed procedure, confirms that its prior counters survive without an invented window count, blocks execution until version 2 review, and verifies that zero windows are recorded as a real observation.
- Retrieval is checked separately from execution. Reading /skills displays saved results without calling Windows inventory. A new procedure version clears old observation data only after owner review.
- Full Linux regression with Xvfb passed 622 tests and skipped the Windows-only RichEdit integration. All three focused reviewed-procedure tests passed independently. Android inputs were unchanged from the last 61-test build.

## Local provider checkpoint

- 70 focused Linux provider and remote service tests passed. The localhost HTTP fixture verified native tool payload shape, disabled proxy use even when HTTP_PROXY is set, absence of Authorization, rejected redirects, and error classification.
- Downloaded the official llama.cpp b12823 CPU asset and checked its published SHA-256. Ran a pinned SmolLM2-135M-Instruct Q4_K_M model on Linux. The readiness probe and both chat and native text completion returned valid responses. Both text entry points answered a synthetic arithmetic prompt correctly. The native entry point ran with the Groq streaming patch installed.
- No model artifact or runtime binary was added to Git. Model tool reliability, Arabic response quality, and Windows resource use were not measured.
- Full Linux regression with Xvfb passed 624 tests and skipped the Windows-only RichEdit integration. Launcher self-test and browser worker syntax passed. Android inputs did not change.

## Local tool selection and approval evaluation

- 71 focused provider, Groq compatibility and remote service tests passed. The companion regression routes through the opt-in local runtime with simulated completion transport and Windows results. It covers no access before approval, rejection of cancelled and repeated approvals, and an unverified model summary.
- The actual SmolLM2-135M-Instruct Q4_K_M model passed the definition question without dispatching a tool. It failed all three tool selection cases by returning no tool call. It is suitable evidence for local text transport and is unverified for Windows tool selection.
- Full Linux regression with Xvfb passed 625 tests and skipped one Windows-only RichEdit test. Android source and build inputs did not change.
- Actual Qwen3-0.6B Q4_K_M via llama.cpp b12823 passed two of four cases. It proposed `list_windows` for English and refrained from using tools for the Arabic definition question. It returned no tool for both Jordanian Arabic inspection requests. The model artifact matched SHA-256 9acfc1e001311f34b4252001b626f2e466d592a42065f66571bff3790d4e1b14.

## Arabic inventory routing

- 132 focused remote service, computer, and navigation tests passed. The two Jordanian Arabic evaluation requests now exercise the normal companion chat route and each dispatches the expected inventory tool exactly once after approval. The app records a returned tool checkpoint and reports the observed names. Tests also verify no standalone inventory dispatch for definition, negated, or compound requests.
- The new fixtures simulate Windows. This checkpoint does not measure broader dialect recognition or physical Windows application inventory.
- Full Linux regression with Xvfb passed 628 tests and skipped the Windows-only RichEdit case. Launcher self-test and browser worker syntax passed. Android build inputs did not change.

## Ordered inventory plans

- 135 focused remote service, desktop and navigation tests passed. Tests read the SQLite ledger through a separate connection before each simulated Windows observation and verify approved ordering, failure dependency skip, and cancellation after the first read.
- The two-step plan uses the read-only Windows inventory path. Physical Windows execution and arbitrary plan resumption remain unverified.
- Full Linux regression with Xvfb passed 631 tests and skipped the Windows-only RichEdit test. Launcher self-test and browser worker syntax passed. Android build inputs did not change.

## Resumed inventory read

- 137 focused remote service, desktop and navigation tests passed. The recovery fixture reopens SQLite after recording the first read, requests a fresh approval and verifies one new read and a linked continuation. Tests reject cancelled and repeated approvals, general task records and private chats.
- Windows tools were simulated. Android source and build inputs did not change.

## Parallel integration baseline

- The preceding resumable-inventory checkpoint finished its Linux regression with 633 passed and one Windows-only RichEdit skip. Launcher self-test and browser worker syntax passed.
- Initial specialist checks reported 44 provider tests, 65 Windows-control tests, 16 browser tests, and 22 voice and hosting tests with five headless Tk skips. The combined suite is tracked separately.

## Parallel checkpoint evidence

- The memory and provenance agent passed 87 focused tests, then eight encrypted backup, SQLite WAL and memory tests. The combined targeted OCR, model evaluation, event epoch and provenance selection passed 18 tests.
- Local Tesseract recognized generated English and Arabic text on Linux. The Arabic smoke used the upstream Arabic language pack in a temporary directory. No application capture, visual semantics or physical device was tested.
- The updated six-case Qwen3-0.6B tool probe passed three cases. English open windows, Arabic definition abstention and English offset 12 passed. Arabic window inventory chose the expected tool with incorrect arguments, and both Arabic application requests proposed no tool. The probe did not execute the tools.
- Android epoch and stop-state checkpoint a9ecc02 passed 39 Python tests and 64 Android tests with no failures or skips. Debug lint and both APK builds passed. Debug APK SHA-256 is `0989874248920666d8a9ec0089e0e3619710a0f48d89b0f5c65dc8b5367fb1c5`. Unsigned release SHA-256 is `a3e4387bcfd9e1c21b7b93bbf2c78e602424a84dda0d9c155abb6372f3b86b9a`.
- The first combined Linux run passed 664 tests and skipped the Windows-only RichEdit case. A clean run after the specialist checkpoints is tracked separately.
- A clean Linux run after provider, privacy, backup, OCR, Windows control, browser and paired event integration passed 671 tests and skipped one Windows-only RichEdit case. Launcher self-test and browser worker syntax passed. The debug APK signing certificate and package identity were checked independently.
- The Android follow-up fc7e305 passed 67 unit tests, debug lint, test-signed debug assembly and unsigned release assembly. It covers disabled approval controls during paging, terminal-page voice response, retained consumed tokens on same-stream replay and immediate catch-up on epoch rebase.
- Final debug APK SHA-256 is `b897d82b93816161cc1d78b7c1eb518c0aced2545e7fa421a519d7f7eeca40e7`. Final unsigned release SHA-256 is `32cd285e14a403da03b9be6e9de4b01de29e8fb16a83b8e7a57474a3081a439f`. No physical Android test was run.

## تحقق تدقيق الأدوات واستئناف المهام

- نجح 92 اختبارًا مستهدفًا لطبقة الأدوات وGroq والنموذج المحلي وخدمة المحادثة. شملت الاختبارات قيمًا خارج الحدود، ونوعًا خاطئًا داخل قائمة، واستدعاء عاد مع رد متوقف أو محجوب.
- نجحت أربعة اختبارات مستهدفة للاستئناف. شملت اتصالين متزامنين بقاعدة SQLite وعزل المحادثة الخاصة فعليًا في جداول السجل.
- مدخلات بناء Android بقيت كما كانت عند اختبار 67 حالة وبناء آخر APK. اختبار Windows الفعلي يحتاج بيئته.
- نجح الفحص الشامل على Linux في 680 اختبارًا. بقي اختبار RichEdit الذي يتطلب Windows. نجح أيضًا الفحص الذاتي للتشغيل وفحص صياغة إضافة المتصفح.

## نتائج الجولة بعد التجديد

- نجح 92 اختبارًا مستهدفًا لسجل الاستئناف والخصوصية وخدمة الهاتف. غطّت النتائج استئناف قراءة انقطعت مرة ثانية، والإيقاف بعد استهلاك الموافقة، ورفض تصحيح فيه بيانات دخول.
- نجح 86 اختبارًا موجّهًا لتحكم Windows على Linux بمحاكاة تغيّر التركيز. يلزم اختبار Windows فعلي لتأكيد سلوك المتصفح.
- نجحت عشرة اختبارات لأداة OCR، وتجربة Tesseract فعلية قرأت النص داخل تحديد المستخدم فقط في صورة اصطناعية.
- نجحت عشرة اختبارات لأداة تقييم النموذج. على llama.cpp وQwen3-0.6B فعليًا نجحت ثلاث حالات من سبع، وأخفق النموذج بإعادة عنوان النافذة المرصود حرفيًا في حالة الأدلة الجديدة. لم تُنفَّذ أدوات Windows في التقييم.
- نجح 68 اختبارًا على Android، وفحص lint وبناء APK التجريبي وAPK الإصدار غير الموقّع. تحققنا من دعم زر الحالة عبر HTTPS مثبت الشهادة ومن بقائه معطلًا عند غياب إعلان الميزة. فحص الهاتف الفعلي لم يُجرَ.
- بصمة SHA-256 للنسخة التجريبية: `4b1c0ccd01f0de59a3631d0813ec24be8fdb5e60e368f763f087d85909146977`. بصمة النسخة غير الموقّعة: `f2f8a64274174f5ade9da1830aaa806c5ca078f2eb46768c55395e8ad73a2b44`.
- نجح فحص Linux الشامل في 705 اختبارات. بقي اختبار RichEdit الذي يتطلب Windows.

## تجهيز البناء من فرع التطوير

- 116 اختبارًا موجّهًا لطلبات الكمبيوتر باللهجة المحكية ومسارات الموافقة.
- 44 اختبارًا لفك ZIP ومسارات الملفات، منها تغيّر المصدر أثناء الاستخراج والإلغاء المبكر وتعارض المجلد الوجهة. اختبارات الملفات أجريت على Linux.
- 19 اختبارًا لمسار الصوت وفحص توافق مخرج WASAPI بمحاكاة محلية. ما زال اختبار الكابل والمتصفح على Windows مطلوبًا.
- تم تحليل ملفي GitHub Actions والتحقق من تفعيل الدفع على فرع التطوير وحصر استعمال أسرار التوقيع بفرع `main`.
- نجح 70 اختبارًا على Android، ونجح فحص lint وبناء النسختين التجريبية وغير الموقّعة. تحقّق اختبار HTTPS محلي مثبت الشهادة من التمييز بين رفض الاقتران وانقطاع مؤقت. تجربة Render من هاتف فعلي ما زالت مطلوبة.
- نجح 714 اختبارًا في الفحص الشامل على Linux. اختبار RichEdit يحتاج Windows. أجاب فحص الصحة العام لوسيط Render برمز 200 وبروتوكول 1. الفحص لا يثبت اقتران هاتف أو بث صوت فعلي.
- التشغيل الأول على GitHub نجح في بناء Android، وتوقف Windows عند اختبارين يفترضان تنسيق مسار Linux وطريقة إغلاق TLS أثناء رفض حمولة زائدة. عدّلنا الاختبارين ليقيسا السلوك نفسه عبر النظامين. بعد التصحيح نجح الاختبار المستهدف على Linux في 15 حالة، وتخطى خمسة اختبارات Tk في البيئة بلا شاشة.

## متابعة عمليات الملفات والصوت

- نجح 121 اختبارًا موجّهًا لواجهة الهاتف وأدوات قراءة الصفحة باستخدام متصفح محاكى. أضفنا حالة توقف أثناء نقل ملف بعد حفظ سجل معلق، وتأكدنا من تسجيل النتيجة غير المؤكدة ومنع إعادة استخدام زر الموافقة.
- نجح 55 اختبارًا موجّهًا للصوت والتفريغ وواجهات التطبيق، وتخطى تشغيلٌ بلا شاشة اختبار عرض واحدًا. شملت الاختبارات رد التفريغ المتأخر بعد الإلغاء.
- نجح 73 اختبارًا موجّهًا على Linux لنقل الملفات واختلاف حالة المصدر أو الوجهة، إضافة إلى مسارات الأدوات. اختبار NTFS الفعلي ما زال مطلوبًا.
- نجح الفحص الشامل في 726 اختبارًا على Linux. بقي اختبار RichEdit لبيئة Windows.

## معاينة الصوت المشفرة والتحقق من النقل

- نجح 125 اختبارًا موجّهًا لمكوّنات الوسيط والخدمة ونقل الملفات. شملت الاختبارات النقل المشفّر لمقطع PCM عبر وسيط محلي، رفض أجزاء ناقصة أو خارج الترتيب، قبول التكرار المطابق، التشغيل مرة واحدة، والإيقاف.
- اختبر أمر التحقق من الملفين وصوله من المحادثة، انتظار الموافقة، وعدم إعادة استعمالها أو تعديل الملفات.
- نجحت 23 حالة لمكوّن الصوت وفحص WASAPI بمحاكاة مخرج الصوت. نجح 74 اختبارًا على Android وفحص lint وبناء النسختين التجريبية وغير الموقّعة. تغطي اختبارات Android ترتيب المقاطع والإلغاء وحدّ حجم التسجيل وتمييز زر المعاينة عن البث المباشر.
- نجح الفحص الشامل على Linux في 741 اختبارًا. بقي اختبار RichEdit الذي يتطلب Windows. نجح الفحص الذاتي للمشغّل وفحص صياغة إضافة المتصفح.

## قراءة الصور واستعادة النسخ الاحتياطية وإيقاف الصوت

- نجح 134 اختبارًا موجّهًا لخدمة الهاتف وقراءة الصور والملفات والصوت والنسخ الاحتياطية. يغطي مسار المحادثة الموافقة والحفاظ على خرج OCR خارج قاعدة المحادثة ورفض صورة تغيّرت بعد المعاينة.
- نجحت أربعة اختبارات للنسخ الاحتياطي بعد آخر تدقيق، منها رفض اختلاف CRC أو تعارض مسارات الأرشيف قبل تغيير الملفات الحية. لا يشمل الفحص محاكاة انقطاع القرص أثناء الاستعادة.
- نجح 25 اختبارًا موجّهًا للصوت بالمحاكاة. Windows الفعلي وAndroid الفعلي لم يُختبرا في هذه الجولة.
- الفحص الشامل على Linux نجح في 751 اختبارًا. تخطّى اختبار RichEdit الذي يتطلب Windows. مدخلات بناء Android لم تتغير.

## إلغاء طلب كتابة قبل التنفيذ

- نجح 40 اختبارًا للاتصال بالهاتف والوسيط. يغطي الاختبار الجديد إرسال طلب كتابة بينما عامل المهام مشغول، وإيقاف Windows، ثم إعادة فتح السجل وإعادة نفس معرّف العملية. ظل الطلب ملغى ولم تُنفّذ أي كتابة.
- نجح الفحص الشامل على Linux في 752 اختبارًا. تخطّى اختبار RichEdit الذي يتطلب Windows.
- نجح Android في 76 اختبارًا وفحص lint وبناء النسخة التجريبية والنسخة غير الموقّعة. تحققت الاختبارات من فصل المعرفات بحسب الاقتران، والاستعلام بعد الإلغاء من دون كتابة، وضرورة إعادة تأكيد الحقل قبل طلب جديد.

## الجرد المحفوظ والبحث المحكي عن الأسعار

- نجح 103 اختبارات موجّهة لخدمة المحادثة والتوجيه. غطّت موافقة مستقلة لحفظ الإجراء وتنفيذه، ومنع الخطوة الثانية عند فشل الأولى، وتسجيل النجاح فقط عند اكتمال الجرد.
- نجح 53 اختبارًا موجّهًا للبحث عن الأسعار وأدوات Windows بالمحاكاة. لم يُختبر شراء فعلي أو تشغيل Windows على جهاز المستخدم.
- نجح الفحص الشامل على Linux في 764 اختبارًا، وتُخطّي اختبار RichEdit الذي يتطلب Windows. مدخلات Android لم تتغير في هذه الجولة.

## جولة القبول بعد 683c817

- نجح 156 اختبارًا موجّهًا للذاكرة والتشفير والاستعادة وخدمة الهاتف. شملت استعادة ملاحظات محمية إلى ملف شخصي آخر، ورفض مفتاح غير مطابق قبل استبدال ملفات الملف الشخصي.
- نجح 21 اختبارًا موجّهًا لخطط القراءة والاستئناف. عاينت الاختبارات الخطوات المحددة، والتحقق من السجل قبل تسجيل نجاح الإجراء، والإيقاف عند سحب إذن التحكم.
- نجح 61 اختبارًا للتوجيه المحكي وأدوات سطح المكتب بالمحاكاة، و19 اختبارًا لجسر المتصفح، و12 اختبارًا لـOCR. شُغّل Tesseract فعليًا على صورة اصطناعية داخل Linux.
- نجح 77 اختبارًا على Android وفحص lint وبناء النسختين التجريبية وغير الموقّعة. لا يتوفر هاتف Android أو جهاز Windows فعلي لهذه الجولة.
- نجح الفحص الشامل على Linux في 801 اختبار، وتخطّى اختبار RichEdit المخصص لـWindows. نجح الفحص الذاتي للمشغّل وفحص صياغة إضافة المتصفح.

## جولة الوكلاء الثلاثة بعد d2083ca

- نجح 170 اختبارًا موجّهًا للتوجيه وخدمة الهاتف، و69 اختبارًا لـWindows بمحاكاة الإدخال والتركيز.
- نجح 78 اختبار Android محليًا، إضافة إلى lint وبناء نسختي Debug وRelease غير الموقّعة.
- اختبارات التركيز والمحادثة والاقتران لا تشغّل Windows وAndroid على أجهزة فعلية.
- نجح 819 اختبارًا في مجموعة Python الشاملة على Linux. تخطّى الاختبار المخصص لـWindows RichEdit.

## متابعة 09671a9

- نجح 835 اختبار Python على Linux، وتخطّى اختبار RichEdit المخصص لـWindows.
- نجح 78 اختبار Android وlint وبناء النسختين المحليتين. لم تُختبر إعادة الاتصال على هاتف فعلي.

## متابعة 862a23c

- نجح 846 اختبار Python على Linux، وتخطّى اختبار RichEdit الخاص بـWindows.
- نجح 192 اختبارًا موجّهًا لأدلة القراءة وخدمة المحادثة، و89 اختبارًا موجّهًا للملفات.
- نجح 81 اختبار Android، وفحص lint، وبناء النسختين المحليتين. اختبارات إلغاء الصوت تحاكي الوسيط والهاتف، ولم تُجر تجربة صوت على أجهزة فعلية.

## متابعة cc15644

- نجح 851 اختبار Python على Linux، وتخطّى اختبار RichEdit المخصص لـWindows. شملت الاختبارات 91 حالة موجّهة للملفات و12 حالة لتشفير الملاحظات والنسخ الاحتياطية وبقايا النص.
- نجح 82 اختبار Android وlint وبناء النسختين المحليتين. اختبار دورة TTS أُجري بالمحاكاة، ولم يُختبر محرك الصوت على هاتف فعلي.

## متابعة de7dd42

- نجح 862 اختبار Python على Linux، وتخطّى اختبار RichEdit الخاص بـWindows.
- نجح 95 اختبارًا موجّهًا لمسارات الملفات و31 اختبارًا موجّهًا لسجل التنفيذ والموافقة.
- نجح 84 اختبار Android وlint وبناء النسختين. حاكت اختبارات الميكروفون قراءات فارغة وقراءة تزامنت مع الإيقاف.

## استئناف 9505491

- نجح 866 اختبارًا على Linux، وتخطّى اختبار RichEdit الخاص بـWindows. نجحت حالات دليل ما بعد إرسال الإجراء وثبات إيصال الكتابة بعد إعادة فتح SQLite.
- نجح 85 اختبار Android وlint وبناء النسختين المحليتين. تحقق اختبار المحاكاة من الاحتفاظ بالإيصال عند غياب الاتصال وتجاهل الرد الذي يخص عملية أخرى.

## متابعة f921284

- نجح 877 اختبار Python على Linux، وتخطّى اختبار RichEdit المخصص لـWindows.
- نجح 87 اختبار Android وفحص lint وبناء النسختين محليًا. لا تشمل النتائج تجربة ميكروفون على هاتف فعلي.

## استئناف 887d077

- نجح الفحص الشامل في 883 حالة على Linux وتخطّى RichEdit. بعد اكتمال تغييرات الاسترجاع نجحت 167 حالة موجّهة للملفات والخدمة.
- نجح 88 اختبار Android وفحص lint وبناء النسختين. الأجهزة الفعلية ما زالت خارج نطاق هذه النتائج.

## استئناف الهدف — `bec8131` — 2026-11-30

- **Windows GitHub Actions:** 948 passed, 3 skipped in 143.36 seconds. Source startup self-test, dependency checks, extension syntax, cloud-only runtime payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 sidecar creation and artifact upload all succeeded.
- **Windows artifact:** `YourAssistantAgent-Windows-Setup-v6.0.0` — [workflow run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46395688263). Authenticode signing was skipped; the installer is unsigned.
- **Android GitHub Actions:** companion tests, lint, build and artifact upload succeeded. **Artifact:** `YourAssistantAgent-Android-Debug-v1.8.10` — [workflow run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46395688394). Release signing was skipped; this is a debug artifact.
- These results validate CI runners, not real-world device acceptance. Windows/Android physical-device pairing, multi-network relay, microphone/voice interruption and browser-extension compatibility remain to be tested on actual devices. Independent security review and whole-database encryption also remain open.


## مخطط القراءة الطبيعي — `2e871f1` — 2026-11-30

- **Windows GitHub Actions:** 980 passed, 2 skipped in 160.46 seconds. Source self-test, dependency checks, browser-extension syntax, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 creation and artifact upload all succeeded.
- **Windows artifact:** `YourAssistantAgent-Windows-Setup-v6.0.0` — [workflow run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46498552836). SHA-256: `b08789bb6903bcdaa1c0cf8bc46f4c19fc00b4a2864131c190c86968fed26da2`. Authenticode signing was skipped; installer remains unsigned.
- **Android GitHub Actions:** `:app:testDebugUnitTest`, `:app:lintDebug`, `:app:assembleDebug` and `:app:assembleRelease` succeeded — [workflow run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46498553027).
- **Android artifacts:** `YourAssistantAgent-Android-Debug-v1.8.10` and `YourAssistantAgent-Android-Unsigned-v1.8.10`. Release signing was skipped; the release artifact is unsigned.
- The new natural-language read-only graph path is covered by Windows regression tests, including 980 passing tests. Model quality, browser foreground behavior and file-area scope still require physical Windows acceptance. Android display, pairing across networks, voice interruption and microphone routing still require a physical phone and Windows host.

## Mixed-action intent guard and fresh CI — `13cca7ec` — 2026-11-30

- A Windows regression on `1a69d39` exposed that `show tabs but don't open a browser` was incorrectly classified as a read-only inventory request.
- The exclusion guard now recognizes English conjunctions followed by `don't`, `do not`, `never`, or `not`. Arabic colloquial positive wording such as `ورجيني الملفات بس` remains eligible.
- Regression tests cover the reported failure plus `and don't`, `but do not`, and `but never`.
- **Windows push CI:** [run 46503941128](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941128) — **980 passed, 2 skipped** in 158.58 seconds. Startup self-test, extension syntax, cloud-only payload checks, PyInstaller packaging, packaged EXE startup, Inno Setup, SHA-256 and artifact upload succeeded.
- **Windows artifact:** [YourAssistantAgent-Windows-Setup-v6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941128/artifacts/15419924170). Uploaded ZIP SHA-256: `331f0213790f4eda0a16c98d28a22f78b4775663fad7132027f3756ce1da1e1f`.
- **Android push CI:** [run 46503941155](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941155) — unit tests, lint, Debug build and unsigned Release build succeeded.
- **Android artifacts:** [Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941155/artifacts/15418578368) and [Unsigned Release](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941155/artifacts/15418788290).
- These are CI results only. The Windows installer is not Authenticode-signed; the Android release APK is unsigned. Neither build is a physical-device acceptance result.

## Browser Bridge bearer authentication — verified checkpoint

- The loopback bridge requires a random per-install token on every GET and POST, in addition to a Chrome/Firefox extension origin. Missing or invalid tokens fail closed.
- The app encrypts the token at rest with a distinct SecurityManager associated-data label. The Facebook settings page can show/copy it and rotate it. Rotation invalidates the previous session and queued commands.
- The extension stores the token in chrome.storage.local, exposes a dedicated options page, and sends the token on /hello, /next-command and /command-result.
- Regression coverage includes encrypted persistence, invalid/corrupt token handling, origin/token rejection, rotation and extension request headers.
- **Windows push CI on b4ed2f7:** 982 passed, 4 skipped in 162.98 seconds. Source self-test, extension syntax, cloud-only payload, PyInstaller, packaged EXE startup, Inno Setup, SHA-256 and artifact upload succeeded.
- **Windows Setup artifact:** [YourAssistantAgent-Windows-Setup-v6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46507772023/artifacts/15422400852). Uploaded ZIP SHA-256: 46a2f2e8b2ba0672127669eaf7b79718202c1e615a2c464f6b3328cc070efeb6.
- **Android push CI:** [run 46507772016](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46507772016) — Gradle unit tests, lint, Debug and unsigned Release builds succeeded.
- **Android artifacts:** [Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46507772016/artifacts/15420764203) and [Unsigned Release](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46507772016/artifacts/15421916269).
- These are CI results only. Windows Setup is not Authenticode-signed and Android Release is unsigned. Physical browser and device acceptance remains open.


## Robolectric mirror and latest PR CI — `e65200f2` — 2026-11-30

- The preceding Android run failed inside Robolectric's runtime SDK artifact fetcher (`MavenArtifactFetcher`), not in an application assertion. The log did not expose a definitive HTTP status, so the exact network cause is not claimed.
- Changed only `robolectric.dependency.repo.url` to Google's Maven Central mirror. No application code or Robolectric version changed.
- **Android PR run:** `:app:testDebugUnitTest`, `:app:lintDebug` and `:app:assembleDebug` passed; Gradle reported `BUILD SUCCESSFUL`. This PR-triggered run uploaded the Debug APK only; it did not execute the unsigned Release branch path.
- **Android Debug artifact:** [run 46517834600 / artifact 15426362675](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834600/artifacts/15426362675). Uploaded ZIP SHA-256: `f64668990d6382667a28fe7832c8a4c741bb7a9df21d8fdcc31ae59e9aa6a8bb`.
- **Windows PR run:** [46517834580](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834580) — **983 passed, 3 skipped** in 167.79 seconds. Source self-test, extension syntax, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload all succeeded.
- **Windows Setup artifact:** [YourAssistantAgent-Windows-Setup-v6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834580/artifacts/15427160009). Uploaded ZIP SHA-256: `72518a67ca3f046b6bbef85125002e660c53c7388e86ec47f9bf9f48386b7714`.
- Windows Setup is unsigned. No physical Windows/Android/browser acceptance was performed by these CI runs.


## Encrypted file-action recovery — d5821d2 — 2026-12-01

- Added authenticated encryption for exact file-action plan arguments. The plaintext task ledger retains only node IDs, allowlisted tool names and dependency metadata.
- Added per-step output evidence: SHA-256 and size for copied/moved files, a bounded digest for extracted directory trees, and directory identity for created folders.
- Added strict resume calculation: completed steps are not replayed, typed folder references to completed folders are rewritten to explicit destinations, changed outputs block recovery, and pending/unknown writes require owner reconciliation before a new preview.
- Added /resume_file_plan ID preview and fresh-approval path. The database checks that the proposed continuation exactly matches the encrypted source plan and allows one continuation per source run.
- Added retention rules: no payload without unlocked SecurityManager and session memory consent; memory disable and private/delete cleanup remove payloads; successful completion clears encrypted payloads in the continuation lineage.
- Windows PR CI: 1,029 passed, 2 skipped in 172.57 seconds. Source startup self-test, browser extension syntax, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload all passed. [Run 46591532508](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532508).
- Windows Setup artifact: [YourAssistantAgent-Windows-Setup-v6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532508/artifacts/15458909364). Uploaded ZIP SHA-256: 058db58b0cd053093a0ef834e7eb601d7621a8980942c85202d2e43c0ffba462. Authenticode signing was skipped.
- Android PR CI: Gradle unit tests, lint and Debug assembly succeeded. [Run 46591532509](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532509). The run uploaded the Debug artifact only; it did not build an unsigned Release APK.
- Android Debug artifact: [YourAssistantAgent-Android-Debug-v1.8.10](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532509/artifacts/15459751088). Uploaded ZIP SHA-256: 42b15df359df2b70375b17896b87cd7b7c206dc27c30367771b0fba21b9acf95.
- These are CI runner results. No physical Windows/Android device, external network or real browser acceptance was performed.


## Service-level resume and encrypted retention — 79a8cba — 2026-12-01

- Added a RemoteAssistant integration test for a stopped file-action graph. It confirms that the preview contains only the unfinished copy operation, owner approval is required, the completed folder is not recreated, and the file reaches the expected destination.
- Successful completion now removes encrypted resume payloads for the completed run and its full source-run lineage. Task metadata remains available without file paths or arguments.
- File-output hashing now opens with O_NOFOLLOW where the platform provides it, compares open-file and path identities before/after hashing, and propagates directory-walk errors instead of accepting partial ZIP-tree evidence.
- Windows PR CI: 1,030 passed, 2 skipped in 147.82 seconds. Packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed. [Run 46592573753](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573753).
- Windows Setup artifact: [YourAssistantAgent-Windows-Setup-v6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573753/artifacts/15459314778). Uploaded ZIP SHA-256: b3b3f50a5f8a2c0aaf0ece5642fd648367dcf1c02e3ad4a23b0c4b64eeb4f84b. Authenticode signing was skipped.
- Android PR CI: unit tests, lint and Debug assembly passed. [Run 46592573756](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573756). Debug artifact [15459643379](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573756/artifacts/15459643379), uploaded ZIP SHA-256: 5f79d21f22934a88a8f3a9abbc54205e87ed66019dcef653fe9b772ddd05bf38.
- These are hosted CI results, not physical-device or production-signing acceptance.


## Latest PR CI — typed file-action dataflow — 2026-12-01 — head `7650790`

- **Windows:** [run 46614887758](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887758) completed successfully: **1,044 passed, 2 skipped** in 178.63 seconds. Source startup self-test, browser extension syntax, cloud-only runtime payload, PyInstaller app folder, packaged EXE startup self-test, Inno Setup compilation, SHA-256 generation and artifact upload all succeeded.
- **Windows Setup artifact:** [artifact 15470047272](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887758/artifacts/15470047272), 53,365,039 bytes zipped artifact. The installer remains unsigned because production signing was not configured for this PR workflow.
- **Android:** [run 46614887743](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887743) completed successfully. Gradle unit tests, `:app:lintDebug` and `:app:assembleDebug` passed; Gradle reported `BUILD SUCCESSFUL` in 52 seconds.
- **Android Debug artifact:** [artifact 15468094869](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887743/artifacts/15468094869), 128,869,622 bytes zipped artifact. This PR workflow produced Debug only; it did not produce a production-signed Release APK.
- These hosted CI results verify the typed file-action fixes and current build path. They do not prove physical Windows/Android pairing, live microphone delivery, real browser behavior, external-network recovery, production signing, whole-database encryption or independent security assurance.


## Android PR Release gate correction — 2026-12-01

Run `46616512139` passed unit tests, lint and Debug assembly. Inspection of its logs showed `GITHUB_REF` was the pull-request merge ref, so the workflow took its Debug-only branch; no Release APK was built. Commit `d773533` now uses `GITHUB_HEAD_REF` for the development PR and enables the unsigned Release artifact upload. Verification is pending a fresh run.


## Latest PR CI — mixed-workflow validation hardening — 2026-12-01 — head `418c201`

- Hardened typed output-reference validation so unhashable model values (arrays and objects) are rejected as invalid node IDs before dictionary lookup. Added regression tests asserting a controlled `ValueError`.
- **Windows:** [run 46623826764](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826764) completed successfully: **1,058 passed, 3 skipped** in 201.59 seconds. Source startup, browser extension syntax, cloud-only runtime payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 generation and artifact upload all succeeded.
- **Windows Setup artifact:** [artifact 15474342407](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826764/artifacts/15474342407). Setup is unsigned.
- **Android:** [run 46623826759](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759) completed successfully. Gradle unit tests, lint, `:app:assembleDebug` and `:app:assembleRelease` passed.
- **Android Debug artifact:** [15473563064](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759/artifacts/15473563064).
- **Android unsigned Release artifact:** [15473877605](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759/artifacts/15473877605).
- Both cleanup jobs succeeded and retained one Windows and one Android run.
- This verifies hosted CI only. The mixed workflow remains a validation-only foundation; unified execution, encrypted mixed-run persistence and safe recovery are still open. No physical device, browser, external-network, production-signing or independent-security acceptance is claimed.


## Latest PR CI — mixed-workflow persistence codecs — 2026-12-01 — head `3a60eb9`

- Added a metadata-only mixed graph encoder, excluding paths and exact write arguments, plus a versioned resume-payload codec for the exact graph and operation-specific output evidence. Added strict evidence validation, tamper rejection and non-sequence input tests.
- **Windows:** [run 46625413579](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413579) completed successfully: **1,067 passed, 3 skipped** in 169.59 seconds. Source startup, browser extension syntax, cloud-only runtime payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 generation and artifact upload all succeeded.
- **Windows Setup artifact:** [15473603978](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413579/artifacts/15473603978). Setup remains unsigned.
- **Android:** [run 46625413664](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664) completed successfully. Gradle unit tests, lint, `:app:assembleDebug` and `:app:assembleRelease` passed.
- **Android Debug artifact:** [15474563636](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664/artifacts/15474563636).
- **Android unsigned Release artifact:** [15474838066](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664/artifacts/15474838066).
- Both cleanup jobs succeeded and retained one Windows and one Android run.
- These codecs are not yet wired to SQLite or an executor. Mixed execution, durable ledger state, cancellation, unknown-write reconciliation and safe resume remain unimplemented. No physical-device, production-signing or independent-security acceptance is claimed.


## Latest PR CI — mixed-workflow SQLite ledger foundation — 2026-12-01 — head `8101933`

- Added dedicated mixed-run ledger methods with redacted metadata, a separate authenticated-encryption AAD namespace, encrypted payload persistence/retrieval, per-write evidence checkpointing, and privacy/memory lifecycle checks.
- **Windows:** [run 46626909996](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626909996) completed successfully: **1,070 passed, 3 skipped** in 197.26 seconds. Source startup, browser extension syntax, cloud-only runtime payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 generation and artifact upload all succeeded.
- **Windows Setup artifact:** [15476851559](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626909996/artifacts/15476851559). Setup remains unsigned.
- **Android:** [run 46626910012](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012) completed successfully. Gradle unit tests, lint, `:app:assembleDebug` and `:app:assembleRelease` passed.
- **Android Debug artifact:** [15476771168](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012/artifacts/15476771168).
- **Android unsigned Release artifact:** [15476975978](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012/artifacts/15476975978).
- Both cleanup jobs succeeded and retained one Windows and one Android run.
- The mixed-run ledger is not yet connected to a service-level planner, preview, approval or executor. Deterministic resume, cancellation and uncertain-write reconciliation remain open. These are hosted CI results only.


## Latest PR CI — mixed-workflow ledger and CI path filtering — 2026-12-01 — head `60b3203`

- Both workflow files now use `paths-ignore` for documentation-only changes, avoiding unnecessary Windows/Android builds while retaining CI for source and workflow changes.
- **Windows:** [run 46628060612](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060612) completed successfully: **1,071 passed, 2 skipped** in 181.65 seconds. Source startup, browser extension syntax, cloud-only runtime payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 generation and artifact upload all succeeded.
- **Windows Setup artifact:** [15479370622](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060612/artifacts/15479370622). Setup remains unsigned.
- **Android:** [run 46628060548](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548) completed successfully. Gradle unit tests, lint, `:app:assembleDebug` and `:app:assembleRelease` passed.
- **Android Debug artifact:** [15479485483](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548/artifacts/15479485483).
- **Android unsigned Release artifact:** [15478205530](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548/artifacts/15478205530).
- Both cleanup jobs succeeded and retained one Windows and one Android run.
- The mixed-workflow ledger remains a persistence foundation only; service-level execution, deterministic continuation, cancellation and uncertain-write reconciliation remain open. No physical-device, production-signing or independent-security acceptance is claimed.


## Latest PR verification after documentation update — 2026-12-01 — head `d86ba70`

- **Windows:** [run 46629104618](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104618) completed successfully: **1,071 passed, 2 skipped** in 173.01 seconds. Source tests, packaged EXE startup, Inno Setup, SHA-256 and upload passed.
- **Windows Setup artifact:** [15478447383](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104618/artifacts/15478447383). Setup remains unsigned.
- **Android:** [run 46629104556](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104556) completed successfully. Unit tests, lint, Debug and unsigned Release assembly passed.
- **Android Debug artifact:** [15479411662](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104556/artifacts/15479411662).
- **Android unsigned Release artifact:** [15479321773](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104556/artifacts/15479321773).
- Both cleanup jobs succeeded and retained one Windows and one Android run.
- Path-filter note: GitHub evaluates PR path filters against the aggregate PR diff. A docs-only commit in this existing code-bearing PR still triggers CI; a docs-only PR/push is the scenario excluded by the configured patterns.


## Latest PR CI — integrated mixed workflow — 2026-12-01 — head 1640262

- Mixed planner, graph validation, preview, explicit approval, durable one-step executor, cancellation, owner reconciliation and fresh-approved /resume_mixed continuation are connected in the service.
- Tests cover preview-before-approval, mixed execution, redacted metadata, resume after a reconciled write without replay, cancellation and access revocation.
- **Windows:** [run 46665712021](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665712021): **1,086 passed, 2 skipped** in 182.55s. Packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed. [Unsigned Setup 15495999580](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665712021/artifacts/15495999580).
- **Android:** [run 46665711981](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981): unit tests, lint, Debug and unsigned Release passed. [Debug 15496234810](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981/artifacts/15496234810) · [Unsigned Release 15497360509](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981/artifacts/15497360509).
- Both cleanup jobs passed; only one Windows and one Android run remain for this head.
- Hosted CI does not establish physical device/browser/network acceptance, whole-database encryption, production signing or independent security review.

## Consolidated local batch — 2026-12-01

Linux / Python 3.13.5, project source from `622f8b6`, isolated HOME/XDG folders and pytest temporary directories. Post-fix test results: shard 0 170 passed; shard 1 218 passed, 2 skipped; shard 2 266 passed; shard 3 221 passed, 10 skipped; shard 4 240 passed. Total **1,115 passed, 12 skipped, 0 failed**. The initial local regression run discovered two failures caused by unauthenticated late key attachment in the recovery test fixtures; explicit migration and matching-key validation resolved them without removing assertions. Launcher source self-test and browser extension syntax passed. This is not Android/Windows build or device acceptance, model-quality certification, or independent security certification.


## Consolidated local verification — 2026-12-02 — Linux / Python 3.13.5

| Test group | Result |
| --- | --- |
| Encrypted SQLite, sessions, owner notes, remanence, chat content, scheduled rules, backup/restore | 48 passed |
| Android mobile server and encrypted desktop receipts | Included in 45-pass mobile/relay group |
| Relay protocol and encrypted replay database | Included in 45-pass mobile/relay group |
| Remote service, approval, recovery and saved-procedure integration | 146 passed |
| File-action graph and encrypted resume behavior | 56 passed |
| Read graph, workflow graph, desktop read evidence, read workflow, inventory continuation and semantic-memory contracts | 97 passed |
| **Targeted total** | **392 passed** |
| **Complete collected suite** | **1,139 passed, 12 skipped, 0 failed across 10 isolated shards (1,151 collected)** |

Launcher `--self-test`, Python `compileall`, browser-extension JavaScript syntax checks and all 1,151 collected pytest cases succeeded in 10 isolated shards. Android Gradle could not run locally because the wrapper distribution host was unreachable and no Android SDK was present. PyInstaller and Inno Setup were also unavailable in this Linux environment. Fresh hosted Windows/Android CI remains required for this local batch.

## Latest consolidated local candidate — 2026-12-02 — Linux / Python 3.13.5

The current local candidate adds encrypted-store concurrency and lock-file hardening plus delayed mobile-worker receipt-store cleanup. Full suite was run in one process using the CI import mode:

```sh
PYTHONPATH=src python -m pytest -q tests --import-mode=importlib --disable-warnings
```

Result: **1,143 passed, 12 skipped, 0 failed** (1,155 collected), exit code 0, 318.40 seconds. `compileall`, `launcher.py --self-test`, browser-extension JavaScript syntax checks and clean-base patch application passed. The local patch reproduces the source tree from base `622f8b6`. This is not a hosted Windows/Android build, physical-device acceptance, semantic-model quality result, production signing or independent security certification. The real embedding evaluator still returns provider errors because no trusted local model server is configured.


## Authenticated database downgrade guard — 2026-12-02 — local Linux

- Focused selection: `tests/test_encrypted_sqlite.py tests/test_chat_content_encryption.py tests/test_backup_memory_snapshot.py` — **77 passed** after adding the external authenticated database marker and fail-closed plaintext downgrade/missing-file handling.
- Additional checks: Python compileall, launcher `--self-test`, browser extension `node --check` for `background.js` and `options.js`, and `git diff --check` all exited 0.
- These results are Linux local source tests. Hosted Windows/Android CI for the exact candidate, physical-device acceptance, real embedding-model evaluation, production signing and independent security review remain outstanding.


## Provider tool-contract hardening — 2026-12-02 — implementation pending hosted CI

The provider boundary now recursively checks the JSON-Schema subset used by advertised tool definitions: nested object properties/required keys/additional properties, array item schemas and bounds, uniqueness, string length/pattern constraints, and numeric bounds. Non-streaming dispatch rejects tool proposals unless the provider explicitly finishes with `tool_calls`. Added regression cases for nested valid/invalid arguments and missing/incomplete completion status; updated the local-provider test server to return protocol-compliant finish reasons. The existing inventory-resume integration tests cover process/database reopen, fresh approval and no replay of completed steps. This change remains **IMPLEMENTED / CI PENDING** until the next hosted Windows and Android workflows pass.


## Exact-head hosted CI and fixture correction — 2026-12-02

For commit `a3a88c09093b272d8f93a88820c7991fd9d0dd83`, Windows run [46910857321](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46910857321) reported **1,176 passed, 2 skipped, 3 failed**. The three failures were fixture compatibility issues: two OpenAI-compatible mocked responses and one local-provider service response contained tool calls but omitted the now-required `finish_reason=tool_calls`. The local service test then observed one request instead of two because the incomplete first response was correctly rejected before dispatch. The runtime completion gate is unchanged; all three fixtures have been updated to return protocol-compliant completion reasons. Android run [46910857385](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46910857385) passed and uploaded Debug and unsigned Release artifacts. Windows packaging was skipped after the test failure. The correction commit's exact-head CI remains pending.

## Long-running file-write cancellation — 2026-12-02 — commit `800da7b`

New regression coverage has been added for stopping a staged copy before atomic publication, preserving both source and destination when a move is stopped after destination publication, and retaining an unresolved write when cancellation interrupts output-evidence hashing. These tests are committed as source changes but have not yet been executed by hosted Windows CI; no new pass count is claimed.

## Legacy file-action cancellation regressions — 2026-12-02 — commit `a14f9c9`

Added legacy executor regressions for cancellation before atomic copy publication and cancellation during output-evidence hashing. The earlier mixed-workflow tests cover the corresponding paths and the move-after-publication ambiguity rule. These are test additions only; no new execution result or pass count is claimed.

## Semantic-memory consent regressions — 2026-12-02 — commit `b7b290a`

Added parameterized cases proving malformed consent values never reach the local embedding provider, plus a positive boolean-true case. These tests are committed but have not yet been run in hosted CI; no pass count is claimed.

## Shared memory consent regressions — 2026-12-02 — commit `c600341`

Added regression coverage to both lexical and embedding-based memory retrieval for malformed consent flags, including truthy strings and unexpected numeric values. Positive boolean-true cases are also covered. These tests have not yet been executed by hosted CI; no new pass count is claimed.

## Same-chat memory context regressions — 2026-12-02 — commit `c663bc1`

Added integration coverage proving that relevant owner notes from the active chat enter bounded context, unrelated notes are excluded, other chats' notes are not loaded, and disabling memory removes the context. A mocked opt-in semantic ranker path is also covered. These tests have not yet run in hosted CI; real embedding-model relevance is unverified.


## Same-chat owner-note context integration — 2026-12-02 — commit `c663bc1`

Added tests for retrieving relevant owner notes from the active chat only, excluding unrelated notes and notes from other sessions, respecting the chat memory-disabled switch, and preferring the explicitly configured semantic ranker when available. The lexical fallback remains local. These tests are committed but have not been executed on the current head; real embedding-model relevance is not verified.


## Current-head hosted CI status — 2026-12-02 — `5874955`

The current head contains new file-cancellation and memory-context regressions, but no hosted test run is recorded for it. The last Windows run `46910857321` on parent `a3a88c0` reported 1,176 passed, 2 skipped and 3 provider-mock failures; the corresponding fixtures were corrected in later commits. Android run `46910857385` on the same parent passed and uploaded Debug and unsigned Release APKs. These historical results do not verify the current head. No current pass count is claimed.


## Owner-note JSON framing regression — 2026-12-02 — commit `5874955`

The same-chat context test now asserts the exact JSON-array framing of retrieved owner-note content. This is source-level regression coverage only; it has not run on the current hosted CI head.

## Latest hosted Windows and Android results — 2026-12-02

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


## Exact-main CI after PR #2 merge — 2026-12-03 — `161c54d1c5179019af2f8cd31f9a25d069ae31c4`

- Windows [run 47057725823](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725823): **1,218 passed, 2 skipped, 0 failed** in 233.22 seconds. Startup self-test, extension syntax, lexical-memory acceptance step, PyInstaller app-folder build, packaged EXE startup, Inno Setup, SHA-256 generation and artifact upload all passed.
- Windows artifact ID `15695896288`, 55,184,486 bytes; uploaded archive SHA-256 `f9a64f91457290a088cb2549b12e5d6cd90be09cdde4d7e9d0f165114a35af7c`. Signing was not performed; logs explicitly say no code-signing certificate is configured.
- Android [run 47057725909](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725909): Gradle `BUILD SUCCESSFUL` in 2m 7s; unit-test task, lint and Debug build passed. API 35 emulator booted, installed the APK and launched MainActivity successfully.
- The Android main workflow did not build or upload a signed Release artifact; signed and unsigned Release upload steps were skipped. Do not infer Release signing from the Debug build.
- Security checks in the Windows workflow passed: pip-audit reported no known vulnerabilities, Bandit reported no issues, Python compileall and actionlint passed.
- These are hosted CI results on the exact main merge commit. They are not local source-test, physical-device, real model-quality, live relay, independent security-review or production-signing evidence.
