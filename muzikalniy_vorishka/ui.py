"""Purple-accented interactive terminal UI."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path
from typing import Optional

from rich import box
from rich.align import Align
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, IntPrompt, Prompt
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
from rich.theme import Theme

from muzikalniy_vorishka.common import check_ffmpeg, open_folder
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.journal import DownloadJournal
from muzikalniy_vorishka.network import diagnose
from muzikalniy_vorishka.sources import soundcloud as sc
from muzikalniy_vorishka.sources import spotify as sp
from muzikalniy_vorishka.sources import yandex as ym
from muzikalniy_vorishka.tools import versions
from muzikalniy_vorishka.track_list import read_csv_tracks

# ── Purple palette ──────────────────────────────────────────────────────────
# violet / purple accents on dark base
PURPLE_THEME = Theme(
    {
        "accent": "#c084fc",
        "accent.dim": "#7c3aed",
        "accent.bright": "#e9d5ff",
        "title": "bold #e9d5ff",
        "subtitle": "#a78bfa",
        "ok": "bold #34d399",
        "err": "bold #f87171",
        "warn": "bold #fbbf24",
        "muted": "#6b7280",
        "menu": "#d8b4fe",
        "num": "bold #a855f7",
        "panel.border": "#7c3aed",
        "prompt": "bold #c084fc",
    }
)

console = Console(theme=PURPLE_THEME)
_BANNER_TITLE = "muzikalniy_vorishka"
_BANNER_WIDTH = len(_BANNER_TITLE) + 6


def _banner_text(width: int) -> Text:
    """Return a title that never wraps when the terminal is resized."""
    overflow = "ellipsis" if width >= _BANNER_WIDTH + 4 else "crop"
    return Text(_BANNER_TITLE, style="accent", no_wrap=True, overflow=overflow)


def log(msg: str) -> None:
    """Map [ok]/[err] tags to colored rich output."""
    if msg.startswith("[ok]"):
        console.print(f"  [ok]✓[/] {msg[4:].lstrip()}")
    elif msg.startswith("[err]"):
        console.print(f"  [err]✗[/] {msg[5:].lstrip()}")
    elif msg.startswith("[warn]"):
        console.print(f"  [warn]![/] {msg[6:].lstrip()}")
    elif msg.startswith("[skip]"):
        console.print(f"  [muted]·[/] {msg[6:].lstrip()}", style="muted")
    elif msg.startswith("[..]"):
        console.print(f"  [accent.dim]…[/] {msg[4:].lstrip()}", style="subtitle")
    elif msg.startswith("[") and "/" in msg[:8]:
        console.print(f"  [num]{msg}[/]", style="muted")
    else:
        console.print(f"  {msg}")


def report_error(settings: Settings, error: Exception) -> None:
    log(f"[err] {error}")
    if settings.debug:
        console.print_exception(show_locals=False)


def offer_open_folder(path: Path, *, success: bool = True) -> None:
    if not success:
        return
    if open_folder(path):
        log(f"[ok] Папка открыта: {path.resolve()}")
    else:
        log(f"[warn] Не удалось открыть папку автоматически: {path.resolve()}")


def clear_screen() -> None:
    console.clear()


def show_banner() -> None:
    art = Align.center(_banner_text(console.width))
    console.print(
        Panel(
            art,
            border_style="accent.dim",
            box=box.DOUBLE,
            padding=(0, 2),
            expand=False,
        )
    )
    console.print()


def menu(
    title: str,
    options: list[tuple[str, str]],
    *,
    allow_back: bool = True,
    back_label: str = "Назад",
) -> Optional[str]:
    """
    options: list of (key, label). key is returned.
    Returns None if back/quit chosen via 0.
    """
    table = Table(
        show_header=False,
        box=box.SIMPLE,
        padding=(0, 2),
        expand=True,
    )
    table.add_column("n", style="num", width=3, justify="right", no_wrap=True)
    table.add_column("item", style="menu", overflow="fold")

    keys: list[Optional[str]] = []
    for i, (key, label) in enumerate(options, 1):
        table.add_row(str(i), label)
        keys.append(key)

    if allow_back:
        table.add_row("0", f"[muted]{back_label}[/]")
        keys.append(None)

    console.print(
        Panel(
            table,
            title=f"[title]{title}[/]",
            border_style="accent.dim",
            box=box.ROUNDED,
            padding=(0, 1),
            expand=True,
        )
    )

    default = "0" if allow_back else "1"
    while True:
        try:
            choice = Prompt.ask(
                "[prompt]Выбор[/]",
                default=default,
                console=console,
            ).strip()
        except (EOFError, KeyboardInterrupt):
            console.print()
            return None
        if choice == "":
            choice = default
        if not choice.isdigit():
            console.print("[err]Введите номер из меню[/]")
            continue
        n = int(choice)
        if allow_back and n == 0:
            return None
        if 1 <= n <= len(options):
            return options[n - 1][0]
        console.print("[err]Нет такого пункта[/]")


def ask(text: str, default: str = "") -> str:
    try:
        if default:
            return Prompt.ask(
                f"[prompt]{text}[/]", default=default, console=console
            ).strip()
        return Prompt.ask(f"[prompt]{text}[/]", console=console).strip()
    except (EOFError, KeyboardInterrupt):
        console.print()
        return default or ""


def ask_int(text: str, default: int, minimum: int = 0) -> int:
    while True:
        try:
            val = IntPrompt.ask(
                f"[prompt]{text}[/]", default=default, console=console
            )
        except (EOFError, KeyboardInterrupt):
            console.print()
            return default
        if val >= minimum:
            return val
        console.print(f"[err]Минимум {minimum}[/]")


def pause() -> None:
    console.print()
    try:
        Prompt.ask("[muted]Enter — продолжить[/]", default="", console=console)
    except (EOFError, KeyboardInterrupt):
        console.print()


def status_bar(settings: Settings) -> None:
    from muzikalniy_vorishka.paths import project_root

    token_ok = bool(ym.load_token(settings))
    ffmpeg_ok = check_ffmpeg()
    try:
        out_disp = settings.output.relative_to(project_root())
    except ValueError:
        out_disp = settings.output
    parts = [
        f"[accent]выход:[/] {out_disp}",
        f"[accent]бит:[/] {settings.bitrate}",
        f"[accent]формат:[/] {settings.codec}",
        f"[accent]YM:[/] {'[ok]токен[/]' if token_ok else '[warn]нет токена[/]'}",
        f"[accent]ffmpeg:[/] {'[ok]ok[/]' if ffmpeg_ok else '[err]нет[/]'}",
    ]
    columns = 3 if console.width >= 110 else 2 if console.width >= 72 else 1
    status = Table.grid(expand=True, padding=(0, 1))
    for index in range(columns):
        status.add_column(ratio=1, overflow="ellipsis")
    for start in range(0, len(parts), columns):
        row = parts[start : start + columns]
        row.extend([""] * (columns - len(row)))
        status.add_row(*row)
    console.print(Rule(style="accent.dim"))
    console.print(status)
    console.print(Rule(style="accent.dim"))
    console.print()


# ── Source menus ────────────────────────────────────────────────────────────

def yandex_menu(settings: Settings) -> None:
    while True:
        clear_screen()
        show_banner()
        status_bar(settings)
        action = menu(
            "Яндекс Музыка",
            [
                ("track", "Скачать трек (ссылка / ID / название)"),
                ("search", "Поиск и выбор трека"),
                ("album", "Скачать альбом"),
                ("playlist", "Скачать плейлист"),
                ("likes", "«Мне нравится»"),
                ("login", "Войти в аккаунт (OAuth)"),
            ],
            back_label="К выбору сервиса",
        )
        if action is None:
            return

        try:
            if action == "login":
                console.print()
                ym.login(settings, log)
                pause()
                continue

            client = ym.create_client(settings, log)
            console.print()

            if action == "track":
                target = ask("Ссылка, ID или название трека")
                if not target:
                    continue
                track = ym.get_track(client, target)
                if not track:
                    log("[err] Трек не найден")
                else:
                    info = ym.track_display(track)
                    console.print(
                        Panel(
                            f"[accent.bright]{info['label']}[/]\n"
                            f"[muted]{info['album']} · {info['duration']} · id={info['id']}[/]",
                            border_style="accent.dim",
                            title="[title]Трек[/]",
                            expand=True,
                        )
                    )
                    if Confirm.ask("[prompt]Скачать?[/]", default=True, console=console):
                        result = ym.download_track(track, settings, log)
                        offer_open_folder(result.parent if result else settings.output, success=bool(result))

            elif action == "search":
                query = ask("Поиск")
                if not query:
                    continue
                limit = ask_int("Сколько результатов", 10, 1)
                found = ym.search_tracks(client, query, limit)
                if not found:
                    log("[err] Ничего не найдено")
                    pause()
                    continue
                opts = []
                for i, t in enumerate(found):
                    d = ym.track_display(t)
                    opts.append((str(i), f"{d['label']}  [muted]{d['duration']}[/]"))
                pick = menu("Результаты", opts, back_label="Отмена")
                if pick is None:
                    continue
                track = found[int(pick)]
                result = ym.download_track(track, settings, log)
                offer_open_folder(result.parent if result else settings.output, success=bool(result))

            elif action == "album":
                target = ask("Ссылка или ID альбома")
                if not target:
                    continue
                folder, tracks = ym.get_album_tracks(client, target)
                log(f"[..] Альбом: {folder} ({len(tracks)} треков)")
                if Confirm.ask("[prompt]Скачать все?[/]", default=True, console=console):
                    sub = replace(settings, output=settings.output / folder)
                    ok, fail = ym.download_many(tracks, sub, log)
                    log(f"[ok] Готово: {ok} ок, {fail} ошибок")
                    offer_open_folder(sub.output, success=ok > 0)

            elif action == "playlist":
                console.print(
                    "[muted]Вставь ссылку на плейлист или его ID "
                    "(например: 27cd9d80-c1e1-89d9-ae57-4e0ff42ef3f6)[/]\n"
                    "[muted]Также: music.yandex.ru/users/…/playlists/1000 "
                    "или login:1000[/]"
                )
                target = ask(
                    "Ссылка / ID плейлиста",
                    default="",
                )
                if not target:
                    continue
                try:
                    folder, tracks = ym.get_playlist_tracks(client, target)
                except ValueError as e:
                    log(f"[err] {e}")
                    pause()
                    continue
                if not tracks:
                    log("[err] В плейлисте нет доступных треков")
                    pause()
                    continue
                log(f"[..] Плейлист: {folder} ({len(tracks)} треков)")
                if Confirm.ask("[prompt]Скачать все?[/]", default=True, console=console):
                    sub = replace(settings, output=settings.output / folder)
                    ok, fail = ym.download_many(tracks, sub, log)
                    log(f"[ok] Готово: {ok} ок, {fail} ошибок")
                    offer_open_folder(sub.output, success=ok > 0)

            elif action == "likes":
                if not ym.load_token(settings):
                    log("[err] Нужен вход в аккаунт")
                    pause()
                    continue
                limit = ask_int("Лимит (0 = все)", 0, 0)
                tracks = ym.get_likes_tracks(client, limit)
                if not tracks:
                    log("[err] Список пуст")
                else:
                    log(f"[..] Треков: {len(tracks)}")
                    if Confirm.ask("[prompt]Скачать?[/]", default=True, console=console):
                        sub = replace(settings, output=settings.output / "likes")
                        ok, fail = ym.download_many(tracks, sub, log)
                        log(f"[ok] Готово: {ok} ок, {fail} ошибок")
                        offer_open_folder(sub.output, success=ok > 0)

        except Exception as e:
            report_error(settings, e)

        pause()


def spotify_menu(settings: Settings) -> None:
    while True:
        clear_screen()
        show_banner()
        status_bar(settings)
        console.print(
            Panel(
                "[subtitle]Spotify → метаданные · аудио подбирается с YouTube (spotDL)[/]\n"
                "[muted]Нужны: pip install spotdl · ffmpeg в PATH[/]",
                border_style="accent.dim",
                box=box.ROUNDED,
                expand=True,
            )
        )
        console.print()
        action = menu(
            "Spotify",
            [
                ("url", "Скачать по ссылке (трек / альбом / плейлист)"),
                ("search", "Скачать по названию (поиск)"),
                ("csv", "Скачать список треков из CSV"),
            ],
            back_label="К выбору сервиса",
        )
        if action is None:
            return

        if not sp.spotdl_available():
            log("[err] spotdl не установлен:  pip install spotdl")
            pause()
            continue

        console.print()
        try:
            if action == "url":
                url = ask("Ссылка open.spotify.com/…")
                if not url:
                    continue
                if not sp.is_spotify_url(url):
                    log("[warn] Похоже, это не Spotify-ссылка — всё равно попробуем")
                result = sp.download(url, settings, log)
                offer_open_folder(settings.output, success=result == 0)
            elif action == "search":
                query = ask("Название трека / исполнитель")
                if not query:
                    continue
                result = sp.download(query, settings, log)
                offer_open_folder(settings.output, success=result == 0)
            elif action == "csv":
                filename = ask("Путь к CSV-файлу").strip().strip('"')
                if not filename:
                    continue
                tracks, skipped = read_csv_tracks(Path(filename).expanduser())
                if skipped:
                    log(f"[warn] Пропущены строки без исполнителя или названия: {', '.join(map(str, skipped))}")
                if not tracks:
                    log("[err] В CSV нет подходящих треков")
                    pause()
                    continue
                log(f"[..] Найдено треков: {len(tracks)}")
                for artist, title in tracks[:5]:
                    log(f"[..] {artist} — {title}")
                if len(tracks) > 5:
                    log(f"[..] И ещё {len(tracks) - 5}")
                if not Confirm.ask("Начать поиск и загрузку?", default=True):
                    continue
                failed = []
                for index, (artist, title) in enumerate(tracks, 1):
                    query = f"{artist} - {title}"
                    log(f"[{index}/{len(tracks)}] {query}")
                    if sp.download(query, settings, log) != 0:
                        failed.append(query)
                log(f"[..] Обработано: {len(tracks)}; ошибок: {len(failed)}")
                for query in failed:
                    log(f"[err] {query}")
                log("[warn] Проверьте файлы и версии: успешный вызов не гарантирует точное совпадение")
                offer_open_folder(settings.output, success=len(failed) < len(tracks))
        except Exception as e:
            report_error(settings, e)

        pause()


def soundcloud_menu(settings: Settings) -> None:
    while True:
        clear_screen()
        show_banner()
        status_bar(settings)
        console.print(
            Panel(
                "[subtitle]SoundCloud · yt-dlp[/]\n"
                "[muted]Нужны: pip install yt-dlp · ffmpeg для mp3[/]",
                border_style="accent.dim",
                box=box.ROUNDED,
                expand=True,
            )
        )
        console.print()
        action = menu(
            "SoundCloud",
            [
                ("url", "Скачать по ссылке (трек / сет / плейлист)"),
                ("search", "Поиск и скачивание"),
            ],
            back_label="К выбору сервиса",
        )
        if action is None:
            return

        if not check_ffmpeg():
            log("[warn] ffmpeg не найден — конвертация в mp3 может не сработать")

        console.print()
        try:
            if action == "url":
                url = ask("Ссылка soundcloud.com/…")
                if not url:
                    continue
                try:
                    desc = sc.describe_url(url, settings)
                    log(f"[..] {desc}")
                except Exception as e:
                    report_error(settings, e)
                if Confirm.ask("[prompt]Скачать?[/]", default=True, console=console):
                    ok, fail = sc.download_url(url, settings, log)
                    offer_open_folder(settings.output, success=ok > 0 and fail == 0)

            elif action == "search":
                query = ask("Поиск на SoundCloud")
                if not query:
                    continue
                limit = ask_int("Сколько результатов", 10, 1)
                with console.status("[accent]Поиск…[/]", spinner="dots"):
                    results = sc.search(query, settings, limit)
                if not results:
                    log("[err] Ничего не найдено")
                    pause()
                    continue
                opts = [
                    (str(i), f"{r['label']}  [muted]{r['duration']}[/]")
                    for i, r in enumerate(results)
                ]
                pick = menu("Результаты", opts, back_label="Отмена")
                if pick is None:
                    continue
                item = results[int(pick)]
                url = item.get("url") or ""
                if not url:
                    log("[err] Нет URL у результата")
                else:
                    log(f"[..] {item['label']}")
                    ok, fail = sc.download_url(url, settings, log)
                    offer_open_folder(settings.output, success=ok > 0 and fail == 0)

        except Exception as e:
            report_error(settings, e)

        pause()


def settings_menu(settings: Settings) -> None:
    clear_screen()
    show_banner()
    console.print(
        Panel(
            f"[accent]Папка:[/]   {settings.output.resolve()}\n"
            f"[accent]Битрейт:[/] {settings.bitrate} kbps\n"
            f"[accent]Кодек:[/]   {settings.codec}\n"
            f"[accent]Шаблон:[/]  {settings.template}",
            title="[title]Настройки[/]",
            border_style="accent.dim",
            expand=True,
        )
    )
    console.print()
    action = menu(
        "Изменить",
        [
            ("output", "Папка загрузок"),
            ("bitrate", "Битрейт"),
            ("codec", "Кодек (mp3 / aac)"),
            ("template", "Шаблон имени файла"),
            ("debug", "Режим диагностики"),
            ("network", "Проверить сеть и VPN"),
            ("versions", "Версии инструментов"),
            ("journal", "Журнал загрузок"),
        ],
        back_label="Назад",
    )
    if action is None:
        return
    if action == "output":
        path = ask("Путь к папке", str(settings.output))
        if path:
            p = Path(path).expanduser()
            if not p.is_absolute():
                from muzikalniy_vorishka.paths import project_root

                p = (project_root() / p).resolve()
            settings.output = p
    elif action == "bitrate":
        settings.bitrate = ask_int("Битрейт (32–320)", settings.bitrate, 32)
        settings.bitrate = min(settings.bitrate, 320)
    elif action == "codec":
        c = ask("Кодек: mp3 или aac", settings.codec).lower()
        if c in ("mp3", "aac", "m4a", "opus"):
            settings.codec = "aac" if c == "m4a" else c
        else:
            log("[warn] Поддерживаются только mp3, aac, m4a и opus")
    elif action == "template":
        settings.template = ask(
            "Шаблон ({artist} {title} {album} {track} {id})",
            settings.template,
        )
    elif action == "debug":
        settings.debug = not settings.debug
        log(f"[..] Диагностика: {'включена' if settings.debug else 'выключена'}")
    elif action == "network":
        console.print("[..] Проверка DNS и доступа к сервисам…")
        for result in diagnose(proxy=settings.proxy):
            level = "[ok]" if result.ok else "[err]"
            log(f"{level} {result.name}: {result.detail}")
        pause()
        return
    elif action == "versions":
        for name, value in versions().items():
            console.print(f"[accent]{name}:[/] {value}")
        pause()
        return
    elif action == "journal":
        entries = DownloadJournal(settings.journal_path()).list_entries(20)
        if not entries:
            console.print("[muted]Журнал пока пуст[/]")
        else:
            table = Table(show_header=True, expand=True, box=box.SIMPLE)
            table.add_column("Источник", style="accent")
            table.add_column("Название", overflow="ellipsis")
            table.add_column("Статус")
            table.add_column("Попытки", justify="right")
            for entry in entries:
                style = "ok" if entry.status == "completed" else "warn"
                table.add_row(
                    entry.source,
                    entry.label,
                    f"[{style}]{entry.status}[/]",
                    str(entry.attempts),
                )
            console.print(table)
        pause()
        return
    try:
        settings.output = settings.resolved_output()
        settings.save()
        log("[ok] Настройки сохранены")
    except ValueError as e:
        log(f"[err] Настройки не сохранены: {e}")
    except OSError as e:
        log(f"[err] Не удалось сохранить настройки: {e}")
    pause()


def run_app(settings: Optional[Settings] = None) -> int:
    settings = settings or Settings()
    try:
        settings.resolve()
    except ValueError as e:
        console.print(f"[err]Некорректные настройки: {e}[/]")
        return 1

    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    while True:
        clear_screen()
        show_banner()
        status_bar(settings)

        source = menu(
            "Откуда скачать?",
            [
                ("yandex", "Яндекс Музыка"),
                ("spotify", "Spotify"),
                ("soundcloud", "SoundCloud"),
                ("settings", "Настройки"),
            ],
            back_label="Выход",
        )

        if source is None:
            console.print()
            console.print(Align.center(Text("До встречи ✨", style="accent")))
            console.print()
            return 0
        if source == "yandex":
            yandex_menu(settings)
        elif source == "spotify":
            spotify_menu(settings)
        elif source == "soundcloud":
            soundcloud_menu(settings)
        elif source == "settings":
            settings_menu(settings)
