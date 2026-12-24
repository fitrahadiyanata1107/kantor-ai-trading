Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\Administrator\.gemini\antigravity\scratch\hermes-trading-office"
WshShell.Run """C:\Users\Administrator\.gemini\antigravity\scratch\kantor-ai-xauusd\.venv\Scripts\pythonw.exe"" ""C:\Users\Administrator\.gemini\antigravity\scratch\hermes-trading-office\office_server.py""", 0, False
