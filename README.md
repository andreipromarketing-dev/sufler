# Суфлёр · ЮСС

Телесуфлёр для Windows: текст едет **за вашей речью**, а окно **не попадает в запись экрана** (OBS, Zoom, Teams). Без браузера, без подписок, без интернета во время работы.

Репозиторий: **https://github.com/andreipromarketing-dev/sufler** · Лицензия [MIT](LICENSE)

---

## Главное

- **Офлайн-распознавание русской речи по словам.** Не просто датчик громкости: `sherpa-onnx` (Zipformer Small RU) превращает звук в текст, а нечёткий матчер (Левенштейн, русский нормалайзер, стоп-слова) ведёт подсветку по словам сценария. Интернет нужен только один раз — чтобы скачать модель (~28 МБ).
- **Невидимка для записи.** `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` — вы видите окно, а в записи экрана его нет. Плюс «мышь сквозь окно» и глобальная клавиша F8 для возврата.
- **Портативная версия.** Готовый `Sufler.exe` в [Releases](https://github.com/andreipromarketing-dev/sufler/releases) — папку можно носить на флешке, Python не нужен.

## Возможности

| | |
|---|---|
| Управление | Пробел — читать/пауза, Esc/Home — в начало, ←/→ — шаг по слову |
| Разделы | Строки `#` становятся главами: PgUp/PgDn, 1–9, текущий раздел в статусе |
| Голос | V — включить слежение; перезахват при отставании, подтяжка в тишине |
| Темп | 30–220 слов/мин, считается по `time.monotonic()` — честно |
| Вид | 4 темы, шрифт 16–60, прозрачность 40–100, полоса под камеру, весь экран |
| Паузы | `<!-- pause Ns -->` прямо в тексте, с корректной отменой |
| Настройки | Тема, шрифт, темп, геометрия окна и сам сценарий сохраняются между запусками |
| Диагностика | `error.log` с трассировками, ротация instead of удаления, 29 автотестов |

Полная таблица функций с статусами — [`FEATURES.md`](FEATURES.md). Краткая инструкция простым языком — [`README_SIMPLE.txt`](README_SIMPLE.txt).

## Быстрый старт

### Вариант 1 — портативный exe (рекомендуется)

Скачайте архив из [последнего релиза](https://github.com/andreipromarketing-dev/sufler/releases/latest), распакуйте и запустите `Sufler.exe`. Внутри уже есть Python, tkinter, ONNX Runtime, sherpa-onnx и PortAudio. Модель лежит рядом в `model\`.

Подробности: [`PORTABLE.md`](PORTABLE.md).

### Вариант 2 — из исходников

Нужны Python 3.12+ и пакеты из `requirements.txt`:

```
pip install -r requirements.txt
python download_model.py
python main.py
```

Или просто двойной клик по `run_sufler.bat` — он сам проверит зависимости, докачает модель и откроет окно.

## Структура

```
main.py              UI на tkinter, таймер, хоткеи, Win32-интеграция
voice_engine.py      микрофон + sherpa-onnx, очередь событий в Tk
word_matcher.py      пословное нечёткое сопоставление
stealth.py           WDA_EXCLUDEFROMCAPTURE, click-through, глобальный F8
config.py            настройки и сценарий, валидация, атомарная запись
paths.py             база путей: из .py или рядом с exe
sections / паузы     в main.py и config.py
download_model.py    загрузка русской модели с Hugging Face
build_portable.py    сборка портативной версии (PyInstaller onedir)
tests/               29 pytest-тестов
CONTINUITY.md        леджер проекта (цели, решения, состояние)
```

## Проверки

```
python -m pytest tests -q     # 29 passed
python -m py_compile main.py config.py paths.py word_matcher.py voice_engine.py stealth.py download_model.py
```

## Портативная сборка

```
pip install pyinstaller
python build_portable.py
```

Результат — `dist\Sufler\` (~119 МБ): `Sufler.exe`, `_internal\`, `model\`, `data\`. onedir выбран вместо onefile: мгновенный старт и меньше ложных срабатываний антивируса.

## Откуда взято

| Источник | Что использовано | Лицензия |
|---|---|---|
| `muqo16/ghost-prompter` | идея `voice_engine` / `word_matcher` / `stealth` | MIT |
| `martinwoodward/WinPrompter` | нечёткое сравнение (Левенштейн) | MIT |
| `jleiva831/mirada` | идеи `config.py`, секций, монотонного таймера, геометрии нотча | MIT |
| `csukuangfj/sherpa-onnx-streaming-zipformer-small-ru` | русская модель ASR | Apache-2.0 |

Своё: русский нормалайзер и стоп-слова, интерфейс на tkinter без Qt, невидимка для Windows, качалка модели с HF-зеркала, батники, портативная сборка, тесты.

## Леджер

`CONTINUITY.md` в корне — канонический briefing проекта: цели, ограничения, ключевые решения, состояние Done/Now/Next и рабочие пути. GitHub-репозиторий указан там явно.
