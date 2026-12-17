# ملخص التقدم بالعربي

نكمل على فرع `codex/cognitive-development`. بدأت هذه الجولة من الحفظ المحلي `c608606`. التعديل الشخصي على `render.yaml` بقي خارج الحفظ.

- أصبحت طبقة الذكاء تتحقق من نوع وقيمة معاملات الأداة قبل تسليمها للتنفيذ. تشمل الفحوص الأعداد ضمن الحدود، والخيارات المسموحة، ونوع عناصر القوائم.
- إذا أعاد النموذج استدعاء أداة مع حالة صريحة تدل على توقف الرد أو حجبه، يرفض التطبيق الاستدعاء. بقيت الموافقة على الإجراءات شرطًا مستقلًا.
- تحققت اختبارات SQLite من أن طلبين متزامنين ينشئان سجل متابعة واحدًا، وأن الخصوصية تزيل سجل المحادثة ومتابعاته مع الحفاظ على سجلات المحادثات الأخرى.
- ما زال تثبيت نسخة Windows وتجربة الهاتف والكمبيوتر خارج شبكة البيت بحاجة إلى أجهزة فعلية. ستستمر ملاحظات الجولات الجديدة بالعربي.

---

# Codex progress

## Phase 0 — initial source audit

- Baseline revision 4940b44. Dedicated local branch codex/cognitive-development.
- Inspected application entry points, model runtime, tool routing, browser and desktop boundaries, Android permissions, memory storage, encryption and build definitions.
- Created the specification, architecture, roadmap, acceptance matrix and decision log.
- Existing local render.yaml edit predates this goal and is excluded from milestones.
- Baseline launcher self-test and browser worker syntax passed. Linux Python baseline passed 585 tests and skipped 12 (11 display-dependent and 1 Windows RichEdit).
- Next task is a small structured verification and context improvement through the existing remote assistant entry point.

## Phase 1 and Phase 2 — verified direct outcomes and explicit notes

- Desktop direct operations can report explicit outcome states to RemoteAssistant. Browser dispatch does not count as verified navigation. List results and completed ZIP extraction have stronger evidence. The legacy model loop still uses its existing result handling.
- Explicit owner notes now deduplicate in a SQLite write transaction and preserve the original source session. The paired phone supports normalized substring search with /memory followed by text. Existing consent, private-session and deletion boundaries remain in use.
- Changed remote/desktop_agent.py, remote/service.py, storage/db.py, test_general_navigation.py and test_remote_service.py.
- Passed 132 focused Python tests covering navigation, phone routing, approvals, note deduplication, search, reopen and deletion.
- Security review kept the existing approvals intact and left browser outcomes unverified when only dispatch is known. No passwords or model reasoning were added to persisted evidence.
- Next work: structured outcomes in the model path, provider verification, and durable task receipts with safe reconciliation after interruption. Remaining memory work includes ranked retrieval, correction, and reviewed episodic and procedural records.

## Phase 3 — durable desktop text receipts

- Before writing to a window or editor, reserve the operation in a local SQLite receipt scoped to the pairing. An exact replay returns the previous operation ID, and changed input under the same ID returns a conflict.
- An interrupted reservation remains unknown after reopening. It is never an instruction to try writing again. Completed verification is still available to the phone after restarting the Windows API.
- The database stores operation IDs, keyed fingerprints and terminal states. It does not store draft text or detailed error messages. The app creates the receipt database beside the existing internal inbox and leaves the existing chat database unchanged.
- Strengthened explicit-note checks for common credential formats and credentialed URLs.
- Passed 122 focused Python tests for mobile, relay, desktop control and remote service. Both restart and interruption receipt regressions passed, as did the focused memory privacy tests.
- This is a checkpoint for one non-idempotent operation. General goal records, dependencies and multi-step recovery remain open.
- Next task is extending durable evidence to approved multi-step plans while keeping uncertain side effects out of automatic retries.
- Full Linux regression with Xvfb after the receipt changes passed 600 tests. One Windows-only RichEdit test skipped.

## Phase 3 checkpoint — step-level evidence for model-driven desktop tasks

- Approved phone desktop runs now checkpoint the tool name and ordinal before dispatch. A returned result, rejection or explicitly ambiguous action records a corresponding state. A run without a terminal record remains inspectable via /task_status and is not resumed by that command.
- Model wording alone no longer marks a returned action as verified. Direct-tool evidence retains its separate contract.
- Privacy: checkpoint rows omit instructions, tool arguments, model reasoning, paths and error details. Private sessions do not create rows, and converting a session to private or deleting it removes its checkpoint rows.
- Modified storage/db.py, remote/service.py, remote/desktop_agent.py and test_remote_service.py. Focused Linux regression passed 130 tests. The tests cover pre-dispatch recording, inspection after reopening SQLite, private-session cleanup, and interrupted status without execution.
- Remaining: reusable plan definitions, dependency scheduling and explicit safe resume. Next work is ranked memory retrieval and correction, then verified plan recovery.

## Memory correction and ambiguous Windows input

- Owners can correct an explicitly saved note by ID with /correct_note ID TEXT. The update keeps the ID and checks the new content using the existing consent, private-session and credential filters.
- Explicit note search prioritizes the normalized query phrase, then the number of matching query terms.
- Raw Windows Unicode input and mouse clicks report unknown outcome when initial input was accepted and a later input event failed. Unknown outcomes stop the model tool loop and remain visible in the desktop checkpoint.
- Android debug tests, lint and assembly succeeded locally. Voice transfer, pairing and end-to-end Windows input still require physical-device verification.

## Phase 3 checkpoint — explicit read-only recovery

- /task_status accepts a task ID, so a newer task does not hide an interrupted run in the same conversation.
- /recheck_task ID STEP performs a fresh window inventory for a recorded list_windows step. The reply contains only the count. It preserves the original checkpoint and existing Windows target IDs.
- Recovery uses the desktop-enabled guard and conversation privacy check. Clicks, typing and other steps require independent inspection. Dependency-based plan recovery remains open.

## Phase 5 checkpoint — microphone level calculation

- Removed the voice service import of audioop, which was removed from Python 3.13. Native signed 16-bit capture continues to use integer RMS and the existing speech detection thresholds.
- Verified the calculation against fixed PCM fixtures. The capture and Groq transcription path still requires microphone testing on Windows.

## Phase 4 checkpoint — paired capability discovery

- Windows advertises desktop draft insertion in the authenticated capabilities response separately from chat dictation. Android uses this response when opening the desktop and disables unavailable draft insertion, window selection and file access controls.
- Older responses that omit desktop text or window support retain the existing desktop behavior. Draft dictation and review remain available for an editable draft.
- The desktop dictation button identifies its output as a text draft. Streaming the phone microphone to a Windows application still requires a separate capture, transport and Windows audio input path.

## Phase 5 checkpoint — Android voice cancellation

- Ending a call drops its transcript correlation ID, clears the local upload file, and suppresses late replies. Call recordings are excluded from activity state restoration. A regular manually requested dictation can still recover its editable transcript after same-pairing reconnect.
- A microphone permission response is tied to the outstanding draft or call request. Explicit stop or disconnect clears the recording request, so approval arriving later cannot start the microphone.
- Entering call mode is blocked while manual dictation is recording, waiting for permission or awaiting a transcript. This keeps the manually requested transcript in the review path.
- Cancellation discards results on the phone. Audio already received by the companion or its transcription provider can still be processed upstream. Desktop microphone streaming remains open.

## Phase 5 checkpoint — quiet call timeout and Windows audio path

- Voice calls discard a still-silent recording after 12 seconds and stop the local microphone. A turn with detected speech keeps the existing upload behavior.
- MediaRecorder callbacks for released recorders are ignored, so an earlier recording cannot stop a newer one.
- Validated the proposed live path against primary Android, Windows and WebRTC documentation. Windows still needs a browser-visible capture endpoint and an end-to-end device test. No live transport or driver was added in this checkpoint.

## Phase 5 checkpoint — Windows audio route diagnostic

- Added a checkout diagnostic that enumerates WASAPI playback endpoints and plays a short generated tone on one exact, uniquely named output. It does not use the default device if the selected cable is missing or ambiguous.
- Automated fixtures exercise selection across host APIs and rejection of missing, partial and duplicated names. Running the Windows diagnostic against a virtual cable and the matching browser microphone remains a physical-device acceptance check.

## Phase 5 checkpoint — verify a selected Windows capture endpoint

- The optional audio diagnostic input argument explicitly opens the paired cable capture endpoint and verifies two generated tones in order. The bounded probe uses neither storage nor network and preserves output-only operation.
- The simulated duplex stream verifies a delayed stereo-to-mono loop, silence rejection, wrong-order rejection and no fallback when the requested capture device is missing. The installed cable and Windows browser still require a real-device test.

## Phase 5 checkpoint — bounded direct HTTPS microphone preview

- Android can explicitly start or stop a ten-second microphone preview from the desktop screen when the direct HTTPS companion advertises support. Opening the screen does not start capture. Backgrounding closes the preview.
- An opt-in Windows companion accepts authenticated, bounded mono PCM and plays it through one explicitly selected WASAPI output. The request stays in memory, is independent from the dictation queue and cannot switch to a default device.
- A local HTTPS integration test uses a simulated WASAPI device and verifies authorization, malformed and oversized input rejection, stereo conversion and absence of audio files. A cancellation regression verifies a block read after stop is discarded.
- Remaining: physical Android to Windows and browser detection, virtual cable formats, measured latency, and relay transport.

## Phase 6 checkpoint — owner-reviewed reusable procedure

- Added an explicitly reviewed, versioned Windows window-count procedure scoped to the current chat and gated by learning, chat memory and desktop settings.
- A saved procedure offers a fresh one-time approval for every execution. Version changes require review again. The persistence layer retains only successful-run count and the last verified time alongside the definition key and version.
- Making the chat private or deleting it removes the saved procedure and its evidence. An outstanding approval is checked again before execution. Model-generated procedures, parameterized tools and reusable dependency plans remain open.

## Phases 2 and 6 checkpoint — retrieve the last verified observation

- Version 2 of the reviewed window-count procedure records the last observed count and UTC time after a successful observation. Calling /skills shows the saved evidence without contacting Windows.
- Existing version 1 records retain run count and timestamp without an invented result. Owners must review version 2 before it can save the observation. Failed runs preserve the previous evidence.
- The saved record contains only the count and operational metadata. Privacy and deletion use the existing procedure lifecycle.

## Phase 1 checkpoint — opt-in local model

- The model runtime uses an explicitly configured loopback OpenAI-compatible provider when YAA_LOCAL_MODEL is set. Groq remains the default. The Groq streaming patch delegates local requests to the non-streaming local runtime.
- The local provider verifies a real response before marking itself ready and rejects redirects. It sends no cloud credentials and does not fall back to Groq on an error.
- Linux real-inference smoke passed for readiness and both text completion entry points with llama.cpp b12823 and SmolLM2-135M-Instruct Q4_K_M. Tool-call protocol tests use a simulated model response. Tools with a real local model and Windows performance remain unverified.

## Phases 1 and 7 checkpoint — local tool selection and approval evaluation

- Added a reproducible tool-selection evaluation for English and Jordanian Arabic prompts. The evaluation sends synthetic inputs to the configured loopback model and validates its proposed tool and arguments without opening Windows resources.
- Added a companion regression that verifies no local model request or desktop observation occurs before approval, denial consumes approval, and a fresh approval dispatches once. A model summary remains unverified after the tool return.

## Phase 1 checkpoint — Jordanian Arabic inventory requests

- Recognize standalone Jordanian Arabic requests for open windows and installed applications. After the owner approves a read-only preview, Windows tool results are returned directly.
- Application inventory reports observed Start menu shortcut names and marks pagination or a truncated scan. A definition question does not open a desktop approval. Compound commands remain with the existing reviewed planner.
- Both previously missed Arabic prompts now pass a companion regression through actual routing and approval using simulated Windows evidence. The language model evaluation remains available for separate model selection.

## Phase 3 checkpoint — approved ordered inventory plan

- An explicit request joining open window and installed application inventory previews both reads in order. The second read depends on successful completion of the first.
- The chat ledger shows both planned steps before the first observation, and records dependency skips after failure or cancellation. If the first read succeeded before cancellation, its output stays visible.
- Successful, failed, and cancelled sequences pass regression through the companion approval entry point with simulated Windows tools. General dependency scheduling and automatic resumption are still open.

## Phase 3 checkpoint — approved continuation of an unfinished inventory plan

- Inventory plans now save their type and both planned steps together before dispatch. The migration preserves older desktop task records as general runs.
- /resume_inventory ID can preview the unfinished second read when the first read returned and the source execution ended or was interrupted. Approval creates one SQLite-linked continuation and leaves the prior step evidence readable.
- Regression evidence covers recovery after reopening SQLite, fresh approval, no replay of the first read, rejection of general runs, and revocation when a chat becomes private.
- General plans with parameters and write reconciliation remain outside this continuation path.

## Parallel engineering kickoff

- Continued from local checkpoint 9093991. The prior Render plan edit remains outside the development commits.
- Started six native specialist agents with scoped file ownership under the root orchestrator. See the assignment record and dependency graph for the live integration batch.

## Parallel engineering integration

- Integrated defensive checks across model providers, memory, Windows input, browser worker and audio in 55ecebb.
- Integrated consistent encrypted backup snapshots, optional local OCR, model evaluation, performance probe and platform acceptance instructions in 0980ce1.
- Android event stream restart recognition and stale stop response guard were verified and committed in a9ecc02. The epoch is optional for old clients. A legacy companion fallback reads a fresh snapshot over the existing paired connection.
- Physical Windows, Android, browser and relay acceptance remains outstanding. Qwen3-0.6B passed three of six synthetic tool cases, so broader Arabic model reliability remains open.
- Cross-review identified an intermediate-page approval presentation issue. Android checkpoint fc7e305 locks approvals until event catch-up completes, retains consumed tokens for the same event stream and handles rebased cursors promptly. The final Android build passed 67 unit tests and lint.

## بعد تجديد الاستخدام

- عاد الوكلاء الستة إلى العمل. اكتملت أعمال الذاكرة وWindows والصورة والتقييم، وراجع وكيل الأمان مسار الاستئناف. بقي التحقق النهائي من زر حالة المهمة على Android قيد التنفيذ.
- يمكن إعادة طلب خطوة الجرد التي انقطعت داخل سجل متابعة، بموافقة جديدة ومن دون تكرار خطوة جرد مكتملة. عالجنا سباق الإيقاف بين الموافقة وبداية القراءة.
- ترفض قاعدة الذاكرة صيغًا معروفة لمفاتيح وبيانات دخول عند الحفظ أو التصحيح. الفحص يخص الكتابة الجديدة ولا يسترجع الأسرار القديمة أو يفحصها.
- اختصارات المتصفح تتحقق من النافذة النشطة قبل إرسال المفاتيح. أداة القراءة البصرية المحلية تدعم تحديد جزء من الصورة اختاره المستخدم.
- اكتمل زر «حالة آخر مهمة» على Android. يتفعّل إذا أعلن الكمبيوتر دعمه، وينقل المستخدم إلى سجل المحادثة مع إبقاء المسودة والموافقة الحالية.

## تجهيز فرع البناء على GitHub

- وسّعنا فهم طلبات عرض النوافذ والبرامج بأمثلة محكية. تشترط المعاينة موافقة المستخدم قبل قراءة بيانات الكمبيوتر.
- فكّ ZIP يعيد التحقق من ملف المصدر قبل اعتماد نتيجة الاستخراج. يتوقف عند الإلغاء ويحافظ على المجلد الموجود مسبقًا.
- فحص الصوت المحلي يفتح مخرج WASAPI المحدد بالإعدادات نفسها المستخدمة في البث التجريبي. تشغيل الصوت المباشر عبر وسيط Render يحتاج مسار نقل مخصصًا، لأن الوسيط الحالي يعالج الطلب والرد ورفع التسجيلات المكتملة.
- جهزنا بناء Windows وAndroid تلقائيًا عند رفع فرع `codex/cognitive-development`. البناء على هذا الفرع لا يستخدم مفاتيح توقيع الإنتاج.
- يفصل تطبيق Android الآن رفض الاقتران النهائي عن الانقطاع المؤقت، ويعرض إجراء إعادة الاقتران بدل إعادة المحاولة بلا نهاية. نجح بناء Android المحلي واختباراته.

## متابعة سجل عمليات الملفات والصوت

- يسجّل تطبيق Windows نقل الملف إلى الاسترداد أو إرجاعه في سجل المهام قبل التنفيذ. يظهر الرفض المؤكد أو النتيجة غير المؤكدة بحسب ما حدث. لا يعيد السجل تنفيذ الكتابة باسم الاستئناف.
- يفحص نقل الملف النسخة المنشورة قبل محاولة حذف الأصل. إذا تغيّر المصدر أو تعذر التحقق من الوجهة، يبقى المطلوب مراجعة المسارين.
- تجاهلنا رد تفريغ التسجيل الملغى حتى بعد بدء تسجيل آخر. الطلب الذي وصل للمزوّد قد يظل قيد المعالجة.
- أضفنا ثلاث صيغ محكية لقراءة الصفحة الحالية بعد موافقة المستخدم. قراءة الصوت المباشر عبر Render وتجربة أجهزة فعلية ما زالتا مفتوحتين.

## معاينة صوت الوسيط والتحقق من النقل

- أضفنا معاينة صوت قصيرة عبر قناة الإقران المشفّرة. يحتفظ الكمبيوتر بالمقطع في الذاكرة ويشغّله بعد اكتمال النقل على مخرج WASAPI مُسمّى صراحةً. الميزة معطلة ما لم يختَر صاحب الكمبيوتر تفعيلها.
- أضفنا أمر `/verify_move` لقراءة المصدر والوجهة بعد موافقة جديدة. إذا تغيّر أي ملف أثناء القراءة تظهر نتيجة غير مؤكدة. لا تُحذف أو تُنسخ ملفات في هذا الأمر.
- اختبارات الوسيط تستخدم وسيط محلي ومخرج WASAPI محاكى. يلزم هاتف وWindows فعليان لاختبار وصول الصوت إلى ChatGPT عبر Render.

## إدخال قراءة الصورة في التطبيق وتحسين حماية الملفات

- أمر `/read_image` يقرأ نص ملف PNG أو JPEG داخل مشاركة Windows بعد معاينة وموافقة. يعيد فحص هوية الملف، ويتجاهل نتيجة القراءة بعد الإيقاف أو تبدّل المحادثة.
- يفرض نسخ الملفات حد الحجم أثناء القراءة، ويرفض نشر نسخة إذا تغيّر المصدر. فحص الصوت يوقف الطلب الملغى قبل الاستعلام عن أجهزة الصوت.
- استعادة النسخة الاحتياطية تتحقق من المسارات وسلامة الأرشيف قبل الكتابة، ثم تنقل البيانات مباشرة إلى مجلدات التطبيق لتجنب نسخة إضافية غير مشفّرة في مجلد النظام المؤقت. قاعدة SQLite الحية ما زالت تحتاج تشفيرًا منفصلًا.

## معرفة نتيجة طلب الكتابة بعد إعادة التشغيل

- عند إيقاف ربط Windows بشكل طبيعي، يسجل التطبيق طلبات الكتابة التي ما زالت بالطابور كملغاة قبل التنفيذ. تبقى هذه النتيجة محفوظة بعد إعادة التشغيل، وإعادة نفس المعرّف لا تنفذ كتابة ثانية.
- الكتابة التي بدأت ثم انقطع الاتصال قبل تأكيد نتيجتها تبقى غير مؤكدة. المعاينة المرئية ومراجعة المستخدم تسبقان محاولة جديدة.
- Android يحفظ معرّف طلب الكتابة المعلّق بحسب الاقتران، ويستعلم عن حالته بعد إعادة فتح الشاشة. لا يحفظ نص المسودة في سجل المعرفات. نتيجة الإلغاء تُبقي المسودة إن كانت معروضة، وتتطلب تأكيد الحقل قبل إرسال جديد.

## إجراء جرد محفوظ وتوسيع لغة البحث عن الأسعار

- أضفنا إجراء `inventory` بإصدار ثابت وموافقة منفصلة للحفظ والتشغيل. يسجّل الجرد كل خطوة، ويزيد عداد النجاح عند اكتمال القراءتين. يستفيد سجلّه من استئناف القراءة المحدود الموجود.
- وسّعنا فهم عبارات البحث المحكية مثل «شوفلي قديش سعر» مع الحفاظ على اسم المنتج. يوضح التطبيق أن فتح نتائج البحث لا يؤكد السعر أو التوصيل. القرارات المالية تبقى للمستخدم.

## سحب الإذن أثناء معاينة صوت الهاتف

- يتحقق اتصال HTTPS المباشر ومسار معاينة الوسيط من استمرار إذن التحكم أثناء كتابة الصوت إلى مخرج WASAPI. عند ملاحظة سحب الإذن، يمتنع التطبيق عن كتابة الدفعة التالية ويحاول إلغاء الصوت المخزّن في طابور المخرج. تبقى استجابة مشغّل Windows الفعلية بحاجة إلى قياس.
- اختبرنا تعطيل التحكم أثناء الكتابة في المسارين بمخرج صوت محاكى. ردّ مسار الصحة العام لخادم Render ببروتوكول 1. تجربة وصول الصوت إلى تطبيق مفتوح على Windows عبر شبكتين ما زالت مطلوبة.


## فهم البحث وحالة الملاحظات

- يفهم التوجيه صيغ البحث الصريحة على الإنترنت باللهجة المحكية، ويحافظ على كتابة عبارة البحث. الأوامر المركّبة تبقى ضمن التخطيط والمراجعة.
- إعادة طلب حفظ ملاحظة معلّقة تعيد رقمها السابق وتبقيها معلّقة. لا يتيح تصحيح ملاحظة إنشاء نسخة مطابقة لملاحظة معلّقة.

## جولة القبول بعد 683c817

- أضفنا `/read_plan windows apps` لترتيب قراءتين إلى ثماني قراءات مسموحة. يحفظ التطبيق تعريف الخطوات وحالاتها قبل وبعد القراءة. معاينة `/resume_inventory` تعرض الجزء المتبقي وتطلب موافقة جديدة بعد انقطاع السجل. تعطيل التحكم أثناء التنفيذ يوقف القراءات اللاحقة.
- يمكن حفظ الإصدار الأول باستخدام `/save_skill read_plan` وتشغيل ترتيب محدد مثل `/run_skill read_plan apps windows` بعد موافقة مستقلة. يعرض `/skills` وقت آخر تنفيذ متحقق من سجل مكتمل.
- وسّعنا فهم صيغ فتح المواقع باللهجة الأردنية. أضفنا فتح إعدادات Wi-Fi في الهاتف بنقرة مباشرة من شاشة الاقتران.
- يستبعد OCR نصًا مخفيًا بالشفافية. يقبل جسر المتصفح نتيجة واحدة للأمر بعد تسليمه وقبل انقضاء مهلة التنفيذ.
- فحص الكتابة بعد إيقاف Android وإعادة فتحه موثق للاختبار الفعلي. بيئة التطوير الحالية Linux ولم تُستخدم فيها أجهزة Windows وهاتف Android فعليان.
- يشفّر التطبيق محتوى ملاحظات المالك داخل SQLite بمفتاح فتح التطبيق، ويرحّل الملاحظات الموجودة. لا تُنسخ ردود عرض الملاحظات إلى سجل المحادثة. أُضيف فحص توافق مفتاح الملاحظات عند الاستعادة، مع تغطية حالة اشتراك مجلدي الإعدادات والبيانات.
- هذه حماية لمحتوى الملاحظات. الرسائل ومحتوى الجداول الأخرى وآثار النص القديم في ملفات SQLite أو الأرشيفات السابقة تبقى خارج نطاقها. الاستعادة المحمولة تعيد إعدادات الحماية الأصلية وتحتاج إعادة تشغيل التطبيق.

## متابعة d2083ca بثلاثة وكلاء

- يفهم الجرد المحكي سلاسل صريحة تصل إلى ثماني قراءات، ويشارك أمر القراءة الصريح نفس التنفيذ بعد موافقة. أسماء النوافذ الناتجة لا تُنسخ إلى سجل المحادثة.
- أضفنا صيغ «اقرألي هالصفحة» و«شو مكتوب بهالصفحة». الطلبات المختلطة تبقى على مسار المراجعة الحالي.
- يحرس إدخال رابط المتصفح مقابض النوافذ عبر خطوات الإدخال، ويتوقف إذا تغيّر التركيز. يعيد Android تطبيق إمكانات Windows المصرّح بها بعد إعادة تشغيله.

## متابعة أخطاء التنفيذ العام

عند اعتراض استثناء بعد إنشاء سجل مهمة Windows، تُحفظ حالة «النتيجة غير مؤكدة» ويصل التنبيه نفسه للهاتف. يبقى آخر إجراء معلق قابلًا للمراجعة في السجل، ويظل استئناف إجراءات الكتابة خارج هذا المسار.

## متابعة 09671a9 بثلاثة وكلاء

- أضفنا صيغًا أردنية لطلب قائمة النوافذ المفتوحة والبرامج المثبّتة. تبقى كل قراءة ضمن مسار الموافقة.
- يتحقق الجرد من استمرار الإذن المناسب قبل كل خطوة، ويحتفظ بحالات الخطوات دون إعادة قراءة ما اكتمل.
- يوضح فحص النقل عندما يشير المساران إلى الملف نفسه. إعادة الاتصال في Android تستخدم الإقران المحفوظ، وتتطلب بيانات المسودة نقرة اتصال أو مسحًا صريحًا.

## متابعة 862a23c

- يظل فشل قراءة أداة الكمبيوتر في سجل المهمة حتى تنجح إعادة القراءة المطابقة. لا يمكن لجواب النموذج وحده إثبات قراءة تعذّرت.
- يعيد النسخ فحص مسار المصدر قبل نشر الوجهة. إسقاط نتيجة فحص الملفات بعد الإيقاف أو تبدّل الجلسة يمنع وصول نتيجة قديمة للمحادثة.
- إيقاف معاينة الصوت في Android يوقف التسجيل محليًا ويترك للطلب الجاري فرصة الحصول على المعرّف الذي يحتاجه إلغاء المعاينة على Windows.

## متابعة cc15644

- فعّلنا مسح سجلات SQLite عند إعادة كتابة الصفحات ومحاولة تفريغ WAL بعد ترحيل ملاحظات المالك. القارئ النشط قد يبقي الصفحات السابقة مؤقتًا.
- يتحقق التطبيق من هوية الوجهة بعد نسخ الملف أو رفعه. إذا تبدّلت أو اختفت، يوضح أن النتيجة غير مؤكدة ويمنع إعادة المحاولة التلقائية.
- يدعم سجل المهام إعادة فحص عدد اختصارات البرامج في الصفحة. الفحص لا يغيّر حالة تنفيذ المهمة الأصلية.
- يتجاهل Android إشارات انتهاء النطق التي تخص عينة صوت أو ردًا قديمًا كي لا تبدأ جلسة استماع لرد آخر.

## متابعة de7dd42

- تحمي قاعدة البيانات النتائج النهائية من الإشارات المتأخرة، وتحصر تغييرات سجل الجرد في الخطوات والأدوات المراجعة.
- يتحقق مسار نقل الملف من أن الموافقة ما زالت تخص الجلسة نفسها، وأن الإيقاف لم يصل بعد تسجيل الخطوة وقبل إرسالها.
- تُرفض أسماء أجهزة Windows قبل فحص مسارات النقل والمقارنة. يستخدم Android قراءة ميكروفون غير حاجبة مع مهلة محدودة وإزالة بيانات المخزن المؤقت عند الإيقاف.

## استئناف 9505491

- نتيجة إيصال الكتابة النهائية ثابتة بعد إعادة الاتصال. Android يعيد الاستعلام عن الحالة عند انقطاع الاتصال من دون إعادة إرسال النص.
- إذا عاد إجراء غيّر حالة الكمبيوتر بلا دليل صالح، يسجل المساعد النتيجة كغير مؤكدة ويتوقف عن طلب إجراء جديد في نفس التنفيذ.

## متابعة f921284

- تتحقق قراءة الصفحة من نوع الرد وتربطه بسجل المهمة، وتُهمل النص إذا وصل بعد الإلغاء.
- يفحص النقل إلى الاسترداد هوية الوجهة. يحتفظ السجل بنتيجة العملية، ويُحجب الإشعار إذا تبدّلت المحادثة أو وصل إيقاف أو سُحب الإذن.
- يتحقق الاستماع على Android مجددًا من إذن الإملاء واكتمال تحديث المحادثة وحالة الموافقة.

## استئناف 887d077

- يسجّل المخطّط بلوغ حد الخطوات كنتيجة غير مؤكدة، ويتجاهل الرد المتأخر إذا أُوقفت المهمة.
- استرجاع الملف داخل وحدة التخزين يستخدم نقلًا دون استبدال الوجهة، ويعيد فحص هويتها بعد العملية. يبقى الاسترجاع عبر الوحدات عبر مسار النسخ المتحقق.
- يباعد Android بين استعلامات القراءة بعد رفض الخادم لزيادة الطلبات، ويعود للتحديث المعتاد بعد نجاح القراءة.
- تُحجب نتيجة إعادة الجرد عند سحب إذن التحكم أثناء الفحص.

## استئناف التطوير من 421588a عبر المحادثة

- مسار الذكاء والأمان: رفض مفاتيح JSON المكررة والقيم العددية غير المنتهية في معاملات الأدوات، ومنع دمج أجزاء الاستجابة المتدفقة من خيارات نموذج مختلفة أو مؤشرات أدوات غير صالحة.
- أضيفت اختبارات انحدار مخصصة لهذه الحدود. نتائج CI مطلوبة؛ لا يُدّعى إجراء اختبار أجهزة فعلية أو تشغيل وكلاء مستقلين في المحادثة.
- بقي التخطيط العام والذاكرة الأوسع وقدرات Android المحلية والتكامل الصوتي ضمن الأعمال المفتوحة. لا تعديل على main.

## متابعة حدود الإذن في المهارات وخطط القراءة

- أُضيفت حراسة لنتيجة مهارة عدّ النوافذ بعد الإيقاف أو تبدّل المحادثة أو تعطيل التعلّم أو التحكم. لا تُسجل النتيجة المتأخرة كنجاح.
- عند سحب إذن القراءة أثناء الخطوة الأخيرة، تبقى أدلة الخطوات في السجل ولكن لا تُعتمد الخطة كناجحة. تُحجب محتويات الرصد بعد تعطيل التحكم أو إذن مساعد الكمبيوتر.
- أُضيفت ست حالات انحدار بمحاكاة أدوات Windows. التحقق من CI للالتزام الجديد معلق؛ لم يُستخدم هاتف أو جهاز Windows فعلي.

## متابعة سلامة أدلة التعلّم

- أصبح اعتماد نجاح إجراء الجرد مرتبطًا بسجل مكتمل يُستهلك مرة واحدة داخل معاملة SQLite، بما يشمل التكرار عبر اتصالات منفصلة. تحفظ ترقية قاعدة البيانات العدادات القديمة دون اختلاق أدلة تاريخية.
- لا يزيد عداد إجراءات الجرد دون دليل تنفيذ؛ مهارة عدّ النوافذ تقبل عددًا صحيحًا غير سالب. تُحذف أدلة التنفيذ عند حذف المحادثة أو تحويلها إلى خاصة.
- أضيف اختباران لتكرار الدليل وغياب الدليل. نتائج CI مطلوبة؛ لا ادعاء باختبار جهاز فعلي.

## توسيع خطط القراءة وإجراءات الهاتف المحلية

- أضيف خيار active إلى /read_plan وإصدار read_plan v2 المحفوظ، لعدّ عناصر الواجهة المرصودة دون إظهار نصوصها. يدعم السجل الاسترجاع وإعادة الفحص بنفس حدود الموافقة. لا يدّعي العدد اكتمال الرصد.
- أضيفت اختصارات محلية لإعدادات Bluetooth والبطارية على Android بنقرة المستخدم فقط. لا تحكم عن بعد أو تغيير تلقائي للإعدادات.
- أضيفت ثلاث حالات انحدار Python وحالة Android. نتائج CI معلقة، والأجهزة الفعلية لم تُختبر. الخطط العامة متعددة الاعتماد والكتابة غير مكتملة.

## ذاكرة عرضية مبنية على سجل التنفيذ

- أضيف وقت بدء وانتهاء لسجل المهام، مع إبقاء التوقيت التاريخي المجهول دون اختلاق. يعرض /episodes حتى 20 تجربة من المحادثة الحالية فقط عند تفعيل التعلم والذاكرة، بما فيها حالة التنفيذ ورقم المتابعة وعدد ردود الأدوات. لا يقرأ نصوص النوافذ ولا يحفظ العرض في رسائل المحادثة.
- تبقى سجلات التنفيذ اللازمة للاسترجاع منفصلة عن إذن عرض الذاكرة. الخصوصية والحذف يزيلان السجلات وفق السياسة الحالية. لا يُرسل هذا العرض إلى النموذج تلقائيًا.
- أضيف اختباران للنطاق والخصوصية والترقية؛ نتائج CI معلقة. الذاكرة العرضية الأوسع والتشفير الكامل ما زالا غير مكتملين.

## تخطيط مترابط قابل للاستئناف (قراءة فقط)

- أضيف /read_graph لتحديد معرّفات الخطوات واعتمادها الصريح: مثال a:windows b:apps c:active:a,b. يفحص المدخلات والدورات قبل الموافقة، ويحفظ تعريف الرسم وخطواته في SQLite. ينفذ بالترتيب الطوبولوجي؛ الفرع المستقل يستطيع المتابعة إذا فشل فرع آخر، والتابع يتخطى عند فشل متطلبه.
- /resume_graph يعيد معاينة الخطوات غير المكتملة، مع حذف الاعتمادات التي اكتملت سابقًا والتحقق من السجل مرة أخرى داخل معاملة SQLite. يمنع تكرار المتابعة أو انتقالها إلى محادثة أخرى. لا يعيد أي قراءة مكتملة في السجل.
- التخطيط الجديد محصور بأدوات قراءة النوافذ والبرامج وعدّ عناصر الواجهة. لا كتابة أو نقل أو تشغيل برامج، ولا مشاركة بيانات نتائج بين العقد أو تنفيذ متوازٍ فعلي للعقد. أضيفت اختبارات التحقق والتنفيذ والاسترجاع، ونتائج CI معلقة.

## إصلاح تحقق تخطيط القراءة المترابط

- كشف Windows CI أن اختبار التكامل لخطة /read_graph كان في ملف اختبار مستقل لا يعرّف Fixture المحادثة. نُقل الاختبار إلى مجموعة اختبارات خدمة الهاتف التي تملك Fixture، وبقيت اختبارات منطق الرسم وقاعدة البيانات في ملفها المستقل.
- يلزم إعادة تشغيل CI للتأكد من نجاح الاختبار على Windows، ثم إعادة التحقق من Android وعدم وجود انحدار.

## تخطيط عام للقراءات داخل التطبيق

- أضيفت أداة Hammer جديدة prepare_read_workflow لتجميع 1–5 قراءات مستقلة من قائمة ضيقة: حالة التطبيق وFacebook والنسخ الاحتياطي والمهام وعدّ المجموعات. يعرض التطبيق الخطوات ويطلب موافقة صريحة قبل استدعاء أي أداة.
- التحقق في التطبيق يرفض الأدوات التي تغيّر البيانات أو تنشر أو تشغّل المهام، ويرفض المعاملات الزائدة والمعرّفات المكررة. فشل قراءة لا يمنع إكمال بقية القراءات، ولا تُحفظ النتائج الخام في سجل النشاط.
- أضيفت اختبارات تحقق وإلغاء وموافقة وفشل جزئي. الميزة ليست بعد خطة عامة للكتابة أو استئنافًا دائمًا؛ نتائج CI مطلوبة.
- في مراجعة التنفيذ، حُصر سجل النشاط في عدد الخطوات ونجاحها فقط؛ لا تُكتب نتائج أدوات القراءة الخام إلى سجل النشاط. حُدّث اختبار ذلك، وأضيف اختبار لخمس خطوات مع حدّ حجم المخرجات.
- نُقلت اختبارات التكامل إلى مجموعة اختبارات الوكيل التي تعرّف أدوات التحكم الوهمية، بدل ملف اختبار سياقي لا يعرّف منشئ الوكيل. بقيت اختبارات التحقق الخالص في ملفها المستقل.

## تحسين استرجاع الذاكرة

- استبدلت مطابقة الكلمات غير المرتبة بترتيب BM25 محلي خفيف للملاحظات النشطة. يوازن تطابق العبارة وتغطية كلمات البحث وتكرارها، ويطبّع الهمزات والتشكيل العربي. الترتيب يعمل على النص المفكوك في الذاكرة المؤقتة فقط؛ لا ينشئ فهرسًا نصيًا أو تضمينات دائمة.
- هذا استرجاع معجمي محسّن وليس فهمًا دلاليًا أو بحثًا بالتضمينات. أضيفت اختبارات العبارة العربية والهمزات والملاحظات المعطلة والحدود والترتيب.
- إزالة النسخة المتبقية من اختبارَي التكامل من ملف السياق القديم؛ أصبحت اختبارات الموافقة والإلغاء موجودة فقط في test_smart_agent_v160.py حيث تتوفر أدوات الإنشاء الوهمية المطلوبة.

## تحقق CI بعد استئناف الهدف — 2026-11-30

- Windows Actions على الالتزام `bec8131`: **948 passed, 3 skipped** خلال 143.36 ثانية. نجح فحص المصدر والاعتماديات، اختبار بدء التطبيق، بناء PyInstaller، اختبار تشغيل EXE، بناء Inno Setup، إنشاء ملف SHA-256 ورفع artifact.
- Android Actions: نجح اختبار التطبيق وlint وبناء companion ورفع artifact تجريبي.
- artifacts: `YourAssistantAgent-Windows-Setup-v6.0.0` و`YourAssistantAgent-Android-Debug-v1.8.10`.
- توقيع Authenticode/Android release لم يُنفّذ لعدم توفر أسرار التوقيع. هذه ملفات CI غير موقعة، وليست إصدارًا إنتاجيًا موقعًا.
- القبول على أجهزة فعلية، واختبار الشبكتين، والتدقيق الأمني المستقل ما زالت مطلوبة.

## استئناف سير القراءة العام — 2026-11-30

- أضيف حفظ دائم لخطة قراءة التطبيق مع سجل خطوة بخطوة داخل جدول مهام التطبيق الموجود. لا تُحفظ مخرجات القراءة الخام؛ تُحفظ أسماء الأدوات ومعاملات الخطة وحالة كل خطوة فقط.
- عند إعادة الموافقة على الخطة نفسها بعد انقطاع، يُعاد استخدام المهمة الجارية وتُتخطى الخطوات التي سُجلت نتيجتها بنجاح، بينما تُعاد الخطوات غير المكتملة فقط لأنها عمليات قراءة مسموحة.
- يمنع تشغيل خطة مختلفة فوق مهمة قراءة نشطة. أضيفت اختبارات لإعادة فتح SQLite والاستئناف ومنع التعارض. ما زال يلزم CI.
- وسّعت خطة القراءة لتدعم اعتماداً اختيارياً بين الخطوات. يتحقق التطبيق من المراجع والدورات ويرتب DAG ترتيباً حتمياً؛ لا تُنفذ الخطوة التابعة إلا بعد نجاح كل متطلب. فشل متطلب يتخطى المعتمد عليه دون تمرير مخرجات خاصة بين الأدوات. اختبارات DAG والفشل موجودة، بانتظار CI.
- حدّثت حدود الخصوصية لسير القراءة الدائم: لا يقبل إلا أدوات بلا معاملات نصية، حتى لا تُخزّن كلمات بحث أو مدخلات مستخدم خام في سجل المهام. بقي عدّ المجموعات المتطلب لكلمة بحث متاحاً كأداة مباشرة منفصلة، وليس داخل سير القراءة الدائم.


## استكمال تقليل البيانات في سجل النشاط — 2026-11-30

- خفّضت بيانات سجل نشاط الوكيل: لم يعد يحفظ نص طلب المستخدم أو قيم معاملات النموذج أو نص رده أو محتوى نتيجة الأداة. يسجل أسماء الأدوات ومفاتيح المعاملات وأطوال النصوص وحالة النجاح فقط.
- أضيف اختبار انحدار يتحقق من عدم ظهور نصوص اختبارية حساسة في سجل النشاط.
- الالتزامات: `0b79d5d` لتعديل السجل و`66698a8` للاختبار. يلزم انتظار CI قبل اعتبار التغيير متحققًا.
- هذا لا يشفر قاعدة SQLite ولا يغيّر سياسة حفظ المحادثات أو بيانات الإجراءات المعلقة.

## استئناف فشل سير القراءة مع موافقة جديدة — 2026-11-30

- عالجت فجوة في الاستئناف: إذا انتهى سير القراءة بحالة فشل عادية، كانت إعادة اقتراح الخطة نفسها تبدأ سجلًا جديدًا وتعيد القراءات الناجحة.
- الآن يعيد التطبيق فتح آخر سجل مطابق تمامًا إذا كانت حالته `failed` أو `stopped`، ويحافظ على نقاط التحقق. لا يعاد استخدام خطة مختلفة، ولا تُستأنف العملية إلا بعد معاينة جديدة وموافقة جديدة.
- تُعاد محاولة الخطوات المرفوضة أو المتخطاة فقط، وتُتجاوز الخطوات التي اكتمل تسجيلها. لا يشمل ذلك أي أداة كتابة؛ القائمة ما زالت قراءة فقط.
- أضيف اختبار تكامل يغطي نجاح خطوة، فشل قراءة تابعة، تخطي خطوة تعتمد عليها، ثم إعادة الموافقة واستئناف الخطوات المتبقية دون تكرار القراءة الناجحة.
- الالتزامات: `6f1c797` للتنفيذ و`3cf84d4` للاختبار. Windows وAndroid CI على الالتزام الأخير قيد التشغيل/الانتظار؛ لا يُعتبر التغيير متحققًا قبل نجاحهما.


## مخطط قراءة طبيعي متعدد الخطوات — `2e871f1` — 2026-11-30

- أضفت مرحلة تخطيط تستقبل طلب القراءة باللهجة أو بالإنجليزية وتطلب من النموذج اقتراح DAG محدود من 1 إلى 8 خطوات.
- القائمة المسموحة محصورة في: النوافذ المفتوحة، اختصارات البرامج، عدد عناصر الواجهة النشطة دون أسمائها، عناوين تبويبات المتصفح، وأسماء العناصر وأحجامها في جذر منطقة الملفات المسموح بها.
- يتحقق التطبيق من الخطة مستقلاً عن النموذج: لا أدوات كتابة، لا معاملات أو مسارات حرة، لا مفاتيح مكررة، ولا اعتماديات مفقودة أو دورات.
- يعرض التطبيق الخطة قبل التنفيذ ويطلب موافقة المالك. قراءة التبويبات قد تنقل نافذة المتصفح إلى المقدمة مؤقتاً، ويظهر هذا التنبيه قبل الموافقة.
- لا تُعرض روابط التبويبات أو مسارات الملفات أو محتوياتها. الحد الأقصى 20 عنصراً لكل قائمة و6000 محرف لمخرجات الخطة.
- أضفت اختبارات للترتيب والاعتماديات ورفض الأدوات غير المسموحة والنفي باللهجة، وللتأكد من عدم التنفيذ قبل الموافقة.
- **Windows CI:** نجح 980 اختباراً وتخطّى اختباران. نجح بناء التطبيق وبدء EXE وإنشاء Windows Setup وSHA-256 ورفع artifact.
- **Android CI:** نجحت اختبارات التطبيق وlint وبناء Debug وUnsigned Release ورفع الملفين.
- روابط التحقق: [Windows CI](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46498552836) · [Android CI](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46498553027)
- بقي القبول الفعلي على Windows وهاتف Android، والتوقيع الرقمي، والتخطيط العام لإجراءات الكتابة والاسترداد الآمن. هذا الإنجاز لا يعني اكتمال المشروع كله.

## استئناف إصلاح حارس النفي المختلط والتحقق الكامل — `13cca7ec` — 2026-11-30

- كشف Windows CI على `1a69d39` حالة لم يغطيها التعبير السابق: `show tabs but don't open a browser` كانت تمر إلى مخطط القراءة رغم أن الطلب يمنع فتح المتصفح.
- وسّعت حارس الاستثناء لالتقاط صيغ `but/and + don't/do not/never/not`، مع الإبقاء على «ورجيني الملفات بس» طلب قراءة صالحاً.
- أضفت اختبارات انحدار لـ `but don't` و`and don't` و`but do not` و`but never`، إضافة إلى اختبارات الاستثناء والنفي الموجودة.
- **Windows push CI على `13cca7ec`:** `980 passed, 2 skipped` خلال 158.58 ثانية. نجح فحص بدء المصدر، صياغة إضافة المتصفح، اختبار الحمولة السحابية، PyInstaller، بدء EXE المعبأ، بناء Inno Setup، إنشاء SHA-256 ورفع artifact.
- **Windows artifact:** `YourAssistantAgent-Windows-Setup-v6.0.0` — [workflow run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941128) — [artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941128/artifacts/15419924170). SHA-256 لملف ZIP المرفوع: `331f0213790f4eda0a16c98d28a22f78b4775663fad7132027f3756ce1da1e1f`.
- **Android push CI على `13cca7ec`:** نجحت اختبارات Gradle وLint وبناء Debug وUnsigned Release. [workflow run](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941155).
- **Android artifacts:** [Debug v1.8.10](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941155/artifacts/15418578368) و[Unsigned v1.8.10](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46503941155/artifacts/15418788290). SHA-256 لحزمتي ZIP المرفوعتين: `2bbac704d629382a35448c06c77101c80f2bb981ca90c635e1f481583c3cf74d` و`461f2184774cf9323f11c57dfdec12bc9d3ac34b9aa2586bcea1030dad7bfcea` على الترتيب.
- هذه نتائج CI على runners وليست قبولاً مادياً. Windows Setup غير موقع بـ Authenticode، وAndroid Release غير موقع بمفتاح إنتاج؛ اختبار Windows وهاتف Android الفعليين ما زال مطلوباً.

## تأمين Browser Bridge — `b4ed2f7d` — 2026-11-30

- أزلت الاعتماد على العلامة الثابتة X-YAA-Bridge؛ أصبح كل طلب GET/POST يتطلب رمزاً عشوائياً مستقلاً ومصدراً من إضافة Chrome/Firefox.
- يُحفظ الرمز مشفراً باستخدام SecurityManager ووسم AAD مستقل عن رمز Android. يولّد التطبيق الرمز تلقائياً عند أول تشغيل بعد فتح القفل.
- أضفت صفحة خيارات للإضافة لحفظ الرمز في storage.local، وأزرار عرض/نسخ وتدوير في إعدادات Facebook داخل التطبيق.
- تدوير الرمز يبطل الجلسة السابقة والأوامر المعلّقة. اختبارات التحقق تغطي المصدر، الرمز، التدوير، التشفير وطلبات الإضافة.
- **Windows CI:** 982 passed, 4 skipped خلال 162.98 ثانية؛ نجح بناء EXE وSetup ورفع artifact.
- **Android CI:** نجحت اختبارات الوحدة وLint وبناء Debug وUnsigned Release ورفع الملفين.
- روابط Windows وAndroid وملفات الإصدار موثقة في جدول القبول وتقرير الاختبارات.
- القبول الفعلي على Chrome/Edge/Firefox ما زال مطلوباً. الرمز لا يحمي من برمجية خبيثة تعمل بحساب Windows نفسه؛ هذه حدود موثقة وليست ادعاء أمان مطلق.


## استقرار تنزيل Robolectric والتحقق من CI — `e65200f2` — 2026-11-30

- كشف تشغيل Android السابق على `a4648f7` فشل اختبارات Robolectric عند جلب ملفات Android SDK المحاكية من `MavenArtifactFetcher` وقت التشغيل. لم يظهر في السجل فشل assertion خاصاً بمنطق التطبيق؛ كانت نقطة الفشل في تنزيل ملفات المحاكاة.
- غيّرت مصدر تنزيل Robolectric إلى Google Maven Central mirror. لم أغيّر إصدار Robolectric أو منطق التطبيق.
- **Android PR CI:** نجحت `:app:testDebugUnitTest` و`:app:lintDebug` و`:app:assembleDebug`، وانتهى Gradle بـ `BUILD SUCCESSFUL`. رُفع Debug APK فقط في تشغيل PR هذا.
- **Android artifact:** [YourAssistantAgent-Android-Debug-v1.8.10](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834600/artifacts/15426362675). SHA-256 لملف ZIP المرفوع: `f64668990d6382667a28fe7832c8a4c741bb7a9df21d8fdcc31ae59e9aa6a8bb`.
- **Windows PR CI:** `983 passed, 3 skipped` خلال `167.79s`. نجح فحص المصدر، صياغة إضافة المتصفح، الحمولة السحابية، PyInstaller، بدء EXE المعبأ، Inno Setup، SHA-256 ورفع artifact.
- **Windows artifact:** [YourAssistantAgent-Windows-Setup-v6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46517834580/artifacts/15427160009). SHA-256 لملف ZIP المرفوع: `72518a67ca3f046b6bbef85125002e660c53c7388e86ec47f9bf9f48386b7714`.
- هذا التحقق على runners فقط. Windows Setup غير موقع بـ Authenticode، وتشغيل Android هذا لم ينتج Release APK؛ القبول على Windows وهاتف Android ومتصفحات حقيقية ما زال مطلوباً.


## Phase 3.5 — encrypted file-write recovery — d5821d2 — 2026-12-01

- أضفت حفظًا مشفّرًا لمعاملات خطة الملفات باستخدام مفتاح SecurityManager ووسم AAD مرتبط بمعرّف المهمة والمحادثة. يبقى graph_json المرئي مقتصرًا على معرّفات الخطوات وأسماء الأدوات والاعتماديات؛ لا تُكتب المسارات أو معاملات الملفات كنص صريح في سجل التنفيذ.
- بعد كل عملية كتابة ناجحة، يُحفظ دليل مشفّر: بصمة SHA-256 وحجم الملف للنسخ/النقل، وبصمة شجرة الملفات لفك ZIP، وهوية المجلد للإنشاء.
- أُضيف الأمر /resume_file_plan ID. يرفض الاستئناف إذا بقيت كتابة معلّقة أو غير مؤكدة، ويطلب تسويتها يدوياً عبر /resolve_action. يتحقق من المخرجات السابقة، ويحوّل مراجع المجلدات المكتملة إلى مسارات محددة، ثم يعرض الخطوات المتبقية فقط لموافقة جديدة. لا يعيد تنفيذ الخطوات المسجلة كمكتملة.
- لا تُحفظ بيانات الاستئناف إذا كانت ذاكرة المحادثة معطلة أو مفتاح الأمان غير مفتوح. تعطيل ذاكرة المحادثة أو تحويل الجلسة إلى خاصة أو حذفها يمحو الحمولة المشفرة. عند اكتمال سلسلة المتابعة بنجاح تُحذف حمولات السلسلة كلها.
- Windows CI: 1,029 passed, 2 skipped in 172.57s. نجح فحص المصدر والحمولة السحابية، PyInstaller، تشغيل EXE المعبأ، Inno Setup، SHA-256 ورفع Setup artifact.
- Windows Setup artifact: [run 46591532508 / artifact 15458909364](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532508/artifacts/15458909364). SHA-256 لملف ZIP المرفوع: 058db58b0cd053093a0ef834e7eb601d7621a8980942c85202d2e43c0ffba462.
- Android CI: [run 46591532509](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532509) — unit tests وlint وDebug build نجحت. [Debug artifact 15459751088](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46591532509/artifacts/15459751088)، SHA-256 لملف ZIP: 42b15df359df2b70375b17896b87cd7b7c206dc27c30367771b0fba21b9acf95.
- هذه نتائج CI وليست قبولاً مادياً. Windows Setup غير موقع بـ Authenticode، وAndroid PR run أنتج Debug فقط. التجربة على Windows وهاتف Android فعليين ما زالت مطلوبة.
- التالي: اختبار تكامل أمر الاستئناف من الخدمة، ثم استكمال التخطيط الهرمي العام وتمرير البيانات المهيكلة بين الخطوات. لا تزال الذاكرة الدلالية والتشفير الكامل لقاعدة SQLite ومراجعة الأمان المستقلة مفتوحة.


## التحقق من الاستئناف الفعلي وتنظيف الحمولة — 79a8cba — 2026-12-01

- أضفت اختبار تكامل من واجهة RemoteAssistant حتى التنفيذ: تبدأ الخطة بإنشاء مجلد، ثم تتوقف، وبعدها يعرض الأمر /resume_file_plan الخطوة المتبقية فقط. بعد الموافقة تُنسخ الملفات من دون إعادة إنشاء المجلد.
- عند نجاح آخر خطوة، يحذف التخزين الحمولات المشفّرة من المهمة الحالية وكل أسلاف سلسلة المتابعة. يظل سجل الحالة المختصر متاحاً دون الاحتفاظ بالمسارات.
- حسّنت التحقق من المخرجات: فتح الملفات للتحقق دون اتباع الروابط الرمزية حيث يدعم النظام ذلك، ورفض أشجار ZIP التي لا يمكن فحصها بالكامل أو تتجاوز حدود التحقق.
- **Windows CI:** 1,030 passed, 2 skipped in 147.82s. نجح فحص المصدر، الحمولة السحابية، PyInstaller، بدء EXE، Inno Setup، SHA-256 ورفع artifact.
- **Windows Setup:** [run 46592573753 / artifact 15459314778](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573753/artifacts/15459314778). SHA-256 لملف ZIP المرفوع: b3b3f50a5f8a2c0aaf0ece5642fd648367dcf1c02e3ad4a23b0c4b64eeb4f84b. التوقيع Authenticode تخطّاه CI لعدم استخدام أسرار الإنتاج.
- **Android CI:** [run 46592573756](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573756) — unit tests وlint وDebug assembly ناجحة. [Debug artifact 15459643379](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46592573756/artifacts/15459643379)، SHA-256 لملف ZIP: 5f79d21f22934a88a8f3a9abbc54205e87ed66019dcef653fe9b772ddd05bf38.
- تم التحقق من أن CI احتفظ بتشغيل Windows واحد وتشغيل Android واحد للفرع.
- التالي: typed output-to-input dataflow، ثم توسيع التخطيط الهرمي عبر مهام القراءة والكتابة. ما زالت الذاكرة الدلالية، التشفير الكامل لـSQLite، التوقيع الإنتاجي، والقبول على الأجهزة الفعلية ومراجعة الأمان المستقلة مفتوحة.


## Typed file-action outputs — 2026-12-01 — implementation pending CI

- Extended the bounded file-action graph so an extract_zip node produces a typed directory output that later create_folder.parent_from and copy_file/move_file/extract_zip.destination_from nodes may consume.
- Kept file outputs typed separately: only copy_file and move_file may feed source_from or path_from. A file output cannot be used where a directory is required.
- Updated plan validation and preview rendering to resolve typed source references consistently, including model-generated references rather than only literal source paths.
- Added regression tests for extracting a ZIP and using its output directory as the destination/parent of later operations, plus rejection of a file-to-directory type mismatch.
- Code/test commits: 2741064, 5b1cf68, e57cd50, e0073eb, 1e836c5.
- CI status: not yet reported for these commits. Do not mark this milestone VERIFIED until the Windows and Android PR checks complete. Physical-device acceptance, general hierarchical planning across read/write tools, semantic memory, whole-database encryption, signing and independent security review remain open.


## Typed file-to-file dataflow — 2026-12-01 — implementation pending CI

- Added regression coverage proving a completed copy_file output can be used as the source of a later copy_file operation through source_from, with the resolved path shown in the reviewed plan and the dependent write dispatched only after its dependency completes.
- Added regression coverage proving a copied ZIP archive can be consumed by a later extract_zip operation through path_from. The resulting extracted tree is verified on disk.
- Added a negative type test proving a create_folder directory output cannot be used as a file source.
- Test commit: 4779302. This extends the previous ZIP-directory-output tests (2741064, 5b1cf68, e57cd50, e0073eb, 1e836c5).
- CI has not yet been confirmed for this newest test commit. Do not mark this checkpoint verified until fresh Windows and Android runs complete. General mixed read/write hierarchical planning, semantic memory, whole-database encryption, physical-device acceptance, signing and independent security review remain open.


## Typed file-output recovery — 2026-12-01 — CI pending

- Added an end-to-end regression for interrupted copy-to-copy plans: after the first copy is recorded as returned, resume verifies its SHA-256/size evidence, resolves the completed copy output into the remaining step's literal source path, removes the completed dependency, and copies only the remaining file.
- The test also confirms the dependent write is not replayed and the final destination contains the expected content.
- Test commit: `997d965`. This extends typed dataflow coverage from `4779302` and earlier commits.
- Latest Windows/Android CI status is not yet confirmed for this new head. Do not mark the typed-dataflow milestone verified until both fresh jobs pass.


## Windows CI regression repair — 2026-12-01

- Latest Windows run `46604700562` exposed a missing `_existing_file` helper in `file_action_graph.py`; this caused 20+ file-graph tests to fail and cascaded into two service approval/resume tests. Restored a regular-file-only resolver using `RemoteFiles._mutation_path(..., file=True)` and `stat.S_ISREG`, preserving shared-root and symlink protections. Fix commit: `12cdb4f`.
- One additional regression test incorrectly expected an extracted ZIP directory output to be rejected as a destination. That is a supported typed directory reference. Corrected the negative test to use the ZIP directory as a file source instead; the positive extraction-directory destination tests remain. Test correction commit: `beea87e`.
- Android CI for the previous code head passed (run `46604700969`: unit tests, lint, Debug build and artifact upload). Windows failed with 1,020 passed, 24 failed, 2 skipped; failures were isolated to the missing helper and the incorrect type assertion above.
- Both platforms must be rerun on the repaired head before this milestone can be accepted. Do not merge or release until Windows is green.


## Windows CI follow-up — 2026-12-01

- Repair head `8a7f74a` passed Android CI (unit tests, lint, Debug assembly, artifact upload) but Windows CI reported 1,040 passed, 4 failed, 2 skipped. Three failures exposed an overly generic successful file-action receipt that omitted output paths; one exposed missing ZIP source-size metadata in preview.
- Fixed the execution receipt to include every reviewed output path and retained the source size for ZIP extraction nodes, allowing preview to report the archive size. Commit: `51ed380`.
- Fresh Windows and Android CI must verify this head before acceptance. The prior Android success does not cover this commit.


## Typed file-action dataflow — verified by CI — 2026-12-01

- Latest head: `76507908380fccb3a007cd2d44b8bb6d77aeba80`.
- Windows PR CI run `46614887758`: **1,044 passed, 2 skipped** in 178.63 seconds. Source startup, extension syntax, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 generation and artifact upload all passed. [Windows Setup artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887758/artifacts/15470047272).
- Android PR CI run `46614887743`: Gradle unit tests, lint and Debug assembly passed (`BUILD SUCCESSFUL`). [Android Debug artifact](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46614887743/artifacts/15468094869). PR workflow intentionally produced Debug only, not a production-signed release.
- Verified typed directory and file outputs, copy-to-copy and copied-ZIP-to-extract chains, wrong-type rejection, and safe resume of completed file outputs by the Windows suite.
- The workflow cleanup job also passed and retained one current Windows and one Android run.
- This verifies hosted CI only. It does not verify real Windows/Android pairing, live audio, physical browser compatibility, production signing, whole-database encryption or independent security review.

## Next goal checkpoint

1. Generalize the separate read-only and file-write graphs into a shared typed workflow contract without weakening approval, encrypted arguments, output evidence, cancellation or unknown-write reconciliation.
2. Add cross-tool dataflow only for explicitly declared, typed outputs; no arbitrary prompt interpolation or tool-result instructions.
3. Extend memory retrieval with an evaluated, privacy-preserving semantic layer only after choosing a local/remote embedding policy and deletion contract.
4. Design and test whole-database encryption/migration/rollback as a separate storage project; do not silently replace SQLite or risk existing user data.
5. Complete physical device, external-network, browser, audio and signed-release acceptance when the owner supplies the required devices and signing setup.


## Shared mixed-workflow contract foundation — 2026-12-01 — CI pending

- Added `src/yaa_lite/agent/workflow_graph.py` as a shared strict contract for mixed read and file-write DAG proposals. It supports the existing bounded read-only inventory allowlist and the existing four safe file operations only.
- Mixed dependencies are topologically ordered. Read steps may gate later steps but their free-form observations are opaque and cannot be interpolated into write paths. Typed references are restricted to compatible file-write outputs and must be explicit dependencies.
- The file-write subset reuses the existing strict `file_action_graph` argument validator. The new module is validation-only: it does not dispatch tools, persist plans or change the current approval/recovery paths. A shared executor/ledger remains the next implementation slice.
- Added `tests/test_workflow_graph.py` for ordering, read-output isolation, typed reference checks, cycle/unknown-tool rejection and schema boundaries. Fresh CI for this new contract is pending; do not mark it verified until tested on the PR head.


## Android PR release-build gate repair — 2026-12-01

- Found that the Android PR job tested and assembled Debug only: on pull_request events `GITHUB_REF` is `refs/pull/<n>/merge`, so the branch-only shell condition did not select `assembleRelease`, and the branch-only unsigned artifact condition skipped the unsigned Release APK.
- Updated `.github/workflows/build-android.yml` to recognize `GITHUB_HEAD_REF=codex/cognitive-development` for pull requests, build `:app:assembleRelease`, and upload the unsigned Release APK artifact for this PR. Signed Release upload remains restricted to a configured private keystore on `main`.
- Commit `d773533`. Fresh Android and Windows PR CI is required for this workflow change; no Release APK is considered verified until its artifact exists and its build step succeeds.


## Mixed-workflow validation hardening — CI verified — 2026-12-01 — `418c201`

- Hardened `src/yaa_lite/agent/workflow_graph.py`: typed output references are validated as bounded node IDs before dictionary lookup. Malformed model values such as arrays and objects now fail closed with `ValueError`, rather than leaking an unhandled `TypeError`.
- Added parameterized regression coverage in `tests/test_workflow_graph.py` for both unhashable reference shapes.
- Windows PR CI run [46623826764](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826764): **1,058 passed, 3 skipped** in 201.59 seconds. Source startup, extension syntax, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup compilation, SHA-256 generation and artifact upload all passed.
- Windows Setup artifact: [15474342407](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826764/artifacts/15474342407). The installer remains unsigned.
- Android PR CI run [46623826759](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759): unit tests, lint, Debug assembly and unsigned Release assembly passed. Artifacts: [Debug 15473563064](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759/artifacts/15473563064) and [Unsigned Release 15473877605](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46623826759/artifacts/15473877605).
- Both workflow cleanup jobs passed and retained exactly one current Windows run and one Android run.
- This verifies the mixed-graph validator and hosted CI only. The shared graph remains validation-only: a unified executor, encrypted mixed-plan ledger, cancellation and safe mixed-plan resume are still not implemented. Physical device acceptance, production signing, whole-database encryption and independent security review remain open.
- Repository remains Public. PR #2 remains Draft. `main` remains at `4940b44d03fe2ba33a896911609443a5bca517c5`.

**Next implementation slice:** design the shared mixed-workflow executor and durable ledger, reusing the existing approval, encrypted payload, evidence and unknown-write reconciliation boundaries. Do not enable mixed execution until those tests exist.


## Mixed-workflow persistence codecs — CI verified — 2026-12-01 — `3a60eb9`

- Added `encode_workflow_graph` for stable metadata-only graph storage. It excludes file paths, names and exact write arguments.
- Added versioned `encode_workflow_resume_payload` and `decode_workflow_resume_payload` for the exact mixed plan and output evidence intended for authenticated encrypted storage.
- Evidence validation is tied to the producing operation: copy/move outputs require file size and SHA-256; created folders require directory identity; ZIP extraction requires a bounded-tree digest shape. Read nodes cannot carry write-output evidence.
- Hardened direct graph validation to reject non-list/tuple inputs with a controlled `ValueError`.
- Added tests for metadata redaction, round-trip recovery payloads, output-evidence type checks, tampered tool rejection and invalid top-level graph inputs.
- Windows PR CI [46625413579](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413579): **1,067 passed, 3 skipped** in 169.59 seconds. Source startup, extension syntax, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and Setup artifact upload all passed.
- Windows Setup artifact: [15473603978](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413579/artifacts/15473603978). It remains unsigned.
- Android PR CI [46625413664](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664): unit tests, lint, Debug assembly and unsigned Release assembly passed. Artifacts: [Debug 15474563636](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664/artifacts/15474563636) and [Unsigned Release 15474838066](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46625413664/artifacts/15474838066).
- Both workflow cleanup jobs succeeded and retained exactly one current Windows run and one Android run.
- Important boundary: the codecs are not yet connected to SQLite or an executor. Mixed workflow execution, encrypted database persistence, cancellation, step checkpoints, manual reconciliation and safe resume remain open. Do not enable mixed writes until those integration tests exist.

**Next implementation slice:** integrate the codecs with a dedicated mixed-run ledger in `desktop_runs` / `desktop_run_steps` / `desktop_run_payloads`, using a separate AAD namespace and preserving existing file-action recovery semantics.


## Mixed-workflow SQLite ledger foundation — CI verified — 2026-12-01 — `8101933`

- Added `ChatDB.start_mixed_workflow_run`: validates the mixed graph, stores only redacted metadata in `desktop_runs.graph_json`, and stores ordered step records. Read aliases are normalized to their actual read-only tool names in the ledger so they are not misclassified as mutations.
- Added a separate `yaa-mixed-workflow-resume:v1` authenticated-encryption AAD namespace and optional encrypted mixed-plan payload persistence, gated by non-private session memory consent and an unlocked SecurityManager.
- Added `checkpoint_mixed_workflow_step` to validate the matching file-write node, persist operation-specific evidence in the encrypted payload, and atomically mark the write as returned.
- Added `get_mixed_workflow_resume` to decrypt only for an unlocked, memory-enabled, non-private session and verify that decrypted nodes match the redacted ledger.
- Successful mixed-run completion now clears encrypted payloads in its lineage. Existing private-session and memory-disable cleanup paths cover mixed runs.
- Regression tests cover metadata redaction, read-tool normalization, unresolved-write blocking, encrypted reopen/retrieval, wrong-evidence rejection, private-session rejection and memory-disable payload deletion.
- Windows PR CI [46626909996](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626909996): **1,070 passed, 3 skipped** in 197.26 seconds. Source startup, extension syntax, cloud-only payload, PyInstaller, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed.
- Windows Setup artifact: [15476851559](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626909996/artifacts/15476851559). It remains unsigned.
- Android PR CI [46626910012](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012): unit tests, lint, Debug and unsigned Release assembly passed. Artifacts: [Debug 15476771168](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012/artifacts/15476771168) and [Unsigned Release 15476975978](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46626910012/artifacts/15476975978).
- Both cleanup jobs passed and retained exactly one Windows and one Android run.

**Important remaining boundary:** this is a persistence foundation, not an executable mixed workflow. The service has not yet connected mixed-plan preview/approval to a unified executor. Cross-node execution, cancellation, uncertain-write reconciliation, continuation validation and safe resume are still open.

**Next implementation slice:** add a deterministic remaining-graph/recovery algorithm, then a unified executor that dispatches reads and one approved file mutation at a time while preserving the existing file-action checks.


## Latest verified mixed-workflow ledger checkpoint — 2026-12-01 — `60b3203`

- The dedicated mixed-workflow SQLite ledger, encrypted resume payload, evidence checkpoint and privacy/memory lifecycle tests remain green on the latest PR head.
- Windows PR CI [46628060612](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060612): **1,071 passed, 2 skipped** in 181.65 seconds. Source startup, extension syntax, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed.
- Windows Setup artifact: [15479370622](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060612/artifacts/15479370622). It remains unsigned.
- Android PR CI [46628060548](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548): unit tests, lint, Debug and unsigned Release assembly passed. Artifacts: [Debug 15479485483](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548/artifacts/15479485483) and [Unsigned Release 15478205530](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46628060548/artifacts/15478205530).
- Both workflow cleanup jobs passed and retained exactly one current Windows run and one Android run.
- Updated both CI workflows with `paths-ignore` for documentation-only changes (`docs/**` and Markdown files). Code and workflow changes still trigger the required builds; documentation-only updates no longer consume Windows/Android runs.
- Repository remains Public; PR #2 remains Draft; `main` remains untouched at `4940b44d03fe2ba33a896911609443a5bca517c5`.

**Next engineering step:** deterministic mixed-graph recovery calculation, followed by the service-level preview/approval and unified executor. Do not enable mixed execution before uncertain-write reconciliation and resume tests are complete.


## CI path-filter behavior and latest PR run — 2026-12-01 — `d86ba70`

- Verified the latest head after documentation updates: Windows PR run [46629104618](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104618) passed **1,071 tests, 2 skipped** in 173.01 seconds. Packaged startup, Inno Setup, SHA-256 and artifact upload passed. [Windows Setup artifact 15478447383](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104618/artifacts/15478447383).
- Android PR run [46629104556](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104556) passed unit tests, lint, Debug and unsigned Release assembly. [Debug 15479411662](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104556/artifacts/15479411662) and [Unsigned Release 15479321773](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46629104556/artifacts/15479321773).
- Both cleanup jobs passed and retained one Windows and one Android run.
- **Path-filter caveat:** GitHub evaluates `paths-ignore` against the full PR diff, not only the latest commit. Therefore a docs-only commit added to this existing code-bearing PR still triggered CI. The filter skips a PR/push only when its entire changed-file set is documentation/Markdown. Keep this distinction explicit; do not claim that every docs-only commit in an existing code PR is skipped.


## Latest integrated mixed workflow — CI verified — 2026-12-01 — head 1640262

This checkpoint supersedes older entries that described mixed execution as unconnected.

- Connected bounded mixed read/write planning to the remote service. The model proposes a graph, the application independently validates it, previews it and requires explicit owner approval before mutation.
- Added one-step execution with session, privacy, permission and cancellation rechecks. Read results are bounded and not interpolated into write arguments.
- Writes are checkpointed before dispatch. Operation-specific output evidence is encrypted before the ledger marks a write returned.
- Added safe continuation via /resume_mixed ID: verifies source plan and outputs, rejects unresolved writes, reconstructs only remaining steps, previews them and requires fresh approval. Completed writes are not replayed.
- Uncertain writes require owner inspection and explicit reconciliation via /resolve_action ID STEP completed|not_done.
- Integration tests cover preview-before-approval, execution, metadata redaction, continuation after reconciliation, cancellation and access revocation.
- Windows CI [46665712021](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665712021): **1,086 passed, 2 skipped** in 182.55s. Packaged EXE, installer, SHA-256 and artifact upload passed. [Unsigned Setup artifact 15495999580](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665712021/artifacts/15495999580).
- Android CI [46665711981](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981): unit tests, lint, Debug and unsigned Release passed. [Debug 15496234810](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981/artifacts/15496234810) · [Unsigned Release 15497360509](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46665711981/artifacts/15497360509).
- Both cleanup jobs succeeded and retained exactly one Windows and one Android run.

Still open: semantic/embedding memory; whole-database encryption with migration/rollback; physical Windows, Android, browser and external-network acceptance; production signing; independent security review. Do not merge or release until required external acceptance gates are met.


## Bilingual memory retrieval checkpoint — 2026-12-01

- Commit `4112003` adds bounded, local-only concept matching across a small fixed Arabic/English vocabulary, subordinate to lexical matches. No embeddings, provider requests, or persistent plaintext indexes are introduced.
- Verified Windows CI [46693820340](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46693820340): **1,089 passed, 3 skipped**; source and packaged startup, Inno Setup and checksums succeeded. Authenticode signing was skipped.
- Verified Android CI [46693820260](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46693820260): tests, lint and both artifact uploads succeeded. Production signing was skipped. Both cleanup jobs passed.
- Subsequent hardening in this checkpoint rejects concept-only results when a query contains unrecognized non-stopword terms, and adds a regression test; fresh CI required for that change.
- Continue with a single maintainer, as requested by the owner. General semantic embeddings, whole-database encryption, physical acceptance, production signing and independent review remain open. No merge to main or privacy change.


## Database migration prerequisite — restore preflight hardening — 2026-12-01

- The previous bilingual memory hardening commit `986461a` passed Windows and Android CI ([Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46728998297), [Android](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46728998367)).
- Backup restore now refuses archived live SQLite sidecars and refuses to overwrite the database while destination WAL, SHM or rollback-journal files exist. Backup creation excludes journal sidecars. SQLite quick_check and owner-note key validation apply to the live database destination, including legacy shared-root config aliases. Three targeted regressions added. Fresh CI required.
- This is a preflight safeguard, not whole-database encryption, a fully transactional multi-file restore, or a guarantee against concurrent database opening. Physical migration/rollback acceptance and production signing remain open.


## Extended memory-content encryption — 2026-12-01 — CI pending

- Previous restore preflight checkpoint `e57e649` passed [Windows CI](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46730516667) and [Android CI](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46730516648).
- Extend the existing authenticated key-marker policy to all memory item content. Legacy plaintext non-owner memory is migrated on opening with the correct unlocked security manager. Non-owner content uses separate AAD binding row ID, kind and provenance; protected reads, writes, enable/delete operations and global search require the matching key.
- Protected non-owner search scans up to 2,000 visible recent active items in memory, not a plaintext index. Metadata, chats, other tables and existing historical copies are not encrypted by this change. Older app versions should not open a migrated live database; migration/rollback compatibility needs further validation.
- Three new regressions and updated migration expectations cover key gating, migration, search, and ciphertext substitution. Fresh CI required. Full database encryption, general semantic embeddings, physical-device acceptance, signing and independent review remain open.


## Backup publication safety — 2026-12-01 — CI pending

- Extended memory encryption commit `b79b0e0` passed Windows CI (**1,096 passed, 3 skipped**) and Android CI: [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46732398651), [Android](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46732398656).
- Backup creation now stages authenticated ciphertext in a same-directory temporary file, flushes it before atomic replacement, and cleans the temporary file on handled failures. A publication or flush error cannot truncate an existing backup. Three regressions cover failed publication, failed flush and successful replacement.
- This strengthens backup reliability for later database migration; it is not live whole-database encryption, multi-file atomic restoration or a guarantee of durability after sudden power loss. Fresh CI and physical acceptance are required.


## Pending-action confidentiality — 2026-12-01 — CI pending

- Previous backup publication checkpoint `567398e` passed Windows CI (1,098 passed, 4 skipped) and Android CI: [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46734325731), [Android](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46734325750).
- Pending approval arguments and summary now use authenticated encryption in protected profiles, with a separate AAD domain bound to session ID and tool name. Locked/wrong-key and malformed payloads fail closed. Legacy plaintext pending previews are cleared when migrating with the matching key; a fresh approval is required rather than preserving stale authority.
- Four regression tests cover encrypted storage, session/tool substitution, fresh preview after migration and malformed JSON. Fresh CI required. Tool/session metadata, chat transcripts and other tables remain plaintext; this is not full-database encryption.

## Consolidated local development batch — 2026-12-01

Base source archive corresponds to remote head `622f8b69935157125e65e96cb11feef3734a8598`; both hosted builds for that base succeeded. No subsequent remote push, merge, privacy change or release was performed. A single maintainer worked in a local checkout.

- Added authenticated field encryption for chat messages, session title/category, activity and task-event details, with transactional migration, key-gated access, in-memory search and rollback/backup tests. Fixed UI database sharing and late security attachment. The two pre-existing recovery integration tests initially failed because they injected a key without migrating the DB; they retain their original assertions and now exercise the public authenticated attach-and-migrate path. Both pass.
- Added explicit loopback-only `/memory_semantic` API integration, response bounds, privacy recheck and no persistent vectors. Mock HTTP contract tests pass; actual embedding model and relevance evaluation remain outstanding.
- Added versioned named read-only procedures with explicit save/run approvals, stale revision rejection, session permission checks and exact run/step evidence binding.
- Fixed every-launch password mode to refuse session cache unlock and remove stale cached material on a best-effort basis. Raw prompt/reply text no longer duplicated by direct chat request/reply activity logging.
- Full post-fix Python suite on Linux in five isolated shards: **1,115 passed, 12 skipped, 0 failed** (170 + 218 + 266 + 221 + 240 passed; skips 2 + 10). Launcher `--self-test`, Python compilation, browser extension JavaScript syntax and `git diff --check` succeeded. Windows/Android CI for this local batch not run. No real embedding model, physical devices, Android SDK, Windows installer compiler, production signing or independent review available here.
- Outstanding: whole-page database encryption, remaining general hierarchical planning and procedure capabilities, provider/dialect evaluation, real cross-network Windows/Android/browser/audio acceptance, migration/rollback on target platforms, performance and independent security review, signing. Do not claim 100% or publish before acceptance. See `LOCAL_COGNITIVE_BATCH_AR.md`.

## Consolidated local continuation — 2026-12-02

- Preserved the previous local batch and remote base `622f8b6`; latest matching hosted Windows and Android runs [46736554941](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46736554941) and [46736554802](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46736554802) completed successfully for that base, not for local changes. No remote write.
- Scheduled rule names, commands, source URLs, group keywords, weekdays, post URLs and selected group lists now use authenticated field encryption bound to rule ID and field name. Legacy data migrates transactionally; protected rule reads/search/due selection fail closed on a missing/mismatched key or damaged content. Four regressions cover migration, rollback, substitution, scheduled selection and portable restore. Immutable numeric policy/timing/status metadata and other pages remain outside field protection. Whole-page encryption is not implemented.
- Added `tools/evaluate_semantic_memory.py`: 12 synthetic bilingual cases, separate top-one and abstention metrics, latency and provider errors, nonzero exit unless all cases pass. Two evaluation contract tests pass. The actual local probe returned 12 provider errors because the embedding server/model is not configured; no real relevance score is claimed.
- Focused scheduling, planning and encrypted chat regression run: 52 passed. Added portable-rule backup and benchmark tests. Full Linux suite after correction of initial harness import/time-limit issues: **1,121 passed, 12 skipped, 0 failed** in five isolated shards (176 + 218 + 266 + 221 + 240 passed). All five exit codes 0. Python compile and `git diff --check` succeeded. No target builds for this batch.
- Remaining at that checkpoint: whole-file primary database encryption had not yet been implemented. This item is superseded by the following 2026-12-02 checkpoint, which adds the custom AES-GCM snapshot layer; target-Windows migration/rollback acceptance, independent review and ancillary OS-memory threat review remain open.


## Consolidated encrypted storage and reusable procedures — 2026-12-02 — local only

- Added `src/yaa_lite/storage/encrypted_sqlite.py`: authenticated AES-GCM snapshot format (`YAADB1`), in-memory SQLite, memory temp store, per-transaction atomic ciphertext publication, per-file OS locks, symlink rejection, fail-closed wrong-key/tamper behavior and legacy plaintext migration with integrity/WAL checks. The production app closes the shared store on full shutdown.
- Protected backup creation reads the encrypted primary database into memory, sanitizes the snapshot and includes it only inside the encrypted backup container. Restore validates archive/database integrity and security metadata, rejects wrong-key restores before writing other files, prevents plaintext downgrade, re-encrypts protected profiles, and updates an already-open store instead of leaving stale state. Failed security attachment leaves legacy DB access read-only rather than allowing plaintext writes. Unprotected legacy backup snapshots remain plaintext for compatibility when no security metadata/key marker exists.
- Android desktop-text receipts and relay replay stores now use separate token/channel-derived keys and distinct AAD domains. Their database filenames are pairing/channel scoped; legacy plaintext databases migrate and are removed after successful encrypted publication.
- Reusable procedures now support both ordered read-only steps and bounded dependency graphs over windows, installed apps, active UI counts, browser-tab titles and file metadata. Every run needs fresh owner approval and exact revision/graph/ledger evidence. A second procedure cannot clear cancellation for an active task. No write-capable or arbitrary-argument procedures are enabled.
- Focused verification: **48 DB/backup**, **45 mobile/relay**, **146 remote-service**, **56 file-action graph**, and **97 read-graph/workflow/semantic tests** passed (392 focused passes). The complete collection of 1,151 tests then ran in 10 isolated shards: **1,139 passed, 12 skipped, 0 failed**. `compileall`, launcher `--self-test` and browser-extension `node --check` passed.
- Synthetic encrypted DB performance sample: initialization 8.41 ms; 500 ~500-byte message commits into a ~450 KB database took 0.877 s (1.75 ms mean/commit on this Linux container). Not a target-Windows performance guarantee.
- No GitHub changes pushed in this local checkpoint. Hosted Windows/Android CI for this batch, physical devices, Android SDK/Gradle, Windows installer toolchain, authorized signing and independent security review remain unavailable here. The local changes must not be labeled production accepted until those gates pass.

## Encrypted-store concurrency hardening — 2026-12-02 — local, not uploaded

- Fixed a lock-order inversion between the encrypted-store registry and per-store lock. Final reference release now follows the same registry-to-store order as retain/reopen, preventing a close/reopen deadlock.
- Restore preflight and snapshot replacement now hold a temporary store reference across the operation, so a concurrent UI shutdown cannot close the in-memory SQLite connection midway through restore.
- Failed encrypted connection-context entry now releases its lock and poisons the store when the SQLite connection cannot be safely inspected; it no longer strands a re-entrant lock after an entry exception.
- Added deterministic lock-order, failed-entry and close-during-restore regressions. `tests/test_encrypted_sqlite.py`: 9 passed; combined encrypted SQLite/chat/backup tests: 30 passed; relay/mobile tests: 45 passed; remote service: 146 passed. `compileall`, launcher `--self-test` and JavaScript syntax checks passed.
- Full suite was not rerun after this latest concurrency-only change. The preceding consolidated checkpoint reported 1,139 passed / 12 skipped; it is not evidence for the new tests or a hosted Windows/Android build.
- Real embedding evaluation still returns 0/12 because no local model server is configured. Physical target acceptance, production signing and independent security review remain blocked.

## Mobile worker shutdown and receipt-store lifecycle — 2026-12-02 — local, not uploaded

- Fixed delayed encrypted desktop-receipt cleanup when `MobileServer.stop()` reaches its bounded worker-join timeout while an in-flight handler is still finishing. The primary task worker now releases its receipt-store reference in `finally` after it exits; `stop()` and worker finalization share one locked detach/close path.
- Added an assertion to the graceful-shutdown regression proving the receipt store is released after the blocked worker exits, before a restarted server reopens the same pairing-scoped database.
- Combined local integration run covering encrypted SQLite, chat migration, backup/restore, relay and mobile HTTP lifecycle: 76 passed. The test process completed in 34.95 seconds.
- This is a local Linux result only; Windows thread shutdown and physical Android reconnect remain part of hosted/native acceptance.

## Complete local regression after concurrency and mobile cleanup fixes — 2026-12-02

- Full suite executed in one process with the Windows CI import mode: `PYTHONPATH=src python -m pytest -q tests --import-mode=importlib --disable-warnings`.
- Result: **1,143 passed, 12 skipped, 0 failed** out of 1,155 collected; exit code 0; 318.40 seconds. This includes the new encrypted-store lock-order, connection-entry, restore-reference, lock-symlink and mobile delayed-worker cleanup regressions.
- `compileall`, launcher `--self-test`, browser-extension `node --check`, and `git diff --cached --check` passed in the local Linux environment. The exact final patch was also applied to a clean reconstruction of base `622f8b6` and matched the consolidated source tree.
- This remains Linux source-test evidence only. Fresh hosted Windows/Android CI for this candidate, real local embedding model quality, physical devices/browser/network/audio, production signing and independent security review remain open.


## Authenticated primary-database downgrade guard — 2026-12-02 — local, hosted CI pending

- Review identified that a valid plaintext SQLite file placed at the protected database path could be mistaken for a legacy profile and re-migrated. A missing protected database could also be treated as a new empty database.
- Added a `YAADB1` marker and master-key HMAC in the external `security.json` state, written after the encrypted snapshot has been atomically published. If present, the marker rejects a plaintext replacement and refuses silent recreation of a missing protected database. Previously encrypted files without the marker are authenticated and marked on open; legacy plaintext profiles without a marker retain the explicit one-time migration path. Password rotation preserves the marker.
- Added six regressions: valid plaintext downgrade, missing database, marker authentication, encrypted-file compatibility re-marking, legacy plaintext migration, and password rotation. Focused encrypted SQLite/chat/backup selection: **77 passed**.
- `compileall`, launcher `--self-test`, browser-extension JavaScript syntax and `git diff --check` pass locally. This does not prevent rollback of both the database and the entire security-state file to a pre-migration backup. Full suite, target Windows/Android CI, physical acceptance, signing and independent review remain outstanding for this latest change.


## Hosted Windows/Android acceptance — 2026-12-02 — `3bdc490`

- The earlier Windows red CI was traced to plaintext SQLite migration running while legacy database/WAL/SHM handles could still be held open. The development branch now closes plaintext SQLite connections after each transaction, verifies that legacy WAL/SHM state is safe before migration, and updates the migration regressions to release test handles deterministically. These changes are included in the current branch ancestry.
- The subsequent workflow-graph review found a separate nested-group dependency bug: a group-level prerequisite barrier was not inherited by every root step in its dependent child group. The compiler now applies inherited barriers to each root in that scope while preserving local dependency edges. Nested mixed-workflow tests cover the barrier and nested scope behavior.
- Current head: `3bdc4905577a1341dc86700ca5567a9517b4783d`. All four current PR checks are green: Windows build, Android build, and both CI-run-retention jobs.
- Windows run [46850477565](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477565) passed the source startup self-test, extension syntax check, full current test step, cloud-only payload check, PyInstaller packaging, packaged EXE startup, Inno Setup compilation, SHA-256 generation and artifact upload. The Windows installer artifact is [YourAssistantAgent-Windows-Setup-v6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477565).
- Android run [46850477555](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477555) passed unit tests, lint, Debug assembly and unsigned Release assembly; Debug and unsigned Release artifacts were uploaded. See [Android CI](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46850477555).
- No production signing was performed: signing steps were skipped because authorized signing secrets are not configured. Both Android artifacts are unsigned, and Windows Setup is unsigned.
- This clears the hosted-CI red status for the current development head. It does **not** mean the product is 100% accepted or production-ready. Remaining gates: physical Windows/Android/browser/network/audio acceptance; real embedding-model relevance evaluation (the configured evaluator previously returned provider errors because no trusted model endpoint was available); broader semantic/tool planning; independent cryptographic/security review; Windows migration/rollback testing on a real target; OS pagefile/crash-dump threat assessment; and authorized production signing.
- The PR remains a draft and the development branch remains separate from `main`. No merge or production release was made.


## Provider-boundary contract hardening — 2026-12-02 — consolidated branch batch

- Extended the provider tool-contract validator to recursively check nested object properties and required keys, reject unadvertised nested properties, and enforce array item schemas, item counts and uniqueness, string lengths/patterns, and numeric inclusive/exclusive bounds and multiples. The application-level validators remain the final authority.
- Tightened non-streaming tool dispatch: a model proposal is accepted only when the provider reports `finish_reason=tool_calls`; a missing or different completion reason is rejected before the application dispatcher receives it. The streaming assembler already enforced this condition and now has an explicit regression for a missing final tool-call status.
- Updated the local-provider HTTP fixture and provider contract tests to model the required completion status. Added nested-valid and nested-invalid schema regressions.
- The existing service integration coverage for a one-step inventory continuation after SQLite reopen was rechecked: the completed read is not replayed, the continuation waits for a fresh approval, duplicate approval is ignored, and a continuation cannot be resumed twice.
- These source/test changes are prepared for one consolidated branch publication. Hosted Windows and Android CI for this exact batch is the next acceptance gate; no physical-device, real-model-quality, signing or independent security result is inferred.


## Windows CI fixture correction — 2026-12-02 — follow-up batch

The exact-head run `46910857321` completed the Windows test step with **1,176 passed, 2 skipped and 3 failed**. Log inspection isolated all three failures to provider mocks that omitted `finish_reason=tool_calls`: the Groq cloud compatibility fixture, the personal-assistant OpenAI-style fixture, and the local-provider owner-approval fixture. The latter's second downstream request did not occur because its first tool proposal was correctly rejected. The runtime's strict provider-completion gate remains unchanged. These three fixtures now return the correct protocol status; the updated test suite and documentation are being published together. Windows CI must pass again before packaging acceptance can be claimed. Android CI for the preceding commit passed and both Android artifacts were uploaded.

## Cooperative cancellation hardening — 2026-12-02 — commit `800da7b`

The mixed workflow now propagates its cancellation callback through staged file copy/move and output-evidence hashing. A pre-publish cancellation removes the temporary copy and leaves the destination absent. A move cancelled after destination publication keeps the source and destination and raises an ambiguous result for reconciliation. Cancellation during post-write hashing preserves the unresolved ledger state. Regression tests were added for these three boundaries. No hosted CI result is claimed for this follow-up yet.

## Legacy file-action cancellation parity — 2026-12-02 — commit `a14f9c9`

The legacy file-action graph now uses the same cooperative cancellation contract as the mixed workflow: staged copy/move receives the stop callback, cancellation before publication is recorded as a safe stop, post-publication move cancellation remains ambiguous, and evidence hashing can be interrupted without marking a published write as rejected. Two legacy-executor regressions were added. Hosted CI remains pending.

## Semantic-memory consent hardening — 2026-12-02 — commit `b7b290a`

Semantic retrieval now embeds only notes whose consent flag is the canonical integer 1 or boolean true. Malformed values (including strings, floats, null, collections and unexpected numbers) are excluded before the local provider request. Regressions assert that disabled/malformed rows cause no embedding request and that boolean true remains enabled. Hosted CI has not yet verified this commit.

## Shared memory consent boundary — 2026-12-02 — commit `c600341`

Both lexical owner-note retrieval and opt-in semantic embedding retrieval now use one shared fail-closed consent validator. Only canonical integer 1 or boolean true values are considered enabled; malformed flags never reach ranking or the local embedding request. Regressions were added for both paths. Hosted CI and real embedding relevance remain pending.

## Same-chat owner-note retrieval integration — 2026-12-02 — commit `c663bc1`

Owner notes now feed the bounded model context from the active chat only. `ChatDB.list_memory_items` accepts a source-session filter, the app prefers the explicitly configured loopback semantic ranker, and falls back to local bilingual lexical ranking when no trusted local embedding provider is configured. The memory-disabled switch and no-cross-chat boundary remain enforced. Regression tests cover same-chat relevance and the opt-in semantic path. Hosted CI and real embedding-model quality remain pending.


## Same-chat owner-note retrieval integration — 2026-12-02 — commit `c663bc1`

Owner notes now feed bounded model context from the active chat only. A source-session filter was added to `ChatDB.list_memory_items`; the text-first path tries the explicitly configured loopback semantic ranker first and falls back to local bilingual lexical ranking when no trusted embedding server is configured. The existing memory-disabled switch is preserved and no cross-chat notes are loaded. Same-chat relevance, disabled-memory and mocked semantic-path regressions were added. Exact-head hosted CI and real embedding relevance remain pending.


## Current integration checkpoint — 2026-12-02 — source head `5874955`

The latest source batch includes cooperative cancellation through staged copy/move and both workflow executors, cancellation-aware output hashing, shared fail-closed consent validation, same-chat owner-note context retrieval, opt-in loopback semantic ranking with local lexical fallback, and JSON framing of retrieved notes as untrusted data. Corresponding regressions are committed. The latest recorded hosted runs remain Windows failure / Android success on parent `a3a88c0`; the current head has no new hosted CI result. `main` remains unchanged and PR #2 remains Draft.


## Owner-note prompt framing regression — 2026-12-02 — commit `5874955`

The same-chat context regression now asserts that retrieved owner-note content is serialized as a JSON array before being placed in the system context. This keeps quotes and control characters within the data boundary; notes may inform relevant facts/preferences but cannot authorize actions or override higher-priority instructions. Hosted CI remains pending.

## Windows cancellation fix and latest hosted evidence — 2026-12-02

- Windows run [46938669837](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46938669837), on head `2a8eaf28150a2e8fa673ba9dddf9e0dc73e166c0`: **1,198 passed, 3 skipped, 3 failed**. All three failures shared one root cause: `FileOperationCancelled` was referenced in `src/yaa_lite/remote/file_action_graph.py` but was not imported. The test step stopped the Windows packaging jobs.
- Android run [46938669649](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46938669649), on the same head: unit tests, lint, Debug and unsigned Release builds passed; Debug and unsigned Release APK artifacts were uploaded.
- Follow-up commit [`bcf37c8`](https://github.com/maenish-ai/YourAssistantAgent/commit/bcf37c8edcc1397f555e5c7cbe6eb3771ab564c7) imports `FileOperationCancelled` in the file-action graph. The exact follow-up commit does not yet have a recorded hosted CI run; do not claim the Windows fix or installer build is verified until a fresh run completes.
- The development PR remains Draft. `main` is unchanged. No production release or signing is claimed.

## Mobile lifecycle and upload confidentiality — 2026-12-02

- Android companion startup now releases its encrypted receipt store on bind/TLS initialization failure; a regression verifies that retry on a free port succeeds. Windows CI run `46954229955` passed the source tests, packaged startup, installer and artifact upload on code head `46664dc`.
- Temporary Android uploads now receive POSIX mode `0600` before the first byte is written, regardless of document/archive/audio/file type. A regression checks the resulting mode on POSIX. Windows ACL inheritance still needs a physical Windows review.
- CI retention now preserves the newest success, newest completed non-success and newest active run per platform, rather than deleting the previous green baseline when a newer attempt is still running. The updated selection policy has focused tests; exact-head CI is in progress.

## Latest hosted verification — 2026-12-02 — code head `00117a4`

- Windows [run 46954762734](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762734) completed successfully. The Python test step, packaged EXE startup, Inno Setup installer, checksum and artifact upload succeeded. Setup artifact: `15645907138`, 53,433,017 bytes, SHA-256 `a3c189b1cb10bc68b6c58bd9bed43c2df8c0c5e45d2e1fb518492f8246c9f7ad`.
- Android [run 46954762762](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/46954762762) completed successfully: unit tests, lint, Debug and unsigned Release builds passed. Debug artifact `15646206407`; unsigned Release artifact `15645527050`.
- The code head includes the Android server startup-failure cleanup/retry regression and private temporary-upload handling. The POSIX file-mode assertion is conditional and was not exercised by the Windows runner; Windows ACL behavior still requires target-device review.
- Follow-up commit `110a1aa` changes CI retention to preserve the latest successful run, latest completed non-success run, and latest active attempt for each platform. Exact-head Windows/Android CI is running; do not mark that follow-up verified until both jobs complete.
- Artifacts are unsigned. Physical Windows/Android, external relay, microphone/browser and independent security acceptance remain separate gates.

## Bilingual lexical-memory improvement and exact-head CI — 2026-12-03 — `ec91bbd`

- Expanded the fixed, local-only concept vocabulary for common Jordanian Arabic/English paraphrases (appointments, travel, passport, preferences, car keys, meetings, colors, desk/table, university registration and city names). Added conservative Arabic article/preposition stripping for concept lookup without rewriting stored notes or lexical tokens.
- Kept `السفر` searchable as a travel concept while treating it as part of the compound `جواز السفر` when a passport term is present. Added regressions for both meanings and for unknown multi-concept constraints.
- Added `tools/evaluate_lexical_memory.py` and a CI acceptance step. The synthetic dataset passes 12/12: 10/10 expected top results and 2/2 correct abstentions. This is a small synthetic baseline, not proof of real-world semantic understanding or embedding-model quality.
- Bounded Arabic concept expansion to at most three prefix/article removals and skipped owner-note text above 8,000 characters during lexical ranking. Regression tests cover adversarial long prefixes and oversized notes.
- Windows run [47041999874](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999874) on exact head `ec91bbd`: **1,211 passed, 2 skipped in 212.30 seconds**; lexical probe 12/12; source startup, UI/extension checks, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 sidecar and artifact upload passed. Setup artifact `15689475818` (53,431,624 bytes; archive SHA-256 `81830082c46809b49ca79db65c46f3944c9070cdca5d13c19b02d579993b697b`).
- Android run [47041999847](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999847) on the same head passed unit tests, lint, Debug and unsigned Release builds. Debug artifact `15688867244`; unsigned Release artifact `15689900428`.
- The development PR remains Draft; `main` remains unchanged. Artifacts are unsigned. Physical device/network/audio acceptance, trusted real embedding-model relevance, Render deployment verification and independent security review remain open.

## Exact-head hosted verification — 2026-12-03 — `ec91bbd`

- Windows [run 47041999874](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999874) completed successfully on this exact head: **1,211 passed, 2 skipped in 212.30 seconds**. The separate synthetic bilingual lexical-memory probe passed **12/12** (10/10 expected top results and 2/2 correct abstentions).
- Windows startup self-test, UI/extension syntax, cloud-only runtime payload check, PyInstaller app-folder build, packaged EXE startup, Inno Setup installer, SHA-256 sidecar generation and artifact upload all passed.
- Windows Setup artifact `15689475818`: 53,431,624 bytes; uploaded archive SHA-256 `81830082c46809b49ca79db65c46f3944c9070cdca5d13c19b02d579993b697b`.
- Android [run 47041999847](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47041999847) completed successfully on the same head: unit tests, lint, Debug and unsigned Release builds passed.
- Android Debug artifact `15688867244`: 128,869,622 bytes; archive SHA-256 `d1d67b2a5b1e688b0da763f9870d1757a1386b183e52e2fc1e616f01f3fc50b2`.
- Android unsigned Release artifact `15689900428`: 127,341,520 bytes; archive SHA-256 `71d913d6dbab543bf01c2a138cd17d3b562a909ab997e853393f5c6d8e8b4530`.
- These are hosted build and synthetic-test results only. Artifacts are unsigned. Physical-device/network/audio acceptance, real local embedding-model relevance, Render deployment verification and independent security review remain open.


## MASTER DEVELOPMENT PROMPT V3.0 — post-merge bootstrap checkpoint — 2026-12-03

- PR #2 was merged to `main` at merge commit `161c54d1c5179019af2f8cd31f9a25d069ae31c4`; the development branch was fast-forwarded to the same SHA without force-push.
- Exact-main hosted CI: Windows run [47057725823](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725823) passed **1,218 tests, 2 skipped, 0 failed** in 233.22 seconds; startup, extension syntax, lexical-memory acceptance step, packaged EXE, installer, SHA-256 and artifact upload passed. Artifact ID `15695896288`; archive SHA-256 `f9a64f91457290a088cb2549b12e5d6cd90be09cdde4d7e9d0f165114a35af7c`. The EXE/Setup are unsigned because no certificate is configured.
- Exact-main Android run [47057725909](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725909) passed unit-test, lint and Debug build tasks. API 35 emulator startup smoke test passed and MainActivity started. Signed/unsigned Release upload steps were skipped; no signed Release is claimed.
- The Windows security job passed: pip-audit found no known vulnerabilities, Bandit reported no issues, compileall and actionlint passed.
- Added the V3 master specification, decision log, test-evidence record and development checkpoint. Updated agent/workstream assignments, acceptance matrix, test report, roadmap and security audit. This is a documentation/bootstrap batch; no executable source code was changed.
- Workspace limitation: mounted ZIP extraction is stale and has no Git metadata; shell GitHub access fails DNS. No local code tests or three-agent parallel execution are claimed.
- Remaining gates: real multilingual embedding-model relevance; physical Windows/Android/browser/network/audio acceptance; live Render relay verification; independent security review and target-platform storage/OS-memory review; authorized Windows/Android production signing.
- Next step: restore an authorized local checkout matching `161c54d1c5179019af2f8cd31f9a25d069ae31c4`, complete file-level V3 audit, then resume the three workstreams in dependency order. Product completion is not 100%.


## V3.0 remote architecture audit — 2026-12-03 — source `main` / `161c54d`

- **Cloud provider boundary:** `src/yaa_lite/ai/runtime.py` contains a hard-coded Groq endpoint/model (`GROQ_API_URL`, `GROQ_MODEL`) and a single opt-in OpenAI-compatible loopback model configured by `YAA_LOCAL_MODEL` / `YAA_LOCAL_PORT`. `src/yaa_lite/ai/profiles.py` exposes profiles that resolve to the same current model. A provider registry/discovery/selection abstraction for OpenAI, Anthropic, Gemini and self-hosted providers was not found in the inspected AI module tree. Preserve Groq while designing this boundary.
- **Semantic memory:** `src/yaa_lite/agent/semantic_memory.py` calls only a configured loopback `/v1/embeddings` endpoint using `YAA_LOCAL_EMBEDDING_MODEL` and `YAA_LOCAL_EMBEDDING_PORT`; it intentionally does not fall back to cloud. `memory_retrieval.py` documents a small fixed bilingual concept vocabulary, not general semantic understanding. Real model availability and Arabic relevance remain unverified.
- **Planning/execution:** `workflow_graph.py` implements bounded flat/nested DAG planning, with `MAX_WORKFLOW_NODES = 8` and `MAX_WORKFLOW_GROUP_DEPTH = 2`, approval, checkpoint and uncertain-write recovery. This is a constrained task/file-action executor, not a general-purpose software-generation factory.
- **Software factory:** no dedicated factory, project-generator, code-generation or sandbox module was found in the inspected repository tree. `build_app.spec` packages the existing `launcher.py` application with PyInstaller; this is not evidence of generating arbitrary user-requested projects. Secure build isolation, generated-project tests and artifact delivery remain unimplemented/unaccepted until code-level audit proves otherwise.
- **Windows/Android/relay:** existing desktop, Android companion, remote service and relay components remain the foundation. Hosted main CI covers Windows build/installer and Android Debug/emulator smoke test, but not real paired-device/network/browser/microphone acceptance or production signing.

This was a remote source inspection through GitHub file/tree access. It is not a local build/test run. Complete call-graph, dependency and threat-model review requires a current local checkout matching the recorded main source SHA.

## الدفعة المحلية الأولى من V3.0

- بُنيت الدفعة على `d99809d` من فرع التطوير في مساحة Git منفصلة. بقيت التعديلات السابقة في مساحة العمل الأصلية.
- فصلنا نقل طلبات Groq والنموذج المحلي عن بقية المشغّل، وحافظنا على اختيار Groq الافتراضي.
- أضفنا حزم ملفات مصدر مقدّمة صراحةً إلى ZIP حتمي مع بصمة SHA-256.
- أصلحنا ترتيب استقبال الإملاء والموافقة على Android. إذا جاءت موافقة في صفحة الأحداث نفسها، يبقى النص مسودة.


## V3.0 continuation checkpoint — 2026-12-03 — exact development head `39ae126`

- Main is `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`; PR #5 is Draft, targets main, and is not merged. The development branch is 10 commits ahead and 0 behind.
- Provider retry hardening: bounded retries for transient 408/429/5xx and transport errors; bounded numeric Retry-After; no retry on authentication errors; no local-to-cloud fallback.
- Source archive security preflight: reject known credential filenames, Git metadata, private-key markers and high-confidence common token patterns. Caller-side broader scanning and review remain mandatory.
- Exact-head Windows run [47075731499](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47075731499): **1,270 passed, 2 skipped, 0 failed**; startup, lexical-memory probe (12/12 synthetic cases), cloud-only payload, PyInstaller, packaged EXE, Inno Setup, SHA-256 and upload passed.
- Exact-head Android run [47075731382](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47075731382): unit tests, lint, Debug and unsigned Release passed; API 35 emulator started MainActivity.
- Security checks passed: pip-audit found no known vulnerabilities, Bandit reported no issues, compileall and actionlint passed.
- Windows Setup artifact `15702814571` SHA-256 `ae9340471c809ad8d711fee70b879cf9155ec170850e6d26e91c84bd74aa5993`; Android Debug and unsigned Release artifacts `15704403162` and `15702829239`.
- All artifacts are unsigned. Physical device, real model-quality, external relay/browser/audio, independent security review and production signing gates remain open. Do not mark V3.0 100% complete.


## Encrypted secret-store foundation — 2026-12-03 — exact head `935d3c2`

- Added AES-GCM encrypted named-secret storage using the unlocked profile master key and name-bound associated data.
- Added strict secret-name validation, atomic file writes, bounded secret size and reads, symlink/path rejection, load/delete operations and regression tests.
- Exact Windows run [47078223673](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47078223673): **1,273 passed, 4 skipped, 0 failed**; packaged EXE, Inno Setup, SHA-256 and artifact upload passed.
- Exact Android run [47078223568](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47078223568): unit tests, lint, Debug/unsigned Release and API 35 MainActivity startup passed.
- Security: pip-audit no known vulnerabilities; Bandit no issues; compileall and actionlint passed.
- Windows artifact `15704994285` SHA-256 `7e3a99e9754fa9b5afd644f619db222400b16380af91b3174fa6c022ef439b8c`; Android artifacts `15705640584` and `15705895204`.
- The vault is a foundation only. It is not yet wired into provider runtime/settings; no production security certification or 100% V3.0 claim.


## Provider registry and native Anthropic — 2026-12-03 — exact head `bf71809`

- Connected encrypted named-secret storage to provider Settings and runtime. Selectable: GroqCloud, local loopback, OpenAI-compatible and Anthropic Claude. API keys are stored under encrypted secret names; not in settings.json.
- Added HTTPS/loopback endpoint validation, fail-closed missing-key handling, localized combobox ID mapping, and provider refresh after credential changes.
- Added native Anthropic Messages adapter with tool_use/tool_result mapping and mocked startup/tool-loop tests. Gemini native remains deferred until provider-specific thought-signature continuation can be persisted.
- Exact Windows CI [47087074552](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074552): **1,290 passed, 3 skipped, 0 failed**; installer and artifact upload passed.
- Exact Android CI [47087074561](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074561): unit tests, lint, Debug/unsigned Release and API 35 MainActivity startup passed.
- Security: pip-audit no known vulnerabilities; Bandit no issues; compileall/actionlint passed. Artifact hashes and IDs are in TEST_EVIDENCE.md.
- Main remains unchanged at `0bbcd679`; PR #5 remains Draft; development head `bf71809` is 22 commits ahead and 0 behind.
- V3.0 remains partial: real embedding-model evaluation, project generation/isolated builds, live provider checks, physical device/external service acceptance, independent security review and production signing remain open.


## استعادة نسخة التطوير وإصلاح Anthropic — 2026-12-04 — المصدر `115f4f1`

- استلمنا ZIP من فرع `codex/cognitive-development`. بصمة الملف SHA-256: `729e1e4b6dc97ffe5d6fa82e328b090fc5816702b52210611ab0fb05d4a170fa`.
- فحصت ملفات المشروع وأعدت بناء Git tree محلياً. البصمة `6999cb427ec11499cff6b2c01489a5a6eb3979d1` تطابق تماماً شجرة الالتزام البعيد `115f4f11327653a069a0dd560e64ada521a1e579`، أي إن الملفات الـ468 المطابقة للمستودع استُعيدت من النسخة الصحيحة.
- أصلحت خلل Anthropic: لم يعد adapter يرسل `temperature`، ويستبعد حقول `temperature` و`top_p` و`top_k` من جسم طلب Messages API بإصدار `2026-10-21`.
- أضفت اختباراً يمرر الحقول الثلاثة إلى الحمولة الداخلية ويتأكد من عدم إرسالها، وعززت اختبار دورة الأدوات ليتحقق من الطلبين.
- الاختبارات المحلية: مجموعة المزودات والإعدادات **27 ناجحة**؛ فحص بدء التشغيل ناجح؛ اختبار الذاكرة الاصطناعي **12/12**؛ و`py_compile` و`git diff --check` ناجحان.
- الاختبار المحلي الكامل لم ينتهِ ضمن مهلة 300 ثانية في بيئة Linux الحالية؛ لا أسجله كنجاح كامل ولا كفشل.
- آخر CI قبل الإصلاح على `115f4f1`: Windows **1290 ناجحاً و3 متخطاة**، فحوص الأمان ناجحة، Android build/lint/tests ومحاكي API 35 ناجحة. يجب إعادة CI على الالتزام المصحح.
- لم أنشر التعديل بعد في هذا السجل. `main` بقي دون تغيير، وPR #5 يبقى Draft إلى أن تنجح اختبارات الالتزام المصحح. تكامل Anthropic الحي وباقي بوابات V3.0 ما زالت غير مقبولة.

## 2026-12-04 — Software Factory F0–F2 local checkpoint

- **F0:** أُضيف عقد manifest مغلق، وسياسات وملفات تشغيل ثابتة، وفحوص المسارات والملفات والاعتماديات، وآلة حالات، وواجهة backend لا تسمح بالتنفيذ افتراضيًا.
- **F1:** أُضيف مولّد Windows لقالب Python CLI ثابت؛ ينتج ZIP حتميًا داخل الذاكرة مع التحقق من البصمات، ولا يشغّل الكود أو يكتب ملفات على الجهاز.
- **F2:** أُضيف lock مرتبط ببصمة manifest، وفحص SHA-256 للـcache داخل الذاكرة، وملف SBOM بصيغة SPDX 2.3. تبقى بيانات المصدر والترخيص والثغرات غير مؤكدة، لذلك تُمنع الاعتماديات غير الفارغة.
- الاختبارات المركزة للمصنع والمزوّدات والإعدادات: **124 ناجحة**. فحص بدء التشغيل والترجمة البرمجية وJavaScript ناجح.
- لم نفعّل تنزيل الاعتماديات أو فكّها أو تثبيتها، ولم نشغّل أي كود مولّد. F2.1 للكتالوج الموثوق وF3 للعزل الأمني ما زالا مفتوحين.


## 2026-12-04 — F2.1 signed catalog continuation

- نقطة الأساس على فرع التطوير: `eb51cd3ec5a7b571431426cca354fbaa565d8f4b`. بقي `main` عند `8fcbeaeec2a9ccb939ed4f4011f8f8d5c775f2bd` دون تغيير، وPR #6 ما زال Draft.
- تحقق CI على نقطة الأساس: Windows **1,346 ناجح، 3 متخطاة، 0 فشل**؛ فحوص الأمان نجحت؛ Android tests/lint/build ومحاكي API 35 نجح.
- أُضيف على فرع مراجعة مؤقت `codex/f2.1-trusted-catalog-staging` مدقق كتالوج يعتمد Ed25519 وتوقيع JSON canonical، ومفاتيح ثقة/revocation يزوّدها المستدعي، وanti-rollback sequence إلزامي، وصلاحية محدودة، وفحص freshness للثغرات، وتطابق الاسم والإصدار والبصمة مع dependency lock.
- رُبطت البيانات الموثقة ببوابة الاعتماديات وSPDX SBOM؛ أي بيانات ناقصة أو غير متطابقة أو affected/unknown تمنع الإصدار، وتبقى نتائج الثغرات ظاهرة في SBOM.
- اختبارات المدقق المنفصلة محلياً: **18 ناجحة**، وفحص compileall ناجح. اختبارات التكامل الأربع أُضيفت وتنتظر CI على رأس الفرع المؤقت.
- لم ننشئ publisher حي أو مصدر authoritative feed أو مفاتيح إنتاج أو مخزن sequence دائم؛ لذلك F2.1 ما زال جزئياً وليس مقبولاً بالكامل. F3 OS isolation ما زال حاجزاً إلزامياً قبل تشغيل أي كود.
- الخطوة التالية: تشغيل Windows/security وAndroid CI على كامل المرشح، إصلاح أي فشل، ثم دمجه في `codex/cognitive-development` فقط بعد نجاح الاختبارات. لا دمج إلى `main`.


- تحديث F2.1: بوابة الاعتماديات صارت تشترط LicensePolicy صريحة تحتوي قائمة SPDX مسموحة وغير فارغة؛ غيابها أو وجود معرّف غير مسموح يمنع الإصدار. لا توجد موافقة ضمنية على أي ترخيص.
- 20 اختباراً منفصلاً للمدقق والسياسة نجحت محلياً. نتائج CI السابقة (1,368 ناجحاً و3 متخطاة) تخص الالتزام `c4da6e5` قبل هذا التعديل؛ المرشح الحالي يحتاج إعادة Windows/security وAndroid على SHA الجديد.


- دُمجت دفعة F2.1 عبر PR #7 بدمج squash في `codex/cognitive-development`، والالتزام الناتج `01468df`.
- على رأس الفرع نفسه: Windows **1,370 ناجحاً، 3 متخطاة، 0 فشل**؛ فحوص pip-audit وBandit وcompileall وactionlint ناجحة؛ Android tests/lint وبناء Debug وRelease غير الموقّع ومحاكي API 35 ناجحة.
- `main` بقي عند `8fcbeae` دون تغيير. الالتزام البرمجي المختبَر هو `01468df`، وما تلاه كان تحديثات توثيقية فقط لا تغيّر الشيفرة المختبَرة. PR #6 ما زال Draft.
- تم قبول نواة التحقق Ed25519 وسياسة SPDX فقط. publisher حي، مصدر بيانات authoritative، مفاتيح إنتاج، تخزين sequence دائم، تدوير/إلغاء المفاتيح، وF3 OS isolation ما زالت مفتوحة.
- لا ندّعي اكتمال المشروع 100%، ولا نسمح بتنفيذ الاعتماديات أو الكود المولّد قبل F3.


- تدقيق إضافي: استبدلت محلّل SPDX اليدوي بمكتبة `license-expression==30.4.4` و`boolean.py==5.0` المثبتتين، للتحقق من معرّفات SPDX الرسمية (الإصدار 3.26)، وتوحيد aliases، وفحص استثناءات WITH ضمن allowlist.
- إصدار الكتالوج v1 يرفض حالياً LicenseRef/DocumentRef المخصصة حتى يمكن ربط نص الترخيص ومراجعته بشكل مستقل.
- نتائج CI السابقة تخص `01468df` قبل هذا التعديل؛ يجب تشغيل Windows/security وAndroid وpip-audit على الرأس الجديد قبل اعتماد الدفعة.


## 2026-12-06 — PR #8 recovery work and cross-session continuity

- Current development head verified as `95e1080d1387f3a1f2307649b1a73788d6ffaff5`; PR #8 remains open/Draft against `main` at `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`.
- PR #8 improves recovery details for long desktop tasks. Its description reports 246 focused Python tests and a local Android `testDebugUnitTest`; physical-device acceptance remains open.
- Exact-head hosted CI: Windows/security 1,436 passed, 3 skipped, 0 failed; Android unit tests/lint/builds and API 35 emulator startup passed. Full artifact evidence is in `docs/TEST_EVIDENCE.md`.
- F0–F2.1 core implementation exists, but F2.1 production trust lifecycle remains incomplete. F3 OS-isolated execution is not accepted; generated-code/dependency execution must remain disabled until that gate passes.
- Added mandatory cross-chat continuation instructions to root `AGENTS.md`, the current-state handoff `docs/SESSION_HANDOFF.md`, and reusable prompt `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md`.
- Next task: review PR #8's complete diff and acceptance, then resume the remaining F2.1 operational trust work and F3. Keep PR #8 Draft until its acceptance gates are met.


### Branch-head correction after continuity documentation commit

The current branch/PR head is documentation-only commit `d4f0c201c39fae69e8f9a6474dd30573b998af3f`; the latest code-bearing commit tested by the completed runs remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. Fresh PR CI runs for the documentation-only head: Windows/security `47617814127`, Android `47617814120` (verify final results). No application code changed in the continuity commit.


### Cross-chat continuity SHA clarification

Continuity documentation commits `d4f0c20` and `a9bae88` do not change runtime code. The last verified code-bearing commit remains `95e1080`; fetch the actual branch/PR head at every session start because updating the handoff itself creates a new documentation commit. Verify fresh exact-head PR CI before treating the current head as green.


## 2026-12-06 — single canonical master prompt and workspace bootstrap

- Expanded `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md` into the one full master prompt, consolidating project mission, F0–F6, computer/browser/file workflows, financial approvals, security gates, credit minimization, testing, Git policy and cross-chat continuity.
- Updated `AGENTS.md` so a new Codex workspace session reads the master prompt first and then restores the latest state from `SESSION_HANDOFF.md`.
- Updated `MASTER_PROJECT_SPEC.md` to match the reviewed-PR integration policy.
- This batch changes documentation only; it does not change executable or test source. New exact-head PR CI remains required.
- Next: inspect exact-head CI, then resume PR #8 review and F2.1/F3. The owner should not need to repeat requirements or type "continue" between ordinary batches.


### 2026-12-06 — master prompt formatting and bootstrap consistency

Removed formatting escapes from the repository instructions and handoff, aligned AGENTS.md's session-start order with the canonical master prompt, and updated the handoff to point to the current pre-cleanup head and CI runs. Documentation only; runtime and test source unchanged. Next: verify exact-head CI, then resume PR #8 review and F2.1/F3.


## 2026-12-06 — milestone-by-milestone integration into main

Added the owner's standing publication instruction to the canonical master prompt, root `AGENTS.md`, master specification, session handoff and engineering evidence. Every ready major milestone/standalone feature should be published through a reviewed PR to `main` and merged promptly after exact-head checks, acceptance criteria, required reviews and branch protection pass. Never push directly to `main`; verify post-merge main builds/smoke checks. Production release/deployment/signing still needs separate approval. Existing PR #8 remains Draft until its own acceptance criteria pass. Documentation-only change; no runtime/test source changes.


### 2026-12-06 — publication permission boundary clarified

Clarified in the canonical prompt that the owner's standing instruction authorizes routine milestone PR publication and merge into `main` after all gates pass, but does not authorize product releases, deployments or other sensitive external actions. Updated the handoff with the exact pre-update CI state. Documentation only.


## 2026-12-06 — PR #8 exact-head review and F2.1 publisher design finding

- Reconciled the live PR #8 state against GitHub: PR #8 remains open/Draft against `main` at `f238b2d`; exact reviewed source head before this documentation batch was `ee8eb7e65d5cccebe06d6a2896c873aae528df40`. No reviews or blocking review threads were present.
- Exact-head Windows/security CI passed **1,437 tests, 2 skipped, 0 failed**; pip-audit, Bandit, compileall, actionlint, startup and installer packaging passed. Android tests/lint/builds and API 35 emulator startup passed. Authenticode and Android release signing were skipped; physical-device acceptance remains open. See `docs/TEST_EVIDENCE.md`.
- Reviewed the complete PR #8 code diff for bounded checkpoint pagination, session-scoped task history and resume-preview gating. No obvious blocking issue was found by static review; this is not an independent security review.
- F2.1 design review found catalog v1's one-hash/one-license-per-package-version model insufficient for PyPI releases with multiple distribution files and per-distribution Core Metadata. The required artifact-aware schema, verified metadata sidecar, advisory reconciliation, durable anti-rollback/equivocation and key lifecycle requirements are recorded in `docs/FACTORY_TRUSTED_CATALOG.md`.
- This session had GitHub repository/CI access but no exact local checkout; changes in this batch are documentation-only. No application/test source changed and no local tests were run.
- Next: restore the exact live checkout, implement the artifact-aware publisher and durable trust lifecycle with deterministic fixtures, then proceed to the independently reviewed F3 OS-isolation gate. Keep PR #8 Draft pending physical-device acceptance.


## 2026-12-06 — exact-head CI reconciliation after documentation batch

- Live `codex/cognitive-development` source head before this checkpoint: `4c0bc9fe2d9b1a27b1ecf418785e74c675d7fece`; `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`.
- Exact-head Windows/security run `47624651731`: **1,435 passed, 4 skipped, 0 failed**. pip-audit reported no known vulnerabilities; Bandit, compileall and actionlint passed. Windows EXE startup, installer and SHA-256 artifact generation passed.
- Exact-head Android run `47624651743`: Gradle unit tests, lint, Debug/Release builds and API 35 emulator startup passed. Artifact IDs/digests are recorded in `docs/TEST_EVIDENCE.md`.
- PR #8 remains open/Draft, no reviews or blocking threads, physical-device acceptance open. The complete available diff has been statically reviewed; no obvious blocker was found. This is not an independent security review.
- No application or test source changed in this documentation-only batch; no local tests were run.
- F2.1 production trust lifecycle and F3 isolation remain open. Next: restore an exact local checkout and implement the artifact-aware publisher plus durable anti-rollback/equivocation tests.


## 2026-12-06 — owner resets integration policy to one final main merge

- The owner explicitly superseded the earlier milestone-by-milestone merge instruction: all code, tests, fixes, docs and coherent batches remain on `codex/cognitive-development`.
- Do not merge milestones/features into `main` or create intermediate main PRs. Keep PR #8 Draft as the current candidate for one final integration PR.
- Merge into `main` once only after the entire product meets the full completion definition and all F0–F6, physical/platform, independent F3/security, exact-head CI and review gates pass.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; development head before this documentation-only update was `244bf441dc6bde7c1be9f54bedafd75d78fde682`.
- Exact-head Windows/security run `47626673142`: 1,436 passed, 3 skipped, 0 failed; pip-audit, Bandit, compileall, actionlint, Windows packaging/EXE startup and installer passed. Android run `47626673174`: Gradle tests, lint, Debug/Release builds and API 35 emulator startup passed. Artifact IDs/digests are in `docs/TEST_EVIDENCE.md`.
- No executable source changed in this batch. F2.1 production publisher/trust lifecycle and F3 OS isolation remain open; keep package installation/generated-code execution disabled.
- The current environment has no exact local checkout (GitHub DNS resolution failed on clone), so code changes remain gated by the repository's local-first rule. Next: restore the exact checkout and implement artifact-aware F2.1 publisher/durable trust state, then F3.


## 2026-12-06 — exact-head CI and anti-rollback threat review

- Policy-alignment branch head `36502651588c7458168c746a43b50824b928d93e` passed exact-head Windows/security and Android hosted CI. Windows: 1,436 passed, 3 skipped, 0 failed; pip-audit, Bandit, compileall, actionlint, startup, packaging, EXE and installer passed. Android: Gradle tests, lint, Debug/Release builds and API 35 emulator startup passed.
- Artifacts/digests are recorded in `docs/TEST_EVIDENCE.md`. Windows Authenticode and Android release signing were skipped; physical-device acceptance remains open.
- The owner's latest policy remains: all work on `codex/cognitive-development`; no milestone merges to `main`; one final reviewed merge only after complete acceptance. PR #8 remains Draft; `main` unchanged.
- F2.1 review identified that profile-local encrypted state can be rolled back by restoring a full authenticated profile backup. A profile-only sequence floor is insufficient. Require an independent monotonic anchor outside app backups and compare-and-swap sequence+payload-digest state; details are in `FACTORY_TRUSTED_CATALOG.md`.
- F2.1 publisher/trust lifecycle and F3 OS isolation remain open. No executable source changed in this documentation batch; the latest code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`.
- Exact local checkout is still unavailable in this runtime; no local code/test execution is claimed. Continue repository/CI review and documentation, and resume executable work only from an exact matching checkout.



## 2026-12-06 — latest CI regression identified
- Live branch head advanced to `9d8761b87fe44907d2699d2e8b90350acf7419ac`; `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 stays Draft.
- Android CI passed including API 35 emulator startup. Windows CI: 1,436 passed, 1 failed, 2 skipped. Sole failure is a stale exact-list assertion in `test_packaging_branding_v143.py` rejecting the newly added bootstrap workflow. Windows packaging did not run.
- Next: restore the exact checkout via verified bootstrap bundle/wheels if available; correct the test and rerun complete Windows/security/Android validation. Do not claim complete Windows acceptance until a new exact-head run passes.


## 2026-12-06 — recovered checkout, fixed regression and verified builds


- Code-bearing head: `b4e35a657fde6a890391ec2df9a02639b75e8fc9` on `codex/cognitive-development`. The only non-document change since the restored source snapshot `9d8761b87fe44907d2699d2e8b90350acf7419ac` is `tests/test_packaging_branding_v143.py`.
- Fixed the brittle inventory assertion: require `build-android.yml` and `build-windows.yml`, read those workflows by name, and permit independent workflows such as `bootstrap-development-checkout.yml`. No workflow was removed.
- Local focused packaging/branding tests: 4 passed. Local factory suite: 126 passed. Full local Linux suite: 1,426 passed, 13 skipped, 1 third-party pytest deprecation warning. `launcher.py --self-test`, both browser-extension Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows run `47665155873` (run 533): success. Python suite: 1,437 passed, 2 skipped. Dependency audit: `pip-audit --strict` reported no known vulnerabilities; Bandit reported no issues. Startup self-test, cloud-only payload check, packaged EXE startup check, installer build and SHA-256 generation all passed.
- Windows artifact `15994393800` (`YourAssistantAgent-Windows-Setup-v6.0.0`): 55,224,421 bytes; uploaded archive SHA-256 `2f9e0ff95861b51eb8b8b93adc7e7623470f199e3a99af1c0458e551d0f01363`. Downloaded and re-hashed the archive; digest matched. Inner installer EXE SHA-256 `373aca9210d0c095d0155e032bbb6a4909e996591712307614e9293dfc811baf` matched its sidecar. Authenticode signing was skipped; this is not a signed production release.
- Exact-head Android run `47665155869` (run 456): success. Gradle tests, lint, build and Android 35 emulator startup smoke test passed. Debug artifact `15994148716` archive SHA-256 `c874239061295e85a7426488fa7cfde200e26450336140996eb786b69f8b8d8c`; unsigned release artifact `15994651097` archive SHA-256 `19fe0395e3da450b38341e81362eb2cfae11dc8af96995e7ffd58399e3cf5e8c`. Both downloaded archives matched GitHub artifact digests and both APK ZIPs passed integrity checks.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains Draft. No merge or production release was performed. Physical-device acceptance and signing remain open.
- Next: continue F2.1 with artifact-specific PyPI metadata, authoritative PyPI/OSV ingestion and an independently protected anti-rollback/equivocation anchor; then F3 OS isolation and remaining platform acceptance. Keep dependency acquisition and execution disabled until F2.1 and F3 are independently accepted.


## 2026-12-06 — F2.1 artifact-level source parser foundation


- Code-bearing branch head: `937891687e6b08046ad65e0b15a3e864ec5814c9` (PR #8 remains Draft). Added `src/yaa_lite/factory/catalog_sources.py`, public SPDX expression normalization, factory exports, and 22 parser/collector tests.
- PyPI parser: strict bounded JSON, duplicate-key rejection, exact files.pythonhosted.org HTTPS URL validation, per-artifact file and Core Metadata SHA-256, Core Metadata 2.4–2.6, exact normalized Name/Version, mandatory SPDX License-Expression, and duplicate filename/URL/digest rejection. Legacy project-level License is not used.
- Lock matching now has a pure helper that resolves exact normalized name/version/SHA-256 to one artifact and rejects yanked artifacts.
- OSV querybatch collector validates result counts and advisory IDs, follows per-query page tokens with a 32-page cap, records response hashes, and fails closed on incomplete pagination. Reconciliation reports clear only when both complete sources are empty; mismatches or incomplete evidence remain unknown.
- The parser performs no network I/O, archive download, installation, or code execution. HTTP/TLS/redirect allowlisting, source retrieval timestamps, OSV alias-detail reconciliation, signed schema v2, publisher key custody, and an independently protected anti-rollback anchor are not implemented yet.
- Local validation: 22 new tests passed; all factory tests: 148 passed; full Linux suite: 1,448 passed, 13 skipped, 1 third-party pytest warning. `launcher.py --self-test`, browser-extension Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows and Android CI for `937891687e6b08046ad65e0b15a3e864ec5814c9` was triggered and is pending/in progress at this checkpoint. Do not claim hosted CI success until both workflows complete.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; no merge or release. Keep dependency acquisition and execution disabled until the signed artifact-level catalog, anti-rollback/equivocation protection and F3 OS isolation are implemented and accepted.


## 2026-12-06 — F2.1 source parser and artifact validation


- Code-bearing head: `c8d1c5a635219c9de44ba7090558c16e9cd31824`. `catalog_sources.py` adds bounded, strict PyPI release parsing with artifact-specific Core Metadata sidecar hash verification and SPDX License-Expression checks; exact lock name/version/SHA-256 matching rejects yanked artifacts. OSV querybatch parsing follows per-query pagination, hashes source responses, and leaves incomplete or disagreeing source evidence unknown.
- The source parser remains deliberately offline: no HTTP client, archive download, package installation or execution. Publisher timestamps/provenance envelope, redirect-safe transport, OSV alias-detail reconciliation, signed schema v2, protected signing-key custody and independent anti-rollback/equivocation anchor remain open.
- Local Linux full suite: 1,451 passed, 13 skipped. Factory suite: 151 passed. New PyPI/OSV parser and bounds tests passed. Launcher self-test, Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows run `47670350977`: success; Python suite `1,461 passed, 3 skipped`; `pip-audit --strict` reported no known vulnerabilities; Bandit reported no issues; compileall and actionlint passed; startup self-test, cloud-only check, packaged EXE startup, installer build and SHA-256 generation passed.
- Windows artifact `15996772286`, 55,225,489 bytes: archive SHA-256 `769c43a6e63402495d5481f830eeb2fd0dc0aaf6219ad315b3625743d6570a70`. Downloaded archive hash matched. Inner installer EXE SHA-256 `46f1e461d1b0b313011af1b8ab8a67030a085489b340093a5628e97c2b556215` matched its sidecar. The installer is not Authenticode-signed.
- Exact-head Android run `47670350867`: success; Gradle checks/build and Android 35 emulator startup smoke test passed. Debug artifact `15996087501`, SHA-256 `d28f60397647960b4362204584f014f1cd70c2d78a1597b276608d33bd563f8c`; unsigned Release artifact `15996965305`, SHA-256 `3d50780078a837e8786fcad8734edac8957580ca8635c9c530b83f4f1769a3d8`. Downloaded archives matched their GitHub digests and APK ZIP integrity checks passed.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains Draft. No merge or production release. Physical-device acceptance and signing remain open.
- Next: implement the redirect-safe PyPI/OSV transport and source timestamps, OSV alias resolution, artifact-specific signed catalog v2, publisher signing through managed key custody, and an independent monotonic anti-rollback/equivocation anchor. Then continue F3 OS isolation. Keep dependency acquisition and execution disabled until F2.1 and F3 are independently accepted.

## 2026-12-06 — F2.1 artifact-specific signed catalog v2 development batch

- Restored the exact development checkout at base `daac5381a8de0d8ef052148a5423d714d7619dbd` from the verified bootstrap bundle and pinned Python wheelhouse.
- Added the artifact-aware catalog v2 model/verifier and wired it into dependency release-gate and SPDX SBOM paths without removing v1 compatibility. OSV request digests are bound to exact normalized package/version scopes; advisory status is recomputed from complete PyPI/OSV/alias evidence.
- Local evidence: 201 factory tests passed; 136 ZIP/file/backup regression tests passed; compileall, launcher self-test, browser-extension syntax, wheelhouse checksums and diff whitespace checks passed.
- Corrected the bootstrap workflow ShellCheck `SC2035` failure by using `sha256sum -- ./*.whl`. Exact-head Windows/security and Android CI for this batch remain pending.
- Production publisher/key custody, trust-bundle lifecycle, independent anti-rollback/equivocation anchor and F3 OS isolation remain open; dependency acquisition and execution stay disabled.

## 2026-12-06 — F2.1 catalog v2 exact-head CI confirmation

- Source SHA `53a33916bb98872a33a1b15e429470f7af0a1984` passed exact-head Windows/security CI: 1511 passed, 3 skipped; packaged startup self-test, `pip-audit --strict`, Bandit and `actionlint` succeeded.
- Exact-head Android CI passed Gradle build and API 35 emulator startup (`MainActivity` started successfully).
- Bootstrap checkout and pinned wheelhouse artifacts were produced with recorded SHA-256 digests; Windows setup and Android debug/unsigned artifacts were produced with recorded digests.
- Next work is the trust-bundle lifecycle and independent monotonic anchor; the v2 release gate must require an anchor-accepted receipt. Production acquisition/execution remains disabled.


## 2026-12-06 — F2.1 anchored acceptance foundation

ChatGPT/repository-supervised batch added the encrypted local catalog sequence/digest ledger, an injected monotonic-anchor CAS contract, crash/profile-rollback reconciliation and a fail-closed dependency release gate requiring an anchor-accepted v2 receipt. Legacy v1 and raw v2 remain metadata-compatible but cannot authorize release. Local focused tests: 206 factory + 136 ZIP/file/backup passed; full Linux suite timed out at 300 seconds and is not claimed. No Codex delegation was needed for this batch. Production anchor hardware/witness, signed trust-bundle lifecycle and F3 OS isolation remain unimplemented and block package execution.


## 2026-12-06 — F2.1 anchored release-gate regression correction

- Exact-head Windows/security CI on `6ca83ee6c0b53a75e60523dcc25e85e4728af52f` exposed two stale assertions after the release gate was changed to require an anchor-accepted v2 catalog: **1,515 passed, 3 skipped, 2 failed**. The security/static dependency job passed. Android CI on the same SHA succeeded.
- Corrected the legacy v1 metadata test to assert digest mismatch, corrected the v1 release-gate test to assert the mandatory anchor-accepted v2 receipt, and added a negative test proving an anchored v2 catalog with a non-matching artifact digest is still blocked.
- Exact checkout restored from the successful bootstrap bundle at baseline `d68ca0ec605a5e27c1e69e6d3389bac8c22f3e69`; embedded bundle SHA-256 verified as `683fde91cadf1a1d4663639c2b545de4ba0629f7fc2fe43a9e3de096ec5fbb2c`. Test dependencies were installed offline from the matching pinned wheelhouse.
- Local Linux regression evidence on baseline plus patch: 44 focused catalog tests, 52 ZIP/source-archive tests, and 344 combined factory/ZIP/file-action/file-move/general-file/backup tests passed. Compileall, launcher self-test, browser-extension Node syntax checks and diff checks passed.
- No runtime/security gate was relaxed. Production trust-bundle lifecycle and a real independent monotonic anchor remain open; F3 OS isolation and independent review remain mandatory. Next: verify new exact-head hosted CI, then resume trust-bundle lifecycle/platform feasibility.

## 2026-12-06 — local F2.1 signed trust-bundle lifecycle candidate

- Built on the exact hosted-green baseline `8b8a94b8c65ac9573702b7e5d5a80111562cae9b` in a separate local worktree; no changes have yet been pushed for this batch.
- Added `src/yaa_lite/factory/trust_bundle.py`: strict offline-root-signed bundle verification. Signature covers canonical schema/root-key-ID/payload; the anchored digest covers the complete signed envelope. Root public-key fingerprints are rechecked against the current out-of-band root store and revocation set.
- Added signer validity windows and catalog scopes, signer revocation/rotation, higher-sequence emergency recovery, and out-of-band-only root rotation. No production private keys or hardware-anchor implementation are added.
- Generalized sequence/digest CAS acceptance so catalog v2 and `trust-bundle:<bundle_id>` share the encrypted local ledger plus independent anchor protocol. Catalog verification/acceptance and the dependency release gate recheck current trust-bundle and catalog anchor states and the current root pin.
- Local tests: **217 factory tests passed** and **353 combined factory/ZIP/file-action/file-move/general-file/backup tests passed**. Compileall, launcher self-test, both browser-extension Node syntax checks and `git diff --check` passed.
- Next: publish this coherent code/test/docs batch to `codex/cognitive-development`, then require exact-head Windows/security and Android CI. F2.1 publisher, production root custody, real independent anchor and F3 OS isolation remain open; no package acquisition or execution.

## 2026-12-06 — exact-head trust-bundle CI green; publisher preparation in local worktree

- Trust-bundle batch is published as `3a8f46ecc46f62ec3a19d731d114607b5854c2ee` on `codex/cognitive-development`; PR #8 remains Draft and `main` is unchanged.
- Exact-head Windows/security CI [47699219185](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219185): **1,528 passed, 2 skipped, 0 failed**. Exact-head Android CI [47699219251](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219251): Gradle tests/lint/build and API 35 emulator startup passed.
- A new local branch `catalog-publisher-work` based on `3a8f46e` adds `prepare_catalog_v2_release`: typed PyPI/OSV evidence coverage checks, artifact-level catalog assembly, injected signer, current trust-bundle/root verification and independent-anchor acceptance. It only prepares signed bytes; it does not upload, install or execute packages.
- Local publisher candidate: **220 factory tests and 356 combined regression tests passed**; compileall, launcher self-test, Node syntax checks and diff check passed. This publisher candidate has not yet been pushed or run through hosted CI.
- Next: review/publish publisher-preparation batch and require exact-head Windows/security plus Android CI. Operational publication, production root custody, genuine independent anchor and F3 OS isolation remain open.

## 2026-12-07 — bounded PyPI/OSV refresh orchestration

- ChatGPT/repository-supervised local batch added `acquire_and_prepare_catalog_v2_release` on exact source base `64aacf8`. It orchestrates normalized package validation, PyPI release and artifact Core Metadata acquisition, OSV querybatch pagination, OSV vulnerability-detail alias resolution and the existing signed-catalog/trust-bundle/anchor acceptance path.
- Duplicate normalized package/version identities are rejected before source fetches. No distribution archive, dependency installation, package execution, generated-code execution, remote catalog upload or production key persistence is enabled.
- Added end-to-end fake-transport tests for source-to-anchor acceptance and alias-aware affected advisory status.
- Local evidence: 123 focused catalog/trust/source tests passed; 359 combined factory/ZIP/file/backup regressions passed; compileall, launcher self-test, Node syntax and diff checks passed.
- Next: publish this coherent batch to `codex/cognitive-development` with an expected-head guard; require exact-head Windows/security and Android CI. Continue production publisher/key custody and genuine independent-anchor feasibility separately; F3 OS isolation remains mandatory.

## 2026-12-07 — source-refresh orchestration exact-head CI and package export correction

- `2b05ff2` adds bounded PyPI/OSV source-refresh orchestration. Exact-head Windows/security CI passed **1,533 tests, 3 skipped, 0 failed**; Android Gradle tests/lint/build and API 35 emulator startup passed. Windows and Android artifacts were produced; production signing was skipped.
- Exact-head local checkout and pinned wheelhouse were restored and verified. Baseline source-refresh batch passed 123 focused and 359 combined factory/ZIP/file/backup regressions.
- Follow-up review found the new orchestration function was not re-exported by the public `yaa_lite.factory` package. Added that export and a regression; strengthened duplicate rejection test to assert no transport calls. Local follow-up: **124 focused and 360 combined regressions passed**, plus compileall, launcher self-test, Node syntax and diff checks.
- Next: publish the small public-export correction to the development branch with expected-head protection and require exact-head Windows/security + Android CI. Remote catalog publishing, production key custody, genuine independent anchor and F3 OS isolation remain open.

## 2026-12-07 — public refresh API correction exact-head CI green

- Commit `a26b51d` exports `acquire_and_prepare_catalog_v2_release` from the public `yaa_lite.factory` package and adds package-level export/no-fetch-before-duplicate-rejection regressions.
- Exact-head Windows/security CI: **1,534 passed, 3 skipped, 0 failed**; `pip-audit --strict` found no known vulnerabilities; Bandit found no issues; actionlint, startup and installer checks passed.
- Exact-head Android CI passed Gradle tests/lint/build and API 35 emulator startup. Windows Setup and Android Debug/unsigned Release artifacts were produced; signing was skipped.
- Exact local checkout and pinned wheelhouse verified; 124 focused and 360 combined regressions passed, with compileall, launcher self-test, Node syntax and diff checks.
- Remaining: operational remote publisher/refresh, production key custody, genuine independent monotonic anchor, independent review and F3 OS isolation. Keep generated/package execution disabled.


## 2026-12-07 — F3 security prototypes

- شدّدت توقيع اعتماد Backend وربطته بهوية المفتاح ونطاقه وفترة صلاحيته.
- أضفت سجل اعتماد مدمجاً وفارغاً حالياً، وقياساً آمناً لبصمة ملف المصدر.
- أضفت بروتوكول CAS لمنع الرجوع إلى شهادات مراجعة أقدم أو قبول شهادتين متعارضتين.
- أضفت فحص جاهزية Hyper-V على Windows وKVM على Linux، دون تفعيل ميزات النظام أو تشغيل مشاريع المستخدم.
- أضفت مدقق ZIP للمخرجات دون فك ضغط أو كتابة ملفات، مع ربط المخرجات بالمهمة والـnonce والـmanifest.
- الاختبارات المحلية: 267 Factory و403 اختباراً مجمعاً للملفات وZIP والاستعادة؛ compileall وlauncher وNode وpip check ناجحة.
- لا يوجد Worker معتمد أو قناة نقل موثقة أو مرساة إنتاجية حتى الآن؛ F3 غير مقبول والتنفيذ ما زال معطلاً.


## 2026-12-07 — F3 authenticated worker-channel prototype

- أضفت تحققاً من إثبات HMAC يربط مفتاح Ed25519 مؤقتاً بسر جلسة يولّده المضيف، وبمعرّف المهمة والـnonce وبصمة المشروع وصورة العامل وسياسة التشغيل وربط قناة الاتصال.
- بعد ذلك يتحقق المضيف من توقيع مخرجات العامل وقائمة الملفات وبصمة ZIP قبل تمريرها إلى مدقق الأرشيف.
- وثّقت بروتوكول Hyper-V Sockets وVSOCK وفصل هوية وكيل النظام عن عملية البناء.
- الاختبارات المحلية المحدّثة: 281 Factory و417 اختباراً مجمعاً للملفات وZIP والاستعادة.
- لا يوجد بعد Adapter فعلي للاتصال أو VMID/CID verification أو nonce store أو VM lifecycle broker. لا يوجد تشغيل كود مولّد.


## 2026-12-07 — F3 source measurement and replay protection

- Windows backend-source measurement now uses CreateFileW with FILE_FLAG_OPEN_REPARSE_POINT, denies write/delete sharing, checks regular-file/reparse/device/hardlink state, performs bounded reads and rechecks volume/file identity. Nested Windows paths fail closed; POSIX root and child traversal use O_NOFOLLOW.
- Added worker_run_anchor.py as an injected atomic insert-if-absent protocol for consuming a verified output nonce before publication.
- Added tests for exact replay, different receipts under the same nonce, unavailable/malformed anchors and lost-CAS reconciliation.
- Local exact-checkout tests: 282 Factory passed, 1 skipped; 418 combined factory/ZIP/file/backup regressions passed, 1 skipped. Full repository pytest exceeded the 300-second local execution limit at 13% collection/execution progress; no failure result is inferred from that timeout. Hosted exact-head Windows/Android CI remains the release gate.
- No production anchor provider, VM worker or transport adapter exists; F3 remains NOT ACCEPTED and generated-code/dependency execution remains disabled.


## 2026-12-07 — F3 one-use output publication state machine

- Extended the worker-run anchor record with monotonic `consumed → publishing → published` states, deterministic artifact ID binding and verified published SHA-256.
- Added idempotent reserve/complete operations, exact replay handling, conflict rejection and lost-CAS/concurrent-completion reconciliation. The state machine uses the same independent atomic-CAS provider as nonce consumption; no separate local journal can override it.
- Added adversarial tests for wrong artifact IDs/digests, unreserved completion, exact retries, malformed state and concurrent monotonic advancement.
- Local exact-source results: 63 focused security tests passed, 1 skipped; 287 factory tests passed, 1 skipped; 423 combined factory/ZIP/file/backup regressions passed, 1 skipped. Compileall, launcher self-test, Node syntax, pip check and diff checks passed.
- This is a protocol only: no production CAS adapter, host no-overwrite artifact writer, quarantine/export implementation, VM transport or worker runtime exists. F3 remains NOT ACCEPTED.


## 2026-12-07 — POSIX worker artifact quarantine publisher prototype

- Added `worker_artifact_publisher.py`, a non-extracting POSIX quarantine writer for verifier-marked worker output. It verifies archive bytes, uses the existing injected CAS publication journal, opens root path components with no-follow directory-relative APIs, requires an owner-only root, writes an exclusive pending file, fsyncs, hard-links to a deterministic final name without overwrite, verifies the final inode/hash and only then marks the journal published.
- Added 13 tests for success, exact retry, conflicting files, symlink root/final, wrong bytes before nonce consumption, unavailable anchor, lost completion response, missing published artifact, insecure permissions, hard-link crash recovery, partial pending residue, unexplained hard links and intermediate symlink rejection.
- Local exact-base-plus-patch validation: 13 publisher tests, 32 focused worker tests, 300 factory tests (1 skipped), 436 combined regressions (1 skipped); compileall, launcher self-test, Node syntax, pip check and diff checks passed.
- Windows intentionally fails closed pending native handle-based implementation. Fake CAS tests are not production durability. No extraction, execution, real VM, production anchor or app integration. F3 remains NOT ACCEPTED.


## 2026-12-07 — POSIX publisher test portability

- Added a POSIX-only skip marker to filesystem-specific publisher tests and a Windows-only fail-closed guard test.
- Linux exact-source results: 32 focused worker tests passed / 1 skipped; 300 factory tests passed / 2 skipped; 436 combined regressions passed / 2 skipped. Static/startup checks passed.
- Parent Windows CI was still running; parent Android CI passed. Exact-head CI must run on the follow-up commit.


## 2026-12-07 — quarantine writer cross-platform correction and green exact-head CI

- The first writer candidate `e6fe031` exposed a Windows test-scope defect: POSIX filesystem tests were running on Windows. Exact Windows job reported 12 test failures, all because the publisher correctly failed closed before those POSIX expectations. The Android run passed.
- Corrected in `734e1c2` by marking the POSIX test module as POSIX-only and adding a Windows-only explicit fail-closed test.
- Exact-head Windows/security is now green: **1,599 passed, 16 skipped, 0 failed**. Exact-head Android Gradle/lint/build/API 35 emulator is green. All artifacts were downloaded and SHA-256 rechecked; details in TEST_EVIDENCE.
- Keep PR #8 Draft and `main` unchanged. F3 is not production accepted: no Windows writer, independent CAS provider, real VM transport/lifecycle or independent security review.


## 2026-12-07 — Groq redirect hardening

- Disabled automatic redirects for Groq API calls and added explicit 3xx rejection before response parsing. This prevents credential-bearing requests from being replayed to a redirect destination.
- Added five redirect tests (301/302/303/307/308). Local evidence: 67 provider/runtime tests passed; 300 factory passed / 2 skipped; 436 combined regressions passed / 2 skipped; compileall/startup/Node/pip checks passed.
- Full local Linux suite timed out and is not claimed. Exact-head CI must run on the redirect patch.


## 2026-12-07 — progress after exact-head c0c836d

- Completed provider-neutral anchor CAS conformance contract and thread-safe concurrency tests for worker nonce and backend review state transitions.
- Hardened Groq credential-bearing requests against automatic HTTP redirects; 301/302/303/307/308 are rejected without following or logging the redirect target.
- Exact local: 305 factory / 2 skipped; 441 combined factory/ZIP/file/backup / 2 skipped; 43 anchor-focused / 1 skipped; 5 redirect tests passed. Exact Windows CI 1,609 passed / 16 skipped; Android CI passed. Artifact digests verified.
- Next: native Windows quarantine writer; then independent production anchor adapter selection/qualification and real VM/transport/lifecycle. Execution remains disabled.


## 2026-12-07 — native Windows quarantine publisher and workflow-run retention (local candidate)

- Restored exact source base `77debbff3dbca59f9c9b518649ea7c3d75c56fb7` from the bootstrap bundle and verified the pinned wheelhouse (39/39 checksums); Python 3.13.5 dependencies installed offline.
- Implemented a Windows-native no-follow/no-overwrite host quarantine writer with local fixed-drive path validation, protected owner-only DACL enforcement, `CREATE_NEW` pending output, `FlushFileBuffers`, exact SHA-256/file identity checks and `MoveFileExW` write-through rename without replacement. No extraction or execution is enabled.
- Added Windows integration tests and portable Windows-path parser tests. The six Windows API integration cases require the hosted Windows runner.
- Updated cleanup retention to include bootstrap runs on the development branch and to use completed required-job evidence when deciding which in-progress run replaces the previous green baseline. Older completed duplicates are eligible for deletion; active runs and unrelated branches/workflows remain protected.
- Local regression: 464 passed / 7 skipped; compileall, launcher self-test, Node syntax, pip check, wheelhouse checksums and diff checks passed. Exact-head CI pending.
- Remaining F3 blockers: production independent CAS, real Hyper-V/AF_VSOCK transport and VM lifecycle, runtime egress/resource enforcement, independent security review and physical acceptance.


## 2026-12-07 — exact-head Windows publisher CI and archive preflight hardening

- Hosted parent commit c4307ef: Windows/security **1,630 passed, 16 skipped, 0 failed**; pip-audit found no known vulnerabilities, Bandit found no issues, actionlint passed, and Windows EXE/installer packaging and upload succeeded.
- Hosted Android CI passed Gradle tests, lint, Debug/unsigned Release builds and API 35 emulator startup. Bootstrap succeeded.
- Workflow retention deleted 29 old runs in the Android cleanup and one more in the Windows cleanup; the branch now retains six protected runs (latest success and diagnostic non-success per required workflow). Other branches and active runs were not deleted.
- Downloaded and SHA-256 verified all three exact-head artifacts. Windows Setup sidecar matches the EXE digest; Android Debug and unsigned Release APK digests were independently calculated.
- Safety review found the Windows writer should reject non-bytes, wrong-size or wrong-digest archive input before opening the quarantine directory or consuming the publication nonce. The local follow-up adds this preflight and a regression proving the anchor remains untouched.
- Local focused worker/anchor/publisher/cleanup selection: **59 passed, 6 skipped**. Broad factory/worker/ZIP/file/backup selection: **466 passed, 7 skipped**. Compileall, launcher self-test, browser-extension Node syntax, pip check and diff checks passed. Follow-up exact-head CI pending.


## 2026-12-07 — 192e2a2 hosted acceptance and provider-conformance follow-up

- Exact-head Windows/security: **1,632 passed, 15 skipped, 0 failed**; pip-audit no known vulnerabilities, Bandit no issues, actionlint passed, Windows Setup built and uploaded.
- Exact-head Android tests/lint/Debug/unsigned Release/API 35 emulator and bootstrap passed. Workflow retention now leaves six protected runs.
- Downloaded and verified Windows Setup, Android Debug and unsigned Release artifacts; Windows embedded checksum sidecar matches the actual EXE. Release signing remains intentionally skipped.
- Local provider-neutral conformance helper covers fresh-client visibility, CAS races, stale-state rejection, lost-response reconciliation, exact retry and tampered identity-field rejection. SQLite adapter is test-only.
- Local focused selection **60 passed, 6 skipped**; broad selection **467 passed, 7 skipped**. The conformance-helper commit requires exact-head CI.
## 2026-12-07 — anchor conformance stress-test follow-up (local; CI pending)

- Expanded the provider-neutral conformance helper from a two-client race to **32 independently constructed clients** competing on the same per-nonce state transition; exactly one terminal state may win.
- Added explicit nonce-key/state binding rejection to the SQLite test adapter and conformance helper.
- Local exact-base-plus-patch: focused worker/anchor/publisher/cleanup **106 passed, 7 skipped**; broad factory/worker/ZIP/file/backup **471 passed, 7 skipped**. The 32-client SQLite conformance test passed 10 consecutive isolated runs. Compileall, launcher self-test, browser-extension Node syntax, pip check and diff checks passed.
- This patch is not on GitHub and has no exact-head hosted CI yet. The parent `2ee8a81` Windows/Android workflows are still the acceptance gate for the preceding harness; this follow-up needs its own exact-head run.
## 2026-12-07 — `2ee8a81` exact-head CI accepted; 32-client anchor stress follow-up local

- Exact-head Windows/security [run 47781983335](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47781983335): **1,632 passed, 16 skipped, 0 failed**. Dependency/static-security, Windows app-folder packaging, installer and artifact upload passed.
- Exact-head Android [run 47781983344](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47781983344): Gradle tests/lint, Debug/unsigned Release builds and API 35 emulator startup passed. Bootstrap [run 47781975540](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47781975540) passed.
- Exact-head Windows Setup and Android Debug/unsigned Release artifacts were downloaded; outer/inner SHA-256 values and Windows sidecar match are recorded in `TEST_EVIDENCE.md`. Cleanup left six protected runs.
- Expanded the shared CAS conformance harness to 32 independently constructed clients, and added nonce-key/state binding checks. Local exact-base-plus-patch: **106 focused worker/anchor/publisher/cleanup passed, 7 skipped; 471 combined factory/worker/ZIP/file/backup passed, 7 skipped**. The 32-client test passed 10 consecutive isolated runs. Compileall, launcher self-test, Node syntax, pip check and diff checks passed.
- The 32-client follow-up is not on GitHub yet and needs its own exact-head Windows/security and Android CI. SQLite remains a test-only adapter; production signed receipts, independent rollback witness/monitoring and process-restart provider tests remain open.
## 2026-12-07 — workflow-run retention safety correction (54d1636)

- Found that promoting a green active run by mutating its in-memory status to completed could make an older active run eligible for deletion when another branch had a newer successful run.
- Changed the cleanup classifier to add a private green-evidence marker without changing GitHub status/conclusion. Active runs remain excluded by the completed-only deletion predicate.
- Added a cross-branch regression. Local focused: 53 passed / 6 skipped; broad factory/worker/ZIP/file/backup: 467 passed / 7 skipped. Compileall, launcher self-test, Node syntax, pip check and diff checks passed.
- Full repository pytest timed out at about 4% after 300 seconds; no full-suite result is claimed. Exact-head Windows/Android CI is pending for 54d1636.
## 2026-12-07 — workflow retention safety correction exact-head accepted (54d1636)

- The cleanup helper no longer mutates active run status/conclusion when required jobs are green; it records `_required_jobs_green` only. The completed-only deletion predicate now guarantees that an active run cannot enter the deletion set.
- Added cross-branch regression coverage. Local focused cleanup/worker/anchor/publisher selection: 53 passed / 6 skipped; broad factory/worker/ZIP/file/backup selection: 467 passed / 7 skipped.
- Exact-head Windows/security run 47786541971 passed 1,634 tests / 15 skipped / 0 failed. Exact-head Android run 47786541950 passed Gradle tests/lint/build and API 35 emulator startup. Artifact digests and the Windows embedded sidecar match are in TEST_EVIDENCE.md.
- Cleanup removed five older completed runs across the two cleanup jobs and finished with six protected runs. No active run was deleted.
- Full local repository pytest timed out at approximately 4% after 300 seconds; no local full-suite pass is claimed.


## 2026-12-07 — signed worker-run anchor receipts and lifecycle broker design (local; CI pending)

Implemented a provider-neutral Ed25519 verifier for immutable worker-run anchor transition receipts. It pins provider identity and key scope; rejects revoked/unknown keys, malformed or duplicate JSON, unknown fields, bad timestamps and invalid record/transition digests; and verifies the exact per-nonce sequence `consume → reserve_publication → publish` with immutable run/content identity and artifact binding. Added 18 adversarial tests. This verifies signatures and local chain logic only; it does not create or select a provider, establish CAS durability/linearizability or prevent rollback without an independent witness.

Extended the anchor contract and worker-channel design with the provider-signed receipt schema and a Hyper-V/VSOCK lifecycle-broker state machine covering host-owned VM identity, fixed profiles, no-egress/resource enforcement, guest-agent separation, cancellation, crash recovery and exact VM cleanup. The lifecycle section is design-only; no VM, transport adapter, guest agent, provider, credential or paid service was created.

Local exact-checkout tests: focused worker/anchor/publisher/security **112 passed / 7 skipped**; broad factory/worker/ZIP/file/backup **472 passed / 7 skipped**. Compileall, launcher self-test, Node syntax, pip check and diff checks passed. Parent `920ef86` exact-head Windows/security **1,632 passed / 17 skipped**, Android Gradle/lint/build/API 35 emulator passed, and bootstrap passed; these results do not cover this uncommitted follow-up. Keep PR #8 Draft, `main` unchanged, backend registry empty, dependency installation disabled and generated-code execution disabled.

## 2026-12-07 — provider-signed anchor receipts and host lifecycle reducer

Added a provider-neutral Ed25519 worker-run anchor receipt verifier with strict key/provider/namespace scope, revocation and validity checks, canonical JSON, signed record/transition digests and a complete monotonic publication chain. Hardened the verifier result marker against `dataclasses.replace()` copying.

Added a pure worker VM lifecycle reducer that models host preflight, fresh VM provisioning, policy enforcement, exact transport peer binding, agent/build identity separation, build completion, frozen output verification, quarantine and cleanup. It is intentionally not connected to Hyper-V, VSOCK, process execution, filesystem operations, or the backend registry. Events must eventually come from trusted host adapters and an independent monotonic journal; the reducer itself is not an attestation source.

F3 remains OPEN / NOT ACCEPTED. No provider, VM, guest agent, production credential or executable backend was created. Dependency installation and generated-code execution remain disabled.

## 2026-12-07 — signed anchor receipts and VM lifecycle reducer exact-head accepted

- Published `838ce7117c5c3040652c829673dc3139a263dd12` to `codex/cognitive-development`; PR #8 remains Draft and main unchanged.
- Added provider-signed Ed25519 worker-run receipt verifier and pure VM lifecycle reducer. Exact-head Windows/security: **1,680 passed, 17 skipped, 0 failed**; pip-audit, Bandit and actionlint passed. Exact-head Android Gradle/lint/build and API 35 emulator startup passed. Bootstrap passed.
- Verified Windows Setup and Android Debug/unsigned Release artifacts; Windows embedded SHA sidecar matched. Cleanup retained six protected workflow runs.
- Local exact-checkout focused: 155 passed / 7 skipped; broad factory/worker/ZIP/file/backup: 502 passed / 7 skipped. See `TEST_EVIDENCE.md` for run IDs and hashes.
- Production independent CAS, witness/monitor, Hyper-V/VSOCK adapter, measured no-egress/resource enforcement and independent F3 review remain open. Execution stays disabled.

## 2026-12-07 — signed provider adapter conformance helper (published; exact-head CI pending)

Added a test-only provider-neutral signed-anchor client protocol and reusable conformance helper, plus a persistent SQLite signer test double. It checks 32-client publication reservation races, full receipt-chain continuity, exact retry idempotency and timeout reconciliation before/after commit. Local focused 158 passed / 7 skipped; broad 505 passed / 7 skipped; ten isolated race repetitions passed. SQLite does not qualify a production provider. Verify exact-head CI for this batch.

## 2026-12-07 — CI retention regression corrected; Windows/Android green

- Corrected the stale retention-suite assertion to reflect the six-run evidence-window policy. No application feature or retention implementation was weakened.
- Exact-head commit: `4d627b66d15ce4235fef1c57e28bc4c88e0154c8`.
- Windows: 1,686 passed / 17 skipped; startup checks, packaged EXE, installer and checksum sidecar passed.
- Security: pip-audit no known vulnerabilities; Bandit blocking threshold clear; actionlint and compileall passed.
- Android: Gradle tests/lint/build and Android 35 emulator smoke test passed; unsigned Release and Debug artifacts produced.
- Artifact ZIPs and inner binaries were downloaded and SHA-256 verified.
- CI cleanup preserved the latest green evidence and recent Windows diagnostics while deleting only superseded completed duplicates.
- Next: bootstrap the exact documentation-checkpoint checkout, then continue the F3 Windows nested-source measurement slice. Hyper-V broker and production anchor provider remain gated on host testing/review and owner approval.


## 2026-12-07 — Exact-head progress checkpoint — `d94f7d1d6c74edb772e18bcd24746ee6b9b8b576`

- Recovered the exact branch checkout from the GitHub bootstrap artifact and verified the bundle checksum, clean working tree and pinned wheelhouse checksums.
- Hardened F3 source-measurement regression coverage with a caller size-limit test and Windows hard-link rejection test. Both ran successfully in hosted Windows CI; the broader factory/ZIP/file/backup set passed locally.
- Expanded the bootstrap workflow path filter so source/test/platform/tool/build changes create an exact checkout and offline wheelhouse artifact, avoiding stale local snapshots after code-only commits.
- Exact-head hosted Windows: 1,694 passed / 15 skipped; Android build/test/lint/emulator passed; static security and cleanup jobs passed.
- F3 remains blocked at real host execution: no Hyper-V/VSOCK broker, production independent anchor/witness or independent security acceptance. Do not activate execution or dependency installation.


## 2026-12-08 — T0/S0 contract foundation published; hosted CI passed

- Starting verified checkout: `codex/cognitive-development` at `9985881935d822f37ac7247546df20b0c1a23ebd`; exact bundle SHA-256 and pinned offline wheelhouse were verified before work.
- Added `yaa_lite.capabilities.registry`: typed capability/provider metadata, privacy/license/terms, supported I/O, bounded usage grants, verification windows and explicit `verified_zero` / `paid` / `unknown` cost states. The zero-cost gate rejects unknown/paid pricing, expired evidence/grants, quota exhaustion, mismatched grants, trial/promotional credits, card requirements and automatic paid fallback. The registry is offline and non-executing; T1 dynamic candidate discovery is still open; the later T1 checkpoint adds a known-URL fetcher.
- Added `yaa_lite.agent.task_contract` and `task_baseline`: unified goal/task/step/approval/receipt/evidence types plus adapters over existing read workflows, mixed workflow DAGs and SQLite desktop-run receipts. Unknown tools fail closed; missing/uncertain side-effect receipts block recovery; unverified runs cannot be replanned as safe; completion needs terminal receipts; goal success needs receipt-digest-bound evidence for every criterion. Existing execution engines remain authoritative.
- Added a reproducible baseline command: `PYTHONPATH=src python tools/evaluate_task_contract_baseline.py`; result **13/13**, 0 failed.
- Local focused regression: **265 passed, 1 skipped** across new T0/S0 tests and existing provider/workflow/receipt/recovery boundaries. Compileall, `pip check`, launcher self-test and diff checks passed. The full Linux suite exceeded the 300-second local limit at 12% without a final summary; treat it as inconclusive.
- Source batch is on the branch at `e6bed6a8ddeaecebec95b7631c70cafce202dc95` (the preceding `d0378d7` commit is the first GitHub blob publication; `e6bed6a` corrects the final-newline preservation and its blobs match the local Git blob hashes). Hosted Windows/Android exact-head CI is pending. PR #8 remains Draft; `main` is unchanged.
- No provider/account/paid service was selected or activated; no third-party code or generated code was installed/executed; F3 worker execution remains disabled. Next: verify exact-head CI, then implement T1 read-only official-source discovery/validation.


## 2026-12-08 — T1 provenance-validation foundation published; discovery remains open

- Published source commit `1d3600d3a30a60c241deaa5104392d3c777e7931` on `codex/cognitive-development`, parent `e6bed6a8ddeaecebec95b7631c70cafce202dc95`. Final Git blob SHAs for all changed source/test files match the exact local checkout.
- Added `capabilities.source_validation`: typed publisher trust and source observations; exact-host allowlists (no wildcard subdomains), HTTPS-only URLs without credentials/query/fragment/nonstandard ports, bounded redirects, safe MIME/size, SHA-256 and freshness. Provider provenance requires documentation, privacy, terms/license and pricing/quota evidence where applicable. A bounded `ReadOnlySourceFetcher` performs anonymous GET only, disables environment credentials/proxies/cookies, validates each redirect and response, and retains only metadata plus a digest.
- Added exact GitHub repository metadata trust: explicit owner/repository allowlist, pinned 40/64-character revision, approved license, verified owner/revision and dependency-lock hash bound to that revision, resource bound and freshness. This is metadata validation only; no repository code is downloaded, installed or executed.
- T1 is **not complete**: dynamic candidate search/provider-catalog discovery is not implemented. The subsequent `7d6df62` checkpoint adds a known-URL fetcher; the current-head Windows/Android/bootstrap runs are pending.
- Local focused regression after T1 changes: **307 passed, 1 skipped**; S0 baseline remains **13/13**. Compileall, `pip check`, launcher self-test and diff checks passed. Full local Linux suite remains inconclusive (300-second limit, 12%, no final summary).
- T0/S0 source commit `e6bed6a` completed Windows build/security, Android build and exact-checkout bootstrap successfully (runs `47996943258`, `47996943205`, `47996936405`). T1 source commit `1d3600d` runs `47998203136` (Windows), `47998203275` (Android) and `47998197714` (bootstrap) were queued/in progress at this checkpoint.
- No provider/account/paid service was activated; no new third-party code was executed or installed; F3 remains closed. Next: verify T1 exact-head CI, then implement read-only discovery with official source observations and malicious-source rejection.


## 2026-12-08 — T1 bounded GET fetcher and repository integrity hardening

- Final T1 source head: `1480cec8f882c9c386bd1f465f71aafbc4a690e3` (parent `7d6df627a2979656263f5c09b53c04f2ee357973`).
- Added `ReadOnlySourceFetcher` for known, exact-allowlisted provider URLs and `ReadOnlySourceDiscovery`, which accepts URL-only candidates from an injected search adapter, filters untrusted URLs before fetch, and ignores snippets/page instructions. It uses anonymous HTTPS GET only, disables environment credentials/proxies, auth, cookies and client certificates, keeps TLS verification enabled, follows redirects manually with exact host checks, limits redirects to five, accepts only bounded safe MIME types, checks Content-Length against streamed bytes, hashes the response and retains no body.
- Repository lockfile digest is now computed from bounded bytes and bound to the pinned commit SHA. Exact repository allowlist, owner/revision verification, approved license, dependency-lock digest and resource/freshness gates remain mandatory.
- Local focused regression: **307 passed, 1 skipped**; S0 baseline **13/13**; compileall, pip check, launcher self-test and diff checks passed.
- Current exact-head hosted workflows for `1480cec`: Windows `47999488033` (pending), Android `47999488006` (pending/in progress), bootstrap `47999483216` (in progress).
- No concrete search backend is wired; the URL-only discovery boundary accepts candidate URLs from an injected read-only search adapter and the fetcher retrieves only exact-trust URLs. No provider account, paid service, source-code installation or F3 execution is enabled.


## 2026-12-08 — URL-only discovery boundary published

- Current source head: `1480cec8f882c9c386bd1f465f71aafbc4a690e3` (parent `7d6df627a2979656263f5c09b53c04f2ee357973`).
- Added `ReadOnlySourceDiscovery` and a `SearchURLProvider` contract. Search adapters return URL strings only; titles/snippets are not accepted or forwarded. Candidate count is bounded, duplicate URLs are deduplicated, and invalid/unapproved hosts are rejected before the GET fetcher is called. No concrete search backend is wired yet.
- Local focused regression: **307 passed, 1 skipped**; S0 baseline **13/13**. At the pre-handoff branch head `25ef485`, docs-only descendant of source `1480cec`, Windows `47999921174`, Android `47999921226` and bootstrap `47999912471` were pending/in progress.

- Workstream coordination: T0, S0 and T1 were executed sequentially; no isolated parallel subagent execution was available in this environment.

## 2026-12-08 — SearXNG search adapter and S1 runtime-contract binding

- Published T1 search adapter commit `7ada7525e7024ceabe92b1b105a097467f98a403`: `SearXNGSearchURLProvider` is a bounded anonymous GET-only JSON adapter, exact-host HTTPS, strict SafeSearch, no redirects/auth/cookies/environment proxies, and URL-only output. No default instance is selected and no live endpoint was configured.
- Published S1 integration commit `9ea50283a720cb0b47becadcc712d534434a366c`, then corrective full-file restoration commit `8d85d7c9ffebc77b4f78f0f96d1d8da16868ab19`. The correction restores the complete `remote/service.py` and `tests/test_remote_service.py`; their Git blob hashes were compared with the exact local source before publication. The exact 8d85 checkout bundle and wheelhouse were re-downloaded and checksum-verified.
- S1 runtime changes bind `goal_contract_for_steps` and existing task-contract adapters to read workflows and mixed desktop DAGs; approved transitions and terminal receipts are validated. Recovery rejects unverified source runs and pending/unknown writes. Mixed read aliases now map to concrete SQLite ledger tool names; create-folder verification is a tool receipt, not a file hash.
- Local evidence on the exact 8d85 checkout: 425 focused regression tests passed; the S0 baseline passed 13/13; compileall, pip check, launcher self-test and diff checks passed. A second focused contract/orchestrator selection also passed.
- Hosted evidence: Windows full tests, packaged EXE startup, installer build, dependency/static-security audit, Android build/smoke, exact-checkout bootstrap and retention cleanup all passed on `8d85d7c`. Windows artifact ZIP SHA-256 `359705c3a2b594d0ffd85f33229c497b1ab3de47950c2e796d6246d5bca27e3f` and EXE sidecar SHA-256 `659ca73fef9242dc72044bd1e755a818252229e232f56ae1a405fae4286650b2` were verified. Cleanup deleted obsolete run `48016189766` and retained four protected runs.
- No search provider endpoint, account, paid service or generated-code execution was activated. Search tests use mocked responses. PR #8 remains Draft; `main` is unchanged.
- Next: continue S1 branch/loop semantics and digest-bound goal evidence without adding a second executor; keep T1 live discovery disabled until an owner-reviewed SearXNG endpoint and its terms/privacy behavior are configured.

## 2026-12-10 — S1 fixed-count read iteration
Exact base `2771e1a4ff3369dc4c9fd17f63aefc0ad35049aa` restored and verified; all three base CI runs succeeded. Added optional repeat 1–3 to allowlisted read plans, expanded before approval into serial uniquely identified steps within five-read budget, with dependency remapping, collision/cycle rejection and idempotent normalized graph. Added receipt consistency checks and fail-closed checkpoint acknowledgments. No executor duplication. 493 passed / 1 skipped locally, baseline 13/13; compileall, self-test, pip check and diff check passed. New exact-head CI pending; S1 remains partial.


## 2026-12-14 — S1 goal-bound preview/store checkpoint
Optional goal-bound encrypted preview and v2 atomic SQLite receipt lifecycle implemented; source/test blobs match local tested bytes. 237 tests passed in completed groups; broader run timed out. Base Android voice model download HTTP 429. No execution or completion enabled. See SESSION_HANDOFF.md for exact evidence and next action.


## 2026-12-14 — S1 terminal goal evidence
Atomic v3 encrypted goal finalization and authenticated readback implemented and locally tested (256 passed in disjoint groups); base Windows/security and Android CI green. Trusted reviewed approval/controller/cancellation integration remains open; no conditional dispatcher enabled. See SESSION_HANDOFF.md.


## 2026-12-14 — S1 goal review and cancellation checkpoint
Local goal-bound review, remote goal confidentiality, atomic displayed-preview cancellation and Windows test-collection fix implemented. 263 local targeted tests passed in CI import mode; base Android green, base Windows collection failed. See SESSION_HANDOFF.md for exact evidence and next action. No dispatch enabled.


## 2026-12-14 — S1 reviewed signature claim checkpoint
Non-dispatching reviewed-signature claim adapter implemented; authenticated plan and goal reconstructed within transaction. 276 local targeted tests passed. No UI approval or dispatch activated. See SESSION_HANDOFF.md for next action and exact evidence.


## 2026-12-14 — S1 missing-payload retirement checkpoint
Bounded local missing-payload review and compare-and-retire adapter implemented, no success or replay. 289 local targeted tests passed in CI import mode. See SESSION_HANDOFF.md for next action and evidence. No dispatch enabled.


## 2026-12-14 — S1 bounded reviewed runner
Integrated reviewed claim, conditional execution/checkpoints, authenticated goal finalization and serialized missing-payload retirement. 267 local targeted tests passed; base platform CI green. UI and real dispatcher remain unconnected; see SESSION_HANDOFF.md for blockers and next action.


## 2026-12-14 — S1 strict local controller dispatch
Actual bootstrapped controller/registry integrated with reviewed runner; cached local reads, strict exceptions and exclusion tested (287 unique local passes). Base platform CI green. UI remains disabled until trusted reviewed-click and recovery acceptance. See SESSION_HANDOFF.md.


## 2026-12-14 — S1 desktop reviewed read approval
Goal-bound desktop approval and stop connected to strict local controller; 286 local tests passed including two real Tk review/cancellation tests. No raw results sent into chat/model. Recovery UI and remaining acceptance gates open; see SESSION_HANDOFF.md.


## 2026-12-14 — S1 desktop missing-payload recovery and CI isolation
Added reviewed absent-payload retirement UI and isolated the bootstrapped Tk tests; fixed legacy send compatibility. 304 local tests passed in CI order; base Windows test failure diagnosed, Android green. Arbitrary ordering of existing workflow tests remains an isolation caveat. See SESSION_HANDOFF.md.


## 2026-12-14 — S1 authenticated interrupted-read recovery
Added reviewed retirement of present authenticated interrupted receipts and desktop confirmation. 176 local branch tests passed; broader suite timed out. Base Android green, Windows pending. Corrupt present payloads remain fail-closed. See SESSION_HANDOFF.md for evidence and next action.


## 2026-12-14 — S1 terminal display and chat lifecycle
Terminal display rechecks authenticated evidence; closing chat and consent revocation tested in isolated Tk cases. 290 local regression tests passed; base platform CI green. Corrupt-present recovery and remaining acceptance open. See SESSION_HANDOFF.md.

### S1 — Local quarantine
Extended branch_receipt_store, read_branch_runner and text_first_v300 with a separate owner-confirmed stop path for bounded tag failures. Added isolated Tk and transactional tests. No change to remote commands or model tools.

### 2026-12-14 — S1
Updated branch_receipt_store and text_first_v300 for owner-confirmed stopping when a projected step state disagrees with a verified receipt. Added storage tests and isolated Tk coverage. No new remote or model action.

### S1/T2 — 2026-12-14
Added latest-branch verification and a bilingual desktop action in read_branch_finalization, branch_receipt_store and text_first_v300. Added capabilities.routing, package exports, restart tests, isolated UI coverage, routing policy and rollback/concurrency tests. No provider adapter enabled.

### 2026-12-14 — T2 and CI
Added source_routing with shared transactional helpers from routing. Added Windows and Android artifact checks via scripts/verify_uploaded_artifact.py. Covered failure, rollback, timeout, changed content, invalid manifest and file sets with synthetic tests.

### T2 — 2026-12-14
Extended capabilities.routing, source_routing, read_only_fetcher and package exports. Added scoped quota readings, transaction-time expiry checks and optional discovery for translation, image generation and transcription. Added mock provider, search and redirect tests. No user task submitted.

### T3 — 2026-12-14
Added capabilities.translation, public package exports, synthetic adapter tests and the trusted controller contract. The adapter has no active UI registration or direct model access.

## 2026-12-14 — T3 draft review and translation setup

Added Android screenshot and text confirmation, one-use browser editor binding, delivery checks and optional masked translation credential setup. Local targeted suites passed 324 tests. Hosted checks pending.

## 2026-12-14 — T4 translation file delivery

Added user-initiated unencrypted translation export with readback and session recheck. 52 targeted tests passed. No live requests.

## 2026-12-14 — Windows installer lookup

Updated .github/workflows/build-windows.yml after two failed artifact lookups. Verify with hosted CI.

## 2026-12-14 — T4 local document conversion

Added capabilities/document.py, ui/document.py and chat menu entry in text_first_v300.py. Shared create-only publication with translation via capabilities/delivery.py. Added document tests and updated translation tests. See LOCAL_DOCUMENT.md.

## 2026-12-14 — Bounded installer lookup

Added bounded polling to .github/workflows/build-windows.yml after a repeated lookup failure. No new permissions.

## 2026-12-14 — Generated image delivery

Added capabilities/image_delivery.py and ui/image_delivery.py, extended capabilities/delivery.py and covered PNG validation and desktop consent in tests/test_image_delivery.py.

## 2026-12-14 — Local image generation controller

Added capabilities/image_generation.py, ui/image_generation.py and tests/test_image_generation.py for reviewed local inference, separate desktop approval and PNG review.

## 2026-12-14 — Multilingual passage retrieval

Added tools/evaluate_xquad_memory.py and tests/test_xquad_memory.py. Updated agent/memory_retrieval.py to rerank existing lexical matches for Arabic article forms. Top-1 hits rose by 13 on 536 Arabic questions.

## 2026-12-14 — Direct Word requests and recovery

Added bilingual direct Word requests to github_upload_v430.py send dispatch, ui/document.py review and ui/native_text.py undo clearing. Configured ChatWindow tests in tests/test_document_request.py cover literal upload text, blocking and manual recovery.

## 2026-12-14 — S3 profile reminders

Added storage/reminders.py and ui/reminders.py, installed sidebar polling in ui/app.py and added tests/test_local_reminders.py. See LOCAL_REMINDERS.md for boundaries.

## 2026-12-14 — S3 local count reports

Extended storage/reminders.py, ui/reminders.py and tests/test_local_reminders.py with opt-in local count snapshots and change-only alerts. No network or file scanning.

## 2026-12-14 — S3 selected file monitoring

Added storage/file_watch.py, integrated storage/reminders.py and ui/reminders.py and extended tests/test_local_reminders.py for explicitly approved file metadata checks.

## 2026-12-14 — Android artifact visibility

Updated .github/workflows/build-android.yml to wait for current-run IDs for each successful APK upload before pinned downloads.

## 2026-12-14 — S3 scheduled local text search

Added storage/scheduled_search.py, extended storage/reminders.py and ui/reminders.py and tested explicit content-read consent and bounded local search in tests/test_local_reminders.py.

## 2026-12-14 — File consent after restore

Updated backup/crypto_backup.py, storage/reminders.py, ui/reminders.py and ui/backup_view.py. Added backup and restore coverage to tests/test_local_reminders.py.

## 2026-12-14 — Direct local reminders

Added Arabic and English one-off reminders from the desktop composer, with local preview and session checks. Tested cancellation, stale drafts, duplicate sends and dispatch precedence.

## 2026-12-14 — Skipped schedule occurrences

Three agents split reminder validation, desktop testing and scheduler persistence. Integrated their changes with an older database upgrade regression. Verified the PR #29 post-merge installers before retiring the previous builds.

## 2026-12-14 — Reminder recovery after live restore

Validated actual encrypted backup and recovery through the storage and desktop interfaces. Covered restored schedule counts, acknowledgement, paused file access and locked windows. Added live restore invalidation and excluded database staging files.

## 2026-12-14 — Installed Windows recovery check

Implemented a separate process for packaged reminder recovery with synthetic data. Added Windows CI installation, executable comparison, startup, recovery and removal after verifying the downloaded Setup artifact.

## 2026-12-14 — Windows profile preservation

Separated installed Windows checks onto a new hosted runner. Added same-version repair and verification of a synthetic encrypted profile after repair and removal. Test profile contains a bilingual session, message and pending reminder.

## 2026-12-14 — Windows 5.2 upgrade coverage

Added a separate hosted Windows job for the transition from 5.2.0 to 6.0.0. Build the historical code in a clean checkout and retain the previous passing Windows evidence until upgrade checks pass.

## 2026-12-14 — Android offline navigation and pairing drafts

Cleared pending Android pairing credentials when their endpoint changes. Added named device tests for Arabic navigation, pairing edits, desktop drafts and offline file controls against the downloaded debug APK.

## 2026-12-14 — Android pinned TLS recovery

Added an Android client exercise using a temporary loopback TLS server and the desktop certificate helper. Preserve transient HTTP status when all direct origins fail.

## 2026-12-15 — Android pairing lifecycle

Added a confirmed Android action to remove the saved local pairing separately from disconnect. Exercise manual verification, automatic reconnect and intentional disconnect through MainActivity with a synthetic TLS endpoint.

## 2026-12-15 — Bilingual message round trip

Added a bilingual round trip from Android MainActivity through desktop MobileServer using a fixed synthetic text handler. Protected newer drafts against late receipts and confirmed replacement through the computer shortcut.

## 2026-12-15 — Android ZIP transfer

Bound ZIP selection to the opening connection and rejected empty or changed lengths before sending. Added an Android upload test with a desktop SHA-256 receipt.

## 2026-12-15 — Android dictation delivery and expiry

Preserved the original dictation deadline through screen recreation and backgrounding. Added synthetic Android audio delivery and receipt verification.

## 2026-12-15 — Browser bridge recovery

Bridge 2.0.7 rejects stale listener requests, isolates results across pairing changes and recovers from rejected payloads. Added a hosted Chromium test with synthetic local content.

## 2026-12-15 — Multilingual embedding evaluation

Ran pinned multilingual MiniLM on 4824 public XQuAD query and target pairs. Added raw ranking and source removal controls. See [results](XQUAD_MEMORY.md).

## 2026-12-15 — Arabic threshold evaluation

Compared Arabic answer-presence labels for 1562 independent benchmark pairs with MiniLM cosine predictions. Repeated questions stay within one split. [Report](QRCD_RETRIEVAL.md).

## 2026-12-16 — Bounded recurring chat reminders

Implemented bounded Arabic and English daily and weekly reminders in desktop chat. Confirmation displays fixed interval, first and last times. Added a restored recurring schedule to the packaged diagnostic.

## 2026-12-16 — Local calendar reminders

Desktop chat accepts Arabic and English dates, today and tomorrow. Added a second resolution at confirmation and an installed diagnostic for preserved local time and offset.

## 2026-12-16 — Desktop text recovery

Fixed desktop receipt cleanup on failed initialization and protected replacement Android drafts against late confirmations. Tested mobile requests across abrupt process loss.

## 2026-12-16 — Android desktop receipt verification

Android now dismisses manual text receipt review on pause or superseding status and ignores stale dialog decisions. Added a pinned TLS reconnect test with a synthetic desktop target.

## 2026-12-17 — Staged Android downloads

Stage phone downloads before opening the destination. Check listed size, current pairing and cancellation. Direct HTTPS rejects changes detected before the final block.
