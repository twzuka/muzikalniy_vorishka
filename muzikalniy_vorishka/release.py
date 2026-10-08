"""Release and diagnostic helpers that do not require network access."""

from __future__ import annotations

import json
import platform
import sys
from pathlib import Path
from urllib.request import Request, urlopen

from muzikalniy_vorishka import __version__
from muzikalniy_vorishka.common import which_ffmpeg

RELEASES_URL = "https://api.github.com/repos/twzuka/muzikalniy_vorishka/releases/latest"


def diagnostic_report(data_root: Path, output: Path) -> Path:
    """Write a redacted support report suitable for attaching to an issue."""
    from muzikalniy_vorishka.tools import versions

    output.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "app_version": __version__,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "ffmpeg_path": bool(which_ffmpeg()),
        "tools": versions(),
        "data_root": "<application-data>",
    }
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def latest_release(timeout: float = 3.0) -> tuple[str, str] | None:
    """Return latest release tag and URL, or None when offline."""
    request = Request(RELEASES_URL, headers={"Accept": "application/vnd.github+json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        tag = data.get("tag_name")
        url = data.get("html_url")
        if isinstance(tag, str) and isinstance(url, str):
            return tag, url
    except (OSError, ValueError, TypeError):
        return None
    return None


def is_update_available(tag: str | None) -> bool:
    if not tag or not tag.startswith("v"):
        return False
    try:
        latest = tuple(int(part) for part in tag[1:].split("."))
        current = tuple(int(part) for part in __version__.split("."))
    except ValueError:
        return False
    return latest > current
