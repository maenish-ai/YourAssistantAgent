package ai.maenish.yourassistant;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import static org.junit.Assert.*;

public class StagedDownloadTest {
    @Rule public final TemporaryFolder cache = new TemporaryFolder();

    private static final StagedDownload.Destination UNTOUCHED = () -> {
        throw new AssertionError("Destination opened before transfer verification");
    };

    @Test public void brokenTransportNeverOpensProvider() {
        assertThrows(ApiClient.ApiException.class, () -> StagedDownload.save(cache.getRoot(), 2, out -> {
            out.write(1);
            throw new ApiClient.ApiException("interrupted");
        }, UNTOUCHED, () -> false));
        assertEquals(0, cache.getRoot().list().length);
    }

    @Test public void changedSizeNeverOpensProvider() {
        for (long listed : new long[]{0, 2}) {
            assertThrows(ApiClient.ApiException.class, () -> StagedDownload.save(cache.getRoot(), listed,
                    out -> out.write(1), UNTOUCHED, () -> false));
        }
        assertEquals(0, cache.getRoot().list().length);
    }

    @Test public void cancellationAfterDownloadLeavesProviderUntouched() {
        boolean[] cancelled = {false};
        assertThrows(IOException.class, () -> StagedDownload.save(cache.getRoot(), -1, out -> {
            out.write(1);
            cancelled[0] = true;
        }, UNTOUCHED, () -> cancelled[0]));
        assertEquals(0, cache.getRoot().list().length);
    }

    @Test public void closeFailureDoesNotReportSuccess() {
        assertThrows(IOException.class, () -> StagedDownload.save(cache.getRoot(), 1, out -> out.write(1),
                () -> new ByteArrayOutputStream() {
                    @Override public void close() throws IOException { throw new IOException("Full"); }
                }, () -> false));
        assertEquals(0, cache.getRoot().list().length);
    }

    @Test public void verifiedBytesReachDestinationIncludingEmptyDocument() throws Exception {
        for (int size : new int[]{0, 1, 131075}) {
            byte[] data = new byte[size];
            new java.util.Random(1).nextBytes(data);
            ByteArrayOutputStream destination = new ByteArrayOutputStream();
            StagedDownload.save(cache.getRoot(), size, out -> out.write(data), () -> destination, () -> false);
            assertArrayEquals(data, destination.toByteArray());
            assertEquals(0, cache.getRoot().list().length);
        }
    }
}
