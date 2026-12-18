# Разработка и сборка

Здесь описаны исходники `main`. Для установки и первого запуска см. [README](../README.md). В [стабильной v0.1.5](https://github.com/twzuka/muzikalniy_vorishka/releases/tag/v0.1.5) используется Tkinter, импорта CSV нет. В `main` значение `__version__` пока тоже равно `0.1.5`. Чтобы различать сборки, сверяйте коммит с тегом.

## Карта проекта

| Путь | Назначение |
| --- | --- |
| `muzikalniy_vorishka/` | Приложение. Терминал в `ui.py`, Qt в `gui/`, адаптеры сервисов в `sources/`, чтение CSV в `track_list.py`. |
| `scripts/` | Установка зависимостей, запуск GUI для сборки и генерация логотипа. |
| [assets/logo/](../assets/logo/README.md) | SVG, PNG и значок Windows. |
| `packaging/` | Сборочные скрипты и проект Inno Setup. Файлы запуска архивов находятся в `portable/`. |
| `requirements.txt`, `requirements/` | Зависимости приложения, для разработки (`dev.txt`) и сборки (`build.txt`). |
| `tests/`, `.github/` | Тесты, автоматические проверки и шаблон описания релиза. |
| `docs/`, [CHANGELOG.md](../CHANGELOG.md) | Инструкции, пример переменных окружения и история изменений. |

Перед отправкой изменений сверьте заголовки коммитов с [правилами и примерами в AGENTS.md](../AGENTS.md).

## Точки входа

Команды ниже выполняйте из корня проекта. После установки активируйте окружение через `.\.venv\Scripts\Activate.ps1` в PowerShell или `source .venv/bin/activate` в Bash.

| Команда | Что происходит |
| --- | --- |
| `python main.py` | Открывает терминальное меню. Так работают и `run.bat` / `run.sh`. Для проверки версии используйте `python main.py --version`. |
| `python -m muzikalniy_vorishka` | Вызывает терминальное меню напрямую через `__main__.py`, без разбора флагов `main.py`. |
| `python main.py --gui` | Запускает окно Qt из исходников. |
| `python scripts/gui_entry.py` | Запускает то же окно. Это вход для отдельной GUI-сборки PyInstaller. |
| `python gui_entry.py` | Сохраняет старую команду из корня. Обёртка передаёт управление `scripts.gui_entry.main`. |

Оба сборочных скрипта используют `main.py` для CLI и `scripts/gui_entry.py` для GUI. В собранном приложении GUI запускает отдельный процесс через `--download-worker`, а оба исполняемых файла поддерживают внутренний вызов `--spotdl`. При запуске из исходников процесс загрузки работает через `python -m muzikalniy_vorishka.gui.download_process`.

## Данные и настройки

- Настройки `config.json` и журнал `downloads.sqlite3` находятся в `%APPDATA%\muzikalniy_vorishka` на Windows и в `~/.config/muzikalniy_vorishka` на Linux и macOS.
- По умолчанию в Windows используется системная папка «Загрузки», включая перенаправленную. На Linux и macOS запуск из исходников создаёт `downloads/` в проекте, а запуск через portable-скрипты использует `data/downloads/` рядом с ними. На Linux и macOS корень данных можно задать через `MUZIKALNIY_VORISHKA_DATA_DIR`. Выбранную папку загрузок можно изменить в настройках.
- [Пример переменных окружения](environment.example) содержит имена для токена Яндекса и прокси. Файл `.env` автоматически не загружается. Токен также читается из `~/.muzikalniy_vorishka_token` или `~/.ym_token` и хранится открытым текстом.
- Диагностика сети и версии инструментов доступны в настройках терминала. Если загрузчик не смог подтвердить совпадение или наличие файла, проверьте результат вручную.

## Тесты

Для тестов Qt на Ubuntu в CI установлены `libegl1`, `libopengl0` и `libxkbcommon0`. Тесты окна по умолчанию используют режим `offscreen`.

```sh
python -m pip install -r requirements/dev.txt
python -m pytest -q -m "not live and not integration"
python -m pytest -q -m stress
```

Первая команда pytest уже включает стресс-тесты. Вторая повторяет их отдельно. [CI](../.github/workflows/ci.yml) проверяет Python 3.10–3.14 на Ubuntu с фильтром `not live`. Интеграционные тесты пропускаются без `MUSIC_INTEGRATION=1`. Для проверок внешних сервисов нужны сеть и, для Яндекса, действующий токен.

## Локальная сборка

Выполняйте сборку на целевой системе с активным окружением. В CI используется Python 3.12. Скрипты устанавливают зависимости и **удаляют прежние каталоги `build/` и `dist/`**. Сохраните нужные файлы заранее.

### Windows

```powershell
.\packaging\build_windows.ps1 -SkipInstaller
```

Результат — `dist\muzikalniy_vorishka-portable.zip`. Чтобы также получить `dist\installer\muzikalniy_vorishka-setup.exe`, установите Inno Setup, добавьте `ISCC.exe` в `PATH` и запустите скрипт без `-SkipInstaller`. Параметр `-IncludeFfmpeg` добавляет найденный в `PATH` исполняемый файл ffmpeg.

### Linux и macOS

Выполните одну команду для своей платформы. Аргументы задают имя архива, кросс-компиляции нет.

```sh
# Linux x64
bash packaging/build_unix.sh linux x64 local
# macOS Apple Silicon
bash packaging/build_unix.sh macos arm64 local
```

Архивы имеют вид `dist/muzikalniy_vorishka-local-<платформа>-<архитектура>.tar.gz`. Для проверки распакуйте архив и запустите `./run_portable.sh --version` и `./run_portable_gui.sh`. В Windows используйте `run_portable.bat` и `run_portable_gui.bat`. Оба каталога приложения должны остаться рядом со скриптами.

Локальная сборка ничего не публикует. [Процесс выпуска](../.github/workflows/release.yml) запускается при отправке тега вида `v*.*.*` и требует файл `.github/release-notes/vX.Y.Z.md` с русским описанием по [шаблону](../.github/release-notes/TEMPLATE.md).
