package ai.maenish.yourassistant;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.widget.EditText;
import android.widget.TextView;
import androidx.test.core.app.ActivityScenario;
import java.util.concurrent.atomic.AtomicBoolean;
import static ai.maenish.yourassistant.CompanionMessageTest.*;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.net.Uri;
import android.os.SystemClock;
import android.provider.MediaStore;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.filters.SdkSuppress;
import androidx.test.platform.app.InstrumentationRegistry;

import java.io.InputStream;
import java.util.UUID;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
@SdkSuppress(minSdkVersion = 29)
@android.annotation.TargetApi(29)
public class CompanionSourceTest {
    private JSONObject await(ApiClient client, long after, String field, String value) throws Exception {
        long deadline = SystemClock.elapsedRealtime() + 15000;
        while (SystemClock.elapsedRealtime() < deadline) {
            JSONObject page = client.events(after);
            JSONArray events = page.getJSONArray("events");
            for (int i = 0; i < events.length(); i++) {
                JSONObject event = events.getJSONObject(i);
                if (event.optString(field).contains(value)) return event;
            }
            after = page.getLong("cursor");
            SystemClock.sleep(100);
        }
        throw new AssertionError("Missing source delivery event");
    }

    private void waitForView(ActivityScenario<MainActivity> screen, String label) {
        AtomicBoolean ready = new AtomicBoolean();
        long deadline = SystemClock.elapsedRealtime() + 20000;
        while (SystemClock.elapsedRealtime() < deadline) {
            screen.onActivity(activity -> {
                TextView button = find(activity.findViewById(android.R.id.content), label);
                ready.set(button != null && button.isEnabled() && shown(activity, "إرسال").isEnabled());
            });
            if (ready.get()) return;
            SystemClock.sleep(100);
        }
        fail("View unavailable: " + label);
    }

    private void send(ActivityScenario<MainActivity> screen, String text) {
        waitForView(screen, "إرسال");
        screen.onActivity(activity -> {
            ((EditText) shown(activity, "اكتب رسالتك…")).setText(text);
            click(activity, "إرسال");
        });
    }

    @Test public void arabicProjectThroughSavedPhoneReceipt() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaSourceFingerprint");
        assertNotNull(pin);
        HomeProfile profile = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18449")));
        Context context = ApplicationProvider.getApplicationContext();
        SecureStore store = new SecureStore(context);
        assertTrue(store.url().isEmpty() && store.token().isEmpty());
        boolean previousAuto = store.autoConnect();
        String address = profile.encode();
        String token = new String(new char[43]).replace('\0', 'G');
        ApiClient client = new ApiClient(address, token);
        try (ActivityScenario<MainActivity> screen = ActivityScenario.launch(MainActivity.class)) {
            screen.onActivity(activity -> {
                click(activity, "الإعدادات");
                click(activity, "إعدادات الربط");
                ((EditText) shown(activity, "عنوان HTTPS — إعداد متقدم")).setText(address);
                ((EditText) shown(activity, "مفتاح الاقتران — إعداد متقدم")).setText(token);
                click(activity, "حفظ واتصال");
                click(activity, "المحادثة");
            });
            send(screen, "أنشئ مشروع بايثون باسم mobile_demo");
            JSONObject original = await(client, 0, "type", "approval");
            String approve = "موافق — نفّذ";
            waitForView(screen, "إلغاء");
            screen.onActivity(activity -> click(activity, "إلغاء"));
            JSONObject cancelled = await(client, original.getLong("id"), "text", "تم إلغاء العملية");
            String cancelText = "المساعد\n" + cancelled.getString("text");
            waitForView(screen, cancelText);
            screen.recreate();
            waitForView(screen, cancelText);
            screen.onActivity(activity -> {
                assertNull(find(activity.findViewById(android.R.id.content), approve));
                assertNull(find(activity.findViewById(android.R.id.content), "إلغاء"));
            });
            assertEquals(0, client.files("").getJSONArray("entries").length());
            send(screen, "أنشئ مشروع بايثون باسم mobile_demo");
            JSONObject preview = await(client, cancelled.getLong("id"), "type", "approval");
            assertFalse(original.getString("token").equals(preview.getString("token")));
            waitForView(screen, approve);
            String previewText = "معاينة قبل التنفيذ\n" + preview.getString("text");
            screen.onActivity(activity -> shown(activity, previewText));
            send(screen, "/source_status mobile_demo");
            JSONObject pending = await(client, preview.getLong("id"), "text", "بانتظار موافقتك على حفظ");
            waitForView(screen, "المساعد\n" + pending.getString("text"));
            waitForView(screen, approve);
            assertEquals(0, client.files("").getJSONArray("entries").length());
            screen.onActivity(activity -> {
                click(activity, approve);
                assertFalse(shown(activity, approve).isEnabled());
                assertFalse(shown(activity, "إلغاء").isEnabled());
            });
            String name = "mobile_demo-source.zip";
            JSONObject receipt = await(client, preview.getLong("id"), "source_path", name);
            assertEquals(name, receipt.getString("source_path"));
            String digest = receipt.getString("source_sha256");
            assertTrue(preview.getString("text").contains(digest));
            long size = receipt.getLong("source_size");
            assertTrue(size > 0);

            String save = "حفظ أرشيف المشروع بعد التحقق";
            waitForView(screen, save);
            ContentResolver resolver = context.getContentResolver();
            ContentValues values = new ContentValues();
            values.put(MediaStore.MediaColumns.DISPLAY_NAME, "source-" + UUID.randomUUID() + ".zip");
            values.put(MediaStore.MediaColumns.MIME_TYPE, "application/zip");
            values.put(MediaStore.MediaColumns.IS_PENDING, 1);
            Uri uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
            assertNotNull(uri);
            Instrumentation instrumentation = InstrumentationRegistry.getInstrumentation();
            // Substitute only the external document picker. The app must open FilesActivity,
            // download, read back the real provider URI and report the result itself.
            Instrumentation.ActivityMonitor picker = new Instrumentation.ActivityMonitor() {
                @Override public Instrumentation.ActivityResult onStartActivity(Intent intent) {
                    if (!Intent.ACTION_CREATE_DOCUMENT.equals(intent.getAction())) return null;
                    return new Instrumentation.ActivityResult(Activity.RESULT_OK, new Intent().setData(uri));
                }
            };
            Instrumentation.ActivityMonitor files = instrumentation.addMonitor(FilesActivity.class.getName(), null, false);
            instrumentation.addMonitor(picker);
            try {
                screen.onActivity(activity -> click(activity, save));
                Activity opened = instrumentation.waitForMonitorWithTimeout(files, 10000);
                assertNotNull("FilesActivity missing", opened);
                try {
                    AtomicBoolean reported = new AtomicBoolean();
                    long deadline = SystemClock.elapsedRealtime() + 20000;
                    while (!reported.get() && SystemClock.elapsedRealtime() < deadline) {
                        instrumentation.runOnMainSync(() -> reported.set(find(opened.findViewById(android.R.id.content),
                                "تم حفظ الأرشيف والتحقق من حجم النسخة المحفوظة وبصمتها. وصل الإيصال إلى الكمبيوتر.") != null));
                        SystemClock.sleep(100);
                    }
                    assertTrue("No verified save and receipt", reported.get());
                } finally {
                    instrumentation.runOnMainSync(opened::finish);
                }
                try (InputStream in = resolver.openInputStream(uri)) {
                    StagedDownload.verifySaved(in, size, digest, () -> false);
                }
                client.post("/v1/messages", new JSONObject().put("text", "/source_status mobile_demo"));
                JSONObject status = await(client, receipt.getLong("id"), "text", "أبلغ الهاتف");
                assertTrue(status.getString("text").contains("تأكيد التسليم"));
            } finally {
                instrumentation.removeMonitor(picker);
                instrumentation.removeMonitor(files);
                resolver.delete(uri, null, null);
            }
        } finally {
            client.close();
            if (address.equals(store.url()) && token.equals(store.token())) {
                store.clear();
                if (!previousAuto) store.autoConnect(false);
            }
        }
    }
}
