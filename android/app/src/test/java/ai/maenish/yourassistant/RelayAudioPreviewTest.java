package ai.maenish.yourassistant;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.Arrays;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=28)
public class RelayAudioPreviewTest {
    @Test public void staggersRecordingAsBoundedOrderedChunksAndVerifiesPlayback() throws Exception {
        byte[] source = new byte[LiveMicrophone.BYTES];
        for (int index = 0; index < source.length; index++) source[index] = (byte) (index % 197);
        ByteArrayOutputStream received = new ByteArrayOutputStream();
        AtomicBoolean finished = new AtomicBoolean();
        AtomicInteger statuses = new AtomicInteger();
        AtomicInteger stage = new AtomicInteger();
        RelayAudioPreview.run(output -> {
            assertEquals(0, stage.get());
            output.write(source, 0, source.length);
            stage.incrementAndGet();
        }, (operation, args) -> {
            assertEquals(2, stage.get());
            JSONObject result = new JSONObject().put("ok", true);
            if ("audio_begin".equals(operation)) {
                assertEquals(source.length, args.getInt("length"));
                return result.put("stream", "preview-test");
            }
            assertEquals("preview-test", args.getString("stream"));
            switch (operation) {
                case "audio_append":
                    assertEquals(received.size(), args.getInt("offset"));
                    byte[] bytes = RelayCrypto.decode(args.getString("body"));
                    assertTrue(bytes.length > 0 && bytes.length <= RelayAudioPreview.CHUNK);
                    received.write(bytes);
                    return result;
                case "audio_finish":
                    assertArrayEquals(source, received.toByteArray());
                    assertFalse(finished.getAndSet(true));
                    return result;
                case "audio_status":
                    assertTrue(finished.get());
                    return result.put("state", statuses.incrementAndGet() == 1 ? "playing" : "done");
                default:
                    throw new AssertionError(operation);
            }
        }, (op, args) -> { throw new AssertionError(op); }, () -> false, stage::incrementAndGet);
        assertEquals(2, statuses.get());
    }

    @Test public void cancellationAfterPlaybackQueuedStopsRemotelyWithoutRetryingFinish() throws Exception {
        AtomicBoolean cancelled = new AtomicBoolean();
        AtomicInteger finished = new AtomicInteger();
        AtomicInteger stopped = new AtomicInteger();
        try {
            RelayAudioPreview.run(output -> output.write(new byte[LiveMicrophone.BYTES]), (operation, args) -> {
                JSONObject result = new JSONObject().put("ok", true);
                if ("audio_begin".equals(operation)) return result.put("stream", "preview-test");
                if ("audio_finish".equals(operation)) {
                    finished.incrementAndGet();
                    cancelled.set(true);
                }
                if ("audio_status".equals(operation)) throw new AssertionError("Cancelled playback polled");
                return result;
            }, (operation, args) -> {
                assertEquals("audio_stop", operation);
                assertEquals("preview-test", args.getString("stream"));
                stopped.incrementAndGet();
                return new JSONObject().put("ok", true);
            }, cancelled::get, () -> {});
            fail("Cancelled preview reported completion");
        } catch (IOException expected) {
            assertEquals(1, finished.get());
            assertEquals(1, stopped.get());
        }
    }

    @Test public void cancellationWhileOpeningUsesReturnedStreamIdForCleanup() throws Exception {
        AtomicBoolean cancelled = new AtomicBoolean();
        AtomicInteger stopped = new AtomicInteger();
        try {
            RelayAudioPreview.run(output -> output.write(new byte[LiveMicrophone.BYTES]), (operation, args) -> {
                assertEquals("audio_begin", operation);
                cancelled.set(true);
                return new JSONObject().put("ok", true).put("stream", "preview-test");
            }, (operation, args) -> {
                assertEquals("audio_stop", operation);
                assertEquals("preview-test", args.getString("stream"));
                stopped.incrementAndGet();
                return new JSONObject().put("ok", true);
            }, cancelled::get, () -> {});
            fail("Cancelled preview reported completion");
        } catch (IOException expected) {
            assertEquals(1, stopped.get());
        }
    }

    @Test public void cancellationAtSubmittingBoundaryDoesNotOpenRelayStream() throws Exception {
        AtomicBoolean cancelled = new AtomicBoolean();
        try {
            RelayAudioPreview.run(output -> output.write(new byte[LiveMicrophone.BYTES]),
                    (operation, args) -> { throw new AssertionError(operation); },
                    (operation, args) -> { throw new AssertionError(operation); },
                    cancelled::get, () -> cancelled.set(true));
            fail("Cancelled preview started an exchange");
        } catch (IOException expected) {
            assertEquals("Audio preview cancelled", expected.getMessage());
        }
    }

    @Test public void partialOrOversizeCaptureNeverOpensRemoteStream() throws Exception {
        for (int length : Arrays.asList(LiveMicrophone.BYTES - 2, LiveMicrophone.BYTES + 2)) {
            try {
                RelayAudioPreview.run(output -> output.write(new byte[length]),
                        (op, args) -> { throw new AssertionError("Opened stream for invalid capture"); },
                        (op, args) -> { throw new AssertionError(op); }, () -> false, () -> {});
                fail("Invalid recording length accepted");
            } catch (IOException expected) {
                assertNotNull(expected.getMessage());
            }
        }
    }
}
