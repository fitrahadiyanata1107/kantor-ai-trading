package com.fhfx.hfh;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import org.json.JSONObject;

import java.util.concurrent.TimeUnit;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;

public class HfhSyncService extends Service {
    public static final String ACTION_STATE_UPDATE = "com.fhfx.hfh.STATE_UPDATE";
    public static final String EXTRA_JSON = "json";
    public static final String EXTRA_ERROR = "error";
    public static final String EXTRA_SOURCE = "source";
    public static final String SOURCE_VPS = "vps";
    public static final String SOURCE_CLOUD = "cloud";
    public static final String PREFS_NAME = "hfh_prefs";
    public static final String KEY_SERVER_URL = "server_url";
    public static final String DEFAULT_SERVER_URL = "https://assembled-employers-lending-scott.trycloudflare.com";
    public static final String CLOUD_FALLBACK_URL = "https://fitrahadiyanata1107.github.io/kantor-ai-trading";

    private static final String CHANNEL_ID = "hfh_sync_channel";
    private static final int NOTIF_ID = 1001;

    private final OkHttpClient client = new OkHttpClient.Builder()
            .connectTimeout(8, TimeUnit.SECONDS)
            .readTimeout(10, TimeUnit.SECONDS)
            .build();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private volatile boolean running = false;
    private Thread worker;

    @Override
    public void onCreate() {
        super.onCreate();
        startLoop();
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (!running) {
            startLoop();
        }
        return START_STICKY;
    }

    private void startLoop() {
        running = true;
        worker = new Thread(() -> {
            while (running) {
                long sleepMs = 2000L;
                SharedPreferences prefs = getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
                String savedUrl = prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL);
                if (savedUrl.contains("192.168.22.189")) {
                    savedUrl = DEFAULT_SERVER_URL;
                    prefs.edit().putString(KEY_SERVER_URL, savedUrl).apply();
                }
                String baseUrl = savedUrl.replaceAll("/+$", "");

                String vpsBody = fetchBody(baseUrl + "/api/mobile/state");
                if (vpsBody != null) {
                    broadcastState(vpsBody, SOURCE_VPS);
                    sleepMs = 2000L;
                } else {
                    String cloudBody = fetchBody(CLOUD_FALLBACK_URL + "/data/mobile_state.json?t=" + System.currentTimeMillis());
                    if (cloudBody != null) {
                        broadcastState(cloudBody, SOURCE_CLOUD);
                        sleepMs = 10000L;
                    } else {
                        broadcastError("VPS & GitHub Cloud tidak terjangkau");
                        sleepMs = 5000L;
                    }
                }
                try {
                    Thread.sleep(sleepMs);
                } catch (InterruptedException ignored) {
                    break;
                }
            }
        });
        worker.start();
    }

    private String fetchBody(String url) {
        try {
            Request req = new Request.Builder().url(url).get().build();
            try (Response resp = client.newCall(req).execute()) {
                if (resp.isSuccessful() && resp.body() != null) {
                    String body = resp.body().string();
                    if (body.trim().startsWith("{")) {
                        new JSONObject(body);
                        return body;
                    }
                }
            }
        } catch (Exception ignored) {
        }
        return null;
    }

    private void broadcastState(String body, String source) {
        Intent bc = new Intent(ACTION_STATE_UPDATE);
        bc.setPackage(getPackageName());
        bc.putExtra(EXTRA_JSON, body);
        bc.putExtra(EXTRA_SOURCE, source);
        HfhWidgetProvider.updateAllWidgets(this, body);
        sendBroadcast(bc);
    }

    private void broadcastError(String msg) {
        Intent bc = new Intent(ACTION_STATE_UPDATE);
        bc.setPackage(getPackageName());
        bc.putExtra(EXTRA_ERROR, msg);
        sendBroadcast(bc);
    }

    private void createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel ch = new NotificationChannel(
                    CHANNEL_ID, "HFH 24/7 MT5 Sync", NotificationManager.IMPORTANCE_LOW);
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null) nm.createNotificationChannel(ch);
        }
    }

    private Notification buildNotification(String title, String content) {
        Intent open = new Intent(this, MainActivity.class);
        PendingIntent pi = PendingIntent.getActivity(
                this, 0, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        Notification.Builder b = Build.VERSION.SDK_INT >= Build.VERSION_CODES.O
                ? new Notification.Builder(this, CHANNEL_ID)
                : new Notification.Builder(this);

        return b.setContentTitle(title)
                .setContentText(content)
                .setSmallIcon(android.R.drawable.stat_notify_sync)
                .setContentIntent(pi)
                .setOngoing(true)
                .build();
    }

    private void updateNotification(String title, String content) {
        handler.post(() -> {
            NotificationManager nm = (NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) {
                nm.notify(NOTIF_ID, buildNotification(title, content));
            }
        });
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
}
