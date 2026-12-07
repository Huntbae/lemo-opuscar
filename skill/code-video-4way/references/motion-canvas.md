# Motion Canvas 엔진 — 깔끔한 벡터 2D

위치: `engines/motion-canvas/` · 장면: `src/scenes/<이름>.tsx` · 버전: Motion Canvas 3.17 + Vite 5

## 기본 꼴

```tsx
import {Circle, Rect, makeScene2D} from '@motion-canvas/2d';
import {all, createRef, easeInOutCubic, waitFor} from '@motion-canvas/core';
import {CV, palette} from '../cv';

export default makeScene2D(function* (view) {
  const W = view.width(), H = view.height();
  const u = Math.min(W, H * (16 / 9)) / 1280;     // 720p 기준 1픽셀
  const ball = createRef<Circle>();

  view.add(<Circle ref={ball} size={80 * u} fill={palette.trail} />);

  yield* ball().position.x(300 * u, 1, easeInOutCubic);   // 1초 동안 이동
  yield* waitFor(CV.duration - 1);                         // 남은 시간 채우기
});
```

- 장면은 제너레이터 함수다. `yield*` 한 줄이 "이만큼의 시간 동안 이 변화"다. 영상 길이는 `yield*`의 합이다.
- 좌표 원점은 **화면 가운데**, y는 아래로 증가. 크기는 픽셀이므로 `u`를 곱해 해상도에 따라 늘린다.
- `CV.duration`(초)은 `cv render --duration`이 넘긴 값이다. 전체 길이를 여기에 맞춘다.

## 자주 쓰는 것 (샘플에서 동작 확인)

- 도형: `Rect, Circle, Line, Spline, CubicBezier, Node` (+ 글자 `Txt`, 배치 `Layout`)
- 참조: `const r = createRef<Rect>()` → `<Rect ref={r} />` → `r().fill('#f00', 0.5)`
- 신호: `const p = createSignal(0)` → 속성에 `() => p() * 100` 처럼 함수로 넘기면 값이 따라 움직인다 → `yield* p(1, 2)`
- 동시에: `yield* all(a, b)` · 차례로: 그냥 `yield*`를 이어 쓴다 · 기다림: `waitFor(초)`
- 가감속: `easeInOutCubic, easeOutBack, easeOutElastic, linear` 등(`@motion-canvas/core`)
- 곡선 따라가기: `curve().getPointAtPercentage(0~1)` → `{position, tangent}`. `tangent.degrees`로 방향을 얻는다
- 선이 그려지는 효과: 곡선의 `end={() => p()}` · 점선: `lineDash={[길이, 간격]}`
- 그라디언트: `fill={new Gradient({type:'linear', from, to, stops:[{offset, color}]})}`

## 글자

```tsx
import {Txt} from '@motion-canvas/2d';
import {fontFamily} from '../cv';
<Txt fontFamily={fontFamily()} fontSize={48 * u} fill={palette.ink} text="제목" />
```
`fontFamily()`는 `cv font`로 지정한 글꼴 이름을 돌려주고, 없으면 오류를 낸다.

## 렌더 방식

`cv render mc`는 Vite 서버를 띄우고 브라우저(화면 없음)로 `render.html`을 열어 Motion Canvas의 `Renderer`로
PNG 묶음을 받은 뒤 ffmpeg로 MP4를 만든다. 사람이 직접 보며 다듬을 때는 `cv preview mc <장면>` → 편집기(기본 9000번 포트).

## 주의

- 장면 파일은 `export default makeScene2D(...)` 하나만 내보낸다. 파일명이 곧 장면 이름이다.
- `src/project.meta`, `src/scenes/*.meta`는 편집기가 만드는 설정 파일이다(git 제외). 지워도 다시 생긴다.
- 닫힌 `Spline`을 화면 가장자리에 딱 맞추면 모서리가 둥글게 말린다. 화면 밖으로 넉넉히 넘겨 그린다.
- 프레임 수가 `duration × fps`보다 한두 장 많을 수 있다(구간 길이의 반올림). 길이가 정확해야 하면 `waitFor`를 줄인다.
- 대량 생산: 장면 파일은 그대로 두고 바뀌는 값(제목·수치)만 JSON으로 빼서 `import data from './data.json'`으로 읽는다.
