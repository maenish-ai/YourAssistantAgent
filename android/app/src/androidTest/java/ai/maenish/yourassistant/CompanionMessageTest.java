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
public class CompanionMessageTest {
    private static final String MESSAGE = "Android test • اختبار";
    private static final String REPLY = "المساعد\nتم الاستلام • Desktop received";
    private static final String COMPOSER = "اكتب رسالتك…";
    private static final String TOKEN = new String(new char[43]).replace('\0', 'B');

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

    private static int countReplies(View view) {
        if (!view.isShown()) return 0;
        if (view instanceof TextView && REPLY.contentEquals(((TextView) view).getText())) return 1;
        int count = 0;
        if (view instanceof ViewGroup) {
            ViewGroup children = (ViewGroup) view;
            for (int i = 0; i < children.getChildCount(); i++) {
                count += countReplies(children.getChildAt(i));
            }
        }
        return count;
    }

    private static void await(ActivityScenario<MainActivity> screen, boolean expectReply) {
        long deadline = SystemClock.elapsedRealtime() + 20000;
        long firstSeen = 0;
        AtomicBoolean ready = new AtomicBoolean();
        do {
            screen.onActivity(activity -> {
                int copies = countReplies(activity.findViewById(android.R.id.content));
                assertTrue("Unexpected or repeated reply", copies <= (expectReply ? 1 : 0));
                ready.set(shown(activity, "إرسال").isEnabled() && (!expectReply || copies == 1));
            });
            if (ready.get()) {
                if (!expectReply) return;
                if (firstSeen == 0) firstSeen = SystemClock.elapsedRealtime();
                // Keep observing through another two-second event polling interval.
                if (SystemClock.elapsedRealtime() - firstSeen >= 2600) return;
            } else {
                firstSeen = 0;
            }
            SystemClock.sleep(100);
        } while (SystemClock.elapsedRealtime() < deadline);
        fail(expectReply ? "Timed out waiting for one reply" : "Timed out waiting for pairing");
    }

    @Test
    public void bilingualMessageRoundTrip() throws Exception {
        Context context = ApplicationProvider.getApplicationContext();
        SecureStore store = new SecureStore(context);
        assertTrue("Requires an unpaired profile", store.url().isEmpty() && store.token().isEmpty());
        boolean previousAuto = store.autoConnect();
        String pin = InstrumentationRegistry.getArguments().getString("yaaMessageFingerprint");
        assertTrue("Missing fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));
        String address = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18444"))).encode();

        try (ActivityScenario<MainActivity> screen = ActivityScenario.launch(MainActivity.class)) {
            screen.onActivity(activity -> {
                click(activity, "الإعدادات");
                click(activity, "إعدادات الربط");
                ((EditText) shown(activity, "عنوان HTTPS — إعداد متقدم")).setText(address);
                ((EditText) shown(activity, "مفتاح الاقتران — إعداد متقدم")).setText(TOKEN);
                click(activity, "حفظ واتصال");
                click(activity, "المحادثة");
            });
            await(screen, false);
            assertTrue(address.equals(store.url()) && TOKEN.equals(store.token()) && store.autoConnect());
            screen.onActivity(activity -> {
                ((EditText) shown(activity, COMPOSER)).setText(MESSAGE);
                click(activity, "إرسال");
            });
            await(screen, true);
            screen.onActivity(activity -> {
                assertEquals(0, shown(activity, COMPOSER).length());
                shown(activity, "أنت • وصل الطلب للكمبيوتر\n" + MESSAGE);
            });

            screen.recreate();
            await(screen, true);
        } finally {
            if (address.equals(store.url()) && TOKEN.equals(store.token())) {
                store.clear();
                if (!previousAuto) store.autoConnect(false);
            }
        }
    }
}
