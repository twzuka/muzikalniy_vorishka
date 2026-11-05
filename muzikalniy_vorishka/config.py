"""App-wide settings."""

from __future__ import annotations

import os
import json
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from muzikalniy_vorishka.paths import default_downloads

YM_TOKEN_ENV = "YANDEX_MUSIC_TOKEN"
YM_PROXY_ENV = "YANDEX_MUSIC_PROXY"
# also accept app-specific env names
APP_TOKEN_ENV = "MUZIKALNIY_VORISHKA_TOKEN"
APP_PROXY_ENV = "MUZIKALNIY_VORISHKA_PROXY"
YM_TOKEN_FILE = Path.home() / ".muzikalniy_vorishka_token"
APP_CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home() / ".config")) / "muzikalniy_vorishka"
APP_CONFIG_FILE = APP_CONFIG_DIR / "config.json"
CONFIG_VERSION = 2
# legacy location from older ymdown
LEGACY_TOKEN_FILE = Path.home() / ".ym_token"


@dataclass
class Settings:
    output: Path = field(default_factory=default_downloads)
    bitrate: int = 320
    codec: str = "mp3"
    template: str = "{artist} - {title}"
    proxy: str | None = None
    ym_token: str | None = None
    ym_token_file: Path = field(default_factory=lambda: YM_TOKEN_FILE)
    skip_existing: bool = True
    debug: bool = False
    theme: str = "violet"
    accent_color: str = "#c084fc"
    opacity: float = 0.94

    def resolve(self) -> None:
        self._load_persisted()
        if not self.proxy:
            self.proxy = (
                os.environ.get(APP_PROXY_ENV)
                or os.environ.get(YM_PROXY_ENV)
                or None
            )
        if not self.ym_token:
            env = os.environ.get(APP_TOKEN_ENV) or os.environ.get(YM_TOKEN_ENV)
            if env:
                self.ym_token = env.strip()
            else:
                for path in (self.ym_token_file, LEGACY_TOKEN_FILE):
                    try:
                        if path.is_file():
                            text = path.read_text(encoding="utf-8").strip()
                            if text:
                                self.ym_token = text
                                break
                    except OSError:
                        continue
        self.debug = self.debug or os.environ.get("MUZIKALNIY_VORISHKA_DEBUG") == "1"
        self.output = self.resolved_output()
        self.validate()
        try:
            self.output.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ValueError(f"Нет доступа к папке загрузок: {self.output}") from exc

    def validate(self) -> None:
        if self.bitrate < 32 or self.bitrate > 320:
            raise ValueError("Битрейт должен быть в диапазоне 32–320 kbps")
        if self.codec not in {"mp3", "m4a", "aac", "opus"}:
            raise ValueError("Поддерживаемый формат: mp3, m4a, aac или opus")
        if self.proxy:
            parsed = urlparse(self.proxy)
            if parsed.scheme not in {"http", "https", "socks4", "socks5"} or not parsed.netloc:
                raise ValueError("Прокси должен иметь формат http:// или socks5://...")
        if not self.template.strip():
            raise ValueError("Шаблон имени файла не может быть пустым")
        if not isinstance(self.theme, str) or not self.theme.strip():
            raise ValueError("Тема интерфейса не может быть пустой")
        if (
            not isinstance(self.accent_color, str)
            or len(self.accent_color) != 7
            or not self.accent_color.startswith("#")
        ):
            raise ValueError("Акцентный цвет должен быть в формате #RRGGBB")
        try:
            int(self.accent_color[1:], 16)
        except ValueError as exc:
            raise ValueError("Акцентный цвет должен быть в формате #RRGGBB") from exc
        if not 0.75 <= float(self.opacity) <= 1:
            raise ValueError("Прозрачность должна быть в диапазоне 75–100%")

    def save(self) -> None:
        self.validate()
        APP_CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = {
            "config_version": CONFIG_VERSION,
            "output": str(self.output),
            "bitrate": self.bitrate,
            "codec": self.codec,
            "template": self.template,
            "proxy": self.proxy,
            "skip_existing": self.skip_existing,
            "debug": self.debug,
            "theme": self.theme,
            "accent_color": self.accent_color,
            "opacity": self.opacity,
        }
        tmp = APP_CONFIG_FILE.with_name(
            f".{APP_CONFIG_FILE.name}.{os.getpid()}.tmp"
        )
        try:
            with tmp.open("w", encoding="utf-8", newline="\n") as handle:
                handle.write(
                    json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                )
                handle.flush()
                os.fsync(handle.fileno())
            tmp.replace(APP_CONFIG_FILE)
        finally:
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass

    def _load_persisted(self) -> None:
        if not APP_CONFIG_FILE.is_file():
            return
        try:
            data = json.loads(APP_CONFIG_FILE.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return
            if isinstance(data.get("output"), str):
                saved_output = Path(data["output"]).expanduser()
                version = data.get("config_version")
                from muzikalniy_vorishka.paths import legacy_default_downloads
                if (os.name == "nt" and (not isinstance(version, int) or version < 2)
                        and saved_output.resolve() == legacy_default_downloads().resolve()):
                    self.output = default_downloads()
                else:
                    self.output = saved_output
            if isinstance(data.get("bitrate"), int):
                self.bitrate = data["bitrate"]
            if isinstance(data.get("codec"), str):
                self.codec = data["codec"].lower()
            if isinstance(data.get("template"), str):
                self.template = data["template"]
            if data.get("proxy") is None or isinstance(data.get("proxy"), str):
                self.proxy = data.get("proxy")
            if isinstance(data.get("skip_existing"), bool):
                self.skip_existing = data["skip_existing"]
            if isinstance(data.get("debug"), bool):
                self.debug = data["debug"]
            if isinstance(data.get("theme"), str):
                self.theme = data["theme"]
            if isinstance(data.get("accent_color"), str):
                self.accent_color = data["accent_color"]
            if isinstance(data.get("opacity"), (int, float)):
                self.opacity = float(data["opacity"])
        except (OSError, ValueError, TypeError):
            # A corrupt config must not prevent the app from starting.
            return

    def resolved_output(self) -> Path:
        """Absolute download directory (stable regardless of CWD)."""
        from muzikalniy_vorishka.paths import project_root

        p = Path(self.output).expanduser()
        if not p.is_absolute():
            p = project_root() / p
        return p.resolve()

    def journal_path(self) -> Path:
        """Return the persistent journal location without creating it."""
        return APP_CONFIG_DIR / "downloads.sqlite3"
