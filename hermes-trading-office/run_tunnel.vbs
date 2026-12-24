Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")
WshShell.CurrentDirectory = "C:\Users\Administrator\.gemini\antigravity\scratch\hermes-trading-office"
cfExe = """C:\Program Files (x86)\cloudflared\cloudflared.exe"""
configPath = WshShell.ExpandEnvironmentStrings("%USERPROFILE%\.cloudflared\config.yml")
logFile = """C:\Users\Administrator\.gemini\antigravity\scratch\hermes-trading-office\tunnel.log"""

If FSO.FileExists(configPath) Then
    WshShell.Run cfExe & " tunnel --config """ & configPath & """ run kantor-ai-office --logfile " & logFile, 0, False
Else
    WshShell.Run cfExe & " tunnel --url http://127.0.0.1:8088 --logfile " & logFile, 0, False
End If
