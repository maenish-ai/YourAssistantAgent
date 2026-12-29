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
    private ApiClient fixtureClient() throws Exception {
        String pin = InstrumentationRegistry.getArguments().getString("yaaDownloadFingerprint");
        assertTrue("Missing fixture pin", pin != null && pin.matches("[0-9a-fA-F]{64}"));
        HomeProfile profile = new HomeProfile(new JSONObject().put("cert_sha256", pin)
                .put("urls", new JSONArray().put("https://127.0.0.1:18448")));
        String token = new String(new char[43]).replace('\0', 'F');
        return new ApiClient(profile.encode(), token);
    }

    @Test
    public void changedReviewedContentNeverReachesDestination() throws Exception {
        ApiClient client = fixtureClient();
        try {
            JSONObject item = client.files("").getJSONArray("entries").getJSONObject(0);
            String path = item.getString("path");
            try {
                StagedDownload.save(androidx.test.core.app.ApplicationProvider.getApplicationContext().getCacheDir(),
                        item.getLong("size"), new String(new char[64]).replace('\0', '0'),
                        output -> client.downloadFile(path, output),
                        () -> { throw new AssertionError("Opened destination on mismatch"); }, () -> false);
                fail("Accepted a different digest");
            } catch (ApiClient.ApiException expected) {
                assertTrue(expected.getMessage().contains("محتوى الأرشيف"));
            }
        } finally {
            client.close();
        }
    }

    @Test
    public void interruptedDownloadKeepsDestinationClosed() throws Exception {
        ApiClient client = fixtureClient();
        try {
            long size = client.files("").getJSONArray("entries").getJSONObject(0).getLong("size");
            long[] received = {0};
            boolean[] opened = {false};
            client.progress((done, total) -> received[0] = done);
            try {
                StagedDownload.save(androidx.test.core.app.ApplicationProvider.getApplicationContext().getCacheDir(),
                        size, output -> client.downloadFile("interrupted.bin", output),
                        () -> {
                            opened[0] = true;
                            return new ByteArrayOutputStream();
                        }, () -> false);
                fail("Truncated download unexpectedly succeeded");
            } catch (ApiClient.ApiException expected) {
                assertTrue("No partial payload received", received[0] > 0 && received[0] < size);
                assertFalse("Destination opened during failed transfer", opened[0]);
            }
            ByteArrayOutputStream retry = new ByteArrayOutputStream();
            client.downloadFile("تقرير + notes.txt", retry);
            assertEquals(size, retry.size());
        } finally {
            client.close();
        }
    }

    @Test
    public void downloadMatchesListedFile() throws Exception {
        ApiClient client = fixtureClient();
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
                    item.getLong("size"), RelayCrypto.hex(java.security.MessageDigest.getInstance("SHA-256")
                            .digest(expected.toByteArray())), output -> client.downloadFile(path, output),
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
