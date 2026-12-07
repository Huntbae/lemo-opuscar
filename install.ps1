# code-video-4way 설치 스크립트 (Windows, PowerShell)
#
#   powershell -ExecutionPolicy Bypass -File .\install.ps1
#   옵션: -NoBlender  -WithManim  -Skill
#
# winget으로 Node · Python · ffmpeg · Blender를 설치한 뒤 cv setup을 실행한다.
param([switch]$NoBlender, [switch]$WithManim, [switch]$Skill)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Have($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Winget-Install($id) {
  Write-Host "설치: $id"
  winget install --id $id -e --accept-source-agreements --accept-package-agreements
}

if (-not (Have winget)) { throw 'winget이 없습니다. Microsoft Store에서 "앱 설치 관리자"를 설치한 뒤 다시 실행하십시오.' }
if (-not (Have node))   { Winget-Install 'OpenJS.NodeJS.LTS' }
if (-not (Have python)) { Winget-Install 'Python.Python.3.12' }
if (-not (Have ffmpeg)) { Winget-Install 'Gyan.FFmpeg' }
if (-not $NoBlender) {
  $bl = Get-ChildItem "$env:ProgramFiles\Blender Foundation" -Filter blender.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $bl) { Winget-Install 'BlenderFoundation.Blender' }
}

# 방금 설치한 프로그램이 이 창에서도 보이도록 PATH를 다시 읽는다.
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')

$setupArgs = @('setup')
if ($WithManim) { $setupArgs += '--with-manim' }
node "$Root\tools\cv.mjs" @setupArgs
if ($LASTEXITCODE -ne 0) { throw 'cv setup 실패' }

if ($Skill) { node "$Root\tools\cv.mjs" skill install }

Write-Host ''
Write-Host "끝. 시험 렌더:  $Root\bin\cv.cmd render python --draft"
Write-Host "어디서나 cv 를 쓰려면 사용자 PATH에 $Root\bin 을 추가하십시오."
