package com.chema6785.kobra4;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

/** The widget's ⏸️/▶️ button: pauses or resumes through the PC, or straight through Anycubic Cloud when it is off.
 * (⏹️ opens the app, which asks before stopping.) */
public class WidgetAction extends BroadcastReceiver {
    static final String PAUSE = "com.chema6785.kobra4.PAUSE";
    /** From a notification: always pauses (the widget's button resumes a paused print). */
    static final String ONLY_PAUSE = "only_pause";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (!PAUSE.equals(intent.getAction())) return;
        final Context c = context.getApplicationContext();
        final PendingResult result = goAsync();
        final String action = !intent.getBooleanExtra(ONLY_PAUSE, false) && Server.prefs(c).getBoolean("w_paused", false)
                ? "resume" : "pause";
        new Thread(() -> {
            String msg = control(c, action);
            new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(c, msg, Toast.LENGTH_LONG).show());
            KobraService.start(c);
            result.finish();
        }).start();
    }

    /** pause, resume or stop; the message to show. */
    static String control(Context c, String action) {
        String done = "pause".equals(action) ? "⏸️ Pausada" : "resume".equals(action) ? "▶️ Reanudada" : "⏹️ Detenida";
        try {
            String base = Server.reachable(c);
            if (base != null) Server.post(c, base, "/api/printer/" + action, "{}");
            else if (Cloud.ready(c)) Cloud.control(c, action);
            else return "No encuentro el PC ni tengo el token de Anycubic";
            Server.prefs(c).edit().putBoolean("w_paused", "pause".equals(action)).apply();
            return done;
        } catch (Exception e) {
            return "No se pudo: " + e.getMessage();
        }
    }
}
