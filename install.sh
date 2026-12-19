#!/bin/bash
# motion-graphic-director 스킬 설치 (macOS · Linux)
#
#   ./install.sh            개인 스킬로 설치: ~/.claude/skills/motion-graphic-director
#   ./install.sh --project  현재 폴더의 .claude/skills 에 설치
#   ./install.sh --test     설치 후 8초 예제를 끝까지 렌더해 본다(~/motion-graphic-director-kit/test-out)
#
# 여러 번 실행해도 안전하다. 기존 설치는 같은 폴더에 덮어쓴다.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$HERE/skill/motion-graphic-director"
DEST="$HOME/.claude/skills/motion-graphic-director"; DO_TEST=0
for a in "$@"; do
  case "$a" in
    --project) DEST="$PWD/.claude/skills/motion-graphic-director" ;;
    --test) DO_TEST=1 ;;
    -h|--help) sed -n '2,8p' "$0"; exit 0 ;;
    *) echo "알 수 없는 옵션: $a"; exit 1 ;;
  esac
done
[ -f "$SRC/SKILL.md" ] || { echo "스킬 폴더를 찾지 못했습니다: $SRC"; exit 1; }

mkdir -p "$DEST"
cp -R "$SRC/." "$DEST/"
chmod +x "$DEST"/scripts/*.sh "$DEST"/scripts/*.py "$DEST"/scripts/*.cjs 2>/dev/null
echo "스킬 설치: $DEST"

have() { command -v "$1" >/dev/null 2>&1; }
MISSING=""
have node    || MISSING="$MISSING node(18+)"
have ffmpeg  || MISSING="$MISSING ffmpeg"
have python3 || MISSING="$MISSING python3"
PW=0
if have node; then
  node -e "require('playwright')" >/dev/null 2>&1 && PW=1
  [ $PW -eq 0 ] && have npm && node -e "require(require('path').join(process.argv[1],'playwright'))" "$(npm root -g 2>/dev/null)" >/dev/null 2>&1 && PW=1
fi
[ $PW -eq 1 ] || MISSING="$MISSING playwright"
if [ -n "$MISSING" ]; then
  echo "렌더 스크립트에 필요한데 없는 것:$MISSING"
  echo "  macOS: brew install node ffmpeg python && npm i -g playwright && npx playwright install chromium"
  echo "  Ubuntu: sudo apt install -y nodejs npm ffmpeg python3 && npm i -g playwright && npx playwright install chromium"
  echo "  (브리프 작성과 검수 규칙은 이 프로그램들이 없어도 쓸 수 있습니다.)"
else
  echo "렌더에 필요한 프로그램이 모두 있습니다."
fi

if [ $DO_TEST -eq 1 ]; then
  [ -z "$MISSING" ] || { echo "필요한 프로그램이 없어 시험 렌더를 건너뜁니다."; exit 0; }
  T="$HERE/test-out"; rm -rf "$T"; mkdir -p "$T"; cp -R "$DEST/assets/starter" "$T/film"
  export NODE_PATH="${NODE_PATH:-$(npm root -g 2>/dev/null)}"
  node "$DEST/scripts/render.cjs" "$T/film/index.html" --stills beats --out "$T/stills" \
   && bash "$DEST/scripts/contact_sheet.sh" "$T/stills" "$T/contact.jpg" >/dev/null \
   && python3 "$DEST/scripts/score.py" --bpm 120 --seconds 8 --out "$T/score.wav" --hits 2,4,5,7 \
   && node "$DEST/scripts/render.cjs" "$T/film/index.html" --out "$T/frames" --sub 4 \
   && bash "$DEST/scripts/encode.sh" "$T/frames" "$T/out.mp4" --audio "$T/score.wav" --lufs -14 \
   && python3 "$DEST/scripts/qa_scan.py" "$T/out.mp4" --seconds 8 --fps 60 --loop \
   && echo "시험 렌더 완료: $T/out.mp4, $T/contact.jpg" || echo "시험 렌더 실패: 위 메시지를 확인하세요."
fi
