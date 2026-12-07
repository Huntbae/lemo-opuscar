/**
 * 샘플 장면 — 종이비행기 (Three.js)
 *
 * 네 엔진이 같은 장면을 그린다. Three.js 판의 특징은 실시간 3D다: 깊이감 있는 언덕,
 * 그림자, 움직이는 카메라. `cv preview three`로 열면 마우스로 돌려 볼 수 있다.
 *
 *     cv render three paper_plane --draft
 */
const C = {
  skyTop: '#4f9be8', skyBottom: '#d6ecfa', cloud: '#ffffff', hillFar: '#8fcf7a', hillNear: '#57a84e',
  path: '#e9d9a6', plane: '#ffffff', planeShade: '#d9dee6', trail: '#f6c945', sun: '#ffe38a',
};
const smooth = (u) => u * u * (3 - 2 * u);
const clamp01 = (u) => Math.max(0, Math.min(1, u));

export default function createScene({ THREE, width, height, duration }) {
  const scene = new THREE.Scene();
  scene.fog = new THREE.Fog(C.skyBottom, 40, 120);

  // 하늘: 위아래 색이 다른 큰 구
  const sky = new THREE.Mesh(
    new THREE.SphereGeometry(200, 32, 16),
    new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false, fog: false,
      uniforms: { top: { value: new THREE.Color(C.skyTop) }, bottom: { value: new THREE.Color(C.skyBottom) } },
      vertexShader: 'varying float h; void main(){ h = normalize(position).y; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
      fragmentShader: 'uniform vec3 top; uniform vec3 bottom; varying float h; void main(){ gl_FragColor = vec4(mix(bottom, top, clamp(h*1.6+0.05,0.0,1.0)),1.0); }',
    }),
  );
  scene.add(sky);

  // 빛
  scene.add(new THREE.HemisphereLight('#dff1ff', '#5c8f4a', 1.3));
  const sunLight = new THREE.DirectionalLight('#fff3cf', 2.4);
  sunLight.position.set(-14, 22, 10);
  sunLight.castShadow = true;
  sunLight.shadow.mapSize.set(2048, 2048);
  Object.assign(sunLight.shadow.camera, { left: -30, right: 30, top: 30, bottom: -30, near: 1, far: 80 });
  scene.add(sunLight);
  const sun = new THREE.Mesh(new THREE.SphereGeometry(3.2, 24, 16), new THREE.MeshBasicMaterial({ color: C.sun, fog: false }));
  sun.position.set(-34, 26, -60);
  scene.add(sun);

  // 언덕: 평면을 사인 곡선으로 올록볼록하게
  const groundHeight = (x, z) => 1.6 * Math.sin(x * 0.16 + 0.6) * Math.cos(z * 0.13) + 1.1 * Math.sin(z * 0.21 + x * 0.05 + 2.4);
  const geo = new THREE.PlaneGeometry(220, 160, 110, 80);
  geo.rotateX(-Math.PI / 2);
  const pos = geo.attributes.position;
  const colors = new Float32Array(pos.count * 3);
  const near = new THREE.Color(C.hillNear), far = new THREE.Color(C.hillFar), tmp = new THREE.Color();
  for (let i = 0; i < pos.count; i++) {
    const x = pos.getX(i), z = pos.getZ(i);
    const y = groundHeight(x, z);
    pos.setY(i, y);
    tmp.copy(near).lerp(far, clamp01((y + 2.2) / 4.4));
    colors.set([tmp.r, tmp.g, tmp.b], i * 3);
  }
  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  geo.computeVertexNormals();
  const ground = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, flatShading: false }));
  ground.receiveShadow = true;
  scene.add(ground);

  // 오솔길: 지형을 따라가는 납작한 띠
  const roadCurve = new THREE.CatmullRomCurve3([0, 1, 2, 3, 4, 5].map((i) => {
    const z = 16 - i * 7, x = 2.2 * Math.sin(i * 1.3);
    return new THREE.Vector3(x, groundHeight(x, z) + 0.06, z);
  }));
  const road = new THREE.Mesh(new THREE.TubeGeometry(roadCurve, 60, 0.55, 6, false), new THREE.MeshStandardMaterial({ color: C.path, roughness: 1 }));
  road.scale.y = 0.15;
  road.position.y = 0.0;
  road.receiveShadow = true;
  scene.add(road);

  // 구름: 구 여러 개를 뭉친 덩어리
  const cloudMat = new THREE.MeshStandardMaterial({ color: C.cloud, roughness: 1, emissive: '#b9cde6', emissiveIntensity: 0.25, fog: false });
  const clouds = [[-13, 11.5, -16, 1.0], [4, 14, -24, 1.35], [17, 8.5, -12, 0.8]].map(([x, y, z, s]) => {
    const g = new THREE.Group();
    [[-1.5, 0, 0, 1.1], [0, 0.55, 0, 1.55], [1.6, 0.05, 0.2, 1.15], [0.4, 0.1, 0.9, 1.0], [-0.5, 0.15, -0.8, 1.0]].forEach(([cx, cy, cz, r]) => {
      const m = new THREE.Mesh(new THREE.SphereGeometry(r, 20, 14), cloudMat);
      m.position.set(cx, cy, cz);
      m.castShadow = true;
      g.add(m);
    });
    g.scale.set(s * 1.25, s, s * 1.1);
    g.position.set(x, y, z);
    g.userData.x0 = x;
    scene.add(g);
    return g;
  });

  // 비행 경로: 2D 판의 베지어 곡선을 3D 공간에 옮긴 것
  const flight = new THREE.CubicBezierCurve3(
    new THREE.Vector3(-17, 3.2, 6), new THREE.Vector3(-7, -2.5, 10), new THREE.Vector3(-1, 15, -4), new THREE.Vector3(15, 10.5, -10),
  );

  // 점선 궤적: 작은 캡슐을 경로 위에 늘어놓고 비행기가 지나간 만큼만 보이게 한다
  const DASHES = 46;
  const dashGeo = new THREE.CapsuleGeometry(0.075, 0.42, 4, 8);
  dashGeo.rotateX(Math.PI / 2);
  const dashes = new THREE.InstancedMesh(dashGeo, new THREE.MeshStandardMaterial({ color: C.trail, emissive: C.trail, emissiveIntensity: 0.35, roughness: 0.6 }), DASHES);
  const dummy = new THREE.Object3D();
  const dashU = [];
  for (let i = 0; i < DASHES; i++) dashU.push((i + 0.5) / DASHES);
  scene.add(dashes);

  // 종이비행기: 삼각형 넷으로 접은 모양(코가 +Z를 향한다)
  const planeGeo = new THREE.BufferGeometry();
  const nose = [0, 0, 1.5], tailL = [-0.95, 0.18, -1.3], tailR = [0.95, 0.18, -1.3], spine = [0, 0.18, -1.1], keel = [0, -0.5, -1.0];
  planeGeo.setAttribute('position', new THREE.Float32BufferAttribute([
    ...nose, ...tailL, ...spine,   // 왼쪽 날개
    ...nose, ...spine, ...tailR,   // 오른쪽 날개
    ...nose, ...spine, ...keel,    // 가운데 접힌 면(한쪽)
  ], 3));
  planeGeo.setAttribute('color', new THREE.Float32BufferAttribute([
    ...[1, 1, 1], ...[1, 1, 1], ...[0.92, 0.94, 0.97],
    ...[1, 1, 1], ...[0.92, 0.94, 0.97], ...[1, 1, 1],
    ...[0.85, 0.87, 0.9], ...[0.8, 0.82, 0.86], ...[0.8, 0.82, 0.86],
  ], 3));
  planeGeo.computeVertexNormals();
  const plane = new THREE.Mesh(planeGeo, new THREE.MeshStandardMaterial({ vertexColors: true, side: THREE.DoubleSide, roughness: 0.9, flatShading: true, emissive: '#ffffff', emissiveIntensity: 0.55 }));
  plane.castShadow = true;
  scene.add(plane);

  const camera = new THREE.PerspectiveCamera(42, width / height, 0.1, 500);
  const look = new THREE.Vector3();
  const up = new THREE.Vector3(0, 1, 0);
  const tangent = new THREE.Vector3();
  const m4 = new THREE.Matrix4();

  function update(t, { freeCamera = false } = {}) {
    const u = smooth(clamp01((t - 0.4) / (duration - 0.8)));

    // 비행기 위치·방향
    const p = flight.getPoint(u);
    flight.getTangent(clamp01(Math.max(0.001, Math.min(0.999, u))), tangent);
    plane.position.copy(p);
    plane.position.y += 0.12 * Math.sin(t * 6);
    m4.lookAt(new THREE.Vector3(0, 0, 0), tangent.clone().negate(), up);
    plane.quaternion.setFromRotationMatrix(m4);
    plane.rotateZ(0.35 * Math.sin(t * 1.7) - tangent.x * 0.25); // 살짝 기울며 난다
    const appear = clamp01(t / 0.4);
    plane.scale.setScalar(1.9 * (1 - Math.pow(1 - appear, 3)));

    // 점선 궤적
    for (let i = 0; i < DASHES; i++) {
      const du = dashU[i];
      const show = du < u - 0.03 ? 1 : 0;
      const dp = flight.getPoint(du);
      flight.getTangent(du, tangent);
      dummy.position.copy(dp);
      dummy.lookAt(dp.clone().add(tangent));
      dummy.scale.setScalar(show);
      dummy.updateMatrix();
      dashes.setMatrixAt(i, dummy.matrix);
    }
    dashes.instanceMatrix.needsUpdate = true;

    clouds.forEach((c, i) => { c.position.x = c.userData.x0 + (0.35 + i * 0.08) * t; });

    // 카메라: 비행기를 따라 천천히 돌며 올라간다
    if (!freeCamera) {
      const a = -0.28 + 0.34 * (t / duration);
      camera.position.set(Math.sin(a) * 31, 6.2 + 1.6 * (t / duration), Math.cos(a) * 31);
      look.set(-1 + p.x * 0.18, 5.6 + p.y * 0.12, -4);
      camera.lookAt(look);
    }
  }

  update(0);
  return { scene, camera, update };
}
