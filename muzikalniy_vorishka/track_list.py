"""Read a simple CSV library exported from a music service."""

from __future__ import annotations

import csv
from pathlib import Path


def _header(value: str) -> str:
    return "".join(char for char in value.casefold() if char.isalnum())


_ARTIST_HEADERS = {"artist", "artists", "artistname", "artistnames", "исполнитель", "исполнители"}
_TITLE_HEADERS = {"track", "title", "trackname", "song", "songname", "название", "трек", "названиетрека"}


def read_csv_tracks(path: Path) -> tuple[list[tuple[str, str]], list[int]]:
    """Return (artist, title) pairs and line numbers with missing fields."""
    if path.suffix.lower() != ".csv":
        raise ValueError("Нужен файл CSV")
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            sample = file.read(8192)
            file.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except csv.Error:
                dialect = csv.excel
            reader = csv.reader(file, dialect)
            header = next(reader, None)
            if not header:
                raise ValueError("CSV-файл пуст")
            normalized = [_header(value) for value in header]
            artist = next((i for i, value in enumerate(normalized) if value in _ARTIST_HEADERS), None)
            title = next((i for i, value in enumerate(normalized) if value in _TITLE_HEADERS), None)
            if artist is None or title is None:
                raise ValueError("В CSV нужны столбцы исполнителя и названия трека")
            tracks: list[tuple[str, str]] = []
            skipped: list[int] = []
            for row in reader:
                if not row or not any(value.strip() for value in row):
                    continue
                if len(row) <= max(artist, title) or not row[artist].strip() or not row[title].strip():
                    skipped.append(reader.line_num)
                    continue
                tracks.append((row[artist].strip(), row[title].strip()))
    except UnicodeDecodeError as exc:
        raise ValueError("Сохраните CSV в кодировке UTF-8") from exc
    except csv.Error as exc:
        raise ValueError(f"Не удалось прочитать CSV: {exc}") from exc
    return tracks, skipped
