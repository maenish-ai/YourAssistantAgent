package ai.maenish.cloud;

import androidx.test.core.app.ActivityScenario;
import org.junit.Test;
import static org.junit.Assert.*;

public class RecoveryTest {
    @Test public void localInvoice() throws Exception {
        android.content.res.AssetManager assets=androidx.test.platform.app.InstrumentationRegistry
                .getInstrumentation().getTargetContext().getAssets();
        byte[] bytes=MainActivity.invoiceZip(assets,"متجر الورد");
        try(java.util.zip.ZipInputStream zip=new java.util.zip.ZipInputStream(new java.io.ByteArrayInputStream(bytes))) {
            assertEquals("index.html",zip.getNextEntry().getName());
            String page=new String(Attachment.read(zip,-1),java.nio.charset.StandardCharsets.UTF_8);
            assertTrue(page.contains("<h1>متجر الورد</h1>") && page.contains("WebAssembly.instantiate"));
            assertEquals("calculator.wat",zip.getNextEntry().getName());
            assertEquals("tests.csv",zip.getNextEntry().getName());
            assertNull(zip.getNextEntry());
        }
        try { MainActivity.invoiceZip(assets,"<script>"); fail(); } catch(java.io.IOException expected) {}
    }

    @Test public void publicProbe() throws Exception {
        for (boolean github : new boolean[]{false,true}) {
            String source=github ? "GitHub" : "Wikipedia";
            String prefix=github ? "https://github.com/" : "https://ar.wikipedia.org/?curid=";
            try {
                Wiki.Results result=Wiki.search(github ? "video editor" : "عمان",github);
                assertTrue(result.count>0 && result.csv.toString().contains(prefix));
                android.util.Log.i("PublicProbe",source+" live CSV OK");
            } catch (java.io.IOException e) {
                android.util.Log.w("PublicProbe",source+" unavailable "+e.getClass().getSimpleName());
            }
        }
    }
    @Test public void reopen() throws Exception {
        Wiki.Results repos=Wiki.render("{\"items\": [{\"id\": 1, \"full_name\": \"demo/tool\", \"language\":\"C++\",\"pushed_at\":\"2025-01-02T05:30:00Z\", \"license\": {\"spdx_id\": \"MIT\"}, \"html_url\": \"https://invalid.example/\", \"description\": \"=1+1\"}, {\"id\": 2, \"full_name\": \"bad/..\"}, {\"id\": 3, \"full_name\": \"demo/other\", \"license\": null}, {\"id\": 4, \"full_name\": \"demo/hidden\", \"private\": true}, {\"id\": 5, \"full_name\": \"demo/old\", \"archived\": true}]}",true);
        assertEquals(2,repos.count);
        assertTrue(repos.csv.toString().contains("C++"));
        assertTrue(repos.csv.toString().contains("2025-01-02"));
        assertTrue(repos.csv.toString().contains("MIT"));
        assertTrue(repos.csv.toString().contains("'=1+1"));
        assertTrue(repos.text.toString().contains("غير محدد"));
        assertTrue(repos.text.toString().contains("https://github.com/demo/tool"));
        assertFalse(repos.text.toString().contains("invalid.example"));
        assertFalse(Wiki.githubUrl("a&x").contains("&x"));
        String fixture = "{'pages':[{'id':42,'title':'عمان','description':'مدينة'}]}";
        Wiki.Results hits=Wiki.render(fixture);
        android.text.SpannableStringBuilder wiki=hits.text;
        assertEquals("\ufeffالعنوان,الوصف,المصدر\r\n\"عمان\",\"مدينة\",\"https://ar.wikipedia.org/?curid=42\"\r\n",hits.csv.toString());
        assertEquals("\"'=1+2\"", Wiki.cell("\t\u200f=1+2"));
        assertEquals("\"أ,\"\"ب\"\" ج\"", Wiki.cell("أ,\"ب\"\nج"));
        assertTrue(wiki.toString().contains("عمان"));
        assertEquals("https://ar.wikipedia.org/?curid=42",
            wiki.getSpans(0,wiki.length(),android.text.style.URLSpan.class)[0].getURL());
        assertFalse(Wiki.url("a&x").contains("&x"));
        assertTrue(Wiki.render("{'pages':[]}").text.toString().contains("لم نجد"));
        try (ActivityScenario<MainActivity> app = ActivityScenario.launch(MainActivity.class)) {
            app.onActivity(a -> {
                a.prompt.setText("عمان");
                a.direct.performClick();
                assertTrue(a.confirmation.isShowing());
                a.confirmation.cancel();
                assertTrue(a.direct.isEnabled());
                a.search.performClick();
                assertTrue(a.confirmation.isShowing());
                a.confirmation.cancel();
                assertTrue(a.search.isEnabled());
                a.projects.performClick();
                assertTrue(a.confirmation.isShowing());
                a.confirmation.cancel();
                assertTrue(a.projects.isEnabled());
                a.prompt.setText("");
            });
            app.onActivity(a -> {
                a.demo.performClick();
                assertTrue(a.result.getText().toString().contains("☐ حليب"));
                a.host.setText("https://127.0.0.1:8787");
                a.token.setText("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
                a.prompt.setText("ما هي عاصمة فرنسا؟ أجب بالعربية فقط");
                a.send.performClick();
                assertFalse(a.send.isEnabled());
            });
            String[] status = {""};
            for (int i = 0; i < 100; i++) {
                app.onActivity(a -> status[0] = a.status.getText().toString());
                if (status[0].startsWith("استلم")) break;
                Thread.sleep(100);
            }
            assertTrue(status[0], status[0].startsWith("استلم"));
        }
        Thread.sleep(2000);
        try (ActivityScenario<MainActivity> app = ActivityScenario.launch(MainActivity.class)) {
            String[] reply = {""};
            for (int i=0; i<360; i++) {
                app.onActivity(a -> reply[0] = a.result.getText().toString());
                if (reply[0].contains("باريس")) break;
                Thread.sleep(500);
            }
            assertTrue(reply[0], reply[0].contains("باريس"));
            app.onActivity(a -> {
                a.prompt.setText("قائمة خبز");
                a.send.performClick();
            });
            for (int i=0; i<60; i++) {
                app.onActivity(a -> reply[0] = a.result.getText().toString());
                if (reply[0].contains("☐ خبز")) break;
                Thread.sleep(500);
            }
            assertTrue(reply[0], reply[0].contains("☐ خبز") && reply[0].contains("باريس"));
            app.onActivity(a -> {
                a.sync.performClick();
                assertFalse(a.sync.isEnabled());
            });
            for (int i=0; i<40; i++) {
                app.onActivity(a -> reply[0] = a.result.getText().toString());
                if (reply[0].contains("☐ خبز")) break;
                Thread.sleep(500);
            }
            assertTrue(reply[0], reply[0].contains("باريس"));
            app.onActivity(a -> {
                assertTrue(a.result.getText().toString().contains("☐ خبز"));
                assertEquals(2, a.choices.getCount());
                a.choices.setSelection(1);
                a.prompt.setText("ما اسم المدينة التي ذكرتها في الإجابة السابقة؟");
                a.follow.performClick();
                assertFalse(a.follow.isEnabled());
            });
            for (int i=0; i<360; i++) {
                app.onActivity(a -> reply[0] = a.follow.isEnabled() ? a.result.getText().toString() : "");
                if (!reply[0].isEmpty()) break;
                Thread.sleep(500);
            }
            assertTrue(reply[0], reply[0].substring(reply[0].lastIndexOf("•") + 1).contains("باريس"));
            app.onActivity(a -> {
                a.host.setText("https://example.org");
                assertFalse(a.follow.isEnabled());
                assertEquals("", a.token.getText().toString());
            });
        }
    }

    @Test public void coldStart() throws Exception {
        try (ActivityScenario<MainActivity> app = ActivityScenario.launch(MainActivity.class)) {
            String[] restored = {""};
            for (int i=0; i<60; i++) {
                app.onActivity(a -> restored[0] = a.follow.isEnabled() ? a.result.getText().toString() : "");
                if (!restored[0].isEmpty()) break;
                Thread.sleep(500);
            }
            assertTrue(restored[0].contains("ما اسم المدينة"));
            assertTrue(restored[0].contains("باريس"));
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            MainActivity.writeText(out, restored[0]);
            assertEquals(restored[0], out.toString("UTF-8"));
            assertFalse(restored[0].contains("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"));
            for (String text : new String[]{"اعملي فيديو إعلاني لمقهى", "بدي مشروع حاسبة خصم"}) {
                app.onActivity(a -> {
                    a.prompt.setText(text);
                    a.send.performClick();
                    assertFalse(a.send.isEnabled());
                });
                boolean[] reviewing={false};
                for (int i=0; i<60 && !reviewing[0]; i++) {
                    Thread.sleep(250);
                    app.onActivity(a -> reviewing[0]=a.confirmation!=null && a.confirmation.isShowing());
                }
                assertTrue(reviewing[0]);
                app.onActivity(a -> {
                    boolean cancel=text.contains("فيديو");
                    a.confirmation.getButton(cancel?android.content.DialogInterface.BUTTON_NEGATIVE:
                            android.content.DialogInterface.BUTTON_POSITIVE).performClick();
                });
                androidx.test.platform.app.InstrumentationRegistry.getInstrumentation().waitForIdleSync();
            }
            for (int i=0; i<60; i++) {
                app.onActivity(a -> restored[0] = a.follow.isEnabled() ? a.result.getText().toString() : "");
                if (!restored[0].isEmpty()) break;
                Thread.sleep(500);
            }
            assertTrue(restored[0],restored[0].contains("مشروع الحاسبة جاهز"));
            app.onActivity(a -> {
                assertTrue(a.download.isShown());
                assertTrue(a.download.isEnabled());
                assertFalse(a.makeAd.isShown());
            });
        }
    }

    private static void measureClient(String phase, int bytes) throws java.io.IOException {
        long rss=0, peak=0;
        try(java.io.BufferedReader reader=new java.io.BufferedReader(new java.io.FileReader("/proc/self/status"))) {
            String line;
            while ((line=reader.readLine())!=null) {
                if (line.startsWith("VmRSS:")) rss=Long.parseLong(line.split("\\s+")[1]);
                if (line.startsWith("VmHWM:")) peak=Long.parseLong(line.split("\\s+")[1]);
            }
        }
        assertTrue(rss>0 && peak>0);
        android.util.Log.i("ClientMemory","Android phase="+phase+" bytes="+bytes+" rssKiB="+rss+
            " peakRssKiB="+peak+" heapLimitKiB="+Runtime.getRuntime().maxMemory()/1024);
    }

    @Test public void receiveWindows() throws Exception {
        byte[] expectedFile=new byte[]{7,8};
        for(byte[] candidate:new byte[][]{{7},{7,8},{7,9},{7,8,9}})
            assertEquals(java.util.Arrays.equals(candidate,expectedFile),
                Attachment.matches(new java.io.ByteArrayInputStream(candidate),expectedFile));
        for(long size:new long[]{-2,-1,0,1,2,3,Long.MAX_VALUE}) {
            boolean valid=size==-1 || size==2;
            try {
                byte[] body=Attachment.read(new java.io.ByteArrayInputStream(new byte[]{7,8}),size);
                assertTrue(valid);
                assertArrayEquals(new byte[]{7,8},body);
            } catch(java.io.IOException rejected) { assertFalse(valid); }
        }
        try (ActivityScenario<MainActivity> app = ActivityScenario.launch(MainActivity.class)) {
            boolean[] ready = {false};
            for (int i=0; i<60 && !ready[0]; i++) {
                Thread.sleep(500);
                app.onActivity(a -> ready[0]=a.follow.isEnabled());
            }
            assertTrue(ready[0]);
            measureClient("start",0);
            app.onActivity(a -> a.sync.performClick());
            ready[0]=false;
            for (int i=0; i<60 && !ready[0]; i++) {
                Thread.sleep(500);
                app.onActivity(a -> ready[0]=a.follow.isEnabled() && !a.download.isShown() && a.result.getText().toString().contains("CI windows"));
            }
            assertTrue(ready[0]);
            android.app.Instrumentation inst=androidx.test.platform.app.InstrumentationRegistry.getInstrumentation();
            java.util.concurrent.ArrayBlockingQueue<byte[]> saved=new java.util.concurrent.ArrayBlockingQueue<>(1);
            android.content.ContentResolver target=inst.getTargetContext().getContentResolver();
            android.content.ContentValues fields=new android.content.ContentValues();
            fields.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME,java.util.UUID.randomUUID()+".zip");
            fields.put(android.provider.MediaStore.MediaColumns.MIME_TYPE,"application/zip");
            fields.put(android.provider.MediaStore.MediaColumns.IS_PENDING,1);
            android.net.Uri projectUri=target.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,fields);
            assertNotNull(projectUri);
            MainActivity[] current=new MainActivity[1];
            String[] names={"","ad.mp4","images.zip","project.zip"};
            android.app.Instrumentation.ActivityMonitor picker=new android.app.Instrumentation.ActivityMonitor() {
                @Override public android.app.Instrumentation.ActivityResult onStartActivity(android.content.Intent intent) {
                    if (!android.content.Intent.ACTION_CREATE_DOCUMENT.equals(intent.getAction())) return null;
                    byte[] bytes=current[0].pendingArchive;
                    if (bytes!=null && names[current[0].choices.getSelectedItemPosition()].equals(intent.getStringExtra(android.content.Intent.EXTRA_TITLE)))
                        saved.offer(bytes);
                    if(current[0].choices.getSelectedItemPosition()==3)
                        return new android.app.Instrumentation.ActivityResult(android.app.Activity.RESULT_OK,
                                new android.content.Intent().setData(projectUri));
                    return new android.app.Instrumentation.ActivityResult(android.app.Activity.RESULT_CANCELED,null);
                }
            };
            inst.addMonitor(picker);
            try {
                for(int n=3;n>=0;n--) {
                    final int position=Math.max(1,n);
                    final int option=1-n;
                    if (n==0) names[1]="images.zip";
                    app.onActivity(a -> { current[0]=a; a.choices.setSelection(position); });
                    inst.waitForIdleSync();
                    Thread.sleep(400);
                    app.onActivity(a -> {
                        assertTrue(a.download.isShown());
                        assertEquals(position==2,a.makeAd.isShown());
                        a.download.performClick();
                        if (position==1) {
                            assertTrue(a.confirmation.isShowing());
                            android.widget.ListView list=a.confirmation.getListView();
                            assertEquals(2,list.getCount());
                            assertTrue(list.performItemClick(null,option,list.getItemIdAtPosition(option)));
                        }
                    });
                    byte[] bytes=saved.poll(30,java.util.concurrent.TimeUnit.SECONDS);
                    assertNotNull("Expected "+names[position]+" at the save dialog",bytes);
                    if(n==3) {
                        String prefix=String.format(java.util.Locale.ROOT,"%064x",new java.math.BigInteger(1,
                            java.security.MessageDigest.getInstance("SHA-256").digest(bytes))).substring(0,12);
                        ready[0]=false;
                        for(int wait=0;wait<80 && !ready[0];wait++) {
                            Thread.sleep(100);
                            app.onActivity(a->ready[0]=("تم التحقق من الحفظ • "+prefix).equals(a.status.getText().toString()));
                        }
                        assertTrue("Windows project save not verified",ready[0]);
                        try(java.io.InputStream input=target.openInputStream(projectUri)) {
                            assertArrayEquals(bytes,input.readAllBytes());
                        }
                        android.util.Log.i("ClientMemory","Verified Windows project "+prefix);
                    }
                    measureClient(names[position],bytes.length);
                    if(n==2 || n==0) assertTrue(bytes.length>=3145728);
                    if(n==1) {
                        assertEquals(4194304,bytes.length);
                        assertEquals("ftyp",new String(bytes,4,4,java.nio.charset.StandardCharsets.US_ASCII));
                    } else {
                        try(java.util.zip.ZipInputStream zip=new java.util.zip.ZipInputStream(new java.io.ByteArrayInputStream(bytes))) {
                            java.util.zip.ZipEntry entry;
                            int matched=0;
                            while((entry=zip.getNextEntry())!=null) {
                                if(n==3 && "index.html".equals(entry.getName())) {
                                    String page=new String(zip.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
                                    assertTrue(page.contains("حاسبة المساحة"));
                                    matched++;
                                } else if((n==2 || n==0) && entry.getName().endsWith(".png")) matched++;
                            }
                            assertEquals(n==3?1:3,matched);
                        }
                    }
                }
                app.onActivity(a -> a.choices.setSelection(0));
                inst.waitForIdleSync();
                Thread.sleep(400);
                app.onActivity(a -> {
                    assertFalse(a.download.isShown());
                    a.host.setText("https://127.0.0.1:8788");
                    a.token.setText("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa");
                    a.sync.performClick();
                });
                ready[0]=false;
                for (int i=0; i<40 && !ready[0]; i++) {
                    Thread.sleep(500);
                    app.onActivity(a -> ready[0]=a.download.isShown() && a.result.getText().toString().contains("استلام خاص"));
                }
                assertTrue(ready[0]);
                names[0]="project.zip";
                app.onActivity(a -> {
                    assertEquals(1,a.choices.getCount());
                    a.download.performClick();
                });
                byte[] project=saved.poll(20,java.util.concurrent.TimeUnit.SECONDS);
                assertNotNull(project);
                assertEquals(80,project[0]);
                assertEquals(75,project[1]);
                measureClient("receive.zip",project.length);
                inst.waitForIdleSync();
                final String pin=androidx.test.platform.app.InstrumentationRegistry.getArguments().getString("pin");
                assertNotNull(pin);
                String secret="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
                java.net.HttpURLConnection wrong=(java.net.HttpURLConnection)
                    new java.net.URL("https://127.0.0.1:8789/jobs/latest").openConnection();
                try {
                    wrong.setConnectTimeout(5000);
                    wrong.setReadTimeout(5000);
                    Pairing.authorize(wrong,"m1."+new String(new char[64]).replace((char)0,'0')+"."+secret);
                    wrong.getResponseCode();
                    fail("Wrong certificate accepted");
                } catch(javax.net.ssl.SSLHandshakeException expected) {
                    // Rejected before HTTP.
                } finally { wrong.disconnect(); }
                app.onActivity(a -> {
                    a.host.setText("https://127.0.0.1:8789");
                    a.token.setText("m1."+pin+"."+secret);
                    a.prompt.setText("حاسبة الخصم | السعر | النسبة | x*(1-y/100)");
                    a.calculate.performClick();
                });
                ready[0]=false;
                for (int i=0; i<40 && !ready[0]; i++) {
                    Thread.sleep(500);
                    app.onActivity(a -> ready[0]=a.download.isShown() && a.result.getText().toString().contains("حاسبة الخصم"));
                }
                assertTrue(ready[0]);
                app.onActivity(a -> {
                    assertEquals(1,a.choices.getCount());
                    a.download.performClick();
                });
                byte[] created=saved.poll(20,java.util.concurrent.TimeUnit.SECONDS);
                assertNotNull(created);
                assertFalse(java.util.Arrays.equals(created,project));
                assertEquals(80,created[0]);
                assertEquals(75,created[1]);
                measureClient("create.zip",created.length);
            } finally { inst.removeMonitor(picker); target.delete(projectUri,null,null); }
        }
    }

    @Test public void liveImages() throws Exception {
        boolean campaign="yes".equals(androidx.test.platform.app.InstrumentationRegistry.getArguments().getString("campaign"));
        String pin=androidx.test.platform.app.InstrumentationRegistry.getArguments().getString("pin");
        org.junit.Assume.assumeTrue(pin!=null && pin.matches("[a-f0-9]{64}"));
        try (ActivityScenario<MainActivity> app=ActivityScenario.launch(MainActivity.class)) {
            boolean[] ready={false};
            for(int i=0;i<40 && !ready[0];i++) {
                Thread.sleep(500);
                app.onActivity(a->ready[0]=a.send.isEnabled());
            }
            assertTrue(ready[0]);
            app.onActivity(a->{
                a.host.setText("https://127.0.0.1:8790");
                a.token.setText("m1."+pin+".bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb");
            });
            for(boolean approve:new boolean[]{false,true}) {
                app.onActivity(a->{
                    a.prompt.setText(campaign?"اعملي فيديو إعلاني عربي 30 ثانية لرحلات بحرية":"اعملي 3 صور مختلفة عن قارب شراعي");
                    a.send.performClick();
                });
                ready[0]=false;
                for(int i=0;i<40 && !ready[0];i++) {
                    Thread.sleep(250);
                    app.onActivity(a->ready[0]=a.confirmation!=null && a.confirmation.isShowing());
                }
                assertTrue(ready[0]);
                app.onActivity(a->{
                    android.widget.TextView review=a.confirmation.findViewById(android.R.id.message);
                    assertTrue(review.getText().toString().contains("Watercolor painting of a red sailing boat on turquoise sea at sunrise with golden clouds"));
                    if(campaign) assertTrue(review.getText().toString().contains("رحلات بحرية | اكتشف التفاصيل | تواصل معنا اليوم"));
                    a.confirmation.getButton(approve?android.content.DialogInterface.BUTTON_POSITIVE:
                        android.content.DialogInterface.BUTTON_NEGATIVE).performClick();
                });
                androidx.test.platform.app.InstrumentationRegistry.getInstrumentation().waitForIdleSync();
                if(!approve) app.onActivity(a->{
                    assertTrue(a.send.isEnabled());
                    assertFalse(a.download.isShown());
                });
            }
            ready[0]=false;
            for(int i=0;i<520 && !ready[0];i++) {
                Thread.sleep(1000);
                app.onActivity(a->ready[0]=a.send.isEnabled());
            }
            assertTrue(ready[0]);
            android.app.Instrumentation inst=androidx.test.platform.app.InstrumentationRegistry.getInstrumentation();
            // Substitute only the file picker. The app must write through its normal
            // ContentResolver path and the proof is read back from private pending rows.
            android.content.ContentResolver resolver=inst.getTargetContext().getContentResolver();
            for(int index=campaign?0:1;index<2;index++) {
                final int option=index;
                String file=index==0?"ad.mp4":"images.zip";
                android.content.ContentValues values=new android.content.ContentValues();
                values.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME,java.util.UUID.randomUUID()+"-"+file);
                values.put(android.provider.MediaStore.MediaColumns.MIME_TYPE,index==0?"video/mp4":"application/zip");
                values.put(android.provider.MediaStore.MediaColumns.IS_PENDING,1);
                android.net.Uri uri=resolver.insert(android.provider.MediaStore.Downloads.EXTERNAL_CONTENT_URI,values);
                assertNotNull(uri);
                android.app.Instrumentation.ActivityMonitor picker=new android.app.Instrumentation.ActivityMonitor() {
                    @Override public android.app.Instrumentation.ActivityResult onStartActivity(android.content.Intent intent) {
                        if(!android.content.Intent.ACTION_CREATE_DOCUMENT.equals(intent.getAction())) return null;
                        assertEquals(file,intent.getStringExtra(android.content.Intent.EXTRA_TITLE));
                        return new android.app.Instrumentation.ActivityResult(android.app.Activity.RESULT_OK,
                            new android.content.Intent().setData(uri));
                    }
                };
                inst.addMonitor(picker);
                try {
                    app.onActivity(a->{
                        assertTrue(a.status.getText().toString(),a.download.isShown());
                        a.download.performClick();
                        if(campaign) {
                            assertTrue(a.confirmation.isShowing());
                            android.widget.ListView list=a.confirmation.getListView();
                            assertEquals(2,list.getCount());
                            assertTrue(list.performItemClick(null,option,list.getItemIdAtPosition(option)));
                        }
                    });
                    ready[0]=false;
                    for(int i=0;i<120 && !ready[0];i++) {
                        Thread.sleep(250);
                        app.onActivity(a->ready[0]=a.status.getText().toString().startsWith("تم التحقق من الحفظ • "));
                    }
                    assertTrue("Save failed for "+file,ready[0]);
                    java.security.MessageDigest hash=java.security.MessageDigest.getInstance("SHA-256");
                    try(java.io.InputStream input=resolver.openInputStream(uri)) {
                        byte[] buffer=new byte[8192];
                        int count;
                        while((count=input.read(buffer))!=-1) hash.update(buffer,0,count);
                    }
                    android.util.Log.i("LiveImages",(index==0?"MP4":"ZIP")+"_SHA256="+
                        String.format(java.util.Locale.ROOT,"%064x",new java.math.BigInteger(1,hash.digest())));
                } finally {
                    inst.removeMonitor(picker);
                    resolver.delete(uri,null,null);
                }
            }
        }
    }
}
