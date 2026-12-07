param(
  [string]$PluginDir = "$env:USERPROFILE\.gemini\config\plugins\agy-claude-studio",
  [switch]$NoInject
)

$ErrorActionPreference = "Stop"
$backupDir = "$env:USERPROFILE\.gemini\antigravity\plugin_data\agy-claude-studio\hanni-mascot\backup"
$backupAssets = Join-Path $backupDir "crab-assets.js"
$backupCss = Join-Path $backupDir "mascot-and-conversation.css"
$cssTarget = Join-Path $PluginDir "src\styles\mascot-and-conversation.css"

if (Test-Path $backupAssets) {
  Copy-Item $backupAssets (Join-Path $PluginDir "src\crab-assets.js") -Force
} else {
  Write-Warning "Backup crab-assets.js not found at $backupAssets."
}

if (Test-Path $backupCss) {
  Copy-Item $backupCss $cssTarget -Force
} elseif (Test-Path $cssTarget) {
  $css = Get-Content $cssTarget -Raw -Encoding UTF8
  $css = $css -replace 'image-rendering:\s*auto;', 'image-rendering: pixelated;'
  $css = $css -replace '(\.ag-cs-crab-hit\s*\{\s*position:\s*absolute;\s*left:\s*)26px;\s*top:\s*6px;\s*width:\s*72px;\s*height:\s*66px;', '${1}48px; top: 40px; width: 48px; height: 32px;'
  $css = $css -replace '\r?\n\s*transform:\s*scale\([0-9.]+\);\r?\n\s*transform-origin:\s*bottom right;', ''
  Set-Content -Path $cssTarget -Value $css -Encoding UTF8 -NoNewline
}

if (-not $NoInject -and (Test-Path (Join-Path $PluginDir "src\inject.js"))) {
  Push-Location $PluginDir
  try {
    node src/inject.js
  } finally {
    Pop-Location
  }
}

Write-Host "[Hanni Agent Pet] Restored original Clawd mascot."
