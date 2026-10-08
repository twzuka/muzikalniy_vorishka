"""Portable paths: always relative to project root, not CWD."""

from __future__ import annotations

import os
import sys
from pathlib import Path

# .../muzikalniy_vorishka/muzikalniy_vorishka/paths.py → project root is parent
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent


def project_root() -> Path:
    return PROJECT_ROOT


def data_root() -> Path:
    configured = os.environ.get("MUZIKALNIY_VORISHKA_DATA_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
        return base / "muzikalniy_vorishka"
    return PROJECT_ROOT


def app_config_dir() -> Path:
    """Return the writable application-data directory for the current mode."""
    return data_root() / "config"


def log_path() -> Path:
    return app_config_dir() / "app.log"


def default_downloads() -> Path:
    return data_root() / "downloads"


def requirements_file() -> Path:
    return PROJECT_ROOT / "requirements.txt"
