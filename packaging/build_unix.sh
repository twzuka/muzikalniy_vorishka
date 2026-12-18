#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PLATFORM="${1:?platform name is required}"
ARCH="${2:?architecture name is required}"
TAG="${3:?release tag is required}"

python3 -m pip install -r requirements/build.txt
python3 -m pip install -r requirements.txt
rm -rf build dist

COMMON=(
  --noconfirm --clean --onedir --paths "$ROOT"
  --collect-all yandex_music
  --collect-all spotdl
  --collect-all yt_dlp
  --collect-all yt_dlp_ejs
  --collect-data pykakasi
)

python3 -m PyInstaller "${COMMON[@]}" --name muzikalniy_vorishka main.py
python3 -m PyInstaller "${COMMON[@]}" --windowed \
  --add-data "assets/logo/cat-256.png:assets/logo" \
  --name muzikalniy_vorishka-gui scripts/gui_entry.py

cp README.md LICENSE* dist/ 2>/dev/null || true
cp packaging/portable/run_portable.sh packaging/portable/run_portable_gui.sh dist/
chmod +x dist/run_portable.sh dist/run_portable_gui.sh

ARCHIVE="dist/muzikalniy_vorishka-${TAG}-${PLATFORM}-${ARCH}.tar.gz"
tar -czf "$ARCHIVE" \
  -C dist \
  muzikalniy_vorishka \
  muzikalniy_vorishka-gui \
  run_portable.sh \
  run_portable_gui.sh \
  README.md

echo "$ARCHIVE"
