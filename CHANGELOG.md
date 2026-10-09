# Changelog

## Unreleased

## [0.1.5] — Themed desktop interface

- The release packages include the new console-inspired block GUI.
- Added configurable accent color, opacity, and theme presets.

## [0.1.4] — Complete platform packages

- Windows, Linux x64, and macOS Apple Silicon release archives.
- Stable release workflow without the unavailable Intel macOS runner.

## [0.1.3] — Release packaging

- Linux x64 and macOS Apple Silicon portable CLI/GUI archives.
- Removed the unavailable Intel macOS runner from automated publishing.

## [0.1.2] — Cross-platform release packages

- Linux x64 and macOS Intel/Apple Silicon portable CLI/GUI packages.
- Release assets are published automatically together with Windows packages.

## [0.1.1] — Windows distribution

- Windows Portable ZIP and Installer are published through GitHub Releases.
- Release builds include CLI and GUI variants.
- Release artifacts include SHA-256 checksums.
- Linux x64 and macOS x64 portable CLI/GUI archives are published alongside Windows assets.

### Новые возможности

- Windows Installer и portable ZIP-сборка через PyInstaller
- отдельные CLI- и GUI-исполняемые файлы для Windows
- portable-режим с локальной папкой `data`
- SQLite-журнал загрузок с автоматическим возобновлением массовых загрузок
- диагностика DNS/HTTP для Яндекс Музыки, Spotify, SoundCloud и YouTube
- просмотр версий Python, ffmpeg, spotdl и yt-dlp из меню настроек
- компактный GUI через `python main.py --gui`
- автоматическое открытие папки после успешной загрузки
- optional-интеграционные тесты для всех трёх источников
- стресс-тесты повторных запусков, повреждённых конфигов и разных размеров терминала

### Стабильность

- SoundCloud больше не сообщает об успешной загрузке, если аудиофайл не создан
- временные сетевые сбои при скачивании Яндекс Музыки повторяются ограниченное число раз
- чтение токена и обходы каталогов загрузок устойчивы к ошибкам доступа
- для Spotify добавлен ограниченный тайм-аут внешнего `spotdl`
- конфигурация и токен сохраняются атомарно с защитой от обрыва записи
- CI дополнительно проверяет Python 3.14

### Интерфейс и документация

- статусная строка и панели адаптируются к ширине терминала
- документация больше не ссылается на удалённый пункт настройки прокси
- GUI больше не изменяет Tkinter из фонового потока и блокирует повторный запуск загрузки

## [0.1.0] — 2026-07-15

### Исправления

- Плейлисты Яндекс Музыки: нормальный ввод вместо только `owner:kind`
  - полная ссылка `/users/…/playlists/N`
  - ссылка `/playlists/{uuid}`
  - голый UUID
  - `owner:kind` и числовой `kind`
- Функция `parse_playlist_ref()` — авторазбор любого формата
- Понятная подсказка в UI при скачивании плейлиста
- Быстрее сбор треков из плейлиста (встроенный `.track`, batch-загрузка)

## [0.0.0] — 2026-07-15

Первый публичный снимок (baseline / release 0).

### Возможности

- Терминальный UI с фиолетовым акцентом (Rich)
- Выбор источника: **Яндекс Музыка**, **Spotify**, **SoundCloud**
- Яндекс: OAuth Device Flow, трек / поиск / альбом / плейлист / «Мне нравится»
- Spotify: скачивание через spotDL (метаданные Spotify → аудио YouTube)
- SoundCloud: yt-dlp (трек / сет / поиск)
- `install.bat` / `run.bat` (Windows), `install.sh` / `run.sh` (Unix)
- `install_deps.py` — установка pip с обходом SOCKS-прокси (VPN)
- Автопоиск ffmpeg (PATH, WinGet, spotdl)
- Папка загрузок: `downloads/`

### Зависимости

- Python 3.10+
- yandex-music, yt-dlp, spotdl, rich, mutagen, requests, PySocks
