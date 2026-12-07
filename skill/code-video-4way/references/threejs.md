# Three.js 엔진 — 실시간 3D

위치: `engines/threejs/` · 장면: `scenes/<이름>.js` · 버전: three 0.187

## 계약

장면 파일은 함수 하나를 기본으로 내보내고, `{scene, camera, update}`를 돌려준다.

```js
export default function createScene({ THREE, renderer, width, height, fps, duration }) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
  // ... 물체·빛 만들기 (한 번만)

  function update(t, { freeCamera = false } = {}) {
    // 시각 t(초)의 모습을 그대로 만든다
  }
  update(0);
  return { scene, camera, update };
}
```

- **`update(t)`는 t만으로 결과가 정해져야 한다.** `mesh.rotation.y += 0.01` 금지 → `mesh.rotation.y = t * 0.6`.
  렌더는 실제 시계가 아니라 `t = 프레임/fps`를 차례로 넣어 캡처하므로, 누적하면 미리보기와 결과가 달라진다.
- 비동기 준비(텍스처·모델 로딩)가 필요하면 `export default async function`으로 만들고 로딩이 끝난 뒤 돌려준다.
- `freeCamera`가 true면(미리보기에서 마우스로 돌린 뒤) 카메라를 건드리지 않는다.
- 좌표: Y가 위, 카메라는 -Z를 본다. 단위는 자유지만 샘플은 "1 = 약 1m"로 잡았다.

## 미리보기와 렌더

```
cv preview three <장면>      # http://127.0.0.1:5177 — 반복 재생, 마우스로 시점 회전
cv still three <장면> --t 2  # 한 장
cv render three <장면>       # 프레임 고정 캡처 → MP4
```

렌더는 브라우저(화면 없음)에서 프레임마다 `update(t)` → `renderer.render` → 캔버스를 PNG로 받아 ffmpeg에 넘긴다.

## 자주 쓰는 것 (샘플에서 동작 확인)

- 그림자: `renderer.shadowMap`은 켜져 있다. 빛에 `castShadow`, 물체에 `castShadow/receiveShadow`를 준다.
  그림자 범위는 `light.shadow.camera`의 left/right/top/bottom으로 장면을 덮게 잡는다.
- 하늘: 큰 구 안쪽에 `ShaderMaterial`로 위아래 색을 섞는다. 거리감은 `scene.fog`.
- 지형: `PlaneGeometry`의 정점 높이를 수식으로 바꾸고 `computeVertexNormals()`.
- 경로: `CubicBezierCurve3`, `CatmullRomCurve3` → `getPoint(u)`, `getTangent(u)`.
- 같은 물체 여러 개: `InstancedMesh` + `setMatrixAt`.
- 부가 모듈: `import { OrbitControls } from 'three/addons/controls/OrbitControls.js'` 형식(`three/addons/`가 연결되어 있다).
- 자산 파일(모델·텍스처)은 `engines/threejs/assets/`에 두고 `/assets/파일명`으로 읽는다.

## 글자

Three.js에는 글자 도형이 기본으로 없다. 2D 캔버스에 지정 글꼴로 글자를 그려 `CanvasTexture`로 평면에 붙인다.
지정 글꼴은 `main.js`가 `fontFamily`로 넘겨준다(없으면 빈 문자열 → 글자를 그리지 말고 사용자에게 글꼴을 요청한다).

## 주의

- GPU가 없는 리눅스 서버에서는 소프트웨어 렌더러(SwiftShader/llvmpipe)로 돌아 느리다. 맥·윈도우는 GPU를 쓴다.
  렌더 로그 첫 줄의 `WebGL: ...`에서 무엇으로 돌았는지 확인한다.
- 후처리(블룸 등)는 `EffectComposer`를 장면 안에서 만들고, `update` 뒤에 그리도록 `main.js` 수정이 필요하다.
  킷 본체 수정이므로 사용자에게 먼저 알린다.
- 캡처 해상도는 `--preset`/`--size` 그대로다. 4K는 프레임당 전송량이 커서 느려진다.
