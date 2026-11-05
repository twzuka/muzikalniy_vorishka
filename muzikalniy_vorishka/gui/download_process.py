"""Run one GUI download in a separate, cancellable process."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.sources import soundcloud, spotify, yandex


def preview_tracks(source, tracks, settings, send) -> None:
    """Find candidates first so the user can choose what will be downloaded."""
    if source == "Яндекс Музыка":
        send("stage", "Подключаемся к Яндекс Музыке…")
        client = yandex.create_client(settings, lambda message: send("message", message))
    elif source == "Spotify":
        send("stage", "Подключаемся к Spotify…")
        if settings.proxy:
            for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
                os.environ[key] = settings.proxy
        from spotdl.utils.config import SPOTIFY_OPTIONS
        from spotdl.utils.spotify import SpotifyClient
        from spotdl.types.song import Song
        SpotifyClient.init(**SPOTIFY_OPTIONS)
    else:
        raise ValueError("Поиск CSV доступен для Яндекс Музыки и Spotify")
    rows = []
    for index, (artist, title) in enumerate(tracks, 1):
        query = f"{artist} - {title}"
        send("item", query)
        send("stage", f"Ищем совпадения: {index} из {len(tracks)}")
        candidates = []
        error = ""
        try:
            if source == "Яндекс Музыка":
                for track in yandex.search_tracks(client, query, limit=5):
                    album = track.albums[0].title if track.albums else ""
                    label = f"{yandex._artists(track)} — {yandex._title(track)}"
                    candidates.append({"label": f"{label} · {album}" if album else label, "target": str(track.id)})
            else:
                raw = Song.search(query)
                for item in (raw.get("tracks", {}).get("items", []) or [])[:5]:
                    identifier = str(item.get("id") or "")
                    if not identifier or not identifier.isalnum():
                        continue
                    artists = ", ".join(a.get("name", "") for a in item.get("artists", []) if a.get("name"))
                    label = f"{artists} — {item.get('name', '')}"
                    album = (item.get("album") or {}).get("name", "")
                    candidates.append({"label": f"{label} · {album}" if album else label, "target": f"https://open.spotify.com/track/{identifier}"})
        except Exception:
            error = "Не удалось выполнить поиск"
        rows.append({"artist": artist, "title": title, "candidates": candidates, "error": error})
        send("progress", [index, len(tracks)])
    send("review", rows)


def run_download(source, value, tracks, settings, send) -> None:
    log = lambda message: send("message", str(message))
    stage = lambda message: send("stage", str(message))
    if tracks:
        if source not in {"Spotify", "Яндекс Музыка"}:
            raise ValueError("Импорт CSV доступен для Яндекс Музыки и Spotify")
        client = yandex.create_client(settings, log) if source == "Яндекс Музыка" else None
        counts = {"downloaded": 0, "skipped": 0, "partial": 0, "unverified": 0, "failed": 0}
        failed = []
        for index, row in enumerate(tracks, 1):
            artist, title = row[:2]
            target = row[2] if len(row) > 2 else None
            query = f"{artist} - {title}"
            send("item", query)
            log(f"[{index}/{len(tracks)}] {query}")
            outcome = {}
            try:
                if source == "Яндекс Музыка":
                    stage("Получаем выбранный трек…")
                    found = client.tracks([target]) if target else yandex.search_tracks(client, query, limit=1)
                    ok = bool(found and yandex.download_track(found[0], settings, log, on_result=outcome.update, on_stage=stage))
                    if not found:
                        log(f"[err] Трек не найден: {query}")
                else:
                    ok = spotify.download(target or query, settings, log, gui=True, on_result=outcome.update, on_stage=stage) == 0
            except Exception as exc:
                log(f"[err] {query}: {exc}")
                ok = False
            status = outcome.get("status", "downloaded" if ok else "failed")
            if outcome.get("files"):
                send("files", outcome["files"])
            if not ok or status == "partial":
                failed.append(query)
            counts[status if status in counts else "failed"] += 1
            send("progress", [index, len(tracks)])
        summary = f"Скачано: {counts['downloaded']} · пропущено: {counts['skipped']} · с ошибками: {counts['partial']} · не подтверждено: {counts['unverified']} · ошибок: {counts['failed']}"
        log(summary)
        for query in failed:
            log(f"[err] {query}")
        log("Проверь файлы и найденные версии: точное совпадение не гарантируется.")
        send("partial" if failed else "finished", summary)
    elif source == "Яндекс Музыка":
        stage("Подключаемся к Яндекс Музыке…")
        client = yandex.create_client(settings, log)
        stage("Ищем трек…")
        track = yandex.get_track(client, value)
        outcome = {}
        if not yandex.download_track(track, settings, log, on_result=outcome.update, on_stage=stage):
            raise RuntimeError("Трек не скачан")
        if outcome.get("files"):
            send("files", outcome["files"])
        send("finished", "Файл уже существует" if outcome.get("status") == "skipped" else "Загрузка завершена")
    elif source == "Spotify":
        outcome = {}
        if spotify.download(value, settings, log, gui=True, on_result=outcome.update, on_stage=stage) != 0:
            raise RuntimeError("Не удалось подтвердить результат Spotify. Подробности — в журнале.")
        if outcome.get("files"):
            send("files", outcome["files"])
        log("Проверь файл и найденную версию трека.")
        is_collection = spotify.collection_kind(value) is not None
        if outcome.get("status") == "partial":
            send("partial", "Файл сохранён с ошибками · проверь журнал")
        elif is_collection:
            send("partial", "Состав подборки проверь в журнале")
        else:
            send("finished", "Файл уже существует" if outcome.get("status") == "skipped" else "Загрузка завершена")
    else:
        outcome = {}
        target = value.strip()
        is_link = target.lower().startswith(("http://", "https://", "soundcloud.com/", "www.soundcloud.com/", "on.soundcloud.com/"))
        if is_link:
            if not target.lower().startswith(("http://", "https://")):
                target = "https://" + target
        else:
            stage("Ищем трек в SoundCloud…")
            matches = soundcloud.search(target, settings, limit=1)
            if not matches or not matches[0].get("url"):
                raise RuntimeError("В SoundCloud ничего не найдено. Попробуй другой запрос или ссылку.")
            target = matches[0]["url"]
            log(f"[..] Первый результат SoundCloud: {matches[0]['label']}")
        ok, failed = soundcloud.download_url(target, settings, log, on_result=outcome.update, on_stage=stage)
        if outcome.get("files"):
            send("files", outcome["files"])
        if not ok:
            raise RuntimeError("Не удалось обработать запрос SoundCloud")
        if not is_link:
            log("Проверь, что найденная версия трека подходит.")
        send("partial" if failed else "finished", "Часть файлов не подтверждена" if failed else "Файл уже существует" if outcome.get("status") == "skipped" else "Загрузка завершена")


def _standard_stream(stream, handle_id: int, mode: str):
    if stream is not None:
        return stream
    # Windowed PyInstaller executables may set Python's standard streams to None,
    # even when their parent supplied pipe handles.
    import ctypes
    import msvcrt
    from ctypes import wintypes

    ctypes.windll.kernel32.GetStdHandle.restype = wintypes.HANDLE
    handle = ctypes.windll.kernel32.GetStdHandle(handle_id)
    fd = msvcrt.open_osfhandle(handle, os.O_RDONLY if "r" in mode else os.O_WRONLY)
    return os.fdopen(fd, mode, encoding="utf-8", buffering=1)


def main() -> int:
    reader = _standard_stream(sys.stdin, -10, "r")
    writer = _standard_stream(sys.stdout, -11, "w")

    def send(kind, value):
        writer.write(json.dumps([kind, value], ensure_ascii=False) + "\n")
        writer.flush()

    try:
        payload = json.loads(reader.readline())
        values = payload["settings"]
        values["output"] = Path(values["output"])
        values["ym_token_file"] = Path(values["ym_token_file"])
        if payload.get("mode") == "preview":
            preview_tracks(payload["source"], payload["tracks"], Settings(**values), send)
        else:
            run_download(payload["source"], payload["value"], payload["tracks"], Settings(**values), send)
    except Exception as exc:
        send("error", str(exc))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
