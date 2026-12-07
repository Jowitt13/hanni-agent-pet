param(
  [double]$Scale = 1.6,
  [string]$PluginDir = "$env:USERPROFILE\.gemini\config\plugins\agy-claude-studio",
  [switch]$NoInject
)

$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$hanniAssets = Join-Path $scriptDir "crab-assets-hanni.js"
$storeDir = "$env:USERPROFILE\.gemini\antigravity\plugin_data\agy-claude-studio\hanni-mascot"
$backupDir = Join-Path $storeDir "backup"

if (-not (Test-Path $hanniAssets)) {
  Write-Error "Missing $hanniAssets. Run 'python tools/build_sprites.py' first."
}
if (-not (Test-Path $PluginDir)) {
  Write-Error "agy-claude-studio plugin not found at $PluginDir. Please install https://github.com/eosglyph/agy-claude-studio first."
}

New-Item -ItemType Directory -Path $backupDir -Force | Out-Null

$assetsTarget = Join-Path $PluginDir "src\crab-assets.js"
$cssTarget = Join-Path $PluginDir "src\styles\mascot-and-conversation.css"

if ((Test-Path $assetsTarget) -and (-not (Get-Content $assetsTarget -TotalCount 6 | Select-String "Custom Chibi Hanni"))) {
  Copy-Item $assetsTarget (Join-Path $backupDir "crab-assets.js") -Force
}
if ((Test-Path $cssTarget) -and (-not (Test-Path (Join-Path $backupDir "mascot-and-conversation.css")))) {
  Copy-Item $cssTarget (Join-Path $backupDir "mascot-and-conversation.css") -Force
}

Copy-Item $hanniAssets (Join-Path $storeDir "crab-assets-hanni.js") -Force
Copy-Item $hanniAssets $assetsTarget -Force

if (Test-Path $cssTarget) {
  $scaleStr = $Scale.ToString("0.##", [System.Globalization.CultureInfo]::InvariantCulture)
  $css = Get-Content $cssTarget -Raw -Encoding UTF8
  $css = $css -replace 'image-rendering:\s*pixelated;', 'image-rendering: auto;'
  $css = $css -replace '(\.ag-cs-crab-hit\s*\{\s*position:\s*absolute;\s*left:\s*)48px;\s*top:\s*40px;\s*width:\s*48px;\s*height:\s*32px;', '${1}26px; top: 6px; width: 72px; height: 66px;'
  $css = $css -replace '\r?\n\s*transform:\s*scale\([0-9.]+\);\r?\n\s*transform-origin:\s*bottom right;', ''
  $css = $css -replace '(\.ag-cs-crab\s*\{[^}]*?width:\s*104px;\s*height:\s*72px;)', "`$1`n  transform: scale($scaleStr);`n  transform-origin: bottom right;"
  Set-Content -Path $cssTarget -Value $css -Encoding UTF8 -NoNewline
}

if (-not $NoInject) {
  Push-Location $PluginDir
  try {
    node src/inject.js
  } finally {
    Pop-Location
  }
}

Write-Host "[Hanni Agent Pet] Applied to agy-claude-studio (scale=${Scale}x)."
