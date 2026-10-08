"""Optional live integration checks for all download sources.

Run explicitly with:
    MUSIC_INTEGRATION=1 python -m pytest -q -m integration
"""

from __future__ import annotations

import os

import pytest

pytestmark = pytest.mark.integration


def _enabled() -> None:
    if os.environ.get("MUSIC_INTEGRATION") != "1":
        pytest.skip("set MUSIC_INTEGRATION=1 to run external-service checks")


def test_yandex_api_integration() -> None:
    _enabled()
    from muzikalniy_vorishka.config import Settings
    from muzikalniy_vorishka.sources import yandex

    settings = Settings()
    settings.resolve()
    if not yandex.load_token(settings):
        pytest.skip("Yandex token is not configured")
    client = yandex.create_client(settings, lambda _message: None)
    assert yandex.get_track(client, "330765") is not None


def test_spotify_tool_integration() -> None:
    _enabled()
    from muzikalniy_vorishka.sources import spotify

    assert spotify.spotdl_available(), "spotdl is not installed"
    assert spotify.is_spotify_url("https://open.spotify.com/track/example")


def test_soundcloud_tool_integration() -> None:
    _enabled()
    from muzikalniy_vorishka.config import Settings
    from muzikalniy_vorishka.sources import soundcloud

    info = soundcloud.extract_info(
        "https://soundcloud.com/monstercat/monstercat-call-of-the-wild",
        Settings(),
        flat=True,
    )
    assert info.get("title") or info.get("entries")
