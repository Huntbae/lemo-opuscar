#!/bin/bash
# 이 킷을 전용 저장소로 옮긴다. 설치 주소(README, get.sh)를 새 저장소에 맞게 고친 뒤 main 브랜치로 올린다.
#
#   1) GitHub에서 빈 저장소를 만든다(README·라이선스 추가 없이). 예: Huntbae/motion-graphic-director
#   2) 이 킷 폴더에서:  bash tools/split_to_repo.sh Huntbae/motion-graphic-director
#
#   gh 가 로그인돼 있으면 저장소 만들기까지 한 번에:  bash tools/split_to_repo.sh Huntbae/motion-graphic-director --create
#
# 원래 위치(Huntbae/lemo-opuscar 의 motion-graphic-director 브랜치)는 건드리지 않는다.
# 환경 변수 MGD_PUSH_URL 을 주면 그 주소로 올린다(시험용).
set -eu
SLUG="${1:?사용법: split_to_repo.sh <소유자/저장소> [--create]}"; CREATE="${2:-}"
case "$SLUG" in */*) ;; *) echo "소유자/저장소 형식으로 적어 주세요. 예: Huntbae/motion-graphic-director"; exit 1 ;; esac
HERE="$(cd "$(dirname "$0")/.." && pwd)"
PUSH_URL="${MGD_PUSH_URL:-https://github.com/$SLUG.git}"
OLD_SLUG="Huntbae/lemo-opuscar"; OLD_BRANCH="motion-graphic-director"
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
# 추적 중인 파일만 복사한다(시험 산출물·영상은 빼고)
if git -C "$HERE" rev-parse --git-dir >/dev/null 2>&1; then git -C "$HERE" ls-files -z | (cd "$HERE" && xargs -0 tar cf - ) | tar xf - -C "$WORK"
else tar cf - -C "$HERE" --exclude=test-out --exclude=film --exclude=node_modules --exclude=.git . | tar xf - -C "$WORK"; fi
cd "$WORK"
python3 - "$SLUG" "$OLD_SLUG" "$OLD_BRANCH" <<'PY'
import sys, io
slug, old, br = sys.argv[1:4]
def sub(path, pairs):
    s = io.open(path, encoding="utf-8").read()
    for a, b in pairs: s = s.replace(a, b)
    io.open(path, "w", encoding="utf-8", newline="\n").write(s)
sub("get.sh", [(f"raw.githubusercontent.com/{old}/{br}/get.sh", f"raw.githubusercontent.com/{slug}/main/get.sh"),
               (f"https://github.com/{old}.git", f"https://github.com/{slug}.git"),
               (f'BRANCH="${{MGD_BRANCH:-{br}}}"', 'BRANCH="${MGD_BRANCH:-main}"')])
sub("README.md", [(f"raw.githubusercontent.com/{old}/{br}/get.sh", f"raw.githubusercontent.com/{slug}/main/get.sh"),
                  (f"git clone -b {br} https://github.com/{old}.git", f"git clone https://github.com/{slug}.git"),
                  (f"> 이 킷은 `{old}` 저장소의 `{br}` 브랜치에 있습니다(포크 본문과는 별개의 내용입니다).\n\n", "")])
PY
if grep -rn "$OLD_SLUG" get.sh README.md install.sh install.ps1 2>/dev/null; then echo "옛 주소가 남아 있습니다. 위 줄을 확인하세요."; exit 1; fi
git init -q -b main . && git add -A
git -c user.name="${GIT_AUTHOR_NAME:-$(git -C "$HERE" config user.name 2>/dev/null || echo motion-graphic-director)}" \
    -c user.email="${GIT_AUTHOR_EMAIL:-$(git -C "$HERE" config user.email 2>/dev/null || echo noreply@example.com)}" \
    commit -q -m "motion-graphic-director: 전용 저장소로 분리"
if [ "$CREATE" = "--create" ]; then gh repo create "$SLUG" --public --description "코드로 렌더하는 모션그래픽을 기획·연출·제작·검수하는 Claude 스킬" ; fi
git remote add origin "$PUSH_URL"
git push -u origin main
echo "올렸습니다: $PUSH_URL (main)"
echo "한 줄 설치:  curl -fsSL https://raw.githubusercontent.com/$SLUG/main/get.sh -o /tmp/mgd-get.sh && bash /tmp/mgd-get.sh"
