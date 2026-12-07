// 편집기 화면 없이 렌더만 하는 진입점. render.mjs가 브라우저로 render.html을 열면 실행된다.
import {Renderer, Vector2} from '@motion-canvas/core';
import project from './project?project';

const q = new URLSearchParams(location.search);
const w = window as any;
w.__cv = {state: 'working', frame: 0, error: ''};

try {
  const renderer = new Renderer(project);
  renderer.onFrameChanged.subscribe(frame => (w.__cv.frame = frame));
  const finished = new Promise<number>(resolve => renderer.onFinished.subscribe(resolve));
  const base = project.meta.getFullRenderingSettings();
  await renderer.render({
    ...base,
    name: project.name,
    size: new Vector2(Number(q.get('w') ?? 1280), Number(q.get('h') ?? 720)),
    fps: Number(q.get('fps') ?? 30),
    resolutionScale: 1,
    range: [0, Infinity],
    exporter: {
      name: '@motion-canvas/core/image-sequence',
      options: {fileType: 'image/png', quality: 100, groupByScene: false},
    },
  });
  const result = await finished; // 0 성공, 1 오류, 2 중단
  w.__cv.state = result === 0 ? 'done' : 'error';
  if (result !== 0) w.__cv.error = `렌더 결과 코드 ${result}`;
} catch (e: any) {
  w.__cv.state = 'error';
  w.__cv.error = String(e?.stack ?? e);
}
