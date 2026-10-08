"""Optional small desktop front-end backed by the same download engines."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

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

    def write(message: str) -> None:
        output.configure(state="normal")
        output.insert("end", message + "\n")
        output.see("end")
        output.configure(state="disabled")

    def worker() -> None:
        try:
            value = target.get().strip()
            if not value:
                raise ValueError("Введите ссылку или запрос")
            selected = source.get()
            if selected == "Yandex":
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
            root.after(0, status.set, "Готово")
        except Exception as exc:
            root.after(0, status.set, "Ошибка")
            root.after(0, lambda: messagebox.showerror("Ошибка", str(exc)))

    def start() -> None:
        status.set("Загрузка…")
        threading.Thread(target=worker, daemon=True).start()

    ttk.Button(root, text="Скачать", command=start).grid(
        row=2, column=0, columnspan=2, pady=8
    )
    ttk.Label(root, textvariable=status).grid(row=4, column=0, columnspan=2, pady=8)
    root.mainloop()
    return 0
