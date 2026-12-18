#!/usr/bin/env python3
"""
Install requirements.txt with process-level proxy variables temporarily disabled.

Fixes: OSError: Missing dependencies for SOCKS support
when Windows has a SOCKS proxy (VPN) but PySocks is not installed yet.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQ = ROOT / "requirements.txt"

PROXY_ENV_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "SOCKS_PROXY",
    "socks_proxy",
    "FTP_PROXY",
    "ftp_proxy",
)


def _clear_proxy_env() -> dict[str, str]:
    saved: dict[str, str] = {}
    for key in PROXY_ENV_KEYS:
        if key in os.environ:
            saved[key] = os.environ.pop(key)
    # force direct connection for this process + children
    os.environ["NO_PROXY"] = "*"
    os.environ["no_proxy"] = "*"
    os.environ["PIP_NO_PROXY"] = "*"
    return saved


def _restore_proxy_env(saved: dict[str, str]) -> None:
    for key in ("NO_PROXY", "no_proxy", "PIP_NO_PROXY"):
        os.environ.pop(key, None)
    os.environ.update(saved)


def _win_proxy_disable() -> int | None:
    """Return previous ProxyEnable value, or None if unchanged/unavailable."""
    if sys.platform != "win32":
        return None
    try:
        import winreg

        path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | winreg.KEY_WRITE
        ) as key:
            try:
                old, _ = winreg.QueryValueEx(key, "ProxyEnable")
            except FileNotFoundError:
                old = 0
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, 0)
            return int(old)
    except OSError as e:
        print(f"[warn] cannot toggle Windows proxy: {e}")
        return None


def _win_proxy_restore(old: int | None) -> None:
    if old is None or sys.platform != "win32":
        return
    try:
        import winreg

        path = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.SetValueEx(key, "ProxyEnable", 0, winreg.REG_DWORD, int(old))
    except OSError as e:
        print(f"[warn] cannot restore Windows proxy: {e}")
        print("  Check: Settings → Network → Proxy")


def pip_install(
    *args: str,
    python: str | None = None,
) -> int:
    """Run pip with proxy bypass. Returns exit code."""
    if not REQ.is_file() and "-r" in args:
        print(f"[error] missing {REQ}")
        return 1

    py = python or sys.executable
    env_saved = _clear_proxy_env()
    # Do not modify the user's system proxy. Clearing proxy variables for this
    # process is enough to bootstrap PySocks safely in most VPN setups.
    win_old = None

    cmd = [py, "-m", "pip", *args]
    print("→", " ".join(cmd))
    try:
        # Step 1: PySocks first so later SOCKS works if needed
        # (still with proxy off so bootstrap works)
        pre = subprocess.call(
            [py, "-m", "pip", "install", "--upgrade", "pip", "setuptools", "wheel", "PySocks"],
            env=os.environ.copy(),
        )
        if pre != 0:
            print("[warn] bootstrap pip/PySocks had issues, trying requirements anyway…")

        code = subprocess.call(cmd, env=os.environ.copy())
        return code
    finally:
        _win_proxy_restore(win_old)
        _restore_proxy_env(env_saved)
        if win_old:
            print("[i] Windows proxy settings restored")


def main(argv: list[str] | None = None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    python = None
    if argv and argv[0] == "--python":
        python = argv[1]
        argv = argv[2:]

    if not argv:
        argv = ["install", "-r", str(REQ)]

    code = pip_install(*argv, python=python)
    if code != 0:
        print()
        print("[ERROR] pip install failed.")
        print("  1) Turn off VPN/SOCKS for a minute and retry")
        print("  2) Or: Settings → Network & Internet → Proxy → off")
        print(f"  3) Manual:  {python or sys.executable} -m pip install -r requirements.txt")
        return code
    print("[ok] packages installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
