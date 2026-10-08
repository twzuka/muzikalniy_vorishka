# muzikalniy_vorishka

[![Release](https://img.shields.io/badge/release-v0.2.0-a855f7)](https://github.com/twzuka/muzikalniy_vorishka/releases/tag/v0.2.0)
[![CI](https://github.com/twzuka/muzikalniy_vorishka/actions/workflows/ci.yml/badge.svg)](https://github.com/twzuka/muzikalniy_vorishka/actions/workflows/ci.yml)

## Русский

`muzikalniy_vorishka` — приложение для загрузки аудио из Яндекс Музыки, Spotify и SoundCloud. Проект предоставляет терминальный интерфейс, дополнительный оконный режим и готовые Windows-пакеты.

Используйте программу только в соответствии с законодательством, условиями соответствующих сервисов и правами правообладателей.

### Возможности

- Яндекс Музыка: OAuth-вход, треки, поиск, альбомы, плейлисты и «Мне нравится».
- Spotify: загрузка через `spotdl`; аудио подбирается внешним сервисом, используемым `spotdl`.
- SoundCloud: загрузка через `yt-dlp`.
- Форматы: MP3, M4A/AAC и Opus — в зависимости от источника и наличия `ffmpeg`.
- Повторные попытки при временных сетевых ошибках.
- Атомарное сохранение через временные `.part`-файлы.
- Проверка фактически созданных аудиофайлов вместо доверия одному коду выхода внешней программы.
- SQLite-журнал и возобновление массовых загрузок Яндекс Музыки.
- Автоматическое открытие папки назначения после успешной загрузки.
- Диагностика DNS/HTTP для основных внешних сервисов.
- Проверка версий Python, `ffmpeg`, `spotdl` и `yt-dlp`.
- Адаптивный терминальный интерфейс.
- Дополнительный GUI-режим на базе Tkinter.

### Установка для обычных пользователей Windows

Рекомендуемый вариант — скачать Windows Installer или portable ZIP из раздела Releases. Для готовых пакетов Python устанавливать не требуется.

**Installer**

1. Запустите `muzikalniy_vorishka-setup.exe`.
2. При необходимости создайте ярлык на рабочем столе.
3. Запустите приложение из меню «Пуск» или с рабочего стола.

**Portable ZIP**

1. Распакуйте архив в удобную папку.
2. Запустите оконную версию:

   ```powershell
   .\run_portable_gui.bat
   ```

3. Для терминальной версии:

   ```powershell
   .\run_portable.bat
   ```

Portable-версия хранит загрузки, журнал и настройки в папке `data` рядом с приложением. Установленная версия использует `%LOCALAPPDATA%\muzikalniy_vorishka`.

Поддерживаемая платформа для готовых Windows-пакетов: Windows 10/11 x64.
ARM64 и старые версии Windows не входят в гарантированный набор проверки.

### Запуск из исходников

Требования:

- Python 3.10 или новее;
- `ffmpeg` для конвертации и части функций Spotify/SoundCloud;
- доступ к сети для внешних сервисов.

#### Windows

```powershell
git clone https://github.com/twzuka/muzikalniy_vorishka.git
cd muzikalniy_vorishka
.\install.bat
.\run.bat
```

При необходимости `ffmpeg` можно установить через:

```powershell
winget install Gyan.FFmpeg
```

#### Linux/macOS

```bash
git clone https://github.com/twzuka/muzikalniy_vorishka.git
cd muzikalniy_vorishka
chmod +x install.sh run.sh
./install.sh
./run.sh
```

Примеры установки `ffmpeg`:

```bash
# Debian/Ubuntu
sudo apt install ffmpeg

# macOS
brew install ffmpeg
```

#### Ручная установка

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux/macOS
source .venv/bin/activate

python -m pip install -r requirements.txt
python main.py
```

### Режимы запуска

Терминальный интерфейс:

```powershell
python main.py
```

Оконный интерфейс:

```powershell
python main.py --gui
```

Диагностический режим:

```powershell
python main.py --debug
```

Проверка версии и справка:

```powershell
python main.py --version
python main.py --help
```

Если необязательный внешний инструмент не установлен, соответствующий раздел сообщит об этом, а остальные источники продолжат работать.

### Яндекс Музыка

Войдите через пункт **Войти в аккаунт (OAuth)**. Токен сохраняется в пользовательской папке и не помещается в репозиторий.

Поддерживаемые источники токена:

- `config/yandex_music.token` inside the application data directory;
- legacy `~/.muzikalniy_vorishka_token` and `~/.ym_token`;
- `MUZIKALNIY_VORISHKA_TOKEN`;
- `YANDEX_MUSIC_TOKEN`.

Полный доступ к контенту зависит от прав аккаунта и условий Яндекс Музыки.

### VPN и прокси

Отдельной настройки прокси в интерфейсе нет. Для явного прокси используйте переменную окружения:

```powershell
$env:MUZIKALNIY_VORISHKA_PROXY = "socks5://127.0.0.1:10808"
.\run.bat
```

Также поддерживаются `YANDEX_MUSIC_PROXY`, `HTTP_PROXY`, `HTTPS_PROXY` и `ALL_PROXY`.

При использовании обычного системного VPN эти переменные задавать не следует: лишний прокси может конфликтовать с маршрутизацией VPN. Проверка DNS/HTTP доступна в меню **Настройки → Проверить сеть и VPN**.

### Данные приложения

| Режим | Настройки и журнал | Загрузки |
|---|---|---|
| Исходники | пользовательский конфиг или папка проекта | `downloads/` |
| Portable | `data/` рядом с приложением | `data/downloads/` |
| Установка Windows | `%LOCALAPPDATA%\muzikalniy_vorishka` | `%LOCALAPPDATA%\muzikalniy_vorishka\downloads` |

Массовые загрузки Яндекс Музыки записываются в SQLite-журнал. При повторном запуске уже завершённые элементы пропускаются только при наличии корректного файла; удалённые или незавершённые файлы скачиваются повторно.

### Тестирование

Обычные проверки без внешней сети:

```powershell
python -m pytest -q -m "not live and not integration"
```

Стресс-тесты:

```powershell
python -m pytest -q -m stress
```

Полный локальный набор:

```powershell
python -m pytest -q
```

Интеграционные проверки внешних сервисов запускаются отдельно:

```powershell
$env:MUSIC_INTEGRATION = "1"
python -m pytest -q -m integration
```

Они требуют сети, а для Яндекс Музыки — действующего токена. Внешние сервисы могут изменять API, ограничивать запросы или работать нестабильно; поэтому интеграционные проверки не запускаются в CI по умолчанию.

Для обращения в поддержку используйте пункт **Настройки → Создать диагностический отчёт**.
Отчёт не содержит токенов и proxy-значений. Журнал можно экспортировать через
**Настройки → Экспортировать журнал в CSV**. Не прикладывайте к issue весь каталог
данных приложения.

### Сборка Windows-пакетов

Для сборки нужен Python и зависимости из `requirements-build.txt`:

```powershell
.\packaging\build_windows.ps1 -SkipInstaller
```

Результат:

```text
dist\muzikalniy_vorishka-portable.zip
```

Для сборки Installer установите Inno Setup, добавьте `ISCC.exe` в `PATH` и выполните:

```powershell
.\packaging\build_windows.ps1
```

Release workflow запускается автоматически для тега `vMAJOR.MINOR.PATCH`. Он
проверяет код, собирает Windows Installer и portable ZIP, создаёт SHA-256
checksums и публикует артефакты в GitHub Release. Для локальной воспроизводимости
используется `requirements-lock.txt`.

Чтобы включить найденный в `PATH` `ffmpeg` в пакет:

```powershell
.\packaging\build_windows.ps1 -IncludeFfmpeg
```

Скрипт не скачивает `ffmpeg` скрыто. Если бинарник не найден, установите его отдельно или используйте системную установку.

### Внешние зависимости

| Компонент | Назначение |
|---|---|
| `yandex-music` | API Яндекс Музыки |
| `spotdl` | метаданные Spotify и поиск аудио |
| `yt-dlp` | SoundCloud |
| `rich` | терминальный интерфейс |
| `mutagen` | теги и обложки |
| `requests` | HTTP-запросы и диагностика |
| `PySocks` | SOCKS-прокси |
| `ffmpeg` | конвертация и обработка аудио |

Лицензия проекта — MIT. Условия сторонних пакетов перечислены в
`THIRD_PARTY_NOTICES.md`. Лицензия не даёт права на скачивание контента, если
это запрещено законом или условиями соответствующего сервиса.

### Структура проекта

```text
.
├── main.py
├── gui_entry.py
├── install.bat
├── run.bat
├── install.sh
├── run.sh
├── packaging/
├── requirements.txt
├── requirements-dev.txt
├── requirements-lock.txt
├── LICENSE
├── SECURITY.md
├── CONTRIBUTING.md
├── tests/
└── muzikalniy_vorishka/
    ├── ui.py
    ├── gui.py
    ├── config.py
    ├── journal.py
    ├── network.py
    ├── tools.py
    └── sources/
```

### Лицензирование и ответственность

Проверяйте права на загружаемый контент и соблюдайте условия использования соответствующих платформ. Разработчик не гарантирует постоянную доступность внешних сервисов, корректность результатов сторонних инструментов или работу через конкретного VPN-провайдера.

---

## English

`muzikalniy_vorishka` is an audio downloader for Yandex Music, Spotify, and SoundCloud. It provides a terminal interface, an optional desktop GUI, and Windows distribution packages.

Use the software only in accordance with applicable law, the terms of the relevant services, and the rights of copyright holders.

### Features

- Yandex Music: OAuth login, tracks, search, albums, playlists, and liked tracks.
- Spotify: downloads through `spotdl`; audio is resolved by an external service used by `spotdl`.
- SoundCloud: downloads through `yt-dlp`.
- MP3, M4A/AAC, and Opus support where supported by the source and `ffmpeg`.
- Bounded retries for transient network failures.
- Atomic writes using temporary `.part` files.
- Verification of actual audio output instead of trusting an external process exit code alone.
- SQLite journal and resumable Yandex Music batch downloads.
- Automatic opening of the destination folder after successful downloads.
- DNS/HTTP diagnostics for the main external services.
- Version reporting for Python, `ffmpeg`, `spotdl`, and `yt-dlp`.
- Responsive terminal layout.
- Optional Tkinter desktop GUI.

### Windows installation for end users

The recommended option is to download the Windows Installer or portable ZIP from Releases. Python is not required for prebuilt packages.

**Installer**

1. Run `muzikalniy_vorishka-setup.exe`.
2. Create a desktop shortcut if needed.
3. Launch the application from the Start Menu or desktop.

**Portable ZIP**

1. Extract the archive to any directory.
2. Launch the desktop version:

   ```powershell
   .\run_portable_gui.bat
   ```

3. Launch the terminal version:

   ```powershell
   .\run_portable.bat
   ```

The portable build stores downloads, the journal, and settings in the `data` directory next to the application. The installed build uses `%LOCALAPPDATA%\muzikalniy_vorishka`.

The supported target for prebuilt Windows packages is Windows 10/11 x64.
ARM64 and older Windows versions are outside the guaranteed test matrix.

### Run from source

Requirements:

- Python 3.10 or newer;
- `ffmpeg` for conversion and some Spotify/SoundCloud operations;
- network access to external services.

#### Windows

```powershell
git clone https://github.com/twzuka/muzikalniy_vorishka.git
cd muzikalniy_vorishka
.\install.bat
.\run.bat
```

Install `ffmpeg` when needed:

```powershell
winget install Gyan.FFmpeg
```

#### Linux/macOS

```bash
git clone https://github.com/twzuka/muzikalniy_vorishka.git
cd muzikalniy_vorishka
chmod +x install.sh run.sh
./install.sh
./run.sh
```

Example `ffmpeg` installation:

```bash
# Debian/Ubuntu
sudo apt install ffmpeg

# macOS
brew install ffmpeg
```

#### Manual installation

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux/macOS
source .venv/bin/activate

python -m pip install -r requirements.txt
python main.py
```

### Run modes

Terminal interface:

```powershell
python main.py
```

Desktop interface:

```powershell
python main.py --gui
```

Debug mode:

```powershell
python main.py --debug
```

Version and help:

```powershell
python main.py --version
python main.py --help
```

If an optional external tool is not installed, the corresponding source reports a clear error while the other sources remain available.

### Yandex Music

Use **Log in (OAuth)** in the application menu. The token is stored in the user profile and is never written to the repository.

Supported token sources:

- `config/yandex_music.token` inside the application data directory;
- legacy `~/.muzikalniy_vorishka_token` and `~/.ym_token`;
- `MUZIKALNIY_VORISHKA_TOKEN`;
- `YANDEX_MUSIC_TOKEN`.

Full content access depends on the account permissions and the terms of Yandex Music.

### VPN and proxy

There is no proxy editor in the UI. Configure an explicit proxy through an environment variable:

```powershell
$env:MUZIKALNIY_VORISHKA_PROXY = "socks5://127.0.0.1:10808"
.\run.bat
```

The application also recognizes `YANDEX_MUSIC_PROXY`, `HTTP_PROXY`, `HTTPS_PROXY`, and `ALL_PROXY`.

Do not set these variables when using a regular system VPN unless an explicit proxy is required. An unnecessary proxy may conflict with VPN routing. DNS/HTTP checks are available under **Settings → Check network and VPN**.

### Application data

| Mode | Settings and journal | Downloads |
|---|---|---|
| Source checkout | user configuration or project directory | `downloads/` |
| Portable | `data/` next to the application | `data/downloads/` |
| Windows installation | `%LOCALAPPDATA%\muzikalniy_vorishka` | `%LOCALAPPDATA%\muzikalniy_vorishka\downloads` |

Yandex Music batch downloads are recorded in a SQLite journal. When a batch is resumed, completed items are skipped only if a valid output file still exists; deleted or incomplete files are downloaded again.

### Testing

Standard checks without external network access:

```powershell
python -m pytest -q -m "not live and not integration"
```

Stress tests:

```powershell
python -m pytest -q -m stress
```

Full local suite:

```powershell
python -m pytest -q
```

Run external-service integration checks separately:

```powershell
$env:MUSIC_INTEGRATION = "1"
python -m pytest -q -m integration
```

Integration checks require network access and a valid Yandex Music token. External services may change their APIs, rate-limit requests, or become temporarily unavailable; therefore integration checks are not enabled in CI by default.

For support requests, use **Settings → Create diagnostic report**. The report
excludes tokens and proxy values. The journal can be exported through
**Settings → Export journal to CSV**. Do not attach the complete application
data directory to an issue.

### Building Windows packages

The build requires Python and the dependencies in `requirements-build.txt`:

```powershell
.\packaging\build_windows.ps1 -SkipInstaller
```

Output:

```text
dist\muzikalniy_vorishka-portable.zip
```

To build the Installer, install Inno Setup, add `ISCC.exe` to `PATH`, and run:

```powershell
.\packaging\build_windows.ps1
```

To include an `ffmpeg` binary already available in `PATH`:

```powershell
.\packaging\build_windows.ps1 -IncludeFfmpeg
```

The build script does not download `ffmpeg` silently. Install it separately or use a system-wide installation.

The release workflow runs automatically for `vMAJOR.MINOR.PATCH` tags. It
checks the code, builds the Windows Installer and portable ZIP, creates SHA-256
checksums, and publishes the artifacts to a GitHub Release. The reproducible
runtime dependency set is recorded in `requirements-lock.txt`.

### External dependencies

| Component | Purpose |
|---|---|
| `yandex-music` | Yandex Music API |
| `spotdl` | Spotify metadata and audio search |
| `yt-dlp` | SoundCloud downloads |
| `rich` | Terminal interface |
| `mutagen` | Tags and cover art |
| `requests` | HTTP requests and diagnostics |
| `PySocks` | SOCKS proxy support |
| `ffmpeg` | Audio conversion and processing |

The project is distributed under the MIT License. Third-party package notices
are documented in `THIRD_PARTY_NOTICES.md`. The license does not grant a right
to download content where that is prohibited by law or a service's terms.

### Project structure

```text
.
├── main.py
├── gui_entry.py
├── install.bat
├── run.bat
├── install.sh
├── run.sh
├── packaging/
├── requirements.txt
├── requirements-dev.txt
├── requirements-lock.txt
├── LICENSE
├── SECURITY.md
├── CONTRIBUTING.md
├── tests/
└── muzikalniy_vorishka/
    ├── ui.py
    ├── gui.py
    ├── config.py
    ├── journal.py
    ├── network.py
    ├── tools.py
    └── sources/
```

### Legal and responsibility

Verify that you have the right to download the content and comply with the terms of the relevant platforms. The project does not guarantee permanent availability of external services, stable behavior of third-party tools, or compatibility with a particular VPN provider.
