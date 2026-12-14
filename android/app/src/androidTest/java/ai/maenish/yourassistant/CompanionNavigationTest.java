package ai.maenish.yourassistant;

import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;

import java.util.function.Predicate;

import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

@RunWith(AndroidJUnit4.class)
public class CompanionNavigationTest {
    private static final String CHAT = "المحادثة";
    private static final String COMPUTER = "الكمبيوتر";
    private static final String SETTINGS = "الإعدادات";

    // All pages remain mounted. Ignore controls beneath hidden ancestors.
    private static TextView findShown(View root, String text) {
        return findShown(root, field -> text.contentEquals(field.getText()));
    }

    private static EditText input(View root, String hint) {
        TextView field = findShown(root, view -> view instanceof EditText && android.text.TextUtils.equals(hint, view.getHint()));
        assertNotNull(hint, field);
        return (EditText) field;
    }

    private static TextView findShown(View view, Predicate<TextView> matches) {
        if (!view.isShown()) return null;
        if (view instanceof TextView && matches.test((TextView) view)) {
            return (TextView) view;
        }
        if (view instanceof ViewGroup) {
            ViewGroup group = (ViewGroup) view;
            for (int i = 0; i < group.getChildCount(); i++) {
                TextView match = findShown(group.getChildAt(i), matches);
                if (match != null) return match;
            }
        }
        return null;
    }

    private static TextView shown(View root, String text) {
        TextView match = findShown(root, text);
        assertNotNull(text, match);
        return match;
    }

    private static void click(View root, String text) {
        TextView button = shown(root, text);
        assertTrue(text, button.isEnabled());
        assertTrue(text, button.performClick());
    }

    private static void checkPage(View root, String current) {
        shown(root, "غير مقترن • افتح الإعدادات لربط الكمبيوتر.");
        for (String name : new String[]{CHAT, COMPUTER, SETTINGS}) {
            TextView tab = shown(root, name);
            boolean selected = name.equals(current);
            assertEquals(name, selected, tab.isSelected());
            assertEquals(name + (selected ? "، الصفحة الحالية" : ""), tab.getContentDescription());
        }
        assertEquals(CHAT.equals(current), findShown(root, "إرسال") != null);
        assertEquals(COMPUTER.equals(current), findShown(root, "الكمبيوتر والملفات") != null);
        assertEquals(SETTINGS.equals(current), findShown(root, "الإعدادات والاتصال") != null);
    }

    @Test
    public void unpairedNavigationRestoresSettingsAndCollapsesPairingFields() {
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            scenario.onActivity(activity -> {
                View root = activity.findViewById(android.R.id.content);
                checkPage(root, CHAT);
                assertFalse(shown(root, "إرسال").isEnabled());
                assertFalse(shown(root, "🎙 إملاء صوتي").isEnabled());

                click(root, COMPUTER);
                checkPage(root, COMPUTER);
                assertFalse(shown(root, "سطح المكتب").isEnabled());
                assertFalse(shown(root, "الملفات").isEnabled());
                assertFalse(shown(root, "طلب مهمة على الكمبيوتر").isEnabled());

                click(root, SETTINGS);
                checkPage(root, SETTINGS);
                assertFalse(shown(root, "قطع الاتصال").isEnabled());
                assertNull(findShown(root, "حفظ واتصال"));
                click(root, "إعدادات الربط");
                shown(root, "حفظ واتصال");
                assertFalse(shown(root, "تشخيص الاتصال").isEnabled());
            });

            scenario.recreate();
            scenario.onActivity(activity -> {
                View root = activity.findViewById(android.R.id.content);
                checkPage(root, SETTINGS);
                assertFalse(shown(root, "قطع الاتصال").isEnabled());
                assertNull(findShown(root, "حفظ واتصال"));
                click(root, CHAT);
                checkPage(root, CHAT);
                assertFalse(shown(root, "إرسال").isEnabled());
            });
        }
    }

    @Test
    public void pairingDraftIsBoundToEndpointAndDiscardedOnRecreation() {
        String addressHint = "عنوان HTTPS — إعداد متقدم";
        String tokenHint = "مفتاح الاقتران — إعداد متقدم";
        try (ActivityScenario<MainActivity> scenario = ActivityScenario.launch(MainActivity.class)) {
            scenario.onActivity(activity -> {
                View root = activity.findViewById(android.R.id.content);
                click(root, SETTINGS);
                click(root, "إعدادات الربط");
                EditText address = input(root, addressHint);
                EditText token = input(root, tokenHint);
                assertEquals(0, address.length());
                assertEquals(0, token.length());
                address.setText("https://first.invalid");
                token.setText("synthetic-first-token");
                assertTrue(token.length() > 0);
                address.setText("https://second.invalid");
                assertEquals(0, token.length());
                token.setText("synthetic-second-token");
                assertTrue(token.length() > 0);
                assertFalse(shown(root, "قطع الاتصال").isEnabled());
            });

            scenario.recreate();
            scenario.onActivity(activity -> {
                View root = activity.findViewById(android.R.id.content);
                checkPage(root, SETTINGS);
                click(root, "إعدادات الربط");
                assertEquals(0, input(root, addressHint).length());
                assertEquals(0, input(root, tokenHint).length());
                assertFalse(shown(root, "قطع الاتصال").isEnabled());
            });
        }
    }
}
