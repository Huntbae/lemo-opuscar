/**
 * 샘플 장면 — 종이비행기 (Motion Canvas)
 *
 * 네 엔진이 같은 장면을 그린다. Motion Canvas 판의 특징은 깔끔한 벡터 도형과
 * 가감속(easing)이 살아 있는 매끄러운 움직임이다.
 *
 *     cv render mc paper_plane --draft      (편집기로 보려면: cv preview mc)
 */
import {Circle, CubicBezier, Gradient, Line, Node, Rect, Spline, makeScene2D} from '@motion-canvas/2d';
import {all, createRef, createSignal, easeInOutCubic, easeOutBack, linear, range, waitFor} from '@motion-canvas/core';
import {CV, palette} from '../cv';

export default makeScene2D(function* (view) {
  const W = view.width();
  const H = view.height();
  const d = CV.duration;
  const u = Math.min(W, H * (16 / 9)) / 1280; // 720p 기준 1픽셀
  // 0~1 비율 좌표(왼쪽 위 원점)를 화면 좌표(가운데 원점)로 바꾼다.
  const P = (x: number, y: number): [number, number] => [(x - 0.5) * W, (y - 0.5) * H];

  const progress = createSignal(0); // 비행 진행률 0~1
  const drift = createSignal(0); // 구름 이동
  const flight = createRef<CubicBezier>();
  const plane = createRef<Node>();

  const hill = (base: number, amp: number, freq: number, phase: number) => [
    // 곡선이 화면 가장자리에서 말려 내려가지 않도록 좌우로 넉넉히 넘겨 그린다.
    ...range(19).map(i => P((i - 3) / 12, base + amp * Math.sin(((i - 3) / 12) * freq + phase))),
    P(1.3, 1.3),
    P(-0.3, 1.3),
  ];

  const cloud = (x: number, y: number, r: number) => (
    <Node position={() => [P(x, y)[0] + drift() * W, P(x, y)[1]]}>
      <Rect width={r * 2.5 * u} height={r * 0.7 * u} radius={r * 0.35 * u} y={r * 0.12 * u + 6 * u} fill={palette.cloudShade} />
      <Circle size={r * 1.35 * u} position={[-r * 0.62 * u, -r * 0.18 * u]} fill={palette.cloud} />
      <Circle size={r * 1.8 * u} position={[0, -r * 0.42 * u]} fill={palette.cloud} />
      <Circle size={r * 1.3 * u} position={[r * 0.66 * u, -r * 0.14 * u]} fill={palette.cloud} />
      <Rect width={r * 2.5 * u} height={r * 0.7 * u} radius={r * 0.35 * u} y={r * 0.12 * u} fill={palette.cloud} />
    </Node>
  );

  view.add(
    <>
      <Rect
        width={W}
        height={H}
        fill={
          new Gradient({
            type: 'linear',
            from: [0, -H / 2],
            to: [0, H / 2],
            stops: [
              {offset: 0, color: palette.skyTop},
              {offset: 1, color: palette.skyBottom},
            ],
          })
        }
      />
      <Circle position={P(0.12, 0.17)} size={92 * u} fill={palette.sun} shadowColor={palette.sun} shadowBlur={60 * u} />
      {cloud(0.2, 0.27, 62)}
      {cloud(0.6, 0.17, 78)}
      {cloud(0.86, 0.45, 50)}
      <Spline points={hill(0.7, 0.035, 5.0, 0.6)} closed smoothness={0.4} fill={palette.hillFar} />
      <Spline points={hill(0.82, 0.045, 3.2, 2.4)} closed smoothness={0.4} fill={palette.hillNear} />
      <Spline
        points={[P(0.44, 1.03), P(0.53, 0.95), P(0.45, 0.89), P(0.5, 0.835)]}
        smoothness={0.5}
        stroke={palette.path}
        lineWidth={14 * u}
        lineCap={'round'}
      />
      <CubicBezier
        ref={flight}
        p0={P(0.06, 0.72)}
        p1={P(0.34, 0.98)}
        p2={P(0.5, 0.08)}
        p3={P(0.93, 0.27)}
        stroke={palette.trail}
        lineWidth={5 * u}
        lineDash={[22 * u, 16 * u]}
        lineCap={'round'}
        end={() => Math.max(0, progress() - 0.035)}
      />
      <Node
        ref={plane}
        scale={0}
        position={() => flight().getPointAtPercentage(progress()).position}
        rotation={() => flight().getPointAtPercentage(Math.min(0.999, Math.max(0.001, progress()))).tangent.degrees}
      >
        <Line closed points={[[74 * u, 0], [-40 * u, 0], [-63 * u, 31 * u]]} fill={palette.planeShade} />
        <Line closed points={[[74 * u, 0], [-74 * u, -41 * u], [-40 * u, 0]]} fill={palette.plane} shadowColor={'#00000033'} shadowBlur={12 * u} shadowOffsetY={6 * u} />
      </Node>
    </>,
  );

  // 시간 흐름: 전체 길이 d초에 맞춰 늘어난다.
  yield* all(
    drift(0.012 * d, d, linear),
    (function* () {
      yield* plane().scale(1, 0.4, easeOutBack);
      yield* progress(1, d - 0.8, easeInOutCubic);
      yield* waitFor(0.4);
    })(),
  );
});
