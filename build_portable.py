"""Сборка портативной версии суфлёра (PyInstaller, onedir).

Запуск из папки проекта:
    pip install pyinstaller
    python build_portable.py

Результат: dist/Sufler/Sufler.exe + _internal\\ + model\\ + data\\.
Всю папку dist/Sufler можно целиком носить на флешке: Python, tkinter,
sherpa-onnx и PortAudio уже внутри. onedir выбран вместо onefile:
стартует мгновенно и реже вызывает подозрения у антивирусов.

Важно: модель НЕ зашивается в exe, а лежит рядом в model/.
Все пути считает paths.py через sys.executable.
"""
from __future__ import annotations

import shutil
import subprocess
import sys

from paths import HERE


def main() -> int:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller не установлен. Сначала: pip install pyinstaller")
        return 1

    dist = HERE / "dist"
    out = dist / "Sufler"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onedir", "--windowed", "--name", "Sufler",
        "--collect-all", "sherpa_onnx",
        "--collect-all", "sounddevice",
        "--hidden-import", "numpy",
        "--distpath", str(dist),
        "--workpath", str(HERE / "build"),
        "--specpath", str(HERE),
        str(HERE / "main.py"),
    ]
    print("Сборка:", " ".join(cmd), flush=True)
    rc = subprocess.run(cmd, cwd=str(HERE)).returncode
    if rc:
        return rc

    out.mkdir(parents=True, exist_ok=True)
    model = HERE / "model"
    if model.exists():
        shutil.copytree(model, out / "model", dirs_exist_ok=True)
    for name in ("test_text.txt", "test_voice.wav", "README_SIMPLE.txt", "PORTABLE.md"):
        p = HERE / name
        if p.exists():
            shutil.copy2(p, out / name)
    (out / "data").mkdir(exist_ok=True)

    exe = out / "Sufler.exe"
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print("Готово:", exe)
    print("Размер всей папки:", size // 1024 // 1024, "МБ")
    print("Папка для флешки:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
