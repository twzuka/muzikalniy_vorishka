"""Optional small desktop front-end backed by the same download engines."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path

from muzikalniy_vorishka.common import open_folder
from muzikalniy_vorishka.common import logger
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.sources import soundcloud, spotify, yandex


def run_gui(settings: Settings) -> int:
    root = tk.Tk()
    root.title("muzikalniy_vorishka")
    root.minsize(620, 360)
    root.columnconfigure(1, weight=1)
    root.rowconfigure(3, weight=1)

    source = tk.StringVar(value="Yandex")
    target = tk.StringVar()
    status = tk.StringVar(value="Готово")
    running = False
    cancel_event = threading.Event()

    ttk.Label(root, text="Источник").grid(row=0, column=0, padx=12, pady=12)
    ttk.Combobox(
        root,
        textvariable=source,
        values=("Yandex", "Spotify", "SoundCloud"),
        state="readonly",
    ).grid(row=0, column=1, sticky="ew", padx=12, pady=12)
    ttk.Label(root, text="Ссылка или запрос").grid(row=1, column=0, padx=12)
    ttk.Entry(root, textvariable=target).grid(
        row=1, column=1, sticky="ew", padx=12, pady=6
    )
    output = tk.Text(root, height=10, state="disabled")
    output.grid(row=3, column=0, columnspan=2, sticky="nsew", padx=12, pady=12)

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
        cancel_button.configure(state="normal" if value else "disabled")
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
            if selected == "Yandex":
                client = yandex.create_client(settings, write)
                track = yandex.get_track(client, value)
                if cancel_event.is_set():
                    raise RuntimeError("Операция отменена")
                result = yandex.download_track(track, settings, write)
                if not result:
                    raise RuntimeError("Трек не скачан")
            elif selected == "Spotify":
                if cancel_event.is_set():
                    raise RuntimeError("Операция отменена")
                if spotify.download(value, settings, write) != 0:
                    raise RuntimeError("Spotify не создал аудиофайл")
            else:
                if cancel_event.is_set():
                    raise RuntimeError("Операция отменена")
                ok, failed = soundcloud.download_url(value, settings, write)
                if not ok or failed:
                    raise RuntimeError("SoundCloud не создал аудиофайл")
            if cancel_event.is_set():
                root.after(0, status.set, "Отменено")
            else:
                root.after(0, open_folder, Path(settings.output))
                root.after(0, status.set, "Готово")
        except Exception as exc:
            logger.exception("GUI download error")
            root.after(0, status.set, "Ошибка")
            root.after(0, lambda: messagebox.showerror("Ошибка", str(exc)))
        finally:
            root.after(0, set_running, False)

    def start() -> None:
        if running:
            return
        status.set("Загрузка…")
        cancel_event.clear()
        set_running(True)
        threading.Thread(target=worker, daemon=True).start()

    def cancel() -> None:
        if running:
            cancel_event.set()
            status.set("Отмена запрошена…")

    download_button = ttk.Button(root, text="Скачать", command=start)
    download_button.grid(
        row=2, column=0, pady=8
    )
    cancel_button = ttk.Button(root, text="Отменить", command=cancel, state="disabled")
    cancel_button.grid(row=2, column=1, pady=8)
    progress = ttk.Progressbar(root, mode="determinate", maximum=1)
    progress.grid(row=5, column=0, columnspan=2, sticky="ew", padx=12, pady=8)
    ttk.Label(root, textvariable=status).grid(row=4, column=0, columnspan=2, pady=8)
    root.mainloop()
    return 0
