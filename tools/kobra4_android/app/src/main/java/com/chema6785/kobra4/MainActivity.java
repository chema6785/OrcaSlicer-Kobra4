package com.chema6785.kobra4;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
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
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

/** The phone page of Kobra 4 Server, inside the app: the same page as in the browser, already logged in. */
public class MainActivity extends Activity {
    static final String EXTRA_PATH = "path";
    private static final int PICK_FILE = 1;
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
                if (base != null && url.toString().startsWith(base)) return false;
                try {  // links to other sites open in the browser
                    startActivity(new Intent(Intent.ACTION_VIEW, url));
                } catch (Exception ignored) {
                }
                return true;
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
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        String path = intent.getStringExtra(EXTRA_PATH);
        if (path != null && web != null) load(path);
    }

    /** Finds which address answers (home or Tailscale) and opens the page there, logged in. */
    private void load(final String path) {
        web.loadDataWithBaseURL(null, "<html><body style='font-family:sans-serif;padding:40px;color:#555'>"
                + "Conectando con el PC…</body></html>", "text/html", "UTF-8", null);
        new Thread(() -> {
            final String found = Server.reachable(this);
            runOnUiThread(() -> {
                if (found == null) {
                    showOffline();
                    return;
                }
                base = found;
                String pw = Server.password(this);
                if (!pw.isEmpty()) {
                    CookieManager.getInstance().setCookie(base, "k4auth=" + Server.cookie(pw) + "; Path=/");
                    CookieManager.getInstance().flush();
                }
                web.loadUrl(base + (path == null || path.isEmpty() ? "/" : path));
            });
        }).start();
    }

    private void showOffline() {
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
    }
}
