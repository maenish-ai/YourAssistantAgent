package ai.maenish.yourassistant;

import java.io.ByteArrayInputStream;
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

    @Test public void savedDocumentMustMatchSizeAndDigest() throws Exception {
        String digest = "4bf5122f344554c53bde2ebb8cd2b7e3d1600ad631c385a5d7cce23c7785459a";
        StagedDownload.verifySaved(new ByteArrayInputStream(new byte[]{1}), 1, digest, () -> false);
        for (byte[] wrong : new byte[][]{ {}, {2}, {1, 2} }) {
            assertThrows(IOException.class, () -> StagedDownload.verifySaved(
                    new ByteArrayInputStream(wrong), 1, digest, () -> false));
        }
        assertThrows(IOException.class, () -> StagedDownload.verifySaved(null, 1, digest, () -> false));
        ByteArrayInputStream large = new ByteArrayInputStream(new byte[100000]);
        assertThrows(IOException.class, () -> StagedDownload.verifySaved(large, 1, digest, () -> true));
        assertEquals(100000, large.available());
        assertThrows(IOException.class, () -> StagedDownload.verifySaved(large, 1, digest, () -> false));
        assertEquals(99998, large.available());
    }

    @Test public void brokenTransportNeverOpensProvider() {
        assertThrows(ApiClient.ApiException.class, () -> StagedDownload.save(cache.getRoot(), 2, out -> {
            out.write(1);
            throw new ApiClient.ApiException("interrupted");
        }, UNTOUCHED, () -> false));
        assertEquals(0, cache.getRoot().list().length);
    }

    @Test public void reviewedDigestRejectsSameSizeSubstitutionBeforeOpeningProvider() throws Exception {
        String digest = "4bf5122f344554c53bde2ebb8cd2b7e3d1600ad631c385a5d7cce23c7785459a";
        assertThrows(ApiClient.ApiException.class, () -> StagedDownload.save(cache.getRoot(), 1, digest,
                out -> out.write(2), UNTOUCHED, () -> false));
        ByteArrayOutputStream saved = new ByteArrayOutputStream();
        StagedDownload.save(cache.getRoot(), 1, digest, out -> out.write(1), () -> saved, () -> false);
        assertArrayEquals(new byte[]{1}, saved.toByteArray());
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
