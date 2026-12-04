"""Настройки и сценарий суфлёра: сохраняются между запусками.

Идея и дисциплина валидации взяты из Mirada (MIT, src/mirada/config.py):
DEFAULTS + RANGES -> sanitize() -> load/save. Адаптировано под Windows:
конфиг в %APPDATA%\\sufler, атомарная запись через .tmp + replace,
сценарий в отдельном файле script.md.

Модуль не зависит от tkinter: его можно тестировать без GUI.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

APP = "sufler"


def config_dir() -> Path:
    # В портативной сборке (exe) настройки и сценарий едут с программой:
    # папка data/ рядом с exe. Иначе — %APPDATA%\sufler.
    import sys
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / APP


# Переопределяется в тестах через monkeypatch.
CONFIG_DIR = config_dir()
CONFIG_FILE = CONFIG_DIR / "config.json"
SCRIPT_FILE = CONFIG_DIR / "script.md"

DEFAULTS: dict = {
    "speed": 125,             # слов/мин, 30..220
    "font_size": 24,          # 16..60
    "btn_size": 8,            # 5..16
    "win_alpha": 100,         # 40..100
    "theme": "Кино",          # Кино | День | Хромакей | Тёплая
    "autohide": True,
    "autohide_delay": 4,      # секунды
    "geometry": "",           # строка geometry Tk; пусто = центр по умолчанию
    "camera_width_pct": 33,   # ширина полосы под камеру, % экрана
    "camera_x_pct": 50,       # положение камеры, 0..100
}

RANGES: dict[str, tuple[int, int]] = {
    "speed": (30, 220),
    "font_size": (16, 60),
    "btn_size": (5, 16),
    "win_alpha": (40, 100),
    "autohide_delay": (1, 30),
    "camera_width_pct": (15, 100),
    "camera_x_pct": (0, 100),
}

THEMES = ("Кино", "День", "Хромакей", "Тёплая")

SAMPLE = """# Вступление
Привет! Это текст суфлёра.
Строки, начинающиеся с решётки, становятся разделами.

# Основная часть
Прыгай по разделам клавишами PgUp и PgDn или цифрами 1–9.
Настройки и этот текст теперь сохраняются между запусками.

# Финал
Вот и всё. Удачной записи!
"""


def sanitize(raw: object) -> dict:
    """Смешивает сохранённые значения с дефолтами, отбрасывая мусор.

    Битый/чужой config.json не должен ронять запуск программы.
    """
    conf = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return conf
    for key, default in DEFAULTS.items():
        if key not in raw:
            continue
        val = raw[key]
        if isinstance(default, bool):
            if isinstance(val, bool):
                conf[key] = val
        elif isinstance(default, int):
            if isinstance(val, (int, float)) and not isinstance(val, bool):
                lo, hi = RANGES.get(key, (-(10 ** 9), 10 ** 9))
                conf[key] = max(lo, min(hi, int(val)))
        elif isinstance(default, str):
            if isinstance(val, str):
                conf[key] = val[:200]
    if conf["theme"] not in THEMES:
        conf["theme"] = DEFAULTS["theme"]
    return conf


def load_conf() -> dict:
    try:
        raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeError):
        raw = {}
    return sanitize(raw)


def save_conf(conf: dict) -> None:
    """Атомарная запись: сначала .tmp, потом replace — без обрывов на середине."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(sanitize(conf), indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(CONFIG_FILE)


def load_script() -> str:
    try:
        return SCRIPT_FILE.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return ""


def save_script(text: str) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SCRIPT_FILE.with_suffix(".md.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(SCRIPT_FILE)


def parse_sections(text: str) -> list[tuple[str, int]]:
    """[(заголовок, номер_строки)] для строк, начинающихся с #."""
    out: list[tuple[str, int]] = []
    for i, line in enumerate(text.splitlines()):
        s = line.strip()
        if s.startswith("#"):
            out.append((s.lstrip("#").strip() or f"Раздел {len(out) + 1}", i))
    return out


def section_word_indices(text: str) -> list[tuple[str, int]]:
    """[(заголовок, индекс_слова)] — для нашего пословного матчера.

    Считаем слова так же, как WordMatcher.load_script(): line.split().
    Метки <!-- pause Ns --> вырезаются, чтобы индексы совпадали с текстом,
    который реально попадает в окно.
    """
    import re
    pause_re = re.compile(r"<!--\s*pause\s+(\d+)\s*s\s*-->", re.IGNORECASE)
    out: list[tuple[str, int]] = []
    words = 0
    for line in text.splitlines():
        clean = pause_re.sub("", line)
        if clean.strip().startswith("#"):
            out.append((clean.strip().lstrip("#").strip() or f"Раздел {len(out) + 1}", words))
        words += len(clean.split())
    return out


def reading_minutes(text: str, wpm: int = 125) -> float:
    return len(text.split()) / float(max(1, wpm))
