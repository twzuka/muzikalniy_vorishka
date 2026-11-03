from pathlib import Path

import pytest

from muzikalniy_vorishka.track_list import read_csv_tracks


def test_csv_with_export_headers_and_quoted_values(tmp_path: Path) -> None:
    path = tmp_path / "library.csv"
    path.write_text(
        '\ufeffTrack Name,Artist Name(s),Album Name\n"Song, Part 1",Artist,Album\n',
        encoding="utf-8",
    )
    assert read_csv_tracks(path) == ([('Artist', 'Song, Part 1')], [])


def test_csv_with_semicolons_and_missing_fields(tmp_path: Path) -> None:
    path = tmp_path / "library.csv"
    path.write_text("Исполнитель;Трек\nАртист;Песня\n;Нет артиста\n", encoding="utf-8")
    assert read_csv_tracks(path) == ([('Артист', 'Песня')], [3])


def test_csv_rejects_missing_headers_and_other_formats(tmp_path: Path) -> None:
    path = tmp_path / "library.csv"
    path.write_text("Album,Year\nTest,2020\n", encoding="utf-8")
    with pytest.raises(ValueError, match="столбцы"):
        read_csv_tracks(path)
    with pytest.raises(ValueError, match="CSV"):
        read_csv_tracks(path.with_suffix(".xlsx"))


def test_csv_menu_processes_tracks_and_reports_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from muzikalniy_vorishka import ui
    from muzikalniy_vorishka.config import Settings

    path = tmp_path / "library.csv"
    path.write_text("Artist,Track\nFirst,One\nSecond,Two\n", encoding="utf-8")
    actions = iter(["csv", None])
    queries: list[str] = []
    messages: list[str] = []
    monkeypatch.setattr(ui, "menu", lambda *args, **kwargs: next(actions))
    monkeypatch.setattr(ui, "ask", lambda *_args: str(path))
    monkeypatch.setattr(ui.Confirm, "ask", lambda *args, **kwargs: True)
    monkeypatch.setattr(ui.sp, "spotdl_available", lambda: True)

    def download(query: str, *_args: object) -> int:
        queries.append(query)
        return int(query.startswith("Second"))

    monkeypatch.setattr(ui.sp, "download", download)
    monkeypatch.setattr(ui, "log", messages.append)
    monkeypatch.setattr(ui, "clear_screen", lambda: None)
    monkeypatch.setattr(ui, "show_banner", lambda: None)
    monkeypatch.setattr(ui, "status_bar", lambda *_args: None)
    monkeypatch.setattr(ui, "pause", lambda: None)
    monkeypatch.setattr(ui, "offer_open_folder", lambda *args, **kwargs: None)
    ui.spotify_menu(Settings(output=tmp_path))

    assert queries == ["First - One", "Second - Two"]
    assert any("обработано: 2; ошибок: 1" in message.lower() for message in messages)
    assert "[err] Second - Two" in messages
