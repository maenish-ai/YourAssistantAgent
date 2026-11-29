package ai.maenish.yourassistant;

import android.Manifest;
import android.app.Application;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAudioRecord;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class LiveMicrophoneTest {
    private final Application context = RuntimeEnvironment.getApplication();

    @Before public void grantMicrophonePermission() {
        Shadows.shadowOf(context).grantPermissions(Manifest.permission.RECORD_AUDIO);
    }

    @After public void resetRecorder() {
        ShadowAudioRecord.clearSource();
    }

    @Test public void cancellationCanBeObservedWhenRecorderHasNoAudio() {
        AtomicBoolean stopped = new AtomicBoolean();
        ShadowAudioRecord.setSource(new ShadowAudioRecord.AudioRecordSource() {
            @Override public int readInByteArray(byte[] buffer, int offset, int size, boolean blocking) {
                assertFalse(blocking);
                stopped.set(true);
                return 0;
            }
        });

        ByteArrayOutputStream audio = new ByteArrayOutputStream();
        IOException error = assertThrows(IOException.class, () -> LiveMicrophone.capture(context, audio, stopped::get));
        assertEquals("Capture stopped", error.getMessage());
        assertTrue(stopped.get());
        assertEquals(0, audio.size());
    }

    @Test public void cancellationDuringReadDoesNotSendThoseBytesAndWipesTheBuffer() {
        AtomicBoolean stopped = new AtomicBoolean();
        AtomicReference<byte[]> captureBuffer = new AtomicReference<>();
        ShadowAudioRecord.setSource(new ShadowAudioRecord.AudioRecordSource() {
            @Override public int readInByteArray(byte[] buffer, int offset, int size, boolean blocking) {
                assertFalse(blocking);
                captureBuffer.set(buffer);
                buffer[offset] = 99;
                stopped.set(true);
                return 2;
            }
        });

        ByteArrayOutputStream audio = new ByteArrayOutputStream();
        IOException error = assertThrows(IOException.class, () -> LiveMicrophone.capture(context, audio, stopped::get));
        assertEquals("Capture stopped", error.getMessage());
        assertEquals(0, audio.size());
        assertEquals(0, captureBuffer.get()[0]);
    }
}
