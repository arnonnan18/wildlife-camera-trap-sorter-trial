@echo off
cd /d "%~dp0"
echo === Camera Trap AI setup (one time, needs internet, ~2-3 GB) ===
set PY=
for %%v in (3.12 3.11 3.13 3.10) do (if not defined PY (py -%%v -c "import sys" >nul 2>&1 && set "PY=py -%%v"))
if not defined PY (python -c "import sys" >nul 2>&1 && set "PY=python")
if not defined PY (
  echo Python not found. Install Python 3.12 from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH", then run this file again.
  pause & exit /b 1
)
echo Using: %PY%
if not exist venv\Scripts\python.exe %PY% -m venv venv
if not exist venv\Scripts\python.exe (echo Could not create venv & pause & exit /b 1)
venv\Scripts\python -m pip install --upgrade pip
venv\Scripts\python -m pip install speciesnet onnx onnxruntime
if errorlevel 1 (echo pip install failed - see messages above & pause & exit /b 1)
echo.
echo === Step 1 model: converting MegaDetector to ONNX (a few minutes) ===
venv\Scripts\python ct_ai_server.py --export-md
echo.
echo === Done. Now double-click start_ai.bat ===
pause
