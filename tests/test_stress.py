"""Deterministic stress checks for stateful and terminal-safe code paths."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from rich.console import Console

from muzikalniy_vorishka import ui
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.journal import DownloadJournal


@pytest.mark.stress
def test_journal_repeated_resume_and_recovery(tmp_path: Path) -> None:
    journal = DownloadJournal(tmp_path / "downloads.sqlite3")
    for index in range(100):
        target = tmp_path / f"track-{index}.mp3"
        assert journal.begin("stress", str(index), str(index), target)
        target.write_bytes(b"audio")
        journal.finish("stress", str(index), success=True)
        assert not journal.begin("stress", str(index), str(index), target)
        target.unlink()
        assert journal.begin("stress", str(index), str(index), target)
        journal.finish("stress", str(index), success=False, error="retry")
    assert len(journal.list_entries(200)) == 100


@pytest.mark.stress
def test_corrupt_config_does_not_break_startup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import muzikalniy_vorishka.config as config

    monkeypatch.setattr(config, "APP_CONFIG_FILE", tmp_path / "config.json")
    monkeypatch.setattr(config, "APP_CONFIG_DIR", tmp_path)
    config.APP_CONFIG_FILE.write_text("{broken", encoding="utf-8")
    settings = Settings(output=tmp_path / "downloads")
    settings.resolve()
    assert settings.output.is_dir()


@pytest.mark.stress
@pytest.mark.parametrize("width", [20, 24, 30, 40, 80, 120, 240])
def test_banner_renders_without_terminal_overflow(width: int) -> None:
    from io import StringIO

    stream = StringIO()
    ui.console = Console(
        width=width,
        file=stream,
        theme=ui.PURPLE_THEME,
        color_system=None,
    )
    ui.show_banner()
    for line in stream.getvalue().splitlines():
        assert len(line) <= width
