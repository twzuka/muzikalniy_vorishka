"""Smoke tests for muzikalniy_vorishka (run: python -m tests.test_smoke)."""

from __future__ import annotations

import sys
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_installer_uses_project_requirements(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts import install_deps

    monkeypatch.chdir(tmp_path)
    with patch.object(install_deps, "pip_install", return_value=0) as install:
        assert install_deps.main([]) == 0
    install.assert_called_once_with("install", "-r", str(ROOT / "requirements.txt"), python=None)


def test_command_line_version() -> None:
    from muzikalniy_vorishka import __version__

    result = subprocess.run(
        [sys.executable, str(ROOT / "main.py"), "--version"],
        cwd=ROOT, text=True, capture_output=True, check=True, timeout=10,
    )
    assert result.stdout.strip() == __version__


def test_imports() -> None:
    from muzikalniy_vorishka import __version__
    from muzikalniy_vorishka.common import check_ffmpeg, sanitize_filename
    from muzikalniy_vorishka.config import Settings
    from muzikalniy_vorishka.sources import soundcloud, spotify, yandex

    assert __version__
    assert sanitize_filename('a/b') == "a_b"
    s = Settings()
    s.resolve()
    assert s.output.is_absolute()
    assert spotify.is_spotify_url("https://open.spotify.com/track/x")
    _ = yandex, soundcloud, check_ffmpeg()


def test_menu() -> None:
    from muzikalniy_vorishka import ui

    with patch.object(ui.Prompt, "ask", return_value="1"):
        assert ui.menu("t", [("a", "A"), ("b", "B")]) == "a"
    with patch.object(ui.Prompt, "ask", return_value="0"):
        assert ui.menu("t", [("a", "A")]) is None
    with patch.object(ui.Prompt, "ask", side_effect=EOFError):
        assert ui.menu("t", [("a", "A")]) is None
    with patch.object(ui.Prompt, "ask", side_effect=EOFError):
        ui.pause()  # must not raise


@pytest.mark.live
def test_yandex_live() -> None:
    from muzikalniy_vorishka.config import Settings
    from muzikalniy_vorishka.sources import yandex as ym

    s = Settings()
    s.resolve()
    if not ym.load_token(s):
        pytest.skip("no Yandex Music token")
        return
    try:
        client = ym.create_client(s, lambda _m: None)
        track = ym.get_track(client, "330765")
        found = ym.search_tracks(client, "radiohead creep", limit=1)
    except Exception:
        pytest.fail("Yandex Music request failed; details hidden to protect the token", pytrace=False)
    assert track is not None
    assert "Creep" in (track.title or "")
    assert found


def test_ffmpeg_detect() -> None:
    from muzikalniy_vorishka.common import which_ffmpeg

    path = which_ffmpeg()
    print("ffmpeg:", path)


def main() -> int:
    tests = [test_imports, test_menu, test_ffmpeg_detect, test_yandex_live]
    failed = 0
    for fn in tests:
        name = fn.__name__
        try:
            fn()
            print(f"OK  {name}")
        except pytest.skip.Exception as e:
            print(f"SKIP {name}: {e}")
        except Exception as e:
            failed += 1
            print(f"FAIL {name}: {e}")
            import traceback

            traceback.print_exc()
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
