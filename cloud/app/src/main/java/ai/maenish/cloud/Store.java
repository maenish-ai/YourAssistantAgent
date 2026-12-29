package ai.maenish.cloud;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import org.json.JSONObject;
import static java.nio.charset.StandardCharsets.UTF_8;

final class Store {
    private final SharedPreferences prefs;
    private final SecretKey key;
    Store(Context context) throws Exception {
        prefs = context.getSharedPreferences("cloud", 0);
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (!ks.containsAlias("session")) {
            KeyGenerator gen = KeyGenerator.getInstance("AES", "AndroidKeyStore");
            gen.init(new KeyGenParameterSpec.Builder("session",
                    KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes("GCM").setEncryptionPaddings("NoPadding").build());
            gen.generateKey();
        }
        key = (SecretKey) ks.getKey("session", null);
    }
    void save(JSONObject data) throws Exception {
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.ENCRYPT_MODE, key);
        byte[] encrypted = c.doFinal(data.toString().getBytes(UTF_8));
        if (!prefs.edit().putString("iv", Base64.encodeToString(c.getIV(), 2))
                .putString("data", Base64.encodeToString(encrypted, 2)).commit())
            throw new java.io.IOException();
    }
    JSONObject load() throws Exception {
        if (!prefs.contains("data")) return null;
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128,
                Base64.decode(prefs.getString("iv", ""), 2)));
        return new JSONObject(new String(c.doFinal(Base64.decode(prefs.getString("data",""), 2)), UTF_8));
    }
}
