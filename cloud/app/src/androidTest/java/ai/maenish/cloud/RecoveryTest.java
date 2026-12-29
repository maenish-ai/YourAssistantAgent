package ai.maenish.cloud;

import androidx.test.core.app.ActivityScenario;
import org.junit.Test;
import static org.junit.Assert.*;

public class RecoveryTest {
    @Test public void reopen() throws Exception {
        try (ActivityScenario<MainActivity> app = ActivityScenario.launch(MainActivity.class)) {
            app.onActivity(a -> {
                a.host.setText("http://127.0.0.1:8787");
                a.token.setText("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
                a.prompt.setText("قائمة خبز، حليب");
                a.send.performClick();
                assertFalse(a.send.isEnabled());
            });
        }
        try (ActivityScenario<MainActivity> app = ActivityScenario.launch(MainActivity.class)) {
            String[] reply = {""};
            for (int i=0; i<40; i++) {
                app.onActivity(a -> reply[0] = a.result.getText().toString());
                if (reply[0].contains("☐ حليب")) break;
                Thread.sleep(500);
            }
            assertEquals("قائمة خبز، حليب\n\n☐ خبز\n☐ حليب", reply[0]);
            app.onActivity(a -> {
                a.host.setText("https://example.org");
                assertEquals("", a.token.getText().toString());
            });
        }
    }
}
