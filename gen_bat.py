# Генератор run_sufler.bat: cmd.exe понимает только CRLF + однобайтовую
# кодировку, поэтому батник пишем ASCII-only в cp866. Русский текст —
# в README_SIMPLE.txt, здесь только английские статусы.
from pathlib import Path

lines = [
    "@echo off",
    "chcp 65001 >nul",
    "title Sufler - start",
    "set PYTHONIOENCODING=utf-8",
    "cd /d \"%~dp0\"",
    "echo [1/4] Python check...",
    "python --version",
    "if errorlevel 1 (",
    "  echo [ERROR] Python not found. Install from python.org with Add to PATH.",
    "  pause",
    "  exit /b 1",
    ")",
    "echo [2/4] Dependencies (install only if missing)...",
    "python -c \"import sherpa_onnx, sounddevice, numpy\" 2>nul",
    "if errorlevel 1 (",
    "  echo Installing, first time takes 2-4 min...",
    "  python -m pip install -r requirements.txt",
    ") else (",
    "  echo Already installed, skipping pip.",
    ")",
    "echo [3/4] Russian voice model (downloads once, ~30 MB)...",
    "python download_model.py",
    "echo [4/4] Code check...",
    "python -m py_compile main.py config.py paths.py word_matcher.py voice_engine.py stealth.py download_model.py",
    "if errorlevel 1 (",
    "  echo [ERROR] Typo in code, see above.",
    "  pause",
    "  exit /b 1",
    ")",
    "echo Opening Sufler window, this terminal closes...",
    "start \"Sufler\" pythonw main.py",
    "exit",
]
out = Path(__file__).parent / "run_sufler.bat"
with open(out, "w", encoding="cp866", newline="") as f:
    f.write("\r\n".join(lines) + "\r\n")
print(f"OK: {out} (ASCII, CRLF)")

# Экстренная остановка: убивает РОВНО наш суфлёр по PID-файлу
# (main.py пишет sufler.pid на старте и трёт на выходе).
# Пути абсолютные через %~dp0 — работает из любой текущей папки.
# БЕЗ скобок в тексте: скобка в echo ломает разбор if-блоков.
# Безопасно: чужое не трогает, бояться нечего.
kill_lines = [
    "@echo off",
    "title Sufler - emergency stop",
    "if exist \"%~dp0sufler.pid\" goto DOKILL",
    "echo Sufler is not running, no sufler.pid here.",
    "echo Folder is %~dp0",
    "pause",
    "exit /b 0",
    ":DOKILL",
    "for /f \"usebackq\" %%p in (\"%~dp0sufler.pid\") do taskkill /PID %%p /F",
    "del \"%~dp0sufler.pid\"",
    "echo Done. Sufler closed.",
    "pause",
]
kout = Path(__file__).parent / "kill_sufler.bat"
with open(kout, "w", encoding="cp866", newline="") as f:
    f.write("\r\n".join(kill_lines) + "\r\n")
print(f"OK: {kout} (ASCII, CRLF)")
