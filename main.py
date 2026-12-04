"""
Суфлёр v2 — десктоп без браузера и подписок.
Запуск: run_sufler.bat
Панель — только главное. Всё остальное — под шестерёнкой.
Горячие клавиши: Пробел — старт/пауза, Esc — в начало,
V (М) — голос, G (П) — скрыть из записи, F (А) — весь экран,
стрелки вверх/вниз — шрифт, влево/вправо — шаг по слову, Ctrl+O — файл.
"""
import queue
import re
import sys
import time
import tkinter as tk
import traceback
from tkinter import filedialog
from pathlib import Path

import config as cfg
from paths import HERE

ERROR_LOG = HERE / "error.log"
_ERROR_LOG_MAX = 200_000     # больше этого — ротируем
_ERROR_LOG_KEEP = 100_000    # сколько байт хвоста оставляем


def log_error(where: str, exc=None):
    """Единая точка диагностики: время, место, трассировка -> error.log.

    exc принимает исключение, кортеж (type, value, tb) из sys.excepthook
    или произвольный объект. Никогда не бросает наружу: логирование не
    должно ломать программу, которую оно диагностирует.
    """
    try:
        import datetime
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if isinstance(exc, tuple) and len(exc) == 3:
            body = "".join(traceback.format_exception(*exc))
        elif isinstance(exc, BaseException):
            body = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        else:
            body = f"{type(exc).__name__}: {exc}\n" if exc is not None else "(нет деталей)\n"
        with open(ERROR_LOG, "a", encoding="utf-8") as f:
            f.write(f"\n[{stamp}] {where}\n{body}")
    except Exception:
        pass


def _install_crash_log():
    # Терминал при запуске сам закрывается (pythonw без консоли), поэтому
    # все ошибки пишем в error.log. Историю НЕ удаляем: ротируем по размеру,
    # иначе после каждого успешного старта причины прошлых сбоев терялись.
    def _rotate():
        try:
            if ERROR_LOG.exists() and ERROR_LOG.stat().st_size > _ERROR_LOG_MAX:
                tail = ERROR_LOG.read_bytes()[-_ERROR_LOG_KEEP:]
                marker = "\n--- [ротация: начало обрезано] ---\n".encode("utf-8")
                ERROR_LOG.write_bytes(marker + tail)
        except Exception:
            pass

    def _hook(t, v, tb):
        log_error("необработанное исключение", (t, v, tb))
        try:
            sys.__excepthook__(t, v, tb)
        except Exception:
            pass

    _rotate()
    sys.excepthook = _hook


_install_crash_log()

from word_matcher import WordMatcher
from voice_engine import VoiceEngine, list_microphones, missing_reason
import stealth

if (HERE / "test_text.txt").exists():
    DEFAULT_TEXT = (HERE / "test_text.txt").read_text(encoding="utf-8")
else:
    DEFAULT_TEXT = "Вставь свой текст..."

PAUSE_RE = re.compile(r"<!--\s*pause\s+(\d+)\s*s\s*-->", re.IGNORECASE)

# Темы текстового поля: фон, текст, прочитанное, текущая строка
THEMES = {
    "Кино":      {"bg": "black",   "fg": "white",  "read": "#777777", "cur_bg": "#333300", "cur_fg": "yellow"},
    "День":      {"bg": "white",   "fg": "black",  "read": "#6b6b6b", "cur_bg": "#fff3b0", "cur_fg": "black"},
    "Хромакей":  {"bg": "#00b140", "fg": "black",  "read": "#005a22", "cur_bg": "#008f36", "cur_fg": "white"},
    "Тёплая":    {"bg": "#1d150c", "fg": "#f5e6c8", "read": "#7a6f5a", "cur_bg": "#3a2d17", "cur_fg": "#ffd97a"},
}

BAR_BG = "#09090b"
BAR_FG = "#e8e8ea"
BAR_DIM = "#a1a1aa"
ACCENT = "#34b27b"
ACCENT_DARK = "#1e7a4c"
BTN_BG = "#161618"
SURFACE_HI = "#232327"   # hover кнопок и полозья слайдеров
SET_BG = "#252525"       # панель настроек
TITLE_BG = "#111114"     # своя шапка окна
BORDER = "#2a2a2e"       # тонкие рамки кнопок
CLOSE_HOVER = "#c42b1c"
VOICE_ON = "#6a1b9a"
STATUS_FG = "#cccccc"
HEARD_FG = "#7ddf92"


class ToolTip:
    """Всплывающая подсказка при наведении (своя, тёмная, в стиле панелей)."""

    def __init__(self, widget, text: str):
        self.widget = widget
        self.text = text
        self.win = None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)
        widget.bind("<ButtonPress>", self.hide)

    def show(self, _e=None):
        if self.win or not self.text:
            return
        try:
            x = self.widget.winfo_rootx() + 8
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        except Exception:
            return
        self.win = tk.Toplevel(self.widget)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        tk.Label(self.win, text=self.text, bg=BTN_BG, fg=BAR_FG,
                 font=("Segoe UI", 9), padx=9, pady=5).pack()
        self.win.geometry(f"+{x}+{y}")

    def hide(self, _e=None):
        if self.win:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None


class SuflerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.conf = cfg.load_conf()
        root.title("Суфлёр")
        # Безрамочное окно: белой полосы Windows нет, шапка своя тёмная.
        root.overrideredirect(True)
        W, H = 1000, 640
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        root.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 3}")
        if self.conf["geometry"]:
            try:
                root.geometry(self.conf["geometry"])
            except Exception as e:
                log_error("__init__: восстановление геометрии", e)
        root.configure(bg="black")
        root.attributes("-topmost", True)
        self.topmost = True

        saved_script = cfg.load_script()
        initial_text = saved_script if saved_script.strip() else DEFAULT_TEXT
        self.matcher = WordMatcher(PAUSE_RE.sub("", initial_text))
        self.script_text = initial_text
        self.pauses = self._find_pauses(initial_text)
        self.sections = cfg.section_word_indices(initial_text)

        self.playing = False
        self.voice_on = False
        self.fullscreen = False
        self.stealth_on = False
        self.click_through = False
        self.speed = tk.IntVar(value=self.conf["speed"])         # темп, слов/мин: 30..220
        self.font_size = tk.IntVar(value=self.conf["font_size"])  # размер текста: 16..60
        self.btn_size = tk.IntVar(value=self.conf["btn_size"])    # размер кнопок пульта: 5..16
        self.win_alpha = tk.IntVar(value=self.conf["win_alpha"])  # 40..100
        self.autohide = tk.BooleanVar(value=self.conf["autohide"])
        self.autohide_delay = tk.IntVar(value=self.conf["autohide_delay"])
        self.theme_name = tk.StringVar(value=self.conf["theme"])
        # Честный таймер: считаем реальное время между тиками, а не 50 мс.
        self._last_tick = time.monotonic()
        self._last_match = time.monotonic()
        self._save_after_id = None
        # Сохраняем настройки с debounce 800 мс: ползунок не дёргает диск.
        for _v in (self.speed, self.font_size, self.btn_size, self.win_alpha,
                   self.autohide, self.autohide_delay, self.theme_name):
            try:
                _v.trace_add("write", lambda *a: self._schedule_save())
            except Exception as e:
                log_error("__init__: подписка на сохранение", e)
        self._px_acc = 0.0
        self._words_float = 0.0   # дробный счётчик слов для честного темпа
        self._cur_pos = None      # текстовая позиция текущего слова (для bbox)
        self._painted_until = 0   # для инкремента подсветки (инициализируем ДО _build_ui)
        self._word_pos = []       # кеш позиций слов, заполняется в _render_all
        self._nomatch = 0         # серия пустых фраз подряд (триггер перезахвата)
        self.start_time = None
        self._hide_after_id = None
        self._pause_after_id = None   # id отложенного автозапуска после <!-- pause Ns -->
        self._toolbar_visible = True
        self._mouse_hot = False  # гистерезис: край уже отработал, ждём ухода мыши
        self._bar_mode = False  # True — узкая полоса: шапку не прячем

        self.engine = VoiceEngine(on_text=self._on_speech, on_status=self._on_voice_status)

        self._build_ui()
        self._apply_theme()
        self._render_all()
        # Синхронизируем вид с дефолтами (шрифт 24, кнопки 8).
        self.apply_font()
        self.apply_btn_size()
        self._paint_stealth_dot()
        # Стартовая ширина окна — по ширине ряда кнопок (просьба Андрея).
        self.root.after(400, self._layout_mixer)
        # Невидимка включается сама чуть позже, когда окно показано и hwnd живой.
        self.root.after(900, self._enable_stealth_startup)
        self._update_status("Открой текст и жми ▶ (или Пробел)")
        self.root.after(50, self._tick)

    # ================= интерфейс =================
    def _btn(self, parent, text, cmd, bg=None, tip=None, font_size=12):
        # Компактные кнопки-символы; смысл раскрывает всплывашка при наведении.
        # НЕ пакуем здесь: раскладкой ведает _do_reflow (1-2 ряда через place).
        b = tk.Button(parent, text=text, command=cmd, bg=BTN_BG if bg is None else bg,
                      fg=BAR_FG, activebackground=SURFACE_HI, activeforeground=BAR_FG,
                      relief=tk.FLAT, padx=7, pady=5, width=3, takefocus=0,
                      font=("Segoe UI", font_size), cursor="hand2",
                      highlightthickness=1, highlightbackground=BORDER)
        if tip:
            ToolTip(b, tip)
        return b

    def _paint_toggle(self, btn, on: bool):
        # Тумблер микшера: вкл — зелёная заливка, выкл — тихая тёмная.
        try:
            btn.configure(bg=ACCENT_DARK if on else BTN_BG,
                          fg="white" if on else BAR_DIM)
        except Exception:
            pass

    def _slider_group(self, parent, label, var, frm, to, cmd=None, length=110, tip=None, step=None):
        # Группа микшера: строка 1 — слово + ФИКСИРОВАННОЕ окошко значения,
        # строка 2 — ползунок (с кнопками −/+ по бокам, если задан шаг).
        # Цифра стоит на месте, а не ездит за бегунком.
        g = tk.Frame(parent, bg=BAR_BG)
        top = tk.Frame(g, bg=BAR_BG)
        top.pack(side=tk.TOP, fill=tk.X)
        tk.Label(top, text=label, bg=BAR_BG, fg=BAR_DIM,
                 font=("Segoe UI", 9)).pack(side=tk.LEFT)
        val = tk.Label(top, text=str(var.get()), bg=BTN_BG, fg=ACCENT,
                       font=("Consolas", 9), width=4, anchor="e",
                       padx=4, pady=0)
        val.pack(side=tk.RIGHT)

        def _on_change(v, _var=var, _lbl=val, _cmd=cmd):
            try:
                _lbl.configure(text=str(int(float(v))))
            except Exception:
                pass
            if _cmd:
                try:
                    _cmd(v)
                except Exception:
                    pass

        # Подписка на переменную: цифра обновляется и при программной
        # смене (сброс вида, стрелки), а не только при таскании.
        try:
            var.trace_add("write", lambda *a, _v=var, _l=val: _l.configure(text=str(_v.get())))
        except Exception:
            pass

        def _mk_scale(master):
            return tk.Scale(master, from_=frm, to=to, orient=tk.HORIZONTAL, variable=var,
                            length=length, showvalue=False, bg=BAR_BG, fg=BAR_FG,
                            troughcolor=SURFACE_HI, highlightthickness=0, takefocus=0,
                            font=("Segoe UI", 9), command=_on_change)

        if step:
            # Кнопки −/+ по бокам ползунка дублируют его (шаг step).
            # Всё создаётся сразу в строке — пересадок между фреймами нет.
            row = tk.Frame(g, bg=BAR_BG)
            row.pack(side=tk.TOP, anchor="w")
            mk = lambda t, d: tk.Button(row, text=t,
                                        command=lambda: (self._bump_var(var, frm, to, d),
                                                         cmd(None) if cmd else None),
                                        bg=BTN_BG, fg=BAR_FG,
                                        activebackground=SURFACE_HI,
                                        activeforeground=BAR_FG, relief=tk.FLAT,
                                        takefocus=0, font=("Segoe UI", 9),
                                        cursor="hand2", width=2,
                                        highlightthickness=1,
                                        highlightbackground=BORDER)
            b_minus = mk("−", -step)
            b_minus.pack(side=tk.LEFT)
            ToolTip(b_minus, f"Меньше (−{step})")
            s = _mk_scale(row)
            s.pack(side=tk.LEFT, padx=2)
            b_plus = mk("+", step)
            b_plus.pack(side=tk.LEFT)
            ToolTip(b_plus, f"Больше (+{step})")
        else:
            s = _mk_scale(g)
            s.pack(side=tk.TOP, anchor="w")
        if tip:
            ToolTip(g, tip)
        return g, s

    @staticmethod
    def _bump_var(var, frm, to, delta):
        try:
            var.set(max(frm, min(to, var.get() + delta)))
        except Exception:
            pass

    def _build_ui(self):
        # --- своя шапка вместо белой полосы Windows: перетаскивание + кнопки ---
        self.titlebar = tk.Frame(self.root, bg=TITLE_BG, height=32)
        self.titlebar.pack(side=tk.TOP, fill=tk.X)
        self.titlebar.pack_propagate(False)
        self.title_lbl = tk.Label(self.titlebar, text="Суфлер | ЮСС", bg=TITLE_BG,
                                  fg=BAR_DIM, font=("Segoe UI", 10))
        self.title_lbl.pack(side=tk.LEFT, padx=(10, 2))
        # Точка ПОСЛЕ текста + нажимается (просьба Андрея): красная — защиты
        # нет, зелёная — невидимка держится. Дублирует аварийную клавишу G.
        self.title_dot = tk.Label(self.titlebar, text="●", bg=TITLE_BG,
                                  fg=CLOSE_HOVER, font=("Segoe UI", 10),
                                  cursor="hand2", padx=4)
        self.title_dot.pack(side=tk.LEFT)
        ToolTip(self.title_dot, "Защита от записи: клик вкл/выкл [G]. Зелёная — тебя нет в видео")
        self.title_dot.bind("<Button-1>", lambda e: self.toggle_stealth())
        close_btn = tk.Button(self.titlebar, text="✕", command=self._on_close,
                                bg=TITLE_BG, fg=BAR_DIM, activebackground=CLOSE_HOVER,
                                activeforeground="white", relief=tk.FLAT, takefocus=0,
                                font=("Segoe UI", 10), padx=12, pady=2,
                                cursor="hand2")
        close_btn.pack(side=tk.RIGHT)
        ToolTip(close_btn, "Закрыть суфлёр")
        self.btn_pin = tk.Button(self.titlebar, text="📌", command=self.toggle_pin,
                                 bg=TITLE_BG, fg=ACCENT, activebackground=SURFACE_HI,
                                 activeforeground=BAR_FG, relief=tk.FLAT, takefocus=0,
                                 font=("Segoe UI", 10), padx=10, pady=2,
                                 cursor="hand2")
        self.btn_pin.pack(side=tk.RIGHT)
        ToolTip(self.btn_pin, "Закрепить поверх всех / открепить")
        # Значки без кнопочной рамки (просьба Андрея): 🖱 — прозрачность
        # для мыши (белая — выкл, зелёная — вкл), ? — помощь.
        # Живут в шапке, из ряда убраны — пульт стал короче на две кнопки.
        self.tt_help = tk.Label(self.titlebar, text="?", bg=TITLE_BG, fg=BAR_DIM,
                                font=("Segoe UI", 10), cursor="hand2", padx=8)
        self.tt_help.pack(side=tk.RIGHT)
        ToolTip(self.tt_help, "Помощь по клавишам")
        self.tt_help.bind("<Button-1>", lambda e: self.show_help())
        self.tt_click = tk.Label(self.titlebar, text="🖱", bg=TITLE_BG, fg=BAR_DIM,
                                 font=("Segoe UI", 10), cursor="hand2", padx=8)
        self.tt_click.pack(side=tk.RIGHT)
        ToolTip(self.tt_click, "Мышь сквозь окно. Вернуть: клик сюда, наведи или F8")
        self.tt_click.bind("<Button-1>", lambda e: self.toggle_click())
        self.tt_log = tk.Label(self.titlebar, text="📋", bg=TITLE_BG, fg=BAR_DIM,
                               font=("Segoe UI", 10), cursor="hand2", padx=8)
        self.tt_log.pack(side=tk.RIGHT)
        ToolTip(self.tt_log, "Копировать лог для отладки (потом вставь мне в чат)")
        self.tt_log.bind("<Button-1>", lambda e: self._copy_log())
        # ⛶ в шапке = «вернуть как было»: обычное окно + вид по умолчанию.
        # (кнопки ⛶ и «↺ Вид» из ряда убраны — дублировали друг друга)
        self.tt_restore = tk.Label(self.titlebar, text="⛶", bg=TITLE_BG, fg=BAR_DIM,
                                   font=("Segoe UI", 10), cursor="hand2", padx=8)
        self.tt_restore.pack(side=tk.RIGHT)
        ToolTip(self.tt_restore, "Обычное окно + вид по умолчанию")
        self.tt_restore.bind("<Button-1>", lambda e: self.restore_normal())
        # add="+": НЕ затирать клики значков (точка, помощь) — иначе
        # перетаскивание съедает их бинды и тумблер мёртв (баг из боя).
        for w in (self.titlebar, self.title_lbl, self.title_dot):
            w.bind("<ButtonPress-1>", self._start_drag, add="+")
            w.bind("<B1-Motion>", self._do_drag, add="+")

        # --- микшерный пульт: всё на одной панели, окна настроек нет ---
        # Ряд 1 — кнопки действий. Ряд 2 — ползунки и тумблеры.
        # Оба ряда текут через place и перестраиваются под ширину окна.
        self.toolbar = tk.Frame(self.root, bg=BAR_BG)
        self.toolbar.pack(side=tk.TOP, fill=tk.X)
        self.toolbar.bind("<Configure>", lambda e: self._reflow_toolbar())
        self.mix_btns = tk.Frame(self.toolbar, bg=BAR_BG)
        self.mix_btns.pack(side=tk.TOP, fill=tk.X)
        self.mix_sld = tk.Frame(self.toolbar, bg=BAR_BG)
        self.mix_sld.pack(side=tk.TOP, fill=tk.X)

        self._btn(self.mix_btns, "📂", self.open_file, tip="Открыть текст (.txt/.md)  [Ctrl+O]")
        self._btn(self.mix_btns, "📝", self.edit_text, tip="Редактировать текст")
        self.btn_play = self._btn(self.mix_btns, "▶", self.toggle_play, bg=ACCENT_DARK,
                                  tip="Читать / пауза  [Пробел]")
        self._btn(self.mix_btns, "↺", self.reset, tip="Вернуться в начало  [Esc]")
        self.btn_voice = self._btn(self.mix_btns, "🎤", self.toggle_voice,
                                   tip="Голосовое слежение  [V]")
        self._btn(self.mix_btns, "📷", self.camera_bar, tip="Полоса под камеру (треть экрана)")
        # (⛶ lives in titlebar now — merged with reset-view.)
        # Кнопки невидимки нет сознательно: она ВСЕГДА включена
        # (суфлёр для записи — ему положено отсутствовать в видео).
        # Аварийное выключение — клавиша G, возврат — сброс вида.
        self.btn_hide = self._btn(self.mix_btns, "👁", self.toggle_autohide,
                                  tip="Прятать панель при чтении (вкл/выкл)")
        self._paint_toggle(self.btn_hide, True)
        # Тема и сброс вида живут в ПЕРВОМ ряду (просьба Андрея),
        # внизу остаются только ползунки одной длины.
        self.grp_theme = tk.Frame(self.mix_btns, bg=BAR_BG)
        self.theme_menu = tk.OptionMenu(self.grp_theme, self.theme_name, *THEMES.keys(),
                                        command=lambda v: self._apply_theme())
        self.theme_menu.configure(bg=BTN_BG, fg=BAR_FG, activebackground=SURFACE_HI,
                                  activeforeground=BAR_FG, relief=tk.FLAT, takefocus=0,
                                  highlightthickness=1, highlightbackground=BORDER,
                                  font=("Segoe UI", 9), cursor="hand2")
        try:
            self.theme_menu["menu"].configure(bg=BTN_BG, fg=BAR_FG, activebackground=SURFACE_HI,
                                              activeforeground=BAR_FG, font=("Segoe UI", 9))
        except Exception:
            pass
        ToolTip(self.theme_menu, "Фон текстового поля")
        self.theme_menu.pack(side=tk.LEFT, padx=2)
        # («↺ Вид» убран — объединён со значком ⛶ в шапке.)
        # (🖱 и ? живут в шапке значками — из ряда убраны.)

        self.grp_speed, self.scl_speed = self._slider_group(self.mix_sld, "Темп", self.speed, 30, 220,
                                               cmd=lambda v: None, length=100, step=10,
                                               tip="Темп чтения, слов/мин: 30 еле-еле, 125 середина, 220 быстро")
        self.grp_font, self.scl_font = self._slider_group(self.mix_sld, "Шрифт", self.font_size, 16, 60,
                                              cmd=lambda v: self.apply_font(), length=100, step=2,
                                              tip="Размер текста")
        self.grp_btns, self.btn_scale = self._slider_group(self.mix_sld, "Кнопки", self.btn_size, 5, 16,
                                                           cmd=lambda v: self.apply_btn_size(), length=100, step=1,
                                                           tip="Размер кнопок пульта")
        self.btn_scale.bind("<ButtonRelease-1>", lambda e: self._fit_window_to_toolbar())
        self.grp_alpha, self.scl_alpha = self._slider_group(self.mix_sld, "Прозр.", self.win_alpha, 40, 100,
                                               cmd=lambda v: self.apply_alpha(), length=100, step=5,
                                               tip="Прозрачность окна, %")

        # Порядки рядов — для перестроения и возврата из полосы.
        self._btn_order = list(self.mix_btns.winfo_children())
        self._sld_order = list(self.mix_sld.winfo_children())
        self._reflow_after = None
        self._pack_cache = {}
        self._pack_cache_sld = {}

        # (отдельного окна настроек больше нет — всё живёт в рядах микшера выше)

        # --- низ: прогресс + что услышал микрофон + уголок-ресайз ---
        # (пакуем ДО текстового поля: иначе Text съедает всю полость
        # и низ схлопывается в 1px — verify-design это и поймал)
        self.bottom = tk.Frame(self.root, bg=BAR_BG)
        self.bottom.pack(side=tk.BOTTOM, fill=tk.X)
        self.bottom_left = tk.Frame(self.bottom, bg=BAR_BG)
        self.bottom_left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        # Первая строка низа: слева счётчик (пауза/слова), по центру — ссылка фирмы.
        self.status_row = tk.Frame(self.bottom_left, bg=BAR_BG)
        self.status_row.pack(side=tk.TOP, fill=tk.X)
        self.status = tk.Label(self.status_row, text="", anchor="w", bg=BAR_BG,
                               fg=STATUS_FG, font=("Segoe UI", 9))
        self.status.pack(side=tk.LEFT, padx=8)
        self.brand = tk.Label(self.status_row, text="© ЮгСпецСети.РФ 2026", bg=BAR_BG,
                              fg=ACCENT, font=("Segoe UI", 9, "underline"),
                              cursor="hand2")
        # Центр строки без жёстких координат: пружины слева и справа.
        self._brand_spring_l = tk.Frame(self.status_row, bg=BAR_BG)
        self._brand_spring_l.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.brand.pack(side=tk.LEFT)
        self._brand_spring_r = tk.Frame(self.status_row, bg=BAR_BG)
        self._brand_spring_r.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.heard = tk.Label(self.bottom_left, text="", anchor="w", bg=BAR_BG,
                              fg=HEARD_FG, font=("Consolas", 9))
        self.heard.pack(side=tk.TOP, anchor="w", padx=8)
        ToolTip(self.brand, "Открыть югспецсети.рф")
        self.brand.bind("<Button-1>", lambda e: self._open_brand())
        # Уголок-ресайз: рисуем линиями на канвасе, а не символом шрифта
        # (◢ есть не во всех шрифтах — у части людей пустое место).
        # Тяни за него — ширина и высота. Работает и в полосе.
        self.grip = tk.Canvas(self.bottom, width=18, height=18, bg=BAR_BG,
                              highlightthickness=0, cursor="size_nw_se")
        self.grip.pack(side=tk.RIGHT, padx=6, pady=4)
        for i, (x0, y0, x1, y1) in enumerate([(9, 15, 15, 9), (12, 15, 15, 12), (6, 15, 15, 6)]):
            self.grip.create_line(x0, y0, x1, y1, fill=BAR_DIM, width=2)
        ToolTip(self.grip, "Тяни — размер окна (и высота полосы)")
        self.grip.bind("<ButtonPress-1>", self._start_resize)
        self.grip.bind("<B1-Motion>", self._do_resize)
        # Даблклик по шапке — развернуть/вернуть (замена системной кнопки).
        self.titlebar.bind("<Double-Button-1>", lambda e: self.toggle_max())
        self.title_lbl.bind("<Double-Button-1>", lambda e: self.toggle_max())
        self._maximized = False
        self._prev_geom = None

        # --- текст: последним, забирает всё оставшееся место ---
        self.text = tk.Text(self.root, wrap=tk.WORD, font=("Segoe UI", self.font_size.get()),
                            padx=28, pady=24, spacing1=8, spacing3=8,
                            relief=tk.FLAT, highlightthickness=0)
        self.text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.text.configure(state=tk.DISABLED)

        self.root.bind("<Key>", self._on_key)
        # Tk-бинд F8 убран сознательно: глобальный хоткей и бинд срабатывали
        # ВМЕСТЕ и гасили друг друга (двойной тумблер = ноль эффекта).
        # Осталась только глобальная F8 — она ловит и в фокусе, и без.
        self.root.bind("<Motion>", self._on_mouse_move)
        self.root.bind("<Control-o>", lambda e: self.open_file())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.focus_set()

    # ================= шапка, закреп, полоса под камеру =================
    def _start_drag(self, e):
        self._dx, self._dy = e.x, e.y

    def _do_drag(self, e):
        try:
            x = self.root.winfo_x() + e.x - self._dx
            y = self.root.winfo_y() + e.y - self._dy
            self.root.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _start_resize(self, e):
        self._rx, self._ry = e.x_root, e.y_root
        self._rw, self._rh = self.root.winfo_width(), self.root.winfo_height()
        self._gx, self._gy = self.root.winfo_x(), self.root.winfo_y()

    def _do_resize(self, e):
        # Тяни уголок — окно меняет ширину и высоту.
        # В полосе ширина СИММЕТРИЧНАЯ: центр стоит на месте,
        # разъезжаются оба края сразу (просьба Андрея).
        try:
            w = max(420, self._rw + (e.x_root - self._rx))
            if getattr(self, "_bar_mode", False):
                h = max(150, self._rh + (e.y_root - self._ry))
                cx = self._gx + self._rw // 2
                self.root.geometry(f"{w}x{h}+{cx - w // 2}+{self._gy}")
            else:
                h = max(220, self._rh + (e.y_root - self._ry))
                self.root.geometry(f"{w}x{h}")
        except Exception:
            pass

    def toggle_max(self):
        # Даблклик по шапке: развернуть на весь экран / вернуть назад.
        try:
            if not self._maximized:
                self._prev_geom = self.root.geometry()
                sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                self.root.geometry(f"{sw}x{sh}+0+0")
                self._maximized = True
            else:
                if self._prev_geom:
                    self.root.geometry(self._prev_geom)
                self._maximized = False
        except Exception:
            pass

    def toggle_pin(self):
        self.topmost = not self.topmost
        try:
            self.root.attributes("-topmost", self.topmost)
        except Exception:
            pass
        self.btn_pin.configure(fg=ACCENT if self.topmost else BAR_DIM)
        self._update_status("Окно закреплено поверх всех" if self.topmost else "Закрепление снято")

    # В полосе из ряда кнопок прячем второстепенное, из ряда ползунков —
    # всё кроме темпа. Оставляем: читать, сначала, голос, тумблеры, темп, окно.
    BAR_HIDE = {"📂", "📝", "📷"}
    BAR_HIDE_SLD = "all-except-speed"  # маркер: гасить все группы кроме темпа

    def _tb_widgets(self):
        out = []
        for frame in (self.mix_btns, self.mix_sld):
            try:
                out.extend(frame.winfo_children())
            except Exception:
                pass
        return out

    def camera_bar(self):
        # Режим полосы: шапка и панель остаются на месте (иначе из полосы
        # не выйти и нечего покрутить), автоскрытие на это время спит.
        # Лишнее прячем — рефлоу пропущенные не трогает, вернём как было.
        self._bar_mode = True
        self._pack_cache = {}
        self._pack_cache_sld = {}
        for w in self.mix_btns.winfo_children():
            if isinstance(w, tk.Button) and w.cget("text") in self.BAR_HIDE:
                self._pack_cache[w] = True
                self._hide_widget(w)
        # Тема-группа — фрейм, а не кнопка: прячем по ссылке.
        self._pack_cache[self.grp_theme] = True
        self._hide_widget(self.grp_theme)
        for w in self._sld_order:
            if w is not self.grp_speed:
                self._pack_cache_sld[w] = True
                self._hide_widget(w)
        self._show_toolbar()
        self._do_reflow()
        self.apply_cam_width()

    @staticmethod
    def _hide_widget(w):
        for forget in (w.pack_forget, w.place_forget):
            try:
                forget()
            except Exception:
                pass

    def restore_normal(self):
        # Значок ⛶ в шапке = «вернуть как было»: обычное окно по центру
        # + весь вид по умолчанию (бывшая кнопка «↺ Вид», дубли убраны).
        self._bar_mode = False
        self._pack_cache = {}
        self._pack_cache_sld = {}
        try:
            self.btn_size.set(8)
            self.apply_btn_size()
            self.win_alpha.set(100)
            self.apply_alpha()
            self.theme_name.set("Кино")
            self._apply_theme()
            self.font_size.set(24)
            self.apply_font()
            self.speed.set(125)
            self.autohide.set(True)
            self._paint_toggle(self.btn_hide, True)
            self.autohide_delay.set(4)
            if not self.stealth_on:
                self.toggle_stealth(silent=True)
            if self.click_through:
                self.toggle_click()
        except Exception as e:
            self._update_status(f"Сброс не вышел: {e}")
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        W, H = 1000, 640
        self.root.geometry(f"{W}x{H}+{(sw - W) // 2}+{(sh - H) // 3}")
        self._layout_mixer()
        self._do_reflow()
        try:
            self.root.after(300, self._verify_layout)
        except Exception:
            pass
        self._update_status("Обычное окно — вид сброшен")

    def apply_cam_width(self):
        # Полоса под камеру: ширина в % экрана и положение камеры в %
        # (идея Mirada geometry.notch_rect). Раньше было «всегда 33% по
        # центру» — для внешней веб-камеры это не подходило.
        # Высоту даём с запасом: шапка + панель + низ + 3 строки текста.
        pct = int(self.conf.get("camera_width_pct", 33))
        cam = int(self.conf.get("camera_x_pct", 50))
        sw = self.root.winfo_screenwidth()
        w = max(400, sw * pct // 100)
        try:
            import tkinter.font as _tkf
            line_h = _tkf.Font(font=self.text.cget("font")).metrics("linespace")
            chrome = (self.titlebar.winfo_height() + self.toolbar.winfo_height()
                      + self.bottom.winfo_height())
            h = max(190, chrome + 3 * line_h + 16)
        except Exception:
            h = 190
        x = int((sw - w) * cam / 100.0)
        self.root.geometry(f"{w}x{h}+{max(0, x)}+40")
        self._update_status(f"Полоса под камеру: {pct}% ширины, камера {cam}% — перетащи под глазок")

    # ================= вид: прозрачность, размер кнопок =================
    def apply_alpha(self):
        try:
            self.root.attributes("-alpha", self.win_alpha.get() / 100.0)
        except Exception:
            pass

    def apply_btn_size(self):
        # Размер кнопок интерфейса живьём: панель, шапка (5..16).
        # Шапка подрастает вместе со шрифтом, чтобы не резало символы.
        # Окно НЕ трогаем на каждый тик ползунка (иначе окно дёргается
        # под пальцем) — расширение под панель только по отпусканию.
        # Узкое окно спасает перестроение панели в 2 ряда (_do_reflow).
        size = max(5, min(16, self.btn_size.get()))
        try:
            for w in self._tb_widgets():
                if isinstance(w, tk.Button):
                    w.configure(font=("Segoe UI", size))
            for w in self.titlebar.winfo_children():
                if isinstance(w, (tk.Button, tk.Label)):
                    w.configure(font=("Segoe UI", size))
            self.titlebar.configure(height=size + 22)
            self._reflow_toolbar()
        except Exception:
            pass

    def _apply_theme(self):
        t = THEMES[self.theme_name.get()]
        self.text.configure(bg=t["bg"], fg=t["fg"], insertbackground=t["fg"])
        self.text.tag_config("read", foreground=t["read"])
        self.text.tag_config("current", background=t["cur_bg"], foreground=t["cur_fg"])
        self.text.tag_config("unread", foreground=t["fg"])
        self._paint_progress()

    def _dark_info(self, title: str, text: str):
        # Своё тёмное окно вместо белого системного messagebox —
        # баланс цветовой схемы: интерфейс тёмный, и диалоги тёмные.
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=BAR_BG)
        win.transient(self.root)
        win.attributes("-topmost", True)
        tk.Label(win, text=text, bg=BAR_BG, fg=BAR_FG, justify=tk.LEFT,
                 wraplength=460, font=("Segoe UI", 10), padx=18, pady=14).pack()
        tk.Button(win, text="Понятно", command=win.destroy, bg=BTN_BG, fg=BAR_FG,
                  activebackground=SURFACE_HI, activeforeground=BAR_FG,
                  relief=tk.FLAT, padx=20, pady=6, takefocus=0,
                  font=("Segoe UI", 10), cursor="hand2",
                  highlightthickness=1, highlightbackground=BORDER).pack(pady=(0, 14))
        win.update_idletasks()
        try:
            x = self.root.winfo_x() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
            y = self.root.winfo_y() + (self.root.winfo_height() - win.winfo_reqheight()) // 2
            win.geometry(f"+{max(0, x)}+{max(0, y)}")
        except Exception:
            pass

    def show_help(self):
        self._dark_info(
            "Как пользоваться",
            "Пробел — читать / пауза · Esc — в начало\n"
            "V — голосовое слежение · G — невидимка для записи\n"
            "F — весь экран · F8 — вернуть мышь (глобальная, ловит везде)\n"
            "Стрелки вверх/вниз — шрифт · влево/вправо — шаг по слову\n"
            "Ctrl+O — открыть файл · Home — в начало\n"
            "PgUp/PgDn — предыдущий/следующий раздел (# в тексте)\n"
            "1–9 — прыжок к разделу N · Esc — сброс в начало\n\n"
            "Настройки (тема, шрифт, темп, размер окна) и сам сценарий\n"
            "сохраняются автоматически в %APPDATA%\\sufler\n\n"
            "Пульт: ряд кнопок + ряд ползунков (Темп · Шрифт ·\n"
            "Кнопки · Прозр.). Всё перетекает под ширину окна.\n"
            "Темп: ползунок или −/+ (шаг 10), 30 еле-еле,\n"
            "125 середина, 220 быстро. По умолчанию — середина.\n"
            "🖱 в шапке — мышь сквозь (серая выкл, зелёная вкл).\n"
            "Вернуть: клик по значку, наведение или F8.\n"
            "Окно без рамки: таскается за шапку, размер — за уголок,\n"
            "даблклик по шапке — развернуть. 📌 — поверх всех.\n"
            "⛶ в шапке — обычное окно + вид по умолчанию.\n"
            "● после названия — защита от записи (клик вкл/выкл).",
        )

    # ================= текст =================
    def _find_pauses(self, text: str):
        # Пауза срабатывает ТАМ, где стоит метка: считаем слова до неё
        # внутри строки (раньше писали счёт начала строки — врало).
        pauses, words_before = {}, 0
        for line in text.splitlines():
            pos = 0
            for m in PAUSE_RE.finditer(line):
                words_before += len(line[pos:m.start()].split())
                pauses[words_before] = int(m.group(1))
                pos = m.end()
            words_before += len(PAUSE_RE.sub("", line[pos:]).split())
        return pauses

    def _render_all(self):
        self.text.configure(state=tk.NORMAL)
        self.text.delete("1.0", tk.END)
        self.text.insert("1.0", PAUSE_RE.sub("", self.script_text))
        # Один проход — запоминаем позиции всех слов. Дальше подсветка
        # красит только дельту (на 4000 слов полная перекраска каждый
        # чих душила mainloop — маркер вставал).
        # ВАЖНО: конец слова считаем через -count (символы совпадения),
        # а НЕ через wordend: Tcl считает пунктуацию отдельными словами
        # («Привет!» → «Привет» + «!») и кеш расходился с матчером.
        self._word_pos = []
        try:
            cnt = tk.IntVar()
            start = "1.0"
            while True:
                nxt = self.text.search(r"\S+", start, tk.END, regexp=True, count=cnt)
                if not nxt:
                    break
                n = cnt.get()
                if n <= 0:
                    break
                end = self.text.index(f"{nxt} + {n} chars")
                self._word_pos.append((nxt, end))
                start = end
        except Exception as e:
            log_error("_render_all: кеш позиций слов", e)
        self._painted_until = 0
        self._paint_progress(full=True)
        self.text.configure(state=tk.DISABLED)

    def _paint_progress(self, full=False):
        # Инкремент: красим только новые слова после _painted_until.
        # Назад/прыжок/сброс — полная перекраска из кеша (без поиска).
        try:
            cur = self.matcher.current_index
            pos = getattr(self, "_word_pos", [])
            painted = getattr(self, "_painted_until", 0)
            if full or cur < painted or not pos:
                self.text.tag_remove("read", "1.0", tk.END)
                painted = 0
            for i in range(painted, min(cur, len(pos))):
                s, e = pos[i]
                self.text.tag_add("read", s, e)
            self._painted_until = max(painted, min(cur, len(pos)))
            self.text.tag_remove("current", "1.0", tk.END)
            self._cur_pos = None
            if 0 <= cur < len(pos):
                s, e = pos[cur]
                self.text.tag_add("current", s, e)
                self._cur_pos = s
            elif cur >= len(pos) and pos:
                self._cur_pos = pos[-1][1]
        except Exception as e:
            log_error("_paint_progress", e)
            self._cur_pos = None

    def _popup_guard(self):
        # Системные окна (выбор файла) уходят ПОД наш topmost —
        # опускаем себя на время, потом возвращаем как было.
        try:
            self.root.attributes("-topmost", False)
        except Exception:
            pass
        try:
            self.root.update_idletasks()
        except Exception:
            pass

    def _popup_restore(self):
        try:
            if self.topmost:
                self.root.attributes("-topmost", True)
        except Exception:
            pass

    def open_file(self):
        self._popup_guard()
        try:
            path = filedialog.askopenfilename(filetypes=[("Текст", "*.txt *.md"), ("Все", "*.*")])
        finally:
            self._popup_restore()
        if not path:
            return
        try:
            text = Path(path).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            text = Path(path).read_text(encoding="cp1251")
        self.set_script(text)
        self._update_status(f"Загружен: {Path(path).name} — {self.matcher.total_words} слов")

    def edit_text(self):
        self._popup_guard()
        win = tk.Toplevel(self.root)
        win.title("Текст суфлёра")
        win.geometry("640x440")
        win.configure(bg=BAR_BG)
        win.transient(self.root)
        box = tk.Text(win, wrap=tk.WORD, font=("Segoe UI", 12),
                      bg="#0d0d10", fg=BAR_FG, insertbackground="white",
                      relief=tk.FLAT, highlightthickness=1,
                      highlightbackground=BORDER, padx=10, pady=10)
        box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(10, 4))
        box.insert("1.0", self.script_text)
        counter = tk.Label(win, text="", anchor="w", bg=BAR_BG, fg=BAR_DIM,
                           font=("Segoe UI", 9))
        counter.pack(side=tk.LEFT, padx=12, pady=8)

        def refresh_counter(_=None):
            n = len(box.get("1.0", tk.END).split())
            counter.configure(text=f"Слов: {n} — примерно {max(1, n // 110)} мин чтения")
        box.bind("<KeyRelease>", refresh_counter)
        refresh_counter()

        def apply():
            self.set_script(box.get("1.0", tk.END))
            win.destroy()
            self._popup_restore()
        win.protocol("WM_DELETE_WINDOW", lambda: (win.destroy(), self._popup_restore()))
        row = tk.Frame(win, bg=BAR_BG)
        row.pack(side=tk.RIGHT, padx=10, pady=8)
        tk.Button(row, text="Отмена", command=win.destroy, bg=BTN_BG, fg=BAR_FG,
                  activebackground=SURFACE_HI, activeforeground=BAR_FG,
                  relief=tk.FLAT, padx=14, pady=6, takefocus=0,
                  font=("Segoe UI", 10), cursor="hand2",
                  highlightthickness=1, highlightbackground=BORDER).pack(side=tk.LEFT, padx=4)
        tk.Button(row, text="Применить", command=apply, bg=ACCENT_DARK, fg="white",
                  activebackground=ACCENT, activeforeground="white",
                  relief=tk.FLAT, padx=14, pady=6, takefocus=0,
                  font=("Segoe UI", 10), cursor="hand2",
                  highlightthickness=1, highlightbackground=BORDER).pack(side=tk.LEFT)

    def set_script(self, text: str):
        self.script_text = text.strip() or "Пусто. Вставь текст."
        self.pauses = self._find_pauses(self.script_text)
        self.sections = cfg.section_word_indices(self.script_text)
        self.matcher.load_script(PAUSE_RE.sub("", self.script_text))
        try:
            cfg.save_script(self.script_text)
        except Exception as e:
            log_error("set_script: сохранение сценария", e)
        self._nomatch = 0
        if self.voice_on:
            try:
                self.engine.reset_context()
            except Exception:
                pass
        self.reset(clear_status=False)
        self._render_all()

    # ================= чтение =================
    def toggle_play(self):
        # Любое ручное действие отменяет отложенный автозапуск после паузы.
        self._cancel_pause()
        self.playing = not self.playing
        self.btn_play.configure(text="⏸" if self.playing else "▶",
                                bg=ACCENT if self.playing else ACCENT_DARK)
        # Пауза только останавливает подачу звука в движок, стрим живёт:
        # после resume продолжим с того же места без потери слов.
        # (Раньше здесь был полный сброс — он и ронял слежение.)
        try:
            if self.playing:
                self.engine.resume()
            else:
                self.engine.pause()
        except Exception:
            pass
        if self.playing:
            if self.start_time is None:
                self.start_time = time.time()
            self._schedule_hide()
        else:
            self._show_toolbar()
        self._update_status("Читаем..." if self.playing else "Пауза")

    def reset(self, clear_status=True):
        self._cancel_pause()
        self.playing = False
        self.btn_play.configure(text="▶", bg=ACCENT_DARK)
        self.matcher.reset_progress()
        self._words_float = 0.0
        self._cur_pos = None
        self.start_time = None
        self._render_all()
        self._show_toolbar()
        try:
            self.text.yview_moveto(0.0)
        except Exception:
            pass
        if clear_status:
            self._update_status("Сначала")

    def step_word(self, delta: int):
        self.matcher.advance_by(delta)
        self._paint_progress()
        self._update_status()

    def apply_font(self):
        size = max(16, min(60, self.font_size.get()))
        try:
            self.text.configure(font=("Segoe UI", size))
        except Exception:
            pass

    def bump_font(self, delta: int):
        self.font_size.set(max(16, min(60, self.font_size.get() + delta)))
        self.apply_font()

    def toggle_full(self):
        # Полный экран геометрией, а не атрибутом: -fullscreen дружит
        # с overrideredirect никак (TclError) — а окно у нас безрамочное.
        self.fullscreen = not self.fullscreen
        try:
            if self.fullscreen:
                self._prev_full_geom = self.root.geometry()
                sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                self.root.geometry(f"{sw}x{sh}+0+0")
            elif getattr(self, "_prev_full_geom", None):
                self.root.geometry(self._prev_full_geom)
        except Exception:
            pass

    # ================= адаптивная панель: 1 или 2 ряда =================
    def _reflow_toolbar(self):
        # Перестроение по debounced-таймеру: Configure сыпет десятками
        # событий за один жест ресайза — раскладываем один раз в 120 мс.
        if self._reflow_after:
            try:
                self.root.after_cancel(self._reflow_after)
            except Exception:
                pass
        self._reflow_after = self.root.after(120, self._do_reflow)

    def _do_reflow(self):
        # Микшер: оба ряда текут свободно и каждый сам решает,
        # сколько строк занять. Ползунки УЖИМАЮТСЯ под ширину:
        # делим строку поровну на видимые группы — сузил окно,
        # ползунки стали уже, а не убежали вниз (просьба Андрея).
        # Очень узкое окно всё равно переносит — тупика нет.
        self._reflow_after = None
        try:
            self._shrink_sliders()
            self._flow(self.mix_btns, self._btn_order,
                       hidden=set(getattr(self, "_pack_cache", {}).keys()))
            self._flow(self.mix_sld, self._sld_order,
                       hidden=set(getattr(self, "_pack_cache_sld", {}).keys()))
        except Exception:
            pass

    def _shrink_sliders(self):
        # Длины ползунков = ширина строки / число видимых групп.
        # Меняем только если разница > 4 (иначе дёргаем Configure по кругу).
        try:
            vis = [w for w in self._sld_order
                   if w.winfo_exists() and w not in getattr(self, "_pack_cache_sld", {})]
            if not vis:
                return
            avail = self.mix_sld.winfo_width()
            if avail < 120:
                return
            L = max(50, avail // max(1, len(vis)) - 52)
            for s in (self.scl_speed, self.scl_font, self.scl_alpha, self.btn_scale):
                try:
                    if abs(s.cget("length") - L) > 4:
                        s.configure(length=L)
                except Exception:
                    pass
            self.root.update_idletasks()
        except Exception:
            pass

    def _flow(self, frame, order, hidden=(), max_per_line=0):
        # Общий flow-движок: виджеты текут слева направо через place,
        # не влезшие уходят ниже. КАЖДАЯ строка центрируется.
        # max_per_line: жёсткий лимит виджетов в строке (ползунки — 2+2,
        # чтобы 4-й не падал одиноко в третий ряд); 0 — без лимита.
        # hidden — множество спрятанных (полоса), их пропускаем.
        hid = set(hidden)
        try:
            # Без этого reqwidth виджетов врёт (возвращает крохи
            # неразложенного) — и весь ряд считается «узким»,
            # уезжая вправо. Именно так кнопки и «вылезали за экран».
            self.root.update_idletasks()
        except Exception:
            pass
        avail = frame.winfo_width()
        if avail < 60:
            return  # фрейм ещё не разложен
        GAP = 6
        lines, cur, cw, ch, nline = [], [], 0, 0, 0
        for w in order:
            if not w.winfo_exists() or w in hid:
                continue
            ww = w.winfo_reqwidth() + GAP
            wh = w.winfo_reqheight() + 4
            if (cw + ww > avail and cw > 0) or (max_per_line and nline >= max_per_line):
                lines.append((cur, cw, ch))
                cur, cw, ch, nline = [], 0, 0, 0
            cur.append((w, ww, wh))
            cw += ww
            ch = max(ch, wh)
            nline += 1
        if cur:
            lines.append((cur, cw, ch))
        y = 4
        for items, lw, lh in lines:
            x = max(4, (avail - lw) // 2)
            for w, ww, wh in items:
                for forget in (w.pack_forget, w.place_forget):
                    try:
                        forget()
                    except Exception:
                        pass
                w.place(in_=frame, x=x, y=y, anchor="nw")
                x += ww
            y += lh + GAP
        try:
            total = y + 4
            if abs(frame.winfo_height() - total) > 2:
                frame.configure(height=total)
        except Exception:
            pass

    def _layout_mixer(self):
        # Микшер в размер ряда кнопок: ширина окна = ряд кнопок,
        # ползунки делят её поровну (все одной длины).
        # Зовётся на старте, на сбросе вида и по отпусканию ползунка кнопок.
        try:
            self.root.update_idletasks()
            need = sum(w.winfo_reqwidth() + 8 for w in self._btn_order
                       if w.winfo_exists()) + 24
            sw = self.root.winfo_screenwidth()
            W = max(420, min(sw, need))
            y = self.root.winfo_y()
            self.root.geometry(f"{W}x{self.root.winfo_height()}+{(sw - W) // 2}+{y}")
            # Длину ползунков считаем от ЦЕЛЕВОЙ ширины W, а не чтением
            # ширины фрейма (геометрия применяется асинхронно).
            # Замер: группа шире шкалы на ~54 (кнопки −/+ и подпись).
            # Шрифты мелочи ужаты вместе с длиной, чтобы ряд влез в 1 линию.
            L = max(50, (W - 16) // 4 - 60)
            sfont = 9 if L >= 100 else (8 if L >= 70 else 7)
            scales = (self.scl_speed, self.scl_font, self.scl_alpha, self.btn_scale)
            for s in scales:
                try:
                    s.configure(length=L, font=("Segoe UI", sfont))
                except Exception:
                    pass
            for g in (self.grp_speed, self.grp_font, self.grp_btns, self.grp_alpha):
                try:
                    self._shrink_group_fonts(g, sfont)
                except Exception:
                    pass
            self._do_reflow()
            try:
                self.root.after(300, self._verify_layout)
                self.root.after(800, self._verify_layout)
            except Exception:
                pass
        except Exception:
            pass

    @staticmethod
    def _shrink_group_fonts(group, size):
        # Рекурсивно ужатить шрифты мелочи группы (подписи, цифры, −/+).
        for w in group.winfo_children():
            try:
                cls = w.winfo_class()
                if cls == "Label":
                    f = w.cget("font")
                    w.configure(font=("Consolas" if "Consolas" in str(f) else "Segoe UI", size))
                elif cls in ("Button", "Scale"):
                    w.configure(font=("Segoe UI", size))
                if cls == "Frame":
                    SuflerApp._shrink_group_fonts(w, size)
            except Exception:
                pass

    def _verify_layout(self):
        # Сторож раскладки: безусловно перестраиваем синхронно
        # (reflow идемпотентен и дёшев) — лечит и переполнение,
        # и фантомные позиции от замеров до отрисовки.
        # Вызывается с задержкой после всех перестроений.
        try:
            self._do_reflow()
        except Exception:
            pass

    def _fit_window_to_toolbar(self):
        # По отпусканию ползунка кнопок — полная раскладка микшера.
        self._layout_mixer()

    # ================= автоскрытие панели =================
    def _schedule_hide(self):
        if self._hide_after_id:
            try:
                self.root.after_cancel(self._hide_after_id)
            except Exception:
                pass
            self._hide_after_id = None
        # В полосе прячется только панель — шапка остаётся (в ней выход).
        if self.playing and self.autohide.get():
            ms = max(2, self.autohide_delay.get()) * 1000
            self._hide_after_id = self.root.after(ms, self._hide_toolbar)

    def _settle_view(self):
        # Оседание вида после скрытия/возврата панели: даём геометрии
        # улечься и прибиваем текущее слово к центру внимания.
        # Иначе остаётся чёрная дыра там, где была панель, а текст стоит.
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        try:
            if self._cur_pos:
                self.text.see(self._cur_pos)
        except Exception:
            pass
        self._follow_current_word()

    def _hide_toolbar(self):
        if not self.playing:
            return
        # В полосе шапку НЕ прячем (в ней выход ⛶ и значки) — только панель.
        # В обычном окне прячем всё: вернуть — мышь к верхнему краю.
        if not self._bar_mode:
            self.titlebar.pack_forget()
        self.toolbar.pack_forget()
        self._toolbar_visible = False
        self._mouse_hot = False
        self._settle_view()

    def _show_toolbar(self):
        if self._toolbar_visible:
            return
        # Пакуем только то, что реально спрятано (в полосе шапка и так видна).
        try:
            if not self.titlebar.winfo_ismapped():
                self.titlebar.pack(side=tk.TOP, fill=tk.X, before=self.text)
        except Exception:
            pass
        try:
            if not self.toolbar.winfo_ismapped():
                self.toolbar.pack(side=tk.TOP, fill=tk.X, before=self.text)
        except Exception:
            pass
        self._toolbar_visible = True

    def _on_mouse_move(self, e):
        # Гистерезис против стробоскопа: у края (y<12) показываем один раз
        # и взводим флаг; перевооружаем скрытие только когда мышь ушла
        # подальше (y>60). Промежуточные дёргания игнорируем — таймер идёт
        # своим чередом и панель не мигает show/hide/show.
        if not self.playing or not self.autohide.get():
            return
        if not self._toolbar_visible:
            if e.y < 12:
                self._show_toolbar()
                self._mouse_hot = True
                self._schedule_hide()
        elif getattr(self, "_mouse_hot", False):
            if e.y > 60:
                self._mouse_hot = False
                self._schedule_hide()
        # else: тишина — ничего не трогаем

    # ================= невидимка и мышь =================
    def _hwnd(self) -> int:
        try:
            return stealth.get_toplevel_hwnd(int(self.root.winfo_id()))
        except Exception:
            return 0

    def toggle_stealth(self, silent=False):
        # Кнопки нет: невидимка включается сама на старте и держится.
        # G — аварийный тумблер, сброс вида — принудительно включает.
        if not stealth.is_stealth_supported():
            if not silent:
                self._dark_info("Невидимка", "Работает только на Windows 10/11.")
            return
        self.stealth_on = not self.stealth_on
        ok = stealth.set_stealth_mode(self._hwnd(), self.stealth_on)
        if not ok:
            self.stealth_on = False
            if not silent:
                err = getattr(stealth, "last_error", 0)
                self._dark_info("Невидимка",
                                f"Windows отклонил запрос (код {err}).\n\n"
                                "Проверка вживую: включи запись экрана — "
                                "если суфлёра в видео нет, всё работает.")
        self._update_status("Невидимка ВКЛ: ты видишь текст, а в записи его нет" if self.stealth_on else "Невидимка выкл")
        self._paint_stealth_dot()

    def _paint_stealth_dot(self):
        # Точка в шапке: зелёная — невидимка держится (тебя нет в записи),
        # красная — выключена. Видно всегда, без открытия настроек.
        try:
            self.title_dot.configure(fg=ACCENT if self.stealth_on else CLOSE_HOVER)
        except Exception:
            pass

    def _enable_stealth_startup(self):
        # Окно уже показано (hwnd живой) — включаем тихо, без диалогов.
        if not self.stealth_on:
            self.toggle_stealth(silent=True)

    def toggle_click(self):
        # Тумблер микшера. Возврат тремя путями (хоть один да сработает):
        # 1) та же кнопка — в режиме «сквозь» она оживает под курсором
        #    (опрос ниже временно снимает прозрачность над ней);
        # 2) глобальная F8 — ловит вообще без фокуса;
        # 3) закрытие программы всегда снимает режим.
        self.click_through = not self.click_through
        if stealth.set_click_through(self._hwnd(), self.click_through):
            if self.click_through:
                import threading
                self._f8_event = threading.Event()
                hk = stealth.register_global_hotkey(0x77, self._f8_event.set)
                self._click_poll()
                if hk:
                    self._update_status("Мышь проходит сквозь окно. Вернуть: наведи на 🖱 или F8")
                else:
                    self._update_status("Мышь проходит сквозь. F8 занята другой программой — верни наведением на 🖱")
            else:
                stealth.unregister_global_hotkey()
                self._f8_event = None
                self._update_status("Окно снова ловит мышь")
        else:
            self.click_through = False
            stealth.unregister_global_hotkey()
            self._update_status("Не получилось переключить режим мыши")
        # Значок в шапке: индикация ФОНОМ-плашкой (а не цветом символа:
        # цветные эмодзи цвет шрифта игнорируют — так было не видно).
        # Серая плашка — выкл, зелёная — прозрачность вкл.
        try:
            self.tt_click.configure(bg=ACCENT_DARK if self.click_through else TITLE_BG)
        except Exception:
            pass

    def _click_poll(self):
        # Опрос курсора (схема OpenScreen): пока режим «сквозь» включён,
        # смотрим, где мышь. Над кнопкой 🖱 — на миг снимаем прозрачность,
        # чтобы кнопка приняла клик; ушла — возвращаем прозрачность.
        # Так кнопка реагирует, хотя всё остальное пропускает клики.
        # Здесь же забираем флаг глобальной F8: хоткей-поток в Tk лезть
        # не может (Tk однопоточен — прямой вызов тихо умирал), поэтому
        # поток только ставит флаг, а переключаем мы сами, в GUI-потоке.
        if not self.click_through:
            return
        try:
            ev = getattr(self, "_f8_event", None)
            if ev is not None and ev.is_set():
                ev.clear()
                self.toggle_click()
                return
            self._click_poll_step(self.root.winfo_pointerx(), self.root.winfo_pointery())
        except Exception:
            pass
        try:
            self.root.after(60, self._click_poll)
        except Exception:
            pass

    def _click_poll_step(self, mx, my):
        """Один шаг опроса. Возвращает True, если курсор над значком 🖱 в шапке."""
        try:
            bx = self.tt_click.winfo_rootx()
            by = self.tt_click.winfo_rooty()
            over = (bx <= mx <= bx + self.tt_click.winfo_width()
                    and by <= my <= by + self.tt_click.winfo_height())
            stealth.set_click_through(self._hwnd(), not over)
            return over
        except Exception:
            return False

    def toggle_autohide(self):
        self.autohide.set(not self.autohide.get())
        self._paint_toggle(self.btn_hide, self.autohide.get())
        if not self.playing or not self.autohide.get():
            self._show_toolbar()
        self._update_status("Панель прячется при чтении" if self.autohide.get() else "Панель всегда видна")

    # ================= голос =================
    def toggle_voice(self):
        if self.voice_on:
            self.voice_on = False
            self.engine.stop()
            self.btn_voice.configure(text="🎤", bg=BTN_BG)
            self._update_status("Голос выкл — едем по скорости")
            return
        reason = missing_reason()
        if reason:
            self._dark_info("Нет голоса", reason + "\n\nПока работает режим по скорости.")
            return
        if not list_microphones():
            self._dark_info("Микрофон", "Микрофон не найден. Проверь подключение.")
            return
        self._trim_voice_log()
        self._nomatch = 0
        if self.engine.start():
            self.voice_on = True
            self.btn_voice.configure(text="🎤", bg=VOICE_ON)
            self._drain_engine()
            if not self.playing:
                self.toggle_play()
        else:
            self.btn_voice.configure(bg=BTN_BG)

    def _voice_log_path(self):
        return HERE / "voice.log"

    def _trim_voice_log(self):
        # Держим последние ~200 строк, чтобы файл не пух.
        try:
            p = self._voice_log_path()
            if p.exists():
                lines = p.read_text(encoding="utf-8").splitlines()
                if len(lines) > 300:
                    p.write_text("\n".join(lines[-200:]) + "\n", encoding="utf-8")
        except Exception:
            pass

    def _log_voice(self, phrase: str, before: int, after):
        try:
            with open(self._voice_log_path(), "a", encoding="utf-8") as f:
                f.write(f"{before}->{after if after is not None else '-'} | {phrase}\n")
        except Exception:
            pass

    def _drain_engine(self):
        # Забираем события голосового потока в GUI-потоке.
        # Поток кладёт, мы забираем — прямых вызовов Tk из потока больше нет,
        # интерфейс не виснет (это и роняло программу).
        if self.voice_on:
            try:
                while True:
                    kind, payload = self.engine.events.get_nowait()
                    if kind == "text":
                        self._on_speech(payload)
                    elif kind == "status":
                        self._update_status(payload)
            except queue.Empty:
                pass
            except Exception as e:
                # Раньше здесь было `except Exception: pass`: любая ошибка
                # матчера/отрисовки молча обрывала обработку голоса, а причина
                # не попадала никуда. Теперь пишем в error.log.
                log_error("_drain_engine", e)
            try:
                self.root.after(100, self._drain_engine)
            except Exception as e:
                log_error("_drain_engine: планирование after", e)

    def _on_voice_status(self, s: str):
        self._update_status(s)

    def _on_speech(self, phrase: str):
        # Вызывается СТРОГО из GUI-потока (через _drain_engine).
        # Любая фраза = человек говорит: обновляем время (подтяжка
        # включается только в настоящей тишине, а не при несхватках).
        self._last_match = time.monotonic()
        self.heard.configure(text=f"🎤 {phrase[-120:]}")
        before = self.matcher.current_index
        new_idx = self.matcher.match_spoken_phrase(phrase)
        if new_idx is not None and new_idx != before:
            self._nomatch = 0
            self._log_voice(phrase, before, new_idx)
            self._paint_progress()
            self._update_status()
            if new_idx in self.pauses and self.playing:
                secs = self.pauses[new_idx]
                self.toggle_play()
                self._update_status(f"Пауза {secs} с...")
                self._cancel_pause()
                self._pause_after_id = self.root.after(secs * 1000, self._resume_after_pause)
            return
        # Не зацепилось: копим серию. После 4 пустых фраз — перезахват:
        # ищем фразу широко вперёд (до 200 слов), чтобы ожить,
        # даже если трекинг отстал на абзац.
        self._nomatch = getattr(self, "_nomatch", 0) + 1
        self._log_voice(phrase, before, None)
        if self._nomatch >= 4:
            found = self.matcher.resync_search(phrase)
            if found is not None and found != before:
                self._nomatch = 0
                self._log_voice(phrase + " [ПЕРЕЗАХВАТ]", before, found)
                self._paint_progress()
                self._update_status("Перезахватил строку ✓ — едем дальше")

    def _cancel_pause(self):
        """Отменить отложенный автозапуск после <!-- pause Ns -->.

        Без этого отложенный колбэк включал чтение невпопад, если за время
        паузы пользователь сам нажал ▶/⏸/↺. Id хранится и отменяется явно.
        """
        pid = getattr(self, "_pause_after_id", None)
        if pid is not None:
            try:
                self.root.after_cancel(pid)
            except Exception as e:
                log_error("_cancel_pause", e)
            self._pause_after_id = None

    def _resume_after_pause(self):
        self._pause_after_id = None
        if not self.playing:
            self.toggle_play()
            self._update_status("Пауза закончилась — читаем")

    # ================= тик скролла: честный темп слов/мин =================
    def _tick(self):
        # Такт 50 мс, но темп считаем по РЕАЛЬНОМУ времени (monotonic dt),
        # а не по константе: если UI подтормозил, слова не «уезжают» быстрее.
        # 30 — еле-еле, 125 — середина (дефолт), 220 — быстро.
        # Пиксели держат текущее слово около 42% высоты (см. _follow).
        # В голосе при молчании совпадений 2.5–8 с — медленная подтяжка
        # (треть темпа, без движения слов): текст не стоит мёртво,
        # а маркер при новом совпадении снова прибивается к правде.
        # После 8 с тишины стоим (человек задумался — не уезжаем).
        # Плюс раз в ~2 с подтверждаем «поверх всех».
        try:
            now = time.monotonic()
            dt = min(0.1, max(0.0, now - getattr(self, "_last_tick", now)))
            self._last_tick = now
            self._tick_n = getattr(self, "_tick_n", 0) + 1
            if self._tick_n % 40 == 0 and self.topmost:
                try:
                    self.root.attributes("-topmost", True)
                except Exception as e:
                    log_error("_tick: подтверждение topmost", e)
            if self.playing and not self.voice_on:
                wpm = max(30, min(220, self.speed.get()))
                self._words_float += wpm / 60.0 * dt
                n = int(self._words_float)
                self._words_float -= n
                if n > 0 and self.matcher.current_index < self.matcher.total_words:
                    self.matcher.advance_by(n)
                    self._paint_progress()
                    self._update_status()
                self._follow_current_word()
            elif self.playing and self.voice_on:
                silent = time.monotonic() - getattr(self, "_last_match", time.monotonic())
                if 2.5 < silent < 8.0:
                    # Подтяжка: очки вниз медленно, слова не трогаем,
                    # привязку не дёргаем (иначе бой с самим собой).
                    wpm = max(30, min(220, self.speed.get())) / 3.0
                    try:
                        frac = float(self.text.yview()[0])
                        step = wpm / 5000.0 * (dt / 0.05)
                        self.text.yview_moveto(min(1.0, frac + step))
                    except Exception as e:
                        log_error("_tick: подтяжка в тишине", e)
                else:
                    self._follow_current_word()
            self.root.after(50, self._tick)
        except Exception as e:
            # Раньше ошибка молча глоталась, а такт уходил на 200 мс:
            # программа «плохо работала» без единой строки в логах.
            log_error("_tick", e)
            try:
                self.root.after(200, self._tick)
            except Exception as e2:
                log_error("_tick: не удалось перепланировать", e2)

    def _follow_current_word(self):
        # Строка чтения ПРИБИТА к центру внимания (~42% высоты): каждый тик
        # мягко тянем вид пропорционально отставанию (без мёртвой зоны).
        # Прошлая версия двигала вид только за пределами широкой полосы —
        # подсветка утекала вниз и читали по нижней строке, не видя вперёд.
        try:
            pos = self._cur_pos
            if not pos:
                return
            box = self.text.bbox(pos)
            if not box:
                self.text.see(pos)
                return
            _, y, _, _ = box
            H = max(1, self.text.winfo_height())
            target = int(H * 0.42)
            first, last = self.text.yview()
            if last - first >= 0.999:
                return
            dh = (y - target) / H
            if abs(dh) * H >= 2:
                self.text.yview_moveto(min(1.0, max(0.0, first + dh * 0.3)))
        except Exception as e:
            log_error("_follow_current_word", e)

    def _update_status(self, msg: str = ""):
        idx, total = self.matcher.current_index, max(1, self.matcher.total_words)
        pct = int(idx / total * 100)
        wpm = ""
        if self.start_time and idx > 0:
            mins = max(1 / 60, (time.time() - self.start_time) / 60)
            wpm = f" · {int(idx / mins)} слов/мин"
        sec = ""
        try:
            secs = getattr(self, "sections", None)
            if secs:
                sec = " · " + secs[self._current_section()][0]
        except Exception as e:
            log_error("_update_status: раздел", e)
        base = f"Слов {idx}/{total} ({pct}%){wpm}{sec}"
        if msg:
            base = msg + " · " + base
        try:
            self.status.configure(text=base)
        except Exception:
            pass

    # ================= разделы (# в тексте) =================
    def _current_section(self) -> int:
        cur = self.matcher.current_index
        idx = 0
        for i, (_, word_idx) in enumerate(getattr(self, "sections", [])):
            if word_idx <= cur:
                idx = i
            else:
                break
        return idx

    def jump_section(self, n: int):
        secs = getattr(self, "sections", [])
        if not secs:
            self._update_status("В тексте нет разделов — добавь строки, начинающиеся с #")
            return
        n = max(0, min(len(secs) - 1, n))
        self.matcher.set_index(secs[n][1])
        self._paint_progress()
        self._update_status(f"Раздел {n + 1}: {secs[n][0]}")
        try:
            self.text.see(self._cur_pos or "1.0")
        except Exception:
            pass

    def next_section(self, step: int):
        self.jump_section(self._current_section() + step)

    # ================= клавиши и выход =================
    def _on_key(self, e):
        if isinstance(e.widget, (tk.Text, tk.Entry, tk.Spinbox)) and e.widget is not self.text:
            return None
        ks = e.keysym or ""
        if ks == "space":
            self.toggle_play()
            return "break"
        if ks == "Escape":
            self.reset()
            return "break"
        if ks == "Home":
            self.reset()
            return "break"
        if ks in ("Prior", "Next"):          # PgUp / PgDn
            self.next_section(-1 if ks == "Prior" else 1)
            return "break"
        if ks in "123456789" and len(ks) == 1:
            self.jump_section(int(ks) - 1)
            return "break"
        ch = (e.char or "").lower()
        if ch in ("v", "м"):
            self.toggle_voice()
        elif ch in ("g", "п"):
            self.toggle_stealth()
        elif ch in ("f", "а"):
            self.toggle_full()
        return None

    def _open_brand(self):
        import webbrowser
        try:
            webbrowser.open("https://югспецсети.рф")
        except Exception:
            pass
        self._update_status("Открываю югспецсети.рф в браузере")

    def _copy_log(self):
        # Собирает всё нужное для отладки в один текст и кладёт в буфер обмена:
        # состояние, последние ошибки, хвост голосового лога, окружение.
        # Андрей жмёт 📋 и вставляет мне в чат — гадать не надо.
        import platform
        parts = ["=== СУФЛЁР: ЛОГ ДЛЯ ОТЛАДКИ ==="]
        try:
            parts.append(f"окно: {self.root.geometry()} | тема: {self.theme_name.get()}")
            parts.append(
                f"темп: {self.speed.get()} | шрифт: {self.font_size.get()} | "
                f"кнопки: {self.btn_size.get()} | прозрачность: {self.win_alpha.get()}")
            parts.append(
                f"читаем: {self.playing} | голос: {self.voice_on} | "
                f"невидимка: {self.stealth_on} | мышь_сквозь: {self.click_through} | "
                f"полоса: {self._bar_mode}")
            parts.append(f"слова: {self.matcher.current_index}/{self.matcher.total_words}")
        except Exception as e:
            parts.append(f"состояние не собралось: {e}")
        try:
            parts.append(f"python: {platform.python_version()} | ос: {platform.system()} {platform.release()}")
        except Exception:
            pass
        try:
            from voice_engine import model_ready, list_microphones
            parts.append(f"модель: {'есть' if model_ready() else 'НЕТ'} | микрофонов: {len(list_microphones())}")
        except Exception as e:
            parts.append(f"движок не опросился: {e}")
        for name in ("error.log", "voice.log"):
            p = HERE / name
            try:
                if p.exists():
                    lines = p.read_text(encoding="utf-8").splitlines()
                    tail = lines[-40:]
                    parts.append(f"--- {name} (последние {len(tail)}) ---")
                    parts.extend(tail)
                else:
                    parts.append(f"--- {name}: нет ---")
            except Exception as e:
                parts.append(f"--- {name}: не прочитался ({e}) ---")
        text = "\n".join(parts)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self._update_status("Лог скопирован — вставь мне в чат (Ctrl+V)")
        except Exception as e:
            self._update_status(f"Буфер недоступен: {e}")

    # ================= настройки: сохранение между запусками =================
    def _schedule_save(self):
        """Отложенная запись конфига: ползунок не переписывает файл на каждый тик."""
        try:
            if self._save_after_id is not None:
                self.root.after_cancel(self._save_after_id)
            self._save_after_id = self.root.after(800, self._save_conf)
        except Exception as e:
            log_error("_schedule_save", e)

    def _save_conf(self):
        self._save_after_id = None
        try:
            self.conf.update({
                "speed": int(self.speed.get()),
                "font_size": int(self.font_size.get()),
                "btn_size": int(self.btn_size.get()),
                "win_alpha": int(self.win_alpha.get()),
                "theme": self.theme_name.get(),
                "autohide": bool(self.autohide.get()),
                "autohide_delay": int(self.autohide_delay.get()),
                "geometry": self.root.geometry(),
            })
            cfg.save_conf(self.conf)
        except Exception as e:
            log_error("_save_conf", e)

    def _on_close(self):
        try:
            self._cancel_pause()
        except Exception as e:
            log_error("_on_close: отмена паузы", e)
        try:
            stealth.unregister_global_hotkey()
        except Exception:
            pass
        try:
            self.engine.stop()
        except Exception:
            pass
        try:
            self._save_conf()
        except Exception as e:
            log_error("_on_close: сохранение настроек", e)
        self.root.destroy()


if __name__ == "__main__":
    import os as _os
    # Абсолютный путь: относительный зависит от текущей папки запуска
    # (из-под start/cwd он иногда вёл мимо — файл не появлялся).
    _pidfile = HERE / "sufler.pid"
    try:
        _pidfile.write_text(str(_os.getpid()), encoding="utf-8")
    except Exception:
        pass
    root = tk.Tk()
    app = SuflerApp(root)
    try:
        root.mainloop()
    finally:
        try:
            _pidfile.unlink(missing_ok=True)
        except Exception:
            pass
