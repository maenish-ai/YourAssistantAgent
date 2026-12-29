package ai.maenish.yourassistant;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.widget.*;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public final class FilesActivity extends Activity {
    private final Handler main=new Handler(Looper.getMainLooper());
    private final ExecutorService network=Executors.newSingleThreadExecutor();
    private ApiClient api;private TextView status;private LinearLayout entries;private String folder="",downloadPath="";
    private volatile boolean destroyed;
    private boolean busy;
    private long downloadSize = -1;
    private String expectedDigest;
    private String receiptNonce;
    private String pairing;

    static String pairingId(String url, String token) throws Exception {
        java.security.MessageDigest digest = java.security.MessageDigest.getInstance("SHA-256");
        digest.update(url.getBytes(java.nio.charset.StandardCharsets.UTF_8));
        digest.update((byte) 0);
        return RelayCrypto.hex(digest.digest(token.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
    }

    private boolean stillPaired() {
        try {
            SecureStore current = new SecureStore(this);
            return pairing != null && pairing.equals(pairingId(current.url(), current.token()));
        } catch (Exception unavailable) {
            return false;
        }
    }
    private Button uploadButton;
    private long lastProgress;
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        if(state!=null){folder=state.getString("folder","");downloadPath=state.getString("downloadPath","");downloadSize=state.getLong("downloadSize",-1);expectedDigest=state.getString("expectedDigest");receiptNonce=state.getString("receiptNonce");}
        LinearLayout root=AppUi.root(this);AppUi.header(this,root,"ملفات الكمبيوتر","نقل مشفّر • حتى 256 MB للملف",true);
        status=AppUi.label(this,"",12,true);status.setText("ملفات المجلد الذي أتحته في إعدادات الكمبيوتر. اضغط الملف لتنزيله إلى الهاتف.");root.addView(status);
        LinearLayout bar=new LinearLayout(this);
        Button up=AppUi.button(this,"↑ رجوع",()->{},false);up.setOnClickListener(v->{int index=folder.lastIndexOf('/');load(index<0||folder.matches("@drives/[A-Z]")?"":folder.substring(0,index));});bar.addView(up,new LinearLayout.LayoutParams(0,-2,1));
        Button upload=AppUi.button(this,"رفع ملف",()->{},true);uploadButton=upload;upload.setOnClickListener(v->{if(busy)return;Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);startActivityForResult(intent,1);});bar.addView(upload,new LinearLayout.LayoutParams(0,-2,1));
        Button refresh=AppUi.button(this,"تحديث",()->{},false);refresh.setOnClickListener(v->load(folder));bar.addView(refresh,new LinearLayout.LayoutParams(0,-2,1));root.addView(bar);
        root.addView(AppUi.button(this,"إلغاء النقل والرجوع",this::finish,false),AppUi.space(this));
        ScrollView scroll=new ScrollView(this);entries=new LinearLayout(this);entries.setOrientation(LinearLayout.VERTICAL);scroll.addView(entries);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        try {
            SecureStore store = new SecureStore(this);
            String url = store.url(), token = store.token();
            pairing = pairingId(url, token);
            if (state != null && !pairing.equals(state.getString("pairing"))) {
                downloadPath = "";
                folder = "";
                status.setText("تغيّر الاتصال. ارجع للمحادثة وأعد فتح الملفات.");
                uploadButton.setEnabled(false);
                return;
            }
            api = new ApiClient(url, token);
            api.progress((done,total)->{long now=android.os.SystemClock.elapsedRealtime();if(done==total||now-lastProgress>250){lastProgress=now;main.post(()->{if(!destroyed)status.setText("جاري النقل • "+AppUi.size(done)+" / "+AppUi.size(total));});}});
            if (state==null && getIntent().hasExtra("download_path")) {
                downloadPath=getIntent().getStringExtra("download_path");
                receiptNonce=getIntent().getStringExtra("source_receipt");
                expectedDigest=getIntent().getStringExtra("source_sha256");
                downloadSize=getIntent().getLongExtra("source_size", -1);
                Intent save=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/octet-stream").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,getIntent().getStringExtra("download_name"));
                startActivityForResult(save,2);
            } else if (downloadPath.isEmpty()) load(folder);}catch(Exception e){status.setText("ارجع للمحادثة واضبط الاتصال أولاً.");}
    }
    private void load(String target){if(api==null||busy||destroyed)return;busy=true;status.setText("جاري قراءة المجلد…");network.execute(()->{
        try{JSONObject response=api.files(target);JSONArray items=response.getJSONArray("entries");main.post(()->{if(destroyed)return;busy=false;folder=response.optString("path");uploadButton.setEnabled(response.optBoolean("can_upload",true));status.setText(response.optString("display_path",response.optString("root_name")+"/"+folder));entries.removeAllViews();
            for(int i=0;i<items.length();i++){JSONObject item=items.optJSONObject(i);if(item==null)continue;Button button=AppUi.button(this,"",()->{},false);button.setGravity(android.view.Gravity.START|android.view.Gravity.CENTER_VERTICAL);button.setText((item.optBoolean("directory")?"📁 ":"↓ ")+item.optString("name")+(item.optBoolean("directory")?"":"  •  "+AppUi.size(item.optLong("size"))));
                button.setOnClickListener(v->{if(busy)return;if(item.optBoolean("directory")){load(item.optString("path"));}else{downloadPath=item.optString("path");downloadSize=item.optLong("size",-1);Intent save=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/octet-stream").addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_TITLE,item.optString("name"));startActivityForResult(save,2);}});entries.addView(button,AppUi.space(this));}
        });}catch(Exception e){error(e);}
    });}
    @Override protected void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (code == 2) {
            String path = downloadPath;
            long size = downloadSize;
            String digest = expectedDigest;
            String nonce = receiptNonce;
            receiptNonce = null;
            expectedDigest = null;
            downloadPath = "";
            downloadSize = -1;
            if (destroyed || api == null || busy || path == null || path.isEmpty()) return;
            if (result != RESULT_OK || data == null || data.getData() == null) {
                if (entries.getChildCount() == 0) load(folder);
                return;
            }
            Uri destination = data.getData();
            busy = true;
            status.setText("جاري تنزيل الملف للهاتف…");
            network.execute(() -> {
                try {
                    if (!stillPaired()) throw new ApiClient.ApiException("تغيّر الاتصال. أعد اختيار الملف.");
                    StagedDownload.save(getCacheDir(), size, digest, output -> api.downloadFile(path, output),
                            () -> {
                                if (!stillPaired()) throw new IOException("Pairing changed");
                                return getContentResolver().openOutputStream(destination, "wt");
                            },
                            () -> destroyed || Thread.currentThread().isInterrupted());
                    if (digest == null) {
                        done("تم تنزيل الملف إلى المكان الذي اخترته.");
                        return;
                    }
                    try {
                        if (destroyed || !stillPaired()) throw new IOException("Pairing changed");
                        try (InputStream saved = getContentResolver().openInputStream(destination)) {
                            StagedDownload.verifySaved(saved, size, digest,
                                    () -> destroyed || Thread.currentThread().isInterrupted());
                        }
                        if (!stillPaired()) throw new IOException("Pairing changed");
                    } catch (IOException | RuntimeException unavailable) {
                        done("تعذر تأكيد النسخة المحفوظة. قد يكون الملف موجوداً. افحصه قبل استخدامه أو إعادة التنزيل.");
                        return;
                    }
                    String savedMessage = "تم حفظ الأرشيف والتحقق من حجم النسخة المحفوظة وبصمتها.";
                    if (nonce != null && nonce.matches("[0-9a-f]{48}")) {
                        boolean recorded = !destroyed && stillPaired() && api.reportSourceReceipt(nonce, digest, size);
                        savedMessage += recorded ? " وصل الإيصال إلى الكمبيوتر." : " تعذر تأكيد وصول الإيصال إلى الكمبيوتر.";
                    }
                    done(savedMessage);
                } catch (Exception e) {
                    error(e);
                }
            });
            return;
        }
        if (result != RESULT_OK || data == null || data.getData() == null || api == null || busy || destroyed) return;
        Uri uri = data.getData();
        if(code==1){String name="upload.bin";try(Cursor cursor=getContentResolver().query(uri,new String[]{OpenableColumns.DISPLAY_NAME},null,null,null)){if(cursor!=null&&cursor.moveToFirst())name=cursor.getString(0);}catch(Exception e){status.setText("تعذر قراءة اسم الملف.");return;}
            String fileName=name,target=folder;busy=true;status.setText("جاري إرسال الملف للكمبيوتر…");network.execute(()->{File temporary=null;try{temporary=File.createTempFile("transfer-",".bin",getCacheDir());try(InputStream input=getContentResolver().openInputStream(uri);OutputStream output=new FileOutputStream(temporary)){if(input==null)throw new IOException();byte[] buffer=new byte[65536];int count;long total=0;while((count=input.read(buffer))!=-1){total+=count;if(total>256L*1024*1024||destroyed)throw new IOException();output.write(buffer,0,count);}}
                api.uploadFile(temporary,target,fileName);done("وصل الملف لقائمة النقل. النتيجة النهائية تظهر في المحادثة؛ حدّث المجلد بعد لحظات.");
            }catch(Exception e){error(e);}finally{if(temporary!=null)temporary.delete();}});
        }
    }
    private void done(String message){main.post(()->{if(!destroyed){busy=false;status.setText(message);}});}
    private void error(Exception e){done(e instanceof ApiClient.ApiException?e.getMessage():"تعذر نقل الملف. افحص الاتصال أو حجم الملف؛ قد يوجد تنزيل جزئي.");}
    @Override protected void onSaveInstanceState(Bundle state){state.putString("pairing",pairing);state.putString("folder",folder);state.putString("downloadPath",downloadPath);state.putLong("downloadSize",downloadSize);state.putString("expectedDigest",expectedDigest);state.putString("receiptNonce",receiptNonce);super.onSaveInstanceState(state);}
    @Override protected void onDestroy(){destroyed=true;main.removeCallbacksAndMessages(null);if(api!=null)api.close();network.shutdownNow();super.onDestroy();}
}
