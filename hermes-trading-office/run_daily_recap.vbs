Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
py = "C:\Users\Administrator\.gemini\antigravity\scratch\kantor-ai-xauusd\.venv\Scripts\python.exe"
script = "C:\Users\Administrator\.gemini\antigravity\scratch\hermes-trading-office\daily_whatsapp_recap.py"
shell.Run """" & py & """ """ & script & """", 0, True
