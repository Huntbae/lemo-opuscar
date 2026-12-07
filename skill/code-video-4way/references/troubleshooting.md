# 문제 해결

먼저 `cv doctor`를 실행해 어느 엔진의 무엇이 빠졌는지 본다.

## 설치

| 증상 | 조치 |
|---|---|
| `cv: command not found` | `<킷>/bin/cv`로 실행하거나 `~/.local/bin`을 PATH에 추가한다 |
| ffmpeg 없음 | `brew install ffmpeg` / `sudo apt-get install ffmpeg` / `winget install Gyan.FFmpeg`. 급하면 `cv setup --only python`이 내장 ffmpeg를 받는다 |
| 파이썬 가상환경 생성 실패(리눅스) | `sudo apt-get install python3-venv` |
| `npm install` 중 브라우저 내려받기 실패 | Chrome이 설치되어 있으면 `PUPPETEER_SKIP_DOWNLOAD=1 cv setup --only mc,three`. Chrome이 없으면 Chrome을 설치하거나 `npx puppeteer browsers install chrome` |
| Blender를 못 찾음 | 맥 `brew install --cask blender`, 윈도우 `winget install BlenderFoundation.Blender`, 리눅스 `./install.sh --blender-tarball`. 다른 위치에 있으면 `CV_BLENDER=<실행 파일>` |
| 리눅스에서 브라우저가 뜨지 않음(공유 라이브러리 오류) | `sudo apt-get install libnss3 libatk-bridge2.0-0 libgbm1 libasound2t64 libxkbcommon0` (배포판에 따라 이름이 다르다) |

## 렌더

| 증상 | 조치 |
|---|---|
| Motion Canvas: `장면을 찾지 못했습니다` | 파일이 `engines/motion-canvas/src/scenes/<이름>.tsx`에 있는지, `export default makeScene2D`인지 확인 |
| Motion Canvas: 멈춘 채 진행이 없음 | 장면 코드의 문법 오류일 가능성이 크다. `cv preview mc <장면>`으로 편집기를 열면 오류가 화면에 보인다 |
| Three.js: 화면이 검다 | 빛이 없거나 카메라가 물체를 보지 않는다. `cv preview three`로 열어 마우스로 돌려 본다 |
| Three.js: `WebGL` 관련 오류 | 리눅스 서버: 자동으로 SwiftShader를 쓴다. 다른 방식이 필요하면 `CV_GL=<angle 백엔드>` 또는 `CV_CHROME_ARGS="..."` |
| Blender: EEVEE에서 실패(화면 없는 서버) | `--engine cycles`로 돌린다. `auto`는 이 경우 Cycles를 고른다 |
| Blender: 너무 느림 | `--draft`, `--samples` 줄이기, 해상도 줄이기. 맥에서는 `--engine eevee` |
| 글꼴 오류로 중단 | 의도된 동작이다. `cv font <파일> --family "이름"`으로 지정한다 |
| 출력 영상이 재생되지 않음 | 홀수 해상도는 자동으로 짝수로 맞춘다. 그래도 안 되면 `ffprobe <파일>`로 확인 |

## 환경 변수

| 이름 | 뜻 |
|---|---|
| `CV_HOME` | 킷 위치(스킬이 찾을 때 사용) |
| `CV_PYTHON` | 가상환경을 만들 파이썬 실행 파일 |
| `CV_FFMPEG` / `CV_CHROME` / `CV_BLENDER` | 각 프로그램 경로를 직접 지정 |
| `CV_GL`, `CV_CHROME_ARGS`, `CV_NO_SANDBOX` | 브라우저 렌더 옵션 |
| `CV_CYCLES_DEVICE=CPU` | Cycles에서 GPU를 쓰지 않음 |
| `CV_FORCE_EEVEE=1` | 리눅스에서도 EEVEE 사용 |
| `CV_PORT` | Three.js 미리보기 포트(기본 5177) |
