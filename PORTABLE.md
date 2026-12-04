# Портативная версия суфлёра (exe)

## Статус: собрано и проверено 04.12.2026

**`E:\MY-LIFE-SYSTEM\sufler\dist\Sufler\Sufler.exe`** — готовый портативный запуск.
Режим **onedir** (выбран вместо onefile: мгновенный старт, меньше подозрений
у антивируса).

Проверено реальным запуском: процесс жив >7 с, `sufler.pid` создан,
`error.log` **не появился** — ошибок нет. Внутри `_internal\` лежат
`python312.dll`, `tcl86t.dll`/`tk86t.dll`, `onnxruntime.dll`,
`sherpa-onnx-c-api.dll`, `_sherpa_onnx…pyd` и PortAudio DLL — то есть
Python, tkinter и голосовой движок едут с программой.

## Что внутри папки

```
E:\MY-LIFE-SYSTEM\sufler\dist\Sufler\
├── Sufler.exe          ~5 МБ, точка входа (без консоли)
├── _internal\          все библиотеки, ~90 МБ
├── model\              28 МБ, русская модель ASR (НЕ внутри exe)
├── data\               config.json + script.md (создаются при работе)
├── test_text.txt
├── test_voice.wav
├── README_SIMPLE.txt
└── PORTABLE.md
```

**Размер всей папки: 118,6 МБ.** Копируется целиком на флешку и запускается
на другом компьютере без установленного Python.

## Как это работает

- `paths.py` — единая база путей. В обычном режиме это папка с `.py`,
  в `frozen` (exe) — папка рядом с `sys.executable`. Без этого PyInstaller
  искал бы `model/` во временной папке `_MEI…` и не нашёл бы.
- `config.py` — в exe настройки и сценарий пишутся в `data\` рядом с exe,
  а не в `%APPDATA%`, чтобы всё ехало с флешкой. В обычном режиме — как
  раньше, `%APPDATA%\sufler\`.
- `main.py`, `voice_engine.py`, `download_model.py` используют `HERE` из
  `paths.py` вместо `__file__`.
- Невидимка OBS (`WDA_EXCLUDEFROMCAPTURE`) и глобальный F8 работают и в exe —
  это чистый Win32, изменений не требует.

## Пересборка

Из `E:\MY-LIFE-SYSTEM\sufler`:

```
pip install pyinstaller
python build_portable.py
```

Скрипт сам соберёт `dist\Sufler\`, скопирует `model\` и создаст `data\`.
PyInstaller 6.22.3 уже установлен (Python 3.12.10).

## Если понадобится «один файл»

Уберите `--onedir` и поставьте `--onefile` в `build_portable.py`. Получится
один `Sufler.exe` примерно на 120–200 МБ, но первый запуск будет
распаковываться в `%TEMP%` 5–15 с, а Kaspersky чаще ругается на такие сборки.
`model\` всё равно останется рядом с exe.

## Замеченные нюансы

- При сборке PyInstaller пишет предупреждение
  `collect_data_files - skipping … 'sounddevice' as it is not a package` —
  это не ошибка: срабатывает штатный `hook-sounddevice.py`, и PortAudio DLL
  попадают в `_internal\` (проверено).
- При первом запуске exe окно появляется на экране на несколько секунд —
  так и должно быть. Если антивирус всё же заблокирует, добавьте папку
  `dist\Sufler` в исключения.
- Если модель не нашлась, рядом можно запустить `download_model.py`
  обычным Python — он положит файлы в `model\` рядом с exe.

## Альтернатива без сборки

`E:\MY-LIFE-SYSTEM\sufler\run_sufler.bat` (и ярлык на рабочем столе)
запускает ту же программу из исходников, но требует установленного
Python 3.12 и пакетов из `requirements.txt`.
