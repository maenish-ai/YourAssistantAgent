package ai.maenish.yourassistant;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import java.io.IOException;
import java.io.OutputStream;
import java.util.Arrays;
import java.util.function.BooleanSupplier;

final class LiveMicrophone {
    private static final int RATE = 48000;
    static final int BYTES = RATE * 2 * 10;
    private static final long CAPTURE_LIMIT_NS = 12_000_000_000L;
    private static final long NO_AUDIO_LIMIT_NS = 2_000_000_000L;

    private LiveMicrophone() {}

    static void capture(Context context, OutputStream output, BooleanSupplier stopped) throws IOException {
        checkCancelled(stopped);
        int minimum = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        if (minimum <= 0) throw new IOException("Audio format unavailable");
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            throw new IOException("Microphone permission unavailable");
        }
        AudioRecord recorder = new AudioRecord(MediaRecorder.AudioSource.MIC, RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(3840, minimum));
        byte[] buffer = new byte[1920];
        try {
            if (recorder.getState() != AudioRecord.STATE_INITIALIZED) {
                throw new IOException("Microphone unavailable");
            }
            checkCancelled(stopped);
            recorder.startRecording();
            long started = System.nanoTime();
            long lastAudio = started;
            for (int remaining = BYTES; remaining > 0; ) {
                checkCancelled(stopped);
                long now = System.nanoTime();
                if (now - started >= CAPTURE_LIMIT_NS || now - lastAudio >= NO_AUDIO_LIMIT_NS) {
                    throw new IOException("Microphone capture timed out");
                }
                int read = recorder.read(buffer, 0, Math.min(buffer.length, remaining), AudioRecord.READ_NON_BLOCKING);
                checkCancelled(stopped);
                if (read < 0) throw new IOException("Microphone read failed");
                if (read == 0) {
                    try {
                        Thread.sleep(8);
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        throw new IOException("Capture stopped", e);
                    }
                    continue;
                }
                lastAudio = System.nanoTime();
                output.write(buffer, 0, read);
                output.flush();
                remaining -= read;
            }
        } finally {
            Arrays.fill(buffer, (byte) 0);
            try {
                if (recorder.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) recorder.stop();
            } finally {
                recorder.release();
            }
        }
    }

    private static void checkCancelled(BooleanSupplier stopped) throws IOException {
        if (stopped.getAsBoolean() || Thread.currentThread().isInterrupted()) throw new IOException("Capture stopped");
    }
}
