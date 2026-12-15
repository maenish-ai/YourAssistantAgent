package ai.maenish.yourassistant;

import android.content.Context;
import android.os.SystemClock;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

@RunWith(AndroidJUnit4.class)
public class CompanionZipTest {
    @Test
    public void zipUploadMatchesDesktopDigest() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaZipFingerprint");
        assertTrue("Missing fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));
        HomeProfile profile = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18445")));
        Context context = ApplicationProvider.getApplicationContext();
        File archive = File.createTempFile("companion-", ".zip", context.getCacheDir());
        try {
            try (ZipOutputStream zip = new ZipOutputStream(new FileOutputStream(archive))) {
                zip.putNextEntry(new ZipEntry("message.txt"));
                zip.write("Android upload • اختبار رفع ملف".getBytes(StandardCharsets.UTF_8));
                zip.closeEntry();
            }
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(archive.toPath()));
            String expected = "sha256:" + RelayCrypto.hex(digest);
            ApiClient client = new ApiClient(profile.encode(), new String(new char[43]).replace('\0', 'C'));
            try {
                JSONObject initial = client.events(0);
                assertTrue("Expected a fresh upload fixture", initial.getLong("cursor") == 0
                        && initial.getJSONArray("events").length() == 0);
                assertTrue("Missing upload receipt", !client.upload(archive).optString("job_id").isEmpty());
                awaitDigest(client, expected);
            } finally {
                client.close();
            }
        } finally {
            Files.deleteIfExists(archive.toPath());
        }
    }

    private static void awaitDigest(ApiClient client, String expected) throws Exception {
        long deadline = SystemClock.elapsedRealtime() + 15000;
        do {
            JSONObject result = client.events(0);
            JSONArray events = result.getJSONArray("events");
            if (events.length() != 0) {
                assertTrue("Unexpected upload events", events.length() == 1 && result.getLong("cursor") == 1);
                JSONObject reply = events.getJSONObject(0);
                assertTrue("Desktop digest mismatch", reply.optLong("id") == 1
                        && "message".equals(reply.optString("type"))
                        && expected.equals(reply.optString("text")));
                return;
            }
            SystemClock.sleep(150);
        } while (SystemClock.elapsedRealtime() < deadline);
        fail("Timed out waiting for the desktop upload digest");
    }
}
