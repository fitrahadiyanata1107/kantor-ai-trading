"""Indonesia E-Commerce & Affiliate Cuan Analyzer.

Combines:
1. Real Shopee Indonesia transaction dataset (repo/all_months_clean.csv, 22k+ orders)
2. Live online check (Google Trends ID RSS + optional Gemini Flash synthesis)
"""

from __future__ import annotations

import argparse
import csv
import email.utils
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "repo" / "all_months_clean.csv"
WIB_TZ = timezone(timedelta(hours=7))


def analyze_local_dataset(csv_path: Path = CSV_PATH) -> dict[str, Any]:
    """Analyze real Shopee Indonesia dataset (all_months_clean.csv)."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Dataset tidak ditemukan: {csv_path}")

    total_orders = 0
    completed_orders = 0
    total_qty = 0
    total_gmv = 0.0

    cat_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"orders": 0, "completed": 0, "qty": 0, "gmv": 0.0, "recent_qty": 0, "prev_qty": 0}
    )
    monthly_totals: dict[str, int] = defaultdict(int)

    with csv_path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.DictReader(fh, delimiter=";")
        rows = list(reader)

    # Determine latest month prefix (YYYY-MM) present in dataset
    months = sorted({str(r.get("Waktu Pesanan Dibuat") or "")[:7] for r in rows if len(str(r.get("Waktu Pesanan Dibuat") or "")) >= 7})
    latest_months = set(months[-3:]) if len(months) >= 3 else set(months)

    for r in rows:
        total_orders += 1
        status = str(r.get("Status Pesanan") or "").strip().lower()
        is_done = status == "selesai"
        if is_done:
            completed_orders += 1

        try:
            qty = int(float(r.get("total_qty") or 0))
        except ValueError:
            qty = 0
        try:
            pay = float(r.get("Total Pembayaran") or 0)
        except ValueError:
            pay = 0.0

        ym = str(r.get("Waktu Pesanan Dibuat") or "")[:7]
        if ym:
            monthly_totals[ym] += 1

        if is_done:
            total_qty += qty
            total_gmv += pay

        raw_cats = str(r.get("product_categories") or "").strip()
        cats = [c.strip() for c in raw_cats.split(",") if c.strip() and c.strip().lower() != "other"]
        if not cats:
            cats = ["Lainnya"]

        share_qty = qty / len(cats)
        share_pay = pay / len(cats)
        for cat in cats:
            st = cat_stats[cat]
            st["orders"] += 1
            if is_done:
                st["completed"] += 1
                st["qty"] += share_qty
                st["gmv"] += share_pay
                if ym in latest_months:
                    st["recent_qty"] += share_qty
                else:
                    st["prev_qty"] += share_qty

    ranked_by_qty = sorted(
        (
            {
                "category": k,
                "qty": round(v["qty"]),
                "orders": v["completed"],
                "gmv": round(v["gmv"]),
                "aov": round(v["gmv"] / v["completed"]) if v["completed"] > 0 else 0,
                "finish_rate_pct": round(100.0 * v["completed"] / v["orders"], 1) if v["orders"] > 0 else 0.0,
            }
            for k, v in cat_stats.items()
            if k != "Lainnya" and v["completed"] >= 20
        ),
        key=lambda x: x["qty"],
        reverse=True,
    )

    ranked_by_gmv = sorted(ranked_by_qty, key=lambda x: x["gmv"], reverse=True)

    # Rising/viral categories inside dataset (high recent share vs historical)
    rising_cats = sorted(
        (
            {
                "category": k,
                "recent_qty": round(v["recent_qty"]),
                "total_qty": round(v["qty"]),
                "recent_share_pct": round(100.0 * v["recent_qty"] / max(v["qty"], 1), 1),
                "gmv": round(v["gmv"]),
            }
            for k, v in cat_stats.items()
            if k != "Lainnya" and v["qty"] >= 50
        ),
        key=lambda x: (x["recent_share_pct"], x["recent_qty"]),
        reverse=True,
    )

    return {
        "total_orders": total_orders,
        "completed_orders": completed_orders,
        "completion_rate_pct": round(100.0 * completed_orders / max(total_orders, 1), 1),
        "total_qty": total_qty,
        "total_gmv_idr": round(total_gmv),
        "period_start": months[0] if months else "-",
        "period_end": months[-1] if months else "-",
        "top_terlaris_qty": ranked_by_qty[:8],
        "top_gmv": ranked_by_gmv[:8],
        "top_rising": rising_cats[:6],
    }


def fetch_google_trends_id(limit: int = 10) -> dict[str, Any]:
    """Fetch live Google Trends Indonesia RSS feed with exact pubDate."""
    url = "https://trends.google.com/trending/rss?geo=ID"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        items = []
        for item in root.findall("./channel/item")[:limit]:
            title = (item.findtext("title") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            traffic = ""
            for child in item:
                if child.tag.endswith("approx_traffic") and child.text:
                    traffic = child.text.strip()
            if title:
                items.append({"keyword": title, "traffic": traffic, "pub_date": pub_date})
        return {"ok": True, "source": url, "fetched_at_wib": datetime.now(WIB_TZ).strftime("%d %B %Y %H:%M WIB"), "trends": items}
    except Exception as exc:
        return {"ok": False, "source": url, "error": str(exc), "trends": []}


def fetch_google_news_ecommerce_id(limit: int = 6) -> dict[str, Any]:
    """Fetch real dated Indonesian e-commerce/affiliate/viral product news from Google News ID RSS, newest-first up to now."""
    url = (
        "https://news.google.com/rss/search?"
        "q=produk+terlaris+viral+shopee+tiktok+shop+affiliate+indonesia&hl=id&gl=ID&ceid=ID:id"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_bytes = resp.read()
        root = ET.fromstring(xml_bytes)
        now_utc = datetime.now(timezone.utc)
        articles = []
        for item in root.findall("./channel/item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date_raw = (item.findtext("pubDate") or "").strip()
            source = (item.findtext("source") or "").strip()
            if not title:
                continue
            dt_sort = datetime.min.replace(tzinfo=timezone.utc)
            pub_wib = pub_date_raw
            if pub_date_raw:
                try:
                    dt = email.utils.parsedate_to_datetime(pub_date_raw)
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=timezone.utc)
                    if dt <= now_utc:
                        dt_sort = dt
                    pub_wib = dt.astimezone(WIB_TZ).strftime("%d/%m/%Y %H:%M WIB")
                except Exception:
                    pass
            articles.append({
                "title": title,
                "source": source,
                "pub_date": pub_wib,
                "link": link,
                "_dt": dt_sort,
            })
        articles.sort(key=lambda a: a["_dt"], reverse=True)
        cleaned = [{k: v for k, v in a.items() if k != "_dt"} for a in articles[:limit]]
        return {"ok": True, "source": "Google News ID", "fetched_at_wib": datetime.now(WIB_TZ).strftime("%d/%m/%Y %H:%M:%S WIB"), "articles": cleaned}
    except Exception as exc:
        return {"ok": False, "source": "Google News ID", "error": str(exc), "articles": []}


def _load_google_api_key() -> str:
    env_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if env_key:
        return env_key
    hermes_env = Path(r"C:\Users\Administrator\AppData\Local\hermes\.env")
    if hermes_env.exists():
        for line in hermes_env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("GOOGLE_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def fetch_live_market_insights(dataset_summary: dict[str, Any], trends_data: dict[str, Any]) -> dict[str, Any]:
    """Use Gemini Flash + Google Search grounding or live synthesis for current Indonesia e-commerce insights."""
    api_key = _load_google_api_key()
    if not api_key:
        return {"ok": False, "error": "GOOGLE_API_KEY tidak tersedia"}

    top_qty_str = ", ".join(f"{x['category']} ({x['qty']} pcs)" for x in dataset_summary["top_terlaris_qty"][:5])
    trends_str = ", ".join(f"{t['keyword']} ({t['traffic']})" for t in trends_data.get("trends", [])[:6]) or "N/A"
    prompt = (
        "Berikan ringkasan singkat & faktual pasar e-commerce Indonesia terkini (Shopee, TikTok Shop, Tokopedia) "
        f"berdasarkan data riil Shopee Indonesia ({dataset_summary['total_orders']} transaksi, top kategori: {top_qty_str}) "
        f"dan tren Google Trends ID hari ini ({trends_str}).\n"
        "Jawab dalam JSON valid dengan 4 array pendek (masing-masing max 3 item string bahasa Indonesia): "
        '{"viral": [...], "terlaris": [...], "affiliate_terbaik": [...], "potensi_cuan": [...]}. '
        "Fokus pada produk spesifik yang terbukti laris & komisi affiliate tinggi (Shopee Komisi Xtra / TikTok Shop Affiliate)."
    )
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "tools": [{"google_search": {}}],
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-goog-api-key": api_key},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        # Extract JSON block
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            parsed = json.loads(text[start : end + 1])
            return {"ok": True, "insights": parsed}
        return {"ok": False, "error": "Format JSON Gemini tidak valid"}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _product_links(keyword: str) -> str:
    """Return clickable Shopee & Tokopedia search links for a product/category."""
    clean = keyword.replace("/", " ").strip()
    q = urllib.parse.quote_plus(clean)
    return f"Shopee: https://shopee.co.id/search?keyword={q} | Tokopedia: https://www.tokopedia.com/search?q={q}"


def format_whatsapp_report(
    ds: dict[str, Any],
    trends: dict[str, Any],
    news: dict[str, Any],
    live: dict[str, Any],
) -> str:
    """Format 4-pillar ProdukCuan report strictly from verified real data + dated online sources."""
    now_wib = datetime.now(WIB_TZ).strftime("%d/%m/%Y %H:%M:%S WIB")
    ins = live.get("insights") if live.get("ok") else {}

    lines = [
        "🛒 *ANALISA PRODUK CUAN E-COMMERCE INDONESIA (DATA AKTUAL)*",
        f"🕒 *Data Diambil s/d Waktu Perintah:* {now_wib}",
        f"📊 *Dataset Riil Shopee ID:* {ds['total_orders']:,} transaksi (Periode: {ds['period_start']} s/d {ds['period_end']} | Selesai: {ds['completion_rate_pct']}%)",
        f"🌐 *Sumber Online Live ({now_wib}):* Google Trends ID ({'OK' if trends['ok'] else 'Gagal'}) | Google News ID ({'OK' if news['ok'] else 'Gagal'})",
        "",
        f"1️⃣ *PRODUK VIRAL (Data Pertumbuhan Riil {ds['period_end']} & Tren Live {now_wib[:10]})*",
    ]
    if ins.get("viral"):
        for item in ins["viral"][:3]:
            lines.append(f"• {item}\n  🔗 {_product_links(item.split('—')[0][:40])}")
    for r in ds["top_rising"][:3]:
        lines.append(
            f"• *{r['category']}* — {r['recent_share_pct']}% dari {r['total_qty']:,} pcs terjual pada 3 bulan terakhir dataset ({ds['period_end']})\n  🔗 {_product_links(r['category'])}"
        )
    if trends["ok"] and trends["trends"]:
        t_list = ", ".join(f"{t['keyword']} ({t['traffic'] or '-'})" for t in trends["trends"][:5])
        t_date = trends["trends"][0].get("pub_date") or now_wib
        lines.append(f"• *Google Trends Indonesia ({t_date}):* {t_list}")
    if news["ok"] and news["articles"]:
        lines.append("• *Berita E-Commerce / Viral Terbaru (Google News ID):*")
        for art in news["articles"][:3]:
            lines.append(f"  - {art['title']} ({art['source']} | {art['pub_date']})\n    🔗 {art['link']}")

    lines.extend(["", f"2️⃣ *PRODUK TERLARIS (Data Riil Shopee ID {ds['period_start']} s/d {ds['period_end']})*"])
    for idx, item in enumerate(ds["top_terlaris_qty"][:5], 1):
        lines.append(
            f"{idx}. *{item['category']}* — {item['qty']:,} pcs | {item['orders']:,} order selesai | GMV Rp{item['gmv']:,} (Tingkat Selesai {item['finish_rate_pct']}%)\n   🔗 {_product_links(item['category'])}"
        )

    lines.extend(["", f"3️⃣ *PRODUK AFFILIATE TERBAIK (Komisi Tertinggi & Penjualan Terbanyak — Cek Live {now_wib[:10]})*"])
    if ins.get("affiliate_terbaik"):
        for item in ins["affiliate_terbaik"][:4]:
            lines.append(f"• {item}\n  🔗 {_product_links(item.split('(')[0][:40])}")
    else:
        lines.append(
            f"• Berdasarkan data riil volume tertinggi ({ds['top_terlaris_qty'][0]['category']} {ds['top_terlaris_qty'][0]['qty']:,} pcs, {ds['top_terlaris_qty'][1]['category']} {ds['top_terlaris_qty'][1]['qty']:,} pcs) + pencarian komisi tertinggi langsung di portal resmi:"
        )
        lines.append("  🔗 *Shopee Affiliate Komisi Xtra:* https://affiliate.shopee.co.id/")
        lines.append("  🔗 *Tokopedia Affiliate:* https://affiliate.tokopedia.com/")
        for item in ds["top_terlaris_qty"][:3]:
            lines.append(f"  • Cari produk terlaris *{item['category']}* ({item['qty']:,} pcs):\n    🔗 {_product_links(item['category'])}")

    lines.extend(["", f"4️⃣ *POTENSI PRODUK CUAN TERBANYAK DI INDONESIA (Berbasis GMV & AOV Riil {ds['period_start']}–{ds['period_end']})*"])
    for g in ds["top_gmv"][:3]:
        lines.append(f"• *{g['category']}* — Total GMV Rp{g['gmv']:,} | Rata-rata per order (AOV) Rp{g['aov']:,} | {g['orders']:,} order selesai\n  🔗 {_product_links(g['category'])}")
    if ins.get("potensi_cuan"):
        for item in ins["potensi_cuan"][:3]:
            lines.append(f"• {item}")

    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze Indonesia e-commerce & affiliate products.")
    parser.add_argument("--format", choices=("whatsapp", "json"), default="whatsapp")
    args = parser.parse_args()

    ds = analyze_local_dataset()
    trends = fetch_google_trends_id()
    news = fetch_google_news_ecommerce_id()
    live = fetch_live_market_insights(ds, trends)

    if args.format == "json":
        print(json.dumps({"dataset": ds, "google_trends_id": trends, "google_news_id": news, "live_insights": live}, ensure_ascii=False, indent=2))
    else:
        print(format_whatsapp_report(ds, trends, news, live))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
