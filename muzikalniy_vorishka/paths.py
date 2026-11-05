"""Application data and default download paths."""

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


def default_downloads() -> Path:
    if os.name == "nt":
        return _windows_downloads() or Path.home() / "Downloads"
    return data_root() / "downloads"


def legacy_default_downloads() -> Path:
    """Default used before Windows Downloads became the default."""
    return data_root() / "downloads"


def _windows_downloads() -> Path | None:
    """Resolve the Windows known folder, including redirected Downloads."""
    try:
        import ctypes
        import uuid

        folder_id = ctypes.create_string_buffer(uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le, 16)
        pointer = ctypes.c_void_p()
        get_folder = ctypes.windll.shell32.SHGetKnownFolderPath
        get_folder.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
        get_folder.restype = ctypes.c_long
        free = ctypes.windll.ole32.CoTaskMemFree
        free.argtypes = [ctypes.c_void_p]
        free.restype = None
        try:
            if get_folder(ctypes.byref(folder_id), 0, None, ctypes.byref(pointer)) != 0 or not pointer.value:
                return None
            return Path(ctypes.wstring_at(pointer.value))
        finally:
            if pointer.value:
                free(pointer)
    except (AttributeError, OSError, ValueError):
        return None


def requirements_file() -> Path:
    return PROJECT_ROOT / "requirements.txt"
