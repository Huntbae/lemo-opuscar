#!/bin/bash
# code-video-4way 한 번에 설치 (macOS · Linux)
#
#   curl -fsSL https://raw.githubusercontent.com/Huntbae/lemo-opuscar/code-video-4way/get.sh -o /tmp/cv-get.sh && bash /tmp/cv-get.sh [옵션]
#   옵션: --font "글꼴 이름"  --no-blender  --no-test  --no-github  --with-manim
#
# 실행하면 차례로:
#   1) 킷을 ~/code-video-4way 에 받는다(이 파일에 킷이 들어 있으면 풀고, 아니면 GitHub에서 받는다)
#   2) 필요한 프로그램(Homebrew · Node · Python · ffmpeg · Blender)과 엔진별 패키지를 설치한다
#   3) Claude 스킬을 설치하고 cv 명령을 연결한다
#   4) 네 엔진으로 샘플을 시험 렌더하고 비교 영상을 연다
#   5) (킷이 들어 있는 설치 파일로 실행한 경우에만) gh 로그인 상태면 비공개 저장소로 올린다
# 여러 번 실행해도 안전하다. 진행 기록은 ~/code-video-4way/install.log 에 남는다.
set -u
DEST="${CV_HOME:-$HOME/code-video-4way}"
REPO_URL="${CV_REPO_URL:-https://github.com/Huntbae/lemo-opuscar.git}"
REPO_BRANCH="${CV_REPO_BRANCH:-code-video-4way}"
FONT=""; DO_GITHUB=1; DO_TEST=1; INSTALL_ARGS="--skill"
while [ $# -gt 0 ]; do
  case "$1" in
    --font) FONT="${2:-}"; shift ;;
    --no-github) DO_GITHUB=0 ;;
    --no-test) DO_TEST=0 ;;
    --no-blender|--with-manim|--blender-tarball) INSTALL_ARGS="$INSTALL_ARGS $1" ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "알 수 없는 옵션: $1"; exit 1 ;;
  esac
  shift
done

step() { printf '\n\033[1m[%s] %s\033[0m\n' "$1" "$2"; }
have() { command -v "$1" >/dev/null 2>&1; }
load_brew() {
  for B in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if ! have brew && [ -x "$B" ]; then eval "$("$B" shellenv)"; fi
  done
}
T0=$(date +%s)
CV="$DEST/bin/cv"
SUMMARY=""
note() { SUMMARY="$SUMMARY
  - $*"; }

# 맥: Homebrew가 있어야 나머지(git 포함)를 설치할 수 있으므로 가장 먼저 확인한다.
if [ "$(uname -s)" = "Darwin" ]; then
  load_brew
  if ! have brew; then
    echo "Homebrew가 없어 먼저 설치합니다(맥 로그인 암호를 한 번 묻습니다)."
    /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)" || { echo "Homebrew 설치에 실패했습니다."; exit 1; }
    load_brew
  fi
fi

# 이 파일 끝에 킷이 붙어 있는지 확인한다(붙어 있으면 풀고, 없으면 GitHub에서 받는다).
EMBEDDED=0
if [ -f "$0" ] && [ -n "$(sed -n '/^__CV_PAYLOAD_BELOW__$/,$p' "$0" | sed '1d' | head -c 16)" ]; then EMBEDDED=1; fi

if [ "$EMBEDDED" = 1 ]; then
  echo "[1/5] 킷 풀기 → $DEST"
  mkdir -p "$DEST" || { echo "폴더를 만들 수 없습니다: $DEST"; exit 1; }
  if echo QQ== | base64 --decode >/dev/null 2>&1; then B64="base64 --decode"; else B64="base64 -D"; fi
  sed -n '/^__CV_PAYLOAD_BELOW__$/,$p' "$0" | sed '1d' | $B64 | tar -xz -C "$DEST" || { echo "킷을 풀지 못했습니다. 파일이 온전히 내려받아졌는지 확인하십시오."; exit 1; }
else
  echo "[1/5] 킷 받기 → $DEST  ($REPO_URL, $REPO_BRANCH)"
  have git || { echo "git이 필요합니다. 설치한 뒤 다시 실행하십시오."; exit 1; }
  if [ -d "$DEST/.git" ]; then
    git -C "$DEST" pull --ff-only || echo "(최신 내용으로 갱신하지 못해 지금 있는 내용으로 계속합니다)"
  elif [ -e "$DEST" ] && [ -n "$(ls -A "$DEST" 2>/dev/null)" ]; then
    echo "$DEST 폴더에 다른 내용이 이미 있습니다. 폴더를 옮기거나 CV_HOME=<다른 경로> 로 실행하십시오."; exit 1
  else
    git clone --depth 1 -b "$REPO_BRANCH" "$REPO_URL" "$DEST" || { echo "킷을 받지 못했습니다. 인터넷 연결과 저장소 주소를 확인하십시오."; exit 1; }
  fi
fi
chmod +x "$DEST/install.sh" "$DEST/bin/cv" "$DEST/tools/cv.mjs" 2>/dev/null
LOG="$DEST/install.log"
exec > >(tee -a "$LOG") 2>&1

step "2/5" "프로그램과 패키지 설치"
# shellcheck disable=SC2086
if ! bash "$DEST/install.sh" $INSTALL_ARGS; then
  echo
  echo "설치 단계에서 멈췄습니다. 위 오류와 $LOG 내용을 확인하십시오."
  exit 1
fi

step "3/5" "글꼴"
if [ -n "$FONT" ]; then
  "$CV" font --find "$FONT" && note "글꼴: $FONT 등록" || note "글꼴: \"$FONT\" 을(를) 이 컴퓨터에서 찾지 못함 → cv font <파일> 로 직접 지정"
else
  echo "지정하지 않음(샘플 장면에는 글자가 없습니다)."
fi

step "4/5" "시험 렌더(초안 화질, 엔진을 차례로 하나씩)"
if [ "$DO_TEST" = 1 ]; then
  "$CV" all --draft || true
  OK=0
  for E in python mc three blender; do [ -s "$DEST/out/$E/paper_plane.draft.mp4" ] && OK=$((OK + 1)); done
  note "시험 렌더: 4개 엔진 중 ${OK}개 성공"
  if [ "$OK" = 4 ]; then
    "$CV" compare --draft --grid && note "비교 영상: $DEST/out/compare_paper_plane_grid.draft.mp4"
    [ "$(uname -s)" = "Darwin" ] && open "$DEST/out/compare_paper_plane_grid.draft.mp4" 2>/dev/null
  fi
else
  echo "건너뜀(--no-test)."
fi

step "5/5" "GitHub에 올리기"
if [ "$EMBEDDED" = 0 ]; then
  echo "GitHub에서 받은 킷이므로 올릴 것이 없습니다."
  note "GitHub: $REPO_URL ($REPO_BRANCH 브랜치)"
elif [ "$DO_GITHUB" = 0 ]; then
  echo "건너뜀(--no-github)."
elif ! have gh || ! gh auth status >/dev/null 2>&1; then
  echo "GitHub CLI(gh)가 없거나 로그인되어 있지 않아 건너뜁니다."
  note "GitHub: 올리지 않음 → 'brew install gh && gh auth login' 후 이 파일을 다시 실행하면 올라갑니다"
else
  LOGIN="$(gh api user -q .login 2>/dev/null)"
  REPO="$LOGIN/code-video-4way"
  cd "$DEST" || exit 1
  [ -d .git ] || git init -q -b main
  git config user.name >/dev/null 2>&1 || git config user.name "$LOGIN"
  git config user.email >/dev/null 2>&1 || git config user.email "$LOGIN@users.noreply.github.com"
  git add -A
  if ! git diff --cached --quiet; then
    git commit -q -m "코드 영상 4방식 킷: Python · Motion Canvas · Three.js · Blender 설치·렌더·스킬

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>"
  fi
  if ! gh repo view "$REPO" >/dev/null 2>&1; then
    gh repo create "$REPO" --private --description "코드로 영상을 만드는 4가지 방식(Python · Motion Canvas · Three.js · Blender) 설치·렌더 킷과 Claude 스킬" >/dev/null && echo "비공개 저장소를 만들었습니다: $REPO"
  fi
  git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$REPO.git"
  if git -c credential.helper= -c credential.helper='!gh auth git-credential' push -u origin main; then
    note "GitHub: https://github.com/$REPO (비공개)"
  else
    note "GitHub: 올리지 못함(저장소에 다른 내용이 이미 있을 수 있음) → $LOG 확인"
  fi
fi

printf '\n\033[1m끝 (%s초)\033[0m\n' "$(( $(date +%s) - T0 ))"
echo "  - 킷: $DEST   (명령: $CV)"
echo "  - 스킬: $HOME/.claude/skills/code-video-4way"
echo "$SUMMARY" | sed '/^$/d'
echo "  - 기록: $LOG"
exit 0
__CV_PAYLOAD_BELOW__
