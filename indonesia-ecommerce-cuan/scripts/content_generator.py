"""Affiliate UGC Script, Caption, and CS Reply Generator for Indonesia E-Commerce."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = BASE_DIR / "outputs"
WIB_TZ = timezone(timedelta(hours=7))


def generate_affiliate_pack(product: str, link: str = "") -> dict:
    """Generate 3 UGC scripts (Hook-Masalah-Solusi-CTA), caption, and CS reply."""
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    now_wib = datetime.now(WIB_TZ)
    slug = "".join(c if c.isalnum() else "_" for c in product.lower()).strip("_")[:32] or "produk"

    scripts = [
        {
            "variasi": 1,
            "angle": "Problem-Solution Cepat",
            "hook": f"Masih sering ribet gara-gara masalah ini? Coba cek {product}!",
            "masalah": "Banyak yang buang waktu & uang beli produk murah tapi cepat rusak.",
            "solusi": f"{product} ini praktis, awet, dan rating tokonya tinggi.",
            "cta": "Klik keranjang kuning / link di bio sebelum promo habis!",
        },
        {
            "variasi": 2,
            "angle": "Review Jujur / Before-After",
            "hook": f"Awalnya ragu sama {product}, tapi setelah coba hasilnya beda banget!",
            "masalah": "Sering zonk belanja online karena ekspektasi tidak sesuai realita.",
            "solusi": f"Detail bahan {product} rapi, langsung kepakai harian.",
            "cta": "Cek stok terbarunya di link produk sekarang.",
        },
        {
            "variasi": 3,
            "angle": "Urgensi Diskon & Best Seller",
            "hook": f"Pantesan {product} ini laris ribuan pcs, ternyata ini alasannya!",
            "masalah": "Susah cari barang fungsional dengan harga ramah kantong.",
            "solusi": f"Pakai {product} bikin aktivitas lebih rapi dan hemat.",
            "cta": "Checkout sekarang mumpung masih ada voucher gratis ongkir!",
        },
    ]

    caption = (
        f"Rekomendasi {product} yang lagi banyak dicari! Praktis & fungsional untuk harian.\n"
        f"{('Cek produk: ' + link) if link else 'Cek link keranjang / Shopee & Tokopedia!'}\n"
        "#racunshopee #tiktokshopindonesia #produkviral #affiliateindonesia"
    )
    cs_reply = (
        f"Halo Kak! Terima kasih sudah menghubungi kami 😊\n"
        f"Untuk *{product}* saat ini ready stock dan bisa langsung di-checkout ya Kak. "
        f"Pengiriman diproses di hari yang sama sebelum jam 16.00 WIB. Silakan diorder!"
    )

    pack = {
        "generated_at_wib": now_wib.strftime("%d/%m/%Y %H:%M:%S WIB"),
        "product": product,
        "link": link,
        "ugc_scripts": scripts,
        "caption": caption,
        "cs_reply": cs_reply,
    }
    out_file = OUTPUTS_DIR / f"ugc_{slug}_{now_wib.strftime('%Y%m%d_%H%M%S')}.json"
    out_file.write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")
    pack["output_file"] = str(out_file)
    return pack


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate affiliate UGC scripts, captions, and CS replies.")
    parser.add_argument("--product", required=True, help="Product name or brief")
    parser.add_argument("--link", default="", help="Optional product URL")
    args = parser.parse_args()
    res = generate_affiliate_pack(args.product, args.link)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
