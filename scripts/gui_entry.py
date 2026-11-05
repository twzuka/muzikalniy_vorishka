"""Windowed entry point for the packaged desktop build."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.gui import run_gui


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--download-worker":
        from muzikalniy_vorishka.gui.download_process import main as run_download

        return run_download()
    if len(sys.argv) > 1 and sys.argv[1] == "--spotdl":
        from muzikalniy_vorishka.spotdl_entry import run

        del sys.argv[1]
        return run()
    settings = Settings()
    settings.resolve()
    return run_gui(settings)


if __name__ == "__main__":
    raise SystemExit(main())
