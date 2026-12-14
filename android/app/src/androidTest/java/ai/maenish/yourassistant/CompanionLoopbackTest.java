package ai.maenish.yourassistant;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

/** Disposable HTTPS fixture forwarded to the emulator by adb reverse. */
@RunWith(AndroidJUnit4.class)
public class CompanionLoopbackTest {
    private static ApiClient client(String fingerprint) throws Exception {
        JSONObject code = new JSONObject()
                .put("urls", new JSONArray().put("https://127.0.0.1:18443"))
                .put("cert_sha256", fingerprint);
        String syntheticToken = new String(new char[43]).replace('\0', 'A');
        return new ApiClient(new HomeProfile(code).encode(), syntheticToken);
    }

    private static void expectLocalFailure(ApiClient client) {
        try {
            client.events(0);
            fail("Unexpected event response");
        } catch (ApiClient.ApiException expected) {
            assertTrue("Unexpected HTTP response", expected.status == -1);
        }
    }

    @Test
    public void pinnedEventsRecoverAfterDisconnect() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaFingerprint");
        assertTrue("Missing or invalid fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));

        ApiClient initial = client(pin);
        long cursor;
        try {
            JSONObject snapshot = initial.events(0);
            cursor = snapshot.optLong("cursor", -1);
            JSONArray events = snapshot.optJSONArray("events");
            assertTrue("Expected one event", cursor == 1 && events != null && events.length() == 1);
            JSONObject event = events.optJSONObject(0);
            assertTrue("Unexpected event", event != null && event.optLong("id", -1) == cursor
                    && "message".equals(event.optString("type"))
                    && "مرحبا من الكمبيوتر • Desktop ready".equals(event.optString("text")));
        } finally {
            initial.close();
        }
        expectLocalFailure(initial);

        String changedPin = (pin.startsWith("0") ? "1" : "0") + pin.substring(1);
        ApiClient mismatched = client(changedPin);
        try {
            expectLocalFailure(mismatched);
        } finally {
            mismatched.close();
        }

        ApiClient recovered = client(pin);
        try {
            try {
                recovered.events(503);
                fail("Expected temporary service failure");
            } catch (ApiClient.ApiException failure) {
                assertTrue("Lost transient HTTP status", failure.status == 503);
            }
            JSONObject update = recovered.events(cursor);
            JSONArray events = update.optJSONArray("events");
            assertTrue("Unexpected replay after reconnect", update.optLong("cursor", -1) == cursor
                    && events != null && events.length() == 0);
        } finally {
            recovered.close();
        }
    }
}
