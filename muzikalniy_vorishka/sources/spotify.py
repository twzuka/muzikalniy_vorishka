"""Spotify download backend via spotdl (metadata from Spotify, audio from YouTube)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import re
from queue import Empty, Queue
from threading import Thread
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

from muzikalniy_vorishka.common import (
    check_ffmpeg,
    ensure_dir,
    sanitize_filename,
    which_ffmpeg,
)
from muzikalniy_vorishka.config import Settings
from muzikalniy_vorishka.audio_report import changed, describe, snapshot

LogFn = Callable[[str], None]

_ffmpeg_ready: Optional[bool] = None
_PROCESS_TIMEOUT_SECONDS = 30 * 60


def _log_default(msg: str) -> None:
    print(msg)


def spotdl_available() -> bool:
    try:
        import spotdl  # noqa: F401

        return True
    except ImportError:
        return shutil.which("spotdl") is not None


def _spotdl_cmd() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--spotdl"]
    if shutil.which("spotdl"):
        return ["spotdl"]
    return [sys.executable, "-m", "spotdl"]


def _node_fallback_available() -> bool:
    """Use an existing Node.js when spotDL cannot find its preferred Deno."""
    try:
        from spotdl.utils.deno import is_deno_installed
        if is_deno_installed():
            return False
    except ImportError:
        if shutil.which("deno"):
            return False
    node = shutil.which("node")
    if not node:
        return False
    try:
        proc = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            check=False,
        )
        match = re.match(r"v(\d+)\.", proc.stdout.strip())
        return proc.returncode == 0 and bool(match) and int(match.group(1)) >= 22
    except (OSError, subprocess.SubprocessError):
        return False


def ensure_ffmpeg(log: LogFn = _log_default) -> bool:
    """Ensure ffmpeg is available (PATH, WinGet, or spotdl local copy)."""
    global _ffmpeg_ready
    if _ffmpeg_ready is True:
        return True
    if check_ffmpeg():
        _ffmpeg_ready = True
        return True

    try:
        from spotdl.utils.ffmpeg import (
            download_ffmpeg,
            get_local_ffmpeg,
            is_ffmpeg_installed,
        )
    except ImportError:
        log(
            "[err] ffmpeg не найден. Установите: winget install Gyan.FFmpeg\n"
            "      или: python -m spotdl --download-ffmpeg"
        )
        _ffmpeg_ready = False
        return False

    if is_ffmpeg_installed() or get_local_ffmpeg():
        _ffmpeg_ready = True
        return True

    log("[..] Скачиваю ffmpeg через spotdl (один раз)…")
    try:
        path = download_ffmpeg()
        if path or is_ffmpeg_installed() or get_local_ffmpeg() or check_ffmpeg():
            log(f"[ok] ffmpeg: {path or get_local_ffmpeg() or which_ffmpeg()}")
            _ffmpeg_ready = True
            return True
    except Exception as e:
        log(f"[err] не удалось скачать ffmpeg: {e}")

    log(
        "[err] ffmpeg обязателен для Spotify.\n"
        "      winget install Gyan.FFmpeg\n"
        "      или: python -m spotdl --download-ffmpeg"
    )
    _ffmpeg_ready = False
    return False


def _local_ffmpeg_path() -> Optional[str]:
    return which_ffmpeg()


def _run_gui_process(cmd, out, env, log, stage):
    """Read spotDL output while it runs, without creating a console window."""
    proc = subprocess.Popen(
        cmd, cwd=str(out), env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    lines = Queue()
    def read_output():
        try:
            for line in proc.stdout:
                lines.put(line)
        finally:
            lines.put(None)
    Thread(target=read_output, daemon=True).start()
    output = []
    last_activity = None
    deadline = time.monotonic() + _PROCESS_TIMEOUT_SECONDS
    while True:
        if time.monotonic() >= deadline:
            proc.kill()
            proc.wait()
            raise subprocess.TimeoutExpired(cmd, _PROCESS_TIMEOUT_SECONDS)
        try:
            line = lines.get(timeout=0.2)
        except Empty:
            continue
        if line is None:
            break
        line = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip()
        if line:
            output.append(line)
            lower = line.casefold()
            if "error" in lower or "failed" in lower:
                log(f"[err] {line}")
            elif "some youtube downloads require deno" in lower and "--yt-dlp-args=--js-runtimes node" in cmd:
                log("[..] Deno не найден; для обработки YouTube используется Node.js")
            elif "processing query" in lower or "searching" in lower:
                if last_activity != "search":
                    stage("Ищем трек и источник аудио…")
                last_activity = "search"
                log("Поиск: " + line.split(":", 1)[-1].strip() if lower.startswith("processing query:") else line)
            elif "downloading" in lower:
                if last_activity != "download":
                    stage("Скачиваем аудио…")
                    log("Скачиваем аудио…")
                last_activity = "download"
            elif "converting" in lower or "embedding" in lower:
                if last_activity != "process":
                    stage("Обрабатываем файл…")
                    log("Обрабатываем файл…")
                last_activity = "process"
            elif lower.startswith("skipping "):
                log("Источник сообщает, что файл уже существует; проверяем…")
            elif lower.startswith("downloaded "):
                log("Источник завершил обработку аудио; проверяем файл…")
            else:
                log(line)
    try:
        return proc.wait(timeout=max(0.01, deadline - time.monotonic())), "\n".join(output)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
        raise


def collection_kind(query: str) -> str | None:
    """Recognize Spotify album and playlist links without treating tracks as lists."""
    value = query.strip()
    uri = re.match(r"^spotify:(album|playlist):[^:]+$", value, re.IGNORECASE)
    if uri:
        return uri.group(1).lower()
    parsed = urlparse(value)
    if parsed.hostname and parsed.hostname.lower() == "open.spotify.com":
        match = re.match(r"^/(?:intl-[^/]+/)?(album|playlist)/[^/]+/?$", parsed.path, re.IGNORECASE)
        if match:
            return match.group(1).lower()
    return None


def _confirmed_skips(output: str, files: dict[Path, tuple[int, int]]) -> list[Path]:
    matched = []
    for name in re.findall(r"Skipping\s+(.+?)\s+\(file already exists\)", output, re.IGNORECASE):
        expected = sanitize_filename(name.strip()).casefold()
        matched.extend(path for path in files if path.stem.casefold() == expected)
    return list(dict.fromkeys(matched))


def download(
    query: str,
    settings: Settings,
    log: LogFn = _log_default,
    subfolder: Optional[str] = None,
    *,
    gui: bool = False,
    on_result=None,
    on_stage=None,
) -> int:
    """
    Download by Spotify URL or search query.
    Returns process exit code (0 = success).
    """
    if not spotdl_available():
        log("[err] spotdl не установлен:  pip install spotdl")
        return 1

    if not ensure_ffmpeg(log):
        return 1

    out = ensure_dir(settings.resolved_output())
    if subfolder:
        out = ensure_dir(out / sanitize_filename(subfolder))

    fmt = "mp3" if settings.codec in ("mp3", "aac") else settings.codec
    if settings.codec == "aac":
        fmt = "m4a"
    bitrate = f"{settings.bitrate}k"

    kind = collection_kind(query) if not subfolder else None
    # spotDL runs with cwd=out. Keeping the template relative prevents its
    # filename sanitizer from altering parent directories such as '.music'.
    output_dir = Path("Альбом - {list-name}" if kind == "album" else "Плейлист - {list-name}") if kind else Path()
    output_template = str(
        output_dir
        / (
            settings.template.replace("{artist}", "{artists}")
            .replace("{title}", "{title}")
            .replace("{album}", "{album}")
            .replace("{track}", "{track-number}")
            .replace("{id}", "{track-id}")
        )
    )

    cmd = [
        *_spotdl_cmd(),
        "download",
        query,
        "--output",
        output_template,
        "--format",
        fmt,
        "--bitrate",
        bitrate,
        "--overwrite",
        "skip" if settings.skip_existing else "force",
    ]

    ff = _local_ffmpeg_path()
    if ff:
        cmd.extend(["--ffmpeg", ff])

    if _node_fallback_available():
        cmd.append("--yt-dlp-args=--js-runtimes node")

    log(f"[..] spotdl: {query}")
    log(f"[..] папка: {out.resolve()}")
    if kind:
        log("[..] Альбом или плейлист будет сохранён в отдельной папке по названию")

    env = os.environ.copy()
    if settings.proxy:
        env["HTTP_PROXY"] = settings.proxy
        env["HTTPS_PROXY"] = settings.proxy
        env["ALL_PROXY"] = settings.proxy

    stage = on_stage or (lambda _message: None)
    def result(status, files=()):
        if on_result:
            on_result({"status": status, "files": [str(path) for path in files]})

    if gui:
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONUNBUFFERED"] = "1"

    files_before = snapshot(out)
    for attempt in range(1, 4):
        try:
            stage("Ищем трек и источник аудио…")
            if gui:
                returncode, output = _run_gui_process(cmd, out, env, log, stage)
            else:
                proc = subprocess.run(cmd, cwd=str(out), env=env, check=False, timeout=_PROCESS_TIMEOUT_SECONDS)
                returncode, output = proc.returncode, ""
            if returncode == 0:
                files_after = snapshot(out)
                new_files = changed(files_before, files_after)
                candidates = files_after
                if kind:
                    # A skip belongs to this collection only when its folder can
                    # be identified from spotDL's reported collection name.
                    found = re.search(r"^Found \d+ songs? in (.+) \((?:Album|Playlist)\)\s*$", output, re.IGNORECASE | re.MULTILINE)
                    candidates = {}
                    if found:
                        from spotdl.utils.formatter import create_path_object, sanitize_string
                        prefix = "Альбом - " if kind == "album" else "Плейлист - "
                        folder = out / create_path_object(prefix + sanitize_string(found.group(1)))
                        candidates = {path: stat for path, stat in files_after.items() if path.parent == folder}
                skipped = _confirmed_skips(output, candidates) if settings.skip_existing else []
                if new_files:
                    errors_reported = any(re.search(r"\b(?:error|failed)\b", line, re.IGNORECASE) for line in output.splitlines())
                    result("partial" if errors_reported else "downloaded", list(dict.fromkeys([*new_files, *skipped])))
                    folders = {path.parent for path in [*new_files, *skipped]}
                    destination = next(iter(folders)) if len(folders) == 1 else out
                    log(f"[warn] Файлы сохранены, но источник сообщил об ошибке → {destination.resolve()}" if errors_reported else f"[ok] Готово → {destination.resolve()}")
                    for path in new_files:
                        log(f"[ok] Получено: {describe(path)}")
                    for path in skipped:
                        log(f"[skip] Уже существует: {describe(path)}")
                    return 0
                if skipped:
                    result("skipped", skipped)
                    log("[skip] Найден уже скачанный файл")
                    for path in skipped:
                        log(f"[skip] {describe(path)}")
                    return 0
                result("unverified")
                log("[err] spotdl завершился без созданного аудиофайла; результат не подтверждён")
                return 1
            if attempt < 3:
                log(f"[warn] spotdl завершился с кодом {returncode}; повтор {attempt}/2")
                time.sleep(2**attempt)
            else:
                log(f"[err] spotdl завершился с кодом {returncode}")
        except FileNotFoundError:
            log("[err] spotdl не найден. Установите:  pip install spotdl")
            return 1
        except subprocess.TimeoutExpired:
            log(
                "[err] spotdl превысил лимит времени "
                f"({_PROCESS_TIMEOUT_SECONDS // 60} мин)"
            )
            return 1
        except (OSError, subprocess.SubprocessError) as e:
            if attempt == 3:
                log(f"[err] {e}")
                return 1
            time.sleep(2**attempt)
    return 1


def is_spotify_url(text: str) -> bool:
    t = text.lower()
    return "open.spotify.com" in t or t.startswith("spotify:")
