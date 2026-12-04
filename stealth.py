"""
Невидимка для Windows: окно видно тебе, но его нет в записи OBS/Zoom/Teams.
Основано на muqo16/ghost-prompter stealth.py (MIT):
используется штатный Windows API SetWindowDisplayAffinity.
Простыми словами:
- WDA_EXCLUDEFROMCAPTURE = "не отдавать это окно в захват экрана".
- Click-through = "мышь проходит сквозь окно к тому, что под ним".
Работает на Windows 10 (2004+) и Windows 11.
"""

import sys
import ctypes
from ctypes import wintypes

WDA_NONE = 0x00000000
WDA_MONITOR = 0x00000001
WDA_EXCLUDEFROMCAPTURE = 0x00000011

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000

user32 = None
_get_long = None
_set_long = None
last_error = 0  # код последней ошибки Windows (для честного диалога)

if sys.platform == "win32":
    try:
        import ctypes as _ct
        from ctypes import wintypes as _wt
        _user32 = _ct.windll.user32
        _user32.GetParent.argtypes = [_wt.HWND]
        _user32.GetParent.restype = _wt.HWND
    except Exception:
        pass


def get_toplevel_hwnd(winfo_id: int) -> int:
    """Настоящий HWND верхнего окна по winfo_id.
    Tk отдаёт дескриптор ДОЧЕРНЕГО окна — SetWindowDisplayAffinity
    на нём отвечал 87/37 и «ничего не происходило». Идём вверх
    по GetParent до корня (совпадает с FindWindow по заголовку)."""
    hwnd = 0
    try:
        hwnd = int(winfo_id or 0)
    except Exception:
        return 0
    if not hwnd or user32 is None:
        return hwnd
    try:
        for _ in range(8):
            parent = user32.GetParent(hwnd)
            if not parent:
                break
            hwnd = int(parent)
    except Exception:
        pass
    return hwnd

if sys.platform == "win32":
    try:
        user32 = ctypes.windll.user32
        user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
        if hasattr(user32, "GetWindowLongPtrW"):
            user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
            user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            user32.SetWindowLongPtrW.restype = ctypes.c_ssize_t
            _get_long = user32.GetWindowLongPtrW
            _set_long = user32.SetWindowLongPtrW
        else:
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongW.restype = wintypes.LONG
            user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
            user32.SetWindowLongW.restype = wintypes.LONG
            _get_long = user32.GetWindowLongW
            _set_long = user32.SetWindowLongW
    except Exception as e:
        print(f"[stealth] Win32 init: {e}")


def is_stealth_supported() -> bool:
    return user32 is not None and hasattr(user32, "SetWindowDisplayAffinity")


def set_stealth_mode(hwnd: int, enable: bool = True) -> bool:
    global last_error
    last_error = 0
    if not is_stealth_supported() or not hwnd:
        return False
    try:
        import ctypes as _ct
        _k32 = _ct.windll.kernel32
        if enable:
            ok = user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
            if not ok:
                ok = user32.SetWindowDisplayAffinity(hwnd, WDA_MONITOR)
            if not ok:
                last_error = _k32.GetLastError()
            return bool(ok)
        ok = user32.SetWindowDisplayAffinity(hwnd, WDA_NONE)
        if not ok:
            last_error = _k32.GetLastError()
        return bool(ok)
    except Exception as e:
        print(f"[stealth] display affinity: {e}")
        return False


def set_click_through(hwnd: int, enable: bool = True) -> bool:
    if user32 is None or not hwnd or _get_long is None:
        return False
    try:
        style = _get_long(hwnd, GWL_EXSTYLE)
        new_style = (style | WS_EX_TRANSPARENT | WS_EX_LAYERED) if enable else (style & ~WS_EX_TRANSPARENT)
        _set_long(hwnd, GWL_EXSTYLE, new_style)
        return True
    except Exception as e:
        print(f"[stealth] click-through: {e}")
        return False


# ---------- глобальная горячая клавиша (выход из "мыши сквозь") ----------
# Проблема: когда клики проходят сквозь окно, фокус уходит другому
# приложению и обычный бинд Tk (F8) мёртв — выйти было нельзя, приходилось
# убивать программу. Лечим системным RegisterHotKey: ловит клавишу
# вообще без фокуса, в отдельном потоке со своим message loop.
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
_hotkey_thread = None
_hotkey_tid = None
_hotkey_stop = None


def register_global_hotkey(vk_code: int, callback) -> bool:
    """Ловить клавишу глобально. callback зовётся из фонового потока —
    в Tk дёргать только через root.after!
    Возвращает РЕАЛЬНЫЙ статус (ждём ответ потока до 1.5 с):
    False — клавиша уже занята другой программой."""
    global _hotkey_thread, _hotkey_tid, _hotkey_stop
    unregister_global_hotkey()
    if user32 is None:
        return False
    try:
        import threading
        _hotkey_stop = threading.Event()
        registered = threading.Event()
        ok_box = [False]

        def _loop():
            global _hotkey_tid
            try:
                u32 = ctypes.windll.user32
                _hotkey_tid = ctypes.windll.kernel32.GetCurrentThreadId()
                ok_box[0] = bool(u32.RegisterHotKey(None, 1, 0, vk_code))
                registered.set()
                if not ok_box[0]:
                    return
                try:
                    msg = wintypes.MSG()
                    while not _hotkey_stop.is_set():
                        ret = u32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                        if ret <= 0:
                            break
                        if msg.message == WM_HOTKEY:
                            try:
                                callback()
                            except Exception:
                                pass
                finally:
                    u32.UnregisterHotKey(None, 1)
            except Exception as e:
                print(f"[stealth] hotkey loop: {e}")
                registered.set()

        _hotkey_thread = threading.Thread(target=_loop, daemon=True)
        _hotkey_thread.start()
        registered.wait(timeout=1.5)
        return ok_box[0]
    except Exception as e:
        print(f"[stealth] hotkey register: {e}")
        return False


def unregister_global_hotkey():
    """Снять глобальную клавишу и остановить поток."""
    global _hotkey_thread, _hotkey_tid, _hotkey_stop
    try:
        if _hotkey_stop is not None:
            _hotkey_stop.set()
        if _hotkey_tid and user32 is not None:
            user32.PostThreadMessageW(_hotkey_tid, WM_QUIT, 0, 0)
        if _hotkey_thread and _hotkey_thread.is_alive():
            _hotkey_thread.join(timeout=1.0)
    except Exception:
        pass
    finally:
        _hotkey_thread = None
        _hotkey_tid = None
        _hotkey_stop = None
