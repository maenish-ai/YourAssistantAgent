package ai.maenish.yourassistant;

import android.content.Context;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import java.util.UUID;

import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=28)
public class PendingDesktopTextTest {
    @Test public void operationPersistsAcrossInstancesAndStaysScopedToPairing() throws Exception {
        Context context = RuntimeEnvironment.getApplication();
        String token = "A".repeat(43);
        String operation = UUID.randomUUID().toString();
        PendingDesktopText first = new PendingDesktopText(context, "https://example.invalid", token);
        assertTrue(first.reserve(operation));

        PendingDesktopText restored = new PendingDesktopText(context, "https://example.invalid", token);
        assertEquals(operation, restored.pending());
        assertFalse(restored.reserve(UUID.randomUUID().toString()));
        assertFalse(restored.clear(UUID.randomUUID().toString()));
        assertNull(new PendingDesktopText(context, "https://example.invalid", "B".repeat(43)).pending());
        assertNull(new PendingDesktopText(context, "https://other.invalid", token).pending());
        var metadata = context.getSharedPreferences("desktop_text_pending", Context.MODE_PRIVATE).getAll();
        assertEquals(1, metadata.size());
        assertFalse(metadata.toString().contains(token));
        assertFalse(metadata.toString().contains("https://"));
        assertTrue(restored.clear(operation));
        assertNull(first.pending());
    }
}
