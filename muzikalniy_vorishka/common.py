"""Shared helpers for all download sources."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import os
import time
import logging
import logging.handlers
from pathlib import Path
from typing import Optional

INVALID_FS_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

logger = logging.getLogger("muzikalniy_vorishka")


def configure_logging(log_path: Path, *, debug: bool = False) -> None:
    """Configure a small rotating file log without exposing credentials."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.setLevel(logging.DEBUG if debug else logging.INFO)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    handler = logging.handlers.RotatingFileHandler(
        log_path, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)


def check_disk_space(path: Path, required_bytes: int = 0) -> tuple[bool, int]:
    """Return whether the destination has enough free space."""
    try:
        free = shutil.disk_usage(path).free
    except OSError:
        return False, 0
    return free >= max(0, required_bytes), free


def validate_output_path(path: Path) -> None:
    """Validate that a destination is writable and not excessively deep."""
    if len(str(path.resolve())) > 240:
        raise ValueError("Путь к папке загрузок слишком длинный для Windows")
    path.mkdir(parents=True, exist_ok=True)
    try:
        if shutil.disk_usage(path).free < 1024 * 1024:
            raise ValueError("На диске почти не осталось свободного места")
    except OSError as exc:
        raise ValueError(f"Не удалось проверить свободное место: {path}") from exc
    probe = path / f".write-test-{os.getpid()}"
    try:
        probe.write_bytes(b"")
    except OSError as exc:
        raise ValueError(f"Нет доступа к папке загрузок: {path}") from exc
    finally:
        probe.unlink(missing_ok=True)


def sanitize_filename(name: str, max_len: int = 180) -> str:
    name = INVALID_FS_CHARS.sub("_", name)
    name = name.strip(" .")
    name = (name or "unknown")[:max_len]
    if name.upper() in WINDOWS_RESERVED_NAMES:
        name = f"_{name}"
    return name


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


def open_folder(path: Path) -> bool:
    """Open a folder in the native file manager without affecting downloads."""
    try:
        path = path.resolve()
        if sys.platform == "win32":
            os.startfile(str(path))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except (OSError, subprocess.SubprocessError):
        return False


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
    path = which_ffmpeg()
    if not path:
        return False
    try:
        result = subprocess.run(
            [path, "-version"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def retry_call(fn, *, attempts: int = 3, delay: float = 1.0, factor: float = 2.0):
    """Run a transient operation with bounded exponential backoff."""
    last_error = None
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as exc:
            last_error = exc
            if attempt == attempts - 1:
                raise
            time.sleep(delay * (factor**attempt))
    raise last_error  # pragma: no cover
