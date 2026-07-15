"""Portable paths: always relative to project root, not CWD."""

from __future__ import annotations

from pathlib import Path

# .../muzikalniy_vorishka/muzikalniy_vorishka/paths.py → project root is parent
PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent


def project_root() -> Path:
    return PROJECT_ROOT


def default_downloads() -> Path:
    return PROJECT_ROOT / "downloads"


def requirements_file() -> Path:
    return PROJECT_ROOT / "requirements.txt"
