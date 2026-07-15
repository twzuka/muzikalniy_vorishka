# Changelog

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
