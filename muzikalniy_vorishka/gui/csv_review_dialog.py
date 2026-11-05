"""Review search results for a CSV before downloading."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout,
)


class CsvReviewDialog(QDialog):
    def __init__(self, rows: list[dict], source: str, parent=None) -> None:
        super().__init__(parent)
        self.rows = rows
        self.choices: list[QComboBox] = []
        self.setWindowTitle("Проверка совпадений")
        self.resize(850, 480)
        layout = QVBoxLayout(self)
        label = QLabel("Проверь найденные треки. Выбери другой вариант или пропусти строку.")
        label.setWordWrap(True)
        layout.addWidget(label)
        if source == "Spotify":
            note = QLabel("Spotify показывает данные трека; версия аудио из другого источника может отличаться.")
            note.setObjectName("hint")
            note.setWordWrap(True)
            layout.addWidget(note)
        self.table = QTableWidget(len(rows), 2)
        self.table.setHorizontalHeaderLabels(["В CSV", "Найдено — выбери вариант"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for index, row in enumerate(rows):
            self.table.setItem(index, 0, QTableWidgetItem(f"{row['artist']} — {row['title']}"))
            choice = QComboBox()
            for candidate in row["candidates"]:
                choice.addItem(candidate["label"], candidate["target"])
            choice.addItem("Пропустить" if row["candidates"] else row.get("error") or "Не найдено — пропустить", None)
            choice.currentIndexChanged.connect(self.update_count)
            self.table.setCellWidget(index, 1, choice)
            self.table.setRowHeight(index, max(42, choice.sizeHint().height() + 8))
            self.choices.append(choice)
        layout.addWidget(self.table, 1)
        self.count = QLabel()
        layout.addWidget(self.count)
        buttons = QDialogButtonBox()
        self.start_button = buttons.addButton("Скачать выбранные", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Отмена", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.update_count()

    def selected_tracks(self) -> list[tuple[str, str, str]]:
        return [
            (row["artist"], row["title"], choice.currentData())
            for row, choice in zip(self.rows, self.choices) if choice.currentData()
        ]

    def update_count(self, *_args) -> None:
        count = len(self.selected_tracks())
        self.count.setText(f"К загрузке: {count} из {len(self.rows)}")
        self.start_button.setEnabled(count > 0)
