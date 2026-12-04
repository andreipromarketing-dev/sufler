"""
Голосовой движок: слушает микрофон и отдаёт распознанные слова.
Движок — sherpa-onnx, стриминговая модель Zipformer Small Russian (офлайн).
Простыми словами:
- sounddevice забирает звук кусками по 50 мс,
- нейросеть на ноутбуке превращает звук в текст (интернет не нужен),
- текст отдаём наружу через on_text("привет как дела").
Модель: папка model/ рядом с программой (encoder.int8.onnx, decoder.onnx,
joiner.int8.onnx, tokens.txt). Качается скриптом download_model.py
с зеркала HuggingFace (alphacephon.ai из РФ часто не резолвится).
"""

import queue
import threading
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from paths import HERE

MODEL_DIR = HERE / "model"

try:
    import sounddevice as sd
except Exception as e:
    sd = None
    _SD_ERR = e
else:
    _SD_ERR = None

try:
    import sherpa_onnx
except Exception as e:
    sherpa_onnx = None
    _SHERPA_ERR = e
else:
    _SHERPA_ERR = None

try:
    import numpy as np
except Exception as e:
    np = None
    _NP_ERR = e
else:
    _NP_ERR = None


def _pick(*names: str) -> Optional[Path]:
    for n in names:
        p = MODEL_DIR / n
        if p.exists() and p.stat().st_size > 0:
            return p
    return None


def model_ready() -> bool:
    return bool(
        _pick("encoder.int8.onnx", "encoder.onnx")
        and _pick("decoder.onnx")
        and _pick("joiner.int8.onnx", "joiner.onnx")
        and _pick("tokens.txt")
    )


def missing_reason() -> str:
    if sherpa_onnx is None:
        return f"Не стоит пакет sherpa-onnx ({_SHERPA_ERR}). Запусти run_sufler.bat — он доустановит."
    if sd is None:
        return f"Не стоит пакет sounddevice ({_SD_ERR}). Запусти run_sufler.bat."
    if np is None:
        return f"Не стоит пакет numpy ({_NP_ERR}). Запусти run_sufler.bat."
    if not model_ready():
        return (
            "Нет русской модели в папке model/.\n"
            "Запусти: python download_model.py (скачает ~30 МБ с HuggingFace)."
        )
    return ""


def list_microphones() -> List[Tuple[int, str]]:
    if sd is None:
        return []
    try:
        out = []
        for i, dev in enumerate(sd.query_devices()):
            if dev.get("max_input_channels", 0) > 0:
                out.append((i, str(dev.get("name", f"Mic {i}"))))
        return out
    except Exception:
        return []


class VoiceEngine:
    def __init__(self, on_text: Optional[Callable[[str], None]] = None,
                 on_status: Optional[Callable[[str], None]] = None,
                 mic_index: Optional[int] = None,
                 sample_rate: int = 16000):
        self.on_text = on_text or (lambda s: None)
        self.on_status = on_status or (lambda s: None)
        self.mic_index = mic_index
        self.sample_rate = sample_rate
        self._running = False
        self._paused = False
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._q: "queue.Queue" = queue.Queue(maxsize=24)
        self._recognizer = None
        self._need_reset = False  # GUI просит свежий стрим (новый текст)
        self._prev_words: list = []  # слова прошлого опроса (фильтр стабильности)
        self._emitted_len = 0        # сколько слов префикса уже отдано наружу
        # События для GUI: поток микрофона в Tk лезть НЕ МОЖЕТ
        # (Tk однопоточен — прямые вызовы вешают интерфейс насмерть).
        # Поток только кладёт сюда кортежи, GUI забирает их своим циклом.
        self.events: "queue.Queue" = queue.Queue()

    def reset_context(self):
        """Сбросить накопленную речь: очередь + свежий стрим при первой возможности.
        Зовётся из GUI-потока на паузе/старте, чтобы после паузы суфлёр
        не получал гору старых слов и не вис. Потокобезопасно через флаг."""
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass
        self._need_reset = True

    def start(self) -> bool:
        reason = missing_reason()
        if reason:
            self.on_status("Голос недоступен: " + reason.splitlines()[0])
            return False
        if self._running:
            return True
        self._running = True
        self._paused = False
        self._stop.clear()
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()
        return True

    def pause(self):
        # Пауза НЕ сбрасывает стрим: очередь чистим (старья не будет),
        # а контекст распознавания живёт — после resume продолжим
        # с того же места, без потери слов.
        self._paused = True
        try:
            while True:
                self._q.get_nowait()
        except queue.Empty:
            pass

    def resume(self):
        self._paused = False

    def stop(self):
        self._running = False
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None

    def _callback(self, indata, frames, time_info, status):
        if self._running and not self._paused:
            try:
                self._q.put_nowait(bytes(indata))
            except queue.Full:
                try:
                    self._q.get_nowait()
                    self._q.put_nowait(bytes(indata))
                except queue.Empty:
                    pass

    def _stable_delta(self, text: str) -> str:
        """Пословный фильтр стабильности: отдаёт слова, пережившие 1 опрос.
        Прошлая версия ждала повтора ВСЕЙ фразы целиком — при слитной речи
        текст меняется каждый опрос, повтора не было, и маркер отставал
        на предложение. Здесь хвост может мерцать, а устоявшийся префикс
        уходит наружу сразу (задержка ~50 мс)."""
        cur = text.split()
        prev = self._prev_words
        k = 0
        for a, b in zip(cur, prev):
            if a == b:
                k += 1
            else:
                break
        if k < self._emitted_len:
            # Модель переписала уже отданное — перепривязываемся,
            # курсор назад не едет (матчер идёт только вперёд).
            self._emitted_len = k
            self._prev_words = cur
            return ""
        out = cur[self._emitted_len:k]
        self._emitted_len = k
        self._prev_words = cur
        return " ".join(out)

    def _reset_stream_state(self):
        self._prev_words = []
        self._emitted_len = 0

    def _emit(self, kind: str, payload: str):
        try:
            self.events.put_nowait((kind, payload))
        except queue.Full:
            pass

    def _result_text(self, stream) -> str:
        # В sherpa-onnx 1.13 get_result возвращает обычную строку,
        # в более старых — объект с полем .text. Поддерживаем оба.
        try:
            res = self._recognizer.get_result(stream)
        except Exception:
            return ""
        if isinstance(res, str):
            return res
        return str(getattr(res, "text", res or ""))

    def _build_recognizer(self):
        enc = _pick("encoder.int8.onnx", "encoder.onnx")
        dec = _pick("decoder.onnx")
        joi = _pick("joiner.int8.onnx", "joiner.onnx")
        tok = _pick("tokens.txt")
        rec = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(tok),
            encoder=str(enc),
            decoder=str(dec),
            joiner=str(joi),
            num_threads=2,
            sample_rate=self.sample_rate,
            feature_dim=80,
            decoding_method="greedy_search",
            debug=False,
            provider="cpu",
        )
        return rec

    def _worker(self):
        # ВАЖНО: из этого потока ЗАПРЕЩЕНЫ прямые вызовы Tk и колбэков GUI
        # (виснет весь интерфейс). Только self._emit в очередь events.
        try:
            self._emit("status", "Готовлю русскую модель...")
            self._recognizer = self._build_recognizer()
            stream = self._recognizer.create_stream()
            self._emit("status", "Слушаю микрофон...")
            self._reset_stream_state()
            words_since_reset = 0
            last_emit_time = time.time()
            # Куски по 50 мс (800 сэмплов при 16 кГц)
            with sd.RawInputStream(samplerate=self.sample_rate, blocksize=800,
                                   device=self.mic_index, dtype="int16",
                                   channels=1, callback=self._callback):
                while self._running and not self._stop.is_set():
                    # Свежий стрим: по просьбе GUI, при переполнении (>60 слов)
                    # или после 3 с тишины (дешево и без потерь — сказано ничего).
                    # Тишину НЕ считаем, если стрим и так пустой.
                    silent = (time.time() - last_emit_time) > 3.0
                    if self._need_reset or words_since_reset > 60 or (silent and words_since_reset > 0):
                        stream = self._recognizer.create_stream()
                        self._reset_stream_state()
                        words_since_reset = 0
                        self._need_reset = False
                        last_emit_time = time.time()
                    try:
                        data = self._q.get(timeout=0.2)
                    except queue.Empty:
                        continue
                    if self._paused or not self._running:
                        continue
                    samples = np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0
                    stream.accept_waveform(self.sample_rate, samples)
                    while self._recognizer.is_ready(stream):
                        self._recognizer.decode_stream(stream)
                    text = self._result_text(stream).strip()
                    if not text:
                        continue
                    new_part = self._stable_delta(text)
                    if new_part:
                        words_since_reset += len(new_part.split())
                        last_emit_time = time.time()
                        self._emit("text", new_part)
        except Exception as e:
            self._emit("status", f"Микрофон не запустился: {e}")
            self._running = False
