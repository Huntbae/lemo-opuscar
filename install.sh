#!/usr/bin/env bash
# code-video-4way 설치 스크립트 (macOS · Linux)
#
#   ./install.sh                  필요한 프로그램 설치 → cv setup → 점검
#   ./install.sh --no-blender     Blender는 건너뜀(용량이 크다)
#   ./install.sh --with-manim     파이썬 엔진에 Manim 추가(선택)
#   ./install.sh --skill          Claude 스킬로도 설치(~/.claude/skills)
#   ./install.sh --blender-tarball  (리눅스) blender.org 공식 압축본을 ~/opt 에 설치
#
# 이미 설치된 프로그램은 다시 받지 않는다. 여러 번 실행해도 안전하다.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WITH_BLENDER=1; WITH_MANIM=0; WITH_SKILL=0; BLENDER_TARBALL=0
BLENDER_VERSION="${BLENDER_VERSION:-5.3.0}"
for a in "$@"; do
  case "$a" in
    --no-blender) WITH_BLENDER=0 ;;
    --with-manim) WITH_MANIM=1 ;;
    --skill) WITH_SKILL=1 ;;
    --blender-tarball) BLENDER_TARBALL=1 ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) echo "알 수 없는 옵션: $a"; exit 1 ;;
  esac
done

say() { printf '\n== %s\n' "$*"; }
have() { command -v "$1" >/dev/null 2>&1; }
node_ok() { have node && [ "$(node -p 'Number(process.versions.node.split(".")[0]) >= 18')" = "true" ]; }
python_ok() { have python3 && python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)'; }

OS="$(uname -s)"
if [ "$OS" = "Darwin" ]; then
  say "macOS: Homebrew로 필요한 프로그램 확인"
  for B in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if ! have brew && [ -x "$B" ]; then eval "$("$B" shellenv)"; fi
  done
  if ! have brew; then
    echo "Homebrew가 없습니다. 아래 명령으로 먼저 설치한 뒤 이 스크립트를 다시 실행하십시오."
    echo '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
    exit 1
  fi
  node_ok   || brew install node
  python_ok || brew install python
  have ffmpeg || brew install ffmpeg
  if [ "$WITH_BLENDER" = 1 ] && [ ! -d "/Applications/Blender.app" ] && ! have blender; then
    brew install --cask blender
  fi
elif [ "$OS" = "Linux" ]; then
  say "Linux: 필요한 프로그램 확인"
  SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
  if have apt-get; then
    PKGS=()
    node_ok   || PKGS+=(nodejs npm)
    python_ok || PKGS+=(python3)
    python3 -c 'import venv, ensurepip' 2>/dev/null || PKGS+=(python3-venv)
    have ffmpeg || PKGS+=(ffmpeg)
    have xz || PKGS+=(xz-utils)
    if [ "${#PKGS[@]}" -gt 0 ]; then $SUDO apt-get update -y && $SUDO apt-get install -y "${PKGS[@]}"; fi
    if ! node_ok; then
      echo "배포판의 Node가 18보다 낮습니다. https://nodejs.org 의 LTS 버전을 설치한 뒤 다시 실행하십시오."; exit 1
    fi
  else
    node_ok && python_ok || { echo "Node 18+ 와 Python 3.10+ 를 먼저 설치하십시오(이 스크립트는 apt 계열만 자동 설치합니다)."; exit 1; }
  fi
  if [ "$WITH_BLENDER" = 1 ] && [ "$BLENDER_TARBALL" = 1 ]; then
    MM="${BLENDER_VERSION%.*}"
    DEST="$HOME/opt"
    if [ ! -x "$DEST/blender-$BLENDER_VERSION-linux-x64/blender" ]; then
      say "Blender $BLENDER_VERSION 공식 압축본 설치 → $DEST"
      mkdir -p "$DEST"
      curl -fL "https://download.blender.org/release/Blender$MM/blender-$BLENDER_VERSION-linux-x64.tar.xz" -o "$DEST/blender.tar.xz"
      tar -xf "$DEST/blender.tar.xz" -C "$DEST" && rm "$DEST/blender.tar.xz"
    fi
  elif [ "$WITH_BLENDER" = 1 ] && ! have blender; then
    echo "Blender가 없습니다. './install.sh --blender-tarball' 로 공식 압축본을 받거나, snap/flatpak으로 설치하십시오."
  fi
else
  echo "지원하지 않는 운영체제입니다: $OS (윈도우는 install.ps1 을 사용하십시오)"; exit 1
fi

say "엔진별 패키지 설치 (cv setup)"
SETUP_ARGS=()
[ "$WITH_MANIM" = 1 ] && SETUP_ARGS+=(--with-manim)
node "$ROOT/tools/cv.mjs" setup ${SETUP_ARGS[@]+"${SETUP_ARGS[@]}"}  # 빈 배열도 안전하게(bash 3.2)

say "cv 명령 연결"
LINK_DIR="$HOME/.local/bin"
# 맥은 Homebrew의 bin 폴더가 이미 PATH에 있으므로 거기에 연결한다(셸 설정을 건드리지 않는다).
if [ "$OS" = "Darwin" ] && have brew; then
  BREW_BIN="$(brew --prefix)/bin"
  if [ -w "$BREW_BIN" ] && { [ ! -e "$BREW_BIN/cv" ] || [ -L "$BREW_BIN/cv" ]; }; then LINK_DIR="$BREW_BIN"; fi
fi
mkdir -p "$LINK_DIR"
ln -sf "$ROOT/bin/cv" "$LINK_DIR/cv"
case ":$PATH:" in
  *":$LINK_DIR:"*) echo "cv 명령을 바로 쓸 수 있습니다. ($LINK_DIR/cv)" ;;
  *) echo "$LINK_DIR 이 PATH에 없습니다. 셸 설정 파일에 다음 줄을 추가하십시오:"; echo "  export PATH=\"$LINK_DIR:\$PATH\""; echo "(추가 전에는 $ROOT/bin/cv 로 실행)" ;;
esac

if [ "$WITH_SKILL" = 1 ]; then
  say "Claude 스킬 설치"
  node "$ROOT/tools/cv.mjs" skill install
fi

say "끝. 시험 렌더:  cv render python --draft   /   전체:  cv all --draft && cv compare --draft"
