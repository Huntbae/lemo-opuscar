/**
 * 홍보영상 틀 (Motion Canvas) — 설계도(promo.spec.json)를 깔끔한 벡터 도형과 부드러운 가감속으로 재생한다.
 *
 * 설계도는 `cv promo <내용.json>` 이 만든다. 회사가 바뀌어도 이 파일은 그대로 두고 내용 파일만 바꾼다.
 * 현장 영상은 여기서 그리지 않는다. 영상 창의 틀만 그리고, 실제 영상은 cv promo가 나중에 그 자리에 얹는다.
 *
 *     cv promo 내용.json --only mc          (편집기로 보기: cv preview mc promo)
 */
import {Circle, Gradient, Line, Node, Rect, Txt, makeScene2D} from '@motion-canvas/2d';
import {createSignal, linear} from '@motion-canvas/core';
import {fontFamily} from '../cv';
import spec from './promo.spec.json';

const S = spec as any;
const clamp01 = (u: number) => Math.max(0, Math.min(1, u));
const outCubic = (u: number) => 1 - Math.pow(1 - u, 3);
const outBack = (u: number) => 1 + 2.70158 * Math.pow(u - 1, 3) + 1.70158 * Math.pow(u - 1, 2);

export default makeScene2D(function* (view) {
  const W = view.width();
  const H = view.height();
  const u = H / 720; // 720p 기준 1픽셀
  const time = createSignal(0);
  const X = (x: number) => (x - 0.5) * W; // 화면 비율(왼쪽 위 원점) → 화면 좌표(가운데 원점)
  const Y = (y: number) => (y - 0.5) * H;

  view.add(
    <Rect
      width={W}
      height={H}
      fill={new Gradient({type: 'linear', from: [0, -H / 2], to: [0, H / 2], stops: [{offset: 0, color: '#FFFFFF'}, {offset: 1, color: S.colors.bg}]})}
    />,
  );

  // ---- 라인 모형의 옆모습(3D 엔진이 쓰는 부품 목록을 옆에서 본 그림). 뒤에 있는 것부터 그린다.
  const SV = S.side_view;
  const L3 = S.line3d;
  const groups: Record<string, any> = Object.fromEntries(L3.groups.map((g: any) => [g.name, g]));
  const m = W / SV.span; // 모형 1단위의 픽셀 수
  const groundY = Y(SV.center_y) + 1.3 * m;
  const sideAlpha = () => {
    const t = time();
    for (const sec of S.sections) {
      if (t >= sec.t0 && t < sec.t1 && SV.show[sec.name] !== undefined) {
        return SV.show[sec.name] * Math.min(clamp01((t - sec.t0) / 0.5), clamp01((sec.t1 - t) / 0.4));
      }
    }
    return 0;
  };
  const side = new Node({opacity: sideAlpha});
  side.add(new Rect({x: 0.2 * m, y: groundY + 0.05 * m, width: 16.4 * m, height: 0.1 * m, radius: 0.05 * m, fill: '#C9D1DC'}));
  const placed = (part: any) => {
    const g = groups[part.g];
    let [x, y, z] = part.pos as number[];
    if (g) {
      let [px, py, pz] = g.pivot as number[];
      const t = time();
      if (g.anim === 'convey') px = g.x_from + ((g.phase + g.speed * t) % (g.x_to - g.x_from));
      else if (g.anim === 'sway' || g.anim === 'spin') {
        const a = g.anim === 'sway' ? g.amp * Math.sin(t * g.speed + g.phase) : t * g.speed;
        [x, z] = [x * Math.cos(a) + z * Math.sin(a), -x * Math.sin(a) + z * Math.cos(a)];
      }
      [x, y, z] = [x + px, y + py, z + pz];
    }
    return [x, y, z];
  };
  [...L3.parts]
    .map((part: any, n: number) => ({part, n}))
    .sort((a, b) => a.part.pos[2] + (groups[a.part.g]?.pivot[2] ?? 0) - (b.part.pos[2] + (groups[b.part.g]?.pivot[2] ?? 0)) || a.n - b.n)
    .forEach(({part}) => {
      const pos = () => {
        const [x, y] = placed(part);
        return [(x - 0.3) * m, groundY - y * m] as [number, number];
      };
      if (part.k === 'box') side.add(new Rect({position: pos, width: part.size[0] * m, height: part.size[1] * m, radius: 0.03 * m, fill: part.color}));
      else if (part.k === 'sphere') side.add(new Circle({position: pos, size: [2 * part.r * m, 2 * part.r * (part.squash ?? 1) * m], fill: part.color}));
      else if (part.axis === 'z') side.add(new Circle({position: pos, size: 2 * part.r * m, fill: part.color}));
      else if (part.axis === 'x') side.add(new Rect({position: pos, width: part.h * m, height: 2 * part.r * m, radius: part.r * m * 0.5, fill: part.color}));
      else side.add(new Rect({position: pos, width: 2 * part.r * m, height: part.h * m, radius: 0.04 * m, fill: part.color}));
    });
  view.add(side);

  // ---- 화면 요소
  for (const e of S.elements) {
    const pin = () => clamp01((time() - e.t0) / e.in_dur);
    const visible = () => time() >= e.t0 && time() < e.t1;
    const opacity = () => (visible() ? Math.min(1, pin() * 1.4) * clamp01((e.t1 - time()) / e.out_dur) : 0);
    const dx = () => (e.anim === 'left' ? -(1 - outCubic(pin())) * 0.03 * W : 0);
    const dy = () => (e.anim === 'up' ? (1 - outCubic(pin())) * 0.035 * H : 0);
    const scale = () => (e.anim === 'pop' ? Math.max(0, outBack(pin())) : 1);

    if (e.type === 'text' || e.type === 'counter') {
      const text =
        e.type === 'counter'
          ? () => {
              const v = e.from + (e.to - e.from) * outCubic(clamp01((time() - e.t0) / e.count_dur));
              return e.prefix + v.toLocaleString('en-US', {minimumFractionDigits: e.decimals, maximumFractionDigits: e.decimals}) + e.suffix;
            }
          : e.text;
      view.add(
        new Txt({
          text,
          fontFamily: fontFamily(e.weight === 'b'),
          fontSize: e.size * u,
          fill: e.color,
          offset: [e.align === 'l' ? -1 : e.align === 'r' ? 1 : 0, 0],
          x: () => X(e.x) + dx(),
          y: () => Y(e.y) + dy(),
          opacity,
        }),
      );
    } else if (e.type === 'rect' || e.type === 'bar') {
      const soft = e.role === 'panel' || e.role === 'card';
      view.add(
        new Rect({
          offset: [-1, 0], // 왼쪽 가운데를 기준으로 두어 막대가 왼쪽에서 오른쪽으로 자라게 한다
          x: () => X(e.x) + dx() + (e.anim === 'pop' ? (e.w * W * (1 - scale())) / 2 : 0),
          y: () => Y(e.y + e.h / 2) + dy(),
          width: () => e.w * W * (e.type === 'bar' ? outCubic(pin()) : 1) * scale(),
          height: () => e.h * H * scale(),
          radius: () => Math.min(e.radius ?? 0, 999) * u * scale(),
          fill: e.color,
          stroke: e.stroke ?? null,
          lineWidth: e.stroke ? 2.5 * u : 0,
          shadowColor: soft ? '#44546A30' : '#00000000',
          shadowBlur: soft ? 28 * u : 0,
          shadowOffsetY: soft ? 8 * u : 0,
          opacity,
        }),
      );
    } else if (e.type === 'window') {
      // 영상 창: 안쪽은 어둡게 비워 두고(영상이 얹힐 자리) 바깥에 둥근 틀과 그림자를 준다.
      const pad = 8 * u;
      view.add(
        new Rect({
          x: X(e.x + e.w / 2), y: Y(e.y + e.h / 2), width: e.w * W + pad * 2, height: e.h * H + pad * 2,
          radius: 14 * u, fill: '#FFFFFF', stroke: S.colors.navy, lineWidth: 2.5 * u,
          shadowColor: '#44546A40', shadowBlur: 36 * u, shadowOffsetY: 12 * u, opacity,
        }),
      );
      view.add(new Rect({x: X(e.x + e.w / 2), y: Y(e.y + e.h / 2), width: e.w * W, height: e.h * H, fill: '#20242C', opacity}));
    }
  }

  yield* time(S.duration, S.duration, linear);
});
