"""Yandex Music download backend."""

from __future__ import annotations

import os
import logging
import re
from pathlib import Path
from typing import Callable, Optional

import requests

from muzikalniy_vorishka.common import (
    ensure_dir,
    format_duration_ms,
    retry_call,
    sanitize_filename,
)
from muzikalniy_vorishka.config import Settings, YM_TOKEN_FILE
from muzikalniy_vorishka.audio_report import describe

LogFn = Callable[[str], None]


def _log_default(msg: str) -> None:
    print(msg)


def load_token(settings: Settings) -> Optional[str]:
    if settings.ym_token:
        return settings.ym_token
    for key in ("MUZIKALNIY_VORISHKA_TOKEN", "YANDEX_MUSIC_TOKEN"):
        env = os.environ.get(key)
        if env:
            return env.strip()
    for path in (
        settings.ym_token_file,
        Path.home() / ".muzikalniy_vorishka_token",
        Path.home() / ".ym_token",
    ):
        try:
            if path.is_file():
                text = path.read_text(encoding="utf-8").strip()
                if text:
                    return text
        except OSError:
            continue
    return None


def save_token(token: str, path: Path = YM_TOKEN_FILE) -> None:
    token = token.strip()
    if not token:
        raise ValueError("Пустой токен Яндекс Музыки")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(token + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        tmp.replace(path)
    finally:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
    try:
        path.chmod(0o600)
    except OSError:
        pass


def create_client(settings: Settings, log: LogFn = _log_default):
    from yandex_music import Client

    token = load_token(settings)
    request = None
    if settings.proxy:
        from yandex_music.utils.request import Request

        request = Request(proxy_url=settings.proxy)

    def init_client():
        client = (
            Client(token, request=request)
            if token and request
            else Client(token)
            if token
            else Client(request=request)
            if request
            else Client()
        )
        return client.init()

    try:
        client = retry_call(init_client, attempts=3)
    except Exception as exc:
        proxy_hint = " Проверьте прокси/VPN в настройках." if settings.proxy else ""
        raise RuntimeError(
            f"Не удалось подключиться к Яндекс Музыке.{proxy_hint} Причина: {exc}"
        ) from exc
    if token:
        if client.me and client.me.account:
            name = (
                client.me.account.display_name
                or client.me.account.login
                or "?"
            )
            log(f"[ok] Яндекс Музыка: {name}")
        return client

    log("[warn] Нет токена — только превью ~30 сек. Сделайте «Войти в аккаунт».")
    return client


def device_auth(settings: Settings, on_code, should_cancel=None) -> str:
    from yandex_music import Client

    if settings.proxy:
        from yandex_music.utils.request import Request

        client = Client(request=Request(proxy_url=settings.proxy))
    else:
        client = Client()

    # The library's debug decorator logs return values, including OAuth tokens.
    logger = logging.getLogger("yandex_music._client.device_auth")
    previous_level = logger.level
    logger.setLevel(max(previous_level, logging.INFO))
    try:
        oauth = client.device_auth(on_code=on_code, should_cancel=should_cancel)
    finally:
        logger.setLevel(previous_level)
    return oauth.access_token


def login(settings: Settings, log: LogFn = _log_default) -> str:
    def on_code(code) -> None:
        log(f"Откройте:  {code.verification_url}")
        log(f"Код:       {code.user_code}")
        log("Подтвердите вход в браузере…")

    token = device_auth(settings, on_code)
    save_token(token, settings.ym_token_file)
    settings.ym_token = token
    log(f"[ok] Токен сохранён → {settings.ym_token_file}")
    return token


def _artists(track) -> str:
    if not track.artists:
        return "Unknown Artist"
    return ", ".join(a.name for a in track.artists if a.name)


def _title(track) -> str:
    title = track.title or "Unknown"
    if track.version:
        title = f"{title} ({track.version})"
    return title


def _label(track) -> str:
    return f"{_artists(track)} — {_title(track)}"


def _filepath(track, output_dir: Path, codec: str, template: str) -> Path:
    artist = sanitize_filename(_artists(track))
    title = sanitize_filename(_title(track))
    album = sanitize_filename(
        track.albums[0].title if track.albums else "Unknown Album"
    )
    track_num = ""
    if track.albums and getattr(track.albums[0], "track_position", None):
        pos = track.albums[0].track_position
        if pos and getattr(pos, "index", None):
            track_num = f"{pos.index:02d}"
    name = sanitize_filename(
        template.format(
            artist=artist, title=title, album=album, track=track_num, id=track.id
        )
    )
    ext = "mp3" if codec == "mp3" else "m4a"
    return output_dir / f"{name}.{ext}"


def _cover_url(track) -> Optional[str]:
    cover = getattr(track, "cover_uri", None)
    if not cover and track.albums:
        cover = getattr(track.albums[0], "cover_uri", None)
    if not cover:
        return None
    return f"https://{cover.replace('%%', 'orig')}"


def _embed_cover(path: Path, track, codec: str, album_title: str, settings: Settings, log: LogFn) -> None:
    try:
        from mutagen.id3 import APIC, ID3, ID3NoHeaderError, TALB, TIT2, TPE1
        from mutagen.mp4 import MP4, MP4Cover
    except ImportError:
        return

    url = _cover_url(track)
    if not url or not path.exists():
        return
    try:
        proxies = None
        if settings.proxy:
            proxies = {
                "http": settings.proxy,
                "https": settings.proxy,
            }
        image = retry_call(
            lambda: requests.get(url, timeout=15, proxies=proxies),
            attempts=3,
        )
        image.raise_for_status()
        image_bytes = image.content
    except requests.RequestException as exc:
        log(f"[warn] не удалось загрузить обложку: {exc}")
        return

    try:
        if codec == "mp3":
            try:
                tags = ID3(path)
            except ID3NoHeaderError:
                tags = ID3()
            tags["TIT2"] = TIT2(encoding=3, text=[_title(track)])
            tags["TPE1"] = TPE1(encoding=3, text=[_artists(track)])
            tags["TALB"] = TALB(encoding=3, text=[album_title])
            tags["APIC"] = APIC(
                encoding=3, mime="image/jpeg", type=3, desc="Cover", data=image_bytes
            )
            tags.save(path)
        else:
            audio = MP4(path)
            audio["\xa9nam"] = [_title(track)]
            audio["\xa9ART"] = [_artists(track)]
            audio["\xa9alb"] = [album_title]
            audio["covr"] = [MP4Cover(image_bytes, imageformat=MP4Cover.FORMAT_JPEG)]
            audio.save()
    except (OSError, ValueError, TypeError) as exc:
        log(f"[warn] не удалось записать метаданные: {exc}")
        return


def _pick_bitrate(track, preferred: int, codec: str) -> int:
    from yandex_music.exceptions import YandexMusicError

    try:
        infos = track.get_download_info()
    except YandexMusicError:
        return preferred
    if not infos:
        return preferred
    same = [i for i in infos if (i.codec or "").lower() == codec.lower()]
    candidates = same or list(infos)
    bitrates = sorted(
        {i.bitrate_in_kbps for i in candidates if i.bitrate_in_kbps}, reverse=True
    )
    if not bitrates:
        return preferred
    if preferred in bitrates:
        return preferred
    lower = [b for b in bitrates if b <= preferred]
    return lower[0] if lower else bitrates[0]


def download_track(track, settings: Settings, log: LogFn = _log_default, *, on_result=None, on_stage=None) -> Optional[Path]:
    from yandex_music.exceptions import InvalidBitrateError, YandexMusicError

    if track is None:
        log("[err] трек недоступен")
        return None
    label = _label(track)
    if not track.available:
        log(f"[err] недоступен: {label}")
        return None

    out = ensure_dir(settings.resolved_output())
    path = _filepath(track, out, settings.codec, settings.template)
    if settings.skip_existing and path.exists() and path.stat().st_size > 0:
        log(f"[skip] {path.name}")
        if on_result:
            on_result({"status": "skipped", "files": [str(path)]})
        log(f"[skip] {describe(path)}")
        return path
    if path.exists() and path.stat().st_size > 0:
        stem = f"{path.stem} [{track.id}]"
        path = path.with_name(f"{stem}{path.suffix}")

    br = _pick_bitrate(track, settings.bitrate, settings.codec)
    temp_path = path.with_suffix(path.suffix + ".part")

    def download_once(codec: str, bitrate: int) -> None:
        temp_path.unlink(missing_ok=True)
        track.download(str(temp_path), codec=codec, bitrate_in_kbps=bitrate)

    try:
        if on_stage:
            on_stage("Скачиваем аудио…")
        retry_call(
            lambda: download_once(settings.codec, br),
            attempts=3,
            delay=1.0,
        )
    except InvalidBitrateError:
        try:
            infos = track.get_download_info()
            if not infos:
                log(f"[err] нет вариантов: {label}")
                return None
            best = max(infos, key=lambda i: i.bitrate_in_kbps or 0)
            ext = "mp3" if (best.codec or "mp3") == "mp3" else "m4a"
            path = path.with_suffix(f".{ext}")
            temp_path = path.with_suffix(path.suffix + ".part")
            retry_call(
                lambda: download_once(
                    best.codec or "mp3",
                    best.bitrate_in_kbps or 192,
                ),
                attempts=3,
                delay=1.0,
            )
            br = best.bitrate_in_kbps or 0
        except (YandexMusicError, OSError) as e:
            temp_path.unlink(missing_ok=True)
            log(f"[err] {label}: {e}")
            return None
    except (YandexMusicError, OSError) as e:
        temp_path.unlink(missing_ok=True)
        log(f"[err] {label}: {e}")
        return None

    if not temp_path.is_file() or temp_path.stat().st_size == 0:
        temp_path.unlink(missing_ok=True)
        log(f"[err] загрузка не создала корректный файл: {label}")
        return None
    temp_path.replace(path)
    if on_stage:
        on_stage("Сохраняем данные и обложку…")
    album_title = track.albums[0].title if track.albums else "Unknown Album"
    _embed_cover(path, track, settings.codec, album_title, settings, log)
    size_kb = path.stat().st_size // 1024 if path.exists() else 0
    log(
        f"[ok] {label}  [{format_duration_ms(track.duration_ms)}, "
        f"вариант {br} кбит/с, {size_kb} КБ] → {path.name}"
    )
    log(f"[ok] Получено: {describe(path)}")
    if on_result:
        on_result({"status": "downloaded", "files": [str(path)]})
    return path


def download_many(tracks, settings: Settings, log: LogFn = _log_default) -> tuple[int, int]:
    from muzikalniy_vorishka.journal import DownloadJournal

    ok = fail = 0
    failed_labels: list[str] = []
    total = len(tracks)
    journal = DownloadJournal(settings.journal_path())
    for i, t in enumerate(tracks, 1):
        log(f"[{i}/{total}]")
        output_dir = settings.resolved_output()
        expected = _filepath(t, output_dir, settings.codec, settings.template)
        key = f"{output_dir}::{getattr(t, 'id', i)}"
        label = _label(t)
        if not journal.begin("yandex", key, label, expected):
            log(f"[skip] журнал: {label}")
            ok += 1
            continue
        result = download_track(t, settings, log)
        journal.finish(
            "yandex",
            key,
            success=bool(result),
            error=None if result else "download failed",
        )
        if result:
            ok += 1
        else:
            fail += 1
            failed_labels.append(label)
    if failed_labels:
        log(f"[warn] Не удалось скачать: {', '.join(failed_labels[:5])}")
        if len(failed_labels) > 5:
            log(f"[warn] И ещё ошибок: {len(failed_labels) - 5}")
    return ok, fail


def search_tracks(client, query: str, limit: int = 10):
    result = client.search(query, type_="track", page=0)
    if not result or not result.tracks or not result.tracks.results:
        return []
    return result.tracks.results[:limit]


def get_track(client, target: str):
    """ID, URL or search query → Track."""
    import re

    raw = target.strip()
    m = re.search(
        r"(?:music\.yandex\.(?:ru|com|by|kz)|music\.yandex)/"
        r"(?:album/\d+/)?track/(\d+)",
        raw,
        re.I,
    )
    if m and "/track/" in raw:
        tracks = client.tracks([m.group(1)])
        return tracks[0] if tracks else None

    if raw.isdigit() or ":" in raw:
        tracks = client.tracks([raw])
        return tracks[0] if tracks else None

    found = search_tracks(client, raw, limit=1)
    return found[0] if found else None


def get_album_tracks(client, target: str) -> tuple[str, list]:
    import re

    raw = target.strip()
    m = re.search(
        r"(?:music\.yandex\.(?:ru|com|by|kz)|music\.yandex)/album/(\d+)",
        raw,
        re.I,
    )
    album_id = m.group(1) if m else (raw if raw.isdigit() else None)
    if not album_id:
        raise ValueError("Нужен ID альбома или ссылка music.yandex")

    album = client.albums_with_tracks(album_id)
    if not album:
        raise ValueError("Альбом не найден")

    title = album.title or album_id
    artists = ", ".join(a.name for a in (album.artists or []) if a.name) or "Unknown"
    folder_name = sanitize_filename(f"{artists} - {title}")
    tracks = []
    for volume in album.volumes or []:
        for t in volume:
            if t:
                tracks.append(t)
    return folder_name, tracks


# UUID плейлиста (новый формат Яндекс Музыки)
_PLAYLIST_UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.I,
)
_URL_USER_PLAYLIST_RE = re.compile(
    r"(?:music\.yandex\.(?:ru|com|by|kz)|music\.yandex)"
    r"/users/([^/?#]+)/playlists/(\d+)",
    re.I,
)
_URL_UUID_PLAYLIST_RE = re.compile(
    r"(?:music\.yandex\.(?:ru|com|by|kz)|music\.yandex)"
    r"/playlists/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
    re.I,
)


def parse_playlist_ref(raw: str) -> dict:
    """
    Преобразует любой пользовательский ввод в параметры API.

    Принимает:
      - полную ссылку .../users/{owner}/playlists/{kind}
      - полную ссылку .../playlists/{uuid}
      - UUID (27cd9d80-c1e1-89d9-ae57-4e0ff42ef3f6)
      - owner:kind  (логин:номер или uid:номер)
      - просто число kind (плейлист текущего пользователя)

    Returns:
        dict:
          mode: "uuid" | "owner_kind" | "kind"
          uuid / owner / kind — заполнены по mode
    """
    text = (raw or "").strip()
    if not text:
        raise ValueError(
            "Пустой ввод. Вставь ссылку на плейлист или его ID "
            "(например: 27cd9d80-c1e1-89d9-ae57-4e0ff42ef3f6)"
        )

    # 1) URL: /users/{owner}/playlists/{kind}
    m = _URL_USER_PLAYLIST_RE.search(text)
    if m:
        return {
            "mode": "owner_kind",
            "owner": m.group(1),
            "kind": m.group(2),
            "uuid": None,
        }

    # 2) URL: /playlists/{uuid}
    m = _URL_UUID_PLAYLIST_RE.search(text)
    if m:
        return {
            "mode": "uuid",
            "uuid": m.group(1).lower(),
            "owner": None,
            "kind": None,
        }

    # 3) owner:kind  (login:1000 / uid:1000); kind может быть UUID
    if ":" in text and "://" not in text:
        owner, kind = text.split(":", 1)
        owner, kind = owner.strip(), kind.strip()
        if owner and kind:
            if _PLAYLIST_UUID_RE.fullmatch(kind):
                return {
                    "mode": "uuid",
                    "uuid": kind.lower(),
                    "owner": None,
                    "kind": None,
                }
            return {
                "mode": "owner_kind",
                "owner": owner,
                "kind": kind,
                "uuid": None,
            }

    # 4) Голый UUID или UUID внутри произвольной строки
    m = _PLAYLIST_UUID_RE.search(text)
    if m:
        return {
            "mode": "uuid",
            "uuid": m.group(0).lower(),
            "owner": None,
            "kind": None,
        }

    # 5) Только число — kind текущего пользователя
    if text.isdigit():
        return {
            "mode": "kind",
            "kind": text,
            "owner": None,
            "uuid": None,
        }

    raise ValueError(
        "Не удалось разобрать плейлист.\n"
        "Вставь ссылку на плейлист или его ID "
        "(например: 27cd9d80-c1e1-89d9-ae57-4e0ff42ef3f6)\n"
        "Также подойдут: https://music.yandex.ru/users/…/playlists/1000 "
        "или login:1000"
    )


def _fetch_playlist_tracks_list(playlist) -> list:
    from yandex_music.exceptions import YandexMusicError

    tracks = []
    short_list = list(playlist.tracks or [])
    if not short_list and hasattr(playlist, "fetch_tracks"):
        try:
            short_list = list(playlist.fetch_tracks() or [])
        except (YandexMusicError, AttributeError, TypeError):
            short_list = []

    missing_ids: list[str] = []
    for st in short_list:
        try:
            # TrackShort часто уже содержит полный .track — не дергаем API
            embedded = getattr(st, "track", None)
            if embedded is not None and getattr(embedded, "title", None) is not None:
                tracks.append(embedded)
                continue
            # уже полный Track
            if getattr(st, "title", None) is not None and not hasattr(st, "fetch_track"):
                tracks.append(st)
                continue
            tid = getattr(st, "track_id", None) or getattr(st, "id", None)
            if tid is not None:
                missing_ids.append(str(tid))
            elif hasattr(st, "fetch_track"):
                t = st.fetch_track()
                if t:
                    tracks.append(t)
        except (YandexMusicError, AttributeError):
            continue

    # догрузка оставшихся одним (или несколькими) запросами
    if missing_ids and getattr(playlist, "client", None):
        client = playlist.client
        chunk = 50
        for i in range(0, len(missing_ids), chunk):
            batch = missing_ids[i : i + chunk]
            try:
                fetched = client.tracks(batch) or []
                for t in fetched:
                    if t:
                        tracks.append(t)
            except YandexMusicError:
                for tid in batch:
                    try:
                        one = client.tracks([tid])
                        if one and one[0]:
                            tracks.append(one[0])
                    except YandexMusicError:
                        continue

    return tracks


def get_playlist_tracks(client, target: str) -> tuple[str, list]:
    """Скачать треки плейлиста по ссылке / UUID / owner:kind / kind."""
    from yandex_music.exceptions import YandexMusicError

    ref = parse_playlist_ref(target)
    playlist = None

    try:
        if ref["mode"] == "uuid":
            playlist = client.playlist(ref["uuid"])
            # fallback: иногда UUID отдают только через playlists_list + fetch
            if playlist is None:
                raise ValueError(f"Плейлист с UUID {ref['uuid']} не найден")
        elif ref["mode"] == "owner_kind":
            playlist = client.users_playlists(ref["kind"], ref["owner"])
        else:  # kind — текущего пользователя
            playlist = client.users_playlists(ref["kind"])
    except YandexMusicError as e:
        raise ValueError(f"Не удалось получить плейлист: {e}") from e

    if not playlist:
        raise ValueError(
            "Плейлист не найден. Проверь ссылку или ID "
            "(пример: 27cd9d80-c1e1-89d9-ae57-4e0ff42ef3f6)"
        )

    # если tracks пустые, а есть uuid — перезапросить полный объект
    if not (playlist.tracks) and getattr(playlist, "playlist_uuid", None):
        try:
            full = client.playlist(playlist.playlist_uuid)
            if full:
                playlist = full
        except YandexMusicError:
            pass

    label = playlist.title or ref.get("uuid") or f"{ref.get('owner')}:{ref.get('kind')}"
    title = sanitize_filename(str(label))
    tracks = _fetch_playlist_tracks_list(playlist)
    return title, tracks


def get_likes_tracks(client, limit: int = 0) -> list:
    from yandex_music.exceptions import YandexMusicError

    likes = client.users_likes_tracks()
    if not likes or not likes.tracks:
        return []
    short = likes.tracks
    if limit:
        short = short[:limit]
    tracks = []
    for st in short:
        try:
            t = st.fetch_track()
            if t:
                tracks.append(t)
        except YandexMusicError:
            continue
    return tracks


def track_display(track) -> dict:
    album = track.albums[0].title if track.albums else "—"
    return {
        "label": _label(track),
        "album": album,
        "duration": format_duration_ms(track.duration_ms),
        "id": str(track.id),
        "obj": track,
    }
