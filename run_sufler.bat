@echo off
chcp 65001 >nul
title Sufler - start
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
echo [1/4] Python check...
python --version
if errorlevel 1 (
  echo [ERROR] Python not found. Install from python.org with Add to PATH.
  pause
  exit /b 1
)
echo [2/4] Dependencies (install only if missing)...
python -c "import sherpa_onnx, sounddevice, numpy" 2>nul
if errorlevel 1 (
  echo Installing, first time takes 2-4 min...
  python -m pip install -r requirements.txt
) else (
  echo Already installed, skipping pip.
)
echo [3/4] Russian voice model (downloads once, ~30 MB)...
python download_model.py
echo [4/4] Code check...
python -m py_compile main.py config.py paths.py word_matcher.py voice_engine.py stealth.py download_model.py
if errorlevel 1 (
  echo [ERROR] Typo in code, see above.
  pause
  exit /b 1
)
echo Opening Sufler window, this terminal closes...
start "Sufler" pythonw main.py
exit
