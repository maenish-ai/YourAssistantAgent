package ai.maenish.yourassistant;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import java.io.IOException;
import java.io.OutputStream;
import java.util.function.BooleanSupplier;

final class LiveMicrophone {
    private static final int RATE = 48000;
    static final int BYTES = RATE * 2 * 10;

    private LiveMicrophone() {}

    static void capture(Context context, OutputStream output, BooleanSupplier stopped) throws IOException {
        if (stopped.getAsBoolean()) throw new IOException("Capture stopped");
        int minimum = AudioRecord.getMinBufferSize(RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
        if (minimum <= 0) throw new IOException("Audio format unavailable");
        if (context.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            throw new IOException("Microphone permission unavailable");
        }
        AudioRecord recorder = new AudioRecord(MediaRecorder.AudioSource.MIC, RATE,
                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(3840, minimum));
        try {
            if (recorder.getState() != AudioRecord.STATE_INITIALIZED || stopped.getAsBoolean()) {
                throw new IOException("Microphone unavailable");
            }
            recorder.startRecording();
            byte[] buffer = new byte[1920];
            for (int remaining = BYTES; remaining > 0; ) {
                if (stopped.getAsBoolean()) throw new IOException("Capture stopped");
                int read = recorder.read(buffer, 0, Math.min(buffer.length, remaining), AudioRecord.READ_BLOCKING);
                if (read <= 0 || stopped.getAsBoolean()) throw new IOException("Capture stopped");
                output.write(buffer, 0, read);
                output.flush();
                remaining -= read;
            }
        } finally {
            try {
                if (recorder.getRecordingState() == AudioRecord.RECORDSTATE_RECORDING) recorder.stop();
            } finally {
                recorder.release();
            }
        }
    }
}
