"""Inspect output files without confusing unrelated music with a download."""
from __future__ import annotations

from pathlib import Path

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".opus", ".ogg", ".wav", ".flac", ".aac", ".webm"}


def snapshot(folder: Path) -> dict[Path, tuple[int, int]]:
    files = {}
    try:
        for path in folder.rglob("*"):
            if path.suffix.lower() in AUDIO_EXTENSIONS and path.is_file():
                try:
                    stat = path.stat()
                    if stat.st_size:
                        files[path] = (stat.st_size, stat.st_mtime_ns)
                except OSError:
                    continue
    except OSError:
        pass
    return files


def changed(before: dict, after: dict) -> list[Path]:
    return sorted(path for path, stat in after.items() if before.get(path) != stat)


def audio_info(path: Path) -> tuple[str, str | None, str | None]:
    """Return a display description and identified container and codec."""
    result = "формат не определён"
    container = codec = None
    try:
        from mutagen import File
        audio = File(path)
        module = type(audio).__module__ if audio is not None else ""
        formats = {
            "mutagen.mp3": "MP3", "mutagen.mp4": "M4A", "mutagen.oggopus": "OPUS",
            "mutagen.oggvorbis": "OGG", "mutagen.flac": "FLAC", "mutagen.wave": "WAV",
            "mutagen.aac": "AAC",
        }
        result = formats.get(module, result)
        container = formats.get(module)
        codec = {"MP3": "mp3", "OPUS": "opus", "AAC": "aac"}.get(container)
        if module == "mutagen.mp4":
            identifier = str(getattr(audio.info, "codec", "") or "").lower()
            if identifier.startswith("mp4a.40."):
                codec = "aac"
                result = "AAC (M4A)"
            elif identifier == "alac":
                codec = "alac"
                result = "ALAC (M4A)"
        bitrate = getattr(getattr(audio, "info", None), "bitrate", None)
        if bitrate:
            result += f" · {round(bitrate / 1000)} кбит/с"
    except Exception:
        pass
    return result, container, codec


def describe(path: Path) -> str:
    result, _, _ = audio_info(path)
    return f"{path.name} — {result}"
