package com.fhfx.hfh;

import android.Manifest;
import android.animation.ObjectAnimator;
import android.animation.ValueAnimator;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.DecelerateInterpolator;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.concurrent.TimeUnit;

import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;

public class MainActivity extends Activity {
    private static final MediaType JSON_TYPE = MediaType.get("application/json; charset=utf-8");
    private static final String BG_DARK = "#040A08";
    private static final String CARD_BG = "#071510";
    private static final String BORDER_EMERALD = "#144E3A";
    private static final String EMERALD = "#10B981";
    private static final String EMERALD_BRIGHT = "#34D399";
    private static final String GOLD = "#FBBF24";
    private static final String RED = "#EF4444";

    private final OkHttpClient client = new OkHttpClient.Builder()
            .connectTimeout(5, TimeUnit.SECONDS)
            .readTimeout(15, TimeUnit.SECONDS)
            .build();

    private TextView txtMeta;
    private TextView pillMt5;
    private TextView pillAuto;
    private TextView txtBal, txtEq, txtPnl, txtFreeMargin, txtOpenPos;
    private final TextView[] tBias = new TextView[3];
    private final TextView[] tPrice = new TextView[3];
    private final TextView[] tFoot = new TextView[3];
    private final LinearLayout[] colBoxes = new LinearLayout[3];
    private LinearLayout boxOrders;
    private LinearLayout boxMacro;
    private TextView txtMacroTitle, txtMacroBody;
    private WebView web3d;
    private boolean autotradeOn = false;
    private String selectedSymbol = "XAUUSD";
    private final TextView[] pairBtns = new TextView[3];
    private EditText edtLot;

    private static final String[] SYMS = {"XAUUSD", "BTCUSD", "USOIL"};

    private boolean webErrorShown = false;
    private String activeSource = HfhSyncService.SOURCE_VPS;
    private String currentWebUrl = "";

    private void loadWebUrlIfChanged(String targetUrl) {
        if (web3d == null || targetUrl == null) return;
        if (!targetUrl.equals(currentWebUrl) || webErrorShown) {
            webErrorShown = false;
            currentWebUrl = targetUrl;
            web3d.loadUrl(targetUrl);
        }
    }

    private final BroadcastReceiver stateReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            String err = intent.getStringExtra(HfhSyncService.EXTRA_ERROR);
            String json = intent.getStringExtra(HfhSyncService.EXTRA_JSON);
            String src = intent.getStringExtra(HfhSyncService.EXTRA_SOURCE);
            if (err != null) {
                pillMt5.setText("RECONNECT");
                stylePill(pillMt5, "#3B1D1D", "#EF4444", "#FCA5A5");
                if (txtMeta != null) {
                    String hint = err.contains("502")
                            ? "Server 8088 belum aktif di VPS (HTTP 502)"
                            : (err.contains("530") ? "Tunnel Cloudflare offline (HTTP 530)" : err);
                    txtMeta.setText("Server error: " + hint);
                }
            } else if (json != null) {
                activeSource = src != null ? src : HfhSyncService.SOURCE_VPS;
                renderJson(json);
                if (HfhSyncService.SOURCE_CLOUD.equals(activeSource)) {
                    loadWebUrlIfChanged(HfhSyncService.CLOUD_FALLBACK_URL + "/?embed=1");
                } else {
                    loadWebUrlIfChanged(getServerUrl() + "/?embed=1");
                }
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        buildUi();
        animateHudPanel(colBoxes[0], 60);
        animateHudPanel(colBoxes[1], 140);
        animateHudPanel(colBoxes[2], 220);
        animateHudPanel(boxMacro, 280);
        animateHudPanel(boxOrders, 340);
        startPulse(pillMt5);
        startSyncService();
    }

    private void startSyncService() {
        Intent svc = new Intent(this, HfhSyncService.class);
        startService(svc);
    }

    private String getServerUrl() {
        SharedPreferences prefs = getSharedPreferences(HfhSyncService.PREFS_NAME, MODE_PRIVATE);
        String url = prefs.getString(HfhSyncService.KEY_SERVER_URL, HfhSyncService.DEFAULT_SERVER_URL);
        if (url.contains("192.168.22.189")) {
            url = HfhSyncService.DEFAULT_SERVER_URL;
            prefs.edit().putString(HfhSyncService.KEY_SERVER_URL, url).apply();
        }
        return url.replaceAll("/+$", "");
    }

    private int dp(int v) {
        return Math.round(v * getResources().getDisplayMetrics().density);
    }

    private GradientDrawable boxDrawable(String fillHex, String strokeHex, int radiusDp) {
        GradientDrawable gd = new GradientDrawable();
        gd.setColor(Color.parseColor(fillHex));
        gd.setStroke(dp(1), Color.parseColor(strokeHex));
        gd.setCornerRadius(dp(radiusDp));
        return gd;
    }

    private void animateHudPanel(View v, long delayMs) {
        if (v == null) return;
        v.setAlpha(0f);
        v.setTranslationY(24f);
        v.animate()
            .alpha(1f)
            .translationY(0f)
            .setDuration(420)
            .setStartDelay(delayMs)
            .setInterpolator(new DecelerateInterpolator())
            .start();
    }

    private void startPulse(View v) {
        if (v == null) return;
        ObjectAnimator pulse = ObjectAnimator.ofFloat(v, "alpha", 1f, 0.65f, 1f);
        pulse.setDuration(1800);
        pulse.setRepeatCount(ValueAnimator.INFINITE);
        pulse.start();
    }

    private void stylePill(TextView tv, String fillHex, String strokeHex, String textHex) {
        tv.setBackground(boxDrawable(fillHex, strokeHex, 14));
        tv.setTextColor(Color.parseColor(textHex));
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void buildUi() {
        android.util.DisplayMetrics dm = getResources().getDisplayMetrics();
        float screenWdp = dm.widthPixels / dm.density;
        float screenHdp = dm.heightPixels / dm.density;
        boolean isTablet = screenWdp >= 600f;
        int pad = dp(isTablet ? 14 : 8);
        int web3dHeightDp = Math.max(300, Math.round(screenHdp * (isTablet ? 0.54f : 0.48f)));

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setVerticalScrollBarEnabled(false);
        scroll.setBackgroundColor(Color.parseColor(BG_DARK));

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(Color.parseColor(BG_DARK));
        root.setPadding(pad, pad, pad, dp(isTablet ? 16 : 10));

        // 1. TOP HEADER
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(2), dp(2), dp(2), dp(8));

        LinearLayout titleCol = new LinearLayout(this);
        titleCol.setOrientation(LinearLayout.VERTICAL);
        titleCol.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

        TextView title = new TextView(this);
        title.setText("HFH // AI TRADING MONITOR");
        title.setTextColor(Color.parseColor(EMERALD_BRIGHT));
        title.setTextSize(14f);
        title.setTypeface(null, Typeface.NORMAL);

        txtMeta = new TextView(this);
        txtMeta.setText("MT5: -- • Exness (Connecting...)");
        txtMeta.setTextColor(Color.parseColor("#94A3B8"));
        txtMeta.setTextSize(10.5f);
        titleCol.addView(title);
        titleCol.addView(txtMeta);
        header.addView(titleCol);

        pillMt5 = new TextView(this);
        pillMt5.setText("MT5 LIVE");
        pillMt5.setTextSize(10f);
        pillMt5.setTypeface(null, Typeface.NORMAL);
        pillMt5.setPadding(dp(8), dp(4), dp(8), dp(4));
        stylePill(pillMt5, "#0B291E", EMERALD, EMERALD_BRIGHT);
        header.addView(pillMt5);

        pillAuto = new TextView(this);
        pillAuto.setText("AUTO OFF");
        pillAuto.setTextSize(10f);
        pillAuto.setTypeface(null, Typeface.NORMAL);
        pillAuto.setPadding(dp(8), dp(4), dp(8), dp(4));
        LinearLayout.LayoutParams autoLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        autoLp.setMargins(dp(5), 0, dp(5), 0);
        pillAuto.setLayoutParams(autoLp);
        stylePill(pillAuto, "#3B1518", RED, "#FCA5A5");
        pillAuto.setOnClickListener(v -> toggleAutotrade(!autotradeOn));
        header.addView(pillAuto);

        TextView btnRefresh = new TextView(this);
        btnRefresh.setText("↻");
        btnRefresh.setTextColor(Color.WHITE);
        btnRefresh.setTextSize(15f);
        btnRefresh.setPadding(dp(8), dp(3), dp(8), dp(3));
        btnRefresh.setBackground(boxDrawable(CARD_BG, BORDER_EMERALD, 8));
        btnRefresh.setOnClickListener(v -> triggerCio());
        header.addView(btnRefresh);

        TextView btnSettings = new TextView(this);
        btnSettings.setText("⚙");
        btnSettings.setTextColor(Color.WHITE);
        btnSettings.setTextSize(14f);
        btnSettings.setPadding(dp(8), dp(3), dp(8), dp(3));
        LinearLayout.LayoutParams setLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        setLp.setMargins(dp(5), 0, 0, 0);
        btnSettings.setLayoutParams(setLp);
        btnSettings.setBackground(boxDrawable(CARD_BG, BORDER_EMERALD, 8));
        btnSettings.setOnClickListener(v -> showSettingsDialog());
        header.addView(btnSettings);

        root.addView(header);

        // 2. ACCOUNT SUMMARY CARD
        LinearLayout accCard = new LinearLayout(this);
        accCard.setOrientation(LinearLayout.VERTICAL);
        accCard.setBackground(boxDrawable(CARD_BG, BORDER_EMERALD, 10));
        accCard.setPadding(dp(10), dp(8), dp(10), dp(8));
        LinearLayout.LayoutParams accLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        accLp.setMargins(0, 0, 0, dp(7));
        accCard.setLayoutParams(accLp);

        LinearLayout accRow1 = new LinearLayout(this);
        accRow1.setOrientation(LinearLayout.HORIZONTAL);
        txtBal = addMetricCol(accRow1, "BALANCE", "--", "#FFFFFF", Gravity.START);
        txtEq = addMetricCol(accRow1, "EQUITY", "--", "#FFFFFF", Gravity.START);
        txtPnl = addMetricCol(accRow1, "PnL (FLOATING)", "+0.00", EMERALD_BRIGHT, Gravity.END);
        accCard.addView(accRow1);

        LinearLayout accRow2 = new LinearLayout(this);
        accRow2.setOrientation(LinearLayout.HORIZONTAL);
        accRow2.setPadding(0, dp(5), 0, 0);
        txtFreeMargin = new TextView(this);
        txtFreeMargin.setText("Free Margin: --");
        txtFreeMargin.setTextColor(Color.parseColor("#94A3B8"));
        txtFreeMargin.setTextSize(10.5f);
        txtFreeMargin.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        txtOpenPos = new TextView(this);
        txtOpenPos.setText("Open Pos: 0");
        txtOpenPos.setTextColor(Color.parseColor(EMERALD_BRIGHT));
        txtOpenPos.setTextSize(10.5f);
        txtOpenPos.setTypeface(null, Typeface.NORMAL);
        accRow2.addView(txtFreeMargin);
        accRow2.addView(txtOpenPos);
        accCard.addView(accRow2);
        root.addView(accCard);

        // 3. 3-INSTRUMENT TICKER STRIP
        LinearLayout tickerRow = new LinearLayout(this);
        tickerRow.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams tickLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tickLp.setMargins(0, 0, 0, dp(7));
        tickerRow.setLayoutParams(tickLp);

        for (int i = 0; i < 3; i++) {
            final int idx = i;
            LinearLayout tc = new LinearLayout(this);
            tc.setOrientation(LinearLayout.VERTICAL);
            tc.setBackground(boxDrawable(CARD_BG, i == 1 ? "#92400E" : BORDER_EMERALD, 8));
            tc.setPadding(dp(7), dp(6), dp(7), dp(6));
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            if (i < 2) clp.setMargins(0, 0, dp(5), 0);
            tc.setLayoutParams(clp);

            LinearLayout top = new LinearLayout(this);
            top.setOrientation(LinearLayout.HORIZONTAL);
            TextView symTv = new TextView(this);
            symTv.setText(SYMS[i]);
            symTv.setTextColor(Color.parseColor("#CBD5E1"));
            symTv.setTextSize(10f);
            symTv.setTypeface(null, Typeface.NORMAL);
            symTv.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));

            tBias[i] = new TextView(this);
            tBias[i].setText("WAIT");
            tBias[i].setTextSize(8.5f);
            tBias[i].setTypeface(null, Typeface.NORMAL);
            tBias[i].setTextColor(Color.parseColor(GOLD));
            top.addView(symTv);
            top.addView(tBias[i]);
            tc.addView(top);

            tPrice[i] = new TextView(this);
            tPrice[i].setText("--");
            tPrice[i].setTextColor(Color.WHITE);
            tPrice[i].setTextSize(13f);
            tPrice[i].setTypeface(null, Typeface.NORMAL);
            tPrice[i].setPadding(0, dp(2), 0, dp(2));
            tc.addView(tPrice[i]);

            tFoot[i] = new TextView(this);
            tFoot[i].setText("0/6 • STANDBY");
            tFoot[i].setTextColor(Color.parseColor("#94A3B8"));
            tFoot[i].setTextSize(8.5f);
            tc.addView(tFoot[i]);

            tc.setOnClickListener(v -> selectSymbol(SYMS[idx]));
            tickerRow.addView(tc);
        }
        root.addView(tickerRow);

        // 4. CENTER LIVE 3D 5-AGENT OFFICE STAGE (WebView)
        web3d = new WebView(this);
        LinearLayout.LayoutParams wlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(web3dHeightDp));
        wlp.setMargins(0, 0, 0, dp(7));
        web3d.setLayoutParams(wlp);
        web3d.setBackgroundColor(Color.parseColor(BG_DARK));
        WebSettings ws = web3d.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setCacheMode(WebSettings.LOAD_NO_CACHE);
        web3d.clearCache(true);
        web3d.setWebViewClient(new WebViewClient() {
            @Override
            public void onReceivedHttpError(WebView view, android.webkit.WebResourceRequest request, android.webkit.WebResourceResponse errorResponse) {
                if (request != null && request.isForMainFrame()) {
                    int code = errorResponse != null ? errorResponse.getStatusCode() : 0;
                    if (code >= 400) {
                        showWebErrorPage(view, "HTTP " + code, code == 502
                                ? "Tunnel Cloudflare aktif, tetapi server Kantor AI (port 8088) di VPS belum berjalan."
                                : (code == 530 ? "Tunnel Cloudflare offline atau URL sudah berubah." : "Server mengembalikan error HTTP " + code + "."));
                    }
                }
            }

            @Override
            public void onReceivedError(WebView view, android.webkit.WebResourceRequest request, android.webkit.WebResourceError error) {
                if (request != null && request.isForMainFrame()) {
                    CharSequence desc = error != null ? error.getDescription() : "Koneksi gagal";
                    showWebErrorPage(view, "Offline", "Gagal terhubung ke server: " + desc);
                }
            }
        });
        web3d.setOnTouchListener((v, event) -> {
            v.getParent().requestDisallowInterceptTouchEvent(true);
            return false;
        });
        web3d.loadUrl(getServerUrl() + "/?embed=1");
        root.addView(web3d);

        // 5. BOTTOM 3-COLUMN PLAN & CHECKLIST + OPEN ORDERS
        LinearLayout bottomCols = new LinearLayout(this);
        bottomCols.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < 3; i++) {
            colBoxes[i] = new LinearLayout(this);
            colBoxes[i].setOrientation(LinearLayout.VERTICAL);
            colBoxes[i].setBackground(boxDrawable(CARD_BG, BORDER_EMERALD, 8));
            colBoxes[i].setPadding(dp(6), dp(6), dp(6), dp(6));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
            if (i < 2) lp.setMargins(0, 0, dp(5), 0);
            colBoxes[i].setLayoutParams(lp);
            bottomCols.addView(colBoxes[i]);
        }
        root.addView(bottomCols);

        // 5b. COMPACT MACRO ANALYST HUD (News Schedule & Fundamental Analysis)
        boxMacro = new LinearLayout(this);
        boxMacro.setOrientation(LinearLayout.VERTICAL);
        boxMacro.setBackground(boxDrawable("#06131C", "#1E40AF", 8));
        boxMacro.setPadding(dp(8), dp(5), dp(8), dp(5));
        LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        mlp.setMargins(0, dp(5), 0, 0);
        boxMacro.setLayoutParams(mlp);

        txtMacroTitle = new TextView(this);
        txtMacroTitle.setText("MACRO ANALYST • Memuat sentimen & jadwal news...");
        txtMacroTitle.setTextColor(Color.parseColor("#38BDF8"));
        txtMacroTitle.setTextSize(9.5f);
        boxMacro.addView(txtMacroTitle);

        txtMacroBody = new TextView(this);
        txtMacroBody.setText("Menunggu sinkronisasi kalender ekonomi...");
        txtMacroBody.setTextColor(Color.parseColor("#CBD5E1"));
        txtMacroBody.setTextSize(9f);
        txtMacroBody.setPadding(0, dp(2), 0, 0);
        boxMacro.addView(txtMacroBody);
        root.addView(boxMacro);

        boxOrders = new LinearLayout(this);
        boxOrders.setOrientation(LinearLayout.VERTICAL);
        boxOrders.setBackground(boxDrawable("#05100C", BORDER_EMERALD, 8));
        boxOrders.setPadding(dp(7), dp(4), dp(7), dp(4));
        LinearLayout.LayoutParams olp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        olp.setMargins(0, dp(5), 0, dp(5));
        boxOrders.setLayoutParams(olp);
        root.addView(boxOrders);

        // 6. BOTTOM INSTANT EXECUTION HUD (Compact)
        LinearLayout hud = new LinearLayout(this);
        hud.setOrientation(LinearLayout.VERTICAL);
        hud.setBackground(boxDrawable("#071510", BORDER_EMERALD, 8));
        hud.setPadding(dp(8), dp(6), dp(8), dp(7));

        TextView hudTitle = new TextView(this);
        hudTitle.setText("INSTANT EXECUTION HUD");
        hudTitle.setTextColor(Color.parseColor(EMERALD_BRIGHT));
        hudTitle.setTextSize(10f);
        hudTitle.setTypeface(null, Typeface.NORMAL);
        hudTitle.setPadding(0, 0, 0, dp(6));
        hud.addView(hudTitle);

        // Pair Selector + Lot Size Row
        LinearLayout ctrlRow = new LinearLayout(this);
        ctrlRow.setOrientation(LinearLayout.HORIZONTAL);
        ctrlRow.setGravity(Gravity.CENTER_VERTICAL);
        ctrlRow.setPadding(0, 0, 0, dp(7));

        for (int i = 0; i < 3; i++) {
            final int idx = i;
            TextView pb = new TextView(this);
            pb.setText(SYMS[i]);
            pb.setTextSize(10f);
            pb.setTypeface(null, Typeface.NORMAL);
            pb.setGravity(Gravity.CENTER);
            pb.setPadding(dp(8), dp(6), dp(8), dp(6));
            LinearLayout.LayoutParams plp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            plp.setMargins(0, 0, dp(4), 0);
            pb.setLayoutParams(plp);
            pb.setOnClickListener(v -> selectSymbol(SYMS[idx]));
            pairBtns[i] = pb;
            ctrlRow.addView(pb);
        }

        LinearLayout lotSpacer = new LinearLayout(this);
        lotSpacer.setLayoutParams(new LinearLayout.LayoutParams(0, 1, 1f));
        ctrlRow.addView(lotSpacer);

        TextView btnMinus = makeHudBtn("-", "#0F291E", BORDER_EMERALD, "#FFFFFF", 12f);
        btnMinus.setPadding(dp(10), dp(4), dp(10), dp(4));
        btnMinus.setOnClickListener(v -> adjustLot(-0.01));
        ctrlRow.addView(btnMinus);

        edtLot = new EditText(this);
        edtLot.setText("0.01");
        edtLot.setTextColor(Color.WHITE);
        edtLot.setTextSize(11.5f);
        edtLot.setTypeface(null, Typeface.NORMAL);
        edtLot.setGravity(Gravity.CENTER);
        edtLot.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        edtLot.setBackground(boxDrawable("#040B08", BORDER_EMERALD, 6));
        edtLot.setPadding(dp(8), dp(4), dp(8), dp(4));
        LinearLayout.LayoutParams elp = new LinearLayout.LayoutParams(dp(58), ViewGroup.LayoutParams.WRAP_CONTENT);
        elp.setMargins(dp(4), 0, dp(4), 0);
        edtLot.setLayoutParams(elp);
        ctrlRow.addView(edtLot);

        TextView btnPlus = makeHudBtn("+", "#0F291E", BORDER_EMERALD, "#FFFFFF", 12f);
        btnPlus.setPadding(dp(10), dp(4), dp(10), dp(4));
        btnPlus.setOnClickListener(v -> adjustLot(0.01));
        ctrlRow.addView(btnPlus);

        hud.addView(ctrlRow);

        // Row 1: BUY & SELL
        LinearLayout orderRow = new LinearLayout(this);
        orderRow.setOrientation(LinearLayout.HORIZONTAL);
        orderRow.setPadding(0, 0, 0, dp(6));

        TextView btnBuy = makeHudBtn("BUY", "#064E3B", EMERALD, "#A7F3D0", 11f);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        blp.setMargins(0, 0, dp(5), 0);
        btnBuy.setLayoutParams(blp);
        btnBuy.setPadding(dp(6), dp(7), dp(6), dp(7));
        btnBuy.setOnClickListener(v -> sendTradeAction("BUY"));
        orderRow.addView(btnBuy);

        TextView btnSell = makeHudBtn("SELL", "#7F1D1D", RED, "#FECACA", 11f);
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        btnSell.setLayoutParams(slp);
        btnSell.setPadding(dp(6), dp(7), dp(6), dp(7));
        btnSell.setOnClickListener(v -> sendTradeAction("SELL"));
        orderRow.addView(btnSell);
        hud.addView(orderRow);

        // Row 2: SL+ 10 PIPS, CLOSED HALF, CLOSED ALL
        LinearLayout mgmtRow = new LinearLayout(this);
        mgmtRow.setOrientation(LinearLayout.HORIZONTAL);

        TextView btnSlPlus = makeHudBtn("SL+ 10 PIPS", "#1E3A8A", "#3B82F6", "#BFDBFE", 9.5f);
        LinearLayout.LayoutParams mlp1 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        mlp1.setMargins(0, 0, dp(4), 0);
        btnSlPlus.setLayoutParams(mlp1);
        btnSlPlus.setPadding(dp(4), dp(6), dp(4), dp(6));
        btnSlPlus.setOnClickListener(v -> sendTradeAction("SL_PLUS_10"));
        mgmtRow.addView(btnSlPlus);

        TextView btnHalf = makeHudBtn("CLOSED HALF", "#78350F", GOLD, "#FDE68A", 9.5f);
        LinearLayout.LayoutParams mlp2 = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        mlp2.setMargins(0, 0, dp(4), 0);
        btnHalf.setLayoutParams(mlp2);
        btnHalf.setPadding(dp(4), dp(6), dp(4), dp(6));
        btnHalf.setOnClickListener(v -> sendTradeAction("CLOSE_HALF"));
        mgmtRow.addView(btnHalf);

        TextView btnCloseAll = makeHudBtn("CLOSED ALL", "#450A0A", RED, "#FCA5A5", 9.5f);
        btnCloseAll.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        btnCloseAll.setPadding(dp(4), dp(6), dp(4), dp(6));
        btnCloseAll.setOnClickListener(v -> sendTradeAction("CLOSE_ALL"));
        mgmtRow.addView(btnCloseAll);

        hud.addView(mgmtRow);
        root.addView(hud);

        selectSymbol(selectedSymbol);
        scroll.addView(root);
        setContentView(scroll);
    }

    private TextView makeHudBtn(String text, String fill, String stroke, String textColor, float sizeSp) {
        TextView tv = new TextView(this);
        tv.setText(text);
        tv.setTextColor(Color.parseColor(textColor));
        tv.setTextSize(sizeSp);
        tv.setTypeface(null, Typeface.NORMAL);
        tv.setGravity(Gravity.CENTER);
        tv.setBackground(boxDrawable(fill, stroke, 8));
        return tv;
    }

    private void selectSymbol(String sym) {
        selectedSymbol = sym;
        for (int i = 0; i < 3; i++) {
            if (pairBtns[i] == null) continue;
            boolean active = SYMS[i].equals(sym);
            pairBtns[i].setBackground(boxDrawable(active ? "#064E3B" : "#0B1612", active ? EMERALD_BRIGHT : BORDER_EMERALD, 6));
            pairBtns[i].setTextColor(Color.parseColor(active ? "#FFFFFF" : "#94A3B8"));
        }
    }

    private void adjustLot(double delta) {
        double cur = 0.01;
        try {
            cur = Double.parseDouble(edtLot.getText().toString().trim());
        } catch (Exception ignored) {}
        double next = Math.max(0.01, Math.round((cur + delta) * 100.0) / 100.0);
        edtLot.setText(String.format(java.util.Locale.US, "%.2f", next));
    }

    private void sendTradeAction(String action) {
        if (HfhSyncService.SOURCE_CLOUD.equals(activeSource)) {
            Toast.makeText(this, "VPS MT5 offline — mode Cloud Read-Only.", Toast.LENGTH_SHORT).show();
            return;
        }
        double lot = 0.01;
        try {
            lot = Double.parseDouble(edtLot.getText().toString().trim());
        } catch (Exception ignored) {}
        if (lot < 0.01) lot = 0.01;
        final double finalLot = lot;
        Toast.makeText(this, "Memproses " + action + " (" + selectedSymbol + ")...", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            try {
                JSONObject bodyObj = new JSONObject();
                bodyObj.put("action", action);
                bodyObj.put("symbol", selectedSymbol);
                bodyObj.put("lot", finalLot);
                RequestBody body = RequestBody.create(bodyObj.toString(), MediaType.get("application/json; charset=utf-8"));
                Request req = new Request.Builder().url(getServerUrl() + "/api/trade/action").post(body).build();
                try (Response resp = client.newCall(req).execute()) {
                    String respStr = resp.body() != null ? resp.body().string() : "";
                    JSONObject resJson = new JSONObject(respStr);
                    String msg = resJson.optString("message", respStr);
                    runOnUiThread(() -> Toast.makeText(this, msg, Toast.LENGTH_LONG).show());
                }
            } catch (Exception e) {
                runOnUiThread(() -> Toast.makeText(this, "Gagal eksekusi: " + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        }).start();
    }

    private TextView addMetricCol(LinearLayout parent, String label, String val, String valColor, int gravity) {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(gravity);
        col.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView lbl = new TextView(this);
        lbl.setText(label);
        lbl.setTextColor(Color.parseColor("#6EE7B7"));
        lbl.setTextSize(9f);
        lbl.setTypeface(null, Typeface.NORMAL);
        TextView v = new TextView(this);
        v.setText(val);
        v.setTextColor(Color.parseColor(valColor));
        v.setTextSize(14f);
        v.setTypeface(null, Typeface.NORMAL);
        col.addView(lbl);
        col.addView(v);
        parent.addView(col);
        return v;
    }

    private void showSettingsDialog() {
        EditText edt = new EditText(this);
        edt.setText(getServerUrl());
        edt.setInputType(InputType.TYPE_TEXT_VARIATION_URI);
        new AlertDialog.Builder(this)
                .setTitle("Pengaturan Server VPS")
                .setMessage("Masukkan URL Server 3D Office & MT5 Sync:")
                .setView(edt)
                .setPositiveButton("Simpan", (d, w) -> {
                    String u = edt.getText().toString().trim().replaceAll("/+$", "");
                    getSharedPreferences(HfhSyncService.PREFS_NAME, MODE_PRIVATE)
                            .edit().putString(HfhSyncService.KEY_SERVER_URL, u).apply();
                    web3d.loadUrl(u + "/?embed=1");
                    Toast.makeText(this, "Disimpan: " + u, Toast.LENGTH_SHORT).show();
                })
                .setNegativeButton("Batal", null)
                .show();
    }

    private void toggleAutotrade(boolean enabled) {
        if (HfhSyncService.SOURCE_CLOUD.equals(activeSource)) {
            Toast.makeText(this, "VPS MT5 offline — AUTO TRADE tidak tersedia di mode Cloud.", Toast.LENGTH_SHORT).show();
            return;
        }
        new Thread(() -> {
            try {
                RequestBody body = RequestBody.create("{\"enabled\":" + enabled + "}", JSON_TYPE);
                Request req = new Request.Builder().url(getServerUrl() + "/api/autotrade").post(body).build();
                try (Response resp = client.newCall(req).execute()) {
                    String msg = resp.isSuccessful()
                            ? "Autotrade " + (enabled ? "DIAKTIFKAN" : "DINONAKTIFKAN")
                            : "Gagal (HTTP " + resp.code() + ")";
                    runOnUiThread(() -> Toast.makeText(this, msg, Toast.LENGTH_SHORT).show());
                }
            } catch (Exception e) {
                runOnUiThread(() -> Toast.makeText(this, "Error: " + e.getMessage(), Toast.LENGTH_SHORT).show());
            }
        }).start();
    }

    private void showWebErrorPage(WebView view, String title, String detail) {
        webErrorShown = true;
        String safeUrl = android.text.TextUtils.htmlEncode(getServerUrl());
        String safeTitle = android.text.TextUtils.htmlEncode(title);
        String safeDetail = android.text.TextUtils.htmlEncode(detail);
        String html = "<!DOCTYPE html><html><body style='margin:0;background:#040A08;color:#E2E8F0;"
                + "font-family:sans-serif;display:flex;align-items:center;justify-content:center;height:100vh;padding:20px;box-sizing:border-box;'>"
                + "<div style='background:#071510;border:1px solid #EF4444;border-radius:12px;padding:18px;max-width:420px;text-align:center;'>"
                + "<div style='color:#FCA5A5;font-size:15px;font-weight:bold;margin-bottom:8px;'>Kantor AI Tidak Terhubung (" + safeTitle + ")</div>"
                + "<div style='color:#CBD5E1;font-size:12px;line-height:1.5;margin-bottom:10px;'>" + safeDetail + "</div>"
                + "<div style='color:#94A3B8;font-size:10px;word-break:break-all;margin-bottom:12px;'>" + safeUrl + "</div>"
                + "<div style='color:#34D399;font-size:11px;'>Aplikasi akan otomatis memuat ulang saat server VPS aktif kembali.</div>"
                + "</div></body></html>";
        view.loadDataWithBaseURL(null, html, "text/html", "UTF-8", null);
    }

    private void triggerCio() {
        if (webErrorShown && web3d != null) {
            webErrorShown = false;
            web3d.loadUrl(getServerUrl() + "/?embed=1");
        }
        Toast.makeText(this, "Menjalankan analisa 5-Agent CIO...", Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            try {
                RequestBody body = RequestBody.create("{}", JSON_TYPE);
                Request req = new Request.Builder().url(getServerUrl() + "/api/cio/run").post(body).build();
                try (Response resp = client.newCall(req).execute()) {
                    runOnUiThread(() -> Toast.makeText(this, resp.isSuccessful() ? "CIO Synced" : "HTTP " + resp.code(), Toast.LENGTH_SHORT).show());
                }
            } catch (Exception e) {
                runOnUiThread(() -> Toast.makeText(this, "Error: " + e.getMessage(), Toast.LENGTH_SHORT).show());
            }
        }).start();
    }

    private void renderJson(String raw) {
        try {
            JSONObject root = new JSONObject(raw);
            boolean mt5Ok = root.optBoolean("mt5_connected", false);
            autotradeOn = root.optBoolean("autotrade_enabled", false);

            boolean isCloud = HfhSyncService.SOURCE_CLOUD.equals(activeSource) || "github_cloud".equals(root.optString("source", ""));
            if (isCloud) {
                pillMt5.setText("CLOUD 24/7");
                stylePill(pillMt5, "#0C223D", "#38BDF8", "#BAE6FD");
            } else {
                pillMt5.setText(mt5Ok ? "MT5 LIVE" : "MT5 OFF");
                stylePill(pillMt5, mt5Ok ? "#0B291E" : "#3B1D1D", mt5Ok ? EMERALD : RED, mt5Ok ? EMERALD_BRIGHT : "#FCA5A5");
            }

            pillAuto.setText(autotradeOn ? "AUTO ON" : "AUTO OFF");
            stylePill(pillAuto, autotradeOn ? "#0B291E" : "#3B1518", autotradeOn ? EMERALD : RED, autotradeOn ? EMERALD_BRIGHT : "#FCA5A5");

            JSONObject acc = root.optJSONObject("account");
            if (acc != null) {
                String cur = acc.optString("currency", "");
                txtMeta.setText("MT5: " + acc.opt("login") + " • " + acc.optString("server", "-") + " (" + cur + ")");
                txtBal.setText(String.format("%,.2f %s", acc.optDouble("balance", 0), cur));
                txtEq.setText(String.format("%,.2f %s", acc.optDouble("equity", 0), cur));
                double fp = acc.optDouble("floating_pnl", 0);
                txtPnl.setText(String.format("%+,.2f %s", fp, cur));
                txtPnl.setTextColor(Color.parseColor(fp >= 0 ? EMERALD_BRIGHT : "#FCA5A5"));
                txtFreeMargin.setText(String.format("Free Margin: %,.2f %s  |  Daily: %+,.2f", acc.optDouble("margin_free", 0), cur, acc.optDouble("daily_pnl", 0)));
            }

            JSONArray posArr = root.optJSONArray("open_positions");
            int posLen = posArr != null ? posArr.length() : 0;
            txtOpenPos.setText("Open Pos: " + posLen);

            JSONObject recap = root.optJSONObject("recap");
            JSONObject macro = root.optJSONObject("macro");
            if (macro != null && txtMacroTitle != null && txtMacroBody != null) {
                String mSent = macro.optString("sentiment", "-");
                String mReg = macro.optString("regime", "-");
                String mPerm = macro.optString("permission", "CLEAR TO TRADE");
                int fng = macro.optInt("fng_value", 50);
                txtMacroTitle.setText("MACRO ANALYST • " + mSent + " (" + mReg + ") • F&G " + fng + " • " + mPerm);
                JSONArray evs = macro.optJSONArray("upcoming_events");
                if (evs == null) evs = macro.optJSONArray("events");
                StringBuilder mb = new StringBuilder();
                String mDate = macro.optString("timestamp_wib", "");
                String ddMm = (mDate.length() >= 10) ? (mDate.substring(8, 10) + "/" + mDate.substring(5, 7)) : new java.text.SimpleDateFormat("dd/MM", java.util.Locale.getDefault()).format(new java.util.Date());
                if (evs != null && evs.length() > 0) {
                    int lim = Math.min(2, evs.length());
                    for (int e = 0; e < lim; e++) {
                        JSONObject ev = evs.optJSONObject(e);
                        if (ev != null) {
                            if (mb.length() > 0) mb.append("\n");
                            String wibTime = ev.optString("wib", "--:--");
                            String pv = ev.optString("previous", "-");
                            String fc = ev.optString("forecast", "-");
                            String act = ev.optString("actual", "-");
                            if (pv.isEmpty()) pv = "-";
                            if (fc.isEmpty()) fc = "-";
                            if (act.isEmpty()) act = "-";
                            mb.append("• ").append(ddMm).append(" ").append(wibTime).append(" WIB ")
                              .append(ev.optString("title", "News"))
                              .append(" | Pv: ").append(pv)
                              .append(" Fc: ").append(fc)
                              .append(" Act: ").append(act);
                        }
                    }
                } else {
                    mb.append(macro.optString("halt_reason", "Tidak ada berita high-impact terdekat • Aman untuk trading."));
                }
                txtMacroBody.setText(mb.toString());
            }
            int rOpen = recap != null ? recap.optInt("opened", 0) : 0;
            int rTp = recap != null ? recap.optInt("hit_tp", 0) : 0;
            int rBe = recap != null ? recap.optInt("hit_be", 0) : 0;
            int rSl = recap != null ? recap.optInt("hit_sl", 0) : 0;
            String rDate = recap != null ? recap.optString("date_wib", "") : "";
            if (rDate.isEmpty()) {
                rDate = new java.text.SimpleDateFormat("dd/MM/yyyy", java.util.Locale.getDefault()).format(new java.util.Date());
            }

            boxOrders.removeAllViews();
            TextView recapTv = new TextView(this);
            recapTv.setText("Rekap Harian 24 jam (" + rDate + "): Dibuka: " + rOpen + "  TP: " + rTp + "  BE: " + rBe + "  SL: " + rSl);
            recapTv.setTextColor(Color.parseColor("#E2E8F0"));
            recapTv.setTextSize(10f);
            recapTv.setTypeface(null, Typeface.NORMAL);
            boxOrders.addView(recapTv);

            if (posLen == 0) {
                TextView tv = new TextView(this);
                tv.setText("CIO: " + root.optString("cio_verdict", "Standby") + "  •  Belum ada order aktif");
                tv.setTextColor(Color.parseColor("#94A3B8"));
                tv.setTextSize(9.5f);
                boxOrders.addView(tv);
            } else {
                for (int i = 0; i < Math.min(posLen, 3); i++) {
                    JSONObject p = posArr.getJSONObject(i);
                    double pnl = p.optDouble("profit", 0);
                    TextView tv = new TextView(this);
                    tv.setText("#" + p.opt("ticket") + " " + p.optString("symbol") + " " + p.optString("type")
                            + " " + p.optDouble("volume") + " @ " + p.optDouble("price_open")
                            + " | PnL: " + String.format("%+.2f", pnl));
                    tv.setTextColor(Color.parseColor(pnl >= 0 ? EMERALD_BRIGHT : "#FCA5A5"));
                    tv.setTextSize(9.5f);
                    boxOrders.addView(tv);
                }
            }

            JSONObject insts = root.optJSONObject("instruments");
            if (insts != null) {
                for (int i = 0; i < 3; i++) {
                    JSONObject inst = insts.optJSONObject(SYMS[i]);
                    if (inst == null) continue;
                    String sig = inst.optString("signal", "WAIT");
                    String rStat = inst.optString("risk_status", "WAIT");
                    tBias[i].setText(sig);
                    tBias[i].setTextColor(Color.parseColor("BUY".equals(sig) ? EMERALD_BRIGHT : ("SELL".equals(sig) ? RED : GOLD)));
                    tPrice[i].setText(String.valueOf(inst.opt("bid")));
                    tFoot[i].setText(inst.optString("score", "0/6") + " • " + rStat);

                    colBoxes[i].removeAllViews();
                    TextView h = new TextView(this);
                    h.setText(SYMS[i] + " (" + sig + ")");
                    h.setTextColor(Color.parseColor("BUY".equals(sig) ? EMERALD_BRIGHT : ("SELL".equals(sig) ? "#FCA5A5" : GOLD)));
                    h.setTextSize(10f);
                    h.setTypeface(null, Typeface.NORMAL);
                    colBoxes[i].addView(h);

                    addPlanLine(colBoxes[i], "Entry", String.valueOf(inst.opt("entry")), "#38BDF8");
                    addPlanLine(colBoxes[i], "SL", String.valueOf(inst.opt("sl")), "#FCA5A5");
                    addPlanLine(colBoxes[i], "TP1", String.valueOf(inst.opt("tp1")), EMERALD_BRIGHT);
                    addPlanLine(colBoxes[i], "TP2", String.valueOf(inst.opt("tp2")), EMERALD_BRIGHT);
                    addPlanLine(colBoxes[i], "TP3", String.valueOf(inst.opt("tp3")), EMERALD_BRIGHT);
                    addPlanLine(colBoxes[i], "CRO", rStat + " " + inst.optDouble("lot_size", 0) + "L", GOLD);
                }
            }
        } catch (Exception ignored) {
        }
    }

    private void addPlanLine(LinearLayout parent, String k, String v, String labelColor) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setBackground(boxDrawable("#061913", "#103A2B", 4));
        row.setPadding(dp(4), dp(2), dp(4), dp(2));
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        rlp.setMargins(0, dp(2), 0, 0);
        row.setLayoutParams(rlp);
        TextView tk = new TextView(this);
        tk.setText(k);
        tk.setTextColor(Color.parseColor(labelColor));
        tk.setTextSize(8.5f);
        tk.setTypeface(null, Typeface.NORMAL);
        tk.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView tv = new TextView(this);
        tv.setText(v);
        tv.setTextColor(Color.WHITE);
        tv.setTextSize(8.5f);
        tv.setTypeface(null, Typeface.NORMAL);
        row.addView(tk);
        row.addView(tv);
        parent.addView(row);
    }

    @Override
    protected void onResume() {
        super.onResume();
        IntentFilter filter = new IntentFilter(HfhSyncService.ACTION_STATE_UPDATE);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(stateReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(stateReceiver, filter);
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        try { unregisterReceiver(stateReceiver); } catch (Exception ignored) {}
    }
}
