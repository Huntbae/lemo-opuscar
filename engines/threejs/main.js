// 장면을 불러 두 가지 방식으로 돌린다.
//  - 캡처(?capture=1): render.mjs가 시각 t를 하나씩 지정해 프레임을 뽑는다(실제 시계와 무관, 항상 같은 결과).
//  - 미리보기: 실제 시계로 반복 재생하고 마우스로 시점을 돌려 볼 수 있다.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const q = new URLSearchParams(location.search);
const cfg = {
  scene: q.get('scene') || 'paper_plane',
  width: Number(q.get('w') || 1280),
  height: Number(q.get('h') || 720),
  fps: Number(q.get('fps') || 30),
  duration: Number(q.get('d') || 5),
  capture: q.get('capture') === '1',
  fontFamily: q.get('font') || '',
  fontBoldFamily: q.get('fontb') || q.get('font') || '',
};

const cv = (window.__cv = { state: 'loading', error: '' });
try {
  if (cfg.fontFamily) { // `cv font`로 지정한 글꼴(캔버스 텍스처에 글자를 그릴 때 사용)
    const face = new FontFace(cfg.fontFamily, 'url(/__cv_font)');
    await face.load();
    document.fonts.add(face);
    if (q.get('fontb')) {
      const bold = new FontFace(cfg.fontBoldFamily, 'url(/__cv_font?bold)');
      await bold.load();
      document.fonts.add(bold);
    }
  }
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: cfg.capture });
  renderer.setPixelRatio(1);
  renderer.setSize(cfg.width, cfg.height, false);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  document.body.appendChild(renderer.domElement);

  const mod = await import(`/scenes/${cfg.scene}.js`);
  const s = await mod.default({ THREE, renderer, ...cfg });  // { scene, camera, update(t) }

  if (cfg.capture) {
    cv.renderFrame = (t) => {
      s.update(t);
      renderer.render(s.scene, s.camera);
      return renderer.domElement.toDataURL('image/png');
    };
  } else {
    document.body.classList.add('preview');
    const controls = new OrbitControls(s.camera, renderer.domElement);
    controls.enableDamping = true;
    let dragging = false;
    controls.addEventListener('start', () => (dragging = true));
    const t0 = performance.now();
    renderer.setAnimationLoop(() => {
      const t = ((performance.now() - t0) / 1000) % cfg.duration;
      s.update(t, { freeCamera: dragging });  // 마우스로 한 번 돌리면 카메라는 사용자가 잡는다
      controls.update();
      renderer.render(s.scene, s.camera);
    });
  }
  cv.state = 'ready';
} catch (e) {
  cv.state = 'error';
  cv.error = String(e?.stack ?? e);
  console.error(e);
}
