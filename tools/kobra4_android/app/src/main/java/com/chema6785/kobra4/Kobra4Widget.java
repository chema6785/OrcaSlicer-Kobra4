package com.chema6785.kobra4;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.view.View;
import android.widget.RemoteViews;

/** A home screen widget with the printer's state and the print's progress, kept up to date by KobraService. */
public class Kobra4Widget extends AppWidgetProvider {
    @Override
    public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        android.content.SharedPreferences p = Server.prefs(context);
        render(context, manager, ids, p.getString("w_title", "Kobra 4"),
                p.getString("w_text", Server.configured(context) ? "Esperando datos del PC…" : "Abre la app para configurarla"),
                p.getInt("w_progress", -1));
        KobraService.start(context);
    }

    static void update(Context context, String title, String text, int progress) {
        Server.prefs(context).edit().putString("w_title", title).putString("w_text", text).putInt("w_progress", progress)
                .apply();
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        int[] ids = manager.getAppWidgetIds(new ComponentName(context, Kobra4Widget.class));
        if (ids.length > 0) render(context, manager, ids, title, text, progress);
    }

    static java.io.File photoFile(Context context) {
        return new java.io.File(context.getFilesDir(), "widget_photo.jpg");
    }

    private static void render(Context context, AppWidgetManager manager, int[] ids, String title, String text,
                               int progress) {
        RemoteViews views = new RemoteViews(context.getPackageName(), R.layout.widget);
        views.setTextViewText(R.id.widget_title, title);
        views.setTextViewText(R.id.widget_text, text);
        views.setViewVisibility(R.id.widget_progress, progress >= 0 ? View.VISIBLE : View.GONE);
        views.setProgressBar(R.id.widget_progress, 100, Math.max(progress, 0), false);
        Intent open = new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        views.setOnClickPendingIntent(R.id.widget_root, PendingIntent.getActivity(context, 7, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        // The camera photo the PC takes every 5 min while printing (KobraService keeps it); tapping it opens the camera that took it
        java.io.File photo = photoFile(context);
        android.graphics.Bitmap bmp = progress >= 0 && photo.isFile()
                ? android.graphics.BitmapFactory.decodeFile(photo.getPath()) : null;
        views.setViewVisibility(R.id.widget_photo, bmp != null ? View.VISIBLE : View.GONE);
        if (bmp != null) {
            views.setImageViewBitmap(R.id.widget_photo, bmp);
            Intent camera = new Intent(context, MainActivity.class).putExtra(MainActivity.EXTRA_PATH,
                            Server.prefs(context).getString("w_photo_page", "/camera"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            views.setOnClickPendingIntent(R.id.widget_photo, PendingIntent.getActivity(context, 8, camera,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        }
        // ⏸️/▶️ and ⏹️ while printing (stopping asks first, in the app)
        views.setViewVisibility(R.id.widget_buttons, progress >= 0 ? View.VISIBLE : View.GONE);
        views.setTextViewText(R.id.widget_pause, Server.prefs(context).getBoolean("w_paused", false) ? "▶️ Reanudar" : "⏸️ Pausa");
        views.setOnClickPendingIntent(R.id.widget_pause, PendingIntent.getBroadcast(context, 9,
                new Intent(context, WidgetAction.class).setAction(WidgetAction.PAUSE),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        Intent stop = new Intent(context, MainActivity.class).putExtra(MainActivity.EXTRA_STOP, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        views.setOnClickPendingIntent(R.id.widget_stop, PendingIntent.getActivity(context, 10, stop,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));
        manager.updateAppWidget(ids, views);
    }
}
