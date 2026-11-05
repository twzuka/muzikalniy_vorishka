"""Main desktop window."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QSizePolicy, QVBoxLayout, QWidget,
)

from muzikalniy_vorishka.common import open_folder
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.gui.settings_dialog import SettingsDialog
from muzikalniy_vorishka.gui.theme import stylesheet
from muzikalniy_vorishka.gui.worker import DownloadWorker
from muzikalniy_vorishka.gui.yandex_login_dialog import YandexLoginDialog
from muzikalniy_vorishka.gui.account_check import AccountCheckWorker
from muzikalniy_vorishka.gui.csv_review_dialog import CsvReviewDialog
from muzikalniy_vorishka.gui.track_details import track_details
from muzikalniy_vorishka.audio_report import audio_info
from muzikalniy_vorishka.sources import yandex
from muzikalniy_vorishka.track_list import read_csv_tracks

LOGO_PATH = Path(__file__).resolve().parents[2] / "assets" / "logo" / "cat-256.png"

HINTS = {
    "Яндекс Музыка": "Ссылка, ID или название трека",
    "Spotify": "Ссылка на трек, альбом, плейлист или название трека",
    "SoundCloud": "Ссылка на трек, сет, плейлист или название трека",
}


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = settings
        self.tracks: list[tuple[str, str]] = []
        self.worker: DownloadWorker | None = None
        self.account_worker: AccountCheckWorker | None = None
        self.account_info: str | None = None
        self.worker_mode = "download"
        self.review_data = None
        self.review_skipped = 0
        self.completed = False
        self.result_files: list[Path] = []
        self.account_kind = "unknown"
        self.journal_dialog: QDialog | None = None
        self.expanded_log: QPlainTextEdit | None = None
        self.setWindowTitle("Музыкальный воришка")
        self.setWindowIcon(QIcon(str(LOGO_PATH)))
        self.resize(900, 730)
        self.setMinimumSize(650, 690)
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
        self.logo = QLabel()
        self.logo.setObjectName("logo")
        self.logo.setAccessibleName("Логотип Музыкального воришки")
        self.logo.setFixedSize(48, 48)
        self.logo.setPixmap(QPixmap(str(LOGO_PATH)).scaled(
            48, 48, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation
        ))
        header.addWidget(self.logo)
        title = QLabel("Музыкальный воришка")
        title.setObjectName("title")
        header.addWidget(title, 1)
        self.settings_button = QPushButton("Настройки")
        self.settings_button.clicked.connect(self.open_settings)
        header.addWidget(self.settings_button)
        layout.addLayout(header)

        source_card, source_layout = self.card()
        source_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        source_header = QHBoxLayout()
        source_header.addWidget(self.section("01   ВЫБЕРИ ИСТОЧНИК"), 1)
        self.account_dot = QLabel("●")
        self.account_dot.setObjectName("accountDot")
        source_header.addWidget(self.account_dot)
        self.token_status = QLabel()
        self.token_status.setObjectName("hint")
        source_header.addWidget(self.token_status)
        self.token_button = QPushButton("Войти в Яндекс")
        self.token_button.clicked.connect(self.open_yandex_login)
        source_header.addWidget(self.token_button)
        self.check_account_button = QPushButton("Проверить")
        self.check_account_button.clicked.connect(self.check_yandex_account)
        source_header.addWidget(self.check_account_button)
        source_layout.addLayout(source_header)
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
        input_card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        input_layout.addWidget(self.section("02   ДОБАВЬ МУЗЫКУ"))
        self.hint = QLabel()
        self.hint.setObjectName("hint")
        input_layout.addWidget(self.hint)
        input_row = QHBoxLayout()
        self.target = QLineEdit()
        self.target.setObjectName("target")
        self.target.setMinimumHeight(38)
        self.target.returnPressed.connect(self.start_download)
        input_row.addWidget(self.target, 1)
        self.csv_button = QPushButton("Выбрать CSV")
        self.csv_button.setMinimumHeight(38)
        self.csv_button.clicked.connect(self.choose_csv)
        input_row.addWidget(self.csv_button)
        input_layout.addLayout(input_row)
        self.csv_frame = QFrame()
        self.csv_frame.setObjectName("csvSelection")
        self.csv_frame.setMinimumHeight(46)
        csv_row = QHBoxLayout(self.csv_frame)
        csv_row.setContentsMargins(10, 4, 4, 4)
        self.csv_label = QLabel("CSV не выбран")
        self.csv_label.setObjectName("hint")
        csv_row.addWidget(self.csv_label, 1)
        self.clear_csv_button = QPushButton("Убрать CSV")
        self.clear_csv_button.setMinimumHeight(38)
        self.clear_csv_button.setEnabled(False)
        self.clear_csv_button.clicked.connect(self.clear_csv)
        csv_row.addWidget(self.clear_csv_button)
        input_layout.addWidget(self.csv_frame)
        layout.addWidget(input_card)

        activity, activity_layout = self.card()
        activity_layout.addWidget(self.section("ХОД ЗАГРУЗКИ"))
        activity_row = QHBoxLayout()
        self.activity_art = QLabel()
        self.activity_art.setFixedSize(72, 72)
        self.activity_art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.activity_art.setAccessibleName("Обложка трека")
        activity_row.addWidget(self.activity_art)
        activity_text = QVBoxLayout()
        self.activity_title = QLabel("Всё готово к загрузке")
        self.activity_title.setObjectName("activityTitle")
        self.activity_title.setWordWrap(True)
        self.activity_title.setTextFormat(Qt.TextFormat.PlainText)
        self.activity_detail = QLabel("Добавь ссылку или выбери CSV")
        self.activity_detail.setObjectName("hint")
        self.activity_detail.setWordWrap(True)
        self.activity_detail.setTextFormat(Qt.TextFormat.PlainText)
        activity_text.addWidget(self.activity_title)
        activity_text.addWidget(self.activity_detail)
        self.format_note = QLabel()
        self.format_note.setObjectName("hint")
        self.format_note.setWordWrap(True)
        self.format_note.hide()
        activity_text.addWidget(self.format_note)
        activity_row.addLayout(activity_text, 1)
        self.open_file_button = QPushButton("Открыть файл")
        self.open_file_button.clicked.connect(self.open_result_file)
        self.open_file_button.hide()
        activity_row.addWidget(self.open_file_button)
        activity_layout.addLayout(activity_row)
        activity_layout.addStretch(1)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.progress.setValue(0)
        activity_layout.addWidget(self.progress)
        self.journal_button = QPushButton("▸  Подробный журнал")
        self.journal_button.setObjectName("journalButton")
        self.journal_button.setCheckable(True)
        self.journal_button.toggled.connect(self.toggle_journal)
        journal_controls = QHBoxLayout()
        journal_controls.addWidget(self.journal_button, 1)
        self.expand_journal_button = QPushButton("Развернуть")
        self.expand_journal_button.setToolTip("Открыть журнал в большом окне")
        self.expand_journal_button.clicked.connect(self.open_journal_window)
        journal_controls.addWidget(self.expand_journal_button)
        activity_layout.addLayout(journal_controls)
        self.log = QPlainTextEdit()
        self.log.setObjectName("download_log")
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(45)
        self.log.document().setMaximumBlockCount(5000)
        self.log.setPlaceholderText("Здесь появятся этапы и результаты загрузки")
        activity_layout.addWidget(self.log, 1)
        self.log.hide()
        layout.addWidget(activity, 1)
        self.reset_activity_art()
        footer = QHBoxLayout()
        labels = QVBoxLayout()
        self.status = QLabel("Всё готово")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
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
        self.stop_button = QPushButton("Остановить")
        self.stop_button.clicked.connect(self.stop_download)
        self.stop_button.hide()
        footer.addWidget(self.stop_button)
        layout.addLayout(footer)

    def apply_settings(self) -> None:
        self.setStyleSheet(stylesheet(self.settings))
        self.setWindowOpacity(self.settings.opacity)
        self.summary.setText(f"Запрошено: {self.settings.codec.upper()}, {self.settings.bitrate} кбит/с · {self.settings.output}")

    def select_source(self, name: str) -> None:
        self.source_buttons[name].setChecked(True)
        self.hint.setText(HINTS[name])
        self.target.setPlaceholderText(HINTS[name])
        self.token_button.setVisible(name == "Яндекс Музыка")
        self.token_status.setVisible(name == "Яндекс Музыка")
        self.account_dot.setVisible(name == "Яндекс Музыка")
        self.check_account_button.setVisible(name == "Яндекс Музыка" and bool(yandex.load_token(self.settings)))
        if name == "Яндекс Музыка":
            has_token = bool(yandex.load_token(self.settings))
            self.set_account_status("Проверяем вход…" if self.account_worker is not None else self.account_info or ("Вход не проверен" if has_token else "Вход не выполнен"))
            self.token_button.setText("Сменить" if has_token else "Войти")
            self.check_account_button.setEnabled(has_token and self.account_worker is None and self.worker is None)
        csv_available = name in {"Spotify", "Яндекс Музыка"}
        self.target.setEnabled(self.worker is None and (not csv_available or not self.tracks))
        self.csv_button.setVisible(csv_available)
        self.csv_frame.setVisible(csv_available and bool(self.tracks))
        self.csv_button.setEnabled(csv_available and self.worker is None)
        self.clear_csv_button.setEnabled(csv_available and bool(self.tracks) and self.worker is None)

    def open_yandex_login(self) -> None:
        dialog = YandexLoginDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.account_info = "Вход подтверждён"
            self.account_kind = "verified"
            self.set_account_status("Вход подтверждён")
            self.token_button.setText("Сменить")
            self.check_account_button.setVisible(True)
            self.check_account_button.setEnabled(True)

    def check_yandex_account(self) -> None:
        if self.account_worker is not None or self.worker is not None:
            return
        self.set_account_status("Проверяем вход…")
        self.check_account_button.setEnabled(False)
        self.token_button.setEnabled(False)
        self.account_worker = AccountCheckWorker(self.settings)
        self.account_worker.checked.connect(self.show_account_status)
        self.account_worker.finished.connect(self.account_check_finished)
        self.account_worker.start()

    def set_account_status(self, message: str) -> None:
        self.token_status.setToolTip(message)
        self.token_status.setText(self.token_status.fontMetrics().elidedText(message, Qt.TextElideMode.ElideRight, 170))
        state = "checking" if "Проверяем" in message else self.account_kind
        self.account_dot.setProperty("accountState", state)
        self.account_dot.setToolTip(message)
        self.account_dot.style().unpolish(self.account_dot)
        self.account_dot.style().polish(self.account_dot)

    def show_account_status(self, kind: str, message: str) -> None:
        self.account_info = message
        self.account_kind = "verified" if kind == "verified" else "attention"
        self.set_account_status(message)
        if kind == "unauthorized":
            self.token_button.setText("Войти")

    def account_check_finished(self) -> None:
        self.account_worker = None
        self.token_button.setEnabled(self.worker is None)
        self.check_account_button.setEnabled(self.worker is None and bool(yandex.load_token(self.settings)))

    def clear_csv(self) -> None:
        self.tracks.clear()
        self.csv_label.setText("CSV не выбран")
        self.csv_frame.hide()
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
        details += "\n\nТреки будут найдены по исполнителю и названию; версия может отличаться."
        if QMessageBox.question(self, "Список из CSV", details + "\n\nИспользовать этот список?") != QMessageBox.StandardButton.Yes:
            return
        self.tracks = tracks
        self.csv_label.setText(f"{Path(filename).name} · треков: {len(tracks)} · пропущено: {len(skipped)}")
        self.csv_frame.show()
        self.target.setEnabled(False)
        self.clear_csv_button.setEnabled(True)

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.updated is not None:
            self.settings.__dict__.update(dialog.updated.__dict__)
            self.apply_settings()

    def open_output(self) -> None:
        folders = {path.parent for path in self.result_files if path.is_file()}
        folder = next(iter(folders)) if len(folders) == 1 else self.settings.resolved_output()
        if not open_folder(folder):
            QMessageBox.warning(self, "Папка загрузки", "Не удалось открыть папку загрузки.")

    def reset_activity_art(self) -> None:
        self.activity_art.clear()
        self.activity_art.hide()

    def toggle_journal(self, expanded: bool) -> None:
        self.log.setVisible(expanded)
        self.journal_button.setText("▾  Подробный журнал" if expanded else "▸  Подробный журнал")

    def open_journal_window(self) -> None:
        if self.journal_dialog is None:
            self.journal_dialog = QDialog(self)
            self.journal_dialog.setWindowTitle("Журнал загрузки")
            self.journal_dialog.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
            self.journal_dialog.resize(900, 600)
            self.journal_dialog.setMinimumSize(500, 350)
            layout = QVBoxLayout(self.journal_dialog)
            self.expanded_log = QPlainTextEdit()
            self.expanded_log.setReadOnly(True)
            self.expanded_log.setPlaceholderText("Здесь появятся этапы и результаты загрузки")
            self.expanded_log.document().setMaximumBlockCount(5000)
            self.expanded_log.setPlainText(self.log.toPlainText())
            layout.addWidget(self.expanded_log)
            buttons = QHBoxLayout()
            buttons.addStretch()
            bottom_button = QPushButton("В конец")
            bottom_button.clicked.connect(self.scroll_journal_to_end)
            buttons.addWidget(bottom_button)
            close_button = QPushButton("Закрыть")
            close_button.clicked.connect(self.journal_dialog.close)
            buttons.addWidget(close_button)
            layout.addLayout(buttons)
        self.journal_dialog.show()
        self.journal_dialog.raise_()
        self.journal_dialog.activateWindow()
        self.scroll_journal_to_end()

    def scroll_journal_to_end(self) -> None:
        if self.expanded_log is not None:
            bar = self.expanded_log.verticalScrollBar()
            bar.setValue(bar.maximum())

    def open_result_file(self) -> None:
        if len(self.result_files) == 1 and not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.result_files[0].resolve()))):
            QMessageBox.warning(self, "Открыть файл", "Не удалось открыть файл.")

    def show_item(self, title: str) -> None:
        self.activity_title.setText(title)

    def receive_files(self, files) -> None:
        for filename in files:
            path = Path(filename)
            if path.is_file() and path not in self.result_files:
                self.result_files.append(path)

    def show_file_result(self) -> None:
        if len(self.result_files) != 1:
            if self.result_files:
                self.activity_title.setText(f"Подтверждено файлов: {len(self.result_files)}")
            return
        path = self.result_files[0]
        title, detail, artwork = track_details(path)
        self.activity_title.setText(title)
        self.activity_detail.setText(detail)
        _, container, codec = audio_info(path)
        requested = self.settings.codec.lower()
        actual = container.lower() if requested == "m4a" and container else codec
        if actual and requested != actual:
            self.format_note.setText(f"Запрошен {requested.upper()}, получен {detail}.")
            self.format_note.show()
        if artwork:
            pixmap = QPixmap()
            if pixmap.loadFromData(artwork):
                self.activity_art.setPixmap(pixmap.scaled(72, 72, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                self.activity_art.show()
        self.open_file_button.show()

    def start_download(self) -> None:
        if self.worker is not None:
            return
        value = self.target.text().strip()
        checked = self.source_group.checkedButton()
        if checked is None:
            return
        active_tracks = self.tracks if checked.text() != "SoundCloud" else []
        if not value and not active_tracks:
            QMessageBox.information(self, "Добавь музыку", "Введи ссылку или запрос.")
            return
        self.review_skipped = 0
        self.result_files = []
        self.open_file_button.hide()
        self.reset_activity_art()
        self.activity_title.setText("Поиск совпадений" if active_tracks else (value if "://" not in value else "Подготовка загрузки"))
        self.activity_detail.setText("Подготовка…")
        self.append_log("—— Новый запрос ——")
        self.start_worker(checked.text(), value, list(active_tracks), "preview" if active_tracks else "download")

    def start_worker(self, source: str, value: str, tracks: list, mode: str) -> None:
        self.worker_mode = mode
        self.review_data = None
        self.format_note.setVisible(mode == "download" and self.settings.codec.lower() == "aac")
        if mode == "download" and self.settings.codec.lower() == "aac":
            self.format_note.setText("AAC — кодек; M4A — формат файла, в котором он может храниться.")
        self.status.setText("Ищем совпадения…" if mode == "preview" else "Подготовка загрузки…")
        self.completed = False
        self.progress.setRange(0, 0)
        self.set_controls_enabled(False)
        self.worker = DownloadWorker(source, value, tracks, replace(self.settings), mode=mode)
        self.worker.message.connect(self.append_log)
        self.worker.progress_changed.connect(self.show_progress)
        self.worker.result.connect(self.show_result)
        self.worker.stage.connect(self.show_stage)
        self.worker.item.connect(self.show_item)
        self.worker.files.connect(self.receive_files)
        self.worker.review.connect(self.receive_review)
        self.worker.finished.connect(self.download_finished)
        self.worker.start()

    def stop_download(self) -> None:
        if self.worker is not None:
            self.stop_button.setEnabled(False)
            self.status.setText("Останавливаем поиск…" if self.worker_mode == "preview" else "Останавливаем загрузку…")
            self.worker.requestInterruption()

    def set_controls_enabled(self, enabled: bool) -> None:
        self.settings_button.setEnabled(enabled)
        self.token_button.setEnabled(enabled and self.account_worker is None)
        self.check_account_button.setEnabled(enabled and self.account_worker is None and bool(yandex.load_token(self.settings)))
        self.download_button.setEnabled(enabled)
        self.download_button.setVisible(enabled)
        self.stop_button.setVisible(not enabled)
        self.stop_button.setEnabled(not enabled)
        for button in self.source_buttons.values():
            button.setEnabled(enabled)
        self.target.setEnabled(enabled and (self.source_buttons["SoundCloud"].isChecked() or not self.tracks))
        self.csv_button.setEnabled(enabled and not self.source_buttons["SoundCloud"].isChecked())
        self.clear_csv_button.setEnabled(enabled and bool(self.tracks))

    def show_progress(self, done: int, total: int) -> None:
        self.progress.setRange(0, total)
        self.progress.setValue(done)
        if self.worker is None or not self.worker.isInterruptionRequested():
            self.status.setText(f"{'Найдено' if self.worker_mode == 'preview' else 'Обработано'} {done} из {total}")

    def show_stage(self, message: str) -> None:
        if self.worker is not None and not self.worker.isInterruptionRequested():
            self.status.setText(message)
            self.activity_detail.setText(message)

    def append_log(self, message: str) -> None:
        for prefix, label in (("[ok]", "✓"), ("[err]", "Ошибка:"), ("[warn]", "Внимание:"), ("[skip]", "Пропущено:"), ("[..]", "•")):
            if message.startswith(prefix):
                message = f"{label} {message[len(prefix):].strip()}"
                break
        self.log.appendPlainText(message)
        if self.expanded_log is not None:
            self.expanded_log.appendPlainText(message)

    def receive_review(self, rows) -> None:
        self.review_data = rows

    def show_result(self, kind: str, message: str) -> None:
        if kind == "cancelled":
            self.status.setText("Поиск остановлен" if self.worker_mode == "preview" else message)
            self.append_log("Поиск остановлен." if self.worker_mode == "preview" else "Загрузка остановлена. Уже скачанные файлы сохранены.")
        elif kind == "error":
            self.status.setText("Не удалось завершить загрузку")
            self.append_log(f"Ошибка: {message}")
            QMessageBox.critical(self, "Ошибка загрузки", message)
        else:
            self.completed = kind == "finished"
            self.status.setText(message + (f" · не выбрано: {self.review_skipped}" if self.review_skipped else ""))
        self.activity_detail.setText(self.status.text())
        self.format_note.hide()
        if self.worker_mode == "download":
            self.show_file_result()

    def download_finished(self) -> None:
        if self.progress.maximum() == 0:
            self.progress.setRange(0, 1)
            self.progress.setValue(1 if self.completed else 0)
        review = self.review_data
        mode = self.worker_mode
        self.worker = None
        self.review_data = None
        self.set_controls_enabled(True)
        if mode == "preview" and review is not None:
            if not review:
                self.status.setText("Совпадений для проверки нет")
                return
            source = self.source_group.checkedButton().text()
            dialog = CsvReviewDialog(review, source, self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                selected = dialog.selected_tracks()
                self.review_skipped = len(review) - len(selected)
                if self.review_skipped:
                    self.append_log(f"Не выбрано для загрузки: {self.review_skipped}")
                if selected:
                    self.start_worker(source, "", selected, "download")
                    return
            self.status.setText("Проверка совпадений отменена")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.account_worker is not None and self.account_worker.isRunning():
            QMessageBox.information(self, "Проверка входа", "Дождись завершения проверки входа перед закрытием окна.")
            event.ignore()
            return
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self, "Загрузка продолжается", "Дождись завершения загрузки перед закрытием окна.")
            event.ignore()
            return
        event.accept()
