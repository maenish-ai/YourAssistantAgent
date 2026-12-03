package ai.maenish.yourassistant;

import org.json.JSONObject;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Arrays;
import java.util.function.BooleanSupplier;

/** A bounded microphone clip submitted as an ordered encrypted relay preview. */
final class RelayAudioPreview {
    static final int CHUNK = 48 * 1024;
    private static final long PLAYBACK_TIMEOUT_NANOS = 24_000_000_000L;

    interface Exchange {
        JSONObject call(String operation, JSONObject arguments) throws Exception;
    }

    private RelayAudioPreview() {}

    static void run(ApiClient.LiveAudioWriter writer, Exchange exchange, Exchange stop,
                    BooleanSupplier cancelled, Runnable submitting) throws Exception {
        byte[] pcm = new byte[LiveMicrophone.BYTES];
        String stream = null;
        boolean completed = false;
        try {
            FixedCapture capture = new FixedCapture(pcm);
            checkCancelled(cancelled);
            writer.write(capture);
            checkCancelled(cancelled);
            if (capture.written != pcm.length) throw new IOException("Incomplete audio preview");
            submitting.run();
            checkCancelled(cancelled);
            JSONObject begin = requireAccepted(exchange.call("audio_begin", new JSONObject().put("length", pcm.length)));
            String identifier = begin.getString("stream");
            if (!identifier.matches("[A-Za-z0-9_-]{8,128}")) throw new IOException("Invalid audio stream");
            stream = identifier;
            for (int offset = 0; offset < pcm.length; offset += CHUNK) {
                checkCancelled(cancelled);
                byte[] chunk = Arrays.copyOfRange(pcm, offset, Math.min(offset + CHUNK, pcm.length));
                try {
                    requireAccepted(exchange.call("audio_append", new JSONObject().put("stream", stream)
                            .put("offset", offset).put("body", RelayCrypto.encode(chunk))));
                } finally {
                    Arrays.fill(chunk, (byte) 0);
                }
            }
            checkCancelled(cancelled);
            JSONObject target = new JSONObject().put("stream", stream);
            requireAccepted(exchange.call("audio_finish", target));
            long deadline = System.nanoTime() + PLAYBACK_TIMEOUT_NANOS;
            while (System.nanoTime() < deadline) {
                checkCancelled(cancelled);
                String state = requireAccepted(exchange.call("audio_status", target)).optString("state");
                if ("done".equals(state)) {
                    completed = true;
                    return;
                }
                if (!"queued".equals(state) && !"playing".equals(state) && !"receiving".equals(state)) {
                    throw new ApiClient.ApiException("لم تكتمل معاينة الصوت على Windows. افحص جهاز الإخراج واتصال الربط.");
                }
                Thread.sleep(400);
            }
            throw new ApiClient.ApiException("لم يتأكد انتهاء معاينة الصوت. افحص الكمبيوتر قبل إعادة الطلب.");
        } finally {
            Arrays.fill(pcm, (byte) 0);
            if (!completed && stream != null) {
                try {
                    stop.call("audio_stop", new JSONObject().put("stream", stream));
                } catch (Exception ignored) {
                    // Cancellation is best effort once a request is remote.
                }
            }
        }
    }

    private static void checkCancelled(BooleanSupplier cancelled) throws IOException {
        if (cancelled.getAsBoolean() || Thread.currentThread().isInterrupted()) throw new IOException("Audio preview cancelled");
    }

    private static JSONObject requireAccepted(JSONObject result) throws IOException {
        if (!result.optBoolean("ok")) throw new IOException("Relay did not accept audio operation");
        return result;
    }

    private static final class FixedCapture extends OutputStream {
        private final byte[] pcm;
        private int written;

        FixedCapture(byte[] pcm) { this.pcm = pcm; }

        @Override public void write(int value) throws IOException {
            if (written >= pcm.length) throw new IOException("Audio preview exceeds size limit");
            pcm[written++] = (byte) value;
        }

        @Override public void write(byte[] bytes, int offset, int count) throws IOException {
            if (count > pcm.length - written) throw new IOException("Audio preview exceeds size limit");
            System.arraycopy(bytes, offset, pcm, written, count);
            written += count;
        }
    }
}
