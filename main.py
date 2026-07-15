#!/usr/bin/env python3
"""
muzikalniy_vorishka — загрузчик треков
  Яндекс Музыка · Spotify · SoundCloud

Запуск:
  Windows:  run.bat
  Linux/macOS:  ./run.sh
  вручную:  python main.py
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

MIN_PY = (3, 10)

# (import_name, pip_name)
REQUIRED = [
    ("yandex_music", "yandex-music"),
    ("yt_dlp", "yt-dlp"),
    ("spotdl", "spotdl"),
    ("rich", "rich"),
    ("mutagen", "mutagen"),
    ("requests", "requests"),
]


def _missing() -> list[str]:
    miss: list[str] = []
    for mod, pip_name in REQUIRED:
        if importlib.util.find_spec(mod) is None:
            miss.append(pip_name)
    return miss


def ensure_deps() -> bool:
    """Return True if ok to start UI."""
    if sys.version_info < MIN_PY:
        print(
            f"Нужен Python {MIN_PY[0]}.{MIN_PY[1]}+, "
            f"сейчас {sys.version_info.major}.{sys.version_info.minor}.\n"
            "Скачайте: https://www.python.org/downloads/"
        )
        return False

    miss = _missing()
    if not miss:
        return True

    req = ROOT / "requirements.txt"
    print("Не установлены библиотеки:")
    for m in miss:
        print(f"  · {m}")
    print()
    if not req.is_file():
        print(f"Нет файла requirements.txt рядом с main.py:\n  {req}")
        return False

    answer = input("Установить сейчас через pip? [Y/n]: ").strip().lower()
    if answer in ("n", "no", "н", "нет"):
        print(f"\nВручную:\n  python install_deps.py\n  или: python -m pip install -r \"{req}\"")
        return False

    # install_deps.py temporarily disables SOCKS/system proxy (Windows VPN fix)
    helper = ROOT / "install_deps.py"
    if helper.is_file():
        code = subprocess.call(
            [sys.executable, str(helper), "--python", sys.executable,
             "install", "-r", str(req)]
        )
    else:
        code = subprocess.call(
            [sys.executable, "-m", "pip", "install", "-r", str(req)]
        )
    if code != 0:
        print(
            "\nУстановка не удалась. Попробуйте:\n"
            f"  {sys.executable} install_deps.py\n"
            "или временно выключите VPN/прокси и: install.bat"
        )
        return False

    # re-check
    miss = _missing()
    if miss:
        print("Всё ещё не хватает:", ", ".join(miss))
        return False
    print("Готово.\n")
    return True


def main() -> int:
    if not ensure_deps():
        return 1
    from muzikalniy_vorishka.ui import run_app

    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
