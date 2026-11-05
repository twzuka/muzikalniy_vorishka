"""Guided Yandex Music sign-in using the device authorization flow."""

from __future__ import annotations

from dataclasses import replace
import os

from PySide6.QtCore import QThread, Qt, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.sources import yandex


def _yandex_url(value: str) -> QUrl | None:
    url = QUrl(value)
    host = url.host().lower().rstrip(".")
    allowed = any(host == domain or host.endswith("." + domain) for domain in ("yandex.ru", "yandex.com", "ya.ru"))
    if not url.isValid() or url.scheme().lower() != "https" or not allowed or url.userInfo():
        return None
    return url


class LoginWorker(QThread):
    code_received = Signal(str, str)

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.settings = replace(settings)
        self.token: str | None = None

    def run(self) -> None:
        def on_code(code) -> None:
            if not self.isInterruptionRequested():
                self.code_received.emit(str(code.verification_url), str(code.user_code))

        try:
            token = yandex.device_auth(self.settings, on_code, self.isInterruptionRequested)
            if not self.isInterruptionRequested():
                self.token = token
        except Exception:
            # Authentication exceptions may contain sensitive response details.
            pass


class YandexLoginDialog(QDialog):
    def __init__(self, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.worker: LoginWorker | None = None
        self.cancel_requested = False
        self.url: QUrl | None = None
        self.setWindowTitle("Вход в Яндекс Музыку")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        instructions = QLabel("1. Открой страницу Яндекса.\n2. Введи код и подтверди вход в аккаунт.\n3. Вернись в программу — вход завершится автоматически.")
        instructions.setWordWrap(True)
        layout.addWidget(instructions)
        self.status = QLabel("Получаем код для входа…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.code = QLabel("")
        self.code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.code.setStyleSheet("font-size: 20pt; font-weight: 700;")
        layout.addWidget(self.code)
        self.address = QLabel("")
        self.address.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.address.setWordWrap(True)
        layout.addWidget(self.address)
        buttons = QHBoxLayout()
        self.open_button = QPushButton("Открыть страницу")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self.open_page)
        buttons.addWidget(self.open_button)
        self.copy_button = QPushButton("Скопировать код")
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self.copy_code)
        buttons.addWidget(self.copy_button)
        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.clicked.connect(self.reject)
        buttons.addWidget(self.cancel_button)
        layout.addLayout(buttons)
        self._start()

    def _start(self) -> None:
        self.worker = LoginWorker(self.settings)
        self.worker.code_received.connect(self.show_code)
        self.worker.finished.connect(self.auth_finished)
        self.worker.start()

    def show_code(self, address: str, code: str) -> None:
        if self.cancel_requested:
            return
        self.url = _yandex_url(address)
        if self.url is None:
            self.status.setText("Не удалось проверить адрес страницы Яндекса. Отмени вход и попробуй снова.")
            return
        self.code.setText(code)
        self.address.setText(self.url.toDisplayString())
        self.status.setText("Введи этот код на странице Яндекса:")
        self.open_button.setEnabled(True)
        self.copy_button.setEnabled(bool(code))

    def open_page(self) -> None:
        if self.url and not QDesktopServices.openUrl(self.url):
            self.status.setText("Не удалось открыть браузер. Открой указанный адрес вручную.")

    def copy_code(self) -> None:
        QApplication.clipboard().setText(self.code.text())

    def auth_finished(self) -> None:
        worker = self.worker
        self.worker = None
        if self.cancel_requested:
            super().reject()
            return
        if worker and worker.token:
            try:
                yandex.save_token(worker.token, self.settings.ym_token_file)
            except (OSError, ValueError):
                self.status.setText("Не удалось сохранить данные входа. Проверь доступ к папке пользователя.")
                return
            self.settings.ym_token = worker.token
            if any(os.environ.get(name) for name in ("MUZIKALNIY_VORISHKA_TOKEN", "YANDEX_MUSIC_TOKEN")):
                QMessageBox.warning(
                    self, "Данные входа сохранены",
                    "При следующем запуске токен из переменной окружения имеет приоритет. "
                    "Чтобы использовать новый вход, убери старый токен из переменной окружения.",
                )
            super().accept()
            return
        self.open_button.setEnabled(False)
        self.copy_button.setEnabled(False)
        self.status.setText("Не удалось завершить вход. Проверь интернет или попробуй войти ещё раз.")
        self.cancel_button.setText("Закрыть")

    def reject(self) -> None:
        if self.worker is not None:
            self.cancel_requested = True
            self.status.setText("Отменяем вход…")
            self.open_button.setEnabled(False)
            self.copy_button.setEnabled(False)
            self.cancel_button.setEnabled(False)
            self.worker.requestInterruption()
            return
        super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.worker is not None:
            self.reject()
            event.ignore()
        else:
            event.accept()
