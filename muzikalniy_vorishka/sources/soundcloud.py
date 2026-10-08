"""SoundCloud download backend via yt-dlp."""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from muzikalniy_vorishka.common import (
    check_ffmpeg,
    ensure_dir,
    format_duration,
    sanitize_filename,
)
from muzikalniy_vorishka.config import Settings

LogFn = Callable[[str], None]


def _log_default(msg: str) -> None:
    print(msg)


def _ydl_opts(settings: Settings, outtmpl: str) -> dict:
    from muzikalniy_vorishka.common import which_ffmpeg

    ffmpeg_path = which_ffmpeg()
    has_ffmpeg = bool(ffmpeg_path)
    codec = "m4a" if settings.codec == "aac" else settings.codec
    if codec not in ("mp3", "m4a", "opus"):
        codec = "mp3"

    opts: dict = {
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "noplaylist": False,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": False,
        "writethumbnail": False,
        "nopart": False,
        "retries": 3,
        "fragment_retries": 3,
        "continuedl": True,
        "socket_timeout": 30,
    }
    if ffmpeg_path:
        opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)

    if has_ffmpeg:
        opts["postprocessors"] = [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": codec,
                "preferredquality": str(min(settings.bitrate, 320)),
            },
            {"key": "FFmpegMetadata"},
        ]
    else:
        # Without ffmpeg keep native stream (often m4a/mp3 from SoundCloud)
        opts["format"] = "bestaudio[ext=mp3]/bestaudio/best"
        opts["postprocessors"] = []

    if settings.proxy:
        opts["proxy"] = settings.proxy
    return opts


def extract_info(url: str, settings: Settings, flat: bool = False) -> dict:
    import yt_dlp

    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist" if flat else False,
        "skip_download": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
    }
    if settings.proxy:
        opts["proxy"] = settings.proxy
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if not info:
        raise ValueError("Не удалось получить информацию о ссылке")
    return info


def search(query: str, settings: Settings, limit: int = 10) -> list[dict]:
    """Search SoundCloud tracks. Returns list of display dicts."""
    import yt_dlp

    search_url = f"scsearch{limit}:{query}"
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": True,
        "skip_download": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
    }
    if settings.proxy:
        opts["proxy"] = settings.proxy

    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(search_url, download=False)

    entries = (info or {}).get("entries") or []
    results = []
    for e in entries:
        if not e:
            continue
        title = e.get("title") or "Unknown"
        uploader = e.get("uploader") or e.get("channel") or "Unknown"
        url = e.get("webpage_url") or e.get("url") or ""
        if url and not str(url).startswith("http"):
            # numeric id or path fragment
            if str(url).isdigit():
                url = f"https://api.soundcloud.com/tracks/{url}"
            elif "/" in str(url):
                url = f"https://soundcloud.com/{url.lstrip('/')}"
        duration = e.get("duration")
        results.append(
            {
                "label": f"{uploader} — {title}",
                "artist": uploader,
                "title": title,
                "duration": format_duration(duration),
                "url": url,
                "id": str(e.get("id") or ""),
            }
        )
    return results


def _audio_files(folder: Path) -> set[Path]:
    if not folder.exists():
        return set()
    exts = {".mp3", ".m4a", ".opus", ".ogg", ".wav", ".flac", ".webm", ".aac"}
    try:
        return {
            p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() in exts
        }
    except OSError:
        return set()


def download_url(
    url: str,
    settings: Settings,
    log: LogFn = _log_default,
    subfolder: Optional[str] = None,
) -> tuple[int, int]:
    """Download track / set / playlist from SoundCloud URL."""
    import yt_dlp

    out = ensure_dir(settings.resolved_output())
    if subfolder:
        out = ensure_dir(out / sanitize_filename(subfolder))

    if not check_ffmpeg():
        log(
            "[warn] ffmpeg не найден — сохраняю исходный формат (часто m4a). "
            "Для mp3: winget install ffmpeg  или  spotdl --download-ffmpeg"
        )

    template = settings.template
    outtmpl = str(
        out
        / (
            template.replace("{artist}", "%(uploader)s")
            .replace("{title}", "%(title)s")
            .replace("{album}", "%(playlist_title|)s")
            .replace("{track}", "%(playlist_index|)02d")
            .replace("{id}", "%(id)s")
            + ".%(ext)s"
        )
    )

    opts = _ydl_opts(settings, outtmpl)
    before = _audio_files(out)

    class Logger:
        def debug(self, msg):
            pass

        def info(self, msg):
            pass

        def warning(self, msg):
            if msg and "ffmpeg" not in msg.lower():
                log(f"[warn] {msg}")

        def error(self, msg):
            if msg:
                # demote pure postprocess ffmpeg noise if we still get a file
                log(f"[err] {msg}")

    opts["logger"] = Logger()
    finished_names: list[str] = []

    def hook(d):
        if d.get("status") == "finished":
            fn = d.get("filename") or ""
            if fn:
                finished_names.append(fn)
                log(f"[..] {fn}")

    opts["progress_hooks"] = [hook]

    ok = fail = 0
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            after = _audio_files(out)
            new_files = after - before

            if not info and not new_files:
                log("[err] пустой ответ")
                return 0, 1

            if "entries" in (info or {}):
                entries = [e for e in (info.get("entries") or []) if e]
                if not new_files and not (settings.skip_existing and after):
                    log("[err] yt-dlp не создал аудиофайлы")
                    return 0, max(len(entries), 1)
                ok = max(len(new_files), len(entries) if settings.skip_existing else 0)
                log(f"[ok] Скачано: {ok} → {out.resolve()}")
            else:
                if not new_files and not (settings.skip_existing and after):
                    log("[err] yt-dlp не создал аудиофайл")
                    return 0, 1
                ok = 1
                if info:
                    title = info.get("title") or "track"
                    artist = info.get("uploader") or ""
                    log(f"[ok] {artist} — {title} → {out.resolve()}")
                elif new_files:
                    log(f"[ok] файл(ы): {', '.join(p.name for p in new_files)}")
    except Exception as e:
        after = _audio_files(out)
        new_files = after - before
        if new_files:
            # postprocess may throw after successful media download
            ok = len(new_files)
            fail = 0
            log(
                f"[ok] Аудио сохранено ({ok}) без конвертации: "
                f"{', '.join(p.name for p in list(new_files)[:3])}"
            )
            if "ffmpeg" in str(e).lower() or "ffprobe" in str(e).lower():
                log("[warn] Установите ffmpeg для конвертации в mp3")
        else:
            log(f"[err] {e}")
            fail = 1
    return ok, fail


def describe_url(url: str, settings: Settings) -> str:
    info = extract_info(url, settings, flat=True)
    if "entries" in info:
        n = len([e for e in (info.get("entries") or []) if e])
        title = info.get("title") or info.get("playlist_title") or "набор"
        return f"Плейлист/сет: {title} ({n} треков)"
    artist = info.get("uploader") or ""
    title = info.get("title") or "трек"
    dur = format_duration(info.get("duration"))
    return f"Трек: {artist} — {title} [{dur}]"
