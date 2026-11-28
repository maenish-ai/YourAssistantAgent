package ai.maenish.yourassistant;

import android.content.Context;
import android.content.SharedPreferences;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.UUID;

/** Holds only an unresolved operation ID, scoped to the exact saved pairing. */
final class PendingDesktopText {
    private static final Object LOCK = new Object();
    private final SharedPreferences preferences;
    private final String scope;

    PendingDesktopText(Context context, String origin, String token) throws Exception {
        preferences = context.getSharedPreferences("desktop_text_pending", Context.MODE_PRIVATE);
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        digest.update(origin.getBytes(StandardCharsets.UTF_8));
        digest.update((byte) 0);
        scope = RelayCrypto.hex(digest.digest(token.getBytes(StandardCharsets.UTF_8)));
    }

    String pending() {
        return preferences.getString(scope, null);
    }

    boolean reserve(String operation) {
        if (!UUID.fromString(operation).toString().equals(operation)) return false;
        synchronized (LOCK) {
            return pending() == null && preferences.edit().putString(scope, operation).commit();
        }
    }

    boolean clear(String operation) {
        synchronized (LOCK) {
            String current = pending();
            return current == null || (current.equals(operation) && preferences.edit().remove(scope).commit());
        }
    }
}
