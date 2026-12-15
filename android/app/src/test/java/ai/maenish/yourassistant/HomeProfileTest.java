package ai.maenish.yourassistant;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Robolectric;
import org.robolectric.Shadows;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.util.ReflectionHelpers;
import org.robolectric.annotation.Config;
import android.os.Looper;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import javax.net.ssl.*;
import java.io.*;
import java.net.InetAddress;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.List;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=28)
public class HomeProfileTest {
    private static final String TOKEN="A".repeat(43);
    private KeyStore keys()throws Exception{
        KeyStore store=KeyStore.getInstance("PKCS12");
        try(InputStream input=getClass().getResourceAsStream("/home-test-only.p12")){store.load(input,"test-only".toCharArray());}
        return store;
    }
    private JSONObject code(String... urls)throws Exception{
        X509Certificate cert=(X509Certificate)keys().getCertificate("home-test");
        return new JSONObject().put("urls",new JSONArray(urls)).put("cert_sha256",RelayCrypto.hex(MessageDigest.getInstance("SHA-256").digest(cert.getEncoded())));
    }
    @Test public void productionPythonQrDecodesToDirectPairingProfile()throws Exception{
        try(DataInputStream input=new DataInputStream(getClass().getResourceAsStream("/home-qr-test-only.gray"))){
            int width=input.readInt(),height=input.readInt();int[] pixels=new int[width*height];
            for(int i=0;i<pixels.length;i++){int gray=input.readUnsignedByte();pixels[i]=(gray<<16)|(gray<<8)|gray;}
            com.google.zxing.BinaryBitmap bitmap=new com.google.zxing.BinaryBitmap(new com.google.zxing.common.HybridBinarizer(new com.google.zxing.RGBLuminanceSource(width,height,pixels)));
            String raw=new com.google.zxing.qrcode.QRCodeReader().decode(bitmap).getText();JSONObject code=new JSONObject(raw);
            assertEquals("yaa-direct",code.getString("type"));assertEquals(1,code.getInt("v"));assertEquals(TOKEN,code.getString("token"));
            HomeProfile profile=new HomeProfile(code);assertEquals("https://192.168.1.50:8443",profile.urls.get(0));
            assertTrue(ApiClient.automaticOrigin(profile.encode()));
        }
    }
    @Test public void profileRoundTripRejectsUntrustedEndpointsAndWrongIdentity()throws Exception{
        HomeProfile profile=new HomeProfile(code("https://192.168.1.10:8443","https://computer.example:8443"));
        assertEquals(profile.urls,HomeProfile.decode(profile.encode()).urls);
        X509Certificate cert=(X509Certificate)keys().getCertificate("home-test");profile.verify(new X509Certificate[]{cert});
        HomeProfile wrong=new HomeProfile(code("https://127.0.0.1:8443").put("cert_sha256","0".repeat(64)));
        try{wrong.verify(new X509Certificate[]{cert});fail("Wrong identity accepted");}catch(CertificateException expected){}
        for(String url:new String[]{"http://192.168.1.10:8443","https://user:pass@pc.test","https://pc.test/path","https://pc.test?secret=value","https://pc.test#fragment","https://pc.test:0"}){
            try{new HomeProfile(code(url));fail("Unsafe origin accepted");}catch(Exception expected){}
        }
    }
    @Test public void liveHttpsFallsBackToReachableAddressAndRejectsWrongCertificate()throws Exception{
        try(LocalServer server=new LocalServer(false)){
            HomeProfile profile=new HomeProfile(code("https://127.0.0.1:1",server.url()));
            ApiClient client=new ApiClient(profile.encode(),TOKEN);
            try{
                assertEquals(0,client.events(0).getLong("cursor"));
                assertEquals("accepted",client.post("/v1/messages",new JSONObject().put("text","hello")).getString("job_id"));
            }finally{client.close();}
            assertEquals(1,server.posts.get());int handled=server.handled.get();
            HomeProfile wrong=new HomeProfile(code(server.url()).put("cert_sha256","0".repeat(64)));
            ApiClient rejected=new ApiClient(wrong.encode(),TOKEN);
            try{rejected.events(0);fail("TLS accepted wrong computer");}catch(ApiClient.ApiException expected){}finally{rejected.close();}
            assertEquals(handled,server.handled.get());
        }
    }
    @Test public void reconnectUsesAnotherPinnedAddressAfterTemporaryFailure() throws Exception {
        try (LocalServer lan = new LocalServer(false); LocalServer alternate = new LocalServer(false)) {
            ApiClient client = new ApiClient(new HomeProfile(code(lan.url(), alternate.url())).encode(), TOKEN);
            try {
                client.events(0);
                assertEquals(1, lan.handled.get());
                lan.getStatus = 503;
                client.events(0);
                assertEquals(1, alternate.handled.get());

                alternate.getStatus = 503;
                lan.getStatus = 200;
                client.events(0);
                assertEquals(3, lan.handled.get());

                lan.getStatus = 401;
                try {
                    client.events(0);
                    fail("Authentication failure should be shown to the user");
                } catch (ApiClient.ApiException expected) {
                    assertEquals(401, expected.status);
                }
                assertEquals(2, alternate.handled.get());
                assertEquals(0, lan.posts.get() + alternate.posts.get());
            } finally {
                client.close();
            }
        }
    }
    @Test public void olderCompanionRejectingEpochGetsFreshSnapshotOverPinnedHttps() throws Exception {
        try (LocalServer server = new LocalServer(false)) {
            server.legacyEvents = true;
            ApiClient client = new ApiClient(new HomeProfile(code(server.url())).encode(), TOKEN);
            try {
                assertEquals(0, client.events(42, "b".repeat(32)).getLong("cursor"));
                assertEquals(2, server.handled.get());
                assertEquals("GET /v1/events?after=0 HTTP/1.1", server.lastGetRequest);
                assertEquals(0, server.posts.get());
            } finally {
                client.close();
            }
        }
    }
    @Test public void uncertainPostIsNeverReplayedAtAnotherAddress()throws Exception{
        try(LocalServer server=new LocalServer(true)){
            ApiClient client=new ApiClient(new HomeProfile(code(server.url(),"https://127.0.0.1:1")).encode(),TOKEN);
            try{
                client.events(0);
                try{client.post("/v1/messages",new JSONObject().put("text","once"));fail("Dropped response should fail");}catch(ApiClient.ApiException expected){}
            }finally{client.close();}
            assertEquals(1,server.posts.get());
        }
    }
    @Test public void messageReceiptClearsOnlyUneditedDraft() throws Exception {
        checkMessageReceipt(false, null);
        checkMessageReceipt(false, "مسودة جديدة");
        checkMessageReceipt(false, "  first  ");
    }

    @Test public void droppedMessageReceiptKeepsDraftWithoutReplay() throws Exception {
        checkMessageReceipt(true, null);
    }

    private void checkMessageReceipt(boolean drop, String replacement) throws Exception {
        try (LocalServer server = new LocalServer(drop);
             ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            ApiClient client = new ApiClient(new HomeProfile(code(server.url())).encode(), TOKEN);
            client.events(0);
            ReflectionHelpers.setField(activity, "api", client);
            ReflectionHelpers.setField(activity, "connected", true);
            ReflectionHelpers.setField(activity, "aiAllowed", true);
            EditText composer = ReflectionHelpers.getField(activity, "composer");
            Button computer = ReflectionHelpers.getField(activity, "computerButton");
            composer.setText("  first  ");
            ReflectionHelpers.callInstanceMethod(activity, "updateButtons");
            assertTrue(computer.isEnabled());
            ReflectionHelpers.callInstanceMethod(activity, "sendText");
            assertFalse(computer.isEnabled());
            ReflectionHelpers.callInstanceMethod(activity, "sendText");
            if (replacement != null) {
                composer.setText("intermediate");
                composer.setText(replacement);
            }
            long deadline = System.nanoTime() + 5_000_000_000L;
            while ((Boolean) ReflectionHelpers.getField(activity, "busy") && System.nanoTime() < deadline) {
                Thread.sleep(10);
                Shadows.shadowOf(Looper.getMainLooper()).idle();
            }
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "busy"));
            assertEquals(1, server.posts.get());
            assertEquals("first", new JSONObject(server.lastPostBody).getString("text"));
            String expected = replacement != null ? replacement : drop ? "  first  " : "";
            assertEquals(expected, composer.getText().toString());
        }
    }

    @Test public void computerShortcutAsksBeforeReplacingAnExistingDraft() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            ReflectionHelpers.setField(activity, "connected", true);
            ReflectionHelpers.setField(activity, "aiAllowed", true);
            ReflectionHelpers.callInstanceMethod(activity, "updateButtons");
            EditText composer = ReflectionHelpers.getField(activity, "composer");
            Button computer = ReflectionHelpers.getField(activity, "computerButton");
            composer.setText("مسودتي");
            for (int choice : new int[]{android.app.AlertDialog.BUTTON_NEGATIVE, android.app.AlertDialog.BUTTON_POSITIVE}) {
                assertTrue(computer.performClick());
                android.app.AlertDialog dialog = org.robolectric.shadows.ShadowAlertDialog.getLatestAlertDialog();
                assertNotNull(dialog);
                assertTrue(dialog.isShowing());
                assertEquals("مسودتي", composer.getText().toString());
                dialog.getButton(choice).performClick();
                Shadows.shadowOf(Looper.getMainLooper()).idle();
                assertEquals(choice == android.app.AlertDialog.BUTTON_POSITIVE ? "/computer " : "مسودتي",
                        composer.getText().toString());
            }
        }
    }

    @Test public void connectedDiagnosticsButtonSendsReadOnlyCommandAndPreservesDraftAndApproval()throws Exception{
        try(LocalServer server=new LocalServer(false);
            ActivityController<MainActivity> controller=Robolectric.buildActivity(MainActivity.class).setup()){
            MainActivity activity=controller.get();
            ApiClient client=new ApiClient(new HomeProfile(code(server.url())).encode(),TOKEN);
            client.events(0);
            ReflectionHelpers.setField(activity,"api",client);
            ReflectionHelpers.setField(activity,"connected",true);
            EditText composer=ReflectionHelpers.getField(activity,"composer");composer.setText("مسودة طلبي");
            List<Button> approvals=ReflectionHelpers.getField(activity,"approvalButtons");
            Button approval=new Button(activity);approval.setEnabled(true);approvals.add(approval);
            ReflectionHelpers.callInstanceMethod(activity,"updateButtons");
            Button diagnostic=ReflectionHelpers.getField(activity,"diagnosticsButton");
            assertTrue(diagnostic.isEnabled());assertTrue(diagnostic.performClick());
            long deadline=System.nanoTime()+5_000_000_000L;
            while((Boolean)ReflectionHelpers.getField(activity,"busy")&&System.nanoTime()<deadline){
                Thread.sleep(10);Shadows.shadowOf(Looper.getMainLooper()).idle();
            }
            assertFalse((Boolean)ReflectionHelpers.getField(activity,"busy"));
            assertEquals(1,server.posts.get());assertEquals("POST /v1/messages HTTP/1.1",server.lastPostRequest);
            assertEquals("/diagnostics",new JSONObject(server.lastPostBody).getString("text"));
            assertEquals("مسودة طلبي",composer.getText().toString());assertTrue(approval.isEnabled());
            assertEquals(1,approvals.size());
            LinearLayout transcript=ReflectionHelpers.getField(activity,"transcript");assertTrue(transcript.getChildCount()>0);
            LinearLayout fields=ReflectionHelpers.getField(activity,"connectionFields");assertEquals(View.GONE,fields.getVisibility());
        }
    }
    @Test public void taskStatusButtonReadsLedgerWithoutChangingDraftOrApproval() throws Exception {
        try (LocalServer server = new LocalServer(false);
             ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            Button taskStatus = ReflectionHelpers.getField(activity, "taskStatusButton");
            assertFalse(taskStatus.isEnabled());
            ApiClient client = new ApiClient(new HomeProfile(code(server.url())).encode(), TOKEN);
            ReflectionHelpers.setField(activity, "api", client);
            ReflectionHelpers.setField(activity, "connected", true);
            EditText draft = ReflectionHelpers.getField(activity, "composer");
            draft.setText("مسودة قبل قراءة السجل");
            List<Button> approvals = ReflectionHelpers.getField(activity, "approvalButtons");
            Button approval = new Button(activity);
            approvals.add(approval);
            ReflectionHelpers.callInstanceMethod(activity, "showPage", ReflectionHelpers.ClassParameter.from(int.class, 1));
            ReflectionHelpers.callInstanceMethod(activity, "updateButtons");
            assertTrue(taskStatus.isShown());
            assertFalse(taskStatus.isEnabled());
            ReflectionHelpers.setField(activity, "taskStatusAllowed", true);
            ReflectionHelpers.callInstanceMethod(activity, "updateButtons");
            assertTrue(taskStatus.isEnabled());
            assertTrue(taskStatus.performClick());
            long deadline = System.nanoTime() + 5_000_000_000L;
            while ((Boolean) ReflectionHelpers.getField(activity, "busy") && System.nanoTime() < deadline) {
                Thread.sleep(10);
                Shadows.shadowOf(Looper.getMainLooper()).idle();
            }
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "busy"));
            assertEquals(1, server.posts.get());
            assertEquals("POST /v1/messages HTTP/1.1", server.lastPostRequest);
            assertEquals("/task_status", new JSONObject(server.lastPostBody).getString("text"));
            assertEquals("مسودة قبل قراءة السجل", draft.getText().toString());
            assertTrue(approval.isEnabled());
            assertEquals(1, approvals.size());
            assertEquals(0, (int) ReflectionHelpers.getField(activity, "selectedPage"));
        }
    }

    @Test public void rejectedPairingStopsAutomaticRetriesAndShowsRepairSettings() throws Exception {
        try (LocalServer server = new LocalServer(false);
             ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            server.getStatus = 401;
            MainActivity activity = controller.get();
            EditText address = ReflectionHelpers.getField(activity, "serverField");
            address.setText(new HomeProfile(code(server.url())).encode());
            EditText token = ReflectionHelpers.getField(activity, "tokenField");
            token.setText(TOKEN);
            ReflectionHelpers.callInstanceMethod(activity, "connect");
            long deadline = System.nanoTime() + 5_000_000_000L;
            while ((Boolean) ReflectionHelpers.getField(activity, "busy") && System.nanoTime() < deadline) {
                Thread.sleep(10);
                Shadows.shadowOf(Looper.getMainLooper()).idle();
            }
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "busy"));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "connected"));
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "allowReconnect"));
            assertNull(ReflectionHelpers.getField(activity, "api"));
            assertEquals(2, (int) ReflectionHelpers.getField(activity, "selectedPage"));
            LinearLayout fields = ReflectionHelpers.getField(activity, "connectionFields");
            assertEquals(View.VISIBLE, fields.getVisibility());
            android.widget.TextView status = ReflectionHelpers.getField(activity, "status");
            assertTrue(status.getText().toString().contains("امسح رمز QR"));
            assertEquals(1, server.handled.get());
        }
    }

    @Test public void cancelledDesktopReceiptKeepsDraftAndRequiresNewFieldConfirmation() throws Exception {
        try (LocalServer server = new LocalServer(false);
             ActivityController<DesktopActivity> controller = Robolectric.buildActivity(DesktopActivity.class).setup()) {
            DesktopActivity activity = controller.get();
            ApiClient client = new ApiClient(new HomeProfile(code(server.url())).encode(), TOKEN);
            ReflectionHelpers.setField(activity, "api", client);
            PendingDesktopText recovery = new PendingDesktopText(activity, client.origin(), TOKEN);
            String operation = java.util.UUID.randomUUID().toString();
            assertTrue(recovery.reserve(operation));
            ReflectionHelpers.setField(activity, "pendingText", recovery);
            ReflectionHelpers.setField(activity, "sentTextId", operation);
            ReflectionHelpers.setField(activity, "textFrame", "previous-confirmation");
            EditText draft = ReflectionHelpers.getField(activity, "computerText");
            draft.setText("مسودة الإرسال");
            server.desktopReceipt = "{\"state\":\"cancelled\"}";
            ReflectionHelpers.callInstanceMethod(activity, "checkTextDelivery");
            long deadline = System.nanoTime() + 5_000_000_000L;
            while ((Boolean) ReflectionHelpers.getField(activity, "textChecking") && System.nanoTime() < deadline) {
                Thread.sleep(10);
                Shadows.shadowOf(Looper.getMainLooper()).idle();
            }
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "textChecking"));
            assertNull(recovery.pending());
            assertEquals("", ReflectionHelpers.getField(activity, "textFrame"));
            assertEquals("مسودة الإرسال", draft.getText().toString());
            assertEquals("GET /v1/desktop/text?id=" + operation + " HTTP/1.1", server.lastGetRequest);
            assertEquals(0, server.posts.get());
        }
    }

    @Test public void stopButtonSendsItsOwnRequestWhileTheChatExecutorIsBusy() throws Exception {
        try (LocalServer server = new LocalServer(false);
             ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            var activity = controller.get();
            var client = new ApiClient(new HomeProfile(code(server.url())).encode(), TOKEN);
            ReflectionHelpers.setField(activity, "api", client);
            ReflectionHelpers.setField(activity, "connected", true);
            ReflectionHelpers.setField(activity, "busy", true);
            var release = new java.util.concurrent.CountDownLatch(1);
            java.util.concurrent.ExecutorService queue = ReflectionHelpers.getField(activity, "network");
            queue.execute(() -> {
                try {
                    release.await(5, java.util.concurrent.TimeUnit.SECONDS);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                }
            });
            try {
                ReflectionHelpers.callInstanceMethod(activity, "updateButtons");
                Button stop = ReflectionHelpers.getField(activity, "stopButton");
                assertTrue(stop.isEnabled());
                assertTrue(stop.performClick());
                long deadline = System.nanoTime() + 4_000_000_000L;
                while ((Boolean) ReflectionHelpers.getField(activity, "stopPending")
                        && System.nanoTime() < deadline) {
                    Thread.sleep(10);
                    Shadows.shadowOf(Looper.getMainLooper()).idle();
                }
                assertFalse((Boolean) ReflectionHelpers.getField(activity, "stopPending"));
                assertEquals("POST /v1/desktop/stop HTTP/1.1", server.lastPostRequest);
                assertEquals(1, server.posts.get());
            } finally {
                release.countDown();
            }
        }
    }

    @Test public void desktopSpeechResultOnlyFillsEditableDraft() {
        try (ActivityController<DesktopActivity> controller = Robolectric.buildActivity(DesktopActivity.class).setup()) {
            DesktopActivity activity = controller.get();
            var result = new android.content.Intent().putStringArrayListExtra(
                    android.speech.RecognizerIntent.EXTRA_RESULTS,
                    new java.util.ArrayList<>(List.of("نص عربي")));
            activity.onActivityResult(301, android.app.Activity.RESULT_OK, result);
            EditText draft = ReflectionHelpers.getField(activity, "computerText");
            assertEquals("نص عربي", draft.getText().toString());
            assertEquals("", ReflectionHelpers.getField(activity, "textFrame"));
        }
    }

    @Test public void returnedDesktopCommandPrefillsChatWithoutSendingIt() {
        try (ActivityController<MainActivity> controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity activity = controller.get();
            activity.onActivityResult(MainActivity.REVIEW_DESKTOP_COMMAND, android.app.Activity.RESULT_OK,
                    new android.content.Intent().putExtra(DesktopActivity.COMMAND_DRAFT, "افتح برنامج الحاسبة"));
            EditText draft = ReflectionHelpers.getField(activity, "composer");
            assertEquals("/computer افتح برنامج الحاسبة", draft.getText().toString());
            assertFalse((Boolean) ReflectionHelpers.getField(activity, "busy"));
        }
    }

    /** Public test-only PKCS12 fixture. Never used by a distributed application. */
    private final class LocalServer implements AutoCloseable{
        final SSLServerSocket socket;final Thread thread;volatile boolean stopped;
        final AtomicInteger posts=new AtomicInteger(),handled=new AtomicInteger();
        volatile String lastPostBody,lastPostRequest,lastGetRequest;
        volatile String desktopReceipt;
        volatile boolean legacyEvents;
        volatile int getStatus = 200;
        LocalServer(boolean dropPost)throws Exception{
            KeyManagerFactory managers=KeyManagerFactory.getInstance(KeyManagerFactory.getDefaultAlgorithm());managers.init(keys(),"test-only".toCharArray());
            SSLContext context=SSLContext.getInstance("TLS");context.init(managers.getKeyManagers(),null,null);
            socket=(SSLServerSocket)context.getServerSocketFactory().createServerSocket(0,8,InetAddress.getByName("127.0.0.1"));
            thread=new Thread(()->{
                while(!stopped)try(SSLSocket peer=(SSLSocket)socket.accept()){
                    peer.setSoTimeout(5000);BufferedReader input=new BufferedReader(new InputStreamReader(peer.getInputStream(),StandardCharsets.UTF_8));
                    String request=input.readLine();if(request==null)continue;
                    boolean authorized=false;int length=0;String header;
                    while((header=input.readLine())!=null&&!header.isEmpty()){
                        if(header.equals("Authorization: Bearer "+TOKEN))authorized=true;
                        if(header.toLowerCase(java.util.Locale.ROOT).startsWith("content-length:"))length=Integer.parseInt(header.substring(15).trim());
                    }
                    if(!authorized)throw new IOException("Test client omitted authentication");
                    StringBuilder body=new StringBuilder();
                    for(int i=0;i<length;i++){int character=input.read();if(character<0)throw new EOFException();body.append((char)character);}
                    handled.incrementAndGet();boolean post=request.startsWith("POST");
                    if(post){lastPostRequest=request;lastPostBody=body.toString();posts.incrementAndGet();if(dropPost)continue;}
                    else { lastGetRequest = request; }
                    String json=post?"{\"job_id\":\"accepted\"}":request.contains("/events?")?"{\"events\":[],\"cursor\":0}":
                            request.contains("/desktop/text?") && desktopReceipt != null ? desktopReceipt : "{\"desktop\":false}";
                    byte[] bytes=json.getBytes(StandardCharsets.UTF_8);OutputStream output=peer.getOutputStream();
                    int status = post ? 200 : legacyEvents && request.contains("&epoch=") ? 400 : getStatus;
                    output.write(("HTTP/1.1 " + status + " Test\r\nContent-Type: application/json\r\nContent-Length: "+bytes.length+"\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));output.write(bytes);output.flush();
                }catch(Exception ignored){}
            },"home-https-test");thread.setDaemon(true);thread.start();
        }
        String url(){return "https://127.0.0.1:"+socket.getLocalPort();}
        public void close()throws Exception{stopped=true;socket.close();thread.join(2000);}
    }
}
