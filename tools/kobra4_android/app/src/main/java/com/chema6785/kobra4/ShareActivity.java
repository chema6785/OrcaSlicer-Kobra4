package com.chema6785.kobra4;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** "Share" to Kobra 4 from any app: a model file goes to the PC, a link goes to the page's link box. Unlike the
 * web page's share target, this works over plain http at home, without Tailscale. */
public class ShareActivity extends Activity {
    /** The files the PC takes (UPLOAD_EXTENSIONS in k4server.py). */
    private static final Pattern MODEL = Pattern.compile("\\.(3mf|stl|obj|step|stp|zip)$", Pattern.CASE_INSENSITIVE);

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        Intent intent = getIntent();
        if (!Server.configured(this)) {
            startActivity(new Intent(this, SetupActivity.class));
            finish();
            return;
        }
        final boolean view = Intent.ACTION_VIEW.equals(intent.getAction());  // a tap on a downloaded file
        final Uri stream = view ? intent.getData() : (Uri) intent.getParcelableExtra(Intent.EXTRA_STREAM);
        final String text = intent.getStringExtra(Intent.EXTRA_TEXT);
        if (stream == null) {
            Matcher m = Pattern.compile("https?://\\S+").matcher(text == null ? "" : text);
            open(m.find() ? "/?url=" + enc(m.group()) : "/");
            finish();
            return;
        }
        Toast.makeText(this, "Enviando al PC…", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            String path;
            try {
                path = upload(stream, view);
            } catch (Exception e) {
                final String msg = e.getMessage();
                runOnUiThread(() -> Toast.makeText(this, "No se pudo enviar: " + msg, Toast.LENGTH_LONG).show());
                path = null;
            }
            final String go = path;
            runOnUiThread(() -> {
                if (go != null) open(go);
                finish();
            });
        }).start();
    }

    private String upload(Uri uri, boolean check) throws Exception {
        String name = "modelo.stl";
        long size = -1;
        try (Cursor c = getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int n = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                int s = c.getColumnIndex(OpenableColumns.SIZE);
                if (n >= 0 && c.getString(n) != null) name = c.getString(n);
                if (s >= 0 && !c.isNull(s)) size = c.getLong(s);
            }
        } catch (Exception ignored) {
        }
        if (name.equals("modelo.stl") && uri.getLastPathSegment() != null) name = uri.getLastPathSegment();
        if (check && !MODEL.matcher(name).find()) throw new Exception("no es un modelo 3D (3MF, STL, OBJ, STEP o ZIP)");
        String base = Server.reachable(this);
        if (base == null) throw new Exception("el PC no contesta");
        HttpURLConnection conn = Server.open(base + "/api/pending", Server.password(this), "POST", 8000);
        conn.setDoOutput(true);
        conn.setRequestProperty("X-Filename", enc(name));
        conn.setRequestProperty("Content-Type", "application/octet-stream");
        if (size > 0) conn.setFixedLengthStreamingMode(size);
        else conn.setChunkedStreamingMode(1 << 16);
        try (InputStream in = getContentResolver().openInputStream(uri); OutputStream out = conn.getOutputStream()) {
            if (in == null) throw new Exception("no se puede leer el archivo");
            byte[] buf = new byte[1 << 16];
            int n;
            while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        }
        int code = conn.getResponseCode();
        if (code == 401) throw new Exception("contraseña incorrecta (cámbiala en Ajustes)");
        if (code >= 400) throw new Exception(Server.errorOf(conn));
        JSONObject o = new JSONObject(new String(Server.read(conn.getInputStream()), StandardCharsets.UTF_8));
        conn.disconnect();
        return "/?pending=" + enc(o.getString("pending")) + "&name=" + enc(o.optString("name", name));
    }

    private void open(String path) {
        Intent i = new Intent(this, MainActivity.class);
        i.putExtra(MainActivity.EXTRA_PATH, path);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        startActivity(i);
    }

    private static String enc(String s) {
        try {
            return URLEncoder.encode(s, "UTF-8");
        } catch (Exception e) {
            return s;
        }
    }
}
