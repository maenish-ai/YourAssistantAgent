# Architecture decisions

## Retain the existing application contracts

Build on ChatDB, RemoteAssistant and the existing tool interfaces. Preserve legacy settings, Groq and owner review. Add optional migrations in place.

## Recover from evidence

Store concise execution state and evidence. When a write may already have occurred, require reconciliation before repeating it. A timeout alone does not establish failure.

## Validate at the appropriate boundary

Distinguish protocol fixtures, model stubs, builds and physical device validation. Unavailable devices, production accounts and signing material are external prerequisites for their corresponding acceptance checks.

## Reserve a desktop write before executing it

An acknowledged desktop text command can outlive its transport connection. Persist an operation ID, a pairing-scoped HMAC fingerprint and coarse state before putting it on the worker queue. If the worker restarts before it records a terminal state, report unknown and preserve the reservation. The phone can check the editor or reconcile the operation without a duplicate write.

## Keep recovery evidence separate from permission

A desktop checkpoint records the approved run and the ordinal, allowlisted tool name and coarse state of each model step. It contains no inputs or replay payload. A pending entry establishes uncertainty, and opening its status does not grant permission or cause execution. Track verified resumable plans separately once their preconditions, dependencies and approvals can be preserved.

## Route live phone audio through a Windows capture endpoint

The current phone dictation path finishes an AAC recording, then uploads it for Groq transcription. An application such as ChatGPT in a Windows browser reads from a capture device selected by the browser. WASAPI loopback reads audio from a playback endpoint and cannot expose phone audio as that capture device. [Microsoft WASAPI loopback documentation](https://learn.microsoft.com/en-us/windows/win32/coreaudio/loopback-recording)

For a live-audio prototype, use Android foreground capture and a paired, explicitly started Windows receiver. On Windows, route playback to a user-selected virtual cable whose capture end is selected by the browser. A physical Windows test must confirm the browser can read that capture end and that no phone audio is played through the default speakers. An app-owned Windows driver would require separate validation and signing. [Android AudioRecord reference](https://developer.android.com/reference/android/media/AudioRecord) · [Microsoft SysVAD sample](https://learn.microsoft.com/en-us/samples/microsoft/windows-driver-samples/sysvad-virtual-audio-device-driver-sample/)

Measure the local path before choosing an internet transport. Evaluate WebRTC for cross-network streaming, with authentication bound to the existing pairing and an explicit check of TURN availability and cost. The current relay's recorded upload endpoint remains useful for dictation. A live stream requires bounded buffering and teardown on stop, disconnect and backgrounding. Physical acceptance includes measuring first audible audio and jitter, checking the selected device in the browser, and verifying teardown from either device. [W3C WebRTC specification](https://www.w3.org/TR/webrtc/)

### Validate the Windows device route before adding transport

Run these commands from the checkout on Windows with the project's Python dependencies installed. Add the source directory to the diagnostic shell’s Python path.

```powershell
$env:PYTHONPATH = "$PWD\src"
python tools/check_windows_audio_route.py --list
python tools/check_windows_audio_route.py --output "exact WASAPI playback device name"
python tools/check_windows_audio_route.py --output "exact cable playback name" --input "exact cable capture name"
```

Use the virtual cable's playback endpoint for the second command. In Windows or the target browser, select the matching cable capture endpoint, then confirm its meter reacts to the short tone. Check that the laptop speakers remain quiet. Repeat after disconnecting the cable to verify an unavailable endpoint fails. The output-only command opens no capture device. Adding the explicit input name opens the selected capture endpoint for less than two seconds and tests for two generated tones in order. Captured samples stay in memory and are discarded after the test. Both modes use no network and fail if a device name is absent or ambiguous. If WASAPI cannot open the pair at the playback endpoint’s default sample rate, check both devices’ Windows format settings. A passing duplex probe establishes delivery to the selected Windows capture endpoint. Browser delivery and speaker isolation still require the meter and listening checks.

### Run the direct HTTPS microphone preview

On Windows, open **Settings → Desktop → Phone microphone**. Use **List audio devices** to choose the virtual cable's playback endpoint. **Test output** checks that the endpoint opens with the format used for phone audio. Select the matching capture endpoint and use **Verify cable audio** to send two generated tones and check that they reach that input at 48 kHz. Captured test samples stay in memory and are discarded. Save the settings before opening the Android desktop screen. Existing PowerShell installations can still use `YAA_LIVE_AUDIO_OUTPUT` when the saved endpoint is blank.

Enable Windows desktop access and pair Android with the direct HTTPS QR. In the browser, choose the matching cable capture endpoint. Open the Android desktop and tap the ten-second microphone preview. Android requests microphone permission if needed and waits for another tap before streaming. Tap stop or leave the desktop screen to close the capture. Do not select the laptop speakers as the playback endpoint.

The preview sends 48 kHz mono PCM16 over a single authenticated TLS request with a fixed maximum of ten seconds of audio. Windows opens one named WASAPI output and forwards the samples as they arrive. It allows one active stream, times out stalled input and keeps no audio file. The preview does not use the relay. Direct HTTPS outside the home requires a reachable companion endpoint and remains unverified on physical hardware. Browser capture, device compatibility and latency still require end-to-end checks.

## Keep reviewed procedures versioned and scoped to the chat

The first reusable procedure is the built-in read-only `count_windows` action. It returns the number of observed windows and preserves existing window target IDs. Procedure definitions live in source code. A saved record contains the chat ID, procedure name, reviewed version, last verified time, successful run count and, starting in version 2, the last observed count. The record contains no window titles or arbitrary executable input.

With learning and chat memory enabled, use `/save_skill count_windows` to review and save it, `/skills` to list it, `/run_skill count_windows` to preview a run, and `/forget_skill count_windows` to delete it. Each run needs a fresh approval. A changed built-in version must be saved again before use. Switching the chat to private or deleting it clears its saved procedures.

Version 2 previews retention of the last observed count and UTC observation time. A version 1 approval cannot authorize that retention. The migration preserves existing run metadata and leaves historical counts empty. The `/skills` command displays a stored observation without querying Windows. A new approved run updates that observation.

## Opt in to a loopback model provider

Groq remains the default chat provider. To try a locally managed OpenAI-compatible model server, bind it to IPv4 loopback and set its model name and port before starting the Windows companion.

```powershell
$env:YAA_LOCAL_MODEL = "your-local-model-name"
$env:YAA_LOCAL_PORT = "8080"
python launcher.py
```

This applies to runtime text chat and tool planning. The local client sends only to `127.0.0.1`, disables proxy use and redirects, and passes no Groq credentials. An explicit local failure stays local. Chat readiness uses a synthetic completion. The existing speech transcription path still requires its configured Groq key. The app does not download, start or manage a model server. Tool execution remains subject to existing approvals and requires a model that supports the expected tool protocol.

The smoke test ran llama.cpp b12823 with a pinned Q4_K_M build of SmolLM2-135M-Instruct on Linux. This establishes local text inference. Arabic quality, native tool reliability, and Windows performance depend on the selected model and still require validation. [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) · [Pinned test model](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/tree/09816acd5d99df7be770d85ea30822623dab342c)

### Evaluate local model tool selection

Run the evaluation from a checkout with the project dependencies installed and a model server bound to loopback.

```powershell
$env:PYTHONPATH = "$PWD\src"
$env:YAA_LOCAL_MODEL = "your-local-model-name"
$env:YAA_LOCAL_PORT = "8080"
python tools/evaluate_local_model.py
```

The probe sends six synthetic requests with two read-only tool definitions. It checks the exact proposed tool and arguments, including offset and preserved case, or a text response for the definition question. Its versioned JSON reports outcome and elapsed time for each case and does not execute tool calls. Model approval is independently checked through the real companion service entry point using a simulated local completion and Windows inventory.

## Preview a bounded sequence of inventory reads

A request such as `اعرض النوافذ، ثم اعرض البرامج المثبتة` previews two ordered Windows reads. The existing owner approval covers the exact sequence. Each step starts only after its predecessor returns successfully. A stop request or failed read prevents the next step, while any earlier observed output remains in the reply.

The task ledger records planned, pending, returned, rejected and skipped states. It contains tool names and ordinals. A task interrupted between steps can be inspected with `/task_status ID`. The first bounded sequence supports open windows and Start menu shortcut inventory. Requests containing other actions still use their existing approval and planning paths.

### Resume an unfinished inventory read

For an inventory plan recorded by this version, `/task_status ID` can offer `/resume_inventory ID` when the first read returned and the second remains unfinished. A new approval runs the remaining read and creates a linked continuation. The original checkpoint states stay available. SQLite permits one continuation per source run, and an active run cannot be resumed through this command.

This command applies to the two distinct inventory steps with no stored arguments. Older ledgers and general model-driven tasks retain their existing inspection and recheck behavior. There is no automatic replay of desktop writes.

### معاينة الميكروفون عبر الوسيط

من إعدادات ويندوز افتح «التحكم بالكمبيوتر من الهاتف» ثم «ميكروفون الهاتف». اعرض المخارج، واختر مخرج تشغيل الكابل، وافحصه ثم فعّل خيار المعاينة عبر الوسيط المشفّر واحفظ. داخل المتصفح اختر مدخل الكابل المقابل. يظهر زر المعاينة في Android بعد أن يعلن الكمبيوتر المقترن دعمها.

الهاتف يسجل حتى 10 ثوانٍ ويبعث مقاطع مشفّرة على قناة الإقران القائمة. الكمبيوتر يجمع الصوت في الذاكرة، ويتحقق من تسلسل المقاطع، ثم يبدأ التشغيل على المخرج المحدد بعد وصول المقطع كاملًا. يمكن الإيقاف، وتسقط المعاينة غير المكتملة عند انتهاء المدة أو انقطاع الوسيط. الوسيط الحالي يمرر المغلفات المشفّرة كما هي. هذا المسار اختبار لتشغيل المقطع بعد نقله. البث اللحظي يحتاج مسارًا بمهلة وتأخير مناسبين.

### فحص نتيجة نقل ملف

للتحقق بعد نتيجة نقل غير مؤكدة، أرسل `/verify_move مسار المصدر | مسار الوجهة` ثم وافق على المعاينة. المساران نسبيان داخل مجلد المشاركة. يعرض الفحص ما إذا كان الملفان موجودين، وهل يتطابق محتواهما وقت القراءة، من دون تعديل أي ملف. إثبات حالة الملفين الآن لا يحسم تاريخ العملية السابقة.

### قراءة نص صورة من المحادثة

أرسل `/read_image images/receipt.png | ara+eng` من الهاتف ثم راجع المعاينة ووافق. المسار نسبي لمجلد المشاركة على Windows. يمكن اختيار `ara` أو `eng` حسب حزم لغات Tesseract المثبّتة، والافتراضي `ara+eng`. يعيد الكمبيوتر فحص هوية الصورة قبل القراءة وبعدها. يظهر النص كحدث في المحادثة، ويبقى خارج سجل المحادثة الدائم ومدخلات النموذج. يتطلب الأمر تثبيت Tesseract وحزمة اللغة وإتاحته في PATH. يدعم الأمر حاليًا قراءة نص ملف PNG أو JPEG محدد.

### إجراء جرد محفوظ من خطوتين

أرسل `/save_skill inventory` ووافق على حفظ الإجراء لهذه المحادثة، ثم أرسل `/run_skill inventory` ووافق على التنفيذ. يتطلب الإجراء تفعيل الذاكرة والتحكم بالكمبيوتر. يقرأ النوافذ ثم اختصارات قائمة ابدأ بعد نجاح الخطوة الأولى. يسجل حالة كل خطوة وعدد مرات نجاح الإجراء. ويمكن عرض الحالة بـ`/task_status` وحذف الإجراء بـ`/forget_skill inventory`.

## تنفيذ واحد لخطط الجرد المعتمدة

يفكك التوجيه العربية إلى قائمة أدوات قراءة محدودة ويضع القائمة نفسها في المعاينة. يعيد منفّذ الجرد فحص جلسة المحادثة وإذن التحكم قبل كل قراءة. يسجل معرّفات الأدوات وحالاتها. تعرض الأحداث أسماء النوافذ دون حفظها في سجل المحادثة.

## Authenticate the normal-browser extension

The loopback Browser Bridge uses a separate random bearer token. The desktop app stores the token encrypted with the local SecurityManager. In Settings > Facebook, choose **Show / copy extension token**, open the Browser Bridge extension options page, paste the token and save. The extension stores it in its own local storage and sends it with every bridge request. Do not share the token. Rotating it in the app revokes the previous extension session and queued commands; paste the new token into extension options. The Android pairing token is separate. CORS preflight is restricted to extension origins and does not authorize commands by itself.



## Native Anthropic provider and Gemini continuation boundary — 2026-12-03

The desktop runtime now includes a native Anthropic Messages adapter. It maps the application's canonical tool schema to Anthropic tools and input schemas, maps assistant tool proposals to tool_use, and maps completed application tool results back to tool_result using the original tool-use ID. Credentials are stored in the encrypted named-secret vault. The adapter uses the current Messages endpoint and API version documented by Anthropic: https://platform.claude.com/docs/en/api/messages/create.

Native Gemini GenerateContent is deliberately not enabled for tool-using conversations yet. Gemini 2.5/3-series reasoning responses can include provider-native thoughtSignature data that must be preserved and replayed unchanged for multi-turn continuation. The current runtime normalizes tool calls into a provider-neutral structure and does not persist the complete native response parts/signatures. Shipping a native adapter before that persistence work would risk broken tool continuations. See Google's guide: https://ai.google.dev/gemini-api/docs/thought-signatures.

A Gemini OpenAI-compatible endpoint can be entered through the existing OpenAI-compatible provider settings, but that path is not considered live-provider verified by mocked CI. Native Gemini support remains blocked on durable provider-specific continuation state and live acceptance.
