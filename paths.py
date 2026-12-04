"""Единая база путей: обычный запуск из .py и портативный exe.

В frozen-режиме (PyInstaller) __file__ указывает во временную папку _MEI…,
поэтому все внешние файлы — model/, error.log, voice.log, sufler.pid,
test_text.txt — должны лежать РЯДОМ с exe. Берём папку sys.executable.
"""
from __future__ import annotations

import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


HERE = app_dir()
