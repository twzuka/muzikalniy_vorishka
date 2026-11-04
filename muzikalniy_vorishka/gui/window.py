"""Main desktop window."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QVBoxLayout, QWidget,
)

from muzikalniy_vorishka.common import open_folder
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.gui.settings_dialog import SettingsDialog
from muzikalniy_vorishka.gui.theme import stylesheet
from muzikalniy_vorishka.gui.worker import DownloadWorker
from muzikalniy_vorishka.track_list import read_csv_tracks

HINTS = {
    "Яндекс Музыка": "Ссылка, ID или название трека",
    "Spotify": "Ссылка на трек, альбом, плейлист или название трека",
    "SoundCloud": "Ссылка на трек, сет или плейлист",
}


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.tracks: list[tuple[str, str]] = []
        self.worker: DownloadWorker | None = None
        self.completed = False
        self.setWindowTitle("Музыкальный воришка")
        self.resize(900, 730)
        self.setMinimumSize(650, 560)
        self._build()
        self.apply_settings()
        self.select_source("Яндекс Музыка")

    @staticmethod
    def card() -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("card")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(9)
        return frame, layout

    @staticmethod
    def section(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("section")
        return label

    def _build(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(12)
        header = QHBoxLayout()
        title = QLabel("Музыкальный воришка")
        title.setObjectName("title")
        header.addWidget(title, 1)
        self.settings_button = QPushButton("Настройки")
        self.settings_button.clicked.connect(self.open_settings)
        header.addWidget(self.settings_button)
        layout.addLayout(header)

        source_card, source_layout = self.card()
        source_layout.addWidget(self.section("01   ВЫБЕРИ ИСТОЧНИК"))
        sources = QHBoxLayout()
        self.source_group = QButtonGroup(self)
        self.source_buttons: dict[str, QPushButton] = {}
        for source in HINTS:
            button = QPushButton(source)
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, name=source: self.select_source(name))
            self.source_group.addButton(button)
            self.source_buttons[source] = button
            sources.addWidget(button)
        source_layout.addLayout(sources)
        layout.addWidget(source_card)

        input_card, input_layout = self.card()
        input_layout.addWidget(self.section("02   ДОБАВЬ МУЗЫКУ"))
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        input_layout.addWidget(self.hint)
        input_row = QHBoxLayout()
        self.target = QLineEdit()
        self.target.setObjectName("target")
        self.target.returnPressed.connect(self.start_download)
        input_row.addWidget(self.target, 1)
        self.csv_button = QPushButton("Выбрать CSV")
        self.csv_button.clicked.connect(self.choose_csv)
        input_row.addWidget(self.csv_button)
        input_layout.addLayout(input_row)
        csv_row = QHBoxLayout()
        self.csv_label = QLabel("CSV не выбран")
        self.csv_label.setObjectName("hint")
        csv_row.addWidget(self.csv_label, 1)
        self.clear_csv_button = QPushButton("Убрать CSV")
        self.clear_csv_button.clicked.connect(self.clear_csv)
        csv_row.addWidget(self.clear_csv_button)
        input_layout.addLayout(csv_row)
        layout.addWidget(input_card)

        activity, activity_layout = self.card()
        activity_layout.addWidget(self.section("ХОД ЗАГРУЗКИ"))
        self.log = QPlainTextEdit()
        self.log.setObjectName("download_log")
        self.log.setReadOnly(True)
        activity_layout.addWidget(self.log, 1)
        layout.addWidget(activity, 1)

        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        footer = QHBoxLayout()
        labels = QVBoxLayout()
        self.status = QLabel("Всё готово")
        self.status.setObjectName("status")
        self.summary = QLabel()
        self.summary.setObjectName("hint")
        self.summary.setWordWrap(True)
        labels.addWidget(self.status)
        labels.addWidget(self.summary)
        footer.addLayout(labels, 1)
        open_button = QPushButton("Открыть папку")
        open_button.clicked.connect(self.open_output)
        footer.addWidget(open_button)
        self.download_button = QPushButton("Скачать →")
        self.download_button.setObjectName("primary")
        self.download_button.clicked.connect(self.start_download)
        footer.addWidget(self.download_button)
        layout.addLayout(footer)

    def apply_settings(self) -> None:
        self.setStyleSheet(stylesheet(self.settings))
        self.setWindowOpacity(self.settings.opacity)
        self.summary.setText(f"{self.settings.codec.upper()} · {self.settings.bitrate} кбит/с · {self.settings.output}")

    def select_source(self, name: str) -> None:
        self.source_buttons[name].setChecked(True)
        self.hint.setText(HINTS[name])
        self.target.setPlaceholderText(HINTS[name])
        if name != "Spotify":
            self.clear_csv()
        self.csv_button.setEnabled(name == "Spotify" and self.worker is None)

    def clear_csv(self) -> None:
        self.tracks.clear()
        self.csv_label.setText("CSV не выбран")
        self.target.setEnabled(True)
        self.clear_csv_button.setEnabled(False)

    def choose_csv(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(self, "Выбери список треков", "", "CSV (*.csv)")
        if not filename:
            return
        try:
            tracks, skipped = read_csv_tracks(Path(filename))
            if not tracks:
                raise ValueError("В файле нет строк с исполнителем и названием трека")
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Не удалось прочитать CSV", str(exc))
            return
        preview = "\n".join(f"• {artist} — {title}" for artist, title in tracks[:5])
        details = f"Найдено треков: {len(tracks)}. Пропущено строк: {len(skipped)}.\n\n{preview}"
        if len(tracks) > 5:
            details += "\n…"
        if QMessageBox.question(self, "Список из CSV", details + "\n\nИспользовать этот список?") != QMessageBox.StandardButton.Yes:
            return
        self.tracks = tracks
        self.csv_label.setText(f"{Path(filename).name} · треков: {len(tracks)} · пропущено: {len(skipped)}")
        self.target.setEnabled(False)
        self.clear_csv_button.setEnabled(True)

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.updated is not None:
            self.settings.__dict__.update(dialog.updated.__dict__)
            self.apply_settings()

    def open_output(self) -> None:
        if not open_folder(self.settings.resolved_output()):
            QMessageBox.warning(self, "Папка загрузки", "Не удалось открыть папку загрузки.")

    def start_download(self) -> None:
        if self.worker is not None:
            return
        value = self.target.text().strip()
        if not value and not self.tracks:
            QMessageBox.information(self, "Добавь музыку", "Введи ссылку или запрос.")
            return
        checked = self.source_group.checkedButton()
        if checked is None:
            return
        self.log.appendPlainText("—— Новый запрос ——")
        self.status.setText("Загрузка…")
        self.completed = False
        self.progress.setRange(0, 0)
        self.set_controls_enabled(False)
        self.worker = DownloadWorker(checked.text(), value, list(self.tracks), replace(self.settings))
        self.worker.message.connect(self.log.appendPlainText)
        self.worker.progress_changed.connect(self.show_progress)
        self.worker.result.connect(self.show_result)
        self.worker.finished.connect(self.download_finished)
        self.worker.start()

    def set_controls_enabled(self, enabled: bool) -> None:
        self.settings_button.setEnabled(enabled)
        self.download_button.setEnabled(enabled)
        for button in self.source_buttons.values():
            button.setEnabled(enabled)
        self.target.setEnabled(enabled and not self.tracks)
        self.csv_button.setEnabled(enabled and self.source_buttons["Spotify"].isChecked())
        self.clear_csv_button.setEnabled(enabled and bool(self.tracks))

    def show_progress(self, done: int, total: int) -> None:
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        self.status.setText(f"Обработка {done} из {total}")

    def show_result(self, kind: str, message: str) -> None:
        if kind == "error":
            self.status.setText("Не удалось завершить загрузку")
            self.log.appendPlainText(f"Ошибка: {message}")
            QMessageBox.critical(self, "Ошибка загрузки", message)
        else:
            self.completed = True
            self.status.setText(message)

    def download_finished(self) -> None:
        if self.progress.maximum() == 0:
            self.progress.setRange(0, 1)
            self.progress.setValue(1 if self.completed else 0)
        self.worker = None
        self.set_controls_enabled(True)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self, "Загрузка продолжается", "Дождись завершения загрузки перед закрытием окна.")
            event.ignore()
            return
        event.accept()
