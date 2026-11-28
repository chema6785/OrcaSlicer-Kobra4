package com.chema6785.kobra4;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Starts watching the printer again after the phone restarts or the app is updated. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        KobraService.start(context);
    }
}
