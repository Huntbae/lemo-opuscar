/**
 * 홍보영상 틀 (Three.js) — 설계도(promo.spec.json)를 실시간 3D로 재생한다.
 *
 * 배경은 자동화 라인의 3D 모형(피더 → 컨베이어 → 비전 검사 → 협동로봇 적재)이고, 카메라가 천천히 돈다.
 * 글자·카드·숫자는 화면에 고정된 2D 판(HUD)에 그려 3D 위에 겹친다.
 * 현장 영상은 여기서 그리지 않는다. 영상 창의 틀만 그리고, 실제 영상은 cv promo가 나중에 그 자리에 얹는다.
 *
 *     cv promo 내용.json --only three          (돌려 보기: cv preview three promo)
 */
const clamp01 = (u) => Math.max(0, Math.min(1, u));
const outCubic = (u) => 1 - Math.pow(1 - u, 3);
const outBack = (u) => 1 + 2.70158 * Math.pow(u - 1, 3) + 1.70158 * Math.pow(u - 1, 2);

export default async function createScene({ THREE, width, height, fontFamily, fontBoldFamily }) {
  if (!fontFamily) throw new Error('글꼴이 지정되지 않았습니다. `cv font <ttf/otf 경로>`로 지정한 뒤 다시 렌더하십시오.');
  const S = await (await fetch('/scenes/promo.spec.json')).json();
  const L3 = S.line3d;
  const CAM = L3.camera;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(S.colors.bg);
  scene.fog = new THREE.Fog(S.colors.bg, 26, 60);
  scene.add(new THREE.HemisphereLight('#ffffff', '#c5cedb', 1.5));
  const key = new THREE.DirectionalLight('#fff4e2', 2.6);
  key.position.set(-7, 13, 9);
  key.castShadow = true;
  key.shadow.mapSize.set(4096, 4096);
  key.shadow.radius = 5;
  key.shadow.bias = -0.0004;
  Object.assign(key.shadow.camera, { left: -11, right: 11, top: 8, bottom: -8, near: 1, far: 45 });
  scene.add(key);
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(120, 120), new THREE.MeshStandardMaterial({ color: S.colors.floor, roughness: 1 }));
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  // ---- 라인 모형
  const mats = new Map();
  const mat = (color, emit = 0) => {
    const k = color + emit;
    if (!mats.has(k)) mats.set(k, new THREE.MeshStandardMaterial({ color, roughness: 0.7, emissive: emit ? color : '#000000', emissiveIntensity: emit }));
    return mats.get(k);
  };
  const nodes = { root: scene };
  const animated = [];
  for (const g of L3.groups) {
    const node = new THREE.Group();
    node.position.set(...g.pivot);
    scene.add(node);
    nodes[g.name] = node;
    animated.push({ node, g });
  }
  for (const part of L3.parts) {
    let geo;
    if (part.k === 'box') geo = new THREE.BoxGeometry(...part.size);
    else if (part.k === 'cyl') geo = new THREE.CylinderGeometry(part.r, part.r, part.h, 36);
    else geo = new THREE.SphereGeometry(part.r, 28, 18);
    const mesh = new THREE.Mesh(geo, mat(part.color, part.emit || 0));
    mesh.position.set(...part.pos);
    if (part.axis === 'x') mesh.rotation.z = Math.PI / 2;
    if (part.axis === 'z') mesh.rotation.x = Math.PI / 2;
    if (part.yaw) mesh.rotation.y = part.yaw;
    if (part.squash) mesh.scale.y = part.squash;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    nodes[part.g || 'root'].add(mesh);
  }

  // ---- 화면 고정 2D 판(HUD): 카메라 바로 앞에 투명한 판을 붙이고 거기에 글자·카드를 그린다.
  const camera = new THREE.PerspectiveCamera(CAM.fov, width / height, 0.1, 300);
  scene.add(camera);
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d');
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  const hudH = 2 * Math.tan(THREE.MathUtils.degToRad(CAM.fov) / 2) * 0.5;
  const hud = new THREE.Mesh(new THREE.PlaneGeometry(hudH * (width / height), hudH), new THREE.MeshBasicMaterial({ map: tex, transparent: true, depthTest: false, depthWrite: false, toneMapped: false, fog: false }));
  hud.position.z = -0.5;
  hud.renderOrder = 999;
  camera.add(hud);

  const u = height / 720;
  const font = (e) => `${e.size * u}px "${e.weight === 'b' ? fontBoldFamily : fontFamily}"`;
  const roundRect = (x, y, w, h, r) => {
    ctx.beginPath();
    ctx.roundRect(x, y, w, h, Math.max(0, Math.min(r, w / 2, h / 2)));
  };

  function drawHud(t) {
    ctx.clearRect(0, 0, width, height);
    for (const e of S.elements) {
      if (!(t >= e.t0 && t < e.t1)) continue;
      const pin = clamp01((t - e.t0) / e.in_dur);
      const alpha = Math.min(1, pin * 1.4) * clamp01((e.t1 - t) / e.out_dur);
      const eased = outCubic(pin);
      const dx = e.anim === 'left' ? -(1 - eased) * 0.03 * width : 0;
      const dy = e.anim === 'up' ? (1 - eased) * 0.035 * height : 0;
      const scale = e.anim === 'pop' ? Math.max(0, outBack(pin)) : 1;
      ctx.save();
      ctx.globalAlpha = alpha;
      if (e.type === 'text' || e.type === 'counter') {
        let s = e.text;
        if (e.type === 'counter') {
          const v = e.from + (e.to - e.from) * outCubic(clamp01((t - e.t0) / e.count_dur));
          s = e.prefix + v.toLocaleString('en-US', { minimumFractionDigits: e.decimals, maximumFractionDigits: e.decimals }) + e.suffix;
        }
        ctx.font = font(e);
        ctx.fillStyle = e.color;
        ctx.textAlign = e.align === 'l' ? 'left' : e.align === 'r' ? 'right' : 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(s, e.x * width + dx, e.y * height + dy);
      } else if (e.type === 'rect' || e.type === 'bar') {
        let w = e.w * width * (e.type === 'bar' ? eased : 1) * scale;
        let h = e.h * height * scale;
        const x = e.x * width + dx + (e.anim === 'pop' ? (e.w * width - w) / 2 : 0);
        const y = e.y * height + dy + (e.h * height - h) / 2;
        if (w > 0.5 && h > 0.5) {
          if (e.role === 'panel' || e.role === 'card') {
            ctx.shadowColor = 'rgba(40,52,74,0.25)';
            ctx.shadowBlur = 30 * u;
            ctx.shadowOffsetY = 10 * u;
          }
          roundRect(x, y, w, h, (e.radius || 0) * u * scale);
          ctx.fillStyle = e.color;
          ctx.fill();
          ctx.shadowColor = 'transparent';
          if (e.stroke) {
            ctx.strokeStyle = e.stroke;
            ctx.lineWidth = 2.5 * u;
            ctx.stroke();
          }
        }
      } else if (e.type === 'window') {
        const x = e.x * width, y = e.y * height, w = e.w * width, h = e.h * height, pad = 8 * u;
        ctx.shadowColor = 'rgba(20,28,44,0.45)';
        ctx.shadowBlur = 40 * u;
        ctx.shadowOffsetY = 14 * u;
        roundRect(x - pad, y - pad, w + pad * 2, h + pad * 2, 14 * u);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();
        ctx.shadowColor = 'transparent';
        ctx.fillStyle = '#20242C';
        ctx.fillRect(x, y, w, h);
      }
      ctx.restore();
    }
    tex.needsUpdate = true;
  }

  const target = new THREE.Vector3(...CAM.target);

  function update(t, { freeCamera = false } = {}) {
    for (const { node, g } of animated) {
      if (g.anim === 'convey') node.position.x = g.x_from + ((g.phase + g.speed * t) % (g.x_to - g.x_from));
      else if (g.anim === 'sway') node.rotation.y = (g.yaw0 || 0) + g.amp * Math.sin(t * g.speed + g.phase);
      else if (g.anim === 'spin') node.rotation.y = t * g.speed;
    }
    if (!freeCamera) {
      const a = CAM.sweep[0] + (CAM.sweep[1] - CAM.sweep[0]) * (t / S.duration);
      camera.position.set(target.x + Math.sin(a) * CAM.radius, CAM.height, target.z + Math.cos(a) * CAM.radius);
      camera.lookAt(target);
    }
    drawHud(t);
  }

  update(0);
  return { scene, camera, update };
}
