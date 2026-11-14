@echo off
cd /d "%~dp0"
echo Close any other AI window (start_ai.bat) before continuing.
pause
echo Re-downloading the SpeciesNet model files...
venv\Scripts\python -c "from speciesnet import DEFAULT_MODEL; from speciesnet.utils import ModelInfo; ModelInfo(DEFAULT_MODEL, force_model_download=True); print(\"Model files downloaded again OK\")"
echo.
echo Now double-click start_ai.bat
pause
