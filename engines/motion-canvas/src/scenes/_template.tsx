/**
 * 새 장면 틀 (Motion Canvas) — `cv new mc <이름>` 으로 복사된다.
 *
 *     cv render mc <이름> --draft
 */
import {Circle, Rect, makeScene2D} from '@motion-canvas/2d';
import {all, createRef, easeInOutCubic, easeOutElastic, waitFor} from '@motion-canvas/core';
import {CV, palette} from '../cv';

export default makeScene2D(function* (view) {
  const W = view.width();
  const H = view.height();
  const u = Math.min(W, H * (16 / 9)) / 1280; // 720p 기준 1픽셀
  const ball = createRef<Circle>();
  const bar = createRef<Rect>();

  view.add(
    <>
      <Rect width={W} height={H} fill={palette.skyBottom} />
      <Rect ref={bar} width={0} height={12 * u} radius={6 * u} fill={palette.ink} />
      <Circle ref={ball} size={0} y={-80 * u} fill={palette.trail} />
      {/* 글자를 쓰려면 `cv font <글꼴 파일>` 지정 후: <Txt fontFamily={fontFamily()} text="제목" /> */}
    </>,
  );

  yield* waitFor(0.3);
  yield* all(bar().width(W * 0.7, 1, easeInOutCubic), ball().size(90 * u, 1, easeOutElastic));
  // CV.duration(초)에 맞춰 남은 시간을 채운다.
  yield* waitFor(Math.max(0, CV.duration - 1.3));
});
