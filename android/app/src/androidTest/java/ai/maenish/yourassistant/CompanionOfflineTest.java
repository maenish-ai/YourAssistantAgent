package ai.maenish.yourassistant;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.TextView;

import androidx.test.core.app.ActivityScenario;
import androidx.test.core.app.ApplicationProvider;
import androidx.test.ext.junit.runners.AndroidJUnit4;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class CompanionOfflineTest {
    private static final String OFFLINE = "ارجع للمحادثة واضبط الاتصال أولاً.";
    private static final String DRAFT = "مسودة عربية 123\nLocal draft";
    private Context context;

    @Before public void requireUnpairedProfile() {
        context = ApplicationProvider.getApplicationContext();
        // Both activities try to connect on launch. Never open them with a saved endpoint.
        assertTrue("Use a fresh unpaired profile", new SecureStore(context).url().isEmpty());
    }

    private static TextView find(View view, String label) {
        if (view instanceof TextView) {
            TextView text = (TextView) view;
            if (label.contentEquals(text.getText()) || (text.getHint() != null && label.contentEquals(text.getHint()))) return text;
        }
        if (view instanceof ViewGroup) {
            ViewGroup children = (ViewGroup) view;
            for (int i = 0; i < children.getChildCount(); i++) {
                TextView match = find(children.getChildAt(i), label);
                if (match != null) return match;
            }
        }
        return null;
    }

    private static TextView shown(Activity activity, String label) {
        TextView text = find(activity.findViewById(android.R.id.content), label);
        assertNotNull(label, text);
        assertTrue(label, text.isShown());
        return text;
    }

    private static EditText expandDraft(DesktopActivity activity) {
        shown(activity, OFFLINE);
        assertFalse(shown(activity, "اختيار نافذة").isEnabled());
        assertTrue(shown(activity, "اكتب على الكمبيوتر").performClick());
        for (String label : new String[]{"الملفات", "تأكيد الحقل", "إدخال النص", "ChatGPT"}) {
            assertFalse(label, shown(activity, label).isEnabled());
        }
        return (EditText) shown(activity, "اكتب أو أملي النص هنا…");
    }

    @Test public void desktopKeepsLocalDraftAndDisabledCapabilitiesAcrossRecreation() {
        Intent intent = new Intent(context, DesktopActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                .putExtra(DesktopActivity.DESKTOP_TEXT_ALLOWED, false)
                .putExtra(DesktopActivity.WINDOW_CONTROL_ALLOWED, false)
                .putExtra(DesktopActivity.FILES_ALLOWED, false);
        try (ActivityScenario<DesktopActivity> screen = ActivityScenario.launch(intent)) {
            screen.onActivity(activity -> {
                EditText draft = expandDraft(activity);
                draft.setText(DRAFT);
                assertTrue(shown(activity, "اكتب على الكمبيوتر").performClick());
                assertFalse(draft.isShown());
            });
            screen.recreate();
            screen.onActivity(activity -> {
                assertEquals(DRAFT, expandDraft(activity).getText().toString());
                assertTrue(shown(activity, "سحب / نقر").performClick());
                shown(activity, "وضع سحب العناصر مفعّل");
                assertTrue(shown(activity, "سحب / نقر").performClick());
                shown(activity, "وضع النقر مفعّل");
            });
        }
    }

    @Test public void filesRefreshAndParentNavigationStayOffline() {
        try (ActivityScenario<FilesActivity> screen = ActivityScenario.launch(FilesActivity.class)) {
            screen.onActivity(activity -> {
                shown(activity, OFFLINE);
                for (String label : new String[]{"تحديث", "↑ رجوع"}) {
                    assertTrue(shown(activity, label).performClick());
                    shown(activity, OFFLINE);
                    assertFalse(activity.isFinishing());
                }
            });
            screen.recreate();
            screen.onActivity(activity -> {
                shown(activity, OFFLINE);
                assertTrue(shown(activity, "إلغاء النقل والرجوع").performClick());
                assertTrue(activity.isFinishing());
            });
        }
    }
}
