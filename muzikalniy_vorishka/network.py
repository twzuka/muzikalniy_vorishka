"""Network diagnostics for VPN, DNS, proxy, and service reachability."""

from __future__ import annotations

import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import requests


@dataclass(frozen=True)
class NetworkCheck:
    name: str
    ok: bool
    detail: str


DEFAULT_TARGETS = {
    "Yandex API": "https://api.music.yandex.net",
    "Spotify": "https://open.spotify.com",
    "SoundCloud": "https://soundcloud.com",
    "YouTube": "https://www.youtube.com",
}


def diagnose(
    targets: dict[str, str] | None = None,
    *,
    proxy: str | None = None,
    timeout: float = 8.0,
) -> list[NetworkCheck]:
    results: list[NetworkCheck] = []
    proxies = {"http": proxy, "https": proxy} if proxy else None
    for name, url in (targets or DEFAULT_TARGETS).items():
        host = urlparse(url).hostname or url
        try:
            addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            results.append(
                NetworkCheck(name + " DNS", True, f"{len(addresses)} адрес(ов)")
            )
        except OSError as exc:
            results.append(NetworkCheck(name + " DNS", False, str(exc)))
            continue
        try:
            response = requests.get(
                url,
                timeout=timeout,
                proxies=proxies,
                allow_redirects=True,
            )
            results.append(
                NetworkCheck(
                    name + " HTTP",
                    response.status_code < 500,
                    f"HTTP {response.status_code}",
                )
            )
        except requests.RequestException as exc:
            results.append(NetworkCheck(name + " HTTP", False, str(exc)))
    return results
