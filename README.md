# muzikalniy_vorishka

[![Release](https://img.shields.io/badge/release-v0.1.0-a855f7)](https://github.com/twzuka/muzikalniy_vorishka/releases/tag/v0.1.0)

Терминальный загрузчик треков с **фиолетовым** интерфейсом:

| Источник | Как работает |
|----------|----------------|
| **Яндекс Музыка** | API `yandex-music` (полные треки — с аккаунтом и Плюсом) |
| **Spotify** | `spotdl` (метаданные Spotify → аудио с YouTube) |
| **SoundCloud** | `yt-dlp` |

Только для личного офлайн-прослушивания. Соблюдайте условия сервисов и авторские права.

---

## Clone (GitHub)

```bash
git clone git@github.com:twzuka/muzikalniy_vorishka.git
cd muzikalniy_vorishka
```

или HTTPS:

```bash
git clone https://github.com/twzuka/muzikalniy_vorishka.git
cd muzikalniy_vorishka
```

---

## Быстрый старт (любой ПК)

### Windows

Для обычного использования рекомендуется готовый Windows Installer или portable-архив
из раздела Releases. Python для них не нужен. Установщик запускает оконную версию, а
в меню Пуск также добавляет CLI.

Если скачан portable-архив:

```powershell
.\run_portable_gui.bat
```

Терминальная версия:

```powershell
.\run_portable.bat
```

Portable-режим хранит настройки, журнал и загрузки в папке `data` рядом с архивом.
Установленная версия хранит их в `%LOCALAPPDATA%\muzikalniy_vorishka`.

Для разработчиков или запуска из исходников:

1. Установите [Python 3.10+](https://www.python.org/downloads/)  
   (галочка **Add python.exe to PATH**)
2. (Рекомендуется) [ffmpeg](https://ffmpeg.org/download.html) или:
   ```bat
   winget install Gyan.FFmpeg
   ```
3. Дважды кликните **`install.bat`** — создаст `.venv` и поставит библиотеки  
   (переменные прокси для pip отключаются только внутри процесса установки)
4. Дважды кликните **`run.bat`** — откроется меню

Или в PowerShell:

```powershell
cd путь\к\muzikalniy_vorishka
.\install.bat
.\run.bat
```

### Linux / macOS

```bash
cd muzikalniy_vorishka
chmod +x install.sh run.sh
./install.sh
./run.sh
```

ffmpeg:

```bash
# Ubuntu/Debian
sudo apt install ffmpeg
# macOS
brew install ffmpeg
```

### Без скриптов

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

При первом запуске `main.py` сам предложит установить недостающие пакеты из `requirements.txt`.
Для запуска без Spotify достаточно базовых пакетов: если `spotdl` или `yt-dlp` не установлены,
соответствующий раздел покажет понятное сообщение, а остальные источники продолжат работать.

### Сборка Windows-пакетов

На Windows с установленным Python выполните:

```powershell
.\packaging\build_windows.ps1 -SkipInstaller
```

Команда создаст `dist\muzikalniy_vorishka-portable.zip`. Для создания Installer
установите Inno Setup, добавьте `ISCC.exe` в `PATH` и запустите:

```powershell
.\packaging\build_windows.ps1
```

`ffmpeg` не скачивается скрыто. Если он уже есть в `PATH`, его можно включить в
пакет явно:

```powershell
.\packaging\build_windows.ps1 -IncludeFfmpeg
```

---

## Меню

1. Выбор сервиса: Яндекс / Spotify / SoundCloud / Настройки  
2. Действие (трек, поиск, альбом, плейлист…)  
3. Файлы → папка **`downloads/`** рядом с программой  

### Яндекс Музыка

В меню: **Войти в аккаунт** (OAuth Device Flow).  
Токен: `~/.muzikalniy_vorishka_token`  
или переменные `MUZIKALNIY_VORISHKA_TOKEN` / `YANDEX_MUSIC_TOKEN`.

### Прокси и VPN

Отдельного пункта прокси в интерфейсе нет. Если VPN или прокси требует
явной настройки, задайте переменную окружения перед запуском:

```powershell
$env:MUZIKALNIY_VORISHKA_PROXY = "socks5://127.0.0.1:10808"
.\run.bat
```

Также поддерживаются `YANDEX_MUSIC_PROXY`, `HTTP_PROXY`, `HTTPS_PROXY` и
`ALL_PROXY` для внешних загрузчиков. При обычном VPN эти переменные лучше
не задавать, чтобы не конфликтовать с маршрутизацией системы.

---

## Структура

```
muzikalniy_vorishka/
├── main.py                 # точка входа (+ автопроверка библиотек)
├── install.bat / run.bat   # Windows
├── install.sh / run.sh     # Linux / macOS
├── requirements.txt        # все нужные pip-пакеты
├── README.md
├── downloads/              # сюда кладутся треки (создаётся сама)
└── muzikalniy_vorishka/    # код
    ├── ui.py               # интерфейс
    ├── config.py
    ├── common.py
    ├── paths.py
    └── sources/
        ├── yandex.py
        ├── spotify.py
        └── soundcloud.py
```

---

## requirements.txt

| Пакет | Зачем |
|-------|--------|
| `yandex-music` | Яндекс Музыка |
| `yt-dlp` | SoundCloud (и движок spotdl) |
| `spotdl` | Spotify |
| `rich` | цветное меню |
| `mutagen` | теги и обложки |
| `requests` + `urllib3` + … | HTTP |
| `PySocks` | SOCKS-прокси |
| `typing-extensions` | yandex-music |

Системно (не pip): **Python 3.10+**, **ffmpeg** (Spotify / SoundCloud / mp3).

---

## Перенос на другой компьютер

1. Скопируйте всю папку проекта (`.venv` можно не копировать)  
2. На новом ПК: `install.bat` / `./install.sh`  
3. `run.bat` / `./run.sh`  

Токен Яндекса лежит в домашней папке пользователя — на новом ПК снова **Войти в аккаунт**.

## Проверка

```powershell
python -m pytest -q -m "not live"
```

Для установки зависимостей разработки используйте `requirements-dev.txt`.

Live-проверка Яндекс Музыки запускается отдельно и требует токен:

```powershell
python -m pytest -q -m live
```

Настройки сохраняются в конфигурации пользователя и переживают перезапуск приложения.
При сетевых сбоях загрузчики используют ограниченные повторные попытки, а незавершённые
загрузки не считаются готовыми файлами.

### Журнал и возобновление

Массовые загрузки Яндекс Музыки записываются в SQLite-журнал в папке конфигурации
пользователя. Уже завершённые элементы пропускаются при повторном запуске, поэтому
прерванный альбом или плейлист можно запустить ещё раз без повторной загрузки готовых
треков.

### Диагностика и GUI

В меню **Настройки** доступны проверки DNS/HTTP для сервисов, версии внешних инструментов
и журнал последних загрузок. После успешной загрузки папка назначения открывается
автоматически.
Для компактного оконного режима можно запустить:

```powershell
python main.py --gui
```

GUI использует те же загрузчики, что и CLI; CLI остаётся основным режимом с полной
функциональностью альбомов, плейлистов и настроек.

Для optional-интеграционных проверок всех источников:

```powershell
$env:MUSIC_INTEGRATION = "1"
python -m pytest -q -m integration
```

Для локального стресс-теста без внешней сети:

```powershell
python -m pytest -q -m stress
```

## ffmpeg

Программа ищет ffmpeg в:

- PATH  
- WinGet Links (`%LOCALAPPDATA%\Microsoft\WinGet\Links\`)  
- типовые пути (`C:\ffmpeg\bin`, `/usr/bin`, …)  
- локальную копию spotdl  

Если winget поставил FFmpeg, но команда `ffmpeg` «не находится» — перезапустите терминал или добавьте Links в PATH. Spotify/SoundCloud всё равно найдут бинарник автоматически.
