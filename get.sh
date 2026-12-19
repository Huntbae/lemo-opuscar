#!/bin/bash
# motion-graphic-director 한 번에 설치 (macOS · Linux)
#
#   curl -fsSL https://raw.githubusercontent.com/Huntbae/lemo-opuscar/motion-graphic-director/get.sh -o /tmp/mgd-get.sh && bash /tmp/mgd-get.sh [--test] [--project]
#
# 1) 킷을 ~/motion-graphic-director-kit 에 받는다(이미 있으면 최신으로 갱신)
# 2) 스킬을 ~/.claude/skills/motion-graphic-director 에 설치한다
# 3) 렌더에 필요한 프로그램이 있는지 점검해 알려 준다
set -u
DEST="${MGD_HOME:-$HOME/motion-graphic-director-kit}"
REPO_URL="${MGD_REPO_URL:-https://github.com/Huntbae/lemo-opuscar.git}"
BRANCH="${MGD_BRANCH:-motion-graphic-director}"
command -v git >/dev/null 2>&1 || { echo "git 이 필요합니다."; exit 1; }
if [ -d "$DEST/.git" ]; then
  git -C "$DEST" fetch --depth 1 origin "$BRANCH" && git -C "$DEST" checkout -q -B "$BRANCH" FETCH_HEAD || { echo "갱신 실패"; exit 1; }
elif [ -e "$DEST" ]; then
  echo "$DEST 가 이미 있고 이 킷의 저장소가 아닙니다. MGD_HOME 으로 다른 위치를 지정하세요."; exit 1
else
  git clone --depth 1 -b "$BRANCH" "$REPO_URL" "$DEST" || { echo "받기 실패"; exit 1; }
fi
bash "$DEST/install.sh" "$@"
