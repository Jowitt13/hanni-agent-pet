#!/usr/bin/env bash
set -euo pipefail

SCALE="1.6"
PLUGIN_DIR="${HOME}/.gemini/config/plugins/agy-claude-studio"
NO_INJECT="0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scale) SCALE="$2"; shift 2 ;;
    --plugin-dir) PLUGIN_DIR="$2"; shift 2 ;;
    --no-inject) NO_INJECT="1"; shift ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HANNI_ASSETS="${SCRIPT_DIR}/crab-assets-hanni.js"
STORE_DIR="${HOME}/.gemini/antigravity/plugin_data/agy-claude-studio/hanni-mascot"
BACKUP_DIR="${STORE_DIR}/backup"

if [[ ! -f "${HANNI_ASSETS}" ]]; then
  echo "Missing ${HANNI_ASSETS}. Run 'python3 tools/build_sprites.py' first." >&2
  exit 1
fi
if [[ ! -d "${PLUGIN_DIR}" ]]; then
  echo "agy-claude-studio not found at ${PLUGIN_DIR}." >&2
  echo "Install https://github.com/eosglyph/agy-claude-studio first." >&2
  exit 1
fi

mkdir -p "${BACKUP_DIR}"
ASSETS_TARGET="${PLUGIN_DIR}/src/crab-assets.js"
CSS_TARGET="${PLUGIN_DIR}/src/styles/mascot-and-conversation.css"

if [[ -f "${ASSETS_TARGET}" ]] && ! head -n 6 "${ASSETS_TARGET}" | grep -q "Custom Chibi Hanni"; then
  cp "${ASSETS_TARGET}" "${BACKUP_DIR}/crab-assets.js"
fi
if [[ -f "${CSS_TARGET}" ]] && [[ ! -f "${BACKUP_DIR}/mascot-and-conversation.css" ]]; then
  cp "${CSS_TARGET}" "${BACKUP_DIR}/mascot-and-conversation.css"
fi

cp "${HANNI_ASSETS}" "${STORE_DIR}/crab-assets-hanni.js"
cp "${HANNI_ASSETS}" "${ASSETS_TARGET}"

if [[ -f "${CSS_TARGET}" ]]; then
  node -e '
    const fs = require("fs");
    const [cssPath, scale] = process.argv.slice(1);
    let css = fs.readFileSync(cssPath, "utf8");
    css = css.replace(/image-rendering:\s*pixelated;/g, "image-rendering: auto;");
    css = css.replace(
      /(\.ag-cs-crab-hit\s*\{\s*position:\s*absolute;\s*left:\s*)48px;\s*top:\s*40px;\s*width:\s*48px;\s*height:\s*32px;/,
      "$126px; top: 6px; width: 72px; height: 66px;"
    );
    css = css.replace(/\r?\n\s*transform:\s*scale\([0-9.]+\);\r?\n\s*transform-origin:\s*bottom right;/g, "");
    css = css.replace(
      /(\.ag-cs-crab\s*\{[^}]*?width:\s*104px;\s*height:\s*72px;)/,
      `$1\n  transform: scale(${scale});\n  transform-origin: bottom right;`
    );
    fs.writeFileSync(cssPath, css, "utf8");
  ' "${CSS_TARGET}" "${SCALE}"
fi

if [[ "${NO_INJECT}" == "0" ]]; then
  (cd "${PLUGIN_DIR}" && node src/inject.js)
fi

echo "[Hanni Agent Pet] Applied to agy-claude-studio (scale=${SCALE}x)."
