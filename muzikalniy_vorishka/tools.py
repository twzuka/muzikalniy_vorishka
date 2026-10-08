"""External dependency discovery and version reporting."""

from __future__ import annotations

import shutil
import subprocess
import sys

from muzikalniy_vorishka.common import which_ffmpeg


def _version(command: list[str]) -> str | None:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    text = (result.stdout or result.stderr).strip().splitlines()
    return text[0][:160] if result.returncode == 0 and text else None


def versions() -> dict[str, str]:
    result = {"python": sys.version.split()[0]}
    ffmpeg = which_ffmpeg()
    if ffmpeg:
        result["ffmpeg"] = _version([ffmpeg, "-version"]) or ffmpeg
    spotdl = shutil.which("spotdl")
    result["spotdl"] = _version([spotdl, "--version"]) if spotdl else "not found"
    ytdlp = shutil.which("yt-dlp")
    result["yt-dlp"] = _version([ytdlp, "--version"]) if ytdlp else "not found"
    return result
