from __future__ import annotations

from collections.abc import Iterator
import os
import gc
from pathlib import Path
import sys
import threading
import time
import wave
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtTest import QTest
from PySide6.QtCore import QCoreApplication, QEvent, QThread, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMessageBox

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.gui.settings_dialog import SettingsDialog
from muzikalniy_vorishka.gui.window import MainWindow
from muzikalniy_vorishka.gui.yandex_login_dialog import YandexLoginDialog


class LocalDownloadWorker(QThread):
    """Exercise window behavior with the actual download dispatcher in process."""
    message = Signal(str)
    progress_changed = Signal(int, int)
    result = Signal(str, str)
    stage = Signal(str)
    review = Signal(object)
    item = Signal(str)
    files = Signal(object)

    def __init__(self, source, value, tracks, settings, mode="download"):
        super().__init__()
        self.args = source, value, tracks, settings
        self.mode = mode

    def run(self):
        from muzikalniy_vorishka.gui.download_process import run_download, preview_tracks

        def send(kind, value):
            if kind == "message":
                self.message.emit(value)
            elif kind == "progress":
                self.progress_changed.emit(*value)
            elif kind == "stage":
                self.stage.emit(value)
            elif kind == "review":
                self.review.emit(value)
            elif kind == "item":
                self.item.emit(value)
            elif kind == "files":
                self.files.emit(value)
            else:
                self.result.emit(kind, value)
        try:
            if self.mode == "preview":
                preview_tracks(self.args[0], self.args[2], self.args[3], send)
            else:
                run_download(*self.args, send)
        except Exception as exc:
            self.result.emit("error", str(exc))


class AutoReview:
    def __init__(self, rows, _source, _parent):
        self.rows = rows

    def exec(self):
        return QDialog.DialogCode.Accepted

    def selected_tracks(self):
        return [(row["artist"], row["title"], row["candidates"][0]["target"]) for row in self.rows if row["candidates"]]


def fake_preview(_source, tracks, _settings, send):
    send("review", [{"artist": artist, "title": title, "candidates": [{"label": f"{artist} - {title}", "target": f"{artist} - {title}"}], "error": ""} for artist, title in tracks])


@pytest.fixture(scope="module")
def app() -> Iterator[QApplication]:
    application = QApplication.instance() or QApplication([])
    yield application
    application.closeAllWindows()
    for widget in application.topLevelWidgets():
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    application.processEvents()
    gc.collect()


def wait_for_worker(app: QApplication, window: MainWindow) -> None:
    deadline = time.monotonic() + 5
    while window.worker is not None and time.monotonic() < deadline:
        app.processEvents()
        QTest.qWait(10)
    assert window.worker is None


def test_logo_is_visible_and_window_has_icon(app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(Settings(output=tmp_path))
    window.show()
    app.processEvents()
    assert window.logo.isVisible()
    assert not window.logo.pixmap().isNull()
    assert not window.windowIcon().isNull()
    window.close()


def test_open_folder_uses_confirmed_collection_directory(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "Альбом - Test"
    folder.mkdir()
    track = folder / "track.mp3"
    track.write_bytes(b"audio")
    opened = []
    monkeypatch.setattr("muzikalniy_vorishka.gui.window.open_folder", lambda path: opened.append(path) or True)
    window = MainWindow(Settings(output=tmp_path))
    window.open_output()
    window.result_files = [track]
    window.open_output()
    assert opened == [tmp_path, folder]
    window.close()


def test_expanded_journal_stays_in_sync_without_interrupting_download_controls(app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(Settings(output=tmp_path))
    window.show()
    for index in range(150):
        window.append_log(f"Строка {index}")
    window.expand_journal_button.click()
    app.processEvents()
    assert window.journal_dialog.isVisible()
    assert not window.journal_dialog.isModal()
    assert window.expanded_log.isReadOnly()
    assert window.expanded_log.toPlainText() == window.log.toPlainText()
    assert window.download_button.isEnabled()
    scrollbar = window.expanded_log.verticalScrollBar()
    scrollbar.setValue(0)
    window.append_log("Новая запись")
    app.processEvents()
    assert scrollbar.value() == 0
    assert window.expanded_log.toPlainText() == window.log.toPlainText()
    window.scroll_journal_to_end()
    assert scrollbar.value() == scrollbar.maximum()
    window.journal_dialog.close()
    window.append_log("После закрытия")
    window.open_journal_window()
    assert window.expanded_log.toPlainText() == window.log.toPlainText()
    window.journal_dialog.close()
    window.close()


def test_result_card_uses_only_confirmed_file_and_embedded_cover(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from mutagen.id3 import APIC, TIT2, TPE1
    from mutagen.wave import WAVE
    from muzikalniy_vorishka.gui.window import LOGO_PATH

    path = tmp_path / "song.wav"
    with wave.open(str(path), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(8000)
        output.writeframes(b"\0\0" * 100)
    audio = WAVE(path)
    audio.add_tags()
    audio.tags.add(TIT2(encoding=3, text="Название"))
    audio.tags.add(TPE1(encoding=3, text="Исполнитель"))
    audio.tags.add(APIC(encoding=3, mime="image/png", type=3, desc="cover", data=LOGO_PATH.read_bytes()))
    audio.save()

    window = MainWindow(Settings(output=tmp_path))
    window.show()
    assert window.activity_art.isHidden()
    window.receive_files([str(tmp_path / "missing.wav"), str(path)])
    window.show_file_result()
    assert window.activity_title.text() == "Исполнитель — Название"
    assert "WAV" in window.activity_detail.text()
    assert window.open_file_button.isVisible()
    assert window.activity_art.pixmap().width() == 72
    assert window.activity_art.isVisible()
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    window.open_file_button.click()
    assert Path(opened[0]) == path
    window.journal_button.click()
    assert window.log.isVisible()
    window.journal_button.click()
    assert not window.log.isVisible()
    window.close()


def test_aac_explanation_during_download_and_actual_format_afterward(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    release = threading.Event()
    started = threading.Event()
    path = tmp_path / "track.m4a"
    path.write_bytes(b"audio")

    def download(_query, _settings, _log, **kwargs):
        started.set()
        release.wait(5)
        kwargs["on_result"]({"status": "downloaded", "files": [str(path)]})
        return 0

    monkeypatch.setattr("muzikalniy_vorishka.gui.window.DownloadWorker", LocalDownloadWorker)
    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.spotify.download", download)
    monkeypatch.setattr("muzikalniy_vorishka.gui.window.track_details", lambda _path: ("Трек", "AAC (M4A) · 320 кбит/с", None))
    monkeypatch.setattr("muzikalniy_vorishka.gui.window.audio_info", lambda _path: ("AAC (M4A) · 320 кбит/с", "M4A", "aac"))
    window = MainWindow(Settings(output=tmp_path, codec="aac"))
    window.show()
    window.select_source("Spotify")
    window.target.setText("Трек")
    try:
        window.start_download()
        assert started.wait(5)
        assert window.format_note.isVisible()
        assert "AAC" in window.format_note.text() and "M4A" in window.format_note.text()
        release.set()
        wait_for_worker(app, window)
        assert window.activity_detail.text() == "AAC (M4A) · 320 кбит/с"
        assert not window.format_note.isVisible()
        window.settings.codec = "mp3"
        window.show_file_result()
        assert window.format_note.text() == "Запрошен MP3, получен AAC (M4A) · 320 кбит/с."
        assert window.format_note.isVisible()
    finally:
        release.set()
        if window.worker is not None:
            window.worker.wait(6000)
        window.close()


def test_csv_controls_only_appear_for_supported_sources(app: QApplication, tmp_path: Path) -> None:
    window = MainWindow(Settings(output=tmp_path))
    window.show()
    for source in ("Яндекс Музыка", "Spotify"):
        window.select_source(source)
        assert window.csv_button.isVisible()
        assert not window.csv_frame.isVisible()
    window.select_source("SoundCloud")
    assert not window.csv_button.isVisible()
    assert not window.csv_label.isVisible()
    assert not window.clear_csv_button.isVisible()
    window.close()


def test_csv_review_allows_changing_or_skipping_matches(app: QApplication) -> None:
    from muzikalniy_vorishka.gui.csv_review_dialog import CsvReviewDialog

    rows = [
        {"artist": "First", "title": "One", "candidates": [
            {"label": "Wrong version", "target": "1"}, {"label": "Right version", "target": "2"}], "error": ""},
        {"artist": "Missing", "title": "Two", "candidates": [], "error": ""},
    ]
    dialog = CsvReviewDialog(rows, "Яндекс Музыка")
    dialog.choices[0].setCurrentIndex(1)
    assert dialog.selected_tracks() == [("First", "One", "2")]
    dialog.choices[0].setCurrentIndex(2)
    assert dialog.selected_tracks() == []
    assert not dialog.start_button.isEnabled()
    dialog.close()


def test_yandex_csv_preview_offers_results_and_preserves_search_errors(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from muzikalniy_vorishka.gui.download_process import preview_tracks

    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.yandex.create_client", lambda *_args: object())
    track = SimpleNamespace(id=123, artists=[SimpleNamespace(name="First")], title="One", version=None, albums=[SimpleNamespace(title="Album")])
    def search(_client, query, limit):
        if query.startswith("Second"):
            raise RuntimeError("private details")
        return [track]
    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.yandex.search_tracks", search)
    events = []
    preview_tracks("Яндекс Музыка", [("First", "One"), ("Second", "Two")], Settings(output=tmp_path), lambda kind, value: events.append((kind, value)))
    rows = next(value for kind, value in events if kind == "review")
    assert rows[0]["candidates"][0] == {"label": "First — One · Album", "target": "123"}
    assert rows[1]["error"] == "Не удалось выполнить поиск"
    assert "private details" not in str(events)


def test_spotify_csv_preview_uses_selected_track_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from spotdl.types.song import Song
    from spotdl.utils.spotify import SpotifyClient
    from muzikalniy_vorishka.gui.download_process import preview_tracks

    monkeypatch.setattr(SpotifyClient, "init", lambda **_kwargs: None)
    monkeypatch.setattr(Song, "search", lambda _query: {"tracks": {"items": [{
        "id": "abc123", "name": "Song", "artists": [{"name": "Artist"}], "album": {"name": "Album"}
    }]}})
    events = []
    preview_tracks("Spotify", [("Artist", "Song")], Settings(output=tmp_path), lambda kind, value: events.append((kind, value)))
    rows = next(value for kind, value in events if kind == "review")
    assert rows[0]["candidates"][0] == {"label": "Artist — Song · Album", "target": "https://open.spotify.com/track/abc123"}


def test_csv_summary_distinguishes_skips_and_unconfirmed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from muzikalniy_vorishka.gui.download_process import run_download

    def download(target, _settings, _log, **kwargs):
        status = {"a": "downloaded", "b": "skipped", "c": "unverified"}[target]
        kwargs["on_result"]({"status": status})
        return int(status == "unverified")

    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.spotify.download", download)
    events = []
    run_download("Spotify", "", [("A", "One", "a"), ("B", "Two", "b"), ("C", "Three", "c")], Settings(output=tmp_path), lambda kind, value: events.append((kind, value)))
    kind, summary = events[-1]
    assert kind == "partial"
    assert "Скачано: 1" in summary and "пропущено: 1" in summary and "не подтверждено: 1" in summary


def test_account_check_shows_verified_account(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    account = SimpleNamespace(display_name="Test User", login="test")
    monkeypatch.setattr("muzikalniy_vorishka.gui.account_check.yandex.create_client", lambda *_args: SimpleNamespace(me=SimpleNamespace(account=account)))
    window = MainWindow(Settings(output=tmp_path, ym_token="test-token", ym_token_file=tmp_path / "token"))
    window.check_yandex_account()
    deadline = time.monotonic() + 5
    while window.account_worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert window.account_worker is None
    assert window.token_status.toolTip() == "Вход: Test User"
    assert window.token_status.text().startswith("Вход: Test")
    assert window.account_dot.property("accountState") == "verified"
    assert window.token_button.text() == "Сменить"
    window.close()


def test_account_check_distinguishes_expired_login_from_network_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from yandex_music.exceptions import UnauthorizedError
    from muzikalniy_vorishka.gui.account_check import AccountCheckWorker

    def expired(*_args):
        try:
            raise UnauthorizedError()
        except UnauthorizedError as exc:
            raise RuntimeError("request failed") from exc

    monkeypatch.setattr("muzikalniy_vorishka.gui.account_check.yandex.create_client", expired)
    worker = AccountCheckWorker(Settings(ym_token="dummy"))
    statuses = []
    worker.checked.connect(lambda kind, text: statuses.append((kind, text)))
    worker.run()
    assert statuses == [("unauthorized", "Нужно войти заново")]

    monkeypatch.setattr("muzikalniy_vorishka.gui.account_check.yandex.create_client", lambda *_args: (_ for _ in ()).throw(TimeoutError()))
    worker.run()
    assert statuses[-1] == ("unavailable", "Не удалось проверить вход")


def test_csv_selection_and_background_results(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "library.csv"
    path.write_text("Artist,Track\nFirst,One\nSecond,Two\n", encoding="utf-8")
    calls: list[str] = []
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), "CSV"))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    def download(query: str, *_args: object, **_kwargs: object) -> int:
        calls.append(query)
        return int(query.startswith("Second"))

    monkeypatch.setattr("muzikalniy_vorishka.gui.window.DownloadWorker", LocalDownloadWorker)
    monkeypatch.setattr("muzikalniy_vorishka.gui.window.CsvReviewDialog", AutoReview)
    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.preview_tracks", fake_preview)
    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.spotify.download", download)
    window = MainWindow(Settings(output=tmp_path))
    window.select_source("Spotify")
    window.choose_csv()
    assert len(window.tracks) == 2
    assert not window.csv_frame.isHidden()
    assert not window.target.isEnabled()
    window.start_download()
    wait_for_worker(app, window)
    assert calls == ["First - One", "Second - Two"]
    assert "ошибок: 1" in window.status.text()
    assert "Ошибка: Second - Two" in window.log.toPlainText()
    assert window.progress.value() == 2
    assert window.download_button.isEnabled()
    window.select_source("SoundCloud")
    assert len(window.tracks) == 2 and window.target.isEnabled()
    window.select_source("Spotify")
    assert not window.target.isEnabled()
    window.close()


def test_worker_error_is_shown_and_controls_restore(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, text: errors.append(text))

    def fail(*_args: object, **_kwargs: object) -> int:
        raise RuntimeError("test failure")

    monkeypatch.setattr("muzikalniy_vorishka.gui.window.DownloadWorker", LocalDownloadWorker)
    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.spotify.download", fail)
    window = MainWindow(Settings(output=tmp_path))
    window.select_source("Spotify")
    window.target.setText("Artist - Song")
    window.start_download()
    wait_for_worker(app, window)
    assert errors == ["test failure"]
    assert window.download_button.isEnabled()
    assert "test failure" in window.log.toPlainText()
    assert window.progress.value() == 0
    window.close()


def test_yandex_login_guides_user_and_saves_only_after_confirmation(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    token_path = tmp_path / "token"
    token_path.write_text("previous-token", encoding="utf-8")
    release = threading.Event()
    opened: list[str] = []

    def authenticate(_settings, on_code, _cancel):
        on_code(SimpleNamespace(verification_url="https://ya.ru/device", user_code="ABCD-1234"))
        release.wait(5)
        return "new-token"

    monkeypatch.setattr("muzikalniy_vorishka.gui.yandex_login_dialog.yandex.device_auth", authenticate)
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    settings = Settings(output=tmp_path, ym_token_file=token_path, ym_token="previous-token")
    dialog = YandexLoginDialog(settings)
    dialog.show()
    try:
        deadline = time.monotonic() + 5
        while not dialog.open_button.isEnabled() and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(10)
        assert dialog.code.text() == "ABCD-1234"
        assert token_path.read_text(encoding="utf-8") == "previous-token"
        dialog.open_button.click()
        assert opened == ["https://ya.ru/device"]
        release.set()
        while dialog.worker is not None and time.monotonic() < deadline:
            app.processEvents()
            QTest.qWait(10)
        assert dialog.result() == QDialog.DialogCode.Accepted
        assert token_path.read_text(encoding="utf-8").strip() == "new-token"
        assert settings.ym_token == "new-token"
    finally:
        release.set()
        if dialog.worker is not None:
            dialog.worker.wait(6000)


def test_cancel_yandex_login_keeps_previous_credentials(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    token_path = tmp_path / "token"
    token_path.write_text("previous-token", encoding="utf-8")
    started = threading.Event()

    def authenticate(_settings, _on_code, cancelled):
        started.set()
        while not cancelled():
            time.sleep(0.01)
        return "should-not-be-saved"

    monkeypatch.setattr("muzikalniy_vorishka.gui.yandex_login_dialog.yandex.device_auth", authenticate)
    settings = Settings(output=tmp_path, ym_token_file=token_path, ym_token="previous-token")
    dialog = YandexLoginDialog(settings)
    dialog.show()
    assert started.wait(5)
    dialog.reject()
    deadline = time.monotonic() + 5
    while dialog.worker is not None and time.monotonic() < deadline:
        app.processEvents()
        QTest.qWait(10)
    assert dialog.worker is None
    assert dialog.result() == QDialog.DialogCode.Rejected
    assert token_path.read_text(encoding="utf-8") == "previous-token"
    assert settings.ym_token == "previous-token"


def test_yandex_login_rejects_untrusted_verification_address() -> None:
    from muzikalniy_vorishka.gui.yandex_login_dialog import _yandex_url

    assert _yandex_url("https://ya.ru/device") is not None
    assert _yandex_url("https://ya.ru.evil.example/device") is None
    assert _yandex_url("http://ya.ru/device") is None


def test_yandex_login_failure_hides_details_and_keeps_credentials(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    token_path = tmp_path / "token"
    token_path.write_text("previous-token", encoding="utf-8")

    def fail(*_args):
        raise RuntimeError("sensitive-error-details")

    monkeypatch.setattr("muzikalniy_vorishka.gui.yandex_login_dialog.yandex.device_auth", fail)
    settings = Settings(output=tmp_path, ym_token_file=token_path, ym_token="previous-token")
    dialog = YandexLoginDialog(settings)
    deadline = time.monotonic() + 5
    while dialog.worker is not None and time.monotonic() < deadline:
        app.processEvents()
        QTest.qWait(10)
    assert dialog.worker is None
    assert "Не удалось завершить вход" in dialog.status.text()
    assert "sensitive-error-details" not in dialog.status.text()
    assert token_path.read_text(encoding="utf-8") == "previous-token"
    assert settings.ym_token == "previous-token"
    dialog.reject()


def test_yandex_csv_searches_each_track_and_keeps_processing_errors(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "library.csv"
    path.write_text("Artist,Track\nFirst,One\nSecond,Two\nThird,Three\n", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), "CSV"))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr("muzikalniy_vorishka.gui.window.DownloadWorker", LocalDownloadWorker)
    monkeypatch.setattr("muzikalniy_vorishka.gui.window.CsvReviewDialog", AutoReview)
    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.preview_tracks", fake_preview)
    clients: list[str] = []
    queries: list[str] = []
    downloaded: list[str] = []

    class Client:
        def tracks(self, ids):
            query = ids[0]
            queries.append(query)
            if query == "Second - Two":
                raise RuntimeError("search failed")
            return [query] if query == "First - One" else []

    def create_client(_settings, _log):
        clients.append("client")
        return Client()

    def download(track, _settings, _log, **_kwargs):
        downloaded.append(track)
        return tmp_path / "track.mp3"

    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.yandex.create_client", create_client)
    monkeypatch.setattr("muzikalniy_vorishka.gui.download_process.yandex.download_track", download)
    window = MainWindow(Settings(output=tmp_path))
    assert window.csv_button.isEnabled()
    window.choose_csv()
    window.start_download()
    wait_for_worker(app, window)
    assert clients == ["client"]
    assert queries == ["First - One", "Second - Two", "Third - Three"]
    assert downloaded == ["First - One"]
    assert "ошибок: 2" in window.status.text()
    assert "search failed" in window.log.toPlainText()
    assert "Трек не найден" in window.log.toPlainText()
    window.select_source("SoundCloud")
    assert not window.csv_button.isEnabled() and len(window.tracks) == 3
    window.close()


@pytest.mark.parametrize("csv_mode", [False, True])
def test_stop_ends_download_and_its_child_process(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, csv_mode: bool) -> None:
    marker = tmp_path / "still-running"
    helper = tmp_path / "download_helper.py"
    helper.write_text(
        "import json, subprocess, sys, time\n"
        "json.loads(sys.stdin.readline())\n"
        "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]])\n"
        "print(json.dumps(['message', 'ready']), flush=True)\n"
        "time.sleep(10)\n",
        encoding="utf-8",
    )
    child_code = "import pathlib,sys,time; time.sleep(2); pathlib.Path(sys.argv[1]).write_text('running')"
    monkeypatch.setattr(
        "muzikalniy_vorishka.gui.worker._worker_command",
        lambda: [sys.executable, str(helper), child_code, str(marker)],
    )
    window = MainWindow(Settings(output=tmp_path))
    window.show()
    window.select_source("Spotify")
    window.target.setText("test")
    if csv_mode:
        window.tracks = [("First", "One")]
    window.start_download()
    deadline = time.monotonic() + 5
    while "ready" not in window.log.toPlainText() and time.monotonic() < deadline:
        app.processEvents()
        QTest.qWait(10)
    assert "ready" in window.log.toPlainText()
    assert window.stop_button.isVisible()
    window.stop_button.click()
    wait_for_worker(app, window)
    assert window.status.text() == ("Поиск остановлен" if csv_mode else "Загрузка остановлена")
    assert window.download_button.isEnabled()
    assert not window.stop_button.isVisible()
    QTest.qWait(2200)
    assert not marker.exists()
    window.close()


def test_download_process_protocol_updates_window(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = (
        "from muzikalniy_vorishka.gui import download_process as d; "
        "d.run_download = lambda source, value, tracks, settings, send: "
        "(send('item', 'Исполнитель — Трек'), send('message', 'Трек найден'), send('finished', 'Готово')); "
        "raise SystemExit(d.main())"
    )
    monkeypatch.setattr("muzikalniy_vorishka.gui.worker._worker_command", lambda: [sys.executable, "-c", script])
    window = MainWindow(Settings(output=tmp_path))
    window.select_source("Spotify")
    window.target.setText("test")
    window.start_download()
    wait_for_worker(app, window)
    assert "Трек найден" in window.log.toPlainText()
    assert window.activity_title.text() == "Исполнитель — Трек"
    assert window.status.text() == "Готово"
    assert window.download_button.isEnabled()
    window.close()


def test_csv_review_and_download_work_across_process_boundary(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = """
from muzikalniy_vorishka.gui import download_process as d
def preview(source, tracks, settings, send):
    send('review', [{'artist':'First','title':'One','candidates':[{'label':'Match','target':'chosen-id'}],'error':''}])
def download(source, value, tracks, settings, send):
    if tracks[0][2] != 'chosen-id':
        raise RuntimeError('Selected match was lost')
    send('message', 'Выбранный трек обработан')
    send('finished', 'Готово')
d.preview_tracks = preview
d.run_download = download
raise SystemExit(d.main())
"""
    monkeypatch.setattr("muzikalniy_vorishka.gui.worker._worker_command", lambda: [sys.executable, "-c", script])
    monkeypatch.setattr("muzikalniy_vorishka.gui.window.CsvReviewDialog", AutoReview)
    window = MainWindow(Settings(output=tmp_path))
    window.select_source("Spotify")
    window.tracks = [("First", "One")]
    window.start_download()
    wait_for_worker(app, window)
    assert window.status.text() == "Готово"
    assert "Выбранный трек обработан" in window.log.toPlainText()
    window.close()


def test_settings_saved_without_mutating_original_on_validation_error(app: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[Settings] = []
    errors: list[str] = []
    monkeypatch.setattr(Settings, "save", lambda self: saved.append(self))
    monkeypatch.setattr(QMessageBox, "critical", lambda _parent, _title, text: errors.append(text))
    settings = Settings(output=tmp_path, bitrate=320)
    dialog = SettingsDialog(settings)
    dialog.folder.setText("")
    dialog.save()
    assert errors and not saved and dialog.updated is None
    dialog.folder.setText(str(tmp_path))
    dialog.bitrate.setValue(192)
    dialog.save()
    assert saved and dialog.updated is saved[0]
    assert settings.bitrate == 320
    assert dialog.updated.bitrate == 192
