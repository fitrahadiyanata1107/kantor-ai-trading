"""Calculate 1-day Exness rebate based on Likerebateforex rates for Cent/Standard accounts."""

from __future__ import annotations

import MetaTrader5 as mt5
from datetime import datetime, timedelta, timezone

WIB_TZ = timezone(timedelta(hours=7))

def calculate_daily_rebate() -> str:
    if not mt5.initialize():
        return "⚠️ *ESTIMASI REBATE EXNESS*\nGagal terhubung ke MT5."

    try:
        now_wib = datetime.now(WIB_TZ)
        start_wib = now_wib.replace(hour=0, minute=0, second=0, microsecond=0)
        start_utc = start_wib.astimezone(timezone.utc)
        end_utc = datetime.now(timezone.utc) + timedelta(minutes=1)

        deals = mt5.history_deals_get(start_utc, end_utc) or []
        in_deals = [d for d in deals if d.entry == mt5.DEAL_ENTRY_IN and d.type in (0, 1)]

        sym_lots = {}
        for d in in_deals:
            sym = str(getattr(d, 'symbol', ''))
            lot = float(d.volume)
            sym_lots[sym] = sym_lots.get(sym, 0.0) + lot

        rates = {
            'XAU': 11.20,
            'OIL': 8.00,
            'BTC': 5.60,
            'DEFAULT': 3.20
        }

        total_rebate = 0.0
        lines = [
            "💰 *ESTIMASI REBATE EXNESS HARIAN (LIKEREBATE)*",
            f"🕒 *Periode:* {start_wib.strftime('%d/%m/%Y %H:%M')} WIB s/d {now_wib.strftime('%d/%m/%Y %H:%M:%S')} WIB",
            ""
        ]

        if not sym_lots:
            lines.append("Belum ada transaksi tertutup / masuk hari ini.")
        else:
            for sym, lot_cent in sym_lots.items():
                std_lot = lot_cent / 100.0
                rate = rates['DEFAULT']
                if 'XAU' in sym.upper(): rate = rates['XAU']
                elif 'OIL' in sym.upper(): rate = rates['OIL']
                elif 'BTC' in sym.upper(): rate = rates['BTC']
                
                rebate = std_lot * rate
                total_rebate += rebate
                lines.append(f"• *{sym}:* {lot_cent:.2f} cent lot ({std_lot:.2f} std) @ ${rate} -> *${rebate:.2f}*")

            lines.append("")
            lines.append(f"💵 *TOTAL ESTIMASI REBATE HARI INI:* *${total_rebate:.2f} USD*")

        return "\n".join(lines)
    finally:
        mt5.shutdown()

if __name__ == "__main__":
    print(calculate_daily_rebate())
