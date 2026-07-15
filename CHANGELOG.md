# Changelog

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
