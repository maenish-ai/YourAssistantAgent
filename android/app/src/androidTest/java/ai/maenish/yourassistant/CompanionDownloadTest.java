package ai.maenish.yourassistant;

import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;

import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class CompanionDownloadTest {
    @Test
    public void downloadMatchesListedFile() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaDownloadFingerprint");
        assertTrue("Missing fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));
        HomeProfile profile = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18448")));
        String token = new String(new char[43]).replace('\0', 'F');
        ApiClient client = new ApiClient(profile.encode(), token);
        try {
            JSONArray entries = client.files("").getJSONArray("entries");
            assertEquals(1, entries.length());
            JSONObject item = entries.getJSONObject(0);
            assertFalse(item.getBoolean("directory"));
            assertTrue("Unexpected filename", "تقرير + notes.txt".equals(item.getString("name")));

            byte[] line = "Hello • مرحبا\n".getBytes(StandardCharsets.UTF_8);
            ByteArrayOutputStream expected = new ByteArrayOutputStream();
            for (int i = 0; i < 8192; i++) expected.write(line);
            assertEquals(expected.size(), item.getLong("size"));

            ByteArrayOutputStream downloaded = new ByteArrayOutputStream();
            String path = item.getString("path");
            StagedDownload.save(androidx.test.core.app.ApplicationProvider.getApplicationContext().getCacheDir(),
                    item.getLong("size"), output -> client.downloadFile(path, output),
                    () -> downloaded, () -> false);
            assertEquals(item.getLong("size"), downloaded.size());
            assertArrayEquals(expected.toByteArray(), downloaded.toByteArray());

            ByteArrayOutputStream missing = new ByteArrayOutputStream();
            try {
                client.downloadFile("missing.txt", missing);
                fail("Missing download unexpectedly succeeded");
            } catch (ApiClient.ApiException error) {
                assertTrue("Expected file rejection", error.status == 400 || error.status == 404);
            }
            assertEquals(0, missing.size());
        } finally {
            client.close();
        }
    }
}
