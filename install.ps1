# motion-graphic-director 스킬 설치 (Windows PowerShell)
#   powershell -ExecutionPolicy Bypass -File .\install.ps1            개인 스킬로 설치
#   powershell -ExecutionPolicy Bypass -File .\install.ps1 -Project   현재 폴더의 .claude\skills 에 설치
param([switch]$Project)
$src = Join-Path $PSScriptRoot "skill\motion-graphic-director"
if (-not (Test-Path (Join-Path $src "SKILL.md"))) { Write-Error "스킬 폴더를 찾지 못했습니다: $src"; exit 1 }
$base = if ($Project) { Join-Path (Get-Location) ".claude\skills" } else { Join-Path $HOME ".claude\skills" }
$dest = Join-Path $base "motion-graphic-director"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item -Path (Join-Path $src "*") -Destination $dest -Recurse -Force
Write-Host "스킬 설치: $dest"
$missing = @()
foreach ($c in @("node", "ffmpeg", "python")) { if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { $missing += $c } }
if ($missing.Count -gt 0) {
  Write-Host ("렌더 스크립트에 필요한데 없는 것: " + ($missing -join ", "))
  Write-Host "  winget install OpenJS.NodeJS Gyan.FFmpeg Python.Python.3.12 ; npm i -g playwright ; npx playwright install chromium"
  Write-Host "  (encode.sh, contact_sheet.sh 는 Git Bash 또는 WSL 에서 실행합니다.)"
} else { Write-Host "node, ffmpeg, python 이 있습니다. playwright 는 npm i -g playwright 로 설치합니다." }
