from __future__ import annotations

from pathlib import Path

import pytest

from muzikalniy_vorishka.common import check_ffmpeg, sanitize_filename
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.sources.soundcloud import _ydl_opts
from muzikalniy_vorishka.sources import spotify
from muzikalniy_vorishka.sources.yandex import download_track
from muzikalniy_vorishka.sources.yandex import parse_playlist_ref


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


def test_spotify_does_not_report_success_without_audio_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(spotify, "spotdl_available", lambda: True)
    monkeypatch.setattr(spotify, "ensure_ffmpeg", lambda _log: True)
    monkeypatch.setattr(spotify, "_local_ffmpeg_path", lambda: None)
    monkeypatch.setattr(
        spotify.subprocess,
        "run",
        lambda *_args, **_kwargs: type("Result", (), {"returncode": 0})(),
    )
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

    def fake_run(*_args, **_kwargs):
        (tmp_path / "track.mp3").write_bytes(b"audio")
        return type("Result", (), {"returncode": 0})()

    monkeypatch.setattr(spotify.subprocess, "run", fake_run)

    assert spotify.download("query", Settings(output=tmp_path), lambda _message: None) == 0
