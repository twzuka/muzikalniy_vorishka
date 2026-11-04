"""Run downloads away from the Qt event loop."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.sources import soundcloud, spotify, yandex


class DownloadWorker(QThread):
    message = Signal(str)
    progress_changed = Signal(int, int)
    result = Signal(str, str)

    def __init__(self, source: str, value: str, tracks: list[tuple[str, str]], settings: Settings) -> None:
        super().__init__()
        self.source = source
        self.value = value
        self.tracks = tracks
        self.settings = settings

    def run(self) -> None:
        try:
            if self.tracks:
                failed: list[str] = []
                total = len(self.tracks)
                for index, (artist, title) in enumerate(self.tracks, 1):
                    query = f"{artist} - {title}"
                    self.message.emit(f"[{index}/{total}] {query}")
                    if spotify.download(query, self.settings, self.message.emit) != 0:
                        failed.append(query)
                    self.progress_changed.emit(index, total)
                self.message.emit(f"Обработано: {total}; ошибок: {len(failed)}")
                for query in failed:
                    self.message.emit(f"[err] {query}")
                self.message.emit("Проверь файлы и найденные версии: точное совпадение не гарантируется.")
                self.result.emit("finished", f"Обработано: {total} · ошибок: {len(failed)}")
            elif self.source == "Яндекс Музыка":
                client = yandex.create_client(self.settings, self.message.emit)
                track = yandex.get_track(client, self.value)
                if not yandex.download_track(track, self.settings, self.message.emit):
                    raise RuntimeError("Трек не скачан")
                self.result.emit("finished", "Загрузка завершена")
            elif self.source == "Spotify":
                if spotify.download(self.value, self.settings, self.message.emit) != 0:
                    raise RuntimeError("Не удалось обработать запрос Spotify")
                self.message.emit("Проверь файл и найденную версию трека.")
                self.result.emit("finished", "Запрос обработан · проверь файлы")
            else:
                ok, failed = soundcloud.download_url(self.value, self.settings, self.message.emit)
                if not ok or failed:
                    raise RuntimeError("Не удалось обработать запрос SoundCloud")
                self.result.emit("finished", "Запрос обработан · проверь файлы")
        except Exception as exc:
            self.result.emit("error", str(exc))
