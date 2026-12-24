"""Daily 06:00 WIB & 18:00 WIB AI-only trading recap sender via Hermes WhatsApp bridge."""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import MetaTrader5 as mt5

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from risk_manager import _normalize_tracked_symbol

HERMES_EXE = Path(r"C:\Users\Administrator\AppData\Local\hermes\bin\hermes.exe")
DEFAULT_RECIPIENTS = [
    "6281511076678@s.whatsapp.net",
    "628122122155@s.whatsapp.net",
    "6281221221125@s.whatsapp.net",
]
WIB_TZ = timezone(timedelta(hours=7))


def build_daily_recap_message() -> str:
    """Build daily live MT5 recap message for WhatsApp (ALL MT5 transactions today WIB)."""
    if not mt5.initialize():
        err = mt5.last_error()
        return f"⚠️ *REKAP HARIAN MT5 (HFH)*\nGagal terhubung ke MT5: `{err}`"

    try:
        acc = mt5.account_info()
        if acc is None:
            return "⚠️ *REKAP HARIAN MT5 (HFH)*\nAkun MT5 tidak tersedia."

        balance = float(acc.balance)
        equity = float(acc.equity)
        floating = float(acc.profit)
        currency = str(acc.currency or "USD")

        now_wib = datetime.now(WIB_TZ)
        start_wib = now_wib.replace(hour=0, minute=0, second=0, microsecond=0)
        start_utc = start_wib.astimezone(timezone.utc)
        end_utc = datetime.now(timezone.utc) + timedelta(minutes=1)

        deals = mt5.history_deals_get(start_utc, end_utc) or []
        in_deals = [d for d in deals if d.entry == mt5.DEAL_ENTRY_IN and d.type in (0, 1)]
        out_deals = [d for d in deals if d.entry in (1, 2) and d.type in (0, 1)]
        withdrawal_today = round(
            sum(abs(float(d.profit)) for d in deals if d.type == mt5.DEAL_TYPE_BALANCE and float(d.profit) < 0),
            2,
        )

        realized = round(sum(float(d.profit) + float(d.swap) + float(d.commission) for d in out_deals), 2)
        net_pnl = round(realized + floating, 2)

        win_cnt = sum(1 for d in out_deals if (float(d.profit) + float(d.swap) + float(d.commission)) > 0)
        loss_cnt = sum(1 for d in out_deals if (float(d.profit) + float(d.swap) + float(d.commission)) < 0)
        hit_sl = 0
        hit_tp = 0
        hit_be = 0
        # Load tickets that had SL_PLUS from trading_journal.csv
        sl_plus_tickets = set()
        journal_path = BASE_DIR / "trading_journal.csv"
        if journal_path.exists():
            try:
                import csv
                with journal_path.open("r", encoding="utf-8", errors="ignore") as jf:
                    reader = csv.DictReader(jf)
                    for row in reader:
                        if row.get("status") == "SL_PLUS":
                            t_str = row.get("ticket", "").strip()
                            if t_str:
                                sl_plus_tickets.add(int(t_str))
            except Exception:
                pass

        for d in out_deals:
            is_tp = (d.reason == mt5.DEAL_REASON_TP or "[tp" in str(d.comment or "").lower())
            is_sl = (d.reason == mt5.DEAL_REASON_SL or "[sl" in str(d.comment or "").lower())
            pnl = float(d.profit) + float(d.swap) + float(d.commission)
            ticket_id = int(getattr(d, "position_id", 0) or getattr(d, "order", 0) or 0)
            
            # SL+ logic: If ticket was ever SL_PLUS, hitting SL is Hit BE.
            is_sl_plus = (ticket_id in sl_plus_tickets) or (is_sl and -5.0 <= pnl <= 5.0)

            if is_tp:
                hit_tp += 1
            elif is_sl:
                if is_sl_plus or pnl >= -0.01:
                    hit_be += 1
                else:
                    hit_sl += 1
            elif pnl < 0:
                hit_sl += 1
            elif pnl >= 0:
                hit_be += 1

        by_sym: dict[str, int] = {"XAUUSD": 0, "BTCUSD": 0, "USOIL": 0, "Lainnya": 0}
        for d in in_deals:
            norm = _normalize_tracked_symbol(str(getattr(d, "symbol", "") or ""))
            if norm:
                by_sym[norm] += 1
            else:
                by_sym["Lainnya"] += 1

        positions = mt5.positions_get() or []
        sign = "+" if net_pnl >= 0 else ""
        float_sign = "+" if floating >= 0 else ""
        real_sign = "+" if realized >= 0 else ""

        lines = [
            "📊 *REKAP HARIAN LIVE MT5 (HFH)*",
            f"🕒 *Periode:* {start_wib.strftime('%d/%m/%Y %H:%M')} WIB s/d {now_wib.strftime('%d/%m/%Y %H:%M:%S')} WIB",
            f"🏦 *Akun MT5:* `{acc.login}` ({acc.server})",
            "",
            f"1. *Balance:* {balance:,.2f} {currency}",
            f"   • *Equity:* {equity:,.2f} {currency}",
            f"   • *Withdrawal (Hari Ini):* {withdrawal_today:,.2f} {currency}",
            f"2. *PnL Hari Ini:* {sign}{net_pnl:,.2f} {currency}",
            f"   • Realized (Closed): {real_sign}{realized:,.2f} {currency}",
            f"   • Floating ({len(positions)} pos aktif): {float_sign}{floating:,.2f} {currency}",
            f"3. *Order Histori (Hari Ini):* *{len(in_deals)} order masuk* | *{len(out_deals)} order tutup*",
            f"   • XAUUSD: {by_sym['XAUUSD']} | BTCUSD: {by_sym['BTCUSD']} | USOIL: {by_sym['USOIL']}" + (f" | Lainnya: {by_sym['Lainnya']}" if by_sym["Lainnya"] else ""),
            f"   • Win: {win_cnt} | Loss: {loss_cnt} | TP: {hit_tp} | BE: {hit_be} | SL: {hit_sl}",
        ]
        return "\n".join(lines)
    finally:
        mt5.shutdown()


def send_whatsapp_message(chat_id: str, message: str) -> str:
    """Send message through the official Hermes CLI (`hermes send`)."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8", delete=False) as tf:
        tf.write(message)
        tmp_path = tf.name
    try:
        target = chat_id if chat_id.startswith("whatsapp:") else f"whatsapp:{chat_id}"
        proc = subprocess.run(
            [str(HERMES_EXE), "send", "--to", target, "--file", tmp_path, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or f"exit={proc.returncode}")
        return proc.stdout.strip()
    finally:
        Path(tmp_path).unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Send daily AI-only MT5 recap via WhatsApp.")
    parser.add_argument("--dry-run", action="store_true", help="Print recap without sending.")
    parser.add_argument("--to", nargs="*", default=DEFAULT_RECIPIENTS, help="Target WhatsApp JIDs.")
    args = parser.parse_args()

    msg = build_daily_recap_message()
    print(msg)
    if args.dry_run:
        return 0

    all_ok = True
    for chat_id in args.to:
        try:
            res = send_whatsapp_message(chat_id, msg)
            print(f"SENT -> {chat_id}: {res}")
        except Exception as exc:
            all_ok = False
            print(f"FAILED -> {chat_id}: {exc}", file=sys.stderr)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
