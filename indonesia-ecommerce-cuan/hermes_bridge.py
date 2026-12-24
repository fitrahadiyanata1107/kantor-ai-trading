"""Two-way bridge between Hermes Agent and Google Antigravity workspace."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
INPUTS_DIR = BASE_DIR / "inputs"
SCRIPTS_DIR = BASE_DIR / "scripts"
OUTPUTS_DIR = BASE_DIR / "outputs"
WIB_TZ = timezone(timedelta(hours=7))


def ensure_workspace_dirs() -> None:
    for d in (INPUTS_DIR, SCRIPTS_DIR, OUTPUTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def check_environment() -> dict[str, Any]:
    """Verify hermes CLI, agy CLI, ~/.hermes or AppData/Local/hermes, and ffmpeg."""
    hermes_cli = shutil.which("hermes") or str(Path(r"C:\Users\Administrator\AppData\Local\hermes\bin\hermes.exe"))
    agy_cli = shutil.which("agy")
    home_hermes = Path.home() / ".hermes"
    appdata_hermes = Path(r"C:\Users\Administrator\AppData\Local\hermes")
    return {
        "hermes_cli": hermes_cli if Path(hermes_cli).exists() else None,
        "agy_cli": agy_cli,
        "agy_ide_dir": str(Path(r"C:\Users\Administrator\AppData\Local\Programs\Antigravity IDE"))
        if Path(r"C:\Users\Administrator\AppData\Local\Programs\Antigravity IDE").exists()
        else None,
        "dot_hermes_exists": home_hermes.exists(),
        "hermes_config_dir": str(appdata_hermes if appdata_hermes.exists() else home_hermes),
        "workspace": str(BASE_DIR),
    }


def run_task(prompt: str, task_type: str = "auto", product: str = "", dry_run: bool = False) -> dict[str, Any]:
    """Dispatch task to `agy run` if available, or execute workspace handler directly."""
    ensure_workspace_dirs()
    env = check_environment()
    now_wib = datetime.now(WIB_TZ)

    # Save incoming brief to /inputs
    brief_file = INPUTS_DIR / f"brief_{now_wib.strftime('%Y%m%d_%H%M%S')}.json"
    brief_file.write_text(
        json.dumps({"timestamp_wib": now_wib.isoformat(), "task_type": task_type, "prompt": prompt, "product": product}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    if dry_run:
        report = {
            "ok": True,
            "mode": "dry-run",
            "timestamp_wib": now_wib.strftime("%d/%m/%Y %H:%M:%S WIB"),
            "env": env,
            "brief_saved": str(brief_file),
            "agy_command_preview": f'agy run --prompt "{prompt}" --workspace "{BASE_DIR}"',
            "status": "BRIDGE_READY",
        }
        return report

    # Try official `agy run` if CLI is installed on PATH
    if env["agy_cli"]:
        cmd = [env["agy_cli"], "run", "--prompt", prompt, "--workspace", str(BASE_DIR)]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        return {
            "ok": proc.returncode == 0,
            "mode": "agy_cli",
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "brief_saved": str(brief_file),
        }

    # Headless fallback inside workspace when `agy` CLI binary is not installed
    if task_type == "video":
        from scripts.generate_promo_video import generate_video
        res = generate_video(product or prompt)
        return {"ok": True, "mode": "workspace_fallback", "brief_saved": str(brief_file), "result": res}
    if task_type == "ugc":
        from scripts.content_generator import generate_affiliate_pack
        res = generate_affiliate_pack(product or prompt)
        return {"ok": True, "mode": "workspace_fallback", "brief_saved": str(brief_file), "result": res}

    return {
        "ok": True,
        "mode": "workspace_logged",
        "brief_saved": str(brief_file),
        "note": "agy CLI tidak ditemukan di PATH; brief tersimpan di /inputs untuk diproses.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Hermes <-> Antigravity Workspace Bridge")
    parser.add_argument("--prompt", default="Cek koneksi bridge Hermes-Antigravity", help="Instruction for Antigravity")
    parser.add_argument("--task", choices=("auto", "ugc", "video"), default="auto")
    parser.add_argument("--product", default="", help="Product/topic name")
    parser.add_argument("--dry-run", action="store_true", help="Run connection & environment dry-run")
    args = parser.parse_args()

    res = run_task(args.prompt, task_type=args.task, product=args.product, dry_run=args.dry_run)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
