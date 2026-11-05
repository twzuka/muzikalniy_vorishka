"""Dispatch spotDL inside a frozen executable."""

from __future__ import annotations

import os
import sys


def run() -> int:
    # A windowed Windows executable has no console streams by default.
    if sys.stdout is None:
        try:
            from muzikalniy_vorishka.gui.download_process import _standard_stream
            sys.stdout = _standard_stream(None, -11, "w")
        except (OSError, ValueError):
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = sys.stdout
    from spotdl.console import console_entry_point

    console_entry_point()
    return 0
