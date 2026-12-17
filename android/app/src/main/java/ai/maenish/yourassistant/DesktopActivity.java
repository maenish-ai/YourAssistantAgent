package ai.maenish.yourassistant;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;

public final class DesktopActivity extends Activity {
    static final String DESKTOP_TEXT_ALLOWED = "desktop_text_allowed";
    static final String WINDOW_CONTROL_ALLOWED = "window_control_allowed";
    static final String LIVE_AUDIO_ALLOWED = "desktop_live_audio_allowed";
    static final String RELAY_AUDIO_PREVIEW = "desktop_relay_audio_preview";
    static final String FILES_ALLOWED = "desktop_files_allowed";
    static final String COMMAND_DRAFT = "desktop_command_draft";
    private final Handler main=new Handler(Looper.getMainLooper());
    private final java.util.concurrent.ThreadPoolExecutor network=new java.util.concurrent.ThreadPoolExecutor(1,1,0L,java.util.concurrent.TimeUnit.MILLISECONDS,new java.util.concurrent.LinkedBlockingQueue<>());
    private static final int LIVE_AUDIO_PERMISSION = 302;
    private ApiClient api;
    private volatile ApiClient liveAudioConnection;
    private Button liveAudioButton;
    private boolean liveAudioPermissionPending, liveAudioWorkerPending, relayAudioPreview;
    private RemoteScreenView screen;
    private TextView status;
    private EditText computerText;
    private TextView draftStatus;
    private String textFrame = "";
    private int draftGeneration;
    private boolean preparingDraft;
    private android.app.AlertDialog draftReview;
    private android.app.AlertDialog receiptReview;
    private String screenImageId = "";
    private String sentTextId;
    private String sentText;
    private PendingDesktopText pendingText;
    private int unknownTextChecks;
    private boolean textSending, textChecking, textAllowed;
    private final Runnable checkText = this::checkTextDelivery;
    private static final int DESKTOP_SPEECH = 301;
    private boolean resumed, destroyed, polling;
    private final Runnable poll=this::frame;
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        textAllowed = getIntent().getBooleanExtra(DESKTOP_TEXT_ALLOWED, true);
        relayAudioPreview = getIntent().getBooleanExtra(RELAY_AUDIO_PREVIEW, false);
        LinearLayout root=AppUi.root(this);
        AppUi.header(this,root,"سطح المكتب","تحكم مباشر • جلسة Windows المفتوحة",true);
        status=AppUi.label(this,"",12,true); status.setText("تكبير بإصبعين، نقرة للنقر، ضغط مطوّل للزر الأيمن. الشاشة الرئيسية فقط."); root.addView(status);
        screen=new RemoteScreenView(this,(action,x,y,endX,endY,id)->{
            try {
                JSONObject data=new JSONObject().put("action",action).put("x",x).put("y",y).put("frame_id",id);
                if("drag".equals(action)) data.put("end_x",endX).put("end_y",endY);
                input(data);
            } catch(Exception e){status.setText("تعذر تجهيز النقرة.");}
        });
        root.addView(screen,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout windows=new LinearLayout(this);
        add(windows,"اختيار نافذة",this::chooseWindow)
                .setEnabled(getIntent().getBooleanExtra(WINDOW_CONTROL_ALLOWED, true));
        add(windows,"تبويب جديد",()->keys("CTRL","T"));
        add(windows,"إغلاق تبويب",()->keys("CTRL","W"));
        add(windows,"إغلاق نافذة",()->new android.app.AlertDialog.Builder(this).setTitle("إغلاق النافذة الظاهرة؟")
            .setMessage("قد تظهر مطالبة بحفظ العمل. يمكنك التعامل معها من شاشة الهاتف.")
            .setPositiveButton("إغلاق",(d,w)->keys("ALT","F4")).setNegativeButton("إلغاء",null).show());root.addView(windows);
        LinearLayout keyboard=new LinearLayout(this);keyboard.setOrientation(LinearLayout.VERTICAL);keyboard.setVisibility(android.view.View.GONE);
        LinearLayout toolbar=new LinearLayout(this);
        add(toolbar,"اكتب على الكمبيوتر",()->keyboard.setVisibility(keyboard.getVisibility()==android.view.View.VISIBLE?android.view.View.GONE:android.view.View.VISIBLE));
        add(toolbar,"ملاءمة",()->screen.reset());
        add(toolbar,"سحب / نقر",()->{screen.dragMode=!screen.dragMode;status.setText(screen.dragMode?"وضع سحب العناصر مفعّل":"وضع النقر مفعّل");});
        add(toolbar,"إيقاف المهمة",()->{stopLiveAudio();post("/v1/desktop/stop",new JSONObject());});
        root.addView(toolbar);root.addView(keyboard);
        if (getIntent().getBooleanExtra(LIVE_AUDIO_ALLOWED, false)) {
            liveAudioButton = AppUi.button(this, audioButtonLabel(), this::toggleLiveAudio, false);
            root.addView(liveAudioButton);
        }
        LinearLayout modes=new LinearLayout(this);
        add(modes,"تحديث",()->frame());
        add(modes,"الملفات",()->startActivity(new android.content.Intent(this, FilesActivity.class)))
                .setEnabled(getIntent().getBooleanExtra(FILES_ALLOWED, true));
        add(modes,"مفاتيح",()->{
            String[] labels={"←","→","↑","↓","Delete","Home","End","Page Up","Page Down","F5","Ctrl+S","Ctrl+F","Start"};
            String[][] values={{"LEFT"},{"RIGHT"},{"UP"},{"DOWN"},{"DELETE"},{"HOME"},{"END"},{"PAGEUP"},{"PAGEDOWN"},{"F5"},{"CTRL","S"},{"CTRL","F"},{"WIN"}};
            new android.app.AlertDialog.Builder(this).setTitle("لوحة المفاتيح").setItems(labels,(dialog,index)->keys(values[index])).show();
        }); keyboard.addView(modes);
        computerText=AppUi.field(this,"اكتب أو أملي النص هنا…");
        computerText.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        computerText.setMaxLines(2);keyboard.addView(computerText);
        draftStatus = AppUi.label(this, textAllowed
                ? "اختر الحقل على شاشة الكمبيوتر قبل إدخال النص. إملاء الهاتف يجهّز نصًا في المسودة."
                : "نسخة الكمبيوتر المتصلة لا تتيح إدخال المسودة. يمكنك مراجعتها كأمر للمساعد.", 12, true);
        keyboard.addView(draftStatus);
        if (state != null) {
            computerText.setText(state.getString("computerDraft", ""));
        }
        computerText.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                // A replacement can have identical text. A late receipt belongs to the old draft.
                sentText = null;
            }
            @Override public void afterTextChanged(android.text.Editable s) {}
        });
        LinearLayout typing=new LinearLayout(this);
        add(typing,"🎙 إملاء للمسودة",this::startDesktopSpeech);
        add(typing,"تأكيد الحقل",()->{
            textFrame=screen.frameId();
            draftStatus.setText(textFrame.isEmpty()?"حدّث الشاشة، وانقر حقل الكتابة على الكمبيوتر أولاً.":"تم تثبيت النافذة الظاهرة. أدخل النص قبل انتهاء صلاحية الصورة.");
        }).setEnabled(textAllowed);
        add(typing,"إدخال النص",()->typeComputerDraft(false)).setEnabled(textAllowed);
        add(typing,"ChatGPT",()->typeComputerDraft(true)).setEnabled(textAllowed);
        keyboard.addView(typing);
        keyboard.addView(AppUi.button(this, "راجع أمرًا للمساعد", this::reviewAssistantCommand, false));
        LinearLayout keys=new LinearLayout(this);
        add(keys,"إرسال Enter",()->keys("ENTER"));add(keys,"Tab",()->keys("TAB"));
        add(keys,"⌫",()->keys("BACKSPACE"));add(keys,"Esc",()->keys("ESC"));keyboard.addView(keys);
        LinearLayout shortcuts=new LinearLayout(this);
        add(shortcuts,"العنوان",()->keys("CTRL","L"));add(shortcuts,"تحديد",()->keys("CTRL","A"));add(shortcuts,"نسخ",()->keys("CTRL","C"));add(shortcuts,"لصق",()->keys("CTRL","V"));add(shortcuts,"النوافذ",()->keys("ALT","TAB"));keyboard.addView(shortcuts);
        LinearLayout scroll=new LinearLayout(this);add(scroll,"أعلى",()->wheel(3));add(scroll,"أسفل",()->wheel(-3));add(scroll,"سطح المكتب",()->keys("WIN","D"));keyboard.addView(scroll);
        try {
            SecureStore store = new SecureStore(this);
            String token = store.token();
            api = new ApiClient(store.url(), token);
            pendingText = new PendingDesktopText(this, api.origin(), token);
            sentTextId = pendingText.pending();
            if (sentTextId != null) {
                keyboard.setVisibility(android.view.View.VISIBLE);
                draftStatus.setText("أستعيد نتيجة طلب الكتابة السابق. لن يُعاد إرسال النص تلقائيًا.");
            }
        } catch (Exception e) {
            status.setText("ارجع للمحادثة واضبط الاتصال أولاً.");
        }
    }
    private void toggleLiveAudio() {
        if (liveAudioConnection != null) {
            stopLiveAudio();
            return;
        }
        if (!resumed || api == null || liveAudioPermissionPending || liveAudioWorkerPending) return;
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            liveAudioPermissionPending = true;
            requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO}, LIVE_AUDIO_PERMISSION);
            return;
        }
        startLiveAudio();
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] grants) {
        super.onRequestPermissionsResult(request, permissions, grants);
        if (request != LIVE_AUDIO_PERMISSION) return;
        boolean requested = liveAudioPermissionPending;
        liveAudioPermissionPending = false;
        if (!requested || !resumed) return;
        boolean granted = grants.length > 0 && grants[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
        status.setText(granted ? "تم منح الإذن. اضغط زر الميكروفون للبدء."
                : "لم يُمنح إذن الميكروفون. فعّله من إعدادات أذونات التطبيق على الهاتف.");
    }

    private void startLiveAudio() {
        final ApiClient client;
        try {
            client = api.separateConnection();
        } catch (ApiClient.ApiException e) {
            status.setText(e.getMessage());
            return;
        }
        liveAudioConnection = client;
        liveAudioWorkerPending = true;
        liveAudioButton.setText(relayAudioPreview ? "إيقاف معاينة الصوت" : "إيقاف بث الميكروفون");
        status.setText("جاري فحص مخرج الصوت على Windows…");
        new Thread(() -> {
            String message;
            try {
                ApiClient.LiveAudioWriter capture = output ->
                        LiveMicrophone.capture(this, output, () -> liveAudioConnection != client);
                if (relayAudioPreview) {
                    client.relayAudioPreview(output -> {
                        main.post(() -> {
                            if (liveAudioConnection == client) status.setText("جاري تسجيل مقطع لمدة 10 ثوانٍ للمعاينة…");
                        });
                        capture.write(output);
                    }, () -> liveAudioConnection != client, () -> main.post(() -> {
                        if (liveAudioConnection == client) status.setText("جاري إرسال المقطع المشفّر للمعاينة على Windows…");
                    }));
                    message = "اكتملت معاينة الصوت. تحقق من مدخل الصوت في برنامج Windows.";
                } else {
                    client.liveAudio(LiveMicrophone.BYTES, output -> {
                        main.post(() -> {
                            if (liveAudioConnection == client) status.setText("جاري بث الميكروفون إلى Windows…");
                        });
                        capture.write(output);
                    });
                    message = "أكد Windows تشغيل المقطع على المخرج المحدد. تأكد أن البرنامج يستخدم مدخل الكابل الصوتي.";
                }
            } catch (Exception e) {
                message = e instanceof ApiClient.ApiException ? e.getMessage()
                        : "تعذر إرسال صوت الميكروفون. افحص الاتصال وجهاز الصوت في Windows.";
            } finally {
                client.close();
            }
            final String result = message;
            main.post(() -> {
                if (destroyed) return;
                boolean wasActive = liveAudioConnection == client;
                liveAudioConnection = null;
                liveAudioWorkerPending = false;
                liveAudioButton.setText(audioButtonLabel());
                liveAudioButton.setEnabled(true);
                if (wasActive) status.setText(result);
            });
        }, "yaa-live-microphone").start();
    }

    private String audioButtonLabel() {
        return relayAudioPreview ? "معاينة صوت على Windows • مقطع 10 ثوانٍ" : "بث الميكروفون إلى Windows • 10 ثوانٍ";
    }

    private void stopLiveAudio() {
        liveAudioPermissionPending = false;
        ApiClient client = liveAudioConnection;
        liveAudioConnection = null;
        if (client != null) {
            liveAudioButton.setText(audioButtonLabel());
            liveAudioButton.setEnabled(!liveAudioWorkerPending);
            status.setText(relayAudioPreview ? "أوقفت التسجيل محليًا. سيحاول التطبيق إنهاء المعاينة عبر الوسيط."
                    : "توقف بث الميكروفون.");
            // A relay begin may already have reserved a stream. Let its response
            // supply the ID that the worker uses for a targeted stop.
            if (!relayAudioPreview) new Thread(client::close, "yaa-stop-live-microphone").start();
        }
    }

    private void reviewAssistantCommand() {
        String draft = computerText.getText().toString().trim();
        if (draft.isEmpty()) {
            draftStatus.setText("اكتب الأمر أو أمليه أولاً.");
            return;
        }
        if (draft.length() > 3000) {
            draftStatus.setText("اختصر أمر الكمبيوتر إلى 3000 حرف.");
            return;
        }
        if (sentTextId != null) {
            draftStatus.setText("تحقّق من طلب الكتابة الحالي قبل الانتقال للمحادثة.");
            return;
        }
        setResult(RESULT_OK, new android.content.Intent().putExtra(COMMAND_DRAFT, draft));
        finish();
    }

    private void typeComputerDraft(boolean chatgpt) {
        if (!textAllowed || api == null || pendingText == null || textSending || textChecking
                || preparingDraft || draftReview != null || !resumed || destroyed) return;
        if (sentTextId != null) {
            draftStatus.setText("فيه طلب سابق قيد التحقق. راقب الشاشة قبل تكرار الكتابة.");
            checkTextDelivery();
            return;
        }
        String value = computerText.getText().toString();
        if (value.isEmpty()) return;
        if (value.length() > 4000) {
            draftStatus.setText("اختصر النص إلى 4000 حرف أو أرسله على أجزاء.");
            return;
        }
        if (chatgpt) {
            reviewChatDraft(value);
            return;
        }
        final String targetFrame = textFrame;
        if (targetFrame.isEmpty()) {
            draftStatus.setText("انقر حقل الكتابة على شاشة الكمبيوتر ثم اضغط تأكيد الحقل.");
            return;
        }
        submitDraft(false, value, targetFrame);
    }

    private void reviewChatDraft(String value) {
        final int generation = ++draftGeneration;
        textFrame = "";
        preparingDraft = true;
        draftStatus.setText("جارٍ التحقق من حقل ChatGPT. لم يُرسل النص بعد.");
        network.execute(() -> {
            try {
                JSONObject target = api.chatDraftTarget();
                if (!target.optBoolean("draft_ready")) throw new IllegalStateException();
                String frameId = target.getString("frame_id");
                byte[] bytes = Base64.decode(target.getString("image_b64"), Base64.DEFAULT);
                Bitmap image = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                if (image == null || frameId.isEmpty()) throw new IllegalStateException();
                main.post(() -> {
                    if (destroyed || !resumed || generation != draftGeneration) {
                        image.recycle();
                        return;
                    }
                    preparingDraft = false;
                    if (!value.contentEquals(computerText.getText())) {
                        image.recycle();
                        draftStatus.setText("تغيّر النص. راجع المسودة من جديد.");
                        return;
                    }
                    showChatDraftReview(value, frameId, image, generation);
                });
            } catch (Exception ignored) {
                main.post(() -> {
                    if (destroyed || !resumed || generation != draftGeneration) return;
                    preparingDraft = false;
                    draftStatus.setText("تعذّر تثبيت الحقل. حدّث تطبيق الكمبيوتر والإضافة، ثم انقر حقل ChatGPT.");
                });
            }
        });
    }

    private void showChatDraftReview(String value, String frameId, Bitmap image, int generation) {
        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        ImageView preview = new ImageView(this);
        preview.setAdjustViewBounds(true);
        preview.setImageBitmap(image);
        preview.setContentDescription("صورة نافذة الكمبيوتر عند تثبيت الحقل");
        panel.addView(preview, new LinearLayout.LayoutParams(-1, -2));
        TextView text = new TextView(this);
        text.setText(value);
        text.setPadding(24, 18, 24, 18);
        panel.addView(text);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(panel);
        draftStatus.setText("تأكد من المحادثة والنص قبل كتابة المسودة.");
        draftReview = new android.app.AlertDialog.Builder(this)
                .setTitle("كتابة مسودة في ChatGPT؟")
                .setMessage("قد يقرأ الموقع النص بمجرد إدخاله. لن نضغط زر الإرسال.")
                .setView(scroll)
                .setNegativeButton("إلغاء", null)
                .setPositiveButton("كتابة المسودة", (dialog, which) -> {
                    if (generation == draftGeneration && resumed && !destroyed
                            && value.contentEquals(computerText.getText())) {
                        submitDraft(true, value, frameId);
                    }
                }).create();
        draftReview.setOnDismissListener(dialog -> {
            if (draftReview == dialog) draftReview = null;
            preview.setImageDrawable(null);
            if (!destroyed && !textSending && sentTextId == null && generation == draftGeneration)
                draftStatus.setText("لم تُرسل المسودة. راجع الحقل من جديد.");
        });
        draftReview.show();
        final android.app.AlertDialog shown = draftReview;
        main.postDelayed(() -> {
            if (draftReview == shown && !destroyed) shown.dismiss();
        }, 15000);
    }

    private void submitDraft(boolean chatgpt, String value, String targetFrame) {
        if (!resumed || destroyed || !textAllowed || textSending || textChecking || sentTextId != null) return;
        final String identifier = java.util.UUID.randomUUID().toString();
        if (!pendingText.reserve(identifier)) {
            sentTextId = pendingText.pending();
            textFrame = "";
            draftStatus.setText(sentTextId == null ? "تعذر حفظ رقم الطلب؛ لم أرسل النص."
                    : "فيه طلب سابق قيد التحقق. لن أرسل طلبًا جديدًا.");
            if (sentTextId != null) checkTextDelivery();
            return;
        }
        sentTextId = identifier;
        sentText = value;
        unknownTextChecks = 0;
        textSending = true;
        textFrame = "";
        draftStatus.setText("جاري إرسال مسودة الكتابة…");
        network.execute(() -> {
            try {
                api.post("/v1/desktop/text", new JSONObject().put("operation_id", identifier)
                        .put("text", value).put("frame_id", targetFrame).put("chatgpt", chatgpt));
            } catch (Exception ignored) {
                // Query the same operation. Never repeat a write with an uncertain outcome.
            }
            main.post(() -> {
                if (destroyed) return;
                textSending = false;
                checkTextDelivery();
            });
        });
    }

    private void checkTextDelivery() {
        if (api == null || !resumed || destroyed || sentTextId == null || textSending || textChecking) return;
        if (receiptReview != null) return;
        main.removeCallbacks(checkText);
        textChecking = true;
        final String identifier = sentTextId;
        network.execute(() -> {
            JSONObject result;
            try {
                result = api.desktopTextStatus(identifier);
            } catch (Exception e) {
                result = null;
            }
            final JSONObject outcome = result;
            main.post(() -> {
                textChecking = false;
                updateTextDelivery(identifier, outcome);
            });
        });
    }

    private void updateTextDelivery(String identifier, JSONObject outcome) {
        if (destroyed || !identifier.equals(sentTextId)) return;
        String state = outcome == null ? "" : outcome.optString("state");
        if (receiptReview != null) {
            if ("unknown".equals(state)) return;
            dismissReceiptReview();
        }
        switch (state) {
            case "verified":
            case "injected":
                boolean verified = "verified".equals(state);
                boolean clearMatchingDraft = verified && computerText.getText().toString().equals(sentText);
                if (completeTextDelivery(identifier, verified
                        ? "تأكدت من وجود النص في خانة ChatGPT. الإرسال خطوة منفصلة."
                        : "ويندوز نفّذ الإدخال. تأكد من ظهور النص في الحقل قبل الإرسال.") && clearMatchingDraft) {
                    computerText.setText("");
                }
                break;
            case "cancelled":
                completeTextDelivery(identifier, "أُلغي الطلب قبل الكتابة. أكّد الحقل إذا أردت إرسال المسودة من جديد.");
                break;
            case "failed":
                completeTextDelivery(identifier, outcome.optString("message", "تعذر الإدخال. راجع المسودة والحقل قبل المحاولة."));
                break;
            case "queued":
            case "working":
                unknownTextChecks = 0;
                draftStatus.setText("queued".equals(state) ? "وصل النص للطابور؛ بانتظار الكتابة."
                        : "الكمبيوتر ينفّذ الكتابة…");
                if (resumed) main.postDelayed(checkText, 1200);
                break;
            case "unknown":
                if (++unknownTextChecks < 8) {
                    draftStatus.setText("جاري التحقق من نتيجة الكتابة…");
                    if (resumed) main.postDelayed(checkText, 1200);
                    return;
                }
                draftStatus.setText("نتيجة الكتابة غير مؤكدة. افحص الحقل قبل إعادة الكتابة.");
                if (resumed) showReceiptReview(identifier);
                break;
            default:
                // A transport failure or unrecognized payload cannot tell us whether Windows wrote.
                unknownTextChecks = 0;
                draftStatus.setText("تعذر الوصول إلى نتيجة الكتابة. سيبقى طلب التحقق محفوظًا.");
                if (resumed) main.postDelayed(checkText, 3000);
        }
    }

    private void dismissReceiptReview() {
        android.app.AlertDialog previous = receiptReview;
        receiptReview = null;
        if (previous != null) previous.dismiss();
    }

    private void showReceiptReview(String identifier) {
        main.removeCallbacks(checkText);
        android.content.DialogInterface.OnClickListener decide = (dialog, which) -> {
            if (dialog != receiptReview || !resumed || destroyed || !identifier.equals(sentTextId)) return;
            receiptReview = null;
            if (which == android.content.DialogInterface.BUTTON_NEGATIVE) {
                unknownTextChecks = 0;
                checkTextDelivery();
            } else {
                completeTextDelivery(identifier, which == android.content.DialogInterface.BUTTON_POSITIVE
                        ? "سجّلت أنك رأيت النص في الحقل. راجع الحقل قبل أي إرسال آخر."
                        : "سجّلت أنك لم تر النص. أكّد الحقل من جديد إذا أردت إعادة الكتابة.");
            }
        };
        receiptReview = new android.app.AlertDialog.Builder(this)
                .setMessage("افحص الحقل على شاشة الكمبيوتر قبل تسجيل النتيجة. تسجيلها لا يرسل النص.")
                .setPositiveButton("النص موجود", decide)
                .setNeutralButton("النص غير موجود", decide)
                .setNegativeButton("تابع التحقق", decide).create();
        receiptReview.setOnDismissListener(dialog -> {
            if (receiptReview == dialog) receiptReview = null;
        });
        receiptReview.show();
    }

    private boolean completeTextDelivery(String identifier, String message) {
        if (!identifier.equals(sentTextId)) return false;
        textFrame = "";
        if (!pendingText.clear(identifier)) {
            draftStatus.setText("تعذر إغلاق سجل الطلب على الهاتف. افحص الحقل قبل محاولة أخرى.");
            return false;
        }
        sentTextId = null;
        sentText = null;
        main.removeCallbacks(checkText);
        draftStatus.setText(message);
        return true;
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        out.putString("computerDraft", computerText.getText().toString());
    }

    private void startDesktopSpeech() {
        android.content.Intent intent = new android.content.Intent(android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL, android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE, "ar-JO");
        try {
            startActivityForResult(intent, DESKTOP_SPEECH);
        } catch (android.content.ActivityNotFoundException e) {
            draftStatus.setText("الإملاء غير متاح على هاتفك. استخدم لوحة مفاتيح الهاتف للكتابة.");
        }
    }

    @Override protected void onActivityResult(int request, int result, android.content.Intent data) {
        super.onActivityResult(request, result, data);
        if (request != DESKTOP_SPEECH || result != RESULT_OK || data == null) return;
        textFrame = "";
        java.util.ArrayList<String> matches = data.getStringArrayListExtra(android.speech.RecognizerIntent.EXTRA_RESULTS);
        if (matches == null || matches.isEmpty()) return;
        if (computerText.length() > 0) computerText.append(" ");
        computerText.append(matches.get(0));
        computerText.setSelection(computerText.length());
        draftStatus.setText("راجع النص. انقر الحقل في شاشة الكمبيوتر وأكّد اختياره قبل الإدخال.");
    }

    private void chooseWindow(){
        if(api==null||destroyed)return;
        network.execute(()->{try{
            JSONArray rows=api.windows().getJSONArray("windows");String[] titles=new String[rows.length()];
            for(int i=0;i<rows.length();i++)titles[i]=rows.getJSONObject(i).optString("title");
            main.post(()->{if(destroyed)return;if(titles.length==0){status.setText("لا توجد نوافذ ظاهرة قابلة للاختيار.");return;}
                new android.app.AlertDialog.Builder(this).setTitle("انتقل إلى نافذة الكمبيوتر").setItems(titles,(dialog,index)->{
                    try{post("/v1/windows/action",new JSONObject().put("id",rows.getJSONObject(index).getString("id")).put("action","focus"));}
                    catch(Exception e){status.setText("حدّث قائمة النوافذ ثم أعد الاختيار.");}
                }).setNegativeButton("إلغاء",null).show();
            });
        }catch(Exception e){showError(e);}});
    }

    private Button add(LinearLayout row,String label,Runnable action){Button b=AppUi.button(this,label,action,false);b.setTextSize(12);b.setPadding(2,2,2,2);LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,-2,1);p.setMargins(2,3,2,3);row.addView(b,p);return b;}
    private void keys(String... values){try{input(new JSONObject().put("action","keys").put("keys",new JSONArray(values)));}catch(Exception ignored){}}
    private void wheel(int amount){try{input(new JSONObject().put("action","scroll").put("amount",amount));}catch(Exception ignored){}}
    private void input(JSONObject data){
        try{if(!data.has("frame_id"))data.put("frame_id",screen.frameId());post("/v1/desktop/input",data);}
        catch(Exception e){status.setText("تعذر تجهيز الإدخال. حدّث الشاشة.");}
    }
    private void post(String path,JSONObject data){
        if(api==null||destroyed)return;
        network.execute(()->{try{api.post(path,data);main.post(()->{if(!destroyed)status.setText("وصل الطلب؛ راقب الشاشة. رسائل فشل التنفيذ تظهر أيضاً في المحادثة.");});}catch(Exception e){showError(e);}});
    }
    private void frame() {
        if (api == null || destroyed || !resumed || polling) return;
        polling = true;
        final String displayedImage = screen.frameId().isEmpty() ? "" : screenImageId;
        network.execute(() -> {
            try {
                JSONObject result = api.desktop(displayedImage);
                String frameId = result.getString("frame_id");
                String imageId = result.optString("image_id");
                if (result.optBoolean("unchanged") && !displayedImage.isEmpty() && displayedImage.equals(imageId)) {
                    main.post(() -> {
                        polling = false;
                        if (destroyed) return;
                        if (!screen.reuseImage(frameId)) screenImageId = "";
                        schedule();
                    });
                    return;
                }
                byte[] bytes = Base64.decode(result.getString("image_b64"), Base64.DEFAULT);
                Bitmap image = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                if (image == null) throw new IllegalStateException("Invalid screen image");
                main.post(() -> {
                    polling = false;
                    if (destroyed) {
                        image.recycle();
                        return;
                    }
                    screen.image(image, frameId);
                    screenImageId = imageId;
                    schedule();
                });
            } catch (Exception e) {
                main.post(() -> {
                    polling = false;
                    screenImageId = "";
                    schedule();
                });
                showError(e);
            }
        });
    }
    private void schedule(){main.removeCallbacks(poll);if(resumed&&!destroyed)main.postDelayed(poll,1000);}
    private void showError(Exception e){String message=e instanceof ApiClient.ApiException?e.getMessage():"تعذر تحديث الشاشة. افحص الكمبيوتر والاتصال.";main.post(()->{if(!destroyed)status.setText(message);});}
    @Override protected void onResume(){super.onResume();resumed=true;frame();checkTextDelivery();}
    @Override protected void onPause(){
        resumed=false;
        draftGeneration++;
        preparingDraft=false;
        textFrame="";
        if (draftReview != null) draftReview.dismiss();
        dismissReceiptReview();
        stopLiveAudio();
        main.removeCallbacks(poll);
        main.removeCallbacks(checkText);
        super.onPause();
    }
    @Override protected void onDestroy(){destroyed=true;main.removeCallbacksAndMessages(null);if(api!=null)api.close();network.shutdownNow();super.onDestroy();}
}
