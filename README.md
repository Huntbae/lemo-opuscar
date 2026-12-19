# motion-graphic-director

코드로 렌더하는 모션그래픽을 기획·연출·제작·검수하는 Claude 스킬입니다.
Opus 5.5로 만든 코드 렌더 모션그래픽 **229건**(Abocado AI 갤러리의 Motion graphics 전체)을 분석해,
잘된 브리프들이 공통으로 가진 뼈대를 9칸 브리프·제작 규칙·검수 절차·렌더 스크립트로 정리했습니다.

> 이 킷은 `Huntbae/lemo-opuscar` 저장소의 `motion-graphic-director` 브랜치에 있습니다(포크 본문과는 별개의 내용입니다).

## 한눈에 보는 분석 결과

| 항목 | 결과 |
|---|---|
| 길이 | 15초 이하 54 · 16~30초 71 · 31~60초 79 · 61~120초 18 · 120초 초과 7 |
| 화면비 | 가로 171 · 세로 42 · 정사각 16 |
| 기술 태그 | canvas 142 · svg 124 · gsap 64 · css 47 · threejs 24 · shader 19 |
| 언급된 도구 | Remotion 67 · HyperFrames 14 · ffmpeg 15 · Playwright 12 |
| 프롬프트 공개 | 156건(중앙값 201자). 300자 이하 97건, 1,500자 이상 21건 |

짧은 요청이 주류이지만, 긴 브리프들은 서로 모르는 사람들이 썼는데도 같은 다섯 가지를 요구합니다.

1. 모든 움직임을 시간의 함수로 계산할 것(`seek(t)`, 타이머·CSS 전환 금지)
2. 박자 격자에 맞출 것(120 BPM, 한 마디 2초, 박마다 사건)
3. 다음 장면이 앞 장면의 물체에서 나올 것(이유 없는 페이드 금지)
4. 쓰지 않을 효과를 미리 정할 것(입자·글로우·튀는 이징·템플릿 느낌)
5. 렌더한 그림을 직접 보고 고칠 것(박마다 스틸, 접촉 인화지)

자세한 수치와 한계는 [`analysis-229.md`](skill/motion-graphic-director/references/analysis-229.md),
229건 전체 색인은 [`index-229.md`](skill/motion-graphic-director/references/index-229.md)에 있습니다.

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
렌더에 필요한 프로그램(Node·ffmpeg·Python·Playwright)이 있는지 점검해 알려 줍니다. 여러 번 실행해도 안전합니다.

저장소에서 직접 설치하려면:

```bash
git clone -b motion-graphic-director https://github.com/Huntbae/lemo-opuscar.git ~/motion-graphic-director-kit
cd ~/motion-graphic-director-kit && ./install.sh            # 개인 스킬로 설치
./install.sh --project                                       # 현재 프로젝트의 .claude/skills 에 설치
./install.sh --test                                          # 설치 후 8초 예제를 끝까지 렌더해 본다
```

Windows(PowerShell):

```powershell
git clone -b motion-graphic-director https://github.com/Huntbae/lemo-opuscar.git $HOME\motion-graphic-director-kit
powershell -ExecutionPolicy Bypass -File $HOME\motion-graphic-director-kit\install.ps1
```

### 3. 다른 AI 도구

스킬을 설치할 수 없는 도구에서는 [`brief-templates.md`](skill/motion-graphic-director/references/brief-templates.md)의 틀을 채워 프롬프트로 붙여 넣습니다.
틀 여섯 가지: 범용 15초, 제품 런칭 30초, 한 도형 UI 모션, 키네틱 타이포, 데이터 설명, 가사·음악 동기화.

## 들어 있는 것

```
skill/motion-graphic-director/
├── SKILL.md                  작업 순서: 요청 읽기 → 한 번에 묻기 → 브리프 9칸 → 엔진 → 제작 → 검수 → 납품
├── references/
│   ├── brief-templates.md    브리프 틀 여섯 가지와 수정 지시 문장
│   ├── craft-rules.md        박자·전환·이징·색·글자·소리·루프의 수치와 금지 목록
│   ├── pipelines.md          엔진 고르기(HTML seek / Remotion / HyperFrames / Three.js / Python), 렌더·소리
│   ├── qa-checklist.md       스틸·움직임·파일 검수
│   ├── archetypes.md         요청 형태 열 가지와 사례 번호
│   ├── analysis-229.md       분석 수치, 발견, 한계
│   └── index-229.md          229건 색인(작성자·길이·화면비·기술·형태·링크)
├── scripts/
│   ├── render.cjs            seek(t) 페이지를 프레임·스틸로 찍기(Playwright)
│   ├── encode.sh             프레임 → MP4(부분 프레임 평균 모션블러, 소리 합치기, 음량 맞춤)
│   ├── contact_sheet.sh      스틸 → 접촉 인화지
│   └── score.py              박자 격자에 맞춘 배경음 합성(표준 라이브러리만)
└── assets/starter/index.html 8초 루프 예제(도형 하나가 선 → 버튼 → 원 → 카드로)
tools/build_index.py          원본 데이터에서 색인과 통계를 다시 만드는 스크립트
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
```

필요한 것: Node 18+, `playwright`, ffmpeg, Python 3. 2코어 환경에서 8초·60fps·부분 프레임 4장(1,920장) 렌더에 약 90초가 걸렸습니다.

## 알아 둘 점

- 분석 대상은 X에서 화제가 된 성공 사례입니다. 같은 프롬프트로 실패한 결과는 자료에 없습니다.
- 229건 가운데 73건은 프롬프트가 공개되지 않아 게시글 본문만 읽었습니다.
- 프롬프트 형태 분류는 정규식과 직접 읽은 보정을 합친 근사입니다.
- 영상 229개를 모두 시청해 품질을 평가한 것이 아니라, 프롬프트와 본문을 읽고 정리한 것입니다.
- 이 저장소에는 원문 프롬프트를 싣지 않았습니다. 원문은 색인의 링크에서 봅니다.

## 출처

- 갤러리: Abocado AI, MCP › Motion graphic (2026-12-20 확인)
- 데이터: Skillry · [`yihui-dev/awesome-opus5-5-videos`](https://github.com/yihui-dev/awesome-opus5-5-videos) (MIT)
- 각 영상과 프롬프트의 권리는 원 작성자에게 있습니다. 자세한 표기는 [`NOTICE.md`](NOTICE.md)를 봅니다.
