"""App-wide settings."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from muzikalniy_vorishka.paths import default_downloads

YM_TOKEN_ENV = "YANDEX_MUSIC_TOKEN"
YM_PROXY_ENV = "YANDEX_MUSIC_PROXY"
# also accept app-specific env names
APP_TOKEN_ENV = "MUZIKALNIY_VORISHKA_TOKEN"
APP_PROXY_ENV = "MUZIKALNIY_VORISHKA_PROXY"
YM_TOKEN_FILE = Path.home() / ".muzikalniy_vorishka_token"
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

    def resolve(self) -> None:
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
                    if path.is_file():
                        text = path.read_text(encoding="utf-8").strip()
                        if text:
                            self.ym_token = text
                            break
        self.output = self.resolved_output()

    def resolved_output(self) -> Path:
        """Absolute download directory (stable regardless of CWD)."""
        from muzikalniy_vorishka.paths import project_root

        p = Path(self.output).expanduser()
        if not p.is_absolute():
            p = project_root() / p
        return p.resolve()
