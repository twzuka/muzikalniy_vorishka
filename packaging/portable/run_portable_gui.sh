#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export MUZIKALNIY_VORISHKA_DATA_DIR="${MUZIKALNIY_VORISHKA_DATA_DIR:-$PWD/data}"
exec "$PWD/muzikalniy_vorishka-gui/muzikalniy_vorishka-gui" "$@"
