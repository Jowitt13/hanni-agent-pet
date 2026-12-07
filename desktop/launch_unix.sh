#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[Hanni Agent Pet] Python 3.10+ is required." >&2
  exit 1
fi

if ! python3 -c "import PIL" >/dev/null 2>&1; then
  echo "[Hanni Agent Pet] Installing Pillow..."
  python3 -m pip install --user Pillow
fi

exec python3 "${SCRIPT_DIR}/hanni_pet.py" "$@"
