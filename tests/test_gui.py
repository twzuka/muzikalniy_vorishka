from __future__ import annotations

import os
from pathlib import Path
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.gui.settings_dialog import SettingsDialog
from muzikalniy_vorishka.gui.window import MainWindow


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])


def wait_for_worker(app: QApplication, window: MainWindow) -> None:
    deadline = time.monotonic() + 5
    while window.worker is not None and time.monotonic() < deadline:
        app.processEvents()
        QTest.qWait(10)
    assert window.worker is None


def test_csv_selection_and_background_results(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "library.csv"
    path.write_text("Artist,Track\nFirst,One\nSecond,Two\n", encoding="utf-8")
    calls: list[str] = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), "CSV"))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    def download(query: str, *_args: object) -> int:
        calls.append(query)
        return int(query.startswith("Second"))

    monkeypatch.setattr("muzikalniy_vorishka.gui.worker.spotify.download", download)
    window = MainWindow(Settings(output=tmp_path))
    window.select_source("Spotify")
    window.choose_csv()
    assert len(window.tracks) == 2
    assert not window.target.isEnabled()
    window.start_download()
    wait_for_worker(app, window)
    assert calls == ["First - One", "Second - Two"]
    assert "ошибок: 1" in window.status.text()
    assert "[err] Second - Two" in window.log.toPlainText()
    assert window.progress.value() == 2
    assert window.download_button.isEnabled()
    window.select_source("SoundCloud")
    assert not window.tracks and window.target.isEnabled()
    window.close()


def test_worker_error_is_shown_and_controls_restore(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, text: errors.append(text))

    def fail(*_args: object) -> int:
        raise RuntimeError("test failure")

    monkeypatch.setattr("muzikalniy_vorishka.gui.worker.spotify.download", fail)
    window = MainWindow(Settings(output=tmp_path))
    window.select_source("Spotify")
    window.target.setText("Artist - Song")
    window.start_download()
    wait_for_worker(app, window)
    assert errors == ["test failure"]
    assert window.download_button.isEnabled()
    assert "test failure" in window.log.toPlainText()
    assert window.progress.value() == 0
    window.close()


def test_settings_saved_without_mutating_original_on_validation_error(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[Settings] = []
    errors: list[str] = []
    monkeypatch.setattr(Settings, "save", lambda self: saved.append(self))
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, text: errors.append(text))
    settings = Settings(output=tmp_path, bitrate=320)
    dialog = SettingsDialog(settings)
    dialog.folder.setText("")
    dialog.save()
    assert errors and not saved and dialog.updated is None
    dialog.folder.setText(str(tmp_path))
    dialog.bitrate.setValue(192)
    dialog.save()
    assert saved and dialog.updated is saved[0]
    assert settings.bitrate == 320
    assert dialog.updated.bitrate == 192
