package ai.maenish.yourassistant;

import android.Manifest;
import android.app.Activity;
import android.content.pm.PackageManager;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;
import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.util.ReflectionHelpers;
import java.io.File;
import java.util.ArrayList;
import java.util.List;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk={28,35})
public class PhoneDictationTest {
    private View text(View view,String label){
        if(view instanceof TextView&&label.contentEquals(((TextView)view).getText()))return view;
        if(view instanceof ViewGroup){ViewGroup group=(ViewGroup)view;for(int i=0;i<group.getChildCount();i++){View found=text(group.getChildAt(i),label);if(found!=null)return found;}}
        return null;
    }
    private View text(Activity activity,String label){return text(activity.findViewById(android.R.id.content),label);}
    @Test public void micIsVisibleAndDisabledBeforeConnection(){
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            assertNotNull(text(c.get(),"🎙 إملاء صوتي"));assertFalse(text(c.get(),"🎙 إملاء صوتي").isEnabled());
        }
    }
    @Test public void micRequestsPermissionAndDenialKeepsTypedText(){
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();Shadows.shadowOf(a.getApplication()).denyPermissions(Manifest.permission.RECORD_AUDIO);
            ReflectionHelpers.setField(a,"connected",true);ReflectionHelpers.setField(a,"dictationAllowed",true);
            EditText composer=ReflectionHelpers.getField(a,"composer");composer.setText("نص سابق");
            ReflectionHelpers.callInstanceMethod(a,"updateButtons");text(a,"🎙 إملاء صوتي").performClick();
            int request=Shadows.shadowOf(a).getLastRequestedPermission().requestCode;
            assertArrayEquals(new String[]{Manifest.permission.RECORD_AUDIO},Shadows.shadowOf(a).getLastRequestedPermission().requestedPermissions);
            a.onRequestPermissionsResult(request,new String[]{Manifest.permission.RECORD_AUDIO},new int[]{PackageManager.PERMISSION_DENIED});
            assertEquals("نص سابق",composer.getText().toString());assertFalse(((PhoneDictation)ReflectionHelpers.getField(a,"dictation")).active());
        }
    }
    @Test public void resultIsEditableAndIsNeverAutoSentOrRepeated()throws Exception{
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();EditText composer=ReflectionHelpers.getField(a,"composer");composer.setText("من فضلك");
            ReflectionHelpers.setField(a,"pendingDictationId","my-recording-123");
            ReflectionHelpers.setField(a, "dictationDeadline", android.os.SystemClock.elapsedRealtime() + 90_000L);
            JSONObject event=new JSONObject().put("id",1).put("type","dictation").put("dictation_id","other-recording-123").put("dictation_text","لا تضف هذا");
            ReflectionHelpers.callInstanceMethod(a,"applyEvents",ReflectionHelpers.ClassParameter.from(JSONObject.class,new JSONObject().put("events",new JSONArray().put(event)).put("cursor",1)));
            assertEquals("من فضلك",composer.getText().toString());
            event.put("id",2).put("dictation_id","my-recording-123").put("dictation_text","اغلق النافذة");
            ReflectionHelpers.callInstanceMethod(a,"applyEvents",ReflectionHelpers.ClassParameter.from(JSONObject.class,new JSONObject().put("events",new JSONArray().put(event)).put("cursor",2)));
            assertEquals("من فضلك اغلق النافذة",composer.getText().toString());assertNull(ReflectionHelpers.getField(a,"pendingDictationId"));
            event.put("id",3);
            ReflectionHelpers.callInstanceMethod(a,"applyEvents",ReflectionHelpers.ClassParameter.from(JSONObject.class,new JSONObject().put("events",new JSONArray().put(event)).put("cursor",3)));
            assertEquals("من فضلك اغلق النافذة",composer.getText().toString());assertFalse(text(a,"إرسال").isEnabled());
        }
    }
    @Test public void pendingTextSurvivesBackgroundAndReconnectPreparation()throws Exception{
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();ReflectionHelpers.setField(a,"pendingDictationId","resume-audio-123");
            ReflectionHelpers.setField(a, "dictationDeadline", android.os.SystemClock.elapsedRealtime() + 90_000L);
            c.pause().resume();
            ReflectionHelpers.callInstanceMethod(a,"disconnect",ReflectionHelpers.ClassParameter.from(boolean.class,false));
            assertEquals("resume-audio-123",ReflectionHelpers.getField(a,"pendingDictationId"));
            JSONObject event=new JSONObject().put("id",1).put("type","dictation").put("dictation_id","resume-audio-123").put("dictation_text","افتح الصفحة");
            ReflectionHelpers.callInstanceMethod(a,"applyEvents",ReflectionHelpers.ClassParameter.from(JSONObject.class,new JSONObject().put("events",new JSONArray().put(event)).put("cursor",1)));
            EditText composer=ReflectionHelpers.getField(a,"composer");assertEquals("افتح الصفحة",composer.getText().toString());
        }
    }
    @Test public void backgroundAndRecreationCannotRenewDictationDeadline() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            ReflectionHelpers.setField(activity, "pendingDictationId", "old-draft");
            long deadline = android.os.SystemClock.elapsedRealtime() + 90_000L;
            ReflectionHelpers.setField(activity, "dictationDeadline", deadline);
            controller.recreate();
            activity = controller.get();
            assertEquals("old-draft", ReflectionHelpers.getField(activity, "pendingDictationId"));
            assertEquals(deadline, (long) ReflectionHelpers.getField(activity, "dictationDeadline"));
            controller.pause();
            Shadows.shadowOf(android.os.Looper.getMainLooper()).idleFor(91, java.util.concurrent.TimeUnit.SECONDS);
            controller.resume();
            assertNull(ReflectionHelpers.getField(activity, "pendingDictationId"));
        }
    }

    @Test public void expiredTranscriptIsIgnoredEvenBeforeTimeoutCallback() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            EditText composer = ReflectionHelpers.getField(activity, "composer");
            composer.setText("نص جديد");
            ReflectionHelpers.setField(activity, "pendingDictationId", "old-draft");
            ReflectionHelpers.setField(activity, "dictationDeadline", android.os.SystemClock.elapsedRealtime());
            JSONObject event = new JSONObject().put("dictation_id", "old-draft").put("dictation_text", "قديم");
            ReflectionHelpers.callInstanceMethod(activity, "applyDictation",
                    ReflectionHelpers.ClassParameter.from(JSONObject.class, event));
            assertNull(ReflectionHelpers.getField(activity, "pendingDictationId"));
            assertEquals("نص جديد", composer.getText().toString());
        }
    }

    @Test public void leavingTheScreenCancelsAndDeletesForegroundAudio(){
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();Shadows.shadowOf(a.getApplication()).grantPermissions(Manifest.permission.RECORD_AUDIO);
            PhoneDictation recorder=ReflectionHelpers.getField(a,"dictation");recorder.start();assertTrue(recorder.active());
            c.pause();assertFalse(recorder.active());
            File[] audio=a.getCacheDir().listFiles((dir,name)->name.startsWith("dictation-")&&name.endsWith(".m4a"));
            assertNotNull(audio);assertEquals(0,audio.length);assertNull(ReflectionHelpers.getField(a,"pendingDictationId"));
        }
    }

    @Test public void endingCallDiscardsLateTranscript() throws Exception {
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();
            ReflectionHelpers.setField(a,"callMode",true);
            ReflectionHelpers.setField(a,"pendingDictationId","ended-call");
            ReflectionHelpers.setField(a,"uploadingDictationId","ended-call");
            ReflectionHelpers.setField(a,"busy",true);
            File audio=File.createTempFile("dictation-", ".m4a", a.getCacheDir());
            ReflectionHelpers.setField(a,"dictationUpload",audio);
            android.os.Bundle state=new android.os.Bundle();
            a.onSaveInstanceState(state);
            assertNull(state.getString("dictation_id"));
            ReflectionHelpers.callInstanceMethod(a,"endCall");
            assertFalse(audio.exists());
            assertFalse((Boolean)ReflectionHelpers.getField(a,"busy"));
            JSONObject event=new JSONObject().put("dictation_id","ended-call").put("dictation_text","أغلق النافذة");
            ReflectionHelpers.callInstanceMethod(a,"applyDictation",ReflectionHelpers.ClassParameter.from(JSONObject.class,event));
            EditText composer=ReflectionHelpers.getField(a,"composer");
            assertEquals("",composer.getText().toString());
            assertNull(ReflectionHelpers.getField(a,"pendingDictationId"));
        }
    }

    @Test public void permissionGrantedAfterExplicitDisconnectDoesNotStartRecording(){
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();
            Shadows.shadowOf(a.getApplication()).denyPermissions(Manifest.permission.RECORD_AUDIO);
            ReflectionHelpers.setField(a,"connected",true);
            ReflectionHelpers.setField(a,"dictationAllowed",true);
            ReflectionHelpers.callInstanceMethod(a,"toggleDictation");
            int request=Shadows.shadowOf(a).getLastRequestedPermission().requestCode;
            ReflectionHelpers.callInstanceMethod(a,"disconnect");
            ReflectionHelpers.setField(a,"connected",true);
            Shadows.shadowOf(a.getApplication()).grantPermissions(Manifest.permission.RECORD_AUDIO);
            a.onRequestPermissionsResult(request,new String[]{Manifest.permission.RECORD_AUDIO},new int[]{PackageManager.PERMISSION_GRANTED});
            PhoneDictation recorder=ReflectionHelpers.getField(a,"dictation");
            assertFalse(recorder.active());
        }
    }

    @Test public void pendingManualDictationCannotTurnIntoAnAutomaticVoiceCommand(){
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();
            ReflectionHelpers.setField(a,"connected",true);
            ReflectionHelpers.setField(a,"dictationAllowed",true);
            ReflectionHelpers.setField(a,"pendingDictationId","draft-recording");
            ReflectionHelpers.callInstanceMethod(a,"updateButtons");
            assertFalse(text(a,"☎ بدء محادثة صوتية").isEnabled());
            ReflectionHelpers.callInstanceMethod(a,"toggleCall");
            assertFalse((Boolean)ReflectionHelpers.getField(a,"callMode"));
        }
    }

    @Test public void delayedVoiceListeningChecksCurrentAuthorizationAndEventCatchUp() throws Exception {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            Shadows.shadowOf(activity.getApplication()).grantPermissions(Manifest.permission.RECORD_AUDIO);
            ReflectionHelpers.setField(activity, "connected", true);
            ReflectionHelpers.setField(activity, "callMode", true);
            PhoneDictation recorder = ReflectionHelpers.getField(activity, "dictation");

            ReflectionHelpers.callInstanceMethod(activity, "startCallListening");
            assertFalse(recorder.active());
            ReflectionHelpers.setField(activity, "dictationAllowed", true);
            ReflectionHelpers.setField(activity, "catchingUpEvents", true);
            ReflectionHelpers.callInstanceMethod(activity, "startCallListening");
            assertFalse(recorder.active());

            JSONObject lastPage = new JSONObject().put("events", new JSONArray()).put("cursor", 1);
            ReflectionHelpers.callInstanceMethod(activity, "applyEvents",
                    ReflectionHelpers.ClassParameter.from(JSONObject.class, lastPage));
            assertTrue(recorder.active());
            recorder.cancel();

            JSONObject approval = new JSONObject().put("id", 2).put("type", "approval")
                    .put("text", "راجع المعاينة").put("token", "live-approval")
                    .put("expires_at", System.currentTimeMillis() / 1000.0 + 60);
            ReflectionHelpers.callInstanceMethod(activity, "applyEvents", ReflectionHelpers.ClassParameter.from(
                    JSONObject.class, new JSONObject().put("events", new JSONArray().put(approval)).put("cursor", 2)));
            // Even an independently delivered callback must respect the approval.
            ReflectionHelpers.setField(activity, "waitingForReply", false);
            ReflectionHelpers.callInstanceMethod(activity, "startCallListening");
            assertFalse(recorder.active());
        }
    }

    @Test public void transcriptOnSameEventPageAsAnApprovalStaysEditable() throws Exception {
        for (boolean approvalFirst : new boolean[]{false, true}) {
            try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
                MainActivity activity = controller.get();
                ApiClient client = new ApiClient("https://example.test", "A".repeat(43));
                ReflectionHelpers.setField(activity, "api", client);
                ReflectionHelpers.setField(activity, "connected", true);
                ReflectionHelpers.setField(activity, "dictationAllowed", true);
                ReflectionHelpers.setField(activity, "callMode", true);
                ReflectionHelpers.setField(activity, "pendingDictationId", "conversational-dictation");
                ReflectionHelpers.setField(activity, "dictationDeadline", android.os.SystemClock.elapsedRealtime() + 90_000L);
                JSONObject transcript = new JSONObject().put("type", "dictation")
                        .put("id", approvalFirst ? 2 : 1)
                        .put("dictation_id", "conversational-dictation").put("dictation_text", "افتح الملف");
                JSONObject approval = new JSONObject().put("type", "approval").put("id", approvalFirst ? 1 : 2)
                        .put("text", "راجع المعاينة").put("token", "approval-with-dictation")
                        .put("expires_at", System.currentTimeMillis() / 1000.0 + 60);
                JSONArray events = approvalFirst ? new JSONArray().put(approval).put(transcript)
                        : new JSONArray().put(transcript).put(approval);
                ReflectionHelpers.callInstanceMethod(activity, "applyEvents", ReflectionHelpers.ClassParameter.from(
                        JSONObject.class, new JSONObject().put("events", events).put("cursor", 2)));

                EditText composer = ReflectionHelpers.getField(activity, "composer");
                assertEquals("افتح الملف", composer.getText().toString());
                assertFalse((Boolean) ReflectionHelpers.getField(activity, "callMode"));
                assertFalse((Boolean) ReflectionHelpers.getField(activity, "busy"));
                assertTrue(ReflectionHelpers.<Boolean>callInstanceMethod(activity, "hasUsableApproval"));
                assertNull(ReflectionHelpers.getField(activity, "pendingDictationId"));
            }
        }
    }

    @Test public void silentVoiceCallDiscardsLocalRecordingAtTimeout(){
        try(ActivityController<MainActivity> c=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity a=c.get();
            Shadows.shadowOf(a.getApplication()).grantPermissions(Manifest.permission.RECORD_AUDIO);
            PhoneDictation recorder=ReflectionHelpers.getField(a,"dictation");
            ReflectionHelpers.setField(a,"callMode",true);
            recorder.start();
            assertTrue(recorder.active());
            ReflectionHelpers.setField(a,"listeningSinceMs",android.os.SystemClock.elapsedRealtime()-12000L);
            Runnable detector=ReflectionHelpers.getField(a,"silenceDetector");
            detector.run();
            assertFalse(recorder.active());
            assertFalse((Boolean)ReflectionHelpers.getField(a,"callMode"));
            assertNull(ReflectionHelpers.getField(a,"pendingDictationId"));
            assertNotNull(text(a,"انتهت المحادثة الصوتية بعد فترة صمت. لم يُرسل تسجيل."));
            File[] files=a.getCacheDir().listFiles((dir,name)->name.startsWith("dictation-")&&name.endsWith(".m4a"));
            assertNotNull(files);
            assertEquals(0,files.length);
        }
    }
}
