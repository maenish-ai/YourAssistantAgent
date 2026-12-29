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
    static Results search(String query) throws Exception {
        HttpURLConnection c = (HttpURLConnection)new URL(url(query)).openConnection();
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
                return render(data.toString("UTF-8"));
            }
        } finally { c.disconnect(); }
    }
    static Results render(String body) throws Exception {
        JSONArray pages=new JSONObject(body).getJSONArray("pages");
        Results results=new Results();
        SpannableStringBuilder text=results.text;
        int hits=0;
        for (int i=0;i<pages.length() && hits<5;i++) {
            JSONObject page=pages.getJSONObject(i);
            long id=page.optLong("id",0);
            String title=page.optString("title","").trim();
            if (id<=0 || title.isEmpty()) continue;
            text.append("\n\n").append(Integer.toString(++hits)).append(" • ").append(title);
            if (!page.isNull("description")) text.append("\n").append(page.getString("description"));
            String link="https://ar.wikipedia.org/?curid="+id;
            results.csv.append(cell(title)).append(',')
                    .append(cell(page.isNull("description") ? "" : page.getString("description")))
                    .append(',').append(cell(link)).append("\r\n");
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
