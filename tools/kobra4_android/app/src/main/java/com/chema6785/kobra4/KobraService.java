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
            if (base == null && Cloud.ready(this)) {  // PC off: the printer straight from Anycubic Cloud
                try {
                    if (photoTime != 0) {  // photos come from the PC: none while it is off
                        Kobra4Widget.photoFile(this).delete();
                        photoTime = 0;
                    }
                    wait = status(Cloud.status(this), true) ? 30_000 : 90_000;
                } catch (Exception e) {
                    show("Kobra 4", "Sin PC y sin nube: " + e.getMessage(), -1);
                }
            } else if (base == null) {
                show("Kobra 4", "El PC no contesta (¿está abierto Kobra 4 Server?)", -1);
            } else {
                try {
                    JSONObject ev = Server.getJson(this, base, "/api/events?since=" + lastEvent);
                    JSONArray list = ev.optJSONArray("events");
                    for (int i = 0; list != null && i < list.length(); i++) event(base, list.getJSONObject(i));
                    lastEvent = ev.optLong("last", lastEvent < 0 ? 0 : lastEvent);
                    Server.prefs(this).edit().putLong("last_event", lastEvent).apply();
                    cloudJob = "";
                    JSONObject printer = Server.getJson(this, base, "/api/printer");
                    Server.prefs(this).edit().putString("w_photo_page", printer.optString("photo_page", "/camera")).apply();
                    photo(base, printer.optLong("photo", 0));
                    wait = status(printer, false) ? 15_000 : 45_000;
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

    private long photoTime = -1;

    /** Keeps the PC's latest camera photo small for the widget (or removes it when there is none). */
    private void photo(String base, long when) {
        if (when == photoTime) return;
        java.io.File file = Kobra4Widget.photoFile(this);
        try {
            if (when > 0) {
                byte[] jpeg = Server.get(this, base, "/api/camera/photo.jpg?t=" + when);
                android.graphics.BitmapFactory.Options o = new android.graphics.BitmapFactory.Options();
                o.inSampleSize = 4;  // 1280×720 → 320×180: enough for the widget, small for its RemoteViews
                android.graphics.Bitmap bmp = android.graphics.BitmapFactory.decodeByteArray(jpeg, 0, jpeg.length, o);
                if (bmp == null) return;
                try (java.io.FileOutputStream out = new java.io.FileOutputStream(file)) {
                    bmp.compress(android.graphics.Bitmap.CompressFormat.JPEG, 85, out);
                }
            } else {
                file.delete();
            }
            photoTime = when;
        } catch (Exception ignored) {  // no photo this time: the widget shows the last one or none
        }
    }

    private String cloudJob = "";  // the job seen from the cloud (PC off), to tell when it ends

    /** The printer's state in the ongoing notification and the widget. True while it prints. */
    private boolean status(JSONObject p, boolean fromCloud) {
        String name = p.optString("name", "Kobra 4");
        JSONObject job = p.optJSONObject("job");
        if (fromCloud) {  // with the PC on, it sends the "finished" notice itself
            String now = job == null ? "" : job.optString("name", "");
            if (job == null && !cloudJob.isEmpty()) finished(cloudJob);
            cloudJob = now;
        }
        boolean paused = job != null && job.optBoolean("paused");
        if (paused && !wasPaused) {
            notice("⏸️ En pausa: " + job.optString("name", name),
                    "La impresora se ha pausado. ¿Se ha acabado el filamento o se ha atascado? Mira la cámara o la impresora.");
        }
        wasPaused = paused;
        Server.prefs(this).edit().putBoolean("w_paused", paused).apply();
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
            else if ("preparando".equals(job.optString("state"))) text.insert(0, "Preparando · ");
            show("🖨️ " + job.optString("name", name), text.toString(), Math.max(progress, 0));
            return true;
        }
        String state = !p.optBoolean("online") ? "desconectada" : p.optBoolean("busy") ? "ocupada" : "libre";
        String temps = p.optInt("nozzle", -1) >= 0 ? " · " + p.optInt("nozzle") + "° / " + p.optInt("bed") + "°" : "";
        show(name, "Impresora " + state + temps + (fromCloud ? " · sin PC" : ""), -1);
        return false;
    }

    private boolean wasPaused = false;

    /** The cloud job has gone: how it ended, from the printer's history (PC off). */
    private void finished(String job) {
        String title = "🏁 " + job, text = "Ha terminado o se ha detenido (aviso desde la nube, con el PC apagado).";
        try {
            JSONArray h = Cloud.history(this);
            JSONObject last = h.length() > 0 ? h.getJSONObject(0) : null;
            if (last != null && !last.optBoolean("running")) {
                String reason = last.optString("reason");
                boolean byHand = Cloud.BY_HAND.equals(reason);
                title = (last.optBoolean("ok") ? "🎉 Terminada: " : byHand ? "⏹️ Cancelada a mano: "
                        : reason.isEmpty() ? "⏹️ Cancelada o fallida: " : "⏹️ Cancelada: ") + last.optString("name", job);
                text = (last.optBoolean("ok") ? "Ya puedes retirar la pieza" : byHand || reason.isEmpty()
                        ? "No ha llegado al final. Mira la impresora" : "Motivo: " + reason)
                        + " (aviso desde la nube, con el PC apagado).";
            }
        } catch (Exception ignored) {
        }
        notice(title, text);
    }

    private void notice(String title, String text) {
        Notification n = new Notification.Builder(this, CH_EVENTS)
                .setSmallIcon(R.drawable.ic_stat)
                .setContentTitle(title)
                .setContentText(text)
                .setStyle(new Notification.BigTextStyle().bigText(text))
                .setAutoCancel(true)
                .setContentIntent(openPage("/", 3))
                .build();
        getSystemService(NotificationManager.class).notify((int) (System.currentTimeMillis() & 0xffffff) + 200000, n);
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
                .setContentIntent(openPage(e.optString("page", "/"), (int) id));  // the photo's: full screen, with zoom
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
            b.addAction(new Notification.Action.Builder((android.graphics.drawable.Icon) null, "📷 Ver cámara", openPage(e.optString("camera_page", "/camera"), (int) id + 100000))
                    .build());
        }
        if (e.optBoolean("controls")) {  // the photo of the first layer: pause, or stop (the app asks first)
            Intent pause = new Intent(this, WidgetAction.class).setAction(WidgetAction.PAUSE).putExtra(WidgetAction.ONLY_PAUSE, true);
            b.addAction(new Notification.Action.Builder((android.graphics.drawable.Icon) null, "⏸️ Pausar",
                    PendingIntent.getBroadcast(this, (int) id + 200000, pause,
                            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE)).build());
            Intent stop = new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_STOP, true)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            b.addAction(new Notification.Action.Builder((android.graphics.drawable.Icon) null, "⏹️ Detener",
                    PendingIntent.getActivity(this, (int) id + 300000, stop,
                            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE)).build());
        }
        getSystemService(NotificationManager.class).notify((int) (1000 + id % 100000), b.build());
    }

    private PendingIntent openPage(String path, int code) {
        Intent i = new Intent(this, MainActivity.class).putExtra(MainActivity.EXTRA_PATH, path)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        return PendingIntent.getActivity(this, code, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }
}
