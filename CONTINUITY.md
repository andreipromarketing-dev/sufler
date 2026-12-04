# Continuity Ledger

## Goal (incl. success criteria):
Рабочий телесуфлёр для Windows с офлайн-распознаванием русской речи и скрытием окна из записи экрана. Успех = стабильный запуск (исходники и портативный exe), настройки сохраняются, сбои видны в `error.log`, тесты зелёные, код и релиз опубликованы на GitHub.

## Constraints/Assumptions:
- **GitHub: https://github.com/andreipromarketing-dev/sufler** (аккаунт `andreipromarketing-dev`, ветка `main`, НЕ `Concreator`). Релиз `v1.0.0` с портативным архивом.
- Локально проект живёт в `E:\MY-LIFE-SYSTEM\sufler\` (перенесён 04.12.2026 из `E:\Instal\voicebox\sufler`).
- Ярлык на рабочем столе: `C:\Users\Andrew\Desktop\run_sufler.bat - ярлык.lnk` → `E:\MY-LIFE-SYSTEM\sufler\run_sufler.bat`.
- Windows 10/11, Python 3.12, tkinter (не Qt). Голос — `sherpa-onnx` + `sounddevice` + `numpy`.
- Модель ASR (~28 МБ) в репозиторий НЕ коммитится: скачивается `download_model.py` с Hugging Face.
- Сборка `dist/` (~119 МБ) в репозиторий НЕ коммитится: публикуется ассетом релиза.
- Отвечать и документировать по-русски.

## Key decisions:
- **Свой суфлёр не удалять, `jleiva831/mirada` не ставить как замену.** У Mirada голос — только громкость, и нет скрытия окна из захвата; у нас есть ASR по словам и `WDA_EXCLUDEFROMCAPTURE`. Взали из Mirada архитектурные идеи: `config.py` (валидация + атомарная запись), секции `#`, `time.monotonic()` вместо `after(50)`, геометрию нотча в процентах, тестовую дисциплину.
- **Портативная версия — onedir, не onefile.** Мгновенный старт, меньше ложных срабатываний антивируса. Модель лежит рядом с exe, а не внутри.
- **Все внешние файлы считаются через `paths.py`** (`sys.executable` в frozen-режиме), иначе PyInstaller искал бы `model/` в `_MEI…`.
- **Ошибки не глотаются.** `_tick`, `_drain_engine`, `_paint_progress` пишут в `error.log` через `log_error()`; лог ротируется, а не удаляется при старте.
- MIT. Сторонние идеи и модель перечислены в `README.md` с указанием лицензий.

## State:
### Done:
- Перенос проекта в `E:\MY-LIFE-SYSTEM\sufler\`, обновление ярлыка на рабочем столе.
- Этап 0 (диагностика): `log_error`, ротация `error.log`, `after_cancel` пауз, первые тесты.
- Этап 1: `config.py` (настройки + сценарий), честный темп, разделы `#` (PgUp/PgDn, 1–9, Home), полоса под камеру в %, обновлённая справка.
- `paths.py` + поддержка frozen-режима, `build_portable.py`, `PORTABLE.md`.
- PyInstaller 6.22.3, сборка onedir `dist\Sufler\Sufler.exe` (всего 118,6 МБ), реальный запуск проверен.
- При первом запуске exe найден и исправлен баг `_paint_progress` до `_render_all` (`AttributeError: _painted_until`), добавлен регрессионный тест.
- **29 pytest-тестов, `py_compile` — 0.**
- Репозиторий `https://github.com/andreipromarketing-dev/sufler` создан (аккаунт `andreipromarketing-dev`, НЕ `Concreator`). Пуш: `a02a8eb` (28 файлов) + `cd14247` (RELEASE_NOTES.md), ветка `main`.
- Релиз **`v1.0.0`** опубликован: https://github.com/andreipromarketing-dev/sufler/releases/tag/v1.0.0 — ассет `Sufler-portable-v1.0.0.zip` (58,3 МБ, 1123 файла), подробные заметки о проделанной работе в теле релиза и в `RELEASE_NOTES.md`.
- Добавлены `.gitignore`, `README.md`, `LICENSE` (MIT), `CONTINUITY.md` с явным указанием GitHub-репозитория. Модель ASR и `dist/` в git не коммитятся.

### Now:
- Активных задач нет. Проект готов к использованию и дальнейшим правкам.

### Next:
- По желанию: переключить ярлык на рабочем столе с `run_sufler.bat` на `Sufler.exe`.
- Возможные улучшения: калибровка шума (из `mirada/audio.py`), пульт с телефона (`remote.py`), CI через GitHub Actions.

## Open questions (UNCONFIRMED if needed):
- Поведение exe на другом компьютере без Python не проверялось (на текущем хосте проверено).
- Реакция Kaspersky на портативную сборку на другой машине не проверялась.

## Working set (files/ids/commands):
- `https://github.com/andreipromarketing-dev/sufler` — репозиторий, ветка `main`
- `https://github.com/andreipromarketing-dev/sufler/releases/tag/v1.0.0` — релиз с portable-архивом
- `E:\MY-LIFE-SYSTEM\sufler\dist\Sufler\Sufler.exe` — портативный exe
- `E:\MY-LIFE-SYSTEM\sufler\CONTINUITY.md` — этот леджер
- `cd E:\MY-LIFE-SYSTEM\sufler` → `python -m pytest tests -q`, `python build_portable.py`
- `E:\MY-LIFE-SYSTEM\sufler\_backup-20261204\` и `_backup-etap1-20261204\` — локальные бэкапы (в git не коммитятся)
- `E:\MY-LIFE-SYSTEM\REZERVOPENKOD\sufler-review\REVIEW.md` — внешнее код-ревью против Mirada
