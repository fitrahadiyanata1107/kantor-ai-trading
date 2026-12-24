"""Windowless Cloudflare Tunnel runner for pythonw.exe (no cmd window, auto-restarts)."""

from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)
CF_EXE = r"C:\Program Files (x86)\cloudflared\cloudflared.exe"
LOG_PATH = LOGS / "tunnel.log"
CREATE_NO_WINDOW = 0x08000000

if __name__ == "__main__":
    while True:
        try:
            LOG_PATH.unlink(missing_ok=True)
        except OSError:
            pass
        proc = subprocess.Popen(
            [CF_EXE, "tunnel", "--url", "http://127.0.0.1:8000", "--logfile", str(LOG_PATH)],
            cwd=str(ROOT),
            creationflags=CREATE_NO_WINDOW,
        )
        proc.wait()
        time.sleep(3)
