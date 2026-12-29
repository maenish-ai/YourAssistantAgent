package ai.maenish.cloud;

import android.net.Uri;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.URLSpan;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.*;
import java.net.*;

final class Wiki {
    static String url(String query) {
        return "https://ar.wikipedia.org/w/rest.php/v1/search/page?q=" + Uri.encode(query) + "&limit=5";
    }
    static final class Results {
        final SpannableStringBuilder text = new SpannableStringBuilder("ويكيبيديا العربية");
        final StringBuilder csv = new StringBuilder("\ufeffالعنوان,الوصف,المصدر\r\n");
        int count;
    }
    static String cell(String text) {
        String value=text.replaceAll("[\\p{Cc}\\p{Cf}\\p{Z}]+"," ").trim();
        if (!value.isEmpty() && "=+-@＝＋－＠".indexOf(value.charAt(0))>=0) value="'"+value;
        return "\"" + value.replace("\"","\"\"") + "\"";
    }
    static String githubUrl(String query) {
        return "https://api.github.com/search/repositories?q="+Uri.encode(query+" archived:false")+"&per_page=5";
    }
    static Results search(String query, boolean github) throws Exception {
        HttpURLConnection c = (HttpURLConnection)new URL(github ? githubUrl(query) : url(query)).openConnection();
        try {
            c.setConnectTimeout(8000);
            c.setReadTimeout(12000);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setRequestProperty("User-Agent","MaenishAssistant/0.1 (https://github.com/maenish-ai/YourAssistantAgent)");
            if (c.getResponseCode()!=200) throw new IOException();
            try (InputStream stream=c.getInputStream()) {
                ByteArrayOutputStream data=new ByteArrayOutputStream();
                byte[] bytes=new byte[4096];
                int count;
                while ((count=stream.read(bytes))!=-1) {
                    if (data.size()+count>131072) throw new IOException();
                    data.write(bytes,0,count);
                }
                return render(data.toString("UTF-8"),github);
            }
        } finally { c.disconnect(); }
    }
    static Results render(String body) throws Exception {
        return render(body,false);
    }
    static Results render(String body,boolean github) throws Exception {
        JSONArray pages=new JSONObject(body).getJSONArray(github ? "items" : "pages");
        Results results=new Results();
        SpannableStringBuilder text=results.text;
        if (github) {
            text.clear();
            text.append("مشاريع GitHub • راجع الترخيص وتكاليف التشغيل");
            results.csv.setLength(0);
            results.csv.append("\ufeffالمشروع,الوصف,الترخيص,اللغة,آخر دفع UTC,المصدر\r\n");
        }
        int hits=0;
        for (int i=0;i<pages.length() && hits<5;i++) {
            JSONObject page=pages.getJSONObject(i);
            long id=page.optLong("id",0);
            String title=page.optString(github ? "full_name" : "title","").trim();
            String license="غير محدد";
            String language=page.isNull("language") ? "" : page.optString("language").trim();
            if (language.isEmpty()) language="غير محدد";
            String date="غير محدد";
            try {
                date=java.time.Instant.parse(page.optString("pushed_at","")).atZone(java.time.ZoneOffset.UTC).toLocalDate().toString();
            } catch (java.time.DateTimeException ignored) {}
            if (github) {
                if (!title.matches("[a-zA-Z0-9-]{1,39}/[a-zA-Z0-9._-]{1,100}") ||
                        title.endsWith("/.") || title.endsWith("/..") || page.optBoolean("archived")
                        || page.optBoolean("private") || page.optBoolean("disabled")) continue;
                JSONObject info=page.optJSONObject("license");
                String code=info==null ? "" : info.optString("spdx_id","");
                if (code.matches("[a-zA-Z0-9.+-]{1,64}") && !code.equals("NOASSERTION") && !code.equals("NONE") && !code.equals("null")) license=code;
            }
            if (id<=0 || title.isEmpty()) continue;
            text.append("\n\n").append(Integer.toString(++hits)).append(" • ").append(title);
            if (!page.isNull("description")) text.append("\n").append(page.getString("description"));
            if (github) text.append("\nالترخيص • ").append(license).append(" • ").append(language).append("\nآخر دفع UTC • ").append(date);
            String link=github ? "https://github.com/"+title : "https://ar.wikipedia.org/?curid="+id;
            results.csv.append(cell(title)).append(',')
                    .append(cell(page.isNull("description") ? "" : page.getString("description")))
                    .append(',');
            if (github) results.csv.append(cell(license)).append(',').append(cell(language)).append(',').append(cell(date)).append(',');
            results.csv.append(cell(link)).append("\r\n");
            text.append("\n");
            int start=text.length();
            text.append(link);
            text.setSpan(new URLSpan(link),start,text.length(),Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        }
        if (hits==0) text.append("\nلم نجد نتائج");
        results.count=hits;
        return results;
    }
}
