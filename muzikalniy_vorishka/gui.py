"""Dark block-based desktop interface with configurable accent themes."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import colorchooser, messagebox, ttk
from pathlib import Path
from typing import Callable

from muzikalniy_vorishka.common import open_folder
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.sources import soundcloud, spotify, yandex

THEMES: dict[str, dict[str, str]] = {
    "violet": {"name": "Violet", "bg": "#111318", "panel": "#181b22", "muted": "#767b8b"},
    "github": {"name": "GitHub", "bg": "#0d1117", "panel": "#161b22", "muted": "#8b949e"},
    "tokyo": {"name": "Tokyo Night", "bg": "#1a1b26", "panel": "#24283b", "muted": "#7982a9"},
    "notion": {"name": "Notionish", "bg": "#191918", "panel": "#242422", "muted": "#8b8b83"},
    "fox": {"name": "Fox", "bg": "#1b2028", "panel": "#252e3a", "muted": "#8d9bab"},
    "mono": {"name": "Monochrome", "bg": "#10141f", "panel": "#1a2230", "muted": "#8b94a7"},
}


def _contrast_color(hex_color: str) -> str:
    value = hex_color.lstrip("#")
    red, green, blue = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return "#111318" if (red * 299 + green * 587 + blue * 114) > 145000 else "#ffffff"


def _colors(settings: Settings) -> dict[str, str]:
    theme = THEMES.get(settings.theme, THEMES["violet"])
    return {
        **theme,
        "accent": settings.accent_color,
        "accent_text": _contrast_color(settings.accent_color),
        "text": "#f1f3f7",
        "subtext": "#b4bac7",
        "danger": "#ff6b81",
        "success": "#43d19e",
    }


def _button(parent: tk.Widget, text: str, command: Callable[[], None], colors: dict[str, str], **kwargs: object) -> tk.Button:
    return tk.Button(
        parent,
        text=text,
        command=command,
        bg=colors["panel"],
        fg=colors["text"],
        activebackground=colors["accent"],
        activeforeground=colors["accent_text"],
        relief="flat",
        bd=0,
        cursor="hand2",
        font=("Segoe UI", 10),
        padx=14,
        pady=8,
        **kwargs,
    )


def _panel(parent: tk.Widget, colors: dict[str, str], **kwargs: object) -> tk.Frame:
    return tk.Frame(
        parent,
        bg=colors["panel"],
        highlightbackground=colors["accent"],
        highlightcolor=colors["accent"],
        highlightthickness=1,
        bd=0,
        **kwargs,
    )


def run_gui(settings: Settings) -> int:
    root = tk.Tk()
    root.title("muzikalniy_vorishka")
    root.minsize(720, 560)
    root.geometry("860x650")
    root.rowconfigure(3, weight=1)
    root.columnconfigure(0, weight=1)

    source = tk.StringVar(value="Яндекс Музыка")
    target = tk.StringVar()
    status = tk.StringVar(value="Готово к загрузке")
    running = False
    ttk_style = ttk.Style(root)
    try:
        ttk_style.theme_use("clam")
    except tk.TclError:
        pass
    ttk_style.configure(
        "Accent.Horizontal.TProgressbar",
        troughcolor="#111318",
        background=settings.accent_color,
        bordercolor="#111318",
        lightcolor=settings.accent_color,
        darkcolor=settings.accent_color,
    )
    ttk_style.configure(
        "Theme.TCombobox",
        fieldbackground="#111318",
        background=settings.accent_color,
        foreground="#f1f3f7",
        bordercolor=settings.accent_color,
        arrowcolor=settings.accent_color,
    )

    def apply_window_style() -> tuple[dict[str, str], tk.Frame]:
        colors = _colors(settings)
        root.configure(bg=colors["bg"])
        try:
            root.attributes("-alpha", settings.opacity)
        except tk.TclError:
            pass
        shell = tk.Frame(root, bg=colors["bg"])
        shell.grid(row=0, column=0, rowspan=6, sticky="nsew", padx=18, pady=16)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(3, weight=1)
        return colors, shell

    colors, shell = apply_window_style()

    banner = _panel(shell, colors)
    banner.grid(row=0, column=0, sticky="ew", pady=(0, 12))
    tk.Label(
        banner, text="muzikalniy_vorishka", bg=colors["panel"], fg=colors["accent"],
        font=("Consolas", 20, "bold"), pady=12,
    ).pack()
    tk.Label(
        banner, text="♫  music downloader  ♫", bg=colors["panel"], fg=colors["text"],
        font=("Consolas", 11, "bold"),
    ).pack(pady=(0, 10))
    tk.Label(
        banner, text="для личного офлайн-прослушивания  ·  соблюдайте авторские права",
        bg=colors["panel"], fg=colors["muted"], font=("Segoe UI", 9),
    ).pack(pady=(0, 12))

    status_panel = _panel(shell, colors)
    status_panel.grid(row=1, column=0, sticky="ew", pady=(0, 12))
    status_panel.columnconfigure(0, weight=1)
    tk.Label(
        status_panel,
        text=f"ВЫХОД  {settings.output}    ·    ФОРМАТ  {settings.codec}    ·    БИТ  {settings.bitrate}",
        bg=colors["panel"], fg=colors["subtext"], anchor="w", font=("Consolas", 9),
        padx=12, pady=9,
    ).grid(row=0, column=0, sticky="ew")
    _button(status_panel, "⚙ Настройки", lambda: open_settings(), colors).grid(
        row=0, column=1, padx=8, pady=4
    )

    source_panel = _panel(shell, colors)
    source_panel.grid(row=2, column=0, sticky="ew", pady=(0, 12))
    source_panel.columnconfigure((0, 1, 2), weight=1)
    tk.Label(
        source_panel, text="ОТКУДА СКАЧАТЬ?", bg=colors["panel"], fg=colors["accent"],
        font=("Consolas", 10, "bold"),
    ).grid(row=0, column=0, columnspan=3, pady=(10, 4))

    source_buttons: dict[str, tk.Button] = {}
    for index, name in enumerate(("Яндекс Музыка", "Spotify", "SoundCloud")):
        source_buttons[name] = _button(
            source_panel, f"{index + 1}   {name}",
            lambda item=name: select_source(item), colors,
        )
        source_buttons[name].grid(row=1, column=index, sticky="ew", padx=6, pady=(2, 12))

    input_panel = _panel(shell, colors)
    input_panel.grid(row=3, column=0, sticky="nsew", pady=(0, 12))
    input_panel.columnconfigure(0, weight=1)
    input_panel.rowconfigure(2, weight=1)
    tk.Label(
        input_panel, textvariable=source, bg=colors["panel"], fg=colors["text"],
        font=("Segoe UI", 12, "bold"), anchor="w",
    ).grid(row=0, column=0, sticky="ew", padx=16, pady=(15, 4))
    tk.Label(
        input_panel, text="Ссылка, ID или поисковый запрос", bg=colors["panel"], fg=colors["muted"],
        font=("Segoe UI", 9), anchor="w",
    ).grid(row=1, column=0, sticky="ew", padx=16)
    entry = tk.Entry(
        input_panel, textvariable=target, bg=colors["bg"], fg=colors["text"],
        insertbackground=colors["accent"], relief="flat", font=("Segoe UI", 12),
    )
    entry.grid(row=2, column=0, sticky="ew", padx=16, pady=12, ipady=10)
    entry.focus_set()

    output = tk.Text(
        input_panel, height=7, state="disabled", bg=colors["bg"], fg=colors["subtext"],
        insertbackground=colors["accent"], relief="flat", font=("Consolas", 9),
    )
    output.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 15))

    footer = tk.Frame(shell, bg=colors["bg"])
    footer.grid(row=4, column=0, sticky="ew")
    footer.columnconfigure(0, weight=1)
    tk.Label(footer, textvariable=status, bg=colors["bg"], fg=colors["muted"], anchor="w").grid(
        row=0, column=0, sticky="w"
    )
    progress = ttk.Progressbar(
        footer, mode="determinate", maximum=1, style="Accent.Horizontal.TProgressbar"
    )
    progress.grid(row=1, column=0, sticky="ew", pady=(6, 0))
    download_button = _button(footer, "Скачать", lambda: start(), colors)
    download_button.grid(row=0, column=1, rowspan=2, padx=(14, 0))

    def select_source(name: str) -> None:
        source.set(name)
        for item, button in source_buttons.items():
            button.configure(
                bg=colors["accent"] if item == name else colors["panel"],
                fg=colors["accent_text"] if item == name else colors["text"],
            )

    def write_now(message: str) -> None:
        output.configure(state="normal")
        output.insert("end", message + "\n")
        output.see("end")
        output.configure(state="disabled")

    def write(message: str) -> None:
        root.after(0, write_now, message)

    def set_running(value: bool) -> None:
        nonlocal running
        running = value
        download_button.configure(state="disabled" if value else "normal")
        progress.configure(mode="indeterminate" if value else "determinate")
        if value:
            progress.start(12)
        else:
            progress.stop()

    def worker() -> None:
        try:
            value = target.get().strip()
            if not value:
                raise ValueError("Введите ссылку или запрос")
            selected = source.get()
            if selected == "Яндекс Музыка":
                client = yandex.create_client(settings, write)
                track = yandex.get_track(client, value)
                result = yandex.download_track(track, settings, write)
                if not result:
                    raise RuntimeError("Трек не скачан")
            elif selected == "Spotify":
                if spotify.download(value, settings, write) != 0:
                    raise RuntimeError("Spotify не создал аудиофайл")
            else:
                ok, failed = soundcloud.download_url(value, settings, write)
                if not ok or failed:
                    raise RuntimeError("SoundCloud не создал аудиофайл")
            root.after(0, open_folder, Path(settings.output))
            root.after(0, status.set, "Загрузка завершена · папка открыта")
        except Exception as exc:
            root.after(0, status.set, "Ошибка загрузки")
            root.after(0, lambda: messagebox.showerror("Ошибка", str(exc)))
        finally:
            root.after(0, set_running, False)

    def start() -> None:
        if running:
            return
        status.set("Загрузка…")
        set_running(True)
        threading.Thread(target=worker, daemon=True).start()

    def open_settings() -> None:
        dialog = tk.Toplevel(root)
        dialog.title("Настройки оформления")
        dialog.configure(bg=colors["bg"])
        dialog.resizable(False, False)
        dialog.transient(root)
        dialog.grab_set()
        frame = _panel(dialog, colors)
        frame.pack(fill="both", expand=True, padx=18, pady=18)
        tk.Label(frame, text="НАСТРОЙКИ ОФОРМЛЕНИЯ", bg=colors["panel"], fg=colors["accent"],
                 font=("Consolas", 11, "bold")).pack(padx=22, pady=(18, 14))
        tk.Label(frame, text="Тема", bg=colors["panel"], fg=colors["text"], anchor="w").pack(
            fill="x", padx=22
        )
        theme_var = tk.StringVar(value=settings.theme)
        theme_box = ttk.Combobox(
            frame,
            textvariable=theme_var,
            values=tuple(THEMES),
            state="readonly",
            style="Theme.TCombobox",
        )
        theme_box.pack(fill="x", padx=22, pady=(4, 12))
        tk.Label(frame, text="Прозрачность окна", bg=colors["panel"], fg=colors["text"], anchor="w").pack(
            fill="x", padx=22
        )
        opacity_var = tk.DoubleVar(value=settings.opacity * 100)
        tk.Scale(frame, variable=opacity_var, from_=75, to=100, orient="horizontal",
                 bg=colors["panel"], fg=colors["text"], troughcolor=colors["bg"],
                 highlightthickness=0, activebackground=colors["accent"]).pack(fill="x", padx=18)
        accent_var = tk.StringVar(value=settings.accent_color)
        color_row = tk.Frame(frame, bg=colors["panel"])
        color_row.pack(fill="x", padx=22, pady=(8, 16))
        tk.Label(color_row, text="Акцентный цвет", bg=colors["panel"], fg=colors["text"]).pack(side="left")
        tk.Label(color_row, textvariable=accent_var, bg=colors["panel"], fg=colors["accent"]).pack(side="left", padx=10)

        def choose_color() -> None:
            chosen = colorchooser.askcolor(color=accent_var.get(), parent=dialog)[1]
            if chosen:
                accent_var.set(chosen)

        _button(color_row, "Выбрать", choose_color, colors).pack(side="right")

        def save_settings() -> None:
            try:
                settings.theme = theme_var.get()
                settings.accent_color = accent_var.get()
                settings.opacity = float(opacity_var.get()) / 100
                settings.save()
                messagebox.showinfo("Настройки", "Оформление сохранено. Перезапустите окно для применения темы.", parent=dialog)
                dialog.destroy()
            except ValueError as exc:
                messagebox.showerror("Ошибка настроек", str(exc), parent=dialog)

        _button(frame, "Сохранить", save_settings, colors).pack(padx=22, pady=(0, 18), fill="x")

    select_source(source.get())
    root.mainloop()
    return 0
