#!/bin/bash
# 스틸 여러 장을 한 장의 접촉 인화지로 붙인다(전체 렌더 전에 한눈에 검수하려고).
#
#   bash contact_sheet.sh <stills 폴더> <contact.jpg> [열 수=4] [칸 너비=640]
#
# 파일 이름 순서 = 시간 순서(왼쪽 위에서 오른쪽으로, 그다음 줄). 어느 칸이 몇 초인지 목록을 함께 출력한다.
set -euo pipefail
DIR="${1:?stills 폴더}"; OUT="${2:?contact.jpg}"; COLS="${3:-4}"; CW="${4:-640}"
N=$(ls "$DIR"/*.jpg 2>/dev/null | wc -l | tr -d ' ')
[ "$N" -gt 0 ] || { echo "스틸이 없습니다: $DIR" >&2; exit 1; }
ROWS=$(( (N + COLS - 1) / COLS ))
ffmpeg -hide_banner -loglevel error -y -pattern_type glob -i "$DIR/*.jpg" \
  -vf "scale=${CW}:-2,tile=${COLS}x${ROWS}:padding=8:margin=8:color=0x202020" -frames:v 1 -q:v 3 "$OUT"
i=0
for f in "$DIR"/*.jpg; do
  i=$((i+1)); printf '%2d행 %d열  %s\n' $(( (i-1)/COLS + 1 )) $(( (i-1)%COLS + 1 )) "$(basename "$f")"
done
echo "완료: $OUT (${COLS}x${ROWS}, ${N}장)"
