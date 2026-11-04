# Development

## Project layout

- `muzikalniy_vorishka/ui.py`: terminal interface.
- `muzikalniy_vorishka/gui/`: Qt window, settings, theme and download worker.
- `muzikalniy_vorishka/sources/`: service adapters.
- `scripts/`: installation helpers and the desktop entry point.
- `packaging/`: build scripts and portable launchers.
- `requirements/`: development and build dependencies.
- `tests/`: unit, smoke, stress and optional integration tests.

## Tests

```powershell
python -m pip install -r requirements/dev.txt
python -m pytest -q -m "not live and not integration"
```

Use `python -m pytest -q -m stress` for stress tests. External-service tests require `MUSIC_INTEGRATION=1`, network access and, for Yandex Music, a valid account token.

On Ubuntu, Qt requires system libraries that can be installed with `sudo apt-get install libegl1 libopengl0 libxkbcommon0`.

## Windows builds

```powershell
.\packaging\build_windows.ps1 -SkipInstaller
```

The portable archive is written to `dist/`. Install Inno Setup and run the script without `-SkipInstaller` to build the installer. Pass `-IncludeFfmpeg` to include the executable found on `PATH`.

Before creating a release tag, add `.github/release-notes/vX.Y.Z.md` with Russian release notes using the template in that directory. The release workflow uses that file and publishes a consistently named release.

## Data and settings

On Windows, settings and the download journal are stored in `%APPDATA%\muzikalniy_vorishka`. Source checkouts use `downloads/` by default; portable launchers use `data/downloads/`; installed builds use `%LOCALAPPDATA%\muzikalniy_vorishka\downloads`.

Yandex Music tokens can be supplied through `MUZIKALNIY_VORISHKA_TOKEN` or `YANDEX_MUSIC_TOKEN`, or stored in `~/.muzikalniy_vorishka_token` or `~/.ym_token`. The terminal menu offers OAuth login.

An explicit proxy can be set through `MUZIKALNIY_VORISHKA_PROXY` or `YANDEX_MUSIC_PROXY`. Network diagnostics and tool versions are available in the terminal settings menu.

CSV imports use UTF-8, support comma, semicolon and tab separators, and require artist and track columns. Existing-file checks for external downloaders cannot always confirm that the requested track is present; inspect the output when that matters.
