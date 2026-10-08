from __future__ import annotations

import json
from pathlib import Path

from muzikalniy_vorishka import __version__
from muzikalniy_vorishka.journal import DownloadJournal
from muzikalniy_vorishka.release import diagnostic_report, is_update_available


def test_version_is_semver_like() -> None:
    assert len(__version__.split(".")) == 3


def test_diagnostic_report_is_redacted(tmp_path: Path) -> None:
    report = diagnostic_report(tmp_path, tmp_path / "report.json")
    data = json.loads(report.read_text(encoding="utf-8"))
    assert data["app_version"] == __version__
    assert data["data_root"] == "<application-data>"
    assert "token" not in report.read_text(encoding="utf-8").lower()


def test_journal_csv_export(tmp_path: Path) -> None:
    journal = DownloadJournal(tmp_path / "journal.sqlite3")
    target = tmp_path / "track.mp3"
    assert journal.begin("test", "1", "Artist - Track", target)
    journal.finish("test", "1", success=False, error="network")
    output = journal.export_csv(tmp_path / "report.csv")
    text = output.read_text(encoding="utf-8")
    assert "Artist - Track" in text
    assert "network" in text


def test_update_comparison() -> None:
    assert not is_update_available("v0.2.0")
    assert is_update_available("v0.2.1")
    assert not is_update_available("v0.1.99")
    assert not is_update_available("latest")
