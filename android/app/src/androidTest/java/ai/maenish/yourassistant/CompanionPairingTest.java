package ai.maenish.yourassistant;

import android.content.Context;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;

import androidx.test.core.app.ActivityScenario;
import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import java.util.concurrent.atomic.AtomicBoolean;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class CompanionPairingTest {
    private static final String DISCONNECT = "قطع الاتصال";
    private static final String TOKEN = new String(new char[43]).replace('\0', 'A');

    private static TextView find(View view, String label) {
        if (!view.isShown()) return null;
        if (view instanceof TextView) {
            TextView text = (TextView) view;
            if (label.contentEquals(text.getText()) ||
                    (text.getHint() != null && label.contentEquals(text.getHint()))) return text;
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView result = find(group.getChildAt(i), label);
                if (result != null) return result;
            }
        }
        return null;
    }

    private static TextView shown(MainActivity activity, String label) {
        TextView view = find(activity.findViewById(android.R.id.content), label);
        assertNotNull(label, view);
        return view;
    }

    private static void click(MainActivity activity, String label) {
        TextView button = shown(activity, label);
        assertTrue(label, button.isEnabled());
        assertTrue(label, button.performClick());
    }

    private static void awaitConnection(ActivityScenario<MainActivity> screen) {
        long deadline = SystemClock.elapsedRealtime() + 20000;
        AtomicBoolean ready = new AtomicBoolean();
        do {
            screen.onActivity(activity -> {
                View root = activity.findViewById(android.R.id.content);
                ready.set(find(root, "● متصل • اضغط تفعيل التحكم الكامل وعرض QR في برنامج Windows لإتاحة الشاشة والملفات والمساعد") != null
                        && shown(activity, DISCONNECT).isEnabled());
            });
            if (ready.get()) return;
            SystemClock.sleep(100); // Only the instrumentation thread waits.
        } while (SystemClock.elapsedRealtime() < deadline);
        fail("Timed out waiting for verified loopback pairing");
    }

    @Test
    public void verifiedPairingReconnectsUntilExplicitDisconnect() throws Exception {
        Context context = ApplicationProvider.getApplicationContext();
        SecureStore store = new SecureStore(context);
        assertTrue("Requires an unpaired profile", store.url().isEmpty() && store.token().isEmpty());
        boolean previousAuto = store.autoConnect();
        String pin = InstrumentationRegistry.getArguments().getString("yaaFingerprint");
        assertTrue("Missing fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));
        String address = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18443"))).encode();

        try (ActivityScenario<MainActivity> screen = ActivityScenario.launch(MainActivity.class)) {
            screen.onActivity(activity -> {
                click(activity, "الإعدادات");
                click(activity, "إعدادات الربط");
                ((EditText) shown(activity, "عنوان HTTPS — إعداد متقدم")).setText(address);
                ((EditText) shown(activity, "مفتاح الاقتران — إعداد متقدم")).setText(TOKEN);
                click(activity, "حفظ واتصال");
            });
            awaitConnection(screen);
            assertTrue(address.equals(store.url()) && TOKEN.equals(store.token()) && store.autoConnect());

            screen.recreate();
            awaitConnection(screen);
            screen.onActivity(activity -> {
                click(activity, DISCONNECT);
                assertFalse(shown(activity, DISCONNECT).isEnabled());
            });
            assertFalse(store.autoConnect());
            screen.recreate();
            screen.onActivity(activity -> {
                assertFalse(shown(activity, DISCONNECT).isEnabled());
                click(activity, "المحادثة");
                assertFalse(shown(activity, "إرسال").isEnabled());
            });
            assertFalse(store.autoConnect());
            assertTrue(address.equals(store.url()) && TOKEN.equals(store.token()));
        } finally {
            if (address.equals(store.url()) && TOKEN.equals(store.token())) {
                store.clear();
                if (!previousAuto) store.autoConnect(false);
            }
        }
    }
}
