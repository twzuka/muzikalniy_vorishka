#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python main.py
fi

echo "[!] Нет .venv — системный python3. Рекомендуется: ./install.sh"
exec python3 main.py
