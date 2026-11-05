"""Settings dialog shared by the desktop window."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSlider,
    QSpinBox, QVBoxLayout,
)
from PySide6.QtCore import Qt

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.gui.theme import THEMES


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, parent=None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.updated: Settings | None = None
        self.setWindowTitle("Настройки")
        self.setMinimumWidth(480)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)

        self.folder = QLineEdit(str(settings.output))
        self.folder.setObjectName("output_folder")
        choose = QPushButton("Выбрать…")
        choose.clicked.connect(self.choose_folder)
        folder_row = QHBoxLayout()
        folder_row.addWidget(self.folder, 1)
        folder_row.addWidget(choose)
        form.addRow("Папка загрузки", folder_row)

        self.codec = QComboBox()
        self.codec.addItems(["mp3", "aac", "m4a", "opus"])
        self.codec.setCurrentText(settings.codec)
        form.addRow("Желаемый формат", self.codec)
        self.bitrate = QSpinBox()
        self.bitrate.setRange(32, 320)
        self.bitrate.setSuffix(" кбит/с")
        self.bitrate.setValue(settings.bitrate)
        form.addRow("Желаемый битрейт", self.bitrate)
        quality_hint = QLabel("Доступный формат и качество зависят от источника.")
        quality_hint.setWordWrap(True)
        quality_hint.setObjectName("hint")
        form.addRow("", quality_hint)
        self.skip = QCheckBox("Пропускать существующие файлы")
        self.skip.setChecked(settings.skip_existing)
        form.addRow("", self.skip)
        self.theme = QComboBox()
        self.theme.addItems(list(THEMES))
        self.theme.setCurrentText(settings.theme if settings.theme in THEMES else "violet")
        form.addRow("Тема", self.theme)
        self.accent = settings.accent_color
        self.color_label = QLabel(self.accent)
        color_button = QPushButton("Выбрать цвет…")
        color_button.clicked.connect(self.choose_color)
        color_row = QHBoxLayout()
        color_row.addWidget(self.color_label, 1)
        color_row.addWidget(color_button)
        form.addRow("Акцент", color_row)
        self.opacity = QSlider(Qt.Orientation.Horizontal)
        self.opacity.setRange(75, 100)
        self.opacity.setValue(round(settings.opacity * 100))
        self.opacity_label = QLabel(f"{self.opacity.value()}%")
        self.opacity.valueChanged.connect(lambda value: self.opacity_label.setText(f"{value}%"))
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(self.opacity, 1)
        opacity_row.addWidget(self.opacity_label)
        form.addRow("Непрозрачность", opacity_row)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Папка загрузки", self.folder.text())
        if path:
            self.folder.setText(path)

    def choose_color(self) -> None:
        from PySide6.QtGui import QColor

        color = QColorDialog.getColor(QColor(self.accent), self, "Акцентный цвет")
        if color.isValid():
            self.accent = color.name()
            self.color_label.setText(self.accent)

    def save(self) -> None:
        try:
            if not self.folder.text().strip():
                raise ValueError("Укажи папку загрузки")
            updated = replace(
                self.settings, output=Path(self.folder.text().strip()).expanduser(),
                codec=self.codec.currentText(), bitrate=self.bitrate.value(),
                skip_existing=self.skip.isChecked(), theme=self.theme.currentText(),
                accent_color=self.accent, opacity=self.opacity.value() / 100,
            )
            updated.output = updated.resolved_output()
            updated.validate()
            updated.output.mkdir(parents=True, exist_ok=True)
            updated.save()
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Не удалось сохранить настройки", str(exc))
            return
        self.updated = updated
        self.accept()
