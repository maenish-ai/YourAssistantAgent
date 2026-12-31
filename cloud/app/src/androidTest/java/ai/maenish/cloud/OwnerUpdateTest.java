package ai.maenish.cloud;

import android.content.Context;
import androidx.test.platform.app.InstrumentationRegistry;
import org.json.JSONObject;
import org.junit.Test;
import static org.junit.Assert.*;

public class OwnerUpdateTest {
    private Context app() {
        Context context=InstrumentationRegistry.getInstrumentation().getTargetContext();
        assertEquals("ai.maenish.cloud.owner",context.getPackageName());
        return context;
    }

    @Test public void saveBeforeUpdate() throws Exception {
        Context context=app();
        int version=context.getPackageManager().getPackageInfo(context.getPackageName(),0).versionCode;
        new Store(context).save(new JSONObject().put("version",version).put("prompt","مسودة اختبار التحديث"));
    }

    @Test public void readAfterUpdate() throws Exception {
        Context context=app();
        assertEquals(0,context.getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE);
        JSONObject saved=new Store(context).load();
        assertNotNull(saved);
        assertEquals("مسودة اختبار التحديث",saved.getString("prompt"));
        assertTrue(context.getPackageManager().getPackageInfo(context.getPackageName(),0).versionCode>saved.getInt("version"));
    }
}
