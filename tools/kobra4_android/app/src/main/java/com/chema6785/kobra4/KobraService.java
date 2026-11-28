package com.chema6785.kobra4;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Build;
import android.os.IBinder;

import org.json.JSONArray;
import org.json.JSONObject;

/** Keeps an eye on Kobra 4 Server while the app is installed: shows the server's notifications (sliced, printing,
 * finished…) as the phone's own, keeps a notification with the print's progress, and updates the widget. */
public class KobraService extends Service {
    private static final String CH_STATUS = "estado", CH_EVENTS = "avisos";
    private static final int ID_STATUS = 1;
    private volatile boolean running;
    private Thread worker;

    static void start(Context c) {
        if (!Server.configured(c) || !Server.notificationsOn(c)) return;
        try {
            c.startForegroundService(new Intent(c, KobraService.class));
        } catch (Exception ignored) {  // e.g. not allowed from the background right now: the app starts it later
        }
    }

    @Override
    public void onCreate() {
        super.onCreate();
        NotificationManager nm = getSystemService(NotificationManager.class);
        NotificationChannel status = new NotificationChannel(CH_STATUS, "Estado de la impresora",
                NotificationManager.IMPORTANCE_LOW);
        status.setShowBadge(false);
        nm.createNotificationChannel(status);
        nm.createNotificationChannel(new NotificationChannel(CH_EVENTS, "Avisos de Kobra 4 Server",
                NotificationManager.IMPORTANCE_HIGH));
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        Notification n = statusNotification("Kobra 4", "Conectando con el PC…", -1);
        if (Build.VERSION.SDK_INT >= 34) startForeground(ID_STATUS, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        else startForeground(ID_STATUS, n);
        if (!Server.notificationsOn(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (worker == null || !worker.isAlive()) {
            running = true;
            worker = new Thread(this::loop, "kobra4");
            worker.start();
        }
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        running = false;
        if (worker != null) worker.interrupt();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private void loop() {
        long lastEvent = Server.prefs(this).getLong("last_event", -1);
        while (running) {
            long wait = 60_000;
            String base = Server.reachable(this);
            if (base == null) {
                show("Kobra 4", "El PC no contesta (¿está abierto Kobra 4 Server?)", -1);
            } else {
                try {
                    JSONObject ev = Server.getJson(this, base, "/api/events?since=" + lastEvent);
                    JSONArray list = ev.optJSONArray("events");
                    for (int i = 0; list != null && i < list.length(); i++) event(base, list.getJSONObject(i));
                    lastEvent = ev.optLong("last", lastEvent < 0 ? 0 : lastEvent);
                    Server.prefs(this).edit().putLong("last_event", lastEvent).apply();
                    wait = status(base) ? 15_000 : 45_000;
                } catch (Exception e) {
                    Server.forget();
                    show("Kobra 4", "Sin conexión con el PC: " + e.getMessage(), -1);
                }
            }
            try {
                Thread.sleep(wait);
            } catch (InterruptedException e) {
                return;
            }
        }
    }

    /** The printer's state in the ongoing notification and the widget. True while it prints. */
    private boolean status(String base) throws Exception {
        JSONObject p = Server.getJson(this, base, "/api/printer");
        String name = p.optString("name", "Kobra 4");
        JSONObject job = p.optJSONObject("job");
        if (job != null) {
            int progress = job.optInt("progress", -1);
            StringBuilder text = new StringBuilder();
            if (progress >= 0) text.append(progress).append(" %");
            String left = Server.minutes(job.optInt("remain_minutes", -1));
            if (!left.isEmpty()) text.append(" · quedan ").append(left);
            if (job.optInt("layer", -1) >= 0) {
                text.append(" · capa ").append(job.optInt("layer")).append("/").append(job.optInt("total_layers"));
            }
            if (job.optBoolean("paused")) text.insert(0, "En pausa · ");
            show("🖨️ " + job.optString("name", name), text.toString(), Math.max(progress, 0));
            return true;
        }
        String state = !p.optBoolean("online") ? "desconectada" : p.optBoolean("busy") ? "ocupada" : "libre";
        String temps = p.optInt("nozzle", -1) >= 0 ? " · " + p.optInt("nozzle") + "° / " + p.optInt("bed") + "°" : "";
        show(name, "Impresora " + state + temps, -1);
        return false;
    }

    private void show(String title, String text, int progress) {
        getSystemService(NotificationManager.class).notify(ID_STATUS, statusNotification(title, text, progress));
        Kobra4Widget.update(this, title, text, progress);
    }

    private Notification statusNotification(String title, String text, int progress) {
        Notification.Builder b = new Notification.Builder(this, CH_STATUS)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle(title)
                .setContentText(text)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setContentIntent(openPage("/", 0));
        if (progress >= 0) b.setProgress(100, progress, false);
        return b.build();
    }

    /** One of the server's notifications (k4server.notify), with the model's picture when it has one. */
    private void event(String base, JSONObject e) {
        long id = e.optLong("id");
        String text = e.optString("text");
        Notification.Builder b = new Notification.Builder(this, CH_EVENTS)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle("Kobra 4")
                .setContentText(text)
                .setAutoCancel(true)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setContentIntent(openPage("/", (int) id));
        if (e.optBoolean("picture")) {
            try {
                byte[] png = Server.get(this, base, "/api/events/" + id + ".png");
                Bitmap bmp = BitmapFactory.decodeByteArray(png, 0, png.length);
                if (bmp != null) {
                    b.setLargeIcon(bmp);
                    b.setStyle(new Notification.BigPictureStyle().bigPicture(bmp).setSummaryText(text));
                }
            } catch (Exception ignored) {
            }
        }
        if (e.optBoolean("camera")) {
            b.addAction(new Notification.Action.Builder((android.graphics.drawable.Icon) null, "📷 Ver cámara", openPage("/camera", (int) id + 100000))
                    .build());
        }
        getSystemService(NotificationManager.class).notify((int) (1000 + id % 100000), b.build());
    }

    private PendingIntent openPage(String path, int code) {
        Intent i = new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_PATH, path)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return PendingIntent.getActivity(this, code, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
