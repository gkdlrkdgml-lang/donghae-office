// 동해시 AI 데이터센터 캠퍼스 3D 모형(조감도를 본뜬 개념 모형 · 실제 설계 아님)
import * as THREE from './vendor/three/three.module.min.js';

function tex(w, h, draw, rx, ry) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx || 1, ry || 1); t.anisotropy = 4;
  return t;
}
// 붉은 벽돌 + 세로 핀
const brick = () => tex(256, 256, (g, w, h) => {
  g.fillStyle = '#B9512A'; g.fillRect(0, 0, w, h);
  for (let y = 0; y < h; y += 8) for (let x = (y / 8) % 2 ? 0 : 16; x < w; x += 32) { g.fillStyle = `rgba(${120 + Math.random() * 40},${40 + Math.random() * 20},20,.35)`; g.fillRect(x, y, 30, 6); }
  for (let x = 0; x < w; x += 32) { g.fillStyle = 'rgba(70,25,10,.55)'; g.fillRect(x, 0, 5, h); }
}, 6, 1);
// 흰 모듈 + 창 띠
const white = () => tex(256, 256, (g, w, h) => {
  g.fillStyle = '#EEF1F4'; g.fillRect(0, 0, w, h);
  for (let y = 40; y < h; y += 96) { g.fillStyle = '#5B6B7E'; g.fillRect(0, y, w, 26); g.fillStyle = 'rgba(255,255,255,.35)'; for (let x = 0; x < w; x += 32) g.fillRect(x, y, 2, 26); }
}, 5, 1);
const grayPanel = () => tex(256, 256, (g, w, h) => {
  g.fillStyle = '#B8C0C8'; g.fillRect(0, 0, w, h);
  for (let x = 0; x < w; x += 24) { g.fillStyle = 'rgba(0,0,0,.12)'; g.fillRect(x, 0, 2, h); }
}, 6, 1);
const roof = () => tex(256, 256, (g, w, h) => {
  g.fillStyle = '#9EA6AE'; g.fillRect(0, 0, w, h);
  for (let y = 0; y < h; y += 16) { g.fillStyle = 'rgba(255,255,255,.18)'; g.fillRect(0, y, w, 3); }
}, 4, 4);
const road = () => tex(64, 256, (g, w, h) => {
  g.fillStyle = '#5E646B'; g.fillRect(0, 0, w, h);
  g.fillStyle = '#F3F3F3'; for (let y = 0; y < h; y += 64) g.fillRect(w / 2 - 2, y, 4, 32);
}, 1, 8);
const grass = () => tex(256, 256, (g, w, h) => {
  g.fillStyle = '#9DB77F'; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 1800; i++) { g.fillStyle = `rgba(${60 + Math.random() * 60},${110 + Math.random() * 60},50,.25)`; g.fillRect(Math.random() * w, Math.random() * h, 3, 3); }
}, 10, 10);

export function mount(el, opt) {
  opt = opt || {};
  const W = () => el.clientWidth || 600, H = () => el.clientHeight || 360;
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(W(), H());
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
  renderer.domElement.style.cssText = 'display:block;width:100%;height:100%';
  el.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#CFE3F3');
  scene.fog = new THREE.Fog('#D8E8F4', 700, 1700);
  const cam = new THREE.PerspectiveCamera(32, W() / H(), 1, 3000);

  scene.add(new THREE.HemisphereLight('#EAF4FF', '#7D8F6A', 1.1));
  const sun = new THREE.DirectionalLight('#FFF4E0', 2.4);
  sun.position.set(-220, 320, 180); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -400, right: 400, top: 400, bottom: -400, near: 10, far: 1200 });
  scene.add(sun);

  const M = (o) => new THREE.MeshStandardMaterial(Object.assign({ roughness: .85, metalness: .05 }, o));
  function add(geo, mat, x, y, z, cast) { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = cast !== false; m.receiveShadow = true; scene.add(m); return m; }

  // 땅·바다
  add(new THREE.PlaneGeometry(2400, 2400).rotateX(-Math.PI / 2), M({ map: grass() }), 0, 0, 0, false);
  const sea = add(new THREE.PlaneGeometry(2400, 900).rotateX(-Math.PI / 2), M({ color: '#3C86C4', roughness: .25, metalness: .2 }), 0, .4, -950, false);
  add(new THREE.PlaneGeometry(2400, 40).rotateX(-Math.PI / 2), M({ color: '#E7DDC3' }), 0, .5, -490, false);   // 해변
  // 부지·도로
  add(new THREE.PlaneGeometry(470, 330).rotateX(-Math.PI / 2), M({ color: '#C8CDC6', roughness: .95 }), 0, .6, 0, false);
  const rh = road(); add(new THREE.PlaneGeometry(26, 900).rotateX(-Math.PI / 2), M({ map: rh }), 262, .7, 0, false);
  const rv = road(); rv.rotation = Math.PI / 2; rv.center.set(.5, .5);
  add(new THREE.PlaneGeometry(1000, 26).rotateX(-Math.PI / 2), M({ map: rv }), 0, .7, 190, false);

  // 건물(1단계 · 조감도 기준 배치)
  const box = (w, h, d, side, top, x, z) => {
    const g = new THREE.BoxGeometry(w, h, d);
    const mats = [M({ map: side }), M({ map: side }), M({ map: top || roof() }), M({ color: '#777' }), M({ map: side }), M({ map: side })];
    return add(g, mats, x, h / 2, z);
  };
  const hall = box(190, 46, 120, brick(), null, -110, -20);              // 붉은 데이터홀
  const mod = box(140, 34, 90, white(), null, 70, 10);                   // 흰 모듈동
  box(70, 24, 70, grayPanel(), null, 180, 0);                            // 회색 부속동
  box(120, 14, 30, grayPanel(), null, -120, 110);                        // 낮은 부속동
  // 지붕 냉각기
  const cool = M({ color: '#D7DCE1', metalness: .4, roughness: .45 });
  for (let i = 0; i < 6; i++) for (let j = 0; j < 2; j++) {
    add(new THREE.BoxGeometry(18, 6, 18), cool, -180 + i * 28, 49, -55 + j * 70);
    add(new THREE.CylinderGeometry(6, 6, 1.2, 16), M({ color: '#4B5560' }), -180 + i * 28, 52.6, -55 + j * 70, false);
  }
  for (let i = 0; i < 4; i++) add(new THREE.BoxGeometry(20, 5, 14), cool, 20 + i * 32, 36.5, 0);
  // 2단계(계획) — 반투명
  add(new THREE.BoxGeometry(330, 42, 90), M({ color: '#8FA3BC', transparent: true, opacity: .28, depthWrite: false }), -40, 21, -175, false).castShadow = false;
  // 변전소
  add(new THREE.BoxGeometry(70, 2, 50), M({ color: '#9AA1A8' }), 190, 1.5, 120, false);
  for (let i = 0; i < 3; i++) { add(new THREE.BoxGeometry(14, 16, 12), M({ color: '#6C7680', metalness: .3 }), 170 + i * 20, 9, 115); add(new THREE.CylinderGeometry(1.2, 1.2, 34, 8), M({ color: '#B0B5BA' }), 170 + i * 20, 17, 135); }
  // 뒤쪽 발전소 굴뚝(참고)
  const st = add(new THREE.CylinderGeometry(7, 10, 170, 24), M({ color: '#E9ECEF' }), 150, 85, -360);
  add(new THREE.CylinderGeometry(7.2, 7.6, 18, 24), M({ color: '#D94233' }), 150, 160, -360);
  add(new THREE.BoxGeometry(120, 60, 80), M({ color: '#C7CDD3' }), 60, 30, -360);
  // 가로수
  const leaf = M({ color: '#3F7E3B' }), trunk = M({ color: '#6B4E2E' });
  for (let x = -230; x <= 240; x += 26) { add(new THREE.CylinderGeometry(1, 1.2, 6, 6), trunk, x, 3, 176); add(new THREE.SphereGeometry(7, 10, 8), leaf, x, 11, 176); }
  for (let z = -150; z <= 170; z += 26) { add(new THREE.CylinderGeometry(1, 1.2, 6, 6), trunk, 245, 3, z); add(new THREE.SphereGeometry(7, 10, 8), leaf, 245, 11, z); }

  // 이름표(HTML)
  const tags = [];
  function tag(text, pos, color) {
    const d = document.createElement('div');
    d.textContent = text;
    d.style.cssText = 'position:absolute;transform:translate(-50%,-100%);white-space:nowrap;font:800 13px/1.2 Pretendard,system-ui,sans-serif;color:#fff;background:' + (color || '#1B3A6B') + ';padding:4px 10px;border-radius:999px;box-shadow:0 2px 6px rgba(0,0,0,.25);pointer-events:none';
    el.appendChild(d); tags.push([d, new THREE.Vector3(pos[0], pos[1], pos[2])]);
  }
  tag('1단계 · 데이터홀', [-130, 62, 20], '#B9512A');
  tag('1단계 · 모듈동', [70, 52, 10], '#1B3A6B');
  tag('2단계(계획)', [-40, 95, -200], '#7A8796');
  tag('변전', [190, 40, 120], '#B7791F');
  tag('발전소(참고)', [150, 190, -360], '#5F6B7A');

  let t = 0, alive = true;
  function frame() {
    if (!alive || !el.isConnected) { alive = false; renderer.dispose(); return; }
    t += 0.0016;
    const a = -0.45 + Math.sin(t) * 0.4, r = 700;
    cam.position.set(Math.sin(a) * r, 240, Math.cos(a) * r + 60);
    cam.lookAt(0, 40, -170);
    renderer.render(scene, cam);
    const w = W(), h = H(), v = new THREE.Vector3();
    tags.forEach(([d, p]) => { v.copy(p).project(cam); d.style.left = ((v.x + 1) / 2 * w) + 'px'; d.style.top = ((1 - v.y) / 2 * h) + 'px'; d.style.display = v.z < 1 ? '' : 'none'; });
    requestAnimationFrame(frame);
  }
  const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); cam.aspect = W() / H(); cam.updateProjectionMatrix(); });
  ro.observe(el);
  frame();
  return { stop() { alive = false; ro.disconnect(); } };
}
