package ai.maenish.yourassistant;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import static org.junit.Assert.assertThrows;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
public class DirectAudioReceiptTest {
    @Test public void requiresAnExactPlaybackByteCount() throws Exception {
        ApiClient.verifyLiveAudioReceipt("{\"received_bytes\":960000}", 960000);
        for (String body : new String[]{"{}", "bad", "{\"received_bytes\":2}", "{\"received_bytes\":\"960000\"}"}) {
            assertThrows(ApiClient.ApiException.class, () -> ApiClient.verifyLiveAudioReceipt(body, 960000));
        }
    }
}
