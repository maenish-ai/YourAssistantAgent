package ai.maenish.yourassistant;

import android.app.Activity;
import android.app.AlertDialog;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.speech.tts.Voice;
import android.view.View;
import android.view.ViewGroup;
import android.widget.TextView;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.Shadows;
import org.robolectric.shadows.ShadowAlertDialog;
import org.robolectric.shadows.ShadowTextToSpeech;
import org.robolectric.util.ReflectionHelpers;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;
import static org.junit.Assert.*;

/** Starts the actual activities with packaged resources, without opening sockets. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk=28)
public class AppScreensTest {
    private View text(View view,String label){
        if(view instanceof TextView && label.contentEquals(((TextView)view).getText()))return view;
        if(view instanceof ViewGroup){ViewGroup group=(ViewGroup)view;for(int i=0;i<group.getChildCount();i++){View found=text(group.getChildAt(i),label);if(found!=null)return found;}}
        return null;
    }
    private View text(Activity activity,String label){return text(activity.findViewById(android.R.id.content),label);}
    @Test public void zipPickerResultCannotFollowAChangedConnectionOrBeReplayed() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            ReflectionHelpers.setField(activity, "connected", true);
            ReflectionHelpers.callInstanceMethod(activity, "chooseZip");
            Integer opened = ReflectionHelpers.getField(activity, "zipPickerGeneration");
            assertNotNull(opened);
            int request = Shadows.shadowOf(activity).getNextStartedActivityForResult().requestCode;
            android.content.Intent result = new android.content.Intent()
                    .setData(android.net.Uri.parse("content://example.test/sample.zip"));
            TextView status = ReflectionHelpers.getField(activity, "status");
            // Simulate a reconnect while the system picker was in front.
            ReflectionHelpers.setField(activity, "generation", opened + 1);
            activity.onActivityResult(request, Activity.RESULT_OK, result);
            assertNull(ReflectionHelpers.getField(activity, "zipPickerGeneration"));
            assertTrue(status.getText().toString().contains("أعد اختيار الملف"));
            ReflectionHelpers.setField(activity, "generation", (int) opened);
            status.setText("");
            activity.onActivityResult(request, Activity.RESULT_OK, result);
            assertTrue(status.getText().toString().contains("أعد اختيار الملف"));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "busy"));
            ReflectionHelpers.callInstanceMethod(activity, "chooseZip");
            activity.onActivityResult(request, Activity.RESULT_CANCELED, null);
            assertNull(ReflectionHelpers.getField(activity, "zipPickerGeneration"));
        }
    }

    @Test public void zipTransferRejectsPartialChangedOrEmptyInputBeforeSending() throws Exception {
        MainActivity.checkZipLength(-1, 42);
        MainActivity.checkZipLength(ApiClient.MAX_UPLOAD_BYTES, ApiClient.MAX_UPLOAD_BYTES);
        assertThrows(ApiClient.ApiException.class, () -> MainActivity.checkZipLength(42, 41));
        assertThrows(ApiClient.ApiException.class, () -> MainActivity.checkZipLength(42, 43));
        assertThrows(ApiClient.ApiException.class, () -> MainActivity.checkZipLength(-1, 0));
        assertThrows(ApiClient.ApiException.class,
                () -> MainActivity.checkZipLength(-1, ApiClient.MAX_UPLOAD_BYTES + 1));
    }

    @Test public void firstLaunchShowsQrAndKeepsUnpairedComputerControlsDisabled(){
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();View scan=text(activity,"مسح QR وإقران الكمبيوتر");
            assertNotNull(scan);assertEquals(View.VISIBLE,scan.getVisibility());assertTrue(scan.isEnabled());
            assertFalse(text(activity,"سطح المكتب").isEnabled());assertFalse(text(activity,"الملفات").isEnabled());
            assertFalse(text(activity,"إرسال").isEnabled());
            assertTrue(text(activity,"الإعدادات").performClick());
            View fields = ReflectionHelpers.getField(activity, "connectionFields");
            assertEquals(View.GONE, fields.getVisibility());
            assertTrue(text(activity,"إعدادات الربط").performClick());
            assertNotNull(text(activity,"تشخيص الاتصال"));assertFalse(text(activity,"تشخيص الاتصال").isEnabled());
            assertNotEquals(0,activity.getApplicationInfo().icon);
            assertTrue(text(activity,"المحادثة").performClick());
            assertTrue(text(activity,"إرسال").isShown());
            assertTrue(text(activity,"الكمبيوتر").performClick());
            assertTrue(text(activity,"سطح المكتب").isShown());
            assertFalse(text(activity,"إرسال").isShown());
        }
    }
    @Test public void wifiSettingsShortcutStartsOnlyTheLocalSystemAction() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            assertTrue(text(activity, "الإعدادات").performClick());
            View shortcut = text(activity, "إعدادات Wi-Fi في الهاتف");
            assertNotNull(shortcut);
            assertTrue(shortcut.isShown());
            assertNull(Shadows.shadowOf(activity).getNextStartedActivity());
            assertTrue(shortcut.performClick());
            android.content.Intent launched = Shadows.shadowOf(activity).getNextStartedActivity();
            assertNotNull(launched);
            assertEquals(android.provider.Settings.ACTION_WIFI_SETTINGS, launched.getAction());
            assertNull(launched.getData());
            assertNull(launched.getExtras());
        }
    }

    @Test public void localSettingsShortcutsRequireAUserClickAndNoPairing() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            assertTrue(text(activity,"الإعدادات").performClick());
            assertNull(Shadows.shadowOf(activity).getNextStartedActivity());
            String[] labels={"إعدادات Bluetooth","إعدادات البطارية"};
            String[] actions={android.provider.Settings.ACTION_BLUETOOTH_SETTINGS,android.provider.Settings.ACTION_BATTERY_SAVER_SETTINGS};
            for(int i=0;i<labels.length;i++){
                View shortcut=text(activity,labels[i]);
                assertNotNull(shortcut);
                assertTrue(shortcut.performClick());
                android.content.Intent launched=Shadows.shadowOf(activity).getNextStartedActivity();
                assertNotNull(launched);
                assertEquals(actions[i],launched.getAction());
                assertNull(launched.getData());
                assertNull(launched.getExtras());
            }
            assertFalse(text(activity,"إرسال").isEnabled());
        }
    }

    @Test public void refreshedCapabilitiesReplacePreviousConnectionPermissions() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            ReflectionHelpers.setField(activity, "connected", true);
            var apply = MainActivity.class.getDeclaredMethod("applyCapabilities", String.class, JSONObject.class);
            var refresh = MainActivity.class.getDeclaredMethod("updateButtons");
            apply.setAccessible(true);
            refresh.setAccessible(true);
            String origin = "relay+https://relay.example";
            JSONObject enabled = new JSONObject().put("desktop", true).put("files", true)
                    .put("computer_ai", true).put("task_status", true).put("dictation", true)
                    .put("live_audio_preview", true);
            apply.invoke(activity, origin, enabled);
            refresh.invoke(activity);
            assertTrue(text(activity, "سطح المكتب").isEnabled());
            assertTrue(text(activity, "الملفات").isEnabled());
            assertTrue(text(activity, "حالة آخر مهمة").isEnabled());
            assertTrue((Boolean) ReflectionHelpers.getField(activity, "liveAudioAllowed"));

            ReflectionHelpers.setField(activity, "callMode", true);
            apply.invoke(activity, origin, new JSONObject());
            refresh.invoke(activity);
            assertFalse(text(activity, "سطح المكتب").isEnabled());
            assertFalse(text(activity, "الملفات").isEnabled());
            assertFalse(text(activity, "حالة آخر مهمة").isEnabled());
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "desktopTextAllowed"));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "windowControlAllowed"));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "liveAudioAllowed"));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "callMode"));
        }
    }

    @Test public void desktopLaunchesAndKeyboardCanBeExpandedWithoutAConnection(){
        try(ActivityController<DesktopActivity> controller=Robolectric.buildActivity(DesktopActivity.class).setup()){
            DesktopActivity activity=controller.get();assertNotNull(text(activity,"سطح المكتب"));
            assertTrue(text(activity,"اكتب على الكمبيوتر").performClick());
            assertTrue(text(activity,"إدخال النص").isShown());
            assertTrue(text(activity,"إرسال Enter").isShown());
            assertNull(text(activity,"بث الميكروفون إلى Windows • 10 ثوانٍ"));
        }
    }
    @Test public void draftReviewShowsExactTextAndExpiresOnPauseWithoutQueueing() {
        try (ActivityController<DesktopActivity> controller =
                     Robolectric.buildActivity(DesktopActivity.class).setup()) {
            DesktopActivity activity = controller.get();
            android.graphics.Bitmap image = android.graphics.Bitmap.createBitmap(
                    40, 30, android.graphics.Bitmap.Config.ARGB_8888);
            String draft = "مسودة عربية 123";
            ReflectionHelpers.callInstanceMethod(activity, "showChatDraftReview",
                    ReflectionHelpers.ClassParameter.from(String.class, draft),
                    ReflectionHelpers.ClassParameter.from(String.class, "test-frame"),
                    ReflectionHelpers.ClassParameter.from(android.graphics.Bitmap.class, image),
                    ReflectionHelpers.ClassParameter.from(int.class, 0));
            AlertDialog dialog = ShadowAlertDialog.getLatestAlertDialog();
            assertTrue(dialog.isShowing());
            assertNotNull(text(dialog.getWindow().getDecorView(), draft));
            assertNull(ReflectionHelpers.getField(activity, "sentTextId"));
            controller.pause();
            Shadows.shadowOf(Looper.getMainLooper()).idle();
            assertFalse(dialog.isShowing());
            assertNull(ReflectionHelpers.getField(activity, "sentTextId"));
        }
    }

    @Test public void advertisedLiveMicrophoneControlStartsIdle() {
        android.content.Intent options = new android.content.Intent().putExtra(DesktopActivity.LIVE_AUDIO_ALLOWED, true);
        try (ActivityController<DesktopActivity> controller =
                Robolectric.buildActivity(DesktopActivity.class, options).setup()) {
            DesktopActivity activity = controller.get();
            assertNotNull(text(activity, "بث الميكروفون إلى Windows • 10 ثوانٍ"));
            assertNull(org.robolectric.util.ReflectionHelpers.getField(activity, "liveAudioConnection"));
        }
    }

    @Test public void stoppingRelayPreviewWaitsForTargetedCleanup() throws Exception {
        android.content.Intent options = new android.content.Intent()
                .putExtra(DesktopActivity.LIVE_AUDIO_ALLOWED, true)
                .putExtra(DesktopActivity.RELAY_AUDIO_PREVIEW, true);
        try (ActivityController<DesktopActivity> controller =
                Robolectric.buildActivity(DesktopActivity.class, options).setup()) {
            DesktopActivity activity = controller.get();
            ApiClient client = new ApiClient("relay+https://example.test",
                    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA");
            try {
                ReflectionHelpers.setField(activity, "liveAudioConnection", client);
                ReflectionHelpers.setField(activity, "liveAudioWorkerPending", true);
                View audio = text(activity, "معاينة صوت على Windows • مقطع 10 ثوانٍ");
                assertTrue(audio.performClick());
                assertNull(ReflectionHelpers.getField(activity, "liveAudioConnection"));
                assertFalse((Boolean) ReflectionHelpers.getField(client, "closed"));
                assertFalse(audio.isEnabled());
            } finally {
                client.close();
            }
        }
    }

    @Test public void advertisedRelayMicrophoneUsesClipPreviewLabel() {
        android.content.Intent options = new android.content.Intent()
                .putExtra(DesktopActivity.LIVE_AUDIO_ALLOWED, true)
                .putExtra(DesktopActivity.RELAY_AUDIO_PREVIEW, true);
        try (ActivityController<DesktopActivity> controller =
                Robolectric.buildActivity(DesktopActivity.class, options).setup()) {
            DesktopActivity activity = controller.get();
            assertNotNull(text(activity, "معاينة صوت على Windows • مقطع 10 ثوانٍ"));
            assertNull(text(activity, "بث الميكروفون إلى Windows • 10 ثوانٍ"));
            assertNull(ReflectionHelpers.getField(activity, "liveAudioConnection"));
        }
    }

    @Test public void desktopDisablesUnsupportedActionsButKeepsDraftDictation() {
        android.content.Intent options = new android.content.Intent()
                .putExtra(DesktopActivity.DESKTOP_TEXT_ALLOWED, false)
                .putExtra(DesktopActivity.WINDOW_CONTROL_ALLOWED, false)
                .putExtra(DesktopActivity.FILES_ALLOWED, false);
        try (ActivityController<DesktopActivity> controller =
                Robolectric.buildActivity(DesktopActivity.class, options).setup()) {
            DesktopActivity activity = controller.get();
            assertTrue(text(activity, "اكتب على الكمبيوتر").performClick());
            assertFalse(text(activity, "اختيار نافذة").isEnabled());
            assertFalse(text(activity, "الملفات").isEnabled());
            assertFalse(text(activity, "تأكيد الحقل").isEnabled());
            assertFalse(text(activity, "إدخال النص").isEnabled());
            assertFalse(text(activity, "ChatGPT").isEnabled());
            assertTrue(text(activity, "🎙 إملاء للمسودة").isEnabled());
            assertTrue(text(activity, "راجع أمرًا للمساعد").isEnabled());
        }
    }

    @Test public void verifiedReceiptOnlyClearsTheUneditedDesktopDraft() throws Exception {
        try (ActivityController<DesktopActivity> controller = Robolectric.buildActivity(DesktopActivity.class).setup()) {
            DesktopActivity activity = controller.get();
            android.widget.EditText draft = ReflectionHelpers.getField(activity, "computerText");
            PendingDesktopText pending = new PendingDesktopText(activity, "https://example.test", "A".repeat(43));
            ReflectionHelpers.setField(activity, "pendingText", pending);
            var update = DesktopActivity.class.getDeclaredMethod("updateTextDelivery", String.class, JSONObject.class);
            update.setAccessible(true);
            String value = "ملاحظة • repeat";
            for (boolean replace : new boolean[]{false, true}) {
                String operation = java.util.UUID.randomUUID().toString();
                draft.setText(value);
                assertTrue(pending.reserve(operation));
                ReflectionHelpers.setField(activity, "sentTextId", operation);
                ReflectionHelpers.setField(activity, "sentText", value);
                if (replace) {
                    draft.setText("");
                    draft.append(value);
                }
                update.invoke(activity, operation, new JSONObject().put("state", "verified"));
                assertNull(pending.pending());
                assertEquals(replace ? value : "", draft.getText().toString());
            }
        }
    }

    @Test public void filePickerScopeChangesWithEitherPairingComponent() throws Exception {
        String url = "https://example.test";
        String original = FilesActivity.pairingId(url, "F".repeat(43));
        assertEquals(original, FilesActivity.pairingId(url, "F".repeat(43)));
        assertNotEquals(original, FilesActivity.pairingId(url, "G".repeat(43)));
        assertNotEquals(original, FilesActivity.pairingId("https://another.test", "F".repeat(43)));
    }

    @Test public void unknownReceiptReviewIsUniqueAndCannotOutliveItsScreen() throws Exception {
        try (ActivityController<DesktopActivity> controller = Robolectric.buildActivity(DesktopActivity.class).setup()) {
            DesktopActivity activity = controller.get();
            String operation = java.util.UUID.randomUUID().toString();
            PendingDesktopText pending = new PendingDesktopText(activity, "https://example.test", "C".repeat(43));
            assertTrue(pending.reserve(operation));
            ReflectionHelpers.setField(activity, "pendingText", pending);
            ReflectionHelpers.setField(activity, "sentTextId", operation);
            var update = DesktopActivity.class.getDeclaredMethod("updateTextDelivery", String.class, JSONObject.class);
            update.setAccessible(true);
            JSONObject unknown = new JSONObject().put("state", "unknown");
            for (int i = 0; i < 8; i++) update.invoke(activity, operation, unknown);
            var first = ShadowAlertDialog.getLatestAlertDialog();
            assertTrue(first.isShowing());
            update.invoke(activity, operation, unknown);
            assertSame(first, ShadowAlertDialog.getLatestAlertDialog());
            controller.pause();
            assertFalse(first.isShowing());
            assertEquals(operation, pending.pending());
            controller.resume();
            update.invoke(activity, operation, unknown);
            var second = ShadowAlertDialog.getLatestAlertDialog();
            assertNotSame(first, second);
            assertTrue(second.isShowing());
            update.invoke(activity, operation, new JSONObject().put("state", "verified"));
            assertFalse(second.isShowing());
            assertNull(pending.pending());
        }
    }

    @Test public void unavailableTextReceiptsStayPendingUntilWindowsReportsAResult() throws Exception {
        try (ActivityController<DesktopActivity> controller = Robolectric.buildActivity(DesktopActivity.class).setup()) {
            DesktopActivity activity = controller.get();
            String operation = java.util.UUID.randomUUID().toString();
            PendingDesktopText pending = new PendingDesktopText(activity, "https://example.test", "A".repeat(43));
            assertTrue(pending.reserve(operation));
            ReflectionHelpers.setField(activity, "pendingText", pending);
            ReflectionHelpers.setField(activity, "sentTextId", operation);
            var update = DesktopActivity.class.getDeclaredMethod("updateTextDelivery", String.class, JSONObject.class);
            update.setAccessible(true);

            for (int i = 0; i < 10; i++) {
                update.invoke(activity, operation, i % 2 == 0 ? null : new JSONObject().put("state", "unrecognized"));
            }
            assertNull(ShadowAlertDialog.getLatestAlertDialog());
            assertEquals(operation, pending.pending());
            assertNotNull(text(activity, "تعذر الوصول إلى نتيجة الكتابة. سيبقى طلب التحقق محفوظًا."));

            JSONObject cancelled = new JSONObject().put("state", "cancelled");
            update.invoke(activity, java.util.UUID.randomUUID().toString(), cancelled);
            assertEquals(operation, pending.pending());
            update.invoke(activity, operation, cancelled);
            assertNull(pending.pending());
            assertNotNull(text(activity, "أُلغي الطلب قبل الكتابة. أكّد الحقل إذا أردت إرسال المسودة من جديد."));
        }
    }

    @Test public void unchangedFrameUpdatesInputIdentifierOnlyWhenBitmapExists() {
        try (ActivityController<DesktopActivity> controller = Robolectric.buildActivity(DesktopActivity.class).setup()) {
            RemoteScreenView screen = org.robolectric.util.ReflectionHelpers.getField(controller.get(), "screen");
            assertFalse(screen.reuseImage("without-image"));
            android.graphics.Bitmap screenshot = android.graphics.Bitmap.createBitmap(8, 8, android.graphics.Bitmap.Config.ARGB_8888);
            screen.image(screenshot, "first");
            assertTrue(screen.reuseImage("second"));
            assertEquals("second", screen.frameId());
            assertFalse(screenshot.isRecycled());
        }
    }

    @Test public void filesLaunchesWithTransferAndCancelControls(){
        try(ActivityController<FilesActivity> controller=Robolectric.buildActivity(FilesActivity.class).setup()){
            FilesActivity activity=controller.get();assertNotNull(text(activity,"ملفات الكمبيوتر"));
            assertNotNull(text(activity,"رفع ملف"));assertNotNull(text(activity,"إلغاء النقل والرجوع"));
        }
    }
    @Test public void arabicVoiceCanBeSelectedAndSampled(){
        Voice option=new Voice("test-arabic",new Locale("ar","JO"),400,200,false,new HashSet<>());
        ShadowTextToSpeech.addVoice(option);
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            assertTrue(text(activity,"🔊 تجربة واختيار صوت عربي").performClick());
            TextToSpeech tts=ShadowTextToSpeech.getLastTextToSpeechInstance();
            assertNotNull(tts);
            ShadowTextToSpeech shadow=Shadows.shadowOf(tts);
            shadow.getOnInitListener().onInit(TextToSpeech.SUCCESS);
            Shadows.shadowOf(Looper.getMainLooper()).idle();
            AlertDialog dialog=ShadowAlertDialog.getLatestAlertDialog();
            assertNotNull(dialog);
            int selected=-1;
            for(int i=0;i<dialog.getListView().getCount();i++){
                if(String.valueOf(dialog.getListView().getItemAtPosition(i)).contains("test-arabic")){selected=i;break;}
            }
            assertTrue(selected>=0);
            dialog.getListView().performItemClick(null,selected,selected);
            assertEquals("test-arabic",shadow.getCurrentVoice().getName());
            assertTrue(shadow.getLastSpokenText().contains("مساعدتك"));
        }
    }
    @Test public void staleSystemSpeechCallbacksCannotFinishTheCurrentReply() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            assertTrue(text(activity, "🔊 تجربة واختيار صوت عربي").performClick());
            ShadowTextToSpeech speech = Shadows.shadowOf(ShadowTextToSpeech.getLastTextToSpeechInstance());
            speech.getOnInitListener().onInit(TextToSpeech.SUCCESS);
            var main = Shadows.shadowOf(Looper.getMainLooper());
            main.idle();
            var progress = speech.getUtteranceProgressListener();

            ReflectionHelpers.setField(activity, "callMode", true);
            ReflectionHelpers.setField(activity, "speaking", true);
            ReflectionHelpers.setField(activity, "activeVoiceReply", "new-reply");
            progress.onDone("previous-reply");
            progress.onError("voice-sample");
            main.idle();
            assertTrue((Boolean) ReflectionHelpers.getField(activity, "speaking"));
            assertEquals("new-reply", ReflectionHelpers.getField(activity, "activeVoiceReply"));

            progress.onDone("new-reply");
            progress.onStart("previous-reply");
            main.idle();
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "speaking"));
            assertNull(ReflectionHelpers.getField(activity, "activeVoiceReply"));
        }
    }

    @Test public void unverifiedActionIsNotShownAsCompleted() throws Exception {
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            JSONObject event=new JSONObject().put("id",1).put("type","progress")
                .put("text","راجع الوجهة").put("progress",new JSONObject().put("state","unverified"));
            JSONObject response=new JSONObject().put("events",new JSONArray().put(event)).put("cursor",1);
            java.lang.reflect.Method apply=MainActivity.class.getDeclaredMethod("applyEvents",JSONObject.class);
            apply.setAccessible(true);apply.invoke(activity,response);
            assertNotNull(text(activity,"تقدم المهمة\n؟ لم يُتحقق من النتيجة\nراجع الوجهة"));
            assertNull(text(activity,"تقدم المهمة\n✓ اكتملت المهمة\nراجع الوجهة"));
        }
    }
    @Test public void reconnect_keeps_transcript_and_applies_only_new_events() throws Exception {
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            java.lang.reflect.Method apply=MainActivity.class.getDeclaredMethod("applyConnectedEvents",JSONObject.class,boolean.class);
            apply.setAccessible(true);
            JSONObject first=new JSONObject().put("events",new JSONArray().put(new JSONObject().put("id",1).put("type","message").put("text","الرد الأول"))).put("cursor",1);
            JSONObject second=new JSONObject().put("events",new JSONArray().put(new JSONObject().put("id",2).put("type","message").put("text","الرد الثاني"))).put("cursor",2);
            apply.invoke(activity,first,false);apply.invoke(activity,second,true);
            assertNotNull(text(activity,"المساعد\nالرد الأول"));
            assertNotNull(text(activity,"المساعد\nالرد الثاني"));
            JSONObject restarted=new JSONObject().put("reset",true).put("events",new JSONArray().put(new JSONObject().put("id",1).put("type","message").put("text","جلسة جديدة"))).put("cursor",1);
            apply.invoke(activity,restarted,true);
            assertNull(text(activity,"المساعد\nالرد الأول"));
            assertNotNull(text(activity,"المساعد\nجلسة جديدة"));
        }
    }
    @Test public void projectStatusKeepsReviewOnlyForStandaloneQueries() {
        assertTrue(MainActivity.sourceStatusQuery("/source_status demo_app"));
        assertTrue(MainActivity.sourceStatusQuery("حالة مشروع بايثون demo_app"));
        assertTrue(MainActivity.sourceStatusQuery("Python project status demo_app"));
        assertFalse(MainActivity.sourceStatusQuery("/source_zip demo_app"));
        assertFalse(MainActivity.sourceStatusQuery("/verify_source_zip demo_app"));
        assertFalse(MainActivity.sourceStatusQuery("/source_status demo_app\n/source_zip other"));
        assertFalse(MainActivity.sourceStatusQuery("/source_status_extra"));
    }

    @Test public void reconnect_retains_approval_until_server_invalidates_it() throws Exception {
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            java.lang.reflect.Method apply=MainActivity.class.getDeclaredMethod("applyConnectedEvents",JSONObject.class,boolean.class);apply.setAccessible(true);
            JSONObject approval=new JSONObject().put("id",1).put("type","approval").put("text","راجع الخطة")
                .put("token","valid-review-token").put("expires_at",System.currentTimeMillis()/1000.0+600);
            apply.invoke(activity,new JSONObject().put("events",new JSONArray().put(approval)).put("cursor",1),false);
            View button=text(activity,"موافق — نفّذ");assertNotNull(button);assertTrue(button.isEnabled());
            java.lang.reflect.Method disconnect=MainActivity.class.getDeclaredMethod("disconnect",boolean.class,boolean.class);disconnect.setAccessible(true);
            disconnect.invoke(activity,false,true);
            assertTrue(button.isEnabled());
            JSONObject cleared=new JSONObject().put("id",2).put("type","message").put("text","انتهت المراجعة").put("clear_approval",true);
            apply.invoke(activity,new JSONObject().put("events",new JSONArray().put(cleared)).put("cursor",2),true);
            assertFalse(button.isEnabled());
        }
    }
    @Test public void restartedCompanionInvalidatesEarlierApprovalWithOverlappingIds() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            var apply = MainActivity.class.getDeclaredMethod("applyConnectedEvents", JSONObject.class, boolean.class);
            apply.setAccessible(true);
            var approval = new JSONObject().put("id", 1).put("type", "approval").put("text", "الطلب القديم")
                    .put("token", "old-review-token").put("expires_at", System.currentTimeMillis() / 1000.0 + 600);
            apply.invoke(activity, new JSONObject().put("epoch", "a".repeat(32)).put("cursor", 1)
                    .put("events", new JSONArray().put(approval)), false);
            View oldButton = text(activity, "موافق — نفّذ");
            assertNotNull(oldButton);
            assertTrue(oldButton.isEnabled());

            var fresh = new JSONObject().put("id", 1).put("type", "message").put("text", "حدث من الجلسة الجديدة");
            apply.invoke(activity, new JSONObject().put("epoch", "b".repeat(32)).put("cursor", 1)
                    .put("events", new JSONArray().put(fresh)), true);
            assertFalse(oldButton.isEnabled());
            assertNull(text(activity, "المساعد\nالطلب القديم"));
            assertNotNull(text(activity, "المساعد\nحدث من الجلسة الجديدة"));
        }
    }

    @Test public void historicalApprovalStaysDisabledUntilLaterPageClearsIt() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            var apply = MainActivity.class.getDeclaredMethod("applyEvents", JSONObject.class);
            apply.setAccessible(true);
            var approve = MainActivity.class.getDeclaredMethod("submitApproval", String.class, boolean.class, long.class);
            approve.setAccessible(true);
            ReflectionHelpers.setField(activity, "connected", true);
            String token = "intermediate-approval";
            long expires = System.currentTimeMillis() + 600_000L;
            var historical = new JSONObject().put("id", 1).put("type", "approval").put("text", "معاينة سابقة")
                    .put("token", token).put("expires_at", expires / 1000.0);
            apply.invoke(activity, new JSONObject().put("epoch", "a".repeat(32)).put("cursor", 1)
                    .put("has_more", true).put("events", new JSONArray().put(historical)));
            View button = text(activity, "موافق — نفّذ");
            assertNotNull(button);
            assertFalse(button.isEnabled());
            approve.invoke(activity, token, true, expires);
            Set<String> used = ReflectionHelpers.getField(activity, "usedApprovalTokens");
            assertFalse(used.contains(token));

            var cleared = new JSONObject().put("id", 2).put("clear_approval", true);
            apply.invoke(activity, new JSONObject().put("epoch", "a".repeat(32)).put("cursor", 2)
                    .put("events", new JSONArray().put(cleared)));
            assertFalse(button.isEnabled());
        }
    }

    @Test public void sameEpochResetKeepsConsumedTokensAndRebasePollsImmediately() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            var apply = MainActivity.class.getDeclaredMethod("applyEvents", JSONObject.class);
            apply.setAccessible(true);
            var delay = MainActivity.class.getDeclaredMethod("eventPollDelay", JSONObject.class, String.class, long.class);
            delay.setAccessible(true);
            String epoch = "a".repeat(32);
            apply.invoke(activity, new JSONObject().put("epoch", epoch).put("cursor", 200).put("events", new JSONArray()));
            Set<String> used = ReflectionHelpers.getField(activity, "usedApprovalTokens");
            used.add("already-used");
            var consumed = new JSONObject().put("id", 1).put("type", "approval").put("text", "معاينة قديمة")
                    .put("token", "already-used");
            var pending = new JSONObject().put("id", 2).put("type", "approval").put("text", "معاينة حالية")
                    .put("token", "new-review");
            var reset = new JSONObject().put("epoch", epoch).put("reset", true).put("has_more", true)
                    .put("cursor", 2).put("events", new JSONArray().put(consumed).put(pending));
            apply.invoke(activity, reset);
            assertTrue(used.contains("already-used"));
            List<View> buttons = ReflectionHelpers.getField(activity, "approvalButtons");
            assertEquals(2, buttons.size());
            assertFalse(buttons.get(0).isEnabled());
            assertEquals(0L, delay.invoke(activity, reset, epoch, 200L));

            var finalPage = new JSONObject().put("epoch", epoch).put("cursor", 3)
                    .put("events", new JSONArray().put(new JSONObject().put("id", 3).put("text", "تم التحديث")));
            apply.invoke(activity, finalPage);
            assertTrue(buttons.get(0).isEnabled());
            assertEquals(2000L, delay.invoke(activity, finalPage, epoch, 2L));

            var restarted = new JSONObject().put("epoch", "b".repeat(32)).put("has_more", true).put("cursor", 1)
                    .put("events", new JSONArray().put(new JSONObject().put("id", 1).put("text", "تمت إعادة التشغيل")));
            apply.invoke(activity, restarted);
            assertEquals(0L, delay.invoke(activity, restarted, epoch, 3L));
            assertTrue(used.isEmpty());
        }
    }

    @Test public void lateStopResponseCannotClearPendingStopOnNewConnection() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            var generation = MainActivity.class.getDeclaredField("generation");
            generation.setAccessible(true);
            var pending = MainActivity.class.getDeclaredField("stopPending");
            pending.setAccessible(true);
            var disconnect = MainActivity.class.getDeclaredMethod("disconnect", boolean.class);
            disconnect.setAccessible(true);
            int firstGeneration = generation.getInt(activity);
            pending.setBoolean(activity, true);
            disconnect.invoke(activity, false);
            assertFalse(pending.getBoolean(activity));

            var completeStop = MainActivity.class.getDeclaredMethod("completeStop", int.class, String.class);
            completeStop.setAccessible(true);
            pending.setBoolean(activity, true);
            completeStop.invoke(activity, firstGeneration, "رد متأخر");
            assertTrue(pending.getBoolean(activity));
            completeStop.invoke(activity, generation.getInt(activity), "رد الإيقاف الحالي");
            assertFalse(pending.getBoolean(activity));
        }
    }
    @Test public void stalledVoiceReplyEndsCallWithoutRetryingRequest() throws Exception {
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            java.lang.reflect.Field call=MainActivity.class.getDeclaredField("callMode");call.setAccessible(true);call.setBoolean(activity,true);
            java.lang.reflect.Field waiting=MainActivity.class.getDeclaredField("waitingForReply");waiting.setAccessible(true);waiting.setBoolean(activity,true);
            java.lang.reflect.Field timeout=MainActivity.class.getDeclaredField("voiceReplyTimeout");timeout.setAccessible(true);
            ((Runnable)timeout.get(activity)).run();
            assertFalse(call.getBoolean(activity));assertFalse(waiting.getBoolean(activity));
            assertNotNull(text(activity,"تأخر الرد الصوتي. قد يكون طلبك ما زال قيد التنفيذ؛ راجع المحادثة قبل إعادة الطلب."));
        }
    }
    @Test public void timelyVoiceReplyDoesNotTriggerTimeout() throws Exception {
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            java.lang.reflect.Field call=MainActivity.class.getDeclaredField("callMode");call.setAccessible(true);call.setBoolean(activity,true);
            java.lang.reflect.Field waiting=MainActivity.class.getDeclaredField("waitingForReply");waiting.setAccessible(true);waiting.setBoolean(activity,true);
            JSONObject event=new JSONObject().put("id",1).put("type","message").put("text","وصل الرد");
            java.lang.reflect.Method apply=MainActivity.class.getDeclaredMethod("applyEvents",JSONObject.class);apply.setAccessible(true);
            apply.invoke(activity,new JSONObject().put("events",new JSONArray().put(event)).put("cursor",1));
            java.lang.reflect.Field timeout=MainActivity.class.getDeclaredField("voiceReplyTimeout");timeout.setAccessible(true);
            ((Runnable)timeout.get(activity)).run();
            assertTrue(call.getBoolean(activity));assertFalse(waiting.getBoolean(activity));
        }
    }
    @Test public void voiceReadsAllAssistantMessagesFromOnePoll() throws Exception {
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            TextToSpeech tts=new TextToSpeech(activity,status->{});
            java.lang.reflect.Field voice=MainActivity.class.getDeclaredField("voice");voice.setAccessible(true);voice.set(activity,tts);
            java.lang.reflect.Field call=MainActivity.class.getDeclaredField("callMode");call.setAccessible(true);call.setBoolean(activity,true);
            JSONArray events=new JSONArray()
                .put(new JSONObject().put("id",1).put("type","message").put("text","الجزء الأول"))
                .put(new JSONObject().put("id",2).put("type","message").put("text","الجزء الثاني"));
            java.lang.reflect.Method apply=MainActivity.class.getDeclaredMethod("applyEvents",JSONObject.class);apply.setAccessible(true);
            apply.invoke(activity,new JSONObject().put("events",events).put("cursor",2));
            String spoken=Shadows.shadowOf(tts).getLastSpokenText();
            assertTrue(spoken.contains("الجزء الأول") && spoken.contains("الجزء الثاني"));
        }
    }
    @Test public void voiceReplyOnFinalCatchUpPageEndsWaitAndSpeaks() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            TextToSpeech tts = new TextToSpeech(activity, status -> {});
            ReflectionHelpers.setField(activity, "voice", tts);
            ReflectionHelpers.setField(activity, "callMode", true);
            ReflectionHelpers.setField(activity, "waitingForReply", true);
            var apply = MainActivity.class.getDeclaredMethod("applyEvents", JSONObject.class);
            apply.setAccessible(true);
            apply.invoke(activity, new JSONObject().put("cursor", 1).put("has_more", true)
                    .put("events", new JSONArray().put(new JSONObject().put("id", 1).put("text", "رد قديم"))));
            assertTrue((Boolean) ReflectionHelpers.getField(activity, "waitingForReply"));
            apply.invoke(activity, new JSONObject().put("cursor", 2)
                    .put("events", new JSONArray().put(new JSONObject().put("id", 2).put("text", "الرد الأخير"))));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "waitingForReply"));
            assertEquals("الرد الأخير", Shadows.shadowOf(tts).getLastSpokenText());
        }
    }
    @Test public void extraMessageDoesNotResumeListeningWhileApprovalIsPending() throws Exception {
        try(ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            TextToSpeech tts=new TextToSpeech(activity,status->{});
            java.lang.reflect.Field voice=MainActivity.class.getDeclaredField("voice");voice.setAccessible(true);voice.set(activity,tts);
            java.lang.reflect.Field call=MainActivity.class.getDeclaredField("callMode");call.setAccessible(true);call.setBoolean(activity,true);
            java.lang.reflect.Field waiting=MainActivity.class.getDeclaredField("waitingForReply");waiting.setAccessible(true);
            JSONArray events=new JSONArray()
                .put(new JSONObject().put("id",1).put("type","approval").put("text","راجع المعاينة").put("token","pending-token").put("expires_at",System.currentTimeMillis()/1000.0+600))
                .put(new JSONObject().put("id",2).put("type","message").put("text","تفاصيل إضافية"));
            java.lang.reflect.Method apply=MainActivity.class.getDeclaredMethod("applyEvents",JSONObject.class);apply.setAccessible(true);
            apply.invoke(activity,new JSONObject().put("events",events).put("cursor",2));
            assertTrue(waiting.getBoolean(activity));
            String spoken=Shadows.shadowOf(tts).getLastSpokenText();
            assertTrue(spoken.contains("طلب موافقة") && spoken.contains("تفاصيل إضافية"));
        }
    }
    @Test public void reconnectDelayGrowsAndRemainsBounded(){
        assertEquals(3000,MainActivity.reconnectDelayMs(0,1));
        assertEquals(6000,MainActivity.reconnectDelayMs(1,1));
        assertEquals(12000,MainActivity.reconnectDelayMs(2,1));
        assertEquals(30000,MainActivity.reconnectDelayMs(100,1.2));
    }
    @Test public void cancellingForgetKeepsSavedComputerAndUnsavedPairingDraft() {
        checkForgetComputer(false);
    }

    @Test public void confirmingForgetClearsSavedComputerAndDraftAndStopsReconnect() {
        checkForgetComputer(true);
    }

    private void checkForgetComputer(boolean confirm) {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            // Seed after startup so this UI test never needs a real Keystore or a network.
            String saved = "relay+https://saved.example";
            String draft = "relay+https://draft.example";
            android.content.SharedPreferences prefs = activity.getSharedPreferences("connection", Activity.MODE_PRIVATE);
            assertTrue(prefs.edit().putString("url", saved).putString("encrypted_token", "synthetic")
                    .putBoolean("auto_connect", true).commit());
            ReflectionHelpers.setField(activity, "allowReconnect", true);
            assertTrue(text(activity, "الإعدادات").performClick());
            assertTrue(text(activity, "إعدادات الربط").performClick());
            View fields = ReflectionHelpers.getField(activity, "connectionFields");
            android.widget.EditText server = ReflectionHelpers.getField(activity, "serverField");
            android.widget.EditText token = ReflectionHelpers.getField(activity, "tokenField");
            server.setText(draft);
            token.setText("unsaved");
            View forget = text(fields, "نسيان الكمبيوتر");
            assertNotNull(forget);
            assertTrue(forget.performClick());
            AlertDialog dialog = ShadowAlertDialog.getLatestAlertDialog();
            assertNotNull(dialog);
            assertTrue(dialog.isShowing());
            SecureStore store = new SecureStore(activity);
            assertEquals(saved, store.url());
            assertEquals("unsaved", token.getText().toString());
            assertTrue(dialog.getButton(confirm ? AlertDialog.BUTTON_POSITIVE : AlertDialog.BUTTON_NEGATIVE)
                    .performClick());
            Shadows.shadowOf(Looper.getMainLooper()).idle();
            assertEquals(confirm ? "" : saved, store.url());
            assertEquals(confirm ? "" : "synthetic", prefs.getString("encrypted_token", ""));
            assertEquals(confirm ? "" : draft, server.getText().toString());
            assertEquals(confirm ? "" : "unsaved", token.getText().toString());
            assertEquals(!confirm, store.autoConnect());
            assertEquals(!confirm, (boolean) ReflectionHelpers.getField(activity, "allowReconnect"));
            assertNull(ReflectionHelpers.getField(activity, "api"));
        }
    }

    @Test public void changingPairingEndpointClearsOnlyItsDraftToken() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            android.widget.EditText server = ReflectionHelpers.getField(activity, "serverField");
            android.widget.EditText token = ReflectionHelpers.getField(activity, "tokenField");
            for (View field : new View[]{server, token}) {
                assertFalse(field.isSaveEnabled());
                assertEquals(View.IMPORTANT_FOR_AUTOFILL_NO, field.getImportantForAutofill());
            }
            server.setText("relay+https://first.example");
            token.setText("first draft");
            server.setText("relay+https://first.example");
            assertEquals("first draft", token.getText().toString());
            server.getText().append("/changed");
            assertEquals("", token.getText().toString());
            server.setText("relay+https://second.example");
            token.setText("second draft");
            assertEquals("second draft", token.getText().toString());
            assertNull(ReflectionHelpers.getField(activity, "api"));
            controller.recreate();
            activity = controller.get();
            server = ReflectionHelpers.getField(activity, "serverField");
            token = ReflectionHelpers.getField(activity, "tokenField");
            assertEquals("", server.getText().toString());
            assertEquals("", token.getText().toString());
            assertEquals("", new SecureStore(activity).url());
        }
    }

    @Test public void editingEitherPairingFieldInvalidatesPendingManualCallbacks() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            for (String name : new String[]{"serverField", "tokenField"}) {
                android.widget.EditText field = ReflectionHelpers.getField(activity, name);
                int generation = ReflectionHelpers.getField(activity, "generation");
                ReflectionHelpers.setField(activity, "verifyingDraft", true);
                ReflectionHelpers.setField(activity, "busy", true);
                field.setText("new draft");
                assertFalse((Boolean) ReflectionHelpers.getField(activity, "verifyingDraft"));
                assertFalse((Boolean) ReflectionHelpers.getField(activity, "busy"));
                assertNotEquals(generation, (int) ReflectionHelpers.getField(activity, "generation"));
                assertEquals("new draft", field.getText().toString());
            }
        }
    }

    @Test public void automaticReconnectNeverUsesAnUnsavedPairingDraft() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            android.widget.EditText server = ReflectionHelpers.getField(activity, "serverField");
            android.widget.EditText token = ReflectionHelpers.getField(activity, "tokenField");
            server.setText("relay+https://draft.example");
            token.setText("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA");
            ReflectionHelpers.setField(activity, "allowReconnect", true);

            var connect = MainActivity.class.getDeclaredMethod("connect", boolean.class);
            connect.setAccessible(true);
            connect.invoke(activity, true);

            assertNull(ReflectionHelpers.getField(activity, "api"));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "allowReconnect"));
            View fields = ReflectionHelpers.getField(activity, "connectionFields");
            assertEquals(View.VISIBLE, fields.getVisibility());
            assertEquals("relay+https://draft.example", server.getText().toString());
            assertEquals("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", token.getText().toString());
        }
    }
    @Test public void rateLimitedEventPollingBacksOffWithoutDroppingPairing() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            ReflectionHelpers.setField(activity, "connected", true);
            ReflectionHelpers.setField(activity, "allowReconnect", true);
            var failure = MainActivity.class.getDeclaredMethod("handlePollFailure", ApiClient.ApiException.class);
            failure.setAccessible(true);
            failure.invoke(activity, new ApiClient.ApiException("busy", 429));
            assertEquals(1, (int) ReflectionHelpers.getField(activity, "pollFailures"));
            for (int i = 0; i < 12; i++) failure.invoke(activity, new ApiClient.ApiException("busy", 429));
            assertEquals(5, (int) ReflectionHelpers.getField(activity, "pollFailures"));
            assertTrue((Boolean) ReflectionHelpers.getField(activity, "connected"));
            assertTrue((Boolean) ReflectionHelpers.getField(activity, "allowReconnect"));
            assertNotNull(text(activity, "الخادم طلب تخفيف الطلبات. سيحاول التطبيق تحديث المحادثة بعد مهلة."));
        }
    }

    @Test public void reconnectsOnTransientNetworkFailuresWithoutRetryingEveryHttpError(){
        assertTrue(MainActivity.reconnectAfterPollFailure(new ApiClient.ApiException("offline"), true));
        assertTrue(MainActivity.reconnectAfterPollFailure(new ApiClient.ApiException("offline", 503), true));
        assertFalse(MainActivity.reconnectAfterPollFailure(new ApiClient.ApiException("bad request", 400), true));
        assertFalse(MainActivity.reconnectAfterPollFailure(new ApiClient.ApiException("offline"), false));
    }

    @Test public void ambiguousRelayRegistrationCanRecoverButPairingRejectionNeedsAttention() {
        var definitive = new ApiClient.ApiException("unauthorized", 401);
        var denied = new ApiClient.ApiException("forbidden", 403);
        var waitingForRegistration = new ApiClient.ApiException("access denied", 403, true);
        assertTrue(MainActivity.pairingNeedsAttention(definitive, 0));
        assertTrue(MainActivity.pairingNeedsAttention(denied, 0));
        assertFalse(MainActivity.pairingNeedsAttention(waitingForRegistration, 4));
        assertTrue(MainActivity.pairingNeedsAttention(waitingForRegistration, 5));
        assertTrue(MainActivity.reconnectAfterPollFailure(waitingForRegistration, true));
        assertFalse(MainActivity.reconnectAfterPollFailure(definitive, true));
    }
}
