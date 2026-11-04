"""Spotify download backend via spotdl (metadata from Spotify, audio from YouTube)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional

from muzikalniy_vorishka.common import (
    check_ffmpeg,
    ensure_dir,
    sanitize_filename,
    which_ffmpeg,
)
from muzikalniy_vorishka.config import Settings

LogFn = Callable[[str], None]

_ffmpeg_ready: Optional[bool] = None
_AUDIO_EXTENSIONS = {".mp3", ".m4a", ".opus", ".ogg", ".wav", ".flac", ".aac", ".webm"}
_PROCESS_TIMEOUT_SECONDS = 30 * 60


def _log_default(msg: str) -> None:
    print(msg)


def spotdl_available() -> bool:
    try:
        import spotdl  # noqa: F401

        return True
    except ImportError:
        return shutil.which("spotdl") is not None


def _spotdl_cmd() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--spotdl"]
    if shutil.which("spotdl"):
        return ["spotdl"]
    return [sys.executable, "-m", "spotdl"]


def ensure_ffmpeg(log: LogFn = _log_default) -> bool:
    """Ensure ffmpeg is available (PATH, WinGet, or spotdl local copy)."""
    global _ffmpeg_ready
    if _ffmpeg_ready is True:
        return True
    if check_ffmpeg():
        _ffmpeg_ready = True
        return True

    try:
        from spotdl.utils.ffmpeg import (
            download_ffmpeg,
            get_local_ffmpeg,
            is_ffmpeg_installed,
        )
    except ImportError:
        log(
            "[err] ffmpeg не найден. Установите: winget install Gyan.FFmpeg\n"
            "      или: python -m spotdl --download-ffmpeg"
        )
        _ffmpeg_ready = False
        return False

    if is_ffmpeg_installed() or get_local_ffmpeg():
        _ffmpeg_ready = True
        return True

    log("[..] Скачиваю ffmpeg через spotdl (один раз)…")
    try:
        path = download_ffmpeg()
        if path or is_ffmpeg_installed() or get_local_ffmpeg() or check_ffmpeg():
            log(f"[ok] ffmpeg: {path or get_local_ffmpeg() or which_ffmpeg()}")
            _ffmpeg_ready = True
            return True
    except Exception as e:
        log(f"[err] не удалось скачать ffmpeg: {e}")

    log(
        "[err] ffmpeg обязателен для Spotify.\n"
        "      winget install Gyan.FFmpeg\n"
        "      или: python -m spotdl --download-ffmpeg"
    )
    _ffmpeg_ready = False
    return False


def _local_ffmpeg_path() -> Optional[str]:
    return which_ffmpeg()


def _audio_files(folder: Path) -> set[Path]:
    try:
        return {
            path
            for path in folder.rglob("*")
            if path.is_file() and path.suffix.lower() in _AUDIO_EXTENSIONS
        }
    except OSError:
        return set()


def download(
    query: str,
    settings: Settings,
    log: LogFn = _log_default,
    subfolder: Optional[str] = None,
) -> int:
    """
    Download by Spotify URL or search query.
    Returns process exit code (0 = success).
    """
    if not spotdl_available():
        log("[err] spotdl не установлен:  pip install spotdl")
        return 1

    if not ensure_ffmpeg(log):
        return 1

    out = ensure_dir(settings.resolved_output())
    if subfolder:
        out = ensure_dir(out / sanitize_filename(subfolder))

    fmt = "mp3" if settings.codec in ("mp3", "aac") else settings.codec
    if settings.codec == "aac":
        fmt = "m4a"
    bitrate = f"{settings.bitrate}k"

    output_template = str(
        out
        / (
            settings.template.replace("{artist}", "{artists}")
            .replace("{title}", "{title}")
            .replace("{album}", "{album}")
            .replace("{track}", "{track-number}")
            .replace("{id}", "{track-id}")
        )
    )

    cmd = [
        *_spotdl_cmd(),
        "download",
        query,
        "--output",
        output_template,
        "--format",
        fmt,
        "--bitrate",
        bitrate,
        "--overwrite",
        "skip" if settings.skip_existing else "force",
    ]

    ff = _local_ffmpeg_path()
    if ff:
        cmd.extend(["--ffmpeg", ff])

    log(f"[..] spotdl: {query}")
    log(f"[..] папка: {out.resolve()}")

    env = os.environ.copy()
    if settings.proxy:
        env["HTTP_PROXY"] = settings.proxy
        env["HTTPS_PROXY"] = settings.proxy
        env["ALL_PROXY"] = settings.proxy

    files_before = _audio_files(out)
    for attempt in range(1, 4):
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(out),
                env=env,
                check=False,
                timeout=_PROCESS_TIMEOUT_SECONDS,
            )
            if proc.returncode == 0:
                files_after = _audio_files(out)
                new_files = files_after - files_before
                if new_files or (settings.skip_existing and files_after):
                    log(f"[ok] Готово → {out.resolve()}")
                    return 0
                log("[err] spotdl завершился без созданного аудиофайла")
                return 1
            if attempt < 3:
                log(f"[warn] spotdl завершился с кодом {proc.returncode}; повтор {attempt}/2")
                time.sleep(2**attempt)
            else:
                log(f"[err] spotdl завершился с кодом {proc.returncode}")
        except FileNotFoundError:
            log("[err] spotdl не найден. Установите:  pip install spotdl")
            return 1
        except subprocess.TimeoutExpired:
            log(
                "[err] spotdl превысил лимит времени "
                f"({_PROCESS_TIMEOUT_SECONDS // 60} мин)"
            )
            return 1
        except (OSError, subprocess.SubprocessError) as e:
            if attempt == 3:
                log(f"[err] {e}")
                return 1
            time.sleep(2**attempt)
    return 1


def is_spotify_url(text: str) -> bool:
    t = text.lower()
    return "open.spotify.com" in t or t.startswith("spotify:")
