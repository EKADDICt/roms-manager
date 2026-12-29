package io.github.ekaddict.neonrommanager;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.Log;

/** Keeps the app alive while games are being scanned, moved or checked, so leaving the app
 *  or turning the screen off doesn't cut a sort in half. */
public class BusyService extends Service {
    private static final String CHANNEL = "busy";
    private static final long LINGER_MS = 2000;  // a sort is followed by a new scan

    /** Called from Python. */
    public interface Listener {
        void onBusy(boolean busy);
    }

    static Listener listener(Context context) {
        Handler main = new Handler(Looper.getMainLooper());
        Intent intent = new Intent(context, BusyService.class);
        return busy -> main.post(() -> {
            main.removeCallbacksAndMessages(null);
            if (!busy) {
                main.postDelayed(() -> context.stopService(intent), LINGER_MS);
                return;
            }
            try {
                context.startForegroundService(intent);
            } catch (IllegalStateException e) {  // not allowed while in the background
                Log.w("NeonRomManager", "Working without the foreground service", e);
            }
        });
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        getSystemService(NotificationManager.class).createNotificationChannel(
                new NotificationChannel(CHANNEL, "Work in progress", NotificationManager.IMPORTANCE_LOW));
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
        startForeground(1, new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentTitle("Working on your games")
                .setContentText("Tap to see the progress")
                .setContentIntent(open)
                .setOngoing(true)
                .build(), ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        return START_NOT_STICKY;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
