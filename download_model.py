"""
Качалка русской голосовой модели (офлайн, один раз).
Откуда: зеркало HuggingFace (работает из РФ), репозиторий
csukuangfj/sherpa-onnx-streaming-zipformer-small-ru-vosk-int8-2025-08-16 (~30 МБ).
Что качаем: encoder.int8.onnx, decoder.onnx, joiner.int8.onnx, tokens.txt
Куда: папка model/ рядом с этим скриптом.
Плюс маленький тестовый wav для проверки без микрофона.
Запуск: python download_model.py
"""
import sys
import urllib.request
from pathlib import Path

from paths import HERE

MODEL_DIR = HERE / "model"

BASE = "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-small-ru-vosk-int8-2025-08-16/resolve/main"
FILES = ["encoder.int8.onnx", "decoder.onnx", "joiner.int8.onnx", "tokens.txt"]
TEST_WAV = "https://huggingface.co/csukuangfj/sherpa-onnx-streaming-zipformer-small-ru-vosk-2025-08-16/resolve/main/test_wavs/0.wav"


def download(url: str, dest: Path) -> bool:
    if dest.exists() and dest.stat().st_size > 1024:
        print(f"  уже есть: {dest.name} ({dest.stat().st_size // 1024} КБ) — пропускаю")
        return True
    print(f"  качаю {dest.name} ...", flush=True)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "sufler/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
            total = int(r.headers.get("Content-Length", 0))
            done = 0
            while True:
                chunk = r.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r    {done // 1024} / {total // 1024} КБ", end="", flush=True)
            print()
        if dest.stat().st_size < 1024:
            print(f"  ОШИБКА: {dest.name} скачался битым ({dest.stat().st_size} байт), удаляю")
            dest.unlink(missing_ok=True)
            return False
        print(f"  готово: {dest.name}")
        return True
    except Exception as e:
        print(f"  ОШИБКА {dest.name}: {e}")
        if dest.exists():
            dest.unlink(missing_ok=True)
        return False


def main() -> int:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    print("Качаю русскую модель в", MODEL_DIR)
    ok = True
    for name in FILES:
        ok = download(f"{BASE}/{name}", MODEL_DIR / name) and ok
    print("Тестовый звук для проверки без микрофона:")
    ok = download(TEST_WAV, HERE / "test_voice.wav") and ok
    if ok:
        print("\nВСЁ ГОТОВО. В программе жми «Голос» и говори.")
        return 0
    print("\nЧто-то не скачалось — проверь интернет и запусти ещё раз.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
