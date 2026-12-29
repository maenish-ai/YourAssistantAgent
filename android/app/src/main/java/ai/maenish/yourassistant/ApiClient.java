package ai.maenish.yourassistant;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.URI;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;

import javax.net.ssl.HttpsURLConnection;

/** HTTPS only, scoped TLS verification and no redirects. Relay transport may
 * retry a transient failure with the same encrypted request ID; direct POSTs
 * are not automatically retried. */
final class ApiClient {
    static final long MAX_UPLOAD_BYTES = 20L * 1024 * 1024;
    private static final int MAX_RESPONSE_BYTES = 2 * 1024 * 1024;
    private final String baseUrl;
    private final String token;
    private RelayTransport relay;
    private HomeProfile home;
    private String selectedOrigin;
    static boolean automaticOrigin(String url){return url!=null&&(url.startsWith("home+")||url.startsWith("relay+https://"));}
    private final AtomicReference<HttpsURLConnection> active = new AtomicReference<>();
    private volatile boolean closed;
    interface Progress { void update(long transferred,long total); }
    private Progress progress=(done,total)->{};
    void progress(Progress listener){progress=listener;if(relay!=null)relay.progress(listener);}

    static final class ApiException extends Exception {
        final int status;
        final boolean relayRegistrationPending;
        ApiException(String message) { this(message, -1); }
        ApiException(String message, int status) { this(message, status, false); }
        ApiException(String message, int status, boolean relayRegistrationPending) {
            super(message);
            this.status = status;
            this.relayRegistrationPending = relayRegistrationPending;
        }
    }

    ApiClient(String url, String token) throws ApiException {
        if(url!=null&&url.startsWith("home+")){
            try{
                if(token==null||!token.matches("[A-Za-z0-9_-]{32,128}"))throw new Exception();
                home=HomeProfile.decode(url);this.baseUrl=home.encode();this.token=token;return;
            }catch(Exception e){throw new ApiException("امسح QR المباشر من برنامج الكمبيوتر مرة أخرى؛ بيانات الربط غير صالحة.");}
        }
        if(url!=null && url.startsWith("relay+https://")){
            relay=new RelayTransport(url.substring(6),token);this.baseUrl=url;this.token=token;return;
        }
        try {
            URI parsed = new URI(url.trim());
            if (!"https".equalsIgnoreCase(parsed.getScheme()) || parsed.getHost() == null ||
                    parsed.getPort() == 0 || parsed.getPort() > 65535 ||
                    parsed.getRawUserInfo() != null || parsed.getRawQuery() != null || parsed.getRawFragment() != null ||
                    (parsed.getRawPath() != null && !parsed.getRawPath().isEmpty() && !"/".equals(parsed.getRawPath()))) {
                throw new IllegalArgumentException();
            }
            String normalized = parsed.toASCIIString();
            while (normalized.endsWith("/")) normalized = normalized.substring(0, normalized.length() - 1);
            baseUrl = normalized;
        } catch (Exception e) {
            throw new ApiException("أدخل رابط HTTPS صحيحاً لكمبيوتر البيت، بدون اسم مستخدم أو معاملات إضافية.");
        }
        if (token == null || !token.matches("[A-Za-z0-9_-]{32,128}")) {
            throw new ApiException("أدخل رمز الاقتران الذي يظهر في إعدادات برنامج الكمبيوتر.");
        }
        this.token = token.trim();
    }

    String origin() { return baseUrl; }
    ApiClient separateConnection() throws ApiException { return new ApiClient(baseUrl, token); }

    JSONObject events(long after) throws ApiException {
        return events(after, "");
    }

    JSONObject events(long after, String epoch) throws ApiException {
        String path = "/v1/events?after=" + Math.max(0, after);
        if (epoch.isEmpty()) return requireEvents(request("GET", path, null, null, null));
        try {
            return requireEvents(request("GET", path + "&epoch=" + encode(epoch), null, null, null));
        } catch (ApiException e) {
            if (closed || e.status != 400) throw e;
            // A legacy companion may reject the optional epoch. Fetch a new snapshot.
            return events(0);
        }
    }

    private static JSONObject requireEvents(JSONObject response) throws ApiException {
        if (response.optJSONArray("events") == null || response.optLong("cursor", -1) < 0) {
            throw new ApiException("رابط HTTPS لا يشير إلى خدمة المساعد الصحيحة.");
        }
        return response;
    }

    JSONObject post(String path, JSONObject payload) throws ApiException {
        byte[] bytes = payload.toString().getBytes(StandardCharsets.UTF_8);
        return request("POST", path, bytes, null, UUID.randomUUID().toString());
    }

    boolean reportSourceReceipt(String nonce, String digest, long size) {
        try {
            JSONObject payload = new JSONObject().put("nonce", nonce).put("sha256", digest).put("size", size);
            return Boolean.TRUE.equals(post("/v1/source-receipt", payload).opt("recorded"));
        } catch (Exception unavailable) {
            return false;
        }
    }

    JSONObject upload(File file) throws ApiException {
        if (file.length() <= 0 || file.length() > MAX_UPLOAD_BYTES) {
            throw new ApiException("حجم ZIP المسموح يصل إلى 20 MiB.");
        }
        return request("POST", "/v1/uploads", null, file, UUID.randomUUID().toString());
    }

    JSONObject desktop() throws ApiException { return desktop(""); }

    JSONObject desktop(String knownImage) throws ApiException {
        String path = knownImage.isEmpty() ? "/v1/desktop" : "/v1/desktop?image_id=" + encode(knownImage);
        return request("GET", path, null, null, null);
    }
    JSONObject capabilities() throws ApiException { return request("GET", "/v1/capabilities", null, null, null); }
    JSONObject desktopTaskQueue() throws ApiException {
        return request("GET", "/v1/desktop/task-queue", null, null, null);
    }

    JSONObject desktopTask(String id, String before) throws ApiException {
        if (!id.matches("[1-9][0-9]{0,17}")) throw new ApiException("رقم المهمة غير صالح.");
        if (before != null && !before.matches("[1-9][0-9]{0,17}")) {
            throw new ApiException("رقم الخطوة غير صالح.");
        }
        String query = before == null ? id : id + "&before=" + before;
        return request("GET", "/v1/desktop/task?id=" + query, null, null, null);
    }

    JSONObject chatDraftTarget() throws ApiException {
        return request("GET", "/v1/desktop?draft=chatgpt", null, null, null);
    }

    JSONObject desktopTextStatus(String id) throws ApiException {
        return request("GET", "/v1/desktop/text?id=" + encode(id), null, null, null);
    }

    JSONObject windows() throws ApiException {return request("GET","/v1/windows",null,null,null);}
    JSONObject dictation(File audio,String id)throws ApiException{
        if(audio.length()<12||audio.length()>2L*1024*1024)throw new ApiException("حجم التسجيل غير صالح أو يتجاوز 2 MiB.");
        return request("POST","/v1/dictation?id="+encode(id),null,audio,UUID.randomUUID().toString(),"audio/mp4");
    }
    interface LiveAudioWriter { void write(OutputStream output) throws Exception; }

    void relayAudioPreview(LiveAudioWriter writer, BooleanSupplier stopped, Runnable submitting) throws Exception {
        if (relay == null || closed) throw new ApiException("معاينة الصوت تتطلب اتصال وسيط الربط المشفّر.");
        relay.audioPreview(writer, stopped, submitting);
    }

    void liveAudio(int length, LiveAudioWriter writer) throws Exception {
        if (home == null || closed) throw new ApiException("يتطلب بث الميكروفون اقتران HTTPS المباشر.");
        ensureHomeOrigin();
        try {
            JSONObject route = requestAt(selectedOrigin, "GET", "/v1/desktop/live-audio", null, null, null, null);
            if (!route.optBoolean("ready", false)) throw new ApiException(liveAudioFailureMessage(503), 503);
        } catch (ApiException e) {
            // Older companions only support POST on this route.
            if (e.status != 404) {
                if (e.status > 0) throw new ApiException(liveAudioFailureMessage(e.status), e.status);
                throw e;
            }
        }
        HttpsURLConnection connection = (HttpsURLConnection) new URL(selectedOrigin + "/v1/desktop/live-audio").openConnection();
        active.set(connection);
        try {
            if (closed) throw new ApiException("انقطع الاتصال.");
            home.apply(connection);
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(5000);
            connection.setReadTimeout(12000);
            connection.setRequestMethod("POST");
            connection.setRequestProperty("Authorization", "Bearer " + token);
            connection.setRequestProperty("Content-Type", "application/octet-stream");
            connection.setDoOutput(true);
            connection.setFixedLengthStreamingMode(length);
            try (OutputStream output = connection.getOutputStream()) {
                writer.write(output);
            }
            int status = connection.getResponseCode();
            if (status != 200) throw new ApiException(liveAudioFailureMessage(status), status);
            try {
                verifyLiveAudioReceipt(readResponse(connection.getInputStream()), length);
            } catch (ApiException e) {
                throw e;
            } catch (Exception e) {
                throw new ApiException("تعذر التحقق من نتيجة بث الميكروفون. افحص مدخل الصوت في البرنامج.");
            }
        } finally {
            active.compareAndSet(connection, null);
            connection.disconnect();
        }
    }

    static void verifyLiveAudioReceipt(String body, int length) throws ApiException {
        try {
            if (Integer.valueOf(length).equals(new JSONObject(body).opt("received_bytes"))) return;
        } catch (org.json.JSONException ignored) {
            // An invalid response cannot confirm playback.
        }
        throw new ApiException("لم يؤكد Windows تشغيل المقطع كاملًا. افحص مدخل الصوت في البرنامج.");
    }

    static String liveAudioFailureMessage(int status) {
        switch (status) {
            case 401:
                return "رفض الكمبيوتر مفتاح الاقتران. أعد الربط قبل تشغيل الميكروفون.";
            case 403:
                return "فعّل التحكم بالكمبيوتر من إعدادات المساعد على Windows.";
            case 404:
                return "بث الميكروفون غير مفعّل على الكمبيوتر. افحص إعداد مخرج الصوت في Windows.";
            case 409:
                return "بث الميكروفون مشغول أو توقف قبل الاكتمال. افحص الاتصال ثم حاول مجددًا.";
            case 503:
                return "تعذر تشغيل مخرج الصوت على Windows. افحص الكابل الصوتي وتوفر الجهاز.";
            default:
                return "تعذر بث الميكروفون إلى الكمبيوتر (HTTP " + status + ").";
        }
    }

    JSONObject files(String path) throws ApiException {
        return request("GET", "/v1/files?path=" + encode(path), null, null, null);
    }
    static String encode(String value) {
        try { return java.net.URLEncoder.encode(value, "UTF-8"); }
        catch (Exception e) { throw new IllegalArgumentException("Invalid path"); }
    }
    JSONObject uploadFile(File file, String folder, String name) throws ApiException {
        if (file.length() > 256L * 1024 * 1024) throw new ApiException("الملف يتجاوز 256 MiB.");
        return request("POST", "/v1/files/upload?folder=" + encode(folder) + "&name=" + encode(name),
                null, file, UUID.randomUUID().toString(), "application/octet-stream");
    }
    void downloadFile(String path, OutputStream output) throws ApiException {
        if(relay!=null){relay.download(path,output);return;}
        HttpsURLConnection connection = null;
        try {
            ensureHomeOrigin();
            if (closed) throw new ApiException("انقطع الاتصال.");
            connection = (HttpsURLConnection) new URL((home==null?baseUrl:selectedOrigin) + "/v1/files/download?path=" + encode(path)).openConnection();
            active.set(connection);
            if(home!=null)home.apply(connection);
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(home==null?10000:5000); connection.setReadTimeout(35000);
            connection.setRequestProperty("Authorization", "Bearer " + token);
            int status = connection.getResponseCode();
            if (status != 200) throw new ApiException("تعذر تنزيل الملف (HTTP " + status + ").", status);
            long expected = connection.getContentLengthLong();
            if (expected < 0 || expected > 256L * 1024 * 1024) throw new ApiException("حجم الملف غير صالح أو يتجاوز 256 MiB.");
            long received = 0;
            try (InputStream input = connection.getInputStream()) {
                byte[] buffer = new byte[65536]; int count;
                while ((count = input.read(buffer)) != -1) {
                    received += count;
                    if (closed || received > expected) throw new ApiException("أُلغي التنزيل أو تغير حجم الملف.");
                    output.write(buffer, 0, count);progress.update(received,expected);
                }
            }
            if (received != expected) throw new ApiException("التنزيل غير مكتمل. أعد المحاولة.");
        } catch (ApiException e) { throw e; }
        catch (Exception e) { throw new ApiException("انقطع تنزيل الملف قبل حفظه. تحقّق من الاتصال وأعد المحاولة."); }
        finally { if (connection != null) { active.compareAndSet(connection,null); connection.disconnect(); } }
    }

    void close() {
        closed = true;
        if(relay!=null)relay.close();
        HttpsURLConnection connection = active.getAndSet(null);
        if (connection != null) connection.disconnect();
    }

    private JSONObject request(String method, String path, byte[] bytes, File file, String requestId)
            throws ApiException {
        return request(method, path, bytes, file, requestId, "application/zip");
    }

    private JSONObject request(String method, String path, byte[] bytes, File file, String requestId, String uploadMime)
            throws ApiException {
        if(relay!=null){
            if(closed)throw new ApiException("انقطع الاتصال.");
            JSONObject response=file==null?relay.http(method,path,bytes):relay.upload(file,path,uploadMime);
            if("POST".equals(method)&&response.optString("job_id","").isEmpty())throw new ApiException("الرد غير مكتمل؛ افحص المحادثة قبل إعادة الإرسال.");
            return response;
        }
        if(home!=null&&"GET".equals(method))return homeGet(path);
        ensureHomeOrigin();
        return requestAt(home==null?baseUrl:selectedOrigin,method,path,bytes,file,requestId,uploadMime);
    }

    private void ensureHomeOrigin()throws ApiException {
        if(home!=null&&selectedOrigin==null)homeGet("/v1/capabilities");
    }
    private JSONObject homeGet(String path)throws ApiException {
        java.util.List<String> candidates=new java.util.ArrayList<>();
        if(selectedOrigin!=null)candidates.add(selectedOrigin);
        for(String url:home.urls)if(!candidates.contains(url))candidates.add(url);
        int lastHttpStatus = -1;
        for(String url:candidates){
            try {
                JSONObject result = requestAt(url, "GET", path, null, null, null, "application/json");
                if (path.startsWith("/v1/events?")) requireEvents(result);
                selectedOrigin = url;
                return result;
            } catch (ApiException e) {
                if (closed || (e.status >= 0 && e.status != 502 && e.status != 503 && e.status != 504)) throw e;
                if (e.status >= 0) lastHttpStatus = e.status;
            }
        }
        selectedOrigin=null;
        throw new ApiException("تعذر الوصول المباشر للكمبيوتر. داخل البيت افحص Wi-Fi والجدار الناري؛ من الخارج افحص عنوان الراوتر وتوجيه المنفذ. تحقق أيضاً من وقت الجهازين وهوية QR.", lastHttpStatus);
    }
    private JSONObject requestAt(String address,String method,String path,byte[] bytes,File file,String requestId,String uploadMime)throws ApiException {
        HttpsURLConnection connection = null;
        try {
            if (closed) throw new ApiException("انقطع الاتصال؛ أعد الربط أولاً.");
            connection = (HttpsURLConnection) new URL(address + path).openConnection();
            active.set(connection);
            if (closed) throw new ApiException("انقطع الاتصال؛ أعد الربط أولاً.");
            connection.setInstanceFollowRedirects(false);
            connection.setConnectTimeout(home==null?10000:5000);
            connection.setReadTimeout(35000);
            if(home!=null)home.apply(connection);
            connection.setRequestMethod(method);
            connection.setRequestProperty("Authorization", "Bearer " + token);
            connection.setRequestProperty("Accept", "application/json");
            if (requestId != null) connection.setRequestProperty("X-Request-ID", requestId);
            if ("POST".equals(method)) {
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", file == null ? "application/json; charset=utf-8" : uploadMime);
                connection.setFixedLengthStreamingMode(file == null ? bytes.length : file.length());
                try (OutputStream output = connection.getOutputStream()) {
                    if (file == null) {
                        output.write(bytes);
                    } else {
                        try (InputStream input = new FileInputStream(file)) {
                            byte[] buffer = new byte[65536];
                            int count;
                            long written = 0;
                            while ((count = input.read(buffer)) != -1) {
                                written += count;
                                if (written > ("audio/mp4".equals(uploadMime)?2L*1024*1024:"application/zip".equals(uploadMime) ? MAX_UPLOAD_BYTES : 256L * 1024 * 1024) || closed) throw new ApiException("أُلغي إرسال الملف.");
                                output.write(buffer, 0, count);progress.update(written,file.length());
                            }
                        }
                    }
                }
            }
            int status = connection.getResponseCode();
            InputStream stream = status >= 200 && status < 300 ? connection.getInputStream() : connection.getErrorStream();
            JSONObject response;
            try {
                response = new JSONObject(readResponse(stream));
            } catch (ApiException e) {
                throw e;
            } catch (Exception e) {
                if (status < 200 || status >= 300) throw new ApiException("تعذر تنفيذ الطلب (HTTP " + status + ").", status);
                throw new ApiException("رد غير صالح من خدمة الكمبيوتر. افحص عنوان الاتصال.");
            }
            if (status < 200 || status >= 300) {
                String error = response.optString("error", "");
                if (status == 404 && (path.startsWith("/v1/desktop") || path.startsWith("/v1/files")||path.startsWith("/v1/windows")||path.startsWith("/v1/dictation")))
                    error = "حدّث برنامج الكمبيوتر إلى نسخة 5.0 لتفعيل أدوات التحكم والإملاء الجديدة.";
                if (error.isEmpty()) error = "تعذر تنفيذ الطلب (HTTP " + status + ").";
                error = error.replace(token, "[hidden]");
                throw new ApiException(error.substring(0, Math.min(400, error.length())), status);
            }
            if ("POST".equals(method) && response.optString("job_id", "").isEmpty()) {
                throw new ApiException("رد الكمبيوتر غير مكتمل؛ افحص حالة الطلب قبل إعادة إرساله.");
            }
            return response;
        } catch (ApiException e) {
            throw e;
        } catch (Exception e) {
            // URL/request exceptions can contain the address or credential. Only
            // display a fixed message; never log exception objects or headers.
            throw new ApiException("تعذر الاتصال. افحص الإنترنت ورابط HTTPS وتشغيل برنامج الكمبيوتر. " +
                    ("POST".equals(method) ? "إذا أرسلت أمراً، راجع المحادثة قبل تكراره؛ قد يكون وصل للكمبيوتر." : ""));
        } finally {
            if (connection != null) {
                active.compareAndSet(connection, null);
                connection.disconnect();
            }
        }
    }

    private String readResponse(InputStream stream) throws Exception {
        if (stream == null) return "{}";
        try (InputStream input = stream; ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) != -1) {
                if (bytes.size() + count > MAX_RESPONSE_BYTES) throw new ApiException("رد الكمبيوتر أكبر من الحد المسموح.");
                bytes.write(buffer, 0, count);
            }
            return bytes.toString(StandardCharsets.UTF_8.name());
        }
    }
}
