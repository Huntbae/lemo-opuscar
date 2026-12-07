/**
 * 새 장면 틀 (Three.js) — `cv new three <이름>` 으로 복사된다.
 *
 * 규칙: update(t)는 '시각 t(초)의 모습'을 그대로 만들어야 한다. 이전 프레임에 기대어
 * 값을 누적하면(예: rotation += 0.01) 미리보기와 렌더 결과가 달라진다.
 *
 *     cv preview three <이름>        cv render three <이름> --draft
 */
export default function createScene({ THREE, width, height, duration }) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#d6ecfa');
  scene.add(new THREE.HemisphereLight('#ffffff', '#88aa77', 1.4));
  const key = new THREE.DirectionalLight('#ffffff', 2);
  key.position.set(4, 8, 6);
  scene.add(key);

  const box = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), new THREE.MeshStandardMaterial({ color: '#f6c945', roughness: 0.6 }));
  scene.add(box);

  const camera = new THREE.PerspectiveCamera(40, width / height, 0.1, 100);
  camera.position.set(0, 2.5, 9);
  camera.lookAt(0, 0, 0);

  function update(t) {
    const u = t / duration; // 0~1 진행률
    box.rotation.set(0.4, u * Math.PI * 2, 0);
    box.position.y = 0.6 * Math.sin(u * Math.PI * 2);
  }

  update(0);
  return { scene, camera, update };
}
