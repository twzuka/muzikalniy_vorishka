"""Windowed entry point for the packaged desktop build."""

from __future__ import annotations

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.gui import run_gui


def main() -> int:
    settings = Settings()
    settings.resolve()
    return run_gui(settings)


if __name__ == "__main__":
    raise SystemExit(main())
