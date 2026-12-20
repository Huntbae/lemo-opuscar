# motion-graphic-director

코드로 렌더하는 모션그래픽을 기획·연출·제작·검수하는 Claude 스킬입니다.
Opus 5.5로 만든 코드 렌더 영상 **703건**(모션 369 · 해설 116 · 3D 117 · 인터랙티브 101)을 분석해, 잘된 브리프들이 공통으로 가진 뼈대를
9칸 브리프·제작 규칙·검수 절차·렌더 스크립트로 정리했습니다.

- 모션 1~229번: Abocado AI 갤러리의 Motion graphics 전체
- 모션 230~369번: 같은 원본 저장소에 있지만 갤러리에는 없는 140건
- 해설 E1~E116, 3D T1~T117, 인터랙티브 I1~I101: 같은 원본 저장소의 나머지 세 분류(3판에서 추가)

> 이 킷은 `Huntbae/lemo-opuscar` 저장소의 `motion-graphic-director` 브랜치에 있습니다(포크 본문과는 별개의 내용입니다).

## 한눈에 보는 분석 결과

| 항목 | 결과 |
|---|---|
| 프롬프트 | 287건에 프롬프트가 있음(중앙값 198자). 300자 이하 197건, 1,500자 이상 29건 |
| 가장 흔한 형태 | 제품·런칭 요청 82 · 쇼릴 한 줄 50 · 자유 위임 한 줄 50 · 서술형 연출 지시 31 |
| 구획형 디렉터 브리프 | 19건(갤러리 9건 + 추가 10건) |
| 언급된 도구 | Remotion 74 · ffmpeg 29 · Python 27 · Playwright 22 · HyperFrames 15 |
| 길이(갤러리 229건) | 15초 이하 54 · 16~30초 71 · 31~60초 79 · 61~120초 18 · 120초 초과 7 |
| 화면비(갤러리 229건) | 가로 171 · 세로 42 · 정사각 16 |

짧은 요청이 주류이지만, 긴 브리프들은 서로 모르는 사람들이 썼는데도 같은 여섯 가지를 요구합니다.

1. 형용사 대신 숫자로 적을 것(색은 hex, 시간은 초, 움직임은 정착 시간)
2. 모든 움직임을 시간의 함수로 계산할 것(`seek(t)`, 타이머·CSS 전환 금지)
3. 박자 격자에 맞추되 핵심 타격만 박에 둘 것(120 BPM, 한 마디 2초)
4. 다음 장면이 앞 장면의 물체에서 나올 것(이유 없는 페이드 금지)
5. 쓰지 않을 효과를 미리 정할 것(입자·글로우·튀는 이징·템플릿 느낌)
6. 렌더한 그림을 직접 보고 고칠 것(박마다 스틸, 접촉 인화지, 기계 관문)

나머지 세 분류 334건에서는 세 가지가 더 또렷했습니다.

7. 만든 쪽이 검수하지 않을 것(제작 과정을 보지 않은 검수자, 시각이 붙은 문제 목록, 회차 장부)
8. 통과 기준을 숫자로 적을 것(멈춘 화면의 합, 첫 프레임, 안전 여백, 음량과 피크)
9. 만들기 전에 근거 파일을 만들 것(화면의 숫자·이름·치수는 출처가 있는 한 파일에서만)

자세한 수치와 한계는 [`analysis-369.md`](skill/motion-graphic-director/references/analysis-369.md),
369건 전체 색인은 [`index-369.md`](skill/motion-graphic-director/references/index-369.md),
해설·3D·인터랙티브의 규칙과 틀은 [`beyond-motion.md`](skill/motion-graphic-director/references/beyond-motion.md),
그 334건의 색인은 [`index-334.md`](skill/motion-graphic-director/references/index-334.md)에 있습니다.

## 어디서나 쓰는 세 가지 방법

### 1. Claude 앱(웹·데스크톱·모바일)

[`dist/motion-graphic-director.skill`](dist/motion-graphic-director.skill) 파일을 내려받아 Claude의 스킬 관리 화면에서 올립니다.
계정에 저장되면 어느 기기의 대화에서든 "모션그래픽 만들어 줘", "런칭 영상 프롬프트 써 줘"라고 하면 스킬이 쓰입니다.
(조직 설정에 따라 스킬 저장이 제한될 수 있습니다.)

### 2. Claude Code(맥·리눅스, 한 줄 설치)

```bash
curl -fsSL https://raw.githubusercontent.com/Huntbae/lemo-opuscar/motion-graphic-director/get.sh -o /tmp/mgd-get.sh && bash /tmp/mgd-get.sh
```

킷을 `~/motion-graphic-director-kit`에 받고 스킬을 `~/.claude/skills/motion-graphic-director`에 설치한 뒤,
렌더에 필요한 프로그램(Node·ffmpeg·Python·Playwright)이 있는지 점검해 알려 줍니다. 여러 번 실행해도 안전하며, 다시 실행하면 최신판으로 갱신됩니다.

저장소에서 직접 설치하려면:

```bash
git clone -b motion-graphic-director https://github.com/Huntbae/lemo-opuscar.git ~/motion-graphic-director-kit
cd ~/motion-graphic-director-kit && ./install.sh            # 개인 스킬로 설치
./install.sh --project                                       # 현재 프로젝트의 .claude/skills 에 설치
./install.sh --test                                          # 설치 후 8초 예제를 끝까지 렌더하고 검사한다
```

Windows(PowerShell):

```powershell
git clone -b motion-graphic-director https://github.com/Huntbae/lemo-opuscar.git $HOME\motion-graphic-director-kit
powershell -ExecutionPolicy Bypass -File $HOME\motion-graphic-director-kit\install.ps1
```

### 3. 다른 AI 도구

스킬을 설치할 수 없는 도구에서는 [`brief-templates.md`](skill/motion-graphic-director/references/brief-templates.md)의 틀을 채워 프롬프트로 붙여 넣습니다.
틀 여덟 가지: 범용 15초, 제품 런칭 30초, 한 도형 UI 모션, 키네틱 타이포, 데이터 설명, 가사·음악 동기화, 내레이션 브랜드 필름, 세로 15초 사용 설명.

## 들어 있는 것

```
skill/motion-graphic-director/
├── SKILL.md                  작업 순서: 요청 읽기 → 한 번에 묻기 → 브리프 9칸 → 엔진 → 제작 → 검수 → 납품
├── references/
│   ├── brief-templates.md    브리프 틀 여덟 가지, 큰 작업을 시작하는 순서, 수정 지시 문장
│   ├── craft-rules.md        숫자로 쓰는 법, 박자·전환·이징·카메라·색·글자·소리·루프의 수치와 금지 목록
│   ├── pipelines.md          엔진 고르기(HTML seek / Remotion / HyperFrames / Three.js / Python), 렌더·소리
│   ├── qa-checklist.md       기계 관문·스틸·움직임·파일 검수
│   ├── archetypes.md         요청 형태 열 가지와 사례 번호
│   ├── analysis-369.md       분석 수치, 발견, 한계
│   ├── index-369.md          369건 색인(작성자·길이·화면비·기술·형태·링크)
│   ├── beyond-motion.md      해설·3D·인터랙티브에서 달라지는 점, 검수 분리, 브리프 틀 T9~T12
│   └── index-334.md          해설·3D·인터랙티브 334건 색인(작성자·기술·유형·링크)
├── scripts/
│   ├── render.cjs            seek(t) 페이지를 프레임·스틸로 찍기(Playwright), 스크립트 오류 보고, 안전 여백 점검(--safe)
│   ├── encode.sh             프레임 → MP4(부분 프레임 평균 모션블러, 소리 합치기, 두 번에 걸친 음량 맞춤과 실제 값 보고)
│   ├── contact_sheet.sh      스틸 → 접촉 인화지
│   ├── score.py              박자 격자에 맞춘 배경음 합성(표준 라이브러리만)
│   └── qa_scan.py            완성 MP4의 기계 관문(길이·프레임 수·한 프레임 튐·긴 멈춤·멈춤 합계·첫 프레임·루프 이음매)
└── assets/
    ├── starter/index.html    8초 루프 예제(도형 하나가 선 → 버튼 → 원 → 카드로)
    └── helpers/photo-type.js 실물 사진을 도형 창에 넣기, 초점 맞추기, 마스크 선에서 올라오는 글줄
tools/build_index.py          원본 데이터에서 369건 색인과 통계를 다시 만드는 스크립트
tools/build_index_334.py      해설·3D·인터랙티브 334건 색인을 다시 만드는 스크립트
tools/split_to_repo.sh        이 킷을 전용 저장소로 옮기는 스크립트(주소를 함께 고친다)
dist/motion-graphic-director.skill   Claude 앱에 올리는 패키지
```

## 직접 돌려 보기

```bash
S=skill/motion-graphic-director/scripts
cp -r skill/motion-graphic-director/assets/starter film
node $S/render.cjs film/index.html --stills beats --out film/stills && bash $S/contact_sheet.sh film/stills film/contact.jpg
python3 $S/score.py --bpm 120 --seconds 8 --out film/score.wav --hits 2,4,5,7
node $S/render.cjs film/index.html --out film/frames --sub 4
bash $S/encode.sh film/frames film/out.mp4 --audio film/score.wav --lufs -14
python3 $S/qa_scan.py film/out.mp4 --seconds 8 --fps 60 --loop
```

필요한 것: Node 18+, `playwright`, ffmpeg, Python 3. 2코어 환경에서 8초·60fps·부분 프레임 4장(1,920장) 렌더에 약 90초가 걸렸습니다.

## 바뀐 점

- **3판(2026-12-20)**: 같은 저장소의 해설 116건·3D 117건·인터랙티브 101건을 읽고 `beyond-motion.md`(달라지는 점, 검수를 따로 두는 방법, 브리프 틀 4종)와 `index-334.md`를 더했습니다. 이 스킬로 15초 제품 런칭 영상을 끝까지 만들어 본 시험에서 나온 것도 반영했습니다: `render.cjs`가 `window.ready`를 기다리고 `--safe`로 안전 여백을 점검합니다. `encode.sh`는 음량을 두 번에 걸쳐 맞추고 실제 값을 알려 줍니다. `score.py`는 피크를 부드럽게 눌렀고, `qa_scan.py`에 멈춤 합계와 첫 프레임 관문이 생겼습니다. 사진·글줄 도우미(`assets/helpers/photo-type.js`)와 `craft-rules.md` 14절이 새로 들어갔습니다.
- **2판(2026-12-20)**: 분석 범위를 갤러리 229건에서 원본 저장소의 369건으로 넓혔습니다. 추가 140건에서 나온 규칙(형용사 대신 숫자, 멈추지 않는 화면, 핵심 타격만 박에, 기계 관문 등)을 반영하고, 브리프 틀 2종과 `qa_scan.py`를 더했습니다. 색인과 분석 파일 이름이 `index-369.md`, `analysis-369.md`로 바뀌었습니다.
- **1판(2026-12-20)**: 갤러리 229건 분석.

## 알아 둘 점

- 분석 대상은 X에서 화제가 된 성공 사례입니다. 같은 프롬프트로 실패한 결과는 자료에 없습니다.
- 369건 가운데 81건은 프롬프트가 공개되지 않아 게시글 본문만 읽었습니다.
- 추가 140건은 길이·화면비·기술 태그가 없고, 원본 데이터에서 프롬프트가 중간에 잘린 건이 많습니다.
- 프롬프트 형태 분류와 언급 건수는 정규식과 직접 읽은 보정을 합친 근사입니다.
- 영상을 모두 시청해 품질을 평가한 것이 아니라, 프롬프트와 본문을 읽고 정리한 것입니다.
- 334건의 유형 분류는 키워드로만 붙였고 손으로 고치지 않았습니다. 틀린 행이 있습니다. 334건 가운데 125건은 프롬프트가 공개되지 않았습니다.
- 인터랙티브의 약 60%는 게임입니다. 게임 제작은 이 스킬의 범위 밖입니다.
- 실전 시험은 한 편(15초 제품 런칭 영상)뿐입니다. 해설 영상과 3D는 이 스킬로 끝까지 만들어 보지 않았습니다.
- 8초 예제는 규약을 보여 주는 용도입니다. 박 사이에 멈춰 있는 시간이 전체의 약 70%라서 속도의 본보기는 아닙니다.
- 이 저장소에는 원문 프롬프트를 싣지 않았습니다. 원문은 색인의 링크에서 봅니다.

## 출처

- 갤러리: Abocado AI, MCP › Motion graphic (2026-12-20 확인)
- 데이터: Skillry · [`yihui-dev/awesome-opus5-5-videos`](https://github.com/yihui-dev/awesome-opus5-5-videos) (MIT)
- 각 영상과 프롬프트의 권리는 원 작성자에게 있습니다. 자세한 표기는 [`NOTICE.md`](NOTICE.md)를 봅니다.
