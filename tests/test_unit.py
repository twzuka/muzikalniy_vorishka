from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import json
import os
import sys
import logging
import threading
import time

import pytest

from muzikalniy_vorishka.common import check_ffmpeg, sanitize_filename
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.journal import DownloadJournal
from muzikalniy_vorishka.sources.soundcloud import _ydl_opts
from muzikalniy_vorishka.sources import soundcloud
from muzikalniy_vorishka.sources import spotify
from muzikalniy_vorishka.sources import yandex
from muzikalniy_vorishka.sources.yandex import download_track
from muzikalniy_vorishka.sources.yandex import parse_playlist_ref


def test_soundcloud_gui_search_downloads_first_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from muzikalniy_vorishka.gui.download_process import run_download

    calls = []
    monkeypatch.setattr(soundcloud, "search", lambda query, settings, limit: calls.append((query, limit)) or [{"url": "https://soundcloud.com/artist/track", "label": "Artist — Track"}])
    monkeypatch.setattr(soundcloud, "download_url", lambda url, *args, **kwargs: calls.append(url) or (1, 0))
    events = []
    run_download("SoundCloud", "white Flag bassvictim", [], Settings(output=tmp_path), lambda kind, value: events.append((kind, value)))
    assert calls == [("white Flag bassvictim", 1), "https://soundcloud.com/artist/track"]
    assert any("Artist — Track" in str(value) for kind, value in events if kind == "message")


def test_soundcloud_gui_link_and_empty_search(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from muzikalniy_vorishka.gui.download_process import run_download

    calls = []
    monkeypatch.setattr(soundcloud, "search", lambda *args, **kwargs: [])
    monkeypatch.setattr(soundcloud, "download_url", lambda url, *args, **kwargs: calls.append(url) or (1, 0))
    send = lambda *_args: None
    run_download("SoundCloud", "soundcloud.com/artist/track", [], Settings(output=tmp_path), send)
    assert calls == ["https://soundcloud.com/artist/track"]
    with pytest.raises(RuntimeError, match="ничего не найдено"):
        run_download("SoundCloud", "missing track", [], Settings(output=tmp_path), send)
    assert len(calls) == 1


def test_soundcloud_drm_error_is_clear_and_not_duplicated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeYoutubeDL:
        def __init__(self, options): self.options = options
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def extract_info(self, *args, **kwargs):
            message = "ERROR: This video is DRM protected"
            self.options["logger"].error(message)
            raise RuntimeError(message)

    monkeypatch.setitem(sys.modules, "yt_dlp", SimpleNamespace(YoutubeDL=FakeYoutubeDL))
    monkeypatch.setattr(soundcloud, "check_ffmpeg", lambda: False)
    messages = []
    assert soundcloud.download_url("https://soundcloud.com/artist/track", Settings(output=tmp_path), messages.append) == (0, 1)
    assert len([message for message in messages if "DRM" in message]) == 1


@pytest.mark.parametrize("version,expected", [("v22.23.1", True), ("v20.1.0", False), ("bad", False)])
def test_spotify_node_fallback_checks_version(version: str, expected: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "spotdl", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "spotdl.utils", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "spotdl.utils.deno", SimpleNamespace(is_deno_installed=lambda: False))
    monkeypatch.setattr(spotify.shutil, "which", lambda name: "node" if name == "node" else None)
    monkeypatch.setattr(spotify.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=version))
    assert spotify._node_fallback_available() is expected


def test_spotify_enables_node_for_ytdlp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    monkeypatch.setattr(spotify, "_node_fallback_available", lambda: True)
    commands = []
    monkeypatch.setattr(spotify, "_run_gui_process", lambda cmd, *args: (commands.append(cmd) or (0, "")))
    assert spotify.download("query", Settings(output=tmp_path), lambda _msg: None, gui=True) == 1
    assert "--yt-dlp-args=--js-runtimes node" in commands[0]


def test_yandex_device_login_does_not_log_token(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    class Client:
        def device_auth(self, on_code, should_cancel):
            logging.getLogger("yandex_music._client.device_auth").debug("secret-test-token")
            return SimpleNamespace(access_token="secret-test-token")

    monkeypatch.setattr("yandex_music.Client", Client)
    caplog.set_level(logging.DEBUG)
    assert yandex.device_auth(Settings(), lambda _code: None) == "secret-test-token"
    assert "secret-test-token" not in caplog.text


def test_spotify_uses_internal_dispatch_when_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "app.exe")
    assert spotify._spotdl_cmd() == ["app.exe", "--spotdl"]


@pytest.mark.parametrize("entry_module", ["main", "scripts.gui_entry", "gui_entry"])
def test_frozen_spotdl_entry_dispatches_arguments(entry_module: str, monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib
    from muzikalniy_vorishka import spotdl_entry

    seen: list[list[str]] = []
    monkeypatch.setattr(sys, "argv", ["app.exe", "--spotdl", "--version"])
    monkeypatch.setattr(spotdl_entry, "run", lambda: seen.append(sys.argv[:]) or 0)
    assert importlib.import_module(entry_module).main() == 0
    assert seen == [["app.exe", "--version"]]


def test_sanitize_windows_names() -> None:
    assert sanitize_filename("a/b") == "a_b"
    assert sanitize_filename("CON") == "_CON"
    assert sanitize_filename("   ") == "unknown"


@pytest.mark.parametrize(
    ("value", "mode"),
    [
        ("123", "kind"),
        ("login:123", "owner_kind"),
        ("https://music.yandex.ru/users/login/playlists/123", "owner_kind"),
        ("27cd9d80-c1e1-89d9-ae57-4e0ff42ef3f6", "uuid"),
        ("https://music.yandex.ru/playlists/27cd9d80-c1e1-89d9-ae57-4e0ff42ef3f6", "uuid"),
    ],
)
def test_parse_playlist_ref(value: str, mode: str) -> None:
    assert parse_playlist_ref(value)["mode"] == mode


def test_parse_playlist_ref_rejects_unknown_value() -> None:
    with pytest.raises(ValueError):
        parse_playlist_ref("not a playlist")


def test_settings_validation() -> None:
    settings = Settings(output=Path("."), bitrate=320, codec="mp3")
    settings.resolve()
    assert settings.output.is_absolute()
    with pytest.raises(ValueError):
        Settings(bitrate=321).validate()
    with pytest.raises(ValueError):
        Settings(proxy="not-a-proxy").validate()


@pytest.mark.skipif(os.name != "nt", reason="Windows Downloads and settings migration")
def test_windows_downloads_default_and_legacy_settings_migration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from muzikalniy_vorishka import config, paths

    system_downloads = tmp_path / "Redirected Downloads"
    old_downloads = tmp_path / "old-app-data" / "downloads"
    custom = tmp_path / "my-music"
    config_file = tmp_path / "config.json"
    monkeypatch.setattr(paths, "_windows_downloads", lambda: system_downloads)
    monkeypatch.setattr(paths, "legacy_default_downloads", lambda: old_downloads)
    monkeypatch.setattr(config, "APP_CONFIG_FILE", config_file)

    assert paths.default_downloads() == system_downloads
    config_file.write_text(json.dumps({"config_version": 1, "output": str(old_downloads)}), encoding="utf-8")
    settings = Settings()
    settings._load_persisted()
    assert settings.output == system_downloads

    config_file.write_text(json.dumps({"config_version": 1, "output": str(custom)}), encoding="utf-8")
    settings._load_persisted()
    assert settings.output == custom

    config_file.write_text(json.dumps({"config_version": 2, "output": str(old_downloads)}), encoding="utf-8")
    settings._load_persisted()
    assert settings.output == old_downloads


def test_download_journal_resumes_completed_items(tmp_path: Path) -> None:
    journal = DownloadJournal(tmp_path / "downloads.sqlite3")
    target = tmp_path / "track.mp3"
    assert journal.begin("yandex", "1", "Artist - Track", target)
    target.write_bytes(b"audio")
    journal.finish("yandex", "1", success=True)
    assert not journal.begin("yandex", "1", "Artist - Track", target)
    assert journal.list_entries()[0].status == "completed"


def test_ffmpeg_check_is_boolean() -> None:
    assert isinstance(check_ffmpeg(), bool)


def test_soundcloud_aac_maps_to_m4a(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "muzikalniy_vorishka.common.which_ffmpeg",
        lambda: "ffmpeg",
    )
    options = _ydl_opts(
        Settings(output=tmp_path, codec="aac"),
        str(tmp_path / "%(title)s.%(ext)s"),
    )
    assert options["postprocessors"][0]["preferredcodec"] == "m4a"


def test_yandex_download_uses_atomic_part_file(tmp_path: Path) -> None:
    class Artist:
        name = "Artist"

    class Track:
        id = "1"
        title = "Title"
        version = None
        artists = [Artist()]
        albums = []
        duration_ms = 1000
        available = True

        def get_download_info(self):
            return []

        def download(self, path: str, **_kwargs):
            Path(path).write_bytes(b"audio")

    result = download_track(
        Track(),
        Settings(output=tmp_path),
        lambda _message: None,
    )
    assert result is not None
    assert result.exists()
    assert not list(tmp_path.glob("*.part"))


def test_yandex_download_retries_transient_failure(tmp_path: Path) -> None:
    class Artist:
        name = "Artist"

    class Track:
        id = "retry"
        title = "Title"
        version = None
        artists = [Artist()]
        albums = []
        duration_ms = 1000
        available = True
        attempts = 0

        def get_download_info(self):
            return []

        def download(self, path: str, **_kwargs):
            self.attempts += 1
            if self.attempts < 3:
                raise OSError("temporary network error")
            Path(path).write_bytes(b"audio")

    track = Track()
    result = download_track(track, Settings(output=tmp_path), lambda _message: None)

    assert result is not None
    assert track.attempts == 3
    assert result.read_bytes() == b"audio"


def test_soundcloud_rejects_success_without_audio_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeYoutubeDL:
        def __init__(self, _options):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def extract_info(self, _url, download=True):
            return {"title": "metadata only", "uploader": "artist"}

    monkeypatch.setitem(
        sys.modules,
        "yt_dlp",
        SimpleNamespace(YoutubeDL=FakeYoutubeDL),
    )
    monkeypatch.setattr(soundcloud, "check_ffmpeg", lambda: False)

    ok, failed = soundcloud.download_url(
        "https://soundcloud.com/example/track",
        Settings(output=tmp_path),
        lambda _message: None,
    )

    assert (ok, failed) == (0, 1)
    assert not list(tmp_path.rglob("*"))


def test_spotify_does_not_report_success_without_audio_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    monkeypatch.setattr(spotify, "_node_fallback_available", lambda: False)
    monkeypatch.setattr(
        spotify.subprocess,
        "run",
        lambda *_args, **_kwargs: type("Result", (), {"returncode": 0})(),
    )
    (tmp_path / "unrelated.mp3").write_bytes(b"old audio")
    messages: list[str] = []

    result = spotify.download(
        "oblivion grimes",
        Settings(output=tmp_path),
        messages.append,
    )

    assert result == 1
    assert any("без созданного аудиофайла" in message for message in messages)


def test_spotify_reports_success_when_audio_file_is_created(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    monkeypatch.setattr(spotify, "_node_fallback_available", lambda: False)

    def fake_run(*_args, **_kwargs):
        (tmp_path / "track.mp3").write_bytes(b"audio")
        return type("Result", (), {"returncode": 0})()

    monkeypatch.setattr(spotify.subprocess, "run", fake_run)

    assert spotify.download("query", Settings(output=tmp_path), lambda _message: None) == 0


@pytest.mark.parametrize("query,kind", [
    ("https://open.spotify.com/album/abc?si=123", "album"),
    ("https://open.spotify.com/intl-ru/playlist/abc", "playlist"),
    ("spotify:album:abc", "album"),
    ("https://open.spotify.com/track/abc", None),
    ("https://example.com/album/abc", None),
])
def test_spotify_collection_link_detection(query: str, kind: str | None) -> None:
    assert spotify.collection_kind(query) == kind


def test_spotify_album_creates_collection_folder_and_does_not_count_old_root_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from spotdl.types.song import Song
    from spotdl.utils.formatter import create_file_name

    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    (tmp_path / "Artist - One.mp3").write_bytes(b"old unrelated audio")
    folder = tmp_path / "Альбом - Album"
    folder.mkdir()
    existing = folder / "Artist - Two.mp3"
    existing.write_bytes(b"existing audio")
    song = Song(name="One", artists=["Artist"], artist="Artist", genres=[], disc_number=1, disc_count=1,
                album_name="Album", album_artist="Artist", duration=1, year=2020, date="2020", track_number=1,
                tracks_count=2, song_id="1", explicit=False, publisher="", url="", isrc=None, cover_url=None,
                copyright_text=None, list_name="Album", list_position=1, list_length=2)

    def run(cmd, *_args):
        template = cmd[cmd.index("--output") + 1]
        path = tmp_path / create_file_name(song, template, "mp3")
        assert path == folder / "Artist - One.mp3"
        path.write_bytes(b"new audio")
        return 0, "Found 2 songs in Album (Album)\nSkipping Artist - Two (file already exists)\nSkipping Artist - One (file already exists)"

    monkeypatch.setattr(spotify, "_run_gui_process", run)
    outcomes = []
    assert spotify.download("https://open.spotify.com/album/abc", Settings(output=tmp_path), lambda _msg: None, gui=True, on_result=outcomes.append) == 0
    assert set(outcomes[0]["files"]) == {str(folder / "Artist - One.mp3"), str(existing)}
    assert (tmp_path / "Artist - One.mp3").read_bytes() == b"old unrelated audio"


def test_spotify_playlist_template_keeps_dangerous_name_inside_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from spotdl.types.song import Song
    from spotdl.utils.formatter import create_file_name

    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    song = Song(name="Track", artists=["Artist"], artist="Artist", genres=[], disc_number=1, disc_count=1,
                album_name="Album", album_artist="Artist", duration=1, year=2020, date="2020", track_number=1,
                tracks_count=1, song_id="1", explicit=False, publisher="", url="", isrc=None, cover_url=None,
                copyright_text=None, list_name="../../Favorites", list_position=1, list_length=1)

    def run(cmd, *_args):
        path = tmp_path / create_file_name(song, cmd[cmd.index("--output") + 1], "mp3")
        assert path.parent.parent == tmp_path
        assert path.parent.name.startswith("Плейлист - ")
        path.parent.mkdir()
        path.write_bytes(b"audio")
        return 0, "Found 1 songs in ../../Favorites (Playlist)"

    monkeypatch.setattr(spotify, "_run_gui_process", run)
    assert spotify.download("https://open.spotify.com/playlist/abc", Settings(output=tmp_path), lambda _msg: None, gui=True) == 0


def test_spotify_gui_collects_subprocess_output(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    script = "from pathlib import Path; Path('track.mp3').write_bytes(b'audio'); print('Трек обработан')"
    monkeypatch.setattr(spotify, "_spotdl_cmd", lambda: [sys.executable, "-c", script])
    messages: list[str] = []

    assert spotify.download("query", Settings(output=tmp_path), messages.append, gui=True) == 0
    assert "Трек обработан" in messages


def test_spotify_output_is_delivered_while_process_is_running(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    received = threading.Event()
    results = []
    command = [sys.executable, "-u", "-c", "import time; print('Processing query: test', flush=True); time.sleep(1); print('done', flush=True)"]
    thread = threading.Thread(target=lambda: results.append(spotify._run_gui_process(command, tmp_path, env, lambda _line: received.set(), lambda _stage: None)))
    thread.start()
    try:
        assert received.wait(5)
        assert thread.is_alive()
    finally:
        thread.join(5)
    assert results[0][0] == 0


def test_spotify_confirms_only_matching_skip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    monkeypatch.setattr(spotify, "_run_gui_process", lambda *_args: (0, "Skipping First - One (file already exists)"))
    (tmp_path / "unrelated.mp3").write_bytes(b"old audio")
    outcomes: list[dict] = []
    assert spotify.download("query", Settings(output=tmp_path), lambda _message: None, gui=True, on_result=outcomes.append) == 1
    assert outcomes[-1]["status"] == "unverified"
    (tmp_path / "First - One.mp3").write_bytes(b"correct audio")
    assert spotify.download("query", Settings(output=tmp_path), lambda _message: None, gui=True, on_result=outcomes.append) == 0
    assert outcomes[-1]["status"] == "skipped"
    assert outcomes[-1]["files"] == [str(tmp_path / "First - One.mp3")]


def test_spotify_reports_saved_file_with_processing_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    def run(*_args):
        (tmp_path / "track.mp3").write_bytes(b"audio")
        return 0, "ERROR: metadata failed"
    monkeypatch.setattr(spotify, "_run_gui_process", run)
    outcomes: list[dict] = []
    assert spotify.download("query", Settings(output=tmp_path), lambda _message: None, gui=True, on_result=outcomes.append) == 0
    assert outcomes[0]["status"] == "partial"


def test_soundcloud_does_not_count_unrelated_existing_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeYoutubeDL:
        def __init__(self, _options): pass
        def __enter__(self): return self
        def __exit__(self, *_args): return False
        def extract_info(self, _url, download=True): return {"title": "new track"}
        def prepare_filename(self, _info): return str(tmp_path / "new track.mp3")

    (tmp_path / "unrelated.mp3").write_bytes(b"old audio")
    monkeypatch.setitem(sys.modules, "yt_dlp", SimpleNamespace(YoutubeDL=FakeYoutubeDL))
    monkeypatch.setattr(soundcloud, "check_ffmpeg", lambda: False)
    assert soundcloud.download_url("https://soundcloud.com/test", Settings(output=tmp_path), lambda _message: None) == (0, 1)
    (tmp_path / "new track.mp3").write_bytes(b"existing audio")
    result: list[dict] = []
    assert soundcloud.download_url("https://soundcloud.com/test", Settings(output=tmp_path), lambda _message: None, on_result=result.append) == (1, 0)
    assert result[0]["status"] == "skipped"


def test_audio_report_uses_actual_file_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from muzikalniy_vorishka.audio_report import describe
    import mutagen

    path = tmp_path / "track.m4a"
    path.write_bytes(b"audio")
    audio = type("MP4", (), {"__module__": "mutagen.mp4", "info": SimpleNamespace(bitrate=192000)})()
    monkeypatch.setattr(mutagen, "File", lambda _path: audio)
    assert describe(path) == "track.m4a — M4A · 192 кбит/с"
    audio.info.codec = "mp4a.40.2"
    assert describe(path) == "track.m4a — AAC (M4A) · 192 кбит/с"
    audio.info.codec = "alac"
    assert describe(path) == "track.m4a — ALAC (M4A) · 192 кбит/с"
    monkeypatch.setattr(mutagen, "File", lambda _path: None)
    assert describe(path) == "track.m4a — формат не определён"
