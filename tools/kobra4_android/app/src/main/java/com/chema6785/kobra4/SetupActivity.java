package com.chema6785.kobra4;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.text.InputType;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.List;

/** Where the app finds Kobra 4 Server: found on the home network, or typed (the Tailscale address for away). */
public class SetupActivity extends Activity {
    private EditText home, away, password;
    private CheckBox notifications, spoolman;
    private TextView status;
    private LinearLayout foundList;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        int pad = dp(18);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(pad, pad, pad, pad);

        TextView title = text("🖨️ Kobra 4", 24);
        title.setTypeface(null, Typeface.BOLD);
        box.addView(title);
        box.addView(text("La app se conecta a Kobra 4 Server, que tiene que estar abierto en el PC.", 15));

        Button search = new Button(this);
        search.setText("🔎 Buscar el PC en casa");
        search.setOnClickListener(v -> search());
        box.addView(search, wide(dp(14)));
        foundList = new LinearLayout(this);
        foundList.setOrientation(LinearLayout.VERTICAL);
        box.addView(foundList);

        box.addView(label("Dirección en casa"));
        home = field("http://192.168.1.20:8765", Server.home(this), InputType.TYPE_TEXT_VARIATION_URI);
        box.addView(home);
        box.addView(label("Dirección fuera de casa (Tailscale, opcional)"));
        away = field("https://tu-pc.tu-red.ts.net", Server.away(this), InputType.TYPE_TEXT_VARIATION_URI);
        box.addView(away);
        box.addView(label("Contraseña de la página (la que muestra el programa)"));
        password = field("", Server.password(this), InputType.TYPE_TEXT_VARIATION_PASSWORD);
        box.addView(password);

        notifications = new CheckBox(this);
        notifications.setText("Avisos y progreso de la impresión en el móvil (no hace falta ntfy)");
        notifications.setChecked(Server.notificationsOn(this));
        box.addView(notifications, wide(dp(12)));
        spoolman = new CheckBox(this);
        spoolman.setText("Spoolman sin el PC: guardar en el móvil la dirección de Spoolman para dar de alta bobinas por NFC y ver el stock con Kobra 4 Server cerrado");
        spoolman.setChecked(Spoolman.enabled(this));
        box.addView(spoolman, wide(dp(8)));

        Button save = new Button(this);
        save.setText("Guardar y entrar");
        save.setOnClickListener(v -> save());
        box.addView(save, wide(dp(12)));
        status = text("", 14);
        box.addView(status);

        ScrollView scroll = new ScrollView(this);
        scroll.addView(box);
        setContentView(scroll);
        if (!Server.configured(this)) search();
    }

    private void search() {
        status.setText("Buscando Kobra 4 Server en la red de casa…");
        foundList.removeAllViews();
        new Thread(() -> {
            final List<Server.Found> found = Server.discover(2500);
            runOnUiThread(() -> {
                if (found.isEmpty()) {
                    status.setText("No lo encuentro en este wifi. Comprueba que el programa está abierto en el PC, o "
                            + "escribe la dirección que muestra (la del QR).");
                    return;
                }
                status.setText(found.size() == 1 ? "Encontrado ✔" : "Elige tu PC:");
                if (found.size() == 1) use(found.get(0));
                for (Server.Found f : found) {
                    Button b = new Button(this);
                    b.setText("🖥️ " + f + (f.version.isEmpty() ? "" : " · v" + f.version));
                    b.setOnClickListener(v -> use(f));
                    foundList.addView(b);
                }
            });
        }).start();
    }

    private void use(Server.Found f) {
        home.setText(f.home);
        if (!f.away.isEmpty()) away.setText(f.away);
        password.requestFocus();
    }

    private void save() {
        final String h = Server.clean(home.getText().toString());
        final String a = Server.clean(away.getText().toString());
        final String pw = password.getText().toString();
        if (h.isEmpty() && a.isEmpty()) {
            status.setText("Escribe al menos una dirección");
            return;
        }
        status.setText("Comprobando…");
        new Thread(() -> {
            String error = null;
            boolean any = false;
            for (String base : new String[]{h, a}) {
                if (base.isEmpty()) continue;
                try {
                    Server.open(base + "/manifest.json", "", "GET", 4000).getResponseCode();
                    any = true;
                    SetupActivity self = SetupActivity.this;
                    Server.prefs(self).edit().putString("password", pw).apply();
                    Server.getJson(self, base, "/api/events?since=-1");  // checks the password
                    error = null;
                    break;
                } catch (Exception e) {
                    error = e.getMessage();
                }
            }
            final String problem = !any ? "No contesta ninguna dirección. Comprueba que el programa está abierto."
                    : error;
            runOnUiThread(() -> {
                if (problem != null && problem.contains("Contraseña")) {
                    status.setText("❌ " + problem);
                    return;
                }
                Server.prefs(this).edit().putString("home", h).putString("away", a).putString("password", pw)
                        .putBoolean("notifications", notifications.isChecked())
                        .putBoolean("ha_on", spoolman.isChecked()).apply();
                if (!spoolman.isChecked()) Spoolman.forget(this);
                Server.forget();
                if (notifications.isChecked()) KobraService.start(this);
                else stopService(new Intent(this, KobraService.class));
                if (problem != null) status.setText("Guardado, pero ahora no contesta: " + problem);
                Intent open = new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP);
                open.putExtra(MainActivity.EXTRA_PATH, "/");
                startActivity(open);
                finish();
            });
        }).start();
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private LinearLayout.LayoutParams wide(int top) {
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT);
        p.topMargin = top;
        return p;
    }

    private TextView text(String s, int sp) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setPadding(0, dp(4), 0, dp(4));
        return t;
    }

    private TextView label(String s) {
        TextView t = text(s, 14);
        t.setTypeface(null, Typeface.BOLD);
        t.setPadding(0, dp(14), 0, 0);
        return t;
    }

    private EditText field(String hint, String value, int variation) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setText(value);
        e.setSingleLine(true);
        e.setInputType(InputType.TYPE_CLASS_TEXT | variation);
        return e;
    }
}
