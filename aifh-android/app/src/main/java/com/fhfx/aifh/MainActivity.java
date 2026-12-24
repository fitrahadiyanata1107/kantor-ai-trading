package com.fhfx.aifh;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.InputType;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.IOException;
import java.util.Locale;
import java.util.concurrent.TimeUnit;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

public class MainActivity extends Activity {

    private static final String PREFS_NAME = "aifh_prefs";
    private static final String KEY_SERVER_URL = "server_url";
    private static final String KEY_CONFIG_VER = "config_ver";
    private static final int CURRENT_CONFIG_VER = 6;
    private static final String DEFAULT_SERVER_URL = "https://ipaq-adapted-measurements-tin.trycloudflare.com";

    private TextView tvAccountMeta;
    private TextView tvConnBadge;
    private TextView tvBalance;
    private TextView tvEquity;
    private TextView tvPnl;
    private TextView tvMarginFree;
    private TextView tvPositions;
    private WebView webView;

    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private OkHttpClient httpClient;
    private WebSocket webSocket;
    private String serverUrl;
    private boolean isDestroyedFlag = false;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        tvAccountMeta = findViewById(R.id.tvAccountMeta);
        tvConnBadge = findViewById(R.id.tvConnBadge);
        tvBalance = findViewById(R.id.tvBalance);
        tvEquity = findViewById(R.id.tvEquity);
        tvPnl = findViewById(R.id.tvPnl);
        tvMarginFree = findViewById(R.id.tvMarginFree);
        tvPositions = findViewById(R.id.tvPositions);
        webView = findViewById(R.id.webView);

        SharedPreferences prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE);
        int savedVer = prefs.getInt(KEY_CONFIG_VER, 0);
        String savedUrl = prefs.getString(KEY_SERVER_URL, DEFAULT_SERVER_URL);
        if (savedVer < CURRENT_CONFIG_VER || savedUrl.contains("192.168.22.189")) {
            savedUrl = DEFAULT_SERVER_URL;
            prefs.edit()
                    .putString(KEY_SERVER_URL, savedUrl)
                    .putInt(KEY_CONFIG_VER, CURRENT_CONFIG_VER)
                    .apply();
        }
        serverUrl = normalizeUrl(savedUrl);

        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setUseWideViewPort(false);
        ws.setLoadWithOverviewMode(false);
        ws.setTextZoom(100);
        webView.setBackgroundColor(Color.parseColor("#030807"));
        webView.setWebViewClient(new WebViewClient());

        httpClient = new OkHttpClient.Builder()
                .connectTimeout(10, TimeUnit.SECONDS)
                .readTimeout(0, TimeUnit.MILLISECONDS)
                .pingInterval(15, TimeUnit.SECONDS)
                .build();

        Button btnRefresh = findViewById(R.id.btnRefresh);
        Button btnSettings = findViewById(R.id.btnSettings);
        btnRefresh.setOnClickListener(v -> reloadAll());
        btnSettings.setOnClickListener(v -> showServerDialog());

        reloadAll();
    }

    private void reloadAll() {
        webView.loadUrl(serverUrl + "/?embed=android");
        fetchInitialState();
        connectWebSocket();
    }

    private void fetchInitialState() {
        Request req = new Request.Builder().url(serverUrl + "/api/state").build();
        httpClient.newCall(req).enqueue(new Callback() {
            @Override
            public void onFailure(Call call, IOException e) {
                // WebSocket will retry
            }

            @Override
            public void onResponse(Call call, Response response) throws IOException {
                if (response.isSuccessful() && response.body() != null) {
                    String body = response.body().string();
                    mainHandler.post(() -> applyStateJson(body));
                }
            }
        });
    }

    private void connectWebSocket() {
        if (webSocket != null) {
            webSocket.cancel();
            webSocket = null;
        }
        updateBadge("CONNECTING", "#FBBF24");

        String wsUrl = serverUrl
                .replaceFirst("^https://", "wss://")
                .replaceFirst("^http://", "ws://") + "/ws";

        Request req = new Request.Builder().url(wsUrl).build();
        webSocket = httpClient.newWebSocket(req, new WebSocketListener() {
            @Override
            public void onOpen(WebSocket ws, Response response) {
                mainHandler.post(() -> updateBadge("CONNECTED", "#10F5A0"));
            }

            @Override
            public void onMessage(WebSocket ws, String text) {
                mainHandler.post(() -> applyStateJson(text));
            }

            @Override
            public void onFailure(WebSocket ws, Throwable t, Response response) {
                mainHandler.post(() -> {
                    updateBadge("RETRY...", "#FF3B5C");
                    scheduleReconnect();
                });
            }

            @Override
            public void onClosed(WebSocket ws, int code, String reason) {
                mainHandler.post(() -> {
                    updateBadge("CLOSED", "#FF3B5C");
                    scheduleReconnect();
                });
            }
        });
    }

    private void scheduleReconnect() {
        if (isDestroyedFlag) return;
        mainHandler.removeCallbacks(reconnectRunnable);
        mainHandler.postDelayed(reconnectRunnable, 3000);
    }

    private final Runnable reconnectRunnable = this::connectWebSocket;

    private void applyStateJson(String raw) {
        try {
            JSONObject root = new JSONObject(raw);
            JSONObject meta = root.optJSONObject("meta");
            boolean mt5Ok = meta != null && meta.optBoolean("mt5_connected", false);
            updateBadge(mt5Ok ? "MT5 LIVE" : "SIMULASI", mt5Ok ? "#10F5A0" : "#FBBF24");

            JSONObject acc = root.optJSONObject("account");
            if (acc != null) {
                long login = acc.optLong("login", 0);
                String server = acc.optString("server", "Exness-MT5Real20");
                String cur = acc.optString("currency", "USC");
                double bal = acc.optDouble("balance", 0.0);
                double eq = acc.optDouble("equity", 0.0);
                double pnl = acc.optDouble("profit", 0.0);
                double freeMargin = acc.optDouble("margin_free", 0.0);
                int pos = acc.optInt("positions", 0);

                tvAccountMeta.setText(String.format(Locale.US, "MT5: %d • %s (%s)", login, server, cur));
                tvBalance.setText(String.format(Locale.US, "%,.2f %s", bal, cur));
                tvEquity.setText(String.format(Locale.US, "%,.2f %s", eq, cur));

                String pnlSign = pnl >= 0 ? "+" : "";
                tvPnl.setText(String.format(Locale.US, "%s%,.2f %s", pnlSign, pnl, cur));
                tvPnl.setTextColor(Color.parseColor(pnl >= 0 ? "#10F5A0" : "#FF3B5C"));

                tvMarginFree.setText(String.format(Locale.US, "Free Margin: %,.2f %s", freeMargin, cur));
                tvPositions.setText(String.format(Locale.US, "Open Pos: %d", pos));
            }
        } catch (Exception ignored) {
        }
    }

    private void updateBadge(String label, String hexColor) {
        tvConnBadge.setText(label);
        tvConnBadge.setTextColor(Color.parseColor(hexColor));
    }

    private void showServerDialog() {
        final EditText input = new EditText(this);
        input.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        input.setText(serverUrl);
        input.setSelection(input.getText().length());

        new AlertDialog.Builder(this)
                .setTitle("Alamat Server VPS (FHFX)")
                .setMessage("Masukkan URL tunnel HTTPS VPS atau IP VPS (jika port 8000 sudah dibuka)")
                .setView(input)
                .setPositiveButton("Simpan & Hubungkan", (d, w) -> {
                    serverUrl = normalizeUrl(input.getText().toString());
                    getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
                            .edit()
                            .putString(KEY_SERVER_URL, serverUrl)
                            .putInt(KEY_CONFIG_VER, CURRENT_CONFIG_VER)
                            .apply();
                    reloadAll();
                })
                .setNegativeButton("Batal", null)
                .show();
    }

    private static String normalizeUrl(String raw) {
        String s = raw == null ? "" : raw.trim();
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        if (s.isEmpty()) return DEFAULT_SERVER_URL;
        if (!s.startsWith("http://") && !s.startsWith("https://")) {
            s = "https://" + s;
        }
        return s;
    }

    @Override
    protected void onDestroy() {
        isDestroyedFlag = true;
        mainHandler.removeCallbacks(reconnectRunnable);
        if (webSocket != null) webSocket.cancel();
        super.onDestroy();
    }
}
