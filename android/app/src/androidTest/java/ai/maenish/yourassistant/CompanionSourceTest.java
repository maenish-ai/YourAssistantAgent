package ai.maenish.yourassistant;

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

    @Test public void arabicProjectThroughSavedPhoneReceipt() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaSourceFingerprint");
        assertNotNull(pin);
        HomeProfile profile = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18449")));
        ApiClient client = new ApiClient(profile.encode(), new String(new char[43]).replace('\0', 'G'));
        try {
            client.post("/v1/messages", new JSONObject().put("text", "أنشئ مشروع بايثون باسم mobile_demo"));
            JSONObject preview = await(client, 0, "type", "approval");
            assertEquals(0, client.files("").getJSONArray("entries").length());
            client.post("/v1/approvals", new JSONObject().put("token", preview.getString("token")).put("approve", true));
            String name = "mobile_demo-source.zip";
            JSONObject receipt = await(client, preview.getLong("id"), "source_path", name);
            assertEquals(name, receipt.getString("source_path"));
            String digest = receipt.getString("source_sha256");
            assertTrue(preview.getString("text").contains(digest));
            long size = receipt.getLong("source_size");
            assertTrue(size > 0);

            Context context = ApplicationProvider.getApplicationContext();
            ContentResolver resolver = context.getContentResolver();
            ContentValues values = new ContentValues();
            values.put(MediaStore.MediaColumns.DISPLAY_NAME, "source-" + UUID.randomUUID() + ".zip");
            values.put(MediaStore.MediaColumns.MIME_TYPE, "application/zip");
            values.put(MediaStore.MediaColumns.IS_PENDING, 1);
            Uri uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
            assertNotNull(uri);
            try {
                StagedDownload.save(context.getCacheDir(), size, digest,
                        out -> client.downloadFile(name, out), () -> resolver.openOutputStream(uri, "wt"), () -> false);
                try (InputStream in = resolver.openInputStream(uri)) {
                    StagedDownload.verifySaved(in, size, digest, () -> false);
                }
                assertTrue(client.reportSourceReceipt(receipt.getString("source_receipt"), digest, size));
                client.post("/v1/messages", new JSONObject().put("text", "/source_status mobile_demo"));
                JSONObject status = await(client, receipt.getLong("id"), "text", "أبلغ الهاتف");
                assertTrue(status.getString("text").contains("تأكيد التسليم"));
            } finally {
                resolver.delete(uri, null, null);
            }
        } finally {
            client.close();
        }
    }
}
