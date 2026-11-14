@echo off
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (echo Run install_ai.bat first & pause & exit /b 1)
start "" cmd /c "timeout /t 4 >nul & start http://127.0.0.1:8765"
echo Keep this window open while using the AI. Close it to stop.
venv\Scripts\python ct_ai_server.py
pause
