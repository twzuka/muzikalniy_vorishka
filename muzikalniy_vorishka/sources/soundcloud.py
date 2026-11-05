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
from muzikalniy_vorishka.audio_report import changed, describe, snapshot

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


def download_url(
    url: str,
    settings: Settings,
    log: LogFn = _log_default,
    subfolder: Optional[str] = None,
    *,
    on_result=None,
    on_stage=None,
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
    before = snapshot(out)
    current_stage = None
    reported_errors: set[str] = set()

    def report_error(message: str) -> None:
        if message in reported_errors:
            return
        reported_errors.add(message)
        if "drm protected" in message.casefold():
            log("[err] Эта запись защищена DRM и недоступна для загрузки. Попробуй другую ссылку или версию трека.")
        else:
            log(f"[err] {message}")

    def stage(message):
        nonlocal current_stage
        if message != current_stage:
            current_stage = message
            if on_stage:
                on_stage(message)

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
                report_error(msg)

    opts["logger"] = Logger()
    finished_names: list[str] = []

    def hook(d):
        if d.get("status") == "downloading":
            stage("Скачиваем аудио…")
        if d.get("status") == "finished":
            fn = d.get("filename") or ""
            if fn:
                finished_names.append(fn)
                log(f"[..] {fn}")

    opts["progress_hooks"] = [hook]
    opts["postprocessor_hooks"] = [lambda d: stage("Обрабатываем файл…") if d.get("status") == "started" else None]

    ok = fail = 0
    try:
        stage("Получаем информацию о треке…")
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            after = snapshot(out)
            new_files = changed(before, after)

            if not info and not new_files:
                log("[err] пустой ответ")
                return 0, 1

            entries = [e for e in (info.get("entries") or []) if e] if "entries" in (info or {}) else [info]
            expected = set()
            if settings.skip_existing and hasattr(ydl, "prepare_filename"):
                for entry in entries:
                    if not entry:
                        continue
                    try:
                        candidate = Path(ydl.prepare_filename(entry))
                        codec = "m4a" if settings.codec == "aac" else settings.codec
                        if opts.get("postprocessors") and codec in {"mp3", "m4a", "opus"}:
                            candidate = candidate.with_suffix(f".{codec}")
                        if candidate in before:
                            expected.add(candidate)
                    except (TypeError, ValueError, OSError):
                        continue
            skipped = sorted(expected - set(new_files))
            ok = len(new_files) + len(skipped)
            fail = max(len(entries) - ok, 0) if entries else int(not ok)
            if not ok:
                log("[err] Не удалось подтвердить созданный или пропущенный аудиофайл")
                return 0, max(fail, 1)
            for path in new_files:
                log(f"[ok] Получено: {describe(path)}")
            for path in skipped:
                log(f"[skip] Уже существует: {describe(path)}")
            if fail:
                log(f"[warn] Не удалось подтвердить файлов: {fail}")
            if on_result:
                on_result({"status": "partial" if fail else "downloaded" if new_files else "skipped", "downloaded": len(new_files), "skipped": len(skipped), "failed": fail, "files": [str(path) for path in (*new_files, *skipped)]})
    except Exception as e:
        after = snapshot(out)
        new_files = changed(before, after)
        if new_files:
            # postprocess may throw after successful media download
            ok = len(new_files)
            fail = 1
            if on_result:
                on_result({"status": "partial", "files": [str(path) for path in new_files]})
            log(
                f"[warn] Аудио сохранено ({ok}), но обработка завершилась ошибкой: "
                f"{', '.join(p.name for p in list(new_files)[:3])}"
            )
            if "ffmpeg" in str(e).lower() or "ffprobe" in str(e).lower():
                log("[warn] Установите ffmpeg для конвертации в mp3")
        else:
            report_error(str(e))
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
