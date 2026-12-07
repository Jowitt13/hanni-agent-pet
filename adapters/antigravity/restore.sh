#!/usr/bin/env bash
set -euo pipefail

PLUGIN_DIR="${HOME}/.gemini/config/plugins/agy-claude-studio"
NO_INJECT="0"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --plugin-dir) PLUGIN_DIR="$2"; shift 2 ;;
    --no-inject) NO_INJECT="1"; shift ;;
    *) echo "Unknown arg: $1" >&2; exit 1 ;;
  esac
done

BACKUP_DIR="${HOME}/.gemini/antigravity/plugin_data/agy-claude-studio/hanni-mascot/backup"
CSS_TARGET="${PLUGIN_DIR}/src/styles/mascot-and-conversation.css"

if [[ -f "${BACKUP_DIR}/crab-assets.js" ]]; then
  cp "${BACKUP_DIR}/crab-assets.js" "${PLUGIN_DIR}/src/crab-assets.js"
fi
if [[ -f "${BACKUP_DIR}/mascot-and-conversation.css" ]]; then
  cp "${BACKUP_DIR}/mascot-and-conversation.css" "${CSS_TARGET}"
elif [[ -f "${CSS_TARGET}" ]]; then
  node -e '
    const fs = require("fs");
    const cssPath = process.argv[1];
    let css = fs.readFileSync(cssPath, "utf8");
    css = css.replace(/image-rendering:\s*auto;/g, "image-rendering: pixelated;");
    css = css.replace(
      /(\.ag-cs-crab-hit\s*\{\s*position:\s*absolute;\s*left:\s*)26px;\s*top:\s*6px;\s*width:\s*72px;\s*height:\s*66px;/,
      "$148px; top: 40px; width: 48px; height: 32px;"
    );
    css = css.replace(/\r?\n\s*transform:\s*scale\([0-9.]+\);\r?\n\s*transform-origin:\s*bottom right;/g, "");
    fs.writeFileSync(cssPath, css, "utf8");
  ' "${CSS_TARGET}"
fi

if [[ "${NO_INJECT}" == "0" ]] && [[ -f "${PLUGIN_DIR}/src/inject.js" ]]; then
  (cd "${PLUGIN_DIR}" && node src/inject.js)
fi

echo "[Hanni Agent Pet] Restored original Clawd mascot."
