#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

echo
echo " === muzikalniy_vorishka — установка ==="
echo

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 не найден"
  exit 1
fi

python3 -c 'import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)' || {
  echo "[ERROR] Нужен Python 3.10+"
  python3 --version
  exit 1
}

if [[ ! -d .venv ]]; then
  echo "[1/3] Создание .venv ..."
  python3 -m venv .venv
else
  echo "[1/3] .venv уже есть"
fi

echo "[2/3] Обновление pip ..."
.venv/bin/python -m pip install --upgrade pip

echo "[3/3] Установка requirements.txt ..."
.venv/bin/python -m pip install -r requirements.txt

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo
  echo "[WARN] ffmpeg не найден — нужен для Spotify/SoundCloud"
  echo "       macOS: brew install ffmpeg"
  echo "       Ubuntu: sudo apt install ffmpeg"
else
  echo "[ok] ffmpeg найден"
fi

echo
echo "Готово. Запуск:  ./run.sh"
echo
