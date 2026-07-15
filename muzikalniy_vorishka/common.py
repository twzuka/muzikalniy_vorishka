"""Shared helpers for all download sources."""

from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import Optional

INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(name: str, max_len: int = 180) -> str:
    name = INVALID_FS_CHARS.sub("_", name)
    name = name.strip(" .")
    return (name or "unknown")[:max_len]


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None:
        return "?:??"
    total = int(seconds)
    m, s = divmod(total, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def format_duration_ms(ms: Optional[int]) -> str:
    if not ms:
        return "?:??"
    return format_duration(ms / 1000)


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def which_ffmpeg() -> Optional[str]:
    """PATH first, then WinGet links / common installs / spotdl local binary."""
    found = shutil.which("ffmpeg")
    if found:
        return found

    home = Path.home()
    candidates = [
        home / "AppData/Local/Microsoft/WinGet/Links/ffmpeg.exe",
        home / "AppData/Local/Microsoft/WinGet/Links/ffmpeg",
        Path(r"C:\ffmpeg\bin\ffmpeg.exe"),
        Path("/usr/bin/ffmpeg"),
        Path("/usr/local/bin/ffmpeg"),
        Path("/opt/homebrew/bin/ffmpeg"),
    ]
    # WinGet package folder (versioned)
    winget_pkgs = home / "AppData/Local/Microsoft/WinGet/Packages"
    if winget_pkgs.is_dir():
        try:
            for p in winget_pkgs.glob("Gyan.FFmpeg*/ffmpeg-*/bin/ffmpeg.exe"):
                candidates.append(p)
            for p in winget_pkgs.glob("Gyan.FFmpeg*/**/ffmpeg.exe"):
                candidates.append(p)
        except OSError:
            pass

    for c in candidates:
        try:
            if c.is_file():
                return str(c)
        except OSError:
            continue

    try:
        from spotdl.utils.ffmpeg import get_ffmpeg_path, get_local_ffmpeg

        p = get_ffmpeg_path() or get_local_ffmpeg()
        if p:
            return str(p)
    except Exception:
        pass
    return None


def check_ffmpeg() -> bool:
    return which_ffmpeg() is not None
