#!/usr/bin/env bash
# 킷 전체를 담은 단일 설치 파일을 만든다.
#   tools/make-installer.sh [출력 파일]      (기본: dist/install-code-video-4way.sh)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/dist/install-code-video-4way.sh}"
mkdir -p "$(dirname "$OUT")"
cd "$ROOT"
cp tools/installer-head.sh "$OUT"
# 커밋된 내용만 담는다(node_modules · out · 가상환경 제외).
git archive --format=tar.gz HEAD | base64 >> "$OUT"
chmod +x "$OUT"
echo "만듦: $OUT ($(du -h "$OUT" | cut -f1))"
