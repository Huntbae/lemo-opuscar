# code-video-4way

코드만으로 영상을 만드는 네 가지 방식 — **Python · Motion Canvas · Three.js · Blender** — 을 한 번에 설치하고,
같은 명령(`cv`)으로 렌더하는 킷입니다. Claude가 이 킷을 쓰도록 하는 **스킬**도 함께 들어 있습니다.

![같은 장면을 네 엔진으로 그린 비교](docs/compare.png)

위 왼쪽부터 Python · Motion Canvas, 아래 왼쪽부터 Three.js · Blender. 네 엔진 모두 같은 장면(`paper_plane`)이 샘플로 들어 있습니다.

## 어떤 엔진을 언제 쓰나

| 엔진 | 잘하는 것 | 화면 | 렌더 속도 |
|---|---|---|---|
| **Python** (`python`) | 손그림·스케치 느낌, 수학 도해, 데이터 시각화 | 2D | 빠름 |
| **Motion Canvas** (`mc`) | 깔끔한 해설 영상·기술 튜토리얼, 같은 틀로 여러 편 만들기 | 2D 벡터 | 빠름 |
| **Three.js** (`three`) | 깊이감 있는 3D, 움직이는 카메라, 웹에 그대로 올릴 인터랙티브 | 실시간 3D | 보통 |
| **Blender** (`blender`) | 사실적인 조명·그림자, 제품 소개, 영화 같은 카메라 | 3D 렌더 | 가장 느림 |

쉽게 말해, 같은 종이비행기를 **연필로 그리면 Python**, **깔끔한 도형 애니메이션이면 Motion Canvas**,
**게임 화면처럼 돌려 볼 수 있으면 Three.js**, **실제 빛을 계산해 사진처럼 찍으면 Blender**입니다.

## 설치

### 한 번에 (macOS · Linux)

터미널에 아래 한 줄을 붙여 넣으면 킷 받기부터 프로그램 설치, 스킬 설치, 시험 렌더까지 이어서 진행합니다.

```bash
curl -fsSL https://raw.githubusercontent.com/Huntbae/lemo-opuscar/code-video-4way/get.sh -o /tmp/cv-get.sh && bash /tmp/cv-get.sh --font "글꼴 이름"
```

- `--font`는 컴퓨터에 설치된 글꼴을 이름으로 찾아 등록합니다(생략 가능).
- 그 밖의 옵션: `--no-blender` · `--no-test` · `--with-manim`
- 인터넷 없이 옮길 때는 `tools/make-installer.sh`로 킷 전체가 들어 있는 단일 설치 파일(`dist/install-code-video-4way.sh`)을 만들어 `bash`로 실행합니다.

> 이 킷은 현재 `Huntbae/lemo-opuscar` 저장소의 `code-video-4way` 브랜치에 있습니다(포크 본문과는 별개의 내용입니다).

### 저장소에서 (macOS · Linux)

```bash
git clone -b code-video-4way https://github.com/Huntbae/lemo-opuscar.git ~/code-video-4way
cd ~/code-video-4way
./install.sh --skill          # --skill: Claude 스킬로도 설치
```

- macOS는 Homebrew로 Node · Python · ffmpeg · Blender 가운데 **없는 것만** 설치합니다.
- Linux(apt 계열)는 Node · Python · ffmpeg를 설치하고, Blender는 `./install.sh --blender-tarball`로 공식 압축본을 `~/opt`에 받습니다.
- 옵션: `--no-blender`(Blender 건너뜀) · `--with-manim`(Manim 추가)

### Windows

```powershell
git clone -b code-video-4way https://github.com/Huntbae/lemo-opuscar.git $HOME\code-video-4way
cd $HOME\code-video-4way
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Skill
```

### 설치 확인

```bash
cv doctor                       # 엔진별 준비 상태
cv all --draft                  # 네 엔진으로 샘플을 차례로 렌더
cv compare --draft --grid       # 위 그림과 같은 2x2 비교 영상 (--grid 를 빼면 세로 띠 4개)
```

`cv` 명령이 PATH에 없으면 `~/code-video-4way/bin/cv`(윈도우는 `bin\cv.cmd`)로 실행합니다.

## 사용법

```bash
cv new mc intro_card                       # 틀에서 새 장면 만들기
cv still mc intro_card --t 1.5             # 1.5초 시점의 한 장만 PNG로 (가장 빠른 확인)
cv render mc intro_card --draft            # 초안 영상 (해상도 절반, 15fps)
cv render mc intro_card --preset shorts    # 최종 (1080x1920)
cv render three intro3d --audio bgm.mp3    # 소리 얹기
cv preview three intro3d                   # 실시간 미리보기 (mc, three)
```

| 옵션 | 뜻 |
|---|---|
| `--preset` | `hd` 1280x720(기본) · `landscape` 1920x1080 · `shorts` 1080x1920 · `square` 1080x1080 |
| `--size 1280x720` `--fps 30` `--duration 5` | 직접 지정 |
| `--draft` | 초안: 해상도 절반, 15fps, 저품질 |
| `--out 파일` `--audio 파일` | 출력 경로, 오디오 |
| `--engine eevee\|cycles` `--samples N` | Blender 전용 |

출력은 `out/<엔진>/<장면>.mp4`에 생깁니다. 기본값은 `cv.config.json`에서 바꿉니다.

## Claude 스킬로 쓰기

- **Claude Code**: `cv skill install` → `~/.claude/skills/code-video-4way/`에 복사되고 킷 위치가 기록됩니다.
  다른 폴더에 두려면 `cv skill install --target <skills 폴더>`.
- **Claude 앱**: `skill/code-video-4way` 폴더를 `code-video-4way.skill`(zip)로 묶어 스킬로 추가합니다(조직 설정에서 허용된 경우).
- 스킬은 엔진 선택 기준, 작업 순서(장면 작성 → 한 장 확인 → 초안 → 최종), 엔진별 작성 규칙을 담고 있습니다.
  킷이 없는 컴퓨터에서는 스킬이 이 저장소를 받아 설치하도록 안내합니다.

## 글꼴

글자가 들어가는 장면은 **지정한 글꼴만** 씁니다. 지정하지 않은 상태에서 글자를 그리면 다른 글꼴로 대신하지 않고 멈춥니다.

```bash
cv font --find "글꼴 이름"                          # 설치된 글꼴에서 이름으로 찾아 지정
cv font "/경로/글꼴파일.ttf" --family "글꼴 이름"   # 파일로 직접 지정 (cv.config.local.json 에 저장, git 제외)
cv font                                            # 현재 설정 보기
```

글꼴 파일은 저장소에 넣지 않습니다(라이선스). 컴퓨터마다 한 번씩 지정합니다. 샘플 장면에는 글자가 없습니다.

## 폴더 구조

```
bin/cv, bin/cv.cmd          실행 래퍼
tools/cv.mjs, lib.mjs       통합 명령(doctor · setup · render · still · compare ...)
install.sh, install.ps1     운영체제별 설치 스크립트
cv.config.json              기본 해상도 · fps · 길이
engines/
  python/        cvkit/(손그림 도구)  scenes/*.py
  motion-canvas/ src/scenes/*.tsx     render.mjs(화면 없는 렌더)
  threejs/       scenes/*.js          main.js · render.mjs
  blender/       cvblender.py         scenes/*.py
skill/code-video-4way/      SKILL.md + references/(엔진별 규칙, 문제 해결)
```

각 엔진의 `scenes/_template.*`이 새 장면의 틀이고, `paper_plane.*`이 완성된 예시입니다.

## 확인한 환경과 한계

| 항목 | 상태 |
|---|---|
| Linux x64 (Ubuntu 24.04, Node 22, Python 3.13, Blender 5.3.0, Chrome) | 설치 · 4개 엔진 렌더 · 비교 영상까지 실행 확인 |
| macOS (Apple Silicon) | **미확인.** `cv` 명령은 같은 코드로 동작하도록 작성했으나 Homebrew 설치 구간과 GPU 렌더는 실제 맥에서 처음 돌려 봐야 합니다 |
| Windows | **미확인.** `install.ps1`은 실행 검증 전입니다 |

참고 시간(클라우드 2코어, GPU 없음, 샘플 5초): Python 12초 · Motion Canvas 6초 · Three.js 18초(1280x720, 30fps),
Blender Cycles 초안 약 200초(640x360, 15fps). GPU가 있는 컴퓨터에서는 Three.js와 Blender가 훨씬 빨라집니다.

알려진 한계

- Blender는 용량이 커서 자동 설치 대상이 운영체제 패키지 관리자(brew · winget) 또는 공식 압축본으로 한정됩니다.
- Motion Canvas의 화면 없는 렌더는 공식 명령이 아니라 편집기가 쓰는 `Renderer`를 직접 부르는 방식입니다. 큰 버전이 바뀌면 `src/headless.ts`를 손봐야 할 수 있습니다.
- Manim은 선택 설치이며 `cv render` 대상이 아닙니다(가상환경의 `manim` 명령을 직접 사용).
- 무거운 렌더는 동시에 돌리지 마십시오. `cv all`은 엔진을 차례로 실행합니다.

## 구성 요소

이 킷은 아래 도구를 **설치해서 부를 뿐** 저장소에 포함하지 않습니다. 각 도구의 사용 조건은 해당 프로젝트를 따릅니다.
Pillow · numpy · matplotlib, Motion Canvas, Vite, three.js, puppeteer, Blender, ffmpeg.

## 홍보영상 틀 (`cv promo`)

내용 파일(JSON) 하나로 같은 홍보영상을 네 엔진으로 만듭니다. 회사가 바뀌면 내용 파일과 현장 영상만 바꿉니다.

```bash
cv promo <내용.json>                    # 네 엔진 + 2x2 비교 영상 → <내용 파일 폴더>/out/
cv promo <내용.json> --only python,mc   # 일부 엔진만
cv promo <내용.json> --draft            # 초안(해상도 절반, 15fps)
```

- 구성: 여는 화면 → 도입 전(현장 영상) → 공정 흐름 → 도입 후(현장 영상) → 성과 지표 → 닫는 화면. 구간마다 아래에 국문 자막이 들어갑니다.
- 글자는 `cv font`로 지정한 글꼴만 씁니다. 굵은 글꼴은 같은 폴더의 `…070` 파일을 자동으로 찾거나 `cv.config.local.json`의 `font.boldPath`로 지정합니다.
- 현장 영상은 엔진이 그린 "영상 창" 자리에 ffmpeg로 얹습니다. 내용 파일의 `clips`에 파일·시작 시각·길이를 적습니다(경로는 내용 파일 기준).
- 내용 파일 형식은 `tools/promo_build.py` 맨 위 설명과 `docs/promo-content.example.json`을 참고하십시오.

### 긴 틀(2~3분)과 제작 방법론

- 내용 파일에 `"sections"` 목록을 적으면 2~3분짜리 긴 영상이 됩니다(`docs/promo-long.example.json`). 구간 종류: intro · cards · footage · flow · tour · compare · list · kpi · closing.
- 3D 라인 모형은 내용 파일의 `"line"`으로 고릅니다: `inspect`(검사·적재 라인, 기본) · `assembly`(지그 컨베이어 + 협동로봇 2대 조립 셀) · `weld`(산업용 로봇 용접 라인).
- 3D 구간을 Blender 실사풍 배경판으로 바꾸려면 `--real3d`(바로 렌더) 또는 `--plates <폴더>`(미리 뽑은 배경판)를 씁니다. Blender를 직접 띄울 수 없는 환경에서는 `tools/plate_queue.py`를 Blender에서 한 번 실행해 두고 작업 파일을 대기열에 놓습니다.
- 낭독 음성과 배경음악은 `tools/promo_voice.py` · `tools/bgm_synth.py` · `tools/promo_audio.py`로 입힙니다.
- 자료 읽기부터 점검 목록까지의 **작업 순서와 판단 기준**은 `docs/promo-workflow.md`에 정리했습니다.
- 이 저장소에는 방법과 도구만 둡니다. 실제 회사의 내용 파일·문서·현장 영상·완성 영상은 올리지 않습니다.
