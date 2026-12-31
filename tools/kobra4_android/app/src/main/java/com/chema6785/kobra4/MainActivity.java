package com.chema6785.kobra4;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.nfc.NfcAdapter;
import android.nfc.Tag;
import android.nfc.tech.MifareUltralight;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.CookieManager;
import android.widget.FrameLayout;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.Callable;

/** The phone page of Kobra 4 Server, inside the app: the same page as in the browser, already logged in. */
public class MainActivity extends Activity {
    static final String EXTRA_PATH = "path";
    private static final int PICK_FILE = 1;
    /* The camera (Agora WebRTC) only runs in a secure context, but the PC answers on plain http (home wifi or the
       Tailscale 100.x address). So the camera page is opened under this made-up https address and the app passes
       each of its requests to the PC (shouldInterceptRequest): to the WebView it is an https page. */
    private static final String CAMERA_ORIGIN = "https://camara.kobra4.invalid";
    private static final String OFFLINE_PAGE = "file:///android_asset/sinpc.html";
    private WebView web;
    private ValueCallback<Uri[]> fileCallback;
    private String base;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (!Server.configured(this)) {
            startActivity(new Intent(this, SetupActivity.class));
            finish();
            return;
        }
        web = new WebView(this);
        // Android 15 draws apps under the status and navigation bars: keep the page between them (and above the
        // keyboard), so nothing hides behind the clock or the back/home buttons
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(Color.rgb(0xf4, 0xf4, 0xf6));
        frame.addView(web, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));
        frame.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @Override
            public WindowInsets onApplyWindowInsets(View v, WindowInsets insets) {
                if (Build.VERSION.SDK_INT >= 30) {
                    Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.ime()
                            | WindowInsets.Type.displayCutout());
                    v.setPadding(bars.left, bars.top, bars.right, bars.bottom);
                } else {
                    v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                            insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
                }
                return insets;
            }
        });
        setContentView(frame);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        // The page is made for the phone: no pinch or double-tap zoom, and the system's large font setting does not
        // blow it up past the screen (it used to look like a zoomed-in website)
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setDisplayZoomControls(false);
        s.setTextZoom(100);
        s.setUseWideViewPort(true);
        s.setLoadWithOverviewMode(true);
        web.setHorizontalScrollBarEnabled(false);
        s.setUserAgentString(s.getUserAgentString() + " Kobra4App/" + BuildConfigInfo.VERSION);
        CookieManager.getInstance().setAcceptCookie(true);
        web.addJavascriptInterface(new Bridge(), "Kobra4App");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri url = request.getUrl();
                String u = url.toString();
                String path = url.getEncodedPath() == null ? "/" : url.getEncodedPath();
                if (url.getEncodedQuery() != null) path += "?" + url.getEncodedQuery();
                if (u.startsWith(CAMERA_ORIGIN)) {  // leaving the camera: back to the PC's page (or the "sin PC" one)
                    if (path.startsWith("/camera")) return false;
                    view.loadUrl(base == null ? OFFLINE_PAGE : base + path);
                    return true;
                }
                if (base != null && u.startsWith(base)) {
                    String target = pageUrl(path);
                    if (target.startsWith(base)) return false;
                    view.loadUrl(target);
                    return true;
                }
                String host = url.getHost() == null ? "" : url.getHost().toLowerCase(Locale.ROOT);
                if (host.matches("(.*\\.)?makerworld\\.com(\\.cn)?")) {
                    try {  // the browser itself: Bambu Handy takes these links and does not give the file
                        startActivity(Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, Intent.CATEGORY_APP_BROWSER)
                                .setData(url).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
                        return true;
                    } catch (Exception ignored) {  // no browser marked as such: like any other link
                    }
                }
                try {  // links to other sites open in the browser
                    startActivity(new Intent(Intent.ACTION_VIEW, url));
                } catch (Exception ignored) {
                }
                return true;
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                String u = request.getUrl().toString();
                if (!u.startsWith(CAMERA_ORIGIN)) return null;
                if (base == null) return offlineCamera(request.getUrl().getPath(), request.getMethod());
                return proxy(base + u.substring(CAMERA_ORIGIN.length()), request.getMethod());
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (fileCallback != null) fileCallback.onReceiveValue(null);
                fileCallback = callback;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT);
                pick.addCategory(Intent.CATEGORY_OPENABLE);
                pick.setType("*/*");
                try {
                    startActivityForResult(Intent.createChooser(pick, "Elige el modelo"), PICK_FILE);
                } catch (Exception e) {
                    fileCallback = null;
                    return false;
                }
                return true;
            }

            @Override
            public void onPermissionRequest(PermissionRequest request) {
                request.grant(request.getResources());  // the printer's camera stream
            }
        });
        askNotifications();
        KobraService.start(this);
        load(getIntent().getStringExtra(EXTRA_PATH));
        if (getIntent().getBooleanExtra(EXTRA_STOP, false)) confirmStop();
    }

    static final String EXTRA_STOP = "stop";

    /** The widget's ⏹️: stopping cannot be undone, so it asks first. */
    private void confirmStop() {
        getIntent().removeExtra(EXTRA_STOP);
        new android.app.AlertDialog.Builder(this).setTitle("¿Detener la impresión?")
                .setMessage("No se puede reanudar después.")
                .setNegativeButton("No", null)
                .setPositiveButton("Detener", (d, w) -> new Thread(() -> {
                    String msg = WidgetAction.control(this, "stop");
                    runOnUiThread(() -> android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show());
                }).start()).show();
    }

    /* While the app is in front, the phone reads the RFID tag of an Anycubic spool held against it and passes it to
       the page (window.k4Tag), which offers to add the spool to Spoolman or put it in an ACE slot. */
    @Override
    protected void onResume() {
        super.onResume();
        NfcAdapter nfc = NfcAdapter.getDefaultAdapter(this);
        if (nfc != null && web != null)
            nfc.enableReaderMode(this, this::onTag, NfcAdapter.FLAG_READER_NFC_A | NfcAdapter.FLAG_READER_SKIP_NDEF_CHECK, null);
    }

    @Override
    protected void onPause() {
        NfcAdapter nfc = NfcAdapter.getDefaultAdapter(this);
        if (nfc != null) nfc.disableReaderMode(this);
        super.onPause();
    }

    /** Runs on the NFC thread. */
    private void onTag(Tag tag) {
        AceTag spool = null;
        try {
            spool = AceTag.parse(readPages(tag), AceTag.hex(tag.getId()));
        } catch (Exception ignored) {  // moved away too soon, or not a tag of this kind
        }
        final AceTag found = spool;
        runOnUiThread(() -> {
            if (found == null) {
                toast("Esa etiqueta no es de una bobina Anycubic (o se apartó el móvil antes de leerla)");
                return;
            }
            web.evaluateJavascript("window.k4Tag?(k4Tag(" + found.toJson() + "),1):0", handled -> {
                if (!"1".equals(handled))
                    toast("Bobina " + found.material + " leída. Para darla de alta en Spoolman, abre la app con el PC encendido"
                            + " o activa \"Spoolman sin el PC\" en Ajustes");
            });
        });
    }

    /** Pages 4-31 of the tag, 4 pages per READ: through MifareUltralight, or plain NfcA where the phone does not
     * offer it (the READ command is the same, 0x30 and the first page). */
    private static byte[] readPages(Tag tag) throws java.io.IOException {
        byte[] data = new byte[AceTag.PAGES * 4];
        MifareUltralight ultralight = MifareUltralight.get(tag);
        android.nfc.tech.NfcA nfca = ultralight == null ? android.nfc.tech.NfcA.get(tag) : null;
        android.nfc.tech.TagTechnology chip = ultralight != null ? ultralight : nfca;
        if (chip == null) return null;
        try {
            chip.connect();
            for (int i = 0; i < AceTag.PAGES; i += 4) {
                int page = AceTag.FIRST_PAGE + i;
                byte[] got = ultralight != null ? ultralight.readPages(page)
                        : nfca.transceive(new byte[]{0x30, (byte) page});
                if (got == null || got.length < 16) return null;
                System.arraycopy(got, 0, data, i * 4, 16);
            }
            return data;
        } finally {
            try {
                chip.close();
            } catch (Exception ignored) {
            }
        }
    }

    private void toast(String text) {
        android.widget.Toast.makeText(this, text, android.widget.Toast.LENGTH_LONG).show();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        String path = intent.getStringExtra(EXTRA_PATH);
        if (path != null && web != null) load(path);
        if (intent.getBooleanExtra(EXTRA_STOP, false)) {
            setIntent(intent);
            confirmStop();
        }
    }

    /** Finds which address answers (home or Tailscale) and opens the page there, logged in. */
    private void load(final String path) {
        web.loadDataWithBaseURL(null, "<html><body style='font-family:sans-serif;padding:40px;color:#555'>"
                + "Conectando con el PC…</body></html>", "text/html", "UTF-8", null);
        new Thread(() -> {
            final String found = Server.reachable(this);
            runOnUiThread(() -> {
                if (found == null) {
                    base = null;
                    showOffline();
                    return;
                }
                base = found;
                new Thread(() -> Cloud.copyFromServer(this, found)).start();  // for the "sin PC" mode
                String pw = Server.password(this);
                if (!pw.isEmpty()) {
                    CookieManager.getInstance().setCookie(base, "k4auth=" + Server.cookie(pw) + "; Path=/");
                    CookieManager.getInstance().flush();
                }
                web.loadUrl(pageUrl(path == null || path.isEmpty() ? "/" : path));
            });
        }).start();
    }

    /** Where to open a page of the PC: the camera under CAMERA_ORIGIN when the PC is on plain http. */
    private String pageUrl(String path) {
        if (base.startsWith("http://") && (path.equals("/camera") || path.startsWith("/camera?")))
            return CAMERA_ORIGIN + path;
        return base + path;
    }

    /** The camera with the PC off: the copy of its page kept by Cloud.copyFromServer, and its session from the cloud. */
    private WebResourceResponse offlineCamera(String path, String method) {
        Map<String, String> headers = new HashMap<>();
        headers.put("Cache-Control", "no-store");
        try {
            if ("/camera".equals(path)) {
                java.io.File page = Cloud.cameraPage(this);
                if (!page.isFile()) throw new Cloud.CloudException("Abre la app una vez con el PC encendido para poder ver la cámara sin él.");
                return new WebResourceResponse("text/html", "UTF-8", 200, "OK", headers, new java.io.FileInputStream(page));
            }
            if ("/api/camera".equals(path) && "POST".equals(method)) {
                byte[] body = Cloud.camera(this).toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
                return new WebResourceResponse("application/json", "UTF-8", 200, "OK", headers, new ByteArrayInputStream(body));
            }
            return new WebResourceResponse("text/plain", "UTF-8", 404, "Not Found", headers, new ByteArrayInputStream(new byte[0]));
        } catch (Exception e) {
            String msg = e.getMessage() == null ? "error" : e.getMessage();
            if ("/camera".equals(path)) {
                byte[] html = ("<html><head><meta name='viewport' content='width=device-width,initial-scale=1'></head>"
                        + "<body style='font-family:sans-serif;padding:24px'><p>" + android.text.Html.escapeHtml(msg)
                        + "</p><p><a href='/'>← Volver</a></p></body></html>").getBytes(java.nio.charset.StandardCharsets.UTF_8);
                return new WebResourceResponse("text/html", "UTF-8", 200, "OK", headers, new ByteArrayInputStream(html));
            }
            try {
                byte[] err = new org.json.JSONObject().put("error", msg).toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
                return new WebResourceResponse("application/json", "UTF-8", 400, "Bad Request", headers, new ByteArrayInputStream(err));
            } catch (org.json.JSONException j) {
                return null;
            }
        }
    }

    /** One request of the camera page, made to the PC with the password (runs off the UI thread). */
    private WebResourceResponse proxy(String url, String method) {
        try {
            HttpURLConnection conn = Server.open(url, Server.password(this), method, 15000);
            if ("POST".equals(method)) {  // the camera page's POSTs have no body
                conn.setDoOutput(true);
                conn.getOutputStream().close();
            }
            int code = conn.getResponseCode();
            InputStream body = code >= 400 ? conn.getErrorStream() : conn.getInputStream();
            if (body == null) body = new ByteArrayInputStream(new byte[0]);
            String type = conn.getContentType() == null ? "application/octet-stream" : conn.getContentType();
            String mime = type.split(";")[0].trim();
            String charset = type.toLowerCase().contains("charset=") ? type.substring(type.toLowerCase().indexOf("charset=") + 8).trim() : "UTF-8";
            String reason = conn.getResponseMessage() == null || conn.getResponseMessage().isEmpty() ? "OK" : conn.getResponseMessage();
            Map<String, String> headers = new HashMap<>();
            headers.put("Cache-Control", "no-store");
            return new WebResourceResponse(mime, charset, code, reason, headers, body);
        } catch (Exception e) {
            byte[] msg = ("{\"error\":\"sin respuesta del PC\"}").getBytes(java.nio.charset.StandardCharsets.UTF_8);
            return new WebResourceResponse("application/json", "UTF-8", 502, "Bad Gateway", new HashMap<>(), new ByteArrayInputStream(msg));
        }
    }

    private void showOffline() {
        if (Cloud.ready(this)) {  // the PC is off: Anycubic Cloud straight from the phone
            web.loadUrl(OFFLINE_PAGE);
            return;
        }
        String html = "<html><head><meta name='viewport' content='width=device-width,initial-scale=1'></head>"
                + "<body style='font-family:sans-serif;padding:24px;color:#222;background:#f4f4f6'>"
                + "<h2>🖨️ Kobra 4</h2><p>No encuentro Kobra 4 Server.</p><ul style='color:#555'>"
                + "<li>Comprueba que el PC está encendido y el programa abierto.</li>"
                + "<li>En casa, que el móvil está en el mismo wifi.</li>"
                + "<li>Fuera de casa, que Tailscale está activo en el móvil.</li></ul>"
                + "<p><button style='padding:12px 18px;font-size:16px' onclick='Kobra4App.retry()'>↻ Reintentar</button> "
                + "<button style='padding:12px 18px;font-size:16px' onclick='Kobra4App.settings()'>⚙️ Ajustes</button></p></body></html>";
        web.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
    }

    private void askNotifications() {
        if (Build.VERSION.SDK_INT >= 33 && Server.notificationsOn(this)
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 2);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        KobraService.start(this);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PICK_FILE && fileCallback != null) {
            Uri uri = resultCode == RESULT_OK && data != null ? data.getData() : null;
            fileCallback.onReceiveValue(uri == null ? null : new Uri[]{uri});
            fileCallback = null;
        }
    }

    @Override
    public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    /** What the page can ask the app (window.Kobra4App in JavaScript). */
    private class Bridge {
        @JavascriptInterface
        public void settings() {
            runOnUiThread(() -> startActivity(new Intent(MainActivity.this, SetupActivity.class)));
        }

        @JavascriptInterface
        public void retry() {
            runOnUiThread(() -> {
                Server.forget();
                load("/");
            });
        }

        @JavascriptInterface
        public String version() {
            return BuildConfigInfo.VERSION;
        }

        // The "sin PC" page (assets/sinpc.html). These run on the WebView's bridge thread, not the UI thread.
        private String answer(Callable<Object> work) {
            try {
                return new org.json.JSONObject().put("ok", true).put("data", work.call()).toString();
            } catch (Exception e) {
                try {
                    String msg = e.getMessage();
                    return new org.json.JSONObject().put("ok", false)
                            .put("error", msg == null || msg.isEmpty() ? e.getClass().getSimpleName() : msg).toString();
                } catch (org.json.JSONException j) {
                    return "{\"ok\":false,\"error\":\"error\"}";
                }
            }
        }

        @JavascriptInterface
        public String cloudStatus() {
            return answer(() -> Cloud.status(MainActivity.this));
        }

        @JavascriptInterface
        public String cloudFiles() {
            return answer(() -> Cloud.files(MainActivity.this));
        }

        @JavascriptInterface
        public String cloudPrint(int id, String url, int slot, boolean level, boolean vibration, boolean flow) {
            return answer(() -> Cloud.print(MainActivity.this, id, url, slot, level, vibration, flow));
        }

        @JavascriptInterface
        public String cloudPrintSaved(String id, int slot, boolean level, boolean vibration, boolean flow, boolean force) {
            return answer(() -> {
                org.json.JSONArray items = Cloud.savedCache(MainActivity.this).optJSONArray("items");
                for (int i = 0; items != null && i < items.length(); i++) {
                    org.json.JSONObject x = items.getJSONObject(i);
                    if (!id.equals(x.optString("id"))) continue;
                    org.json.JSONArray paint = x.optJSONArray("paint");
                    return Cloud.print(MainActivity.this, x.getLong("cloud"), "", paint == null ? new org.json.JSONArray() : paint,
                            x.optJSONArray("usage"), x.optString("gcode", x.optString("name")), slot, level,
                            vibration, flow, force);
                }
                throw new Exception("Esa impresión ya no está guardada");
            });
        }

        @JavascriptInterface
        public String stockList() {
            return answer(() -> Cloud.stockCache(MainActivity.this));
        }

        @JavascriptInterface
        public boolean spoolmanReady() {
            return Spoolman.ready(MainActivity.this);
        }

        @JavascriptInterface
        public String stockLive() {
            return answer(() -> Spoolman.stock(MainActivity.this));
        }

        @JavascriptInterface
        public String spoolmanAdd(String tag, String left, int slot) {
            return answer(() -> {
                org.json.JSONObject r = Spoolman.addTag(MainActivity.this, new org.json.JSONObject(tag), left);
                if (slot > 0) {  // weighed: a new spool with the grams typed by hand, what it used before is off already
                    Spoolman.queueLink(MainActivity.this, slot, r.getJSONObject("spool").getInt("id"),
                            r.optBoolean("created") && !left.trim().isEmpty());
                }
                return r.put("slot", slot);
            });
        }

        @JavascriptInterface
        public String savedList() {
            return answer(() -> Cloud.savedCache(MainActivity.this));
        }

        @JavascriptInterface
        public String cloudHistory() {
            return answer(() -> Cloud.history(MainActivity.this));
        }

        @JavascriptInterface
        public String cloudDry(int unit, int temp, int minutes) {
            return answer(() -> {
                Cloud.dry(MainActivity.this, unit, temp, minutes);
                return "ok";
            });
        }

        @JavascriptInterface
        public String cloudSlot(int slot, String type, String colour) {
            return answer(() -> {
                Cloud.setSlot(MainActivity.this, slot, type, colour);
                return "ok";
            });
        }

        @JavascriptInterface
        public String cloudControl(String action) {
            return answer(() -> {
                Cloud.control(MainActivity.this, action);
                return "ok";
            });
        }
    }
}
