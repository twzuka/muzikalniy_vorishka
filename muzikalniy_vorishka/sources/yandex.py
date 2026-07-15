"""Yandex Music download backend."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

import requests

from muzikalniy_vorishka.common import (
    ensure_dir,
    format_duration_ms,
    sanitize_filename,
)
from muzikalniy_vorishka.config import Settings, YM_TOKEN_FILE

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
        if path.is_file():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
    return None


def save_token(token: str, path: Path = YM_TOKEN_FILE) -> None:
    path.write_text(token.strip() + "\n", encoding="utf-8")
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

    if token:
        client = (
            Client(token, request=request).init()
            if request
            else Client(token).init()
        )
        if client.me and client.me.account:
            name = (
                client.me.account.display_name
                or client.me.account.login
                or "?"
            )
            log(f"[ok] Яндекс Музыка: {name}")
        return client

    log("[warn] Нет токена — только превью ~30 сек. Сделайте «Войти в аккаунт».")
    return Client(request=request).init() if request else Client().init()


def login(settings: Settings, log: LogFn = _log_default) -> str:
    from yandex_music import Client

    def on_code(code) -> None:
        log(f"Откройте:  {code.verification_url}")
        log(f"Код:       {code.user_code}")
        log("Подтвердите вход в браузере…")

    if settings.proxy:
        from yandex_music.utils.request import Request

        client = Client(request=Request(proxy_url=settings.proxy))
    else:
        client = Client()

    oauth = client.device_auth(on_code=on_code)
    token = oauth.access_token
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


def _embed_cover(path: Path, track, codec: str, album_title: str) -> None:
    try:
        from mutagen.id3 import APIC, ID3, ID3NoHeaderError, TALB, TIT2, TPE1
        from mutagen.mp4 import MP4, MP4Cover
    except ImportError:
        return

    url = _cover_url(track)
    if not url or not path.exists():
        return
    try:
        image = requests.get(url, timeout=15)
        image.raise_for_status()
        image_bytes = image.content
    except requests.RequestException:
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
    except Exception:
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


def download_track(track, settings: Settings, log: LogFn = _log_default) -> Optional[Path]:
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
        return path

    br = _pick_bitrate(track, settings.bitrate, settings.codec)
    try:
        track.download(str(path), codec=settings.codec, bitrate_in_kbps=br)
    except InvalidBitrateError:
        try:
            infos = track.get_download_info()
            if not infos:
                log(f"[err] нет вариантов: {label}")
                return None
            best = max(infos, key=lambda i: i.bitrate_in_kbps or 0)
            ext = "mp3" if (best.codec or "mp3") == "mp3" else "m4a"
            path = path.with_suffix(f".{ext}")
            track.download(
                str(path),
                codec=best.codec or "mp3",
                bitrate_in_kbps=best.bitrate_in_kbps or 192,
            )
            br = best.bitrate_in_kbps or 0
        except YandexMusicError as e:
            log(f"[err] {label}: {e}")
            return None
    except YandexMusicError as e:
        log(f"[err] {label}: {e}")
        return None

    album_title = track.albums[0].title if track.albums else "Unknown Album"
    _embed_cover(path, track, settings.codec, album_title)
    size_kb = path.stat().st_size // 1024 if path.exists() else 0
    log(
        f"[ok] {label}  [{format_duration_ms(track.duration_ms)}, "
        f"{br} kbps, {size_kb} KB] → {path.name}"
    )
    return path


def download_many(tracks, settings: Settings, log: LogFn = _log_default) -> tuple[int, int]:
    ok = fail = 0
    total = len(tracks)
    for i, t in enumerate(tracks, 1):
        log(f"[{i}/{total}]")
        if download_track(t, settings, log):
            ok += 1
        else:
            fail += 1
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


def get_playlist_tracks(client, target: str) -> tuple[str, list]:
    import re
    from yandex_music.exceptions import YandexMusicError

    raw = target.strip()
    m = re.search(
        r"(?:music\.yandex\.(?:ru|com|by|kz)|music\.yandex)/users/([^/]+)/playlists/(\d+)",
        raw,
        re.I,
    )
    if m:
        owner, kind_id = m.group(1), m.group(2)
    elif ":" in raw:
        owner, kind_id = raw.split(":", 1)
    else:
        raise ValueError("Нужна ссылка на плейлист или owner:kind")

    playlist = client.users_playlists(kind_id, owner)
    if not playlist:
        raise ValueError("Плейлист не найден")

    title = sanitize_filename(playlist.title or f"{owner}_{kind_id}")
    tracks = []
    for st in playlist.tracks or []:
        try:
            if hasattr(st, "fetch_track"):
                t = st.fetch_track()
                if t:
                    tracks.append(t)
            elif getattr(st, "track", None):
                tracks.append(st.track)
        except (YandexMusicError, AttributeError):
            continue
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
