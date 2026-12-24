package com.fhfx.hfh;

import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

public class HfhWidgetProvider extends AppWidgetProvider {

    private static final String KEY_LAST_JSON = "widget_last_json";

    @Override
    public void onUpdate(Context context, AppWidgetManager appWidgetManager, int[] appWidgetIds) {
        for (int appWidgetId : appWidgetIds) {
            updateWidgetView(context, appWidgetManager, appWidgetId);
        }
        Intent svc = new Intent(context, HfhSyncService.class);
        context.startService(svc);
    }

    public static void updateAllWidgets(Context context, String json) {
        SharedPreferences prefs = context.getSharedPreferences(HfhSyncService.PREFS_NAME, Context.MODE_PRIVATE);
        prefs.edit().putString(KEY_LAST_JSON, json).apply();
        AppWidgetManager mgr = AppWidgetManager.getInstance(context);
        int[] ids = mgr.getAppWidgetIds(new ComponentName(context, HfhWidgetProvider.class));
        for (int id : ids) {
            updateWidgetView(context, mgr, id);
        }
    }

    private static void updateWidgetView(Context context, AppWidgetManager mgr, int appWidgetId) {
        SharedPreferences prefs = context.getSharedPreferences(HfhSyncService.PREFS_NAME, Context.MODE_PRIVATE);
        String raw = prefs.getString(KEY_LAST_JSON, null);

        RemoteViews views = new RemoteViews(context.getPackageName(), R.layout.widget_hfh);

        if (raw != null && !raw.isEmpty()) {
            try {
                JSONObject root = new JSONObject(raw);
                JSONObject acc = root.optJSONObject("account");
                JSONObject cio = root.optJSONObject("cio");
                JSONArray posArr = root.optJSONArray("positions");

                double bal = acc != null ? acc.optDouble("balance", 0.0) : 0.0;
                double eq = acc != null ? acc.optDouble("equity", 0.0) : 0.0;
                double pnl = acc != null ? acc.optDouble("profit", 0.0) : 0.0;
                if (pnl == 0.0 && (bal != 0.0 || eq != 0.0)) {
                    pnl = eq - bal;
                }
                String cur = acc != null ? acc.optString("currency", "USD") : "USD";
                int openCnt = posArr != null ? posArr.length() : (acc != null ? acc.optInt("positions_count", 0) : 0);

                JSONObject recap = root.optJSONObject("daily_recap");
                if (recap == null && cio != null) {
                    recap = cio.optJSONObject("daily_recap");
                }
                int opened = recap != null ? recap.optInt("opened", 0) : 0;
                int tp = recap != null ? recap.optInt("tp", 0) : 0;
                int be = recap != null ? recap.optInt("be", 0) : 0;
                int sl = recap != null ? recap.optInt("sl", 0) : 0;

                views.setTextViewText(R.id.w_bal_eq, String.format("Bal: %.2f %s | Eq: %.2f", bal, cur, eq));
                views.setTextViewText(R.id.w_pnl_open, String.format("PnL: %+.2f %s | Open: %d", pnl, cur, openCnt));
                views.setTextColor(R.id.w_pnl_open,
                        pnl >= 0 ? Color.parseColor("#38BDF8") : Color.parseColor("#EF4444"));
                views.setTextViewText(R.id.w_recap,
                        String.format("Dibuka: %d | TP: %d | BE: %d | SL: %d", opened, tp, be, sl));

                JSONObject decs = cio != null ? cio.optJSONObject("decisions") : null;
                JSONObject insts = root.optJSONObject("instruments");
                views.setTextViewText(R.id.w_sig_xau, formatCol("XAUUSD", decs, insts));
                views.setTextViewText(R.id.w_sig_btc, formatCol("BTCUSD", decs, insts));
                views.setTextViewText(R.id.w_sig_oil, formatCol("USOIL", decs, insts));
            } catch (Exception ignored) {
            }
        }

        mgr.updateAppWidget(appWidgetId, views);
    }

    private static String formatCol(String sym, JSONObject decs, JSONObject insts) {
        JSONObject d = decs != null ? decs.optJSONObject(sym) : null;
        JSONObject inst = insts != null ? insts.optJSONObject(sym) : null;
        JSONObject plan = inst != null ? inst.optJSONObject("plan") : null;

        String sig = d != null ? d.optString("signal", "") : "";
        if (sig.isEmpty() && plan != null)
            sig = plan.optString("signal", "WAIT");
        if (sig.isEmpty())
            sig = "WAIT";

        double entry = d != null ? d.optDouble("entry", 0.0) : 0.0;
        if (entry == 0.0 && plan != null)
            entry = plan.optDouble("entry", 0.0);
        if (entry == 0.0 && inst != null)
            entry = inst.optDouble("bid", 0.0);

        double sl = d != null ? d.optDouble("sl", 0.0) : 0.0;
        if (sl == 0.0 && plan != null)
            sl = plan.optDouble("sl", 0.0);

        double tp1 = d != null ? d.optDouble("tp1", 0.0) : 0.0;
        if (tp1 == 0.0 && plan != null)
            tp1 = plan.optDouble("tp1", 0.0);

        double tp2 = d != null ? d.optDouble("tp2", 0.0) : 0.0;
        if (tp2 == 0.0 && plan != null)
            tp2 = plan.optDouble("tp2", 0.0);

        double tp3 = d != null ? d.optDouble("tp3", 0.0) : 0.0;
        if (tp3 == 0.0 && plan != null)
            tp3 = plan.optDouble("tp3", 0.0);

        String risk = d != null ? d.optString("risk_status", "REJECTED") : "REJECTED";
        double lot = d != null ? d.optDouble("lot_size", 0.0) : 0.0;
        return String.format("%s (%s)\nEntry: %.2f\nSL: %.2f\nTP1: %.2f\nTP2: %.2f\nTP3: %.2f\nCRO: %s %.1fL",
                sym, sig, entry, sl, tp1, tp2, tp3, risk, lot);
    }
}
