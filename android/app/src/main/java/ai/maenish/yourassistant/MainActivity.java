package ai.maenish.yourassistant;

import android.app.Activity;
import android.speech.tts.TextToSpeech;
import android.speech.tts.Voice;
import android.speech.tts.UtteranceProgressListener;
import com.google.zxing.integration.android.IntentIntegrator;
import com.google.zxing.integration.android.IntentResult;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.text.DateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Small native Android client for the user's own home-computer assistant. */
public final class MainActivity extends Activity {
    private static final int PICK_ZIP = 40;
    static final int REVIEW_DESKTOP_COMMAND = 42;
    private static final int RECORD_PERMISSION=41;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private final ExecutorService stopNetwork = Executors.newSingleThreadExecutor();
    private boolean stopPending;
    private int pollFailures;
    private final Set<String> usedApprovalTokens = new HashSet<>();
    private final List<Button> approvalButtons = new ArrayList<>();
    private long approvalExpiresAt;
    private SecureStore credentials;
    private ApiClient api;
    private EditText serverField, tokenField, composer;
    private long composerRevision;
    private boolean verifyingDraft;
    private Button stopButton, taskStatusButton;
    private TextView status;
    private Button connectButton, disconnectButton, diagnosticsButton, sendButton, attachButton, newChatButton, desktopButton, filesButton, computerButton;
    private boolean desktopAllowed, filesAllowed, aiAllowed;
    private boolean taskStatusAllowed, taskQueueAllowed, taskQueueReadAllowed;
    private boolean dictationAllowed;
    private boolean desktopTextAllowed, windowControlAllowed, liveAudioAllowed, relayAudioPreview;
    private enum RecordingRequest { DRAFT, CALL }
    private RecordingRequest microphoneRequest;
    private boolean microphonePermissionGranted, microphonePermissionInFlight;
    private Button micButton, callButton;
    private TextToSpeech voice;
    private BundledFemaleVoice bundledVoice;
    private String activeTtsEngine="";
    private boolean ttsInitializing=false;
    private boolean voicePickerPending=false;
    private boolean callMode=false, waitingForReply=false, speaking=false;
    private String activeVoiceReply;
    private long lastSpeechMs=0, listeningSinceMs=0;
    private final Runnable silenceDetector=new Runnable(){
        @Override public void run(){
            if(!callMode||dictation==null||!dictation.active())return;
            long now=android.os.SystemClock.elapsedRealtime();
            int level=dictation.amplitude();
            if(level>900)lastSpeechMs=now;
            if(now-listeningSinceMs>1800 && lastSpeechMs>0 && now-lastSpeechMs>1250){dictation.finish();return;}
            if(now-listeningSinceMs>=12000){
                if(lastSpeechMs>0){
                    dictation.finish();
                }else{
                    endCall();
                    status.setText("انتهت المحادثة الصوتية بعد فترة صمت. لم يُرسل تسجيل.");
                }
                return;
            }
            main.postDelayed(this,150);
        }
    };
    private PhoneDictation dictation;
    private static final long DICTATION_TIMEOUT_MS = 90_000L;
    private long dictationDeadline;
    private volatile String pendingDictationId;
    private String uploadingDictationId;
    private File dictationUpload;
    private final Runnable dictationTimeout=()->{if(pendingDictationId!=null){cancelPendingDictation();status.setText("تأخر تفريغ الصوت. لم يُرسل أي أمر؛ يمكنك إعادة التسجيل.");if(callMode)main.postDelayed(this::startCallListening,600);updateButtons();}};
    private final Runnable voiceReplyTimeout=()->{
        if(callMode&&waitingForReply){
            endCall();
            status.setText("تأخر الرد الصوتي. قد يكون طلبك ما زال قيد التنفيذ؛ راجع المحادثة قبل إعادة الطلب.");
        }
    };
    private LinearLayout connectionFields, transcript;
    private View chatPage, computerPage, settingsPage;
    private Button chatTab, computerTab, settingsTab;
    private int selectedPage;
    private ScrollView scroll;
    private boolean resumed, destroyed, connected, busy, polling;
    private int generation;
    // A picker result authorizes one transfer to the connection that opened it.
    private Integer zipPickerGeneration;
    private long cursor;
    private String eventEpoch = "";
    private boolean catchingUpEvents;
    private boolean allowReconnect;
    private int reconnectAttempts;
    private static final int MAX_RELAY_REGISTRATION_RETRIES = 5;
    private boolean voiceRequested;
    private boolean safeMode;
    private CrashDiagnostics crashDiagnostics;
    private final Runnable reconnect=()->{if(resumed&&!destroyed&&allowReconnect&&api==null&&!busy)connect(true);};
    private final Runnable poll = this::pollEvents;

    @Override public void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        crashDiagnostics = new CrashDiagnostics(this);
        crashDiagnostics.begin();
        safeMode = crashDiagnostics.safeMode();
        crashDiagnostics.stage("secure_store");
        credentials = new SecureStore(this);
        crashDiagnostics.stage("build_views");
        buildViews();
        if(savedInstanceState!=null)showPage(savedInstanceState.getInt("selected_page",0));
        // Native offline voice is deliberately lazy: do not load ONNX during app startup.
        crashDiagnostics.stage("create_dictation");
        dictation=new PhoneDictation(this,new PhoneDictation.Listener(){
            public void recording(boolean active){micButton.setText(active?"إنهاء التسجيل":"🎙 إملاء صوتي");if(active)status.setText(callMode?"مكالمة مباشرة • تحدث الآن، وسأتوقف عند نهاية كلامك":"أسجل صوتك… اضغط إنهاء التسجيل؛ النص يرجع للمراجعة قبل الإرسال.");updateButtons();}
            public void ready(File audio){uploadDictation(audio);}
            public void error(String message){if(callMode){endCall();}status.setText(message);updateButtons();}
        });
        if (savedInstanceState != null) {
            pendingDictationId = savedInstanceState.getString("dictation_id");
            dictationDeadline = savedInstanceState.getLong("dictation_deadline", 0L);
        }
        serverField.setText(credentials.url());
        try { tokenField.setText(credentials.token()); }
        catch (Exception e) {
            credentials.clear();
            status.setText("تعذر فتح رمز الاقتران المحفوظ. أدخله مجدداً من إعدادات الكمبيوتر.");
        }
        allowReconnect=!safeMode && credentials.autoConnect() && ApiClient.automaticOrigin(credentials.url());
        connectionFields.setVisibility(View.GONE);
        updateButtons();
        crashDiagnostics.stage("startup_complete");
        main.postDelayed(() -> { if (!destroyed && resumed) crashDiagnostics.healthy(); }, 15000);
        // onResume schedules reconnection only for a saved automatic pairing.
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        state.putBoolean("was_connected", connected);
        state.putInt("selected_page",selectedPage);
        state.putString("dictation_id",callMode?null:pendingDictationId);
        if (!callMode && pendingDictationId != null) state.putLong("dictation_deadline", dictationDeadline);
        super.onSaveInstanceState(state);
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private void buildViews() {
        LinearLayout root=AppUi.root(this);
        TextView title=label("Your Assistant",18);
        title.setTypeface(null,android.graphics.Typeface.BOLD);
        root.addView(title);
        status=label("غير مقترن • افتح الإعدادات لربط الكمبيوتر.",12);
        status.setTextColor(AppUi.GREEN);status.setMaxLines(2);root.addView(status);

        FrameLayout pages=new FrameLayout(this);
        root.addView(pages,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout chat=new LinearLayout(this);chat.setOrientation(LinearLayout.VERTICAL);
        chatPage=chat;pages.addView(chat,new FrameLayout.LayoutParams(-1,-1));
        scroll=new ScrollView(this);scroll.setFillViewport(true);
        transcript=new LinearLayout(this);transcript.setOrientation(LinearLayout.VERTICAL);scroll.addView(transcript);
        chat.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout actions=row();
        newChatButton=AppUi.button(this,"محادثة جديدة",this::newChat,false);
        attachButton=AppUi.button(this,"إرسال ملف",this::chooseAttachment,false);
        callButton=AppUi.button(this,"☎ مكالمة",this::toggleCall,false);
        actions.addView(newChatButton,weighted());actions.addView(attachButton,weighted());actions.addView(callButton,weighted());
        chat.addView(actions);
        composer=AppUi.field(this,"اكتب رسالتك…");composer.setMinLines(1);composer.setMaxLines(3);
        composer.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                composerRevision++;
            }
            @Override public void afterTextChanged(Editable s) {}
        });
        composer.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        chat.addView(composer);
        LinearLayout sendRow=row();
        micButton=AppUi.button(this,"🎙 إملاء صوتي",this::toggleDictation,false);
        sendButton=button("إرسال",this::sendText);
        stopButton=AppUi.button(this,"إيقاف",this::stopAssistant,false);
        sendRow.addView(micButton,weighted());sendRow.addView(sendButton,weighted());
        sendRow.addView(stopButton,weighted());chat.addView(sendRow);

        ScrollView computerScroll=new ScrollView(this);computerScroll.setFillViewport(true);
        LinearLayout computer=new LinearLayout(this);computer.setOrientation(LinearLayout.VERTICAL);
        computer.addView(label("الكمبيوتر والملفات",18));
        computer.addView(AppUi.label(this,"تحكم بالكمبيوتر أو افتح ملفاتك بعد الاتصال ومنح الصلاحيات.",13,true));
        desktopButton=AppUi.button(this,"سطح المكتب",()->startActivityForResult(new Intent(this,DesktopActivity.class)
                .putExtra(DesktopActivity.DESKTOP_TEXT_ALLOWED,desktopTextAllowed)
                .putExtra(DesktopActivity.WINDOW_CONTROL_ALLOWED,windowControlAllowed)
                .putExtra(DesktopActivity.FILES_ALLOWED,filesAllowed)
                .putExtra(DesktopActivity.LIVE_AUDIO_ALLOWED,liveAudioAllowed)
                .putExtra(DesktopActivity.RELAY_AUDIO_PREVIEW,relayAudioPreview), REVIEW_DESKTOP_COMMAND),false);
        filesButton=AppUi.button(this,"الملفات",()->startActivity(new Intent(this,FilesActivity.class)),false);
        computerButton=AppUi.button(this,"طلب مهمة على الكمبيوتر",()->showDesktopCommandDraft("/computer "),false);
        taskStatusButton = AppUi.button(this, "حالة آخر مهمة", this::requestTaskStatus, false);
        computer.addView(desktopButton,AppUi.space(this));computer.addView(filesButton,AppUi.space(this));computer.addView(computerButton,AppUi.space(this));
        computer.addView(taskStatusButton, AppUi.space(this));
        computerScroll.addView(computer);computerPage=computerScroll;pages.addView(computerScroll,new FrameLayout.LayoutParams(-1,-1));

        ScrollView settingsScroll=new ScrollView(this);settingsScroll.setFillViewport(true);
        LinearLayout settings=new LinearLayout(this);settings.setOrientation(LinearLayout.VERTICAL);
        settings.addView(label("الإعدادات والاتصال",18));
        LinearLayout pairing=AppUi.card(this);
        pairing.addView(label("ربط هاتفك بكمبيوتر البيت",16));
        pairing.addView(button("مسح QR وإقران الكمبيوتر",this::scanPairing));
        pairing.addView(AppUi.button(this, "إعدادات Wi-Fi في الهاتف", this::openPhoneWifiSettings, false));
        LinearLayout pairingActions=row();
        pairingActions.addView(button("اتصال",()->{
            if(serverField.getText().toString().isEmpty())showPairingHelp();else connect();
        }),weighted());
        pairingActions.addView(AppUi.button(this,"إعدادات الربط",()->connectionFields.setVisibility(connectionFields.getVisibility()==View.VISIBLE?View.GONE:View.VISIBLE),false),weighted());
        disconnectButton=AppUi.button(this,"قطع الاتصال",this::disconnect,false);pairingActions.addView(disconnectButton,weighted());
        pairing.addView(pairingActions,AppUi.space(this));
        connectionFields=new LinearLayout(this);connectionFields.setOrientation(LinearLayout.VERTICAL);
        serverField=field("عنوان HTTPS — إعداد متقدم",false);serverField.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_URI);
        tokenField=field("مفتاح الاقتران — إعداد متقدم",true);tokenField.setSaveEnabled(false);tokenField.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        serverField.setSaveEnabled(false);
        serverField.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        watchPairingField(serverField);
        watchPairingField(tokenField);
        connectionFields.addView(serverField,AppUi.space(this));connectionFields.addView(tokenField,AppUi.space(this));
        connectButton=button("حفظ واتصال",this::connect);connectionFields.addView(connectButton,AppUi.space(this));
        diagnosticsButton=AppUi.button(this,"تشخيص الاتصال",this::diagnostics,false);connectionFields.addView(diagnosticsButton,AppUi.space(this));
        connectionFields.addView(AppUi.button(this,"نسيان الكمبيوتر",this::confirmForgetComputer,false));
        connectionFields.addView(AppUi.button(this,"كيف أربط الجهازين؟",this::showPairingHelp,false));pairing.addView(connectionFields);
        settings.addView(pairing,AppUi.space(this));
        LinearLayout phoneSettings=AppUi.card(this);
        phoneSettings.addView(label("إعدادات الهاتف المحلية",16));
        phoneSettings.addView(AppUi.button(this,"إعدادات Bluetooth",()->openLocalSystemSettings(android.provider.Settings.ACTION_BLUETOOTH_SETTINGS,"Bluetooth"),false));
        phoneSettings.addView(AppUi.button(this,"إعدادات البطارية",()->openLocalSystemSettings(android.provider.Settings.ACTION_BATTERY_SAVER_SETTINGS,"البطارية"),false));
        settings.addView(phoneSettings,AppUi.space(this));
        settings.addView(AppUi.button(this,"تقرير أعطال التطبيق",this::showCrashReport,false),AppUi.space(this));
        settings.addView(AppUi.button(this,"🔊 إعدادات محرك صوت الهاتف",this::openVoiceSettings,false),AppUi.space(this));
        settings.addView(AppUi.button(this,"🔊 تجربة واختيار صوت عربي",this::chooseArabicVoice,false),AppUi.space(this));
        settingsScroll.addView(settings);settingsPage=settingsScroll;pages.addView(settingsScroll,new FrameLayout.LayoutParams(-1,-1));

        LinearLayout navigation=row();
        chatTab=AppUi.button(this,"المحادثة",()->showPage(0),false);
        computerTab=AppUi.button(this,"الكمبيوتر",()->showPage(1),false);
        settingsTab=AppUi.button(this,"الإعدادات",()->showPage(2),false);
        navigation.addView(chatTab,weighted());navigation.addView(computerTab,weighted());navigation.addView(settingsTab,weighted());
        root.addView(navigation);
        showPage(0);
    }

    private void openPhoneWifiSettings() {
        openLocalSystemSettings(android.provider.Settings.ACTION_WIFI_SETTINGS,"Wi-Fi");
    }

    // Only called from explicit local buttons with fixed system actions.
    // No remote data, settings changes or extra permissions are involved.
    private void openLocalSystemSettings(String action,String label) {
        try {
            startActivity(new Intent(action));
        } catch (android.content.ActivityNotFoundException | SecurityException error) {
            status.setText("تعذر فتح إعدادات "+label+". افتحها من إعدادات الهاتف.");
        }
    }

    private void showPage(int page){
        selectedPage=page>=0&&page<=2?page:0;
        chatPage.setVisibility(selectedPage==0?View.VISIBLE:View.GONE);
        computerPage.setVisibility(selectedPage==1?View.VISIBLE:View.GONE);
        settingsPage.setVisibility(selectedPage==2?View.VISIBLE:View.GONE);
        Button[] tabs={chatTab,computerTab,settingsTab};
        for(int i=0;i<tabs.length;i++){
            tabs[i].setSelected(i==selectedPage);
            tabs[i].setTextColor(i==selectedPage?AppUi.GREEN:AppUi.TEXT);
            tabs[i].setContentDescription(tabs[i].getText()+(i==selectedPage?"، الصفحة الحالية":""));
        }
    }

    private void showCrashReport(){
        new android.app.AlertDialog.Builder(this).setTitle("تشخيص أعطال Android")
            .setMessage(crashDiagnostics.report())
            .setPositiveButton("نسخ التقرير",(d,w)->{
                android.content.ClipboardManager cb=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                if(cb!=null)cb.setPrimaryClip(android.content.ClipData.newPlainText("Android diagnostics",crashDiagnostics.report()));
            })
            .setNeutralButton("تشغيل عادي في المرة القادمة",(d,w)->crashDiagnostics.clearSafeMode())
            .setNegativeButton("إغلاق",null).show();
    }

    private void ensureVoice(){
        if(voiceRequested || safeMode) return;
        voiceRequested=true;
        crashDiagnostics.stage("voice_user_requested");
        try {
            bundledVoice=new BundledFemaleVoice(this,main,new BundledFemaleVoice.Listener(){
                public void onStart(){speaking=true;}
                public void onDone(){speaking=false;if(callMode&&!waitingForReply)startCallListening();}
                public void onError(String reason){if(status!=null)status.setText("تعذر تشغيل الصوت المحلي؛ سيتم استخدام صوت الهاتف.");}
            });
            // Do not eagerly load the native ONNX model: system TTS is the stable fallback.
            initializeVoiceEngine();
        }catch(Throwable t){crashDiagnostics.failure("voice_setup",t);voiceRequested=false;}
    }

    private void scanPairing(){
        try{
            IntentIntegrator scanner=new IntentIntegrator(this);
            scanner.setCaptureActivity(PairingCaptureActivity.class);
            scanner.setDesiredBarcodeFormats(IntentIntegrator.QR_CODE);
            scanner.setPrompt("افتح ربط الهاتف في برنامج Windows وامسح الرمز");
            scanner.addExtra("SHOW_MISSING_CAMERA_PERMISSION_DIALOG",true);
            scanner.addExtra("MISSING_CAMERA_PERMISSION_DIALOG_MESSAGE","اسمح بالكاميرا لمسح رمز الكمبيوتر. يمكنك تفعيل الإذن من إعدادات التطبيق ثم المحاولة مجدداً.");
            scanner.setBeepEnabled(false);scanner.setOrientationLocked(false);scanner.initiateScan();
        }catch(RuntimeException e){
            status.setText("تعذر فتح ماسح QR. تأكد من إتاحة الكاميرا للتطبيق ثم أعد المحاولة.");
        }
    }

    private void showPairingHelp(){
        new android.app.AlertDialog.Builder(this).setTitle("ربط Windows وAndroid")
            .setMessage("على شبكة البيت: افتح ربط الهاتف في Windows واختر الاستضافة على هذا الكمبيوتر. شغّلها ثم امسح QR والهاتف على نفس شبكة Wi-Fi.\n\nمن شبكة ثانية أو بيانات الهاتف: اختر الاتصال عبر خادم وسيط في Windows. استورد إعداد خادم HTTPS المنشور أو أدخل عنوانه ومفتاح تسجيله، وانتظر ظهور حالة «خادم الإقران متصل»، ثم امسح QR الجديد. هذا المسار يعمل بدون فتح منفذ في راوتر البيت.\n\nخلي الكمبيوتر مستيقظاً وبرنامج المساعد مفتوح القفل.")
            .setPositiveButton("فهمت",null).show();
    }

    private TextView label(String text,int size){TextView v=AppUi.label(this,text,size,false);v.setTextIsSelectable(true);return v;}
    private EditText field(String hint,boolean secret){EditText v=AppUi.field(this,hint);v.setSingleLine(true);v.setTextDirection(View.TEXT_DIRECTION_LTR);if(secret)v.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);return v;}
    private Button button(String text,Runnable action){return AppUi.button(this,text,action,true);}

    private LinearLayout row() {
        LinearLayout view = new LinearLayout(this);
        view.setOrientation(LinearLayout.HORIZONTAL);
        return view;
    }

    private LinearLayout.LayoutParams weighted() {
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);p.setMargins(dp(3),dp(2),dp(3),dp(2));return p;
    }

    private boolean current(int requestGeneration) { return !destroyed && generation == requestGeneration; }

    private void updateButtons() {
        boolean voiceActive=dictation!=null&&dictation.active();
        boolean voiceWaiting=pendingDictationId!=null;
        sendButton.setEnabled(connected && !busy&&!voiceActive&&!voiceWaiting);
        attachButton.setEnabled(connected && !busy&&!voiceActive&&!voiceWaiting);
        newChatButton.setEnabled(connected && !busy&&!voiceActive&&!voiceWaiting);
        diagnosticsButton.setEnabled(connected && !busy&&!voiceActive&&!voiceWaiting);
        taskStatusButton.setEnabled(connected && taskStatusAllowed && !busy && !voiceActive && !voiceWaiting);
        micButton.setEnabled(!callMode&&(voiceActive||(connected&&dictationAllowed&&!busy&&!voiceWaiting)));
        if(callButton!=null){callButton.setEnabled(callMode||canStartCall());callButton.setText(callMode?"■ إنهاء المكالمة":"☎ بدء محادثة صوتية");}
        composer.setEnabled(connected && !busy);
        connectButton.setEnabled(!busy);
        stopButton.setEnabled(connected && !stopPending);
        disconnectButton.setEnabled(api != null || allowReconnect);
        desktopButton.setEnabled(connected && desktopAllowed);filesButton.setEnabled(connected && filesAllowed);computerButton.setEnabled(connected && aiAllowed && !busy);
    }

    private void stopAssistant() {
        if (!connected || api == null || stopPending) return;
        final ApiClient activeClient = api;
        final int requestGeneration = generation;
        endCall();
        if (dictation != null) dictation.cancel();
        cancelPendingDictation();
        microphoneRequest = null;
        stopPending = true;
        updateButtons();
        status.setText("جاري إرسال طلب الإيقاف…");
        stopNetwork.execute(() -> {
            String result;
            try {
                ApiClient stopClient = activeClient.separateConnection();
                try {
                    stopClient.post("/v1/desktop/stop", new JSONObject());
                    result = "وصل طلب الإيقاف للكمبيوتر. راجع آخر خطوة في المحادثة.";
                } finally {
                    stopClient.close();
                }
            } catch (Exception e) {
                result = "لم أتأكد من وصول الإيقاف. افحص الاتصال وحالة المهمة.";
            }
            final String message = result;
            main.post(() -> completeStop(requestGeneration, message));
        });
    }

    private void completeStop(int requestGeneration, String message) {
        if (!current(requestGeneration)) return;
        stopPending = false;
        status.setText(message);
        appendText(message, "الإيقاف");
        updateButtons();
    }

    private void watchPairingField(EditText field) {
        field.addTextChangedListener(new TextWatcher() {
            private String previousAddress;

            @Override public void beforeTextChanged(CharSequence text, int start, int count, int after) {
                if (field == serverField) previousAddress = text.toString();
            }

            @Override public void onTextChanged(CharSequence text, int start, int before, int count) {}

            @Override public void afterTextChanged(Editable text) {
                if (field == serverField && text.toString().equals(previousAddress)) return;
                // Invalidate pending manual callbacks before they can commit an obsolete draft.
                // Automatic reconnect uses the saved pairing independently of these fields.
                if (verifyingDraft) disconnect(false);
                if (field == serverField && tokenField.length() != 0) tokenField.setText("");
            }
        });
    }

    private void connect() { connect(false); }
    private void connect(boolean resume) {
        crashDiagnostics.stage("connecting");
        final ApiClient client;
        final String url;
        final String token;
        if (resume) {
            url = credentials.url();
            try {
                token = credentials.token();
            } catch (Exception e) {
                showPairingRejected();
                return;
            }
            if (!ApiClient.automaticOrigin(url) || token.isEmpty()) {
                showPairingRejected();
                return;
            }
        } else {
            url = serverField.getText().toString().trim();
            token = tokenField.getText().toString().trim();
        }
        try {
            client = new ApiClient(url, token);
        } catch (ApiClient.ApiException e) {
            if (resume) showPairingRejected();
            else status.setText(e.getMessage());
            return;
        }
        final boolean preserveConversation = resume;
        if (!resume) {
            cancelPendingDictation();
            // A draft is authorized only by this click/scan until verified and saved.
            allowReconnect = false;
            reconnectAttempts = 0;
        }
        final long after=preserveConversation?cursor:0;
        final String epoch=preserveConversation?eventEpoch:"";
        disconnect(false,preserveConversation);
        verifyingDraft = !resume;
        api = client;
        final int requestGeneration = ++generation;
        busy = true;
        status.setText("جاري الاتصال بالكمبيوتر…");
        updateButtons();
        network.execute(() -> {
            try {
                JSONObject response = client.events(after, epoch);
                JSONObject permissions=client.capabilities();
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    verifyingDraft = false;
                    if (!resume) {
                        try {
                            credentials.save(client.origin(), token);
                            allowReconnect = ApiClient.automaticOrigin(client.origin());
                            credentials.autoConnect(allowReconnect);
                        } catch (Exception e) {
                            busy = false;
                            connected = false;
                            client.close();
                            api = null;
                            status.setText("تعذر حفظ الاقتران بأمان. أعد المحاولة.");
                            updateButtons();
                            return;
                        }
                        serverField.setText(client.origin());
                        tokenField.setText(token);
                    }
                    if (!resume || (url.contentEquals(serverField.getText()) && token.contentEquals(tokenField.getText()))) {
                        connectionFields.setVisibility(View.GONE);
                    }
                    crashDiagnostics.stage("connected");
                    connected = true;
                    reconnectAttempts=0;
                    applyCapabilities(client.origin(), permissions);
                    busy = false;
                    applyConnectedEvents(response,preserveConversation);
                    status.setText(desktopAllowed?"● متصل بـ "+permissions.optString("computer_name","الكمبيوتر")+" • Windows "+permissions.optString("version","")+(dictationAllowed?" • الإملاء متاح":" • إملاء المحادثة غير متاح على الاتصال الحالي"):
                        "● متصل • اضغط تفعيل التحكم الكامل وعرض QR في برنامج Windows لإتاحة الشاشة والملفات والمساعد");
                    updateButtons();
                    schedulePoll(eventPollDelay(response, epoch, after));
                });
            } catch (Exception e) {
                String error = e instanceof ApiClient.ApiException ? e.getMessage() : "تعذر حفظ إعدادات الاتصال بأمان.";
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    verifyingDraft = false;
                    if (e instanceof ApiClient.ApiException &&
                            pairingNeedsAttention((ApiClient.ApiException) e, reconnectAttempts)) {
                        showPairingRejected();
                        return;
                    }
                    busy = false;
                    connected = false;
                    client.close();
                    api = null;
                    status.setText(error);
                    updateButtons();
                    scheduleReconnect();
                });
            }
        });
    }

    private void applyCapabilities(String origin, JSONObject permissions) {
        boolean hadDictation = dictationAllowed;
        desktopAllowed = permissions.optBoolean("desktop");
        filesAllowed = permissions.optBoolean("files");
        aiAllowed = permissions.optBoolean("computer_ai");
        taskStatusAllowed = permissions.optBoolean("task_status");
        taskQueueAllowed = permissions.optBoolean("task_queue");
        taskQueueReadAllowed = permissions.optBoolean("task_queue_read");
        taskStatusButton.setText(taskQueueAllowed ? "مراجعة المهام" : "حالة آخر مهمة");
        dictationAllowed = permissions.optBoolean("dictation");
        desktopTextAllowed = permissions.optBoolean("desktop_text", desktopAllowed);
        windowControlAllowed = permissions.optBoolean("window_control", desktopAllowed);
        relayAudioPreview = origin.startsWith("relay+https://");
        liveAudioAllowed = permissions.optBoolean("live_audio_preview")
                && (relayAudioPreview || origin.startsWith("home+"));
        if (hadDictation && !dictationAllowed) {
            microphoneRequest = null;
            endCall();
            cancelPendingDictation();
        }
    }

    private void scheduleReconnect(){
        main.removeCallbacks(reconnect);
        if(allowReconnect&&resumed&&!destroyed&&api==null){
            long delay=reconnectDelayMs(reconnectAttempts++,0.8+Math.random()*0.4);
            main.postDelayed(reconnect,delay);
        }
    }

    static boolean pairingNeedsAttention(ApiClient.ApiException error, int retries) {
        return error.status == 401 || (error.status == 403 &&
                (!error.relayRegistrationPending || retries >= MAX_RELAY_REGISTRATION_RETRIES));
    }

    static boolean reconnectAfterPollFailure(ApiClient.ApiException error, boolean automatic) {
        int status = error.status;
        return automatic && (error.relayRegistrationPending || status < 0 ||
                status == 502 || status == 503 || status == 504);
    }

    private void showPairingRejected() {
        disconnect(true);
        showPage(2);
        connectionFields.setVisibility(View.VISIBLE);
        status.setText("الاقتران يحتاج مراجعة. افتح المساعد على Windows، ثم امسح رمز QR الظاهر الآن وأعد الاتصال.");
    }

    static long reconnectDelayMs(int attempts,double jitter){
        long base=Math.min(30000L,3000L << Math.min(Math.max(attempts,0),4));
        return Math.min(30000L,Math.max(1000L,(long)(base*jitter)));
    }

    private void confirmForgetComputer() {
        String savedAddress = credentials.url();
        new android.app.AlertDialog.Builder(this)
                .setTitle("نسيان الكمبيوتر؟")
                .setMessage("سيُقطع الاتصال ويُحذف العنوان ومفتاح الاقتران من هذا الهاتف وتُمسح مسودة الربط. "
                        + "لن يُلغى المفتاح على الكمبيوتر وقد تستمر المهام المرسلة.")
                .setNegativeButton("إلغاء", null)
                .setPositiveButton("نسيان الكمبيوتر", (dialog, which) -> {
                    if (destroyed || isFinishing()) return;
                    if (!savedAddress.equals(credentials.url())) {
                        status.setText("تغيّر الاقتران. راجع الكمبيوتر الحالي وأعد المحاولة.");
                        return;
                    }
                    disconnect(true);
                    boolean removed = credentials.forget();
                    tokenField.setText("");
                    serverField.setText("");
                    eventEpoch = "";
                    usedApprovalTokens.clear();
                    resetEventView();
                    status.setText(removed ? "حُذف الاقتران من هذا الهاتف. اربط الكمبيوتر من جديد عند الحاجة."
                            : "تعذّر تأكيد حذف الاقتران من الهاتف. أعد المحاولة.");
                }).show();
    }

    private void disconnect() { disconnect(true); }
    private void disconnect(boolean userRequested) { disconnect(userRequested,false); }
    private void disconnect(boolean userRequested, boolean preserveView) {
        verifyingDraft = false;
        endCall();
        if(dictation!=null)dictation.cancel();
        microphoneRequest=null;
        if(userRequested)cancelPendingDictation();
        uploadingDictationId=null;
        if(userRequested){allowReconnect=false;credentials.autoConnect(false);}
        main.removeCallbacks(reconnect);
        ++generation;
        connected = false;
        taskStatusAllowed = false;
        taskQueueAllowed = false;
        taskQueueReadAllowed = false;
        busy = false;
        stopPending = false;
        polling = false;
        pollFailures = 0;
        main.removeCallbacks(poll);
        if (api != null) api.close();
        api = null;
        if(!preserveView)disableApprovals();
        if (status != null) status.setText("غير متصل. المهام التي وصلت للكمبيوتر قد تستمر؛ راجع حالتها عند إعادة الاتصال.");
        updateButtons();
    }

    private void schedulePoll() { schedulePoll(2000); }

    private void schedulePoll(long delay) {
        main.removeCallbacks(poll);
        if (resumed && connected && !destroyed) main.postDelayed(poll, delay);
    }

    private void pollEvents() {
        if (!resumed || !connected || destroyed || polling || api == null) return;
        polling = true;
        ApiClient client = api;
        int requestGeneration = generation;
        long after = cursor;
        String epoch = eventEpoch;
        network.execute(() -> {
            try {
                JSONObject response = client.events(after, epoch);
                JSONObject permissions = !epoch.isEmpty() && !epoch.equals(validEventEpoch(response))
                        ? client.capabilities() : null;
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    polling = false;
                    if (permissions != null) {
                        applyCapabilities(client.origin(), permissions);
                        updateButtons();
                    }
                    CharSequence before=status.getText();applyEvents(response);
                    if (pollFailures > 0 && android.text.TextUtils.equals(before, status.getText())) {
                        status.setText("متصل • استؤنف تحديث المحادثة.");
                    }
                    pollFailures = 0;
                    schedulePoll(eventPollDelay(response, epoch, after));
                });
            } catch (ApiClient.ApiException e) {
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    handlePollFailure(e);
                });
            }
        });
    }

    private void handlePollFailure(ApiClient.ApiException error) {
        polling = false;
        if (pairingNeedsAttention(error, reconnectAttempts)) {
            showPairingRejected();
            return;
        }
        if (reconnectAfterPollFailure(error, allowReconnect)) {
            disconnect(false, true);
            status.setText(error.getMessage());
            scheduleReconnect();
            return;
        }
        pollFailures = Math.min(pollFailures + 1, 5);
        status.setText(error.status == 429
                ? "الخادم طلب تخفيف الطلبات. سيحاول التطبيق تحديث المحادثة بعد مهلة."
                : error.getMessage());
        schedulePoll(reconnectDelayMs(pollFailures - 1, 0.8 + Math.random() * 0.4));
    }

    private void applyConnectedEvents(JSONObject response, boolean resume) {
        if (!resume) {
            if (eventEpoch.isEmpty() || !eventEpoch.equals(validEventEpoch(response))) usedApprovalTokens.clear();
            eventEpoch = "";
            resetEventView();
        }
        applyEvents(response);
    }

    private void resetEventView() {
        cursor = 0;
        transcript.removeAllViews();
        disableApprovals();
    }

    private static String validEventEpoch(JSONObject response) {
        String epoch = response.optString("epoch", "");
        return epoch.matches("[0-9a-f]{32}") ? epoch : "";
    }

    private long eventPollDelay(JSONObject response, String previousEpoch, long previousCursor) {
        boolean rebased = response.optBoolean("reset", false) || !previousEpoch.equals(eventEpoch);
        return response.optBoolean("has_more") && cursor > (rebased ? 0 : previousCursor) ? 0 : 2000;
    }

    private void applyEvents(JSONObject response) {
        String epoch = validEventEpoch(response);
        boolean changedEpoch = !eventEpoch.isEmpty() && !eventEpoch.equals(epoch);
        if (changedEpoch) {
            usedApprovalTokens.clear();
            endCall();
            cancelPendingDictation();
        }
        if (response.optBoolean("reset", false) || changedEpoch) resetEventView();
        eventEpoch = epoch;
        boolean hasMore = response.optBoolean("has_more", false);
        boolean wasCatchingUp = catchingUpEvents;
        catchingUpEvents = wasCatchingUp || hasMore;
        if (catchingUpEvents) refreshApprovalButtons();
        StringBuilder speech = new StringBuilder();
        JSONObject dictationEvent = null;
        JSONArray events = response.optJSONArray("events");
        if (events != null) for (int i = 0; i < events.length(); i++) {
            JSONObject event = events.optJSONObject(i);
            if (event == null) continue;
            long id = event.optLong("id", 0);
            if (id <= cursor) continue;
            if (event.optBoolean("clear_approval", false)) disableApprovals();
            String text = event.optString("text", "");
            if("progress".equals(event.optString("type"))) {
                JSONObject progress = event.optJSONObject("progress");
                String state = progress == null ? "working" : progress.optString("state", "working");
                String label = "done".equals(state) ? "✓ انتهت الخطوات • راجع النتيجة" :
                        "unverified".equals(state) ? "؟ لم يُتحقق من النتيجة" :
                        "failed".equals(state) ? "⚠ تعذرت المهمة" :
                        "stopped".equals(state) ? "■ توقفت المهمة" :
                        "started".equals(state) ? "▶ بدأت المهمة" : "◷ جاري التنفيذ";
                appendText(label + "\n" + text, "تقدم المهمة");
            }
            else if ("dictation".equals(event.optString("type"))) {
                if (dictationEvent == null && pendingDictationId != null
                        && pendingDictationId.equals(event.optString("dictation_id"))) dictationEvent = event;
            }
            else if ("approval".equals(event.optString("type"))) {
                showApproval(event, text);
                if(callMode && !catchingUpEvents){
                    main.removeCallbacks(voiceReplyTimeout);
                    waitingForReply=hasUsableApproval();
                    if(speech.length()>0)speech.append(". ");
                    speech.append(waitingForReply?"هناك طلب موافقة على الشاشة. راجعه واضغط موافق أو إلغاء.":"الموافقة لم تعد متاحة. راجع المحادثة.");
                }
            }
            else {
                appendText(text, "المساعد");
                if(callMode && !hasMore && !text.isEmpty()){
                    main.removeCallbacks(voiceReplyTimeout);
                    waitingForReply=hasUsableApproval();
                    if(speech.length()>0)speech.append(". ");
                    speech.append(text);
                }
            }
            if (event.has("source_path") && event.optString("source_sha256").matches("[a-f0-9]{64}")
                    && event.optLong("source_size", -1) > 0) {
                String source = event.optString("source_path");
                Button saveSource = button("حفظ أرشيف المشروع بعد التحقق", () -> {
                    if (connected) startActivity(new Intent(this, FilesActivity.class)
                            .putExtra("download_path", source).putExtra("download_name", source)
                            .putExtra("source_receipt", event.optString("source_receipt", ""))
                            .putExtra("source_sha256", event.optString("source_sha256"))
                            .putExtra("source_size", event.optLong("source_size")));
                });
                transcript.addView(saveSource); trimAndScroll();
            }
            if (event.has("download_path")) {
                Button download = button("حفظ الملف على الهاتف", () -> {
                    if (connected) startActivity(new Intent(this, FilesActivity.class)
                            .putExtra("download_path", event.optString("download_path"))
                            .putExtra("download_name", event.optString("download_name", "download")));
                });
                transcript.addView(download); trimAndScroll();
            }
            cursor = id;
        }
        cursor = Math.max(cursor, response.optLong("cursor", cursor));
        catchingUpEvents = hasMore;
        refreshApprovalButtons();
        if (wasCatchingUp && !catchingUpEvents && callMode && hasUsableApproval()) {
            main.removeCallbacks(voiceReplyTimeout);
            waitingForReply = true;
            speech.append("هناك طلب موافقة على الشاشة. راجعه واضغط موافق أو إلغاء.");
        }
        // Resolve the page's approval state before a transcript may become a command.
        if (dictationEvent != null) applyDictation(dictationEvent);
        if (callMode && speech.length() > 0) say(speech.toString());
        else if (wasCatchingUp && !catchingUpEvents) startCallListening();
    }

    private void appendText(String text, String sender) {
        if (text.isEmpty()) return;
        TextView view = label(sender + "\n" + text, 16);
        view.setBackground(AppUi.shape("أنت".equals(sender)?Color.rgb(47,40,83):AppUi.PANEL,dp(16)));
        view.setPadding(dp(14),dp(12),dp(14),dp(12));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        params.setMargins(0, dp(5), 0, dp(5));
        transcript.addView(view, params);
        trimAndScroll();
    }

    private void trimAndScroll() {
        while (transcript.getChildCount() > 160) transcript.removeViewAt(0);
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }

    private void disableApprovals() {
        for (Button button : approvalButtons) button.setEnabled(false);
        approvalButtons.clear();
        approvalExpiresAt = 0;
    }

    private void refreshApprovalButtons() {
        boolean usable = !catchingUpEvents &&
                (approvalExpiresAt == 0 || System.currentTimeMillis() < approvalExpiresAt);
        for (Button button : approvalButtons) button.setEnabled(usable);
    }

    private boolean hasUsableApproval(){
        for(Button button:approvalButtons)if(button.isEnabled())return true;
        return false;
    }

    private void showApproval(JSONObject event, String text) {
        disableApprovals();
        String token = event.optString("token", "");
        long expires = (long) (event.optDouble("expires_at", 0) * 1000);
        appendText(text, "معاينة قبل التنفيذ");
        if (token.isEmpty() || usedApprovalTokens.contains(token)) return;
        if (expires > 0) appendText("صلاحية الموافقة حتى " + DateFormat.getTimeInstance(DateFormat.SHORT).format(new Date(expires)), "الموافقة");
        LinearLayout actions = row();
        Button approve = button("موافق — نفّذ", () -> submitApproval(token, true, expires));
        Button cancel = button("إلغاء", () -> submitApproval(token, false, expires));
        approvalExpiresAt = expires;
        approvalButtons.add(approve);
        approvalButtons.add(cancel);
        refreshApprovalButtons();
        actions.addView(approve, weighted());
        actions.addView(cancel, weighted());
        transcript.addView(actions);
        trimAndScroll();
    }

    private void submitApproval(String token, boolean approve, long expires) {
        if (!connected) { status.setText("الاتصال غير متاح. انتظر عودته ثم راجع صلاحية الموافقة قبل إرسالها."); return; }
        if (catchingUpEvents) { status.setText("جاري استكمال تحديث المحادثة. انتظر قبل إرسال الموافقة."); return; }
        if (busy || usedApprovalTokens.contains(token)) return;
        if (expires > 0 && System.currentTimeMillis() >= expires) {
            disableApprovals();
            status.setText("انتهت صلاحية المعاينة. اطلب تجهيز العملية مجدداً.");
            return;
        }
        usedApprovalTokens.add(token);
        disableApprovals();
        if(callMode){waitingForReply=true;main.removeCallbacks(voiceReplyTimeout);main.postDelayed(voiceReplyTimeout,180000);}
        try {
            JSONObject body = new JSONObject().put("token", token).put("approve", approve);
            submit("/v1/approvals", body, approve ? "أرسلت موافقتك؛ انتظر نتيجة التنفيذ." : "أرسلت طلب الإلغاء.", null);
        } catch (Exception e) { main.removeCallbacks(voiceReplyTimeout);waitingForReply=false;status.setText("تعذر تجهيز الموافقة.");if(callMode)main.postDelayed(this::startCallListening,600); }
    }

    static boolean sourceStatusQuery(String text) {
        return text.trim().toLowerCase(java.util.Locale.ROOT).matches(
                "(?:/source_status|حالة مشروع بايثون|python project status)(?:[ \t]+[a-z][a-z0-9_-]{0,47})?");
    }

    private void sendText() {
        if((dictation!=null&&dictation.active())||pendingDictationId!=null)return;
        final String raw = composer.getText().toString();
        final long submittedRevision = composerRevision;
        String text = raw.trim();
        if (!connected || busy || text.isEmpty()) return;
        if (text.length() > 5000) { status.setText("اختصر الرسالة إلى 5000 حرف أو أقل."); return; }
        try {
            JSONObject body = new JSONObject().put("text", text);
            submit("/v1/messages", body, "وصل الطلب لقائمة المهام؛ النتيجة تظهر في المحادثة.", () -> {
                appendText(text, "أنت • وصل الطلب للكمبيوتر");
                // Even identical text can be a new draft entered during the request.
                if (submittedRevision == composerRevision && raw.contentEquals(composer.getText())) {
                    composer.setText("");
                }
            }, !sourceStatusQuery(text));
        } catch (Exception e) { status.setText("تعذر تجهيز الرسالة."); }
    }

    private void newChat() {
        if((dictation!=null&&dictation.active())||pendingDictationId!=null)return;
        if (!connected || busy) return;
        submit("/v1/new-chat", new JSONObject(), "طلبت محادثة جديدة.", () -> {
            disableApprovals();
            transcript.removeAllViews();
        });
    }

    private void diagnostics() {
        if (!connected || busy || (dictation!=null&&dictation.active()) || pendingDictationId!=null) return;
        try {
            JSONObject body=new JSONObject().put("text","/diagnostics");
            submit("/v1/messages",body,"طلبت تقرير التشخيص من الكمبيوتر؛ يظهر هنا بدون استخدام Groq.",()->{
                appendText("تشخيص الاتصال","أنت");
                connectionFields.setVisibility(View.GONE);
            },false);
        } catch(Exception e) { status.setText("تعذر تجهيز طلب التشخيص."); }
    }

    private void requestTaskStatus() {
        if (!connected || !taskStatusAllowed || busy || (dictation != null && dictation.active())
                || pendingDictationId != null) return;
        if (!taskQueueAllowed) {
            submitTaskReview("/task_status", "حالة آخر مهمة");
            return;
        }
        new android.app.AlertDialog.Builder(this).setTitle("مراجعة المهام")
                .setItems(new String[]{"المهام التي تحتاج مراجعة", "حالة آخر مهمة"}, (dialog, option) -> {
                    if (option == 0 && taskQueueReadAllowed) readTaskQueue();
                    else if (option == 0) submitTaskReview("/task_queue", "المهام التي تحتاج مراجعة");
                    else submitTaskReview("/task_status", "حالة آخر مهمة");
                }).show();
    }

    private void readTaskQueue() {
        readTaskReview(null);
    }

    private void readTaskReview(String taskId) {
        readTaskReview(taskId, null);
    }

    private void readTaskReview(String taskId, String before) {
        ApiClient client = api;
        if (!connected || client == null || busy || !taskQueueReadAllowed) return;
        int requestGeneration = generation;
        busy = true;
        updateButtons();
        network.execute(() -> {
            JSONObject response;
            try {
                response = taskId == null ? client.desktopTaskQueue() : client.desktopTask(taskId, before);
            } catch (Exception e) {
                response = null;
            }
            JSONObject snapshot = response;
            main.post(() -> {
                if (!current(requestGeneration)) return;
                busy = false;
                updateButtons();
                if (!resumed) return;
                if (snapshot == null) {
                    status.setText("تعذر قراءة سجل المهمة من الكمبيوتر.");
                } else if (taskId == null) {
                    showTaskQueue(snapshot);
                } else {
                    showTaskDetails(taskId, before, snapshot);
                }
            });
        });
    }

    private void showTaskQueue(JSONObject snapshot) {
        ArrayList<String> labels = new ArrayList<>();
        ArrayList<String> ids = new ArrayList<>();
        JSONArray items = snapshot.optJSONArray("items");
        if (items != null) {
            for (int index = 0; index < Math.min(20, items.length()); index++) {
                JSONObject item = items.optJSONObject(index);
                if (item == null) continue;
                String id = item.optString("id"), label = item.optString("label");
                if (id.matches("[1-9][0-9]{0,17}") && !label.isEmpty()) {
                    ids.add(id);
                    labels.add(label);
                }
            }
        }
        android.app.AlertDialog.Builder dialog = new android.app.AlertDialog.Builder(this)
                .setTitle("المهام التي تحتاج مراجعة").setNegativeButton("إغلاق", null);
        if (labels.isEmpty()) {
            dialog.setMessage(snapshot.optString("text", "لا توجد مهام تحتاج مراجعة."));
        } else {
            dialog.setItems(labels.toArray(new String[0]), (view, index) -> readTaskReview(ids.get(index)));
        }
        dialog.show();
    }

    private void showTaskDetails(String taskId, String before, JSONObject snapshot) {
        if (!taskId.equals(snapshot.optString("id"))) {
            status.setText("رد تفاصيل المهمة غير مطابق.");
            return;
        }
        StringBuilder report = new StringBuilder("حالة المهمة: ")
                .append(taskStepLabel(snapshot.optString("state"))).append("\n\n");
        int stepCount = snapshot.optInt("step_count", -1);
        if (stepCount >= 0) {
            report.append("ردود الأدوات: ").append(snapshot.optInt("returned_count")).append('/').append(stepCount).append('\n');
        }
        int uncertainStep = snapshot.optInt("uncertain_step", 0);
        if (uncertainStep > 0) {
            report.append("تحقّق أولًا من أثر الخطوة ").append(uncertainStep).append(".\n");
        }
        String source = snapshot.optString("source_run_id", "");
        if (source.matches("[1-9][0-9]{0,17}")) {
            report.append("متابعة للمهمة #").append(source).append("\n");
        }
        if (before != null) report.append("خطوات قبل الخطوة ").append(before).append("\n");
        else if (stepCount > 8) report.append("آخر 8 خطوات مسجّلة\n");
        int headerLength = report.length();
        JSONArray steps = snapshot.optJSONArray("steps");
        if (steps != null) {
            for (int index = 0; index < Math.min(8, steps.length()); index++) {
                JSONObject step = steps.optJSONObject(index);
                if (step == null) continue;
                report.append(step.optInt("step")).append(". ").append(step.optString("tool"))
                        .append(" — ").append(taskStepLabel(step.optString("state"))).append('\n');
            }
        }
        if (report.length() == headerLength) report.append("لا توجد خطوات مسجّلة.\n");
        String continuation = snapshot.optString("continuation_id", "");
        android.app.AlertDialog.Builder dialog = new android.app.AlertDialog.Builder(this)
                .setTitle("المهمة #" + taskId).setMessage(report.toString().trim())
                .setNegativeButton("إغلاق", null);
        String older = snapshot.optString("before", "");
        if (older.matches("[1-9][0-9]{0,17}") && (before == null || Long.parseLong(older) < Long.parseLong(before))) {
            dialog.setNeutralButton("خطوات أقدم", (view, option) -> readTaskReview(taskId, older));
        } else if (before != null) {
            dialog.setNeutralButton("آخر الخطوات", (view, option) -> readTaskReview(taskId));
        } else {
            dialog.setNeutralButton("قائمة المهام", (view, option) -> readTaskQueue());
        }
        if (continuation.matches("[1-9][0-9]{0,17}")) {
            dialog.setPositiveButton("المتابعة #" + continuation, (view, option) -> readTaskReview(continuation));
        } else {
            String resumeCommand = taskResumeCommand(snapshot.optString("resume_kind"));
            if (resumeCommand != null) {
                dialog.setPositiveButton("اطلب معاينة الاستئناف", (view, option) ->
                        submitTaskReview(resumeCommand + " " + taskId, "معاينة استئناف المهمة #" + taskId));
            }
        }
        dialog.show();
    }

    private static String taskResumeCommand(String kind) {
        switch (kind) {
            case "inventory": return "/resume_inventory";
            case "read_graph": return "/resume_graph";
            case "file_action_graph": return "/resume_file_plan";
            case "mixed_workflow": return "/resume_mixed";
            default: return null;
        }
    }

    private static String taskStepLabel(String state) {
        switch (state) {
            case "running": return "النتيجة النهائية غير مسجّلة";
            case "done": return "انتهت الخطوات";
            case "stopped": return "توقفت";
            case "unverified": return "النتيجة تحتاج إلى تحقق";
            case "failed":
            case "rejected": return "تعذّرت";
            case "planned": return "مخططة";
            case "pending":
            case "unknown": return "النتيجة غير مؤكدة";
            case "returned": return "وصل رد الأداة";
            case "skipped": return "لم تبدأ";
            default: return "الحالة غير معروفة";
        }
    }

    private void submitTaskReview(String command, String label) {
        if (!connected || !taskStatusAllowed || busy || (dictation != null && dictation.active())
                || pendingDictationId != null) return;
        try {
            JSONObject body = new JSONObject().put("text", command);
            submit("/v1/messages", body, "طلبت مراجعة سجل المهام. تظهر النتيجة في المحادثة.", () -> {
                showPage(0);
                appendText(label, "أنت");
            }, false);
        } catch (org.json.JSONException e) {
            status.setText("تعذر تجهيز طلب مراجعة المهام.");
        }
    }

    private void submit(String path, JSONObject body, String success, Runnable accepted) {
        submit(path,body,success,accepted,true);
    }

    private void submit(String path, JSONObject body, String success, Runnable accepted, boolean invalidateApproval) {
        ApiClient client = api;
        if (client == null || busy) return;
        int requestGeneration = generation;
        if(invalidateApproval)disableApprovals();
        busy = true;
        status.setText("جاري إرسال الطلب…");
        updateButtons();
        network.execute(() -> {
            try {
                client.post(path, body);
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    busy = false;
                    if (accepted != null) accepted.run();
                    status.setText(success);
                    updateButtons();
                    schedulePoll(0);
                });
            } catch (ApiClient.ApiException e) {
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    busy = false;
                    if (callMode && ("/v1/messages".equals(path) || "/v1/approvals".equals(path)) && waitingForReply) {
                        waitingForReply = false;
                        main.removeCallbacks(voiceReplyTimeout);
                        main.postDelayed(this::startCallListening, 600);
                    }
                    status.setText(e.getMessage());
                    if ("/v1/messages".equals(path) && invalidateApproval) {
                        appendText(e.getMessage(), "حالة الإرسال");
                    }
                    updateButtons();
                    schedulePoll();
                });
            }
        });
    }

    private void chooseZip() {
        if (!connected || busy || zipPickerGeneration != null) return;
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        intent.setType("*/*");
        intent.addCategory(Intent.CATEGORY_OPENABLE);
        intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"application/zip", "application/x-zip-compressed", "application/octet-stream"});
        zipPickerGeneration = generation;
        try {
            startActivityForResult(intent, PICK_ZIP);
        } catch (android.content.ActivityNotFoundException | SecurityException unavailable) {
            zipPickerGeneration = null;
            status.setText("تعذر فتح منتقي الملفات.");
        }
    }

    private void chooseAttachment() {
        if (!connected || busy) return;
        new android.app.AlertDialog.Builder(this).setTitle("إرسال ملف للكمبيوتر")
            .setItems(new String[]{"إرسال ملف للمجلد المشترك لتنفيذ مهمة", "مراجعة ZIP لرفعه إلى GitHub"}, (dialog, which) -> {
                if (which == 0) {
                    if (!filesAllowed) { status.setText("فعّل صلاحية الملفات في إعدادات الكمبيوتر أولاً."); return; }
                    startActivity(new Intent(this, FilesActivity.class));
                } else chooseZip();
            }).setNegativeButton("إلغاء", null).show();
    }

    private void showDesktopCommandDraft(String draft) {
        if (draft == null || draft.trim().isEmpty() || draft.length() > 3000) return;
        String command = draft.startsWith("/computer ") ? draft : "/computer " + draft;
        showPage(0);
        Runnable replaceDraft = () -> {
            composer.setText(command);
            composer.setSelection(composer.length());
            composer.requestFocus();
            status.setText("راجع الأمر، ثم اضغط إرسال لتظهر الموافقة على تنفيذه.");
        };
        if (composer.length() == 0 || composer.getText().toString().equals(command)) {
            replaceDraft.run();
        } else {
            new android.app.AlertDialog.Builder(this)
                .setTitle("عندك مسودة في المحادثة")
                .setMessage(command)
                .setPositiveButton("استخدم الأمر الجديد", (dialog, which) -> replaceDraft.run())
                .setNegativeButton("احتفظ بالمسودة الحالية", null)
                .show();
        }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REVIEW_DESKTOP_COMMAND) {
            if (resultCode == RESULT_OK && data != null) {
                showDesktopCommandDraft(data.getStringExtra(DesktopActivity.COMMAND_DRAFT));
            }
            return;
        }
        IntentResult scanned=IntentIntegrator.parseActivityResult(requestCode,resultCode,data);
        if(scanned!=null){
            if(scanned.getContents()!=null)importPairing(scanned.getContents());
            else if(data!=null&&data.getBooleanExtra("MISSING_CAMERA_PERMISSION",false))status.setText("لم يُسمح بالكاميرا. فعّل إذن الكاميرا لهذا التطبيق ثم اضغط مسح QR مجدداً.");
            else status.setText(connected?"متصل • أُلغي مسح QR وبقي الاتصال الحالي.":"أُلغي مسح QR. يمكنك المحاولة مجدداً من زر المسح.");
            return;
        }
        if (requestCode != PICK_ZIP) return;
        Integer openedAt = zipPickerGeneration;
        zipPickerGeneration = null;
        if (resultCode != RESULT_OK || data == null || data.getData() == null) return;
        if (openedAt == null || !current(openedAt) || !connected || busy) {
            status.setText("لم يُرسل الملف. تحقق من الاتصال وأعد اختيار الملف.");
            return;
        }
        Uri uri = data.getData();
        String name = "";
        long size = -1;
        try (Cursor metadata = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE}, null, null, null)) {
            if (metadata != null && metadata.moveToFirst()) {
                name = metadata.getString(0);
                if (!metadata.isNull(1)) size = metadata.getLong(1);
            }
        } catch (Exception e) { status.setText("تعذر قراءة معلومات الملف."); return; }
        if (name == null || !name.toLowerCase(Locale.ROOT).endsWith(".zip") || size > ApiClient.MAX_UPLOAD_BYTES || size == 0) {
            status.setText("اختر ملف ZIP لا يتجاوز 20 MiB.");
            return;
        }
        upload(uri, size);
    }

    private void importPairing(String raw){
        try{
            if(raw.length()>2048)throw new Exception();
            JSONObject code=new JSONObject(raw);
            if(code.optInt("v")!=1)throw new Exception();
            String address,secret=code.getString("token");
            if("yaa-direct".equals(code.optString("type")))address=new HomeProfile(code).encode();
            else if("yaa-relay".equals(code.optString("type")))address="relay+"+code.getString("url");
            else throw new Exception();
            ApiClient validation=new ApiClient(address,secret);validation.close();
            cancelPendingDictation();
            serverField.setText(address);tokenField.setText(secret);allowReconnect=true;
            connect();
        }catch(Exception e){status.setText("هذا ليس رمز إقران صالحاً. امسح الرمز من برنامج الكمبيوتر الجديد.");}
    }

    static void checkZipLength(long expected, long received) throws ApiClient.ApiException {
        if (received <= 0 || received > ApiClient.MAX_UPLOAD_BYTES || (expected >= 0 && expected != received)) {
            throw new ApiClient.ApiException("تغيّر حجم الملف أو لم تكتمل قراءته. أعد اختياره.");
        }
    }

    private void upload(Uri uri, long expected) {
        ApiClient client = api;
        if (client == null) return;
        int requestGeneration = generation;
        disableApprovals();
        busy = true;
        status.setText("جاري إرسال ZIP للكمبيوتر؛ لن تُرفع تعديلاته إلى GitHub قبل المعاينة والموافقة.");
        updateButtons();
        network.execute(() -> {
            File temporary = null;
            try {
                temporary = File.createTempFile("upload-", ".zip", getCacheDir());
                long received = 0;
                try (InputStream input = getContentResolver().openInputStream(uri);
                     FileOutputStream output = new FileOutputStream(temporary)) {
                    if (input == null) throw new ApiClient.ApiException("تعذر فتح الملف المحدد.");
                    byte[] buffer = new byte[65536];
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        received += count;
                        if (received > ApiClient.MAX_UPLOAD_BYTES) throw new ApiClient.ApiException("الملف يتجاوز 20 MiB.");
                        output.write(buffer, 0, count);
                    }
                }
                checkZipLength(expected, received);
                client.progress((done,total)->main.post(()->{if(current(requestGeneration))status.setText("إرسال ZIP • "+AppUi.size(done)+" / "+AppUi.size(total));}));
                client.upload(temporary);
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    busy = false;
                    status.setText("وصل الملف للكمبيوتر. انتظر المعاينة قبل الموافقة على رفع التعديلات.");
                    updateButtons();
                    schedulePoll();
                });
            } catch (Exception e) {
                String error = e instanceof ApiClient.ApiException ? e.getMessage() : "تعذر قراءة أو إرسال ZIP. افحص المحادثة قبل إعادة المحاولة.";
                main.post(() -> {
                    if (!current(requestGeneration)) return;
                    busy = false;
                    status.setText(error);
                    updateButtons();
                    schedulePoll();
                });
            } finally { if (temporary != null) temporary.delete(); }
        });
    }

    // Prefer a locally installed high-quality Arabic voice. This does not install
    // a new voice engine or guarantee a Jordanian accent.
    // Uses the phone's installed neural TTS engine (e.g. HayaiTTS) when
    // selected in Android's system settings. No API key or cloud TTS required.
    private void initializeVoiceEngine(){
        if(ttsInitializing)return;
        ttsInitializing=true;
        activeVoiceReply = null;
        if(voice!=null){voice.stop();voice.shutdown();voice=null;}
        voice=new TextToSpeech(this, result->main.post(()->{
            ttsInitializing=false;
            if(destroyed)return;
            if(result!=TextToSpeech.SUCCESS){
                status.setText("تعذر تشغيل محرك الصوت. تحقق من إعدادات تحويل النص إلى كلام.");
                if(callMode){endCall();}
                voiceRequested=false;
                voicePickerPending=false;
                return;
            }
            String defaultEngine=voice.getDefaultEngine();
            activeTtsEngine=defaultEngine==null?"":defaultEngine;
            configureArabicVoice();
            voice.setOnUtteranceProgressListener(new UtteranceProgressListener(){
                @Override public void onStart(String id) {}
                @Override public void onDone(String id) { main.post(() -> finishVoiceReply(id)); }
                @Override public void onError(String id) { main.post(() -> finishVoiceReply(id)); }
                @Override public void onStop(String id, boolean interrupted) {
                    main.post(() -> finishVoiceReply(id));
                }
            });
            if(callMode) say("أهلاً، أنا جاهزة. احكي لي شو بدك أعمل على الكمبيوتر.");
            else if(voicePickerPending){voicePickerPending=false;showArabicVoices();}
        }));
    }

    private void openVoiceSettings(){
        if(callMode){endCall();}
        try {
            startActivity(new Intent("com.android.settings.TTS_SETTINGS"));
        }catch(Exception e){
            status.setText("افتح إعدادات الهاتف ← تحويل النص إلى كلام، واختر محرك الصوت العصبي.");
        }
    }

    private void chooseArabicVoice(){
        if(callMode){endCall();}
        if(safeMode){status.setText("الصوت غير متاح في الوضع الآمن. افتح إعدادات الصوت في الهاتف.");return;}
        if(voice==null || ttsInitializing){
            voicePickerPending=true;
            ensureVoice();
            if(voice==null && !ttsInitializing){voicePickerPending=false;status.setText("تعذر فتح محرك الصوت.");}
            else status.setText("جاري تجهيز أصوات الهاتف…");
            return;
        }
        showArabicVoices();
    }

    private void showArabicVoices(){
        if(voice==null || destroyed)return;
        List<Voice> choices=new ArrayList<>();
        try{
            Set<Voice> available=voice.getVoices();
            if(available!=null)for(Voice item:available){
                if(item.getLocale()!=null && "ar".equals(item.getLocale().getLanguage()))choices.add(item);
            }
        }catch(Exception ignored){}
        if(choices.isEmpty()){
            status.setText("لا توجد أصوات عربية متاحة في المحرك الحالي. افتح إعدادات صوت الهاتف ونزّل صوتاً عربياً.");return;
        }
        choices.sort((a,b)->a.getName().compareTo(b.getName()));
        String[] labels=new String[choices.size()];
        for(int i=0;i<choices.size();i++){
            Voice item=choices.get(i);
            labels[i]=item.getName()+" • "+item.getLocale().toLanguageTag()+
                (item.isNetworkConnectionRequired()?" • يحتاج إنترنت":" • محلي");
        }
        new android.app.AlertDialog.Builder(this).setTitle("اختر صوتاً لتجربته")
            .setItems(labels,(dialog,index)->{
                Voice selected=choices.get(index);
                if(voice==null || voice.setVoice(selected)!=TextToSpeech.SUCCESS){status.setText("تعذر اختيار هذا الصوت. جرّب صوتاً آخر.");return;}
                getSharedPreferences("voice_choice",MODE_PRIVATE).edit().putString(activeTtsEngine,selected.getName()).apply();
                int result=voice.speak("أهلاً، أنا مساعدتك. كيف بقدر أساعدك اليوم؟",TextToSpeech.QUEUE_FLUSH,null,"voice-sample");
                status.setText(result==TextToSpeech.ERROR?"تم اختيار الصوت لكن تعذر تشغيل العينة.":"تم اختيار الصوت وتشغيل عينة. يمكنك تغيير الاختيار في أي وقت.");
            }).setNegativeButton("إلغاء",null).show();
    }

    private void configureArabicVoice(){
        if(voice==null)return;
        Locale preferred=new Locale("ar","JO");
        int available=voice.setLanguage(preferred);
        if(available==TextToSpeech.LANG_MISSING_DATA || available==TextToSpeech.LANG_NOT_SUPPORTED)
            voice.setLanguage(new Locale("ar"));
        Voice best=null;
        int bestScore=Integer.MIN_VALUE;
        try {
            java.util.Set<Voice> voices=voice.getVoices();
            String chosen=getSharedPreferences("voice_choice",MODE_PRIVATE).getString(activeTtsEngine,"");
            if(voices!=null)for(Voice candidate:voices){
                Locale locale=candidate.getLocale();
                if(locale==null || !"ar".equals(locale.getLanguage()))continue;
                if(candidate.getName().equals(chosen)){best=candidate;break;}
                int score=0;
                if("JO".equalsIgnoreCase(locale.getCountry()))score+=100;
                else if("SA".equalsIgnoreCase(locale.getCountry()))score+=20;
                if(!candidate.isNetworkConnectionRequired())score+=10;
                score+=candidate.getQuality()/10; // higher quality values are better
                if(score>bestScore){best=candidate;bestScore=score;}
            }
            if(best!=null)voice.setVoice(best);
        } catch(Exception ignored) { /* Retain engine default if voice discovery fails. */ }
        voice.setSpeechRate(0.96f);
        voice.setPitch(1.0f);
    }

    private boolean canStartCall(){
        return connected&&dictationAllowed&&!busy&&pendingDictationId==null
                &&microphoneRequest==null&&!dictation.active();
    }

    private void toggleCall(){
        if(callMode){endCall();status.setText("انتهت المكالمة. يمكنك متابعة الكتابة.");return;}
        if(!canStartCall())return;
        ensureVoice();
        callMode=true;waitingForReply=false;updateButtons();
        if(safeMode || (!ttsInitializing && voice==null)){
            endCall();status.setText("تعذر تشغيل الصوت. راجع إعدادات محرك تحويل النص إلى كلام.");return;
        }
        if(!ttsInitializing)say("أهلاً، أنا جاهزة. احكي لي شو بدك أعمل على الكمبيوتر.");
    }
    private void say(String message){
        if(!callMode||voice==null)return;
        if(dictation!=null&&dictation.active())dictation.cancel();
        main.removeCallbacks(silenceDetector);
        speaking=true;
        String clean=message.replaceAll("https?://\\S+","رابط");
        if(clean.length()>1200)clean=clean.substring(0,1200);
        if(bundledVoice!=null && bundledVoice.ready()){
            activeVoiceReply = null;
            bundledVoice.speak(clean);
            return;
        }
        String id = "reply-" + System.nanoTime();
        activeVoiceReply = id;
        if (voice.speak(clean, TextToSpeech.QUEUE_FLUSH, null, id) == TextToSpeech.ERROR) {
            finishVoiceReply(id);
        }
    }

    private void finishVoiceReply(String id) {
        if (!callMode || activeVoiceReply == null || !activeVoiceReply.equals(id)) return;
        activeVoiceReply = null;
        speaking = false;
        if (!waitingForReply) startCallListening();
    }
    private void startCallListening(){
        if (!callMode || !resumed || !connected || !dictationAllowed || catchingUpEvents || hasUsableApproval()
                || busy || speaking || waitingForReply || pendingDictationId != null || dictation.active()) return;
        if(checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=android.content.pm.PackageManager.PERMISSION_GRANTED){
            requestMicrophone(RecordingRequest.CALL);return;
        }
        dictation.start();listeningSinceMs=android.os.SystemClock.elapsedRealtime();lastSpeechMs=0;
        main.removeCallbacks(silenceDetector);main.postDelayed(silenceDetector,200);
    }
    private void endCall(){
        if(callMode)cancelPendingDictation();
        if(microphoneRequest==RecordingRequest.CALL)microphoneRequest=null;
        callMode=false;waitingForReply=false;speaking=false;
        activeVoiceReply = null;
        main.removeCallbacks(voiceReplyTimeout);
        main.removeCallbacks(silenceDetector);
        if(bundledVoice!=null)bundledVoice.stop();
        if(voice!=null)voice.stop();
        if(dictation!=null&&dictation.active())dictation.cancel();
        if(callButton!=null)updateButtons();
    }
    private void toggleDictation(){
        if(dictation.active()){dictation.finish();return;}
        if(!connected||!dictationAllowed||busy||pendingDictationId!=null)return;
        if(checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=android.content.pm.PackageManager.PERMISSION_GRANTED){
            requestMicrophone(RecordingRequest.DRAFT);return;
        }
        dictation.start();
    }

    private void requestMicrophone(RecordingRequest request){
        if(microphonePermissionInFlight||microphoneRequest!=null)return;
        microphoneRequest=request;
        microphonePermissionInFlight=true;
        microphonePermissionGranted=false;
        try{
            requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO},RECORD_PERMISSION);
        }catch(RuntimeException e){
            microphonePermissionInFlight=false;
            microphoneRequest=null;
            status.setText("تعذر طلب إذن الميكروفون.");
        }
        updateButtons();
    }

    private void startAfterMicrophonePermission(){
        if(microphoneRequest==null||!microphonePermissionGranted||!resumed)return;
        RecordingRequest request=microphoneRequest;
        microphoneRequest=null;
        if(!connected||!dictationAllowed||busy||pendingDictationId!=null)return;
        if(request==RecordingRequest.CALL){
            if(callMode)startCallListening();
        }else if(!callMode)dictation.start();
    }

    @Override public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(code!=RECORD_PERMISSION||!microphonePermissionInFlight)return;
        microphonePermissionInFlight=false;
        if(microphoneRequest==null)return;
        microphonePermissionGranted=results.length>0&&results[0]==android.content.pm.PackageManager.PERMISSION_GRANTED;
        if(microphonePermissionGranted){
            startAfterMicrophonePermission();
        }else{
            microphoneRequest=null;
            status.setText("لم يُسمح بالميكروفون. فعّل إذن التسجيل من إعدادات التطبيق؛ يمكنك الاستمرار بالكتابة.");
            updateButtons();
        }
    }

    // Handler delays pause during deep sleep. The original elapsed-time limit
    // must still apply after backgrounding, recreation, or a late callback.
    private boolean dictationStillCurrent() {
        if (pendingDictationId == null) return false;
        long remaining = dictationDeadline - android.os.SystemClock.elapsedRealtime();
        if (remaining > 0 && remaining <= DICTATION_TIMEOUT_MS) return true;
        dictationTimeout.run();
        return false;
    }

    private void scheduleDictationTimeout() {
        main.removeCallbacks(dictationTimeout);
        if (dictationStillCurrent()) {
            main.postDelayed(dictationTimeout, dictationDeadline - android.os.SystemClock.elapsedRealtime());
        }
    }

    private void cancelPendingDictation(){
        if(pendingDictationId!=null&&pendingDictationId.equals(uploadingDictationId)){
            uploadingDictationId=null;
            busy=false;
        }
        pendingDictationId=null;
        dictationDeadline=0L;
        if(dictationUpload!=null){
            dictationUpload.delete();
            dictationUpload=null;
        }
        main.removeCallbacks(dictationTimeout);
    }

    private void uploadDictation(File audio){
        ApiClient client=api;
        if(client==null||!connected||destroyed){audio.delete();return;}
        String id=java.util.UUID.randomUUID().toString();
        final long deadline = android.os.SystemClock.elapsedRealtime() + DICTATION_TIMEOUT_MS;
        dictationDeadline = deadline;
        pendingDictationId=id;
        uploadingDictationId=id;
        dictationUpload=audio;
        int requestGeneration=generation;
        busy=true;
        status.setText("أرسل الصوت للكمبيوتر لتفريغه…");
        updateButtons();
        scheduleDictationTimeout();
        network.execute(()->{
            try{
                if(!id.equals(pendingDictationId) || android.os.SystemClock.elapsedRealtime() >= deadline)return;
                client.dictation(audio,id);
                main.post(()->{
                    if(!current(requestGeneration)||!id.equals(pendingDictationId))return;
                    if (!dictationStillCurrent()) return;
                    uploadingDictationId=null;
                    dictationUpload=null;
                    busy=false;
                    status.setText(callMode?"أحلل كلامك عبر Groq…":"وصل التسجيل. أنتظر النص من Groq؛ لن يُرسل كطلب تلقائياً.");
                    updateButtons();
                    schedulePoll(0);
                });
            }catch(Exception e){
                main.post(()->{
                    if(!current(requestGeneration)||!id.equals(pendingDictationId))return;
                    cancelPendingDictation();
                    status.setText(e instanceof ApiClient.ApiException?e.getMessage():"تعذر إرسال التسجيل؛ لم يُرسل أمر للمساعد.");
                    updateButtons();
                    if(callMode)main.postDelayed(this::startCallListening,600);
                });
            }finally{audio.delete();}
        });
    }

    private void applyDictation(JSONObject event){
        if(!dictationStillCurrent() || !pendingDictationId.equals(event.optString("dictation_id")))return;
        cancelPendingDictation();
        String text=event.optString("dictation_text","").trim();
        if(!text.isEmpty()){
            if (callMode && resumed && connected && dictationAllowed && api != null && !busy
                    && !catchingUpEvents && !hasUsableApproval()) {
                appendText(text,"أنت");waitingForReply=true;
                main.removeCallbacks(voiceReplyTimeout);main.postDelayed(voiceReplyTimeout,180000);
                try{submit("/v1/messages",new JSONObject().put("text",text),"تم إرسال كلامك إلى Groq؛ أنتظر الرد.",null);}catch(Exception e){waitingForReply=false;main.removeCallbacks(voiceReplyTimeout);status.setText("تعذر إرسال الأمر الصوتي.");}
            }else{
                if (callMode) endCall();
                String before=composer.getText().toString();composer.append((before.isEmpty()||Character.isWhitespace(before.charAt(before.length()-1))?"":" ")+text);
                composer.setSelection(composer.length());status.setText("راجع النص وعدّله ثم اضغط إرسال. لم يُنفّذ أي أمر صوتي تلقائياً.");
            }
        }else {status.setText(event.optString("dictation_error","لم يصل كلام واضح. أعد التسجيل."));if(callMode)main.postDelayed(this::startCallListening,600);}
        updateButtons();
    }

    @Override protected void onResume() {
        super.onResume();
        if(voiceRequested && voice!=null && !ttsInitializing){
            String engine=android.provider.Settings.Secure.getString(
                getContentResolver(),"tts_default_synth");
            if(engine!=null && !engine.equals(activeTtsEngine))initializeVoiceEngine();
        }

        resumed = true;
        scheduleDictationTimeout();
        startAfterMicrophonePermission();
        if(allowReconnect&&api==null&&!busy){
            crashDiagnostics.stage("auto_connect_scheduled");
            scheduleReconnect();
        }
        else schedulePoll();
    }

    @Override protected void onPause() {
        voicePickerPending=false;
        main.removeCallbacks(dictationTimeout);
        if(callMode){endCall();}
        if(dictation!=null&&dictation.active()){dictation.cancel();status.setText("أُلغي التسجيل لأن التطبيق انتقل للخلفية؛ لم يُرسل الصوت.");}
        resumed = false;
        main.removeCallbacks(reconnect);
        main.removeCallbacks(poll);
        if (crashDiagnostics != null) crashDiagnostics.suspended();
        super.onPause();
    }

    @Override protected void onDestroy() {
        destroyed = true;
        if(dictationUpload!=null)dictationUpload.delete();
        if(dictation!=null)dictation.cancel();
        if(bundledVoice!=null)bundledVoice.close();
        if(voice!=null){voice.stop();voice.shutdown();}
        ++generation;
        main.removeCallbacksAndMessages(null);
        if (api != null) api.close();
        network.shutdownNow();
        stopNetwork.shutdownNow();
        super.onDestroy();
    }
}
