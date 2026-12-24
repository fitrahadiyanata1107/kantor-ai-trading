Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\Administrator\.gemini\antigravity\scratch\hermes-trading-office"
WshShell.Run """C:\Program Files (x86)\cloudflared\cloudflared.exe"" tunnel --url http://127.0.0.1:8088 --logfile ""C:\Users\Administrator\.gemini\antigravity\scratch\hermes-trading-office\tunnel.log""", 0, False
