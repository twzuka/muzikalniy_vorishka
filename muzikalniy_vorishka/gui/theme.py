"""Colors and Qt stylesheet for the desktop interface."""

from __future__ import annotations

from muzikalniy_vorishka.config import Settings

THEMES = {
    "violet": ("#111318", "#1b1d27", "#a09db3"),
    "github": ("#0d1117", "#161b22", "#9da6b1"),
    "tokyo": ("#1a1b26", "#24283b", "#a3accb"),
    "notion": ("#191918", "#242422", "#aeaea5"),
    "fox": ("#1b2028", "#252e3a", "#a2aebe"),
    "mono": ("#10141f", "#1a2230", "#a1adc0"),
}


def stylesheet(settings: Settings) -> str:
    bg, panel, muted = THEMES.get(settings.theme, THEMES["violet"])
    accent = settings.accent_color
    red, green, blue = (int(accent[i:i+2], 16) for i in (1, 3, 5))
    accent_text = "#111318" if red * 299 + green * 587 + blue * 114 > 145000 else "#ffffff"
    return f"""
        QWidget {{ background: {bg}; color: #f4f2fa; font-family: 'Segoe UI'; font-size: 10pt; }}
        QFrame#card {{ background: {panel}; border: 1px solid #303241; border-radius: 12px; }}
        QFrame#card QLabel, QFrame#card QCheckBox {{ background: transparent; }}
        QLabel#title {{ font-size: 22pt; font-weight: 700; }}
        QLabel#section {{ color: {muted}; font-size: 9pt; font-weight: 700; }}
        QLabel#hint {{ color: {muted}; }}
        QPushButton {{ background: {panel}; border: 1px solid #39394a; border-radius: 8px; padding: 9px 15px; font-weight: 600; }}
        QPushButton:hover {{ border-color: {accent}; }}
        QPushButton:disabled {{ color: #6e6e7a; border-color: #30303a; }}
        QPushButton#primary, QPushButton:checked {{ background: {accent}; color: {accent_text}; border-color: {accent}; }}
        QPushButton#primary:hover {{ border: 2px solid #f4f2fa; padding: 8px 14px; }}
        QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{ background: {bg}; border: 1px solid #39394a; border-radius: 7px; padding: 8px; selection-background-color: {accent}; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {accent}; }}
        QProgressBar {{ background: {panel}; border: none; border-radius: 3px; min-height: 6px; max-height: 6px; text-align: center; }}
        QProgressBar::chunk {{ background: {accent}; border-radius: 3px; }}
    """
