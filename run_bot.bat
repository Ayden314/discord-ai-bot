@echo off
cd /d "%~dp0"

:: Start Ollama completely hidden in the background if it isn't already running
tasklist /fi "imagename eq ollama.exe" 2>nul | find /i "ollama.exe" >nul
if errorlevel 1 (
    powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath 'ollama' -ArgumentList 'serve' -WindowStyle Hidden"
    timeout /t 2 /nobreak >nul
)

:: Restart the Discord bot cleanly in the background
taskkill /f /im pythonw.exe >nul 2>&1
start "" "venv\Scripts\pythonw.exe" bot.py
exit