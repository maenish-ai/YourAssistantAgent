package ai.maenish.yourassistant;

import android.content.Context;
import android.os.SystemClock;

import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import java.util.UUID;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

@RunWith(AndroidJUnit4.class)
public class CompanionDesktopTextTest {
    @Test
    public void pendingReceiptSurvivesReconnect() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaDesktopFingerprint");
        assertTrue("Missing fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));
        String origin = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18447"))).encode();
        String token = new String(new char[43]).replace('\0', 'E');
        Context context = ApplicationProvider.getApplicationContext();
        String operation = UUID.randomUUID().toString();
        PendingDesktopText original = new PendingDesktopText(context, origin, token);
        assertTrue("Requires an empty fixture scope", original.reserve(operation));
        try {
            ApiClient first = new ApiClient(origin, token);
            try {
                assertTrue(first.events(0).getJSONArray("events").length() == 0);
                first.post("/v1/desktop/text", new JSONObject()
                        .put("operation_id", operation).put("text", "Draft • مسودة")
                        .put("frame_id", "synthetic").put("chatgpt", true));
            } finally {
                first.close();
            }

            ApiClient recovered = new ApiClient(origin, token);
            try {
                PendingDesktopText restored = new PendingDesktopText(context, recovered.origin(), token);
                assertTrue(operation.equals(restored.pending()));
                assertFalse(restored.reserve(UUID.randomUUID().toString()));
                String identifier = restored.pending();
                assertTrue(operation.equals(identifier));
                awaitVerified(recovered, identifier);
                JSONObject snapshot = recovered.events(0);
                JSONArray events = snapshot.getJSONArray("events");
                assertTrue("Expected exactly one receipt", snapshot.getLong("cursor") == 1
                        && events.length() == 1
                        && "receipt-1".equals(events.getJSONObject(0).optString("text")));
                assertTrue(restored.clear(identifier));
                assertNull(original.pending());
                assertNull(new PendingDesktopText(context, origin, token).pending());
            } finally {
                recovered.close();
            }
        } finally {
            if (operation.equals(original.pending())) original.clear(operation);
        }
    }

    private static void awaitVerified(ApiClient client, String identifier) throws Exception {
        long deadline = SystemClock.elapsedRealtime() + 15000;
        do {
            String state = client.desktopTextStatus(identifier).optString("state");
            if ("verified".equals(state)) return;
            assertTrue("Unexpected desktop receipt state", "queued".equals(state) || "working".equals(state));
            SystemClock.sleep(150);
        } while (SystemClock.elapsedRealtime() < deadline);
        fail("Timed out waiting for desktop verification");
    }
}
