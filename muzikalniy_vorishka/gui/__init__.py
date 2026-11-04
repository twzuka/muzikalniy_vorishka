"""Qt desktop interface; the terminal interface remains independent."""

from __future__ import annotations

import sys

from muzikalniy_vorishka.config import Settings


def run_gui(settings: Settings) -> int:
    from PySide6.QtWidgets import QApplication

    from muzikalniy_vorishka.gui.window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    window = MainWindow(settings)
    window.show()
    return app.exec()
