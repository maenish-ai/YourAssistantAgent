package ai.maenish.cloud;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.*;
import android.graphics.drawable.GradientDrawable;
import java.io.*;
import java.net.*;
import java.util.UUID;
import java.util.concurrent.*;
import org.json.JSONObject;
import static java.nio.charset.StandardCharsets.UTF_8;

public class MainActivity extends Activity {
    EditText host, token, prompt;
    TextView result, status;
    Spinner choices;
    private final java.util.ArrayList<String> targets = new java.util.ArrayList<>();
    android.app.AlertDialog confirmation;
    Button table, images, download, makeAd, calculate;
    byte[] pendingArchive;
    private String pendingDigest;
    private String csv;
    Button direct, projects, search, follow, send, retry, demo, sync, invoice;
    private LinearLayout panel;
    private Store store;
    private final ExecutorService work = Executors.newSingleThreadExecutor();
    private final android.os.Handler timer = new android.os.Handler(android.os.Looper.getMainLooper());
    private int epoch;
    private JSONObject selectedAttachment;
    private int dp(int n) { return Math.round(n * getResources().getDisplayMetrics().density); }
    private <T extends TextView> T add(T view, String text, int size, int color, int bg) {
        view.setText(text);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setPadding(dp(14), dp(12), dp(14), dp(12));
        GradientDrawable shape = new GradientDrawable();
        shape.setCornerRadius(dp(16));
        shape.setColor(bg);
        view.setBackground(shape);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2);
        p.topMargin = dp(10);
        panel.addView(view, p);
        return view;
    }
    private EditText field(String hint) {
        EditText v = add(new EditText(this), "", 16, 0xff142f35, -1);
        v.setHint(hint);
        v.setHintTextColor(0xff53696e);
        v.setSaveEnabled(false);
        v.setSingleLine(true);
        return v;
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(0xffedf5f3);
        panel = new LinearLayout(this);
        panel.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setPadding(dp(18),dp(36),dp(18),dp(42));
        scroll.addView(panel);
        setContentView(scroll);
        add(new TextView(this), "مساعدي السحابي", 27, 0xff103f43, 0);
        add(new TextView(this), BuildConfig.VERSION_NAME + "  •  جديد • إنشاء مشروع فواتير دون خادم", 14, 0xff306468, 0);
        host = field("عنوان خادمك الخاص  https://");
        host.setTextDirection(View.TEXT_DIRECTION_LTR);
        token = field("مفتاح الاتصال أو رمز الاقتران");
        token.setInputType(129);
        host.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) { token.setText(""); }
            public void afterTextChanged(android.text.Editable s) {}
        });
        prompt = field("مثلاً  قائمة خبز، حليب، تفاح");
        prompt.setSingleLine(false);
        prompt.setMinLines(2);
        direct = add(new Button(this), "اسأل بدون خادم", 17, -1, 0xff174943);
        direct.setOnClickListener(v -> {
            String q=prompt.getText().toString().trim();
            String key=token.getText().toString().trim(), address=host.getText().toString().trim();
            if(q.isEmpty() || q.length()>2000 || (!key.isEmpty() && q.contains(Pairing.secret(key))) || (!address.isEmpty() && q.contains(address))) {
                status.setText("اكتب سؤالاً عاماً حتى ٢٠٠٠ حرف دون العنوان أو المفتاح");
                return;
            }
            confirmation=new android.app.AlertDialog.Builder(this).setTitle("إرسال إلى Pollinations Classic؟")
                .setMessage("سؤال عام فقط. تجنّب البيانات الخاصة. الحصة المشتركة ٣٠ رداً يومياً.\n\n"+q)
                .setNegativeButton("إلغاء",null).setPositiveButton("إرسال",(d,i)->askPublic(q)).show();
        });
        invoice = add(new Button(this), "مشروع فواتير ZIP بدون خادم", 16, -1, 0xff00685c);
        invoice.setOnClickListener(v -> {
            String shop=prompt.getText().toString().trim();
            if (!shop.matches("[ء-غف-ي0-9 ]{1,40}")) {
                status.setText("اكتب اسم المتجر فقط بالعربية حتى ٤٠ حرفاً، مثل متجر الورد");
                return;
            }
            try {
                byte[] bytes=invoiceZip(getAssets(),shop);
                byte[] hash=java.security.MessageDigest.getInstance("SHA-256").digest(bytes);
                pendingDigest=String.format(java.util.Locale.ROOT,"%064x",new java.math.BigInteger(1,hash));
                pendingArchive=bytes;
                status.setText("اختر مكان الحفظ ثم فك الضغط وافتح index.html");
                startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE).setType("application/zip")
                    .putExtra(Intent.EXTRA_TITLE,"invoice.zip"),19);
            } catch (Exception e) {
                pendingArchive=null; pendingDigest=null;
                status.setText("تعذر تجهيز الفواتير أو فتح منتقي الملفات");
            }
        });
        send = add(new Button(this), "إرسال ذكي", 17, -1, 0xff00685c);
        calculate = add(new Button(this), "إنشاء مشروع حاسبة", 16, -1, 0xff00685c);
        calculate.setOnClickListener(v -> {
            if (prompt.getText().toString().split("[|]",-1).length!=4) {
                status.setText("مثال: حاسبة الخصم | السعر | النسبة | x*(1-y/100)");
                return;
            }
            submit(false,false,false,null,true);
        });
        images = add(new Button(this), "إنشاء ٣ صور", 16, -1, 0xff00685c);
        images.setOnClickListener(v -> {
            String approved=prompt.getText().toString().trim();
            confirmation=new android.app.AlertDialog.Builder(this)
            .setMessage("سيُرسل الوصف إلى Pollinations Classic المجاني وقد يُحفظ مع الصور علناً. لا تضع معلومات خاصة.\n\n"+approved)
            .setNegativeButton("إلغاء",null)
            .setPositiveButton("إنشاء الصور",(d,w)->{
                    if(approved.equals(prompt.getText().toString().trim())) submit(false,false,true);
                }).show();
        });
        makeAd = add(new Button(this), "إعلان من الصور • ٣٠ ثانية", 16, -1, 0xff00685c);
        makeAd.setVisibility(View.GONE);
        download = add(new Button(this), "حفظ الصور الثلاث • ZIP", 16, -1, 0xff00685c);
        download.setVisibility(View.GONE);
        search = add(new Button(this), "بحث في ويكيبيديا العربية", 16, 0xff174943, 0xffd3eae6);
        projects = add(new Button(this), "بحث في مشاريع GitHub", 16, 0xff174943, 0xffd3eae6);
        View.OnClickListener confirmSearch = v -> {
            boolean github = v == projects;
            String query=prompt.getText().toString().trim();
            if (query.isEmpty() || query.length()>160 || query.contains("\n")) {
                status.setText("اكتب عبارة بحث في سطر واحد حتى ١٦٠ حرفاً"); return;
            }
            confirmation = new android.app.AlertDialog.Builder(this).setTitle(github ? "إرسال إلى GitHub؟" : "إرسال إلى ويكيبيديا العربية؟")
                .setMessage("سيُرسل هذا النص فقط للبحث العام. تجنّب المعلومات الخاصة.\n\n"+query)
                .setNegativeButton("إلغاء",null)
                .setPositiveButton("بحث",(dialog,which)->searchPublic(query,github)).show();
        };
        projects.setOnClickListener(confirmSearch);
        search.setOnClickListener(confirmSearch);
        status = add(new TextView(this), "أدخل بيانات خادمك الموثوق للبدء", 15, 0xff235259, 0);
        result = add(new TextView(this), "", 18, 0xff173c40, -1);
        result.setTextIsSelectable(true);
        retry = add(new Button(this), "استعادة آخر مهمة", 15, 0xff174943, 0xffd3eae6);
        choices = new Spinner(this);
        panel.addView(choices, new LinearLayout.LayoutParams(-1, dp(52)));
        choices.setEnabled(false);
        follow = add(new Button(this), "متابعة الرد المختار", 16, 0xff174943, 0xffd3eae6);
        setFollow(false);
        follow.setOnClickListener(v -> submit(false, true));
        token.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) { setFollow(false); download.setVisibility(View.GONE); makeAd.setVisibility(View.GONE); }
            public void afterTextChanged(android.text.Editable s) {}
        });
        sync = add(new Button(this), "تحديث سجل الجهازين", 15, 0xff174943, 0xffd3eae6);
        sync.setOnClickListener(v -> submit(true, false));
        demo = add(new Button(this), "تجربة محلية • تحويل النص إلى قائمة", 15, 0xff174943, 0xffd3eae6);
        demo.setOnClickListener(v -> {
            setFollow(false);
            String input = prompt.getText().toString().trim();
            if (input.isEmpty()) input = "خبز، حليب، تفاح";
            StringBuilder list = new StringBuilder();
            for (String item : input.split("[،,\n]")) {
                if (!item.trim().isEmpty()) list.append("☐ ").append(item.trim()).append("\n");
            }
            clearTable();
            result.setText(list.toString().trim());
            status.setText("تجربة محلية بدون نموذج أو اتصال");
        });
        Button export = add(new Button(this), "حفظ النص الظاهر • TXT", 15, 0xff174943, 0xffd3eae6);
        table = add(new Button(this), "حفظ جدول البحث • CSV", 15, 0xff174943, 0xffd3eae6);
        table.setVisibility(View.GONE);
        table.setOnClickListener(v -> chooseFile(csv, "text/csv", "research.csv"));
        export.setOnClickListener(v -> {
            if (result.length() == 0) { status.setText("لا يوجد نص للحفظ"); return; }
            chooseFile(result.getText().toString(), "text/plain", "assistant.txt");
        });
        send.setOnClickListener(v -> submit(false, false));
        retry.setOnClickListener(v -> restore());
        restore();
    }
    static byte[] invoiceZip(android.content.res.AssetManager assets,String shop) throws IOException {
        if (shop.trim().isEmpty() || !shop.matches("[ء-غف-ي0-9 ]{1,40}")) throw new IOException();
        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
        try (java.util.zip.ZipOutputStream zip=new java.util.zip.ZipOutputStream(bytes)) {
            for (String name:new String[]{"index.html","calculator.wat","tests.csv"}) {
                try (InputStream stream=assets.open(name)) {
                    String source=new String(Attachment.read(stream,-1),UTF_8);
                    zip.putNextEntry(new java.util.zip.ZipEntry(name));
                    zip.write(source.replace("اسم المنشأة",shop).getBytes(UTF_8));
                    zip.closeEntry();
                }
            }
        }
        return bytes.toByteArray();
    }
    private String snapshot;
    private void chooseFile(String text, String mime, String name) {
        if (text == null) return;
        snapshot = text;
        Intent picker = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(mime).putExtra(Intent.EXTRA_TITLE, name);
        try { startActivityForResult(picker, 18); }
        catch (android.content.ActivityNotFoundException e) {
            snapshot = null;
            status.setText("لا يوجد تطبيق لاختيار الملف");
        }
    }
    private void clearTable() {
        csv = null;
        table.setVisibility(View.GONE);
    }
    static void writeText(OutputStream out, String value) throws IOException {
        out.write(value.getBytes(UTF_8));
    }
    @Override protected void onActivityResult(int request, int code, Intent data) {
        super.onActivityResult(request, code, data);
        if (request == 19) {
            final byte[] archive = pendingArchive;
            final String digest = pendingDigest;
            pendingDigest = null;
            pendingArchive = null;
            if (code != RESULT_OK || data == null || data.getData() == null) return;
            if (archive == null || digest == null || !"content".equals(data.getData().getScheme())) {
                status.setText("أعد تنزيل الملف للحفظ"); return;
            }
            work.execute(() -> {
                try {
                    try (OutputStream out = getContentResolver().openOutputStream(data.getData(),"wt")) {
                        if (out == null) throw new IOException();
                        out.write(archive);
                    }
                    try (InputStream in = getContentResolver().openInputStream(data.getData())) {
                        boolean match=Attachment.matches(in,archive);
                        runOnUiThread(() -> status.setText(match ? "تم التحقق من الحفظ • "+digest.substring(0,12)
                            : "تعذّر مطابقة الملف المحفوظ. اختر وجهة محلية وأعد الحفظ"));
                    } catch (Exception e) {
                        runOnUiThread(() -> status.setText("اكتملت الكتابة وتعذّرت إعادة القراءة للتحقق"));
                    }
                } catch (Exception e) { runOnUiThread(() -> status.setText("تعذّر حفظ الملف")); }
            });
            return;
        }
        if (request != 18) return;
        final String text = snapshot;
        snapshot = null;
        if (code != RESULT_OK || data == null || data.getData() == null) return;
        if (text == null || !"content".equals(data.getData().getScheme())) {
            status.setText("أعد اختيار الملف للحفظ"); return;
        }
        work.execute(() -> {
            try {
                try (OutputStream out = getContentResolver().openOutputStream(data.getData(), "wt")) {
                    if (out == null) throw new IOException();
                    writeText(out, text);
                }
                runOnUiThread(() -> status.setText("تم حفظ الملف"));
            } catch (IOException | RuntimeException e) {
                runOnUiThread(() -> status.setText("تعذّر حفظ الملف"));
            }
        });
    }
    private void setFollow(boolean enabled) {
        if (!enabled) {
            selectedAttachment=null;
            choices.setOnItemSelectedListener(null);
            download.setVisibility(View.GONE);
            makeAd.setVisibility(View.GONE);
        }
        follow.setEnabled(enabled);
        choices.setEnabled(enabled);
    }
    private String attachmentLabel(JSONObject turn) {
        JSONObject delivery=turn.optJSONObject("delivery");
        if (delivery==null) return "";
        return delivery.has("project_sha256")?"[مشروع] ":delivery.has("video_sha256")?"[فيديو] ":"[صور] ";
    }
    private void selectAttachment(JSONObject account, JSONObject turn, String id, int generation) {
        if (generation!=epoch || !follow.isEnabled()) return;
        selectedAttachment=null;
        download.setVisibility(View.GONE);
        makeAd.setVisibility(View.GONE);
        JSONObject delivery=turn.optJSONObject("delivery");
        if (delivery==null) { status.setText("الرد المختار بلا مرفق"); return; }
        try {
            boolean video=delivery.has("video_sha256");
            boolean calc=delivery.has("project_sha256");
            String digest=delivery.getString(calc?"project_sha256":video?"video_sha256":"archive_sha256");
            if (!digest.matches("[a-f0-9]{64}")) throw new IOException();
            JSONObject target=new JSONObject().put("host",account.getString("host"))
                    .put("token",account.getString("token")).put("id",id);
            selectedAttachment=target;
            download.setText(calc?"حفظ المشروع ZIP":video?"حفظ الإعلان MP4":"حفظ الصور الثلاث ZIP");
            if (!video && !calc) {
                makeAd.setOnClickListener(v -> submit(false,false,false,id));
                makeAd.setVisibility(View.VISIBLE);
            }
            String source=delivery.optString("source_sha256","");
            if (video && source.matches("[a-f0-9]{64}")) {
                download.setText("حفظ الإعلان أو الصور");
                download.setOnClickListener(v -> {
                    confirmation=new android.app.AlertDialog.Builder(this).setTitle("اختيار الملف")
                        .setItems(new String[]{"الإعلان MP4","الصور الثلاث ZIP"},(dialog,index) -> {
                            if (selectedAttachment==target)
                                saveImages(target,index==0?digest:source,generation,index==0,false);
                        }).setNegativeButton("إلغاء",null).show();
                });
            } else download.setOnClickListener(v -> saveImages(target,digest,generation,video,calc));
            download.setEnabled(true);
            download.setVisibility(View.VISIBLE);
            status.setText(calc?"مشروع الحاسبة جاهز للحفظ":video?"الفيديو جاهز للحفظ":"للإعلان اكتب اسمك التجاري | وصف قصير | دعوة للتواصل");
        } catch(Exception e) { status.setText("بيانات المرفق غير صالحة"); }
    }
    private void fillChoices(JSONObject account, JSONObject reply, org.json.JSONArray history, int generation) throws Exception {
        String current=account.getString("id");
        java.util.ArrayList<JSONObject> turns=new java.util.ArrayList<>();
        turns.add(reply);
        java.util.ArrayList<String> labels = new java.util.ArrayList<>();
        targets.clear();
        targets.add(current);
        labels.add("الحالي • " + attachmentLabel(reply) + reply.getString("prompt"));
        for (int i = history == null ? -1 : history.length()-1; i>=0; i--) {
            JSONObject turn = history.getJSONObject(i);
            if (turn.isNull("result") || turn.isNull("id")) continue;
            String id = turn.getString("id");
            if (!UUID.fromString(id).toString().equals(id)) throw new IOException();
            turns.add(turn);
            labels.add("سابق " + targets.size() + " • " + attachmentLabel(turn) + turn.getString("prompt"));
            targets.add(id);
        }
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, labels);
        adapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        choices.setAdapter(adapter);
        choices.setSelection(0);
        setFollow(true);
        selectAttachment(account,reply,current,generation);
        choices.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            int last=0;
            public void onNothingSelected(AdapterView<?> parent) {}
            public void onItemSelected(AdapterView<?> parent, View view, int position, long row) {
                if (last==position || generation!=epoch || position<0 || position>=turns.size()) return;
                last=position;
                selectAttachment(account,turns.get(position),targets.get(position),generation);
            }
        });
    }
    private void restore() {
        try {
            if (store == null) store = new Store(this);
            JSONObject job = store.load();
            if (job == null) { retry.setVisibility(View.GONE); return; }
            host.setText(job.getString("host"));
            token.setText(job.getString("token"));
            if (job.optBoolean("draft")) {
                prompt.setText(job.getString("prompt"));
                status.setText("مسودة لم تُنفذ");
                return;
            }
            fetch(job, ++epoch, 0);
        } catch (Exception e) { status.setText("تعذّر فتح التخزين الآمن"); }
    }
    private void saveImages(JSONObject job, String digest, int generation, boolean video, boolean calc) {
        if (!host.getText().toString().trim().equals(job.optString("host")) ||
                !token.getText().toString().trim().equals(job.optString("token"))) return;
        download.setEnabled(false);
        status.setText("جارٍ تنزيل الملف والتحقق منها…");
        work.execute(() -> {
            try {
                String id = UUID.fromString(job.getString("id")).toString();
                URL url = new URL(job.getString("host")+"/artifacts/"+id+(calc?"/project.zip":video?"/ad.mp4":"/images.zip"));
                HttpURLConnection c = (HttpURLConnection)url.openConnection();
                byte[] bytes;
                try {
                    c.setInstanceFollowRedirects(false);
                    c.setConnectTimeout(8000);
                    c.setReadTimeout(30000);
                    Pairing.authorize(c,job.getString("token"));
                    if (c.getResponseCode()!=200) throw new IOException();
                    try (InputStream in=c.getInputStream()) {
                        bytes=Attachment.read(in,c.getContentLengthLong());
                    }
                } finally { c.disconnect(); }
                byte[] hash=java.security.MessageDigest.getInstance("SHA-256").digest(bytes);
                if (!new java.math.BigInteger(1,hash).equals(new java.math.BigInteger(digest,16))) throw new IOException();
                runOnUiThread(() -> {
                    if (generation!=epoch || selectedAttachment!=job || download.getVisibility()!=View.VISIBLE) return;
                    download.setEnabled(true);
                    pendingDigest=digest;
                    pendingArchive=bytes;
                    status.setText("اختر مكان الحفظ");
                    try {
                        startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                            .addCategory(Intent.CATEGORY_OPENABLE).setType(video?"video/mp4":"application/zip")
                            .putExtra(Intent.EXTRA_TITLE,calc?"project.zip":video?"ad.mp4":"images.zip"),19);
                    } catch (RuntimeException e) { pendingArchive=null; pendingDigest=null; status.setText("تعذّر فتح منتقي الملفات"); }
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    if (generation!=epoch || selectedAttachment!=job) return;
                    download.setEnabled(true);
                    status.setText("تعذّر تنزيل الملف أو التحقق منها");
                });
            }
        });
    }
    private void submit(boolean latest, boolean continuation) { submit(latest,continuation,false); }
    private void submit(boolean latest, boolean continuation, boolean createImages) {
        submit(latest,continuation,createImages,null);
    }
    private void submit(boolean latest, boolean continuation, boolean createImages, String source) {
        submit(latest,continuation,createImages,source,false);
    }
    private void submit(boolean latest, boolean continuation, boolean createImages, String source, boolean project) {
        String base = host.getText().toString().trim();
        String secret = token.getText().toString().trim();
        String text = prompt.getText().toString().trim();
        if (createImages && (text.getBytes(UTF_8).length>1200 || text.contains("\n") || text.contains("\r"))) {
            status.setText("اكتب وصفاً بسطر واحد حتى ١٢٠٠ بايت"); return;
        }
        if (!base.matches("https://[a-zA-Z0-9.-]+(:[0-9]{1,5})?") ||
                !Pairing.valid(secret) || (!latest && (text.isEmpty() || text.getBytes(UTF_8).length > 8192))) {
            status.setText("تحقق من عنوان HTTPS والمفتاح والطلب حتى ٨١٩٢ بايت");
            return;
        }
        try {
            JSONObject job = new JSONObject().put("host",base).put("token",secret)
                    .put("id",UUID.randomUUID().toString()).put("prompt",text);
            if (source!=null) {
                String[] parts=text.split("[|]",-1);
                boolean valid=parts.length==3;
                for(String part:parts) valid &= part.trim().matches("[ء-غف-ْ٠-٩0-9 ،؟!.]{1,24}") && part.matches(".*[ء-غف-ي].*");
                if(!valid) {
                    status.setText("اكتب ثلاث عبارات عربية حتى ٢٤ حرفاً لكل منها مثل شراع | رحلة عند الشروق | راسلنا للحجز");
                    return;
                }
                job.put("ad",true).put("parent",source);
            }
            if (project) job.put("calculator",true);
            if (createImages) job.put("images",true);
            if (continuation) {
                JSONObject prior = store.load();
                if (!follow.isEnabled() || prior.has("prompt") || !base.equals(prior.getString("host"))
                        || !secret.equals(prior.getString("token"))) throw new IOException();
                if (!targets.get(0).equals(prior.getString("id"))) throw new IOException();
                job.put("parent", targets.get(choices.getSelectedItemPosition()));
            }
            if (latest) {
                job.put("id", "latest");
                job.remove("prompt");
            } else {
                store.save(job);
                prompt.setText("");
            }
            result.setText("");
            fetch(job, ++epoch, 0);
        } catch (Exception e) { status.setText("لم يُحفظ الطلب ولم يُرسل"); }
    }
    static String publicBody(String q) throws Exception {
        JSONObject turn=new JSONObject().put("role","user").put("content",q);
        return new JSONObject().put("messages",new org.json.JSONArray().put(turn)).toString();
    }
    private void askPublic(String q) {
        busy(true);
        int ticket=++epoch;
        status.setText("بانتظار Pollinations…");
        work.execute(() -> {
            String message="تعذّر الحصول على رد نصي. حاول لاحقاً";
            String answer=null;
            HttpURLConnection c=null;
            try {
                android.content.SharedPreferences prefs=getSharedPreferences("direct",MODE_PRIVATE);
                long now=System.currentTimeMillis();
                if(prefs.getLong("until",0)>now) {
                    message="انتظر انتهاء مهلة الخدمة قبل السؤال التالي";
                } else {
                    if(!prefs.edit().putLong("until",now+46000).commit()) throw new IOException();
                    c=(HttpURLConnection)new URL("https://text.pollinations.ai/").openConnection();
                    c.setInstanceFollowRedirects(false);
                    c.setUseCaches(false);
                    c.setConnectTimeout(15000);
                    c.setReadTimeout(60000);
                    c.setRequestMethod("POST");
                    c.setDoOutput(true);
                    c.setRequestProperty("Content-Type","application/json");
                    byte[] body=publicBody(q).getBytes(UTF_8);
                    c.setFixedLengthStreamingMode(body.length);
                    try(OutputStream out=c.getOutputStream()) { out.write(body); }
                    int code=c.getResponseCode();
                    long seconds=c.getHeaderFieldInt("Retry-After",-1);
                    long until=seconds>=0 ? System.currentTimeMillis()+seconds*1000L : c.getHeaderFieldDate("Retry-After",0);
                    if(until>now+46000) prefs.edit().putLong("until",until).commit();
                    if(code==402 || code==429) message="الخدمة المجانية مشغولة أو انتهت الحصة. حاول لاحقاً";
                    else if(code==200 && "text/plain".equalsIgnoreCase(c.getContentType().split(";")[0].trim())) {
                        try(InputStream in=c.getInputStream()) {
                            ByteArrayOutputStream data=new ByteArrayOutputStream();
                            byte[] buf=new byte[4096];
                            int n;
                            while((n=in.read(buf))!=-1) {
                                if(data.size()+n>65536) throw new IOException();
                                data.write(buf,0,n);
                            }
                            String reply=new String(data.toByteArray(),UTF_8).trim();
                            if(!reply.isEmpty()) {
                                answer=reply;
                                message="رد Pollinations • راجع المعلومات قبل استخدامها";
                            }
                        }
                    }
                }
            } catch(Exception ignored) {
                // Keep the generic error. Never display request details.
            } finally { if(c!=null) c.disconnect(); }
            String info=message, text=answer;
            runOnUiThread(() -> {
                if(ticket!=epoch) return;
                busy(false);
                if(text!=null) result.setText(text);
                status.setText(info);
            });
        });
    }
    private void searchPublic(String query, boolean github) {
        busy(true);
        int ticket=++epoch;
        status.setText("جارٍ البحث…");
        work.execute(() -> {
            try {
                Wiki.Results hits=Wiki.search(query,github);
                runOnUiThread(() -> {
                    if (ticket!=epoch) return;
                    busy(false);
                    result.setText(hits.text);
                    if (hits.count>0) {
                        csv=hits.csv.toString();
                        table.setVisibility(View.VISIBLE);
                    }
                    result.setMovementMethod(android.text.method.LinkMovementMethod.getInstance());
                    status.setText("نتائج البحث • اضغط على الرابط لفتح المصدر");
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    if (ticket!=epoch) return;
                    busy(false);
                    status.setText("تعذّر البحث. تحقق من الاتصال أو حاول لاحقاً");
                });
            }
        });
    }
    private void busy(boolean active) {
        direct.setEnabled(!active);
        calculate.setEnabled(!active);
        images.setEnabled(!active);
        if (active) { download.setVisibility(View.GONE); makeAd.setVisibility(View.GONE); }
        projects.setEnabled(!active);
        search.setEnabled(!active);
        if (active) { clearTable(); setFollow(false); }
        sync.setEnabled(!active);
        demo.setEnabled(!active);
        invoice.setEnabled(!active);
        send.setEnabled(!active);
        retry.setVisibility(active ? View.GONE : View.VISIBLE);
        host.setEnabled(!active);
        token.setEnabled(!active);
    }
    private void review(JSONObject job,JSONObject response,int generation) throws Exception {
        if(!job.has("prompt") || job.has("parent") || job.optBoolean("images") || job.optBoolean("calculator")
                || !job.getString("prompt").equals(response.getString("prompt"))) throw new IOException();
        String action=response.getString("action"), spec=response.getString("result");
        job.put("draft",true);
        store.save(job);
        prompt.setText(job.getString("prompt"));
        busy(false);
        if ("clarify".equals(action)) {
            result.setText(spec);
            status.setText("وضّح الطلب");
            return;
        }
        boolean calc="calculator".equals(action), campaign="campaign".equals(action);
        if(!calc && !campaign && !"images".equals(action)) throw new IOException();
        String[] parts=spec.split("\n",-1);
        if(parts.length!=(campaign?2:1) || spec.length()>800) throw new IOException();
        String message=calc?"إنشاء واختبار حاسبة على خادمك وحفظها بصيغة ZIP.\n\n"+spec:
                "توليد ٣ صور. سيُرسل الوصف التالي إلى Pollinations Classic وقد يُخزّن علناً. تجنّب المعلومات الخاصة.\n\n"+parts[0]+
                (campaign?"\n\nتركيب إعلان ٣٠ ثانية على خادمك بهذه العبارات\n"+parts[1]:"");
        status.setText("مسودة لم تُنفذ");
        confirmation=new android.app.AlertDialog.Builder(this).setTitle("مراجعة الخطة قبل التنفيذ")
            .setMessage(message).setNegativeButton("إلغاء",null)
            .setPositiveButton("تنفيذ",(d,w)->{
                if(generation!=epoch || !host.getText().toString().trim().equals(job.optString("host"))
                        || !token.getText().toString().trim().equals(job.optString("token"))) return;
                try {
                    job.remove("draft");
                    job.put("prompt",spec).put("images",!calc).put("calculator",calc).put("campaign",campaign);
                    store.save(job);
                    prompt.setText("");
                    fetch(job,++epoch,0);
                } catch(Exception e) { status.setText("لم تُحفظ الخطة ولم تُرسل"); }
            }).show();
    }
    private void fetch(JSONObject job, int generation, int count) {
        busy(true);
        if (count==0) status.setText(job.has("prompt") ? "جارٍ الإرسال…" : "استلم الخادم طلبك…");
        work.execute(() -> {
            try {
                JSONObject response = request(job);
                runOnUiThread(() -> {
                    if (generation != epoch) return;
                    try {
                        if(response.has("action")) { review(job,response,generation); return; }
                        if ("latest".equals(job.getString("id"))) {
                            String id = response.getString("id");
                            if (!UUID.fromString(id).toString().equals(id)) throw new IOException();
                            job.put("id", id);
                            store.save(job);
                        }
                        if (job.has("prompt")) {
                            job.remove("prompt");
                            store.save(job);
                        }
                        StringBuilder transcript = new StringBuilder();
                        org.json.JSONArray history = response.optJSONArray("history");
                        for (int i = 0; history != null && i < history.length(); i++) {
                            JSONObject turn = history.getJSONObject(i);
                            transcript.append("أنت • ").append(turn.getString("prompt"))
                                .append("\nالمساعد • ").append(turn.isNull("result") ? "قيد التنفيذ…" : turn.getString("result"))
                                .append("\n\n");
                        }
                        result.setText(transcript.append("أنت • ").append(response.getString("prompt")));
                        if (!response.isNull("result")) {
                            result.append("\nالمساعد • " + response.getString("result"));
                            busy(false);
                            fillChoices(job,response,history,generation);
                        } else if (count < (response.has("image_state") ? 400 : 100)) {
                            status.setText(response.optString("progress_text","استلم الخادم طلبك…"));
                            timer.postDelayed(() -> fetch(job, generation, count + 1), 2000);
                        } else {
                            status.setText("ما زالت المهمة معلّقة. استعدها لاحقاً");
                            busy(false);
                        }
                    } catch (Exception e) { busy(false); status.setText("تعذّر حفظ حالة المهمة"); }
                });
            } catch (Exception e) {
                runOnUiThread(() -> {
                    if (generation != epoch) return;
                    busy(false);
                    status.setText("تعذّر الاتصال. استعد آخر مهمة قبل إرسال طلب جديد");
                });
            }
        });
    }
    private JSONObject request(JSONObject job) throws Exception {
        String path = job.has("prompt") && job.has("parent")
                ? "/follow/" + job.getString("id") + "/" + job.getString("parent")
                : "/jobs/" + job.getString("id");
        boolean publish = job.has("prompt") && job.optBoolean("images");
        if (job.has("prompt") && job.optBoolean("calculator")) path="/projects/"+job.getString("id");
        else if (job.has("prompt") && job.optBoolean("ad")) path="/ads/"+job.getString("id")+"/"+job.getString("parent");
        else if (publish) path=(job.optBoolean("campaign")?"/campaigns/":"/images/")+job.getString("id");
        HttpURLConnection c = (HttpURLConnection) new URL(job.getString("host") + path).openConnection();
        try {
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(8000);
            c.setReadTimeout(10000);
            c.setRequestProperty("X-Recent-Jobs", "1");
            Pairing.authorize(c,job.getString("token"));
            if (job.has("prompt")) {
                if (path.startsWith("/jobs/")) c.setRequestProperty("X-Plan","arabic-v1");
                if (publish) c.setRequestProperty("X-Public-Consent","pollinations-public-v1");
                c.setRequestMethod("PUT");
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type","text/plain; charset=utf-8");
                try (OutputStream out = c.getOutputStream()) { out.write(job.getString("prompt").getBytes(UTF_8)); }
            }
            int code = c.getResponseCode();
            if (code != 200 && code != 202) throw new IOException();
            try (InputStream in = c.getInputStream()) {
                ByteArrayOutputStream buf = new ByteArrayOutputStream();
                byte[] block = new byte[4096];
                int n;
                while ((n = in.read(block)) != -1) {
                    if (buf.size() + n > 131072) throw new IOException();
                    buf.write(block, 0, n);
                }
                JSONObject data = new JSONObject(buf.toString("UTF-8"));
                if (!(data.get("prompt") instanceof String) || !data.has("result")
                        || (code == 200 ? !(data.get("result") instanceof String) : !data.isNull("result")))
                    throw new IOException();
                return data;
            }
        } finally { c.disconnect(); }
    }
    @Override protected void onDestroy() {
        if (confirmation != null) confirmation.dismiss();
        epoch++;
        timer.removeCallbacksAndMessages(null);
        work.shutdownNow();
        super.onDestroy();
    }
}
