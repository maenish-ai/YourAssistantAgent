package ai.maenish.yourassistant;

import android.content.Context;
import android.os.SystemClock;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import java.io.File;
import java.io.InputStream;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.nio.file.StandardCopyOption;
import java.util.UUID;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

@RunWith(AndroidJUnit4.class)
public class CompanionDictationTest {
    @Test
    public void dictationMatchesDesktopDigest() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaDictationFingerprint");
        assertTrue("Missing fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));
        HomeProfile profile = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18446")));
        Context context = ApplicationProvider.getApplicationContext();
        String dictationId = UUID.randomUUID().toString();
        File audio = File.createTempFile("companion-", ".m4a", context.getCacheDir());
        try {
            try (InputStream sample = InstrumentationRegistry.getInstrumentation()
                    .getContext().getAssets().open("silence.m4a")) {
                Files.copy(sample, audio.toPath(), StandardCopyOption.REPLACE_EXISTING);
            }
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(audio.toPath()));
            String expected = "sha256:" + RelayCrypto.hex(digest);
            ApiClient client = new ApiClient(profile.encode(), new String(new char[43]).replace('\0', 'D'));
            try {
                JSONObject initial = client.events(0);
                assertTrue("Expected a fresh dictation fixture", initial.getLong("cursor") == 0
                        && initial.getJSONArray("events").length() == 0);
                assertTrue("Missing dictation receipt", !client.dictation(audio, dictationId).optString("job_id").isEmpty());
                awaitDigest(client, dictationId, expected);
            } finally {
                client.close();
            }
        } finally {
            Files.deleteIfExists(audio.toPath());
        }
    }

    private static void awaitDigest(ApiClient client, String dictationId, String expected) throws Exception {
        long deadline = SystemClock.elapsedRealtime() + 15000;
        do {
            JSONObject result = client.events(0);
            JSONArray events = result.getJSONArray("events");
            if (events.length() != 0) {
                assertTrue("Unexpected dictation events", events.length() == 1 && result.getLong("cursor") == 1);
                JSONObject reply = events.getJSONObject(0);
                assertTrue("Desktop digest mismatch", reply.optLong("id") == 1
                        && "dictation".equals(reply.optString("type"))
                        && dictationId.equals(reply.optString("dictation_id"))
                        && expected.equals(reply.optString("dictation_text")));
                return;
            }
            SystemClock.sleep(150);
        } while (SystemClock.elapsedRealtime() < deadline);
        fail("Timed out waiting for the desktop dictation digest");
    }
}
