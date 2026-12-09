# 홍보영상 제작 방법론 (`cv promo` 긴 틀)

사업계획서 같은 **근거 문서**와 **현장 영상**을 받아, 2~3분짜리 공정 소개 영상을 만드는 순서를 적는다.
회사가 바뀌어도 순서는 같고, 바뀌는 것은 내용 파일(JSON)과 현장 영상뿐이다.

> 이 저장소에는 **방법과 도구만** 둔다. 회사 이름이 들어간 내용 파일, 계획서, 현장 영상, 완성 영상은 올리지 않는다.
> 예시는 `docs/promo-long.example.json`(가상의 회사)만 쓴다.

## 0. 원칙

| 원칙 | 이유 |
|---|---|
| 화면에 나오는 사실은 근거 문서에 있는 것만 쓴다 | 수치·명칭이 틀리면 영상 전체를 다시 만들어야 한다 |
| 문서 안에서 서로 다른 값은 넣지 않고 확인 사항으로 남긴다 | 어느 쪽이 맞는지 만드는 사람은 알 수 없다 |
| 영상 속 장면이 어떤 공정인지는 "판단"으로 표시한다 | 화면만 보고 붙인 이름은 틀릴 수 있다 |
| 얼굴이 또렷한 구간은 쓰지 않는다 | 초상권 확인이 끝나기 전에는 피하는 것이 안전하다 |
| 길이(구간별 초)를 먼저 굳히고, 글은 그 안에서 고친다 | 길이가 바뀌면 3D 배경판을 다시 뽑아야 한다(6번 참고) |

## 1. 자료 읽기

1. 근거 문서에서 뽑을 것: 회사 소개, 대상 제품, 대상 공정, 도입 전 작업 순서, 문제점, 도입 후 작업 순서와 설비, 적용 로봇, 성과 지표(도입 전·후·개선율), 참여 기관.
2. 현장 영상은 몇 초 간격으로 장면을 뽑아 한 장으로 붙여 본다(시각 표시 포함). 이것으로 쓸 구간을 고른다.

```bash
ffmpeg -i 현장.mp4 -vf "fps=1/3,scale=320:180,drawtext=text='%{pts\:hms}':x=4:y=4:fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.6,tile=6x6" -frames:v 1 장면표.jpg
```

3. 영상이 문서의 공정과 맞는지 먼저 본다. 맞지 않으면(다른 회사·다른 공정) 만들기 전에 확인을 받는다.

## 2. 내용 파일 쓰기

`"sections"` 목록에 구간을 순서대로 적는다. 구간 종류와 쓰임은 아래와 같다.

| 종류 | 쓰임 | 길이 |
|---|---|---|
| `intro` · `closing` | 여는 화면, 닫는 화면(3D 라인이 배경으로 흐리게 보인다) | `dur` |
| `cards` | 회사 소개, 사업 개요(카드 2~4장) | 자막 길이에 맞춰 자동 |
| `footage` | 현장 영상 창 + 왼쪽 문구. `clips`마다 `file`·`start`·`dur`·`label`·`caption` | 영상 구간 길이의 합 |
| `list` | 문제점, 기대 효과 | 자동 |
| `flow` | 공정 흐름(3D 라인 전체 + 단계 카드) | 자동 |
| `tour` | 3D 라인을 공정 순서대로 따라가며 설명. 단계마다 `focus`(설비 이름)·`title`·`desc`·`point`·`caption`·`dur` | 5초 + 단계 길이의 합 |
| `compare` | 도입 전·후 비교표 | 자동 |
| `kpi` | 성과 지표(숫자 세기) | `dur` |

자막(`caption`)이 곧 낭독 원고다. 문자열 하나 또는 문장 목록으로 적는다.

- **한 구간에 두 문장**을 기본으로 한다. 한 문장만 두면 말 없는 시간이 3초 넘게 생긴다.
- 낭독 속도는 1초에 약 6.4자(공백 포함)다. 6.5초짜리 단계에는 두 문장 합쳐 **37자 안팎**이 들어간다.
- 숫자·영문은 `"pronounce": {"13kg": "십삼 킬로그램"}`처럼 읽는 법을 적는다. 화면 자막은 그대로, 낭독만 바뀐다.
- 지표 구간의 낭독은 반올림("약 96%")해도 되지만 화면 숫자는 문서 값 그대로 둔다.

### 3D 라인 모형 고르기

내용 파일 맨 위에 `"line"`을 적는다. `tour` 단계의 `focus`에는 그 모형의 설비 이름을 쓴다.

| `line` | 모형 | `focus`에 쓸 이름 |
|---|---|---|
| `inspect` (기본) | 호퍼 → 볼 피더 → 컨베이어 → 비전·레이저 검사 → 협동로봇 적재 | `hopper` `feeder` `vision` `laser` `sort` `robot` `pallet` `panel` |
| `assembly` | 지그 컨베이어 + 협동로봇 2대(융착·체결) 조립 셀, 양 끝에서 작업자가 넣고 꺼냄 | `load` `convey` `weld` `screw` `unload` `pack` `panel` |
| `weld` | 산업용 로봇 용접 라인: 용접 셀 5곳 + 언로딩·팔레트 적재. `"line_renewed"`에 적은 셀의 로봇에 파란 띠 | `main` `spot` `stud` `respot` `final` `pallet` `panel` |

새 모형은 `tools/promo_build.py`의 라인 모형 부분에 상자·원기둥·공(`box`·`cyl`·`sph`)으로 설비를 쌓고, 설비마다 `STATIONS`에 안내선이 가리킬 점과 카메라 자리를 적으면 된다. 움직임은 묶음(`groups`)으로 준다: `spin`·`sway`(`yaw0`로 팔이 향할 방향)·`convey`·`slide`·`blink`·`fill`.

## 3. 시험 장면으로 먼저 본다

전체를 렌더하기 전에 구간별로 한 장씩 뽑아 글 넘침, 표식 위치, 모형 배치를 확인한다.

```bash
python tools/promo_build.py 내용.json --font 본문.ttf --font-bold 굵은.ttf --out spec.json   # 구간별 길이를 찍어 준다
cd engines/python
CV_PROMO_SPEC=../../spec.json CV_DURATION=<전체 초> CV_FPS=24 CV_FONT_PATH=본문.ttf CV_FONT_BOLD_PATH=굵은.ttf \
  CV_STILL_T=77 CV_OUT=still_77.png PYTHONPATH=. .venv/bin/python scenes/promo.py
```

## 4. 본 렌더 (Python, 나눠서)

긴 영상은 구간을 나눠 렌더하고 마지막에 잇는다. 한 번에 오래 돌릴 수 없는 환경에서도 끊기지 않는다.

```bash
cv promo 내용.json --only python --jobs 4 --frames 0:1700
cv promo 내용.json --only python --jobs 4 --frames 1700:3974
cv promo 내용.json --only python --join        # 이어 붙이고 현장 영상을 창 자리에 얹는다
```

## 5. 3D 구간을 Blender 배경판으로 (실사풍)

3D가 보이는 프레임만 Blender로 뽑아 두고(`plate_00000.jpg` …), Python 렌더가 그 위에 글·표식·설명 판을 얹는다. 카메라는 설계도의 열쇠 장면을 두 엔진이 똑같이 따른다.

```bash
cv promo 내용.json --only python --real3d                 # Blender를 바로 부를 수 있을 때
cv promo 내용.json --only python --plates <배경판 폴더>    # 미리 뽑아 둔 배경판을 쓸 때
```

- 시험 장면부터 본다: `CV_PLATE_STILLS="3,65,77"` 로 그 시각만 뽑는다. 밝기·조명은 `CV_PLATE_EXPOSURE`·`CV_PLATE_AREA`(천장 조명 한 등의 밝기)·`CV_PLATE_WORLD`·`CV_PLATE_SUN`·`CV_PLATE_ARC`(용접 불빛)으로 고친다. 표본 수는 `CV_PLATE_SAMPLES`, 초점 흐림은 `CV_PLATE_DOF=0`으로 끈다.
- **구체적인 설비 모형(실사화)**: 설계도 `line3d.props`에 설비의 종류와 자리가 적혀 있으면, Blender는 그 자리의 단순 도형을 건너뛰고 구체적인 모형을 세운다. 지금 있는 종류는 `robot6`(6축 로봇: 받침·선회축·어깨·팔꿈치·손목을 엮고, 공구 끝이 판에 닿도록 프레임마다 자세를 푼다. 공구는 spot·stud·co2·grip), `weldjig`(각관 틀·클램프·프레스 판), `fence`(기둥과 철망), `cabinet`(제어반), `cobot`(협동로봇: 집어 옮기기 pick · 눌러 작업하기 press, 공구는 vacuum·horn·screw), `conveyor`(옆 틀·벨트·롤러·다리·구동부), `hopper`(좁아지는 통과 올림 벨트), `bowlfeeder`(스테인리스 통과 구동부)이다. 파란 상자와 팔레트는 색과 크기를 보고 속이 빈 상자·발 달린 팔레트로 저절로 바뀐다. 공장 건물(패널 벽·기둥·높은 창·트러스·천장 조명·적재 선반·케이블 트레이·바닥 표시)은 모든 라인 모형에 함께 들어간다. 다른 엔진(Python·Three.js)은 `props`를 무시하고 도형을 그대로 그리므로 설계도 하나로 두 가지 그림이 나온다. `CV_PLATE_DETAIL=0`이면 예전처럼 도형만 그린다.
- 새 설비 종류를 더하려면: ① `tools/promo_build.py`의 라인 모형에서 도형 묶음에 `tag(도형들, "이름")`을 붙이고 `PROPS`에 `dict(id="이름", kind="종류", …)`를 넣는다. ② `engines/blender/scenes/promo_line.py`에 `build_종류(p)`를 쓰고 `BUILDERS`에 올린다. 카메라·시간표는 건드리지 않으므로 글과 표식은 그대로 맞는다.
- 지붕판은 두지 않는다. 전체 장면의 카메라가 트러스보다 높이 있기 때문이다. 카메라와 라인 사이에는 천장 구조물을 걸지 않는다(앞줄 조명은 빛만 낸다).
- 작업 셸이 Blender를 직접 띄울 수 없는 환경(예: 가상 머신에서 작업하고 Blender는 바깥 컴퓨터에 있을 때)에서는 Blender에서 `tools/plate_queue.py`를 **한 번만** 실행해 둔다. 그 뒤로는 `out/bp/queue/`에 작업 파일(`*.job.json`)을 놓기만 하면 차례로 렌더된다.

```json
{"frames_dir": "<킷>/out/plates/main",
 "env": {"CV_WIDTH": 1280, "CV_HEIGHT": 720, "CV_FPS": 24, "CV_DURATION": 165.6,
         "CV_PROMO_SPEC": "<킷>/out/bp/spec.json", "CV_PLATE_EXPOSURE": -0.45}}
```

## 6. 고칠 때: 배경판을 다시 뽑아야 하는가

| 고친 것 | 배경판 |
|---|---|
| 자막·설명 판 글만 바꿈(구간 길이 그대로) | **그대로 쓴다** |
| `dur`가 적힌 구간(`tour` 단계, `kpi`, `intro`, `closing`)의 자막을 늘리거나 줄임 | 그대로 쓴다 |
| 3D 구간 앞쪽 구간의 길이가 바뀜 | 다시 뽑는다(프레임 번호가 밀린다) |
| `tour` 단계 길이, 라인 모형, 카메라를 바꿈 | 다시 뽑는다 |

고친 뒤 새 설계도와 예전 설계도의 `sections`·`view3d`·`line3d`·`clips`가 같으면 배경판을 그대로 써도 된다.

## 7. 소리

```bash
python tools/promo_voice.py spec.json --engine supertonic --voice M1 --out 음성폴더   # 문장마다 001.wav …
python tools/bgm_synth.py --style calm --dur 170 --out bgm.wav
python tools/promo_audio.py spec.json --video 무음.mp4 --voices 음성폴더 --bgm bgm.wav --gap 0.45 --out 완성.mp4
```

- 음성은 **문장 단위**로 만들고, 배치할 때 자막이 뜬 0.3초 뒤에 시작하게 놓는다. 문장 사이에는 최소 0.45초를 둔다.
- 배치 결과의 `sped_up`·`overrun`이 비어 있어야 한다. 비어 있지 않으면 글을 줄인다(속도를 올려 맞추지 않는다).
- `supertonic`은 기기 안에서 돌아 원고가 밖으로 나가지 않는다. `edge`는 원고를 외부 서버로 보낸다. 대외비 자료에는 기기 안 엔진을 쓴다.
- 음성 모델·배경음악의 상업 이용 조건은 납품 전에 따로 확인한다.

## 8. 점검 목록

- [ ] 지표 숫자(도입 전·후·개선율)를 근거 문서와 다시 대조했다
- [ ] 시점 30곳 이상을 뽑아 자막 넘침, 표식·안내선 위치, 영상 구간과 자막의 짝을 눈으로 봤다
- [ ] 음성을 음성 인식으로 받아 적어 원고와 대조했다(일치도가 낮은 문장은 글을 바꿔 다시 만든다)
- [ ] 속도를 올린 문장, 넘친 문장이 없다
- [ ] 음량이 -16 LUFS 안팎이다
- [ ] 글꼴이 지정 글꼴 하나로만 나왔다
- [ ] 얼굴이 또렷한 장면, 다른 회사 표지가 보이는 장면이 없다
- [ ] 판단으로 붙인 이름과 문서에서 엇갈린 값을 확인 사항으로 따로 적었다
- [ ] 사람이 직접 들어 봐야 하는 것(음색·억양·배경음악)을 전달했다
