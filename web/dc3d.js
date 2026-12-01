// 동해시 AI 데이터센터 캠퍼스 3D 모형 — 조감도 배치를 본뜬 개념 모형(실제 설계 아님)
// 해 질 녘 하늘·바다·산 · 붉은 데이터홀·흰 모듈동 · 외벽 LED(데이터 흐름) · 달리는 차 · 항공장애등 · 빛 번짐(bloom)
import * as THREE from './vendor/three/three.module.min.js';
import { EffectComposer } from './vendor/three/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from './vendor/three/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from './vendor/three/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from './vendor/three/jsm/postprocessing/OutputPass.js';

const R = (a, b) => a + Math.random() * (b - a);
function canvasTex(w, h, draw, rx, ry) {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d'), w, h);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx || 1, ry || 1); t.anisotropy = 8;
  return t;
}
const brickTex = () => canvasTex(512, 256, (g, w, h) => {
  g.fillStyle = '#A9471F'; g.fillRect(0, 0, w, h);
  for (let y = 0; y < h; y += 8) for (let x = (y / 8) % 2 ? 0 : 12; x < w; x += 24) { g.fillStyle = `rgb(${R(150, 190)|0},${R(55, 80)|0},${R(25, 40)|0})`; g.fillRect(x, y, 22, 6); }
  for (let x = 0; x < w; x += 42) { const gr = g.createLinearGradient(x, 0, x + 10, 0); gr.addColorStop(0, 'rgba(40,12,4,.7)'); gr.addColorStop(1, 'rgba(255,190,150,.25)'); g.fillStyle = gr; g.fillRect(x, 0, 10, h); }
}, 5, 1);
const whiteTex = () => canvasTex(512, 256, (g, w, h) => {
  g.fillStyle = '#F2F4F6'; g.fillRect(0, 0, w, h);
  for (let y = 30; y < h; y += 80) { const gr = g.createLinearGradient(0, y, 0, y + 30); gr.addColorStop(0, '#2A3F57'); gr.addColorStop(1, '#5D7894'); g.fillStyle = gr; g.fillRect(0, y, w, 30); g.fillStyle = 'rgba(255,255,255,.5)'; for (let x = 0; x < w; x += 36) g.fillRect(x, y, 2, 30); }
}, 4, 1);
const whiteEmis = () => canvasTex(512, 256, (g, w, h) => {
  g.fillStyle = '#000'; g.fillRect(0, 0, w, h);
  for (let y = 30; y < h; y += 80) for (let x = 0; x < w; x += 36) if (Math.random() < .75) { g.fillStyle = `rgba(255,${R(200, 235)|0},${R(150, 190)|0},${R(.6, 1)})`; g.fillRect(x + 3, y + 4, 31, 22); }
}, 4, 1);
const panelTex = (c1, c2) => canvasTex(256, 256, (g, w, h) => { g.fillStyle = c1; g.fillRect(0, 0, w, h); for (let x = 0; x < w; x += 20) { g.fillStyle = c2; g.fillRect(x, 0, 2, h); } }, 6, 1);
const roofTex = () => canvasTex(256, 256, (g, w, h) => { g.fillStyle = '#7E868F'; g.fillRect(0, 0, w, h); for (let y = 0; y < h; y += 14) { g.fillStyle = 'rgba(255,255,255,.12)'; g.fillRect(0, y, w, 3); } }, 4, 4);
const roadTex = (ry) => canvasTex(64, 512, (g, w, h) => {
  g.fillStyle = '#3B4046'; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 400; i++) { g.fillStyle = `rgba(255,255,255,${R(0, .05)})`; g.fillRect(R(0, w), R(0, h), 2, 2); }
  g.fillStyle = '#F4D35E'; g.fillRect(w / 2 - 2, 0, 1.5, h); g.fillRect(w / 2 + 1, 0, 1.5, h);
  g.fillStyle = '#EDEDED'; g.fillRect(3, 0, 2, h); g.fillRect(w - 5, 0, 2, h);
}, 1, ry || 14);
const grassTex = () => canvasTex(512, 512, (g, w, h) => {
  g.fillStyle = '#6E8F55'; g.fillRect(0, 0, w, h);
  for (let i = 0; i < 5000; i++) { g.fillStyle = `rgba(${R(40, 110)|0},${R(90, 150)|0},${R(30, 70)|0},.35)`; g.fillRect(R(0, w), R(0, h), R(2, 6), R(2, 6)); }
}, 14, 14);
const lotTex = () => canvasTex(256, 128, (g, w, h) => {
  g.fillStyle = '#4A5057'; g.fillRect(0, 0, w, h); g.strokeStyle = '#EDEDED'; g.lineWidth = 2;
  for (let x = 0; x <= w; x += 16) { g.beginPath(); g.moveTo(x, 4); g.lineTo(x, 50); g.moveTo(x, 78); g.lineTo(x, 124); g.stroke(); }
}, 1, 1);

export function mount(el) {
  const W = () => Math.max(200, el.clientWidth), H = () => Math.max(160, el.clientHeight);
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(W(), H());
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0;
  renderer.domElement.style.cssText = 'display:block;width:100%;height:100%';
  el.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(30, W() / H(), 1, 6000);

  const sky = new THREE.Mesh(new THREE.SphereGeometry(3000, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    vertexShader: 'varying vec3 p; void main(){ p = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: `varying vec3 p; void main(){ float y = p.y;
      vec3 c = mix(vec3(1.0,.62,.36), vec3(.98,.80,.62), smoothstep(-.02,.08,y));
      c = mix(c, vec3(.42,.55,.78), smoothstep(.08,.32,y)); c = mix(c, vec3(.12,.18,.36), smoothstep(.32,.8,y));
      float sun = pow(max(dot(normalize(p), normalize(vec3(-.55,.06,-.83))),0.), 400.);
      gl_FragColor = vec4(c + vec3(1.,.85,.6)*sun*.8, 1.); }` }));
  scene.add(sky);
  scene.fog = new THREE.Fog('#F2C9A6', 2200, 5200);

  scene.add(new THREE.HemisphereLight('#FFD9B8', '#3E4A3A', .9));
  const sun = new THREE.DirectionalLight('#FFB37A', 2.6);
  sun.position.set(-520, 180, -700); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0004;
  Object.assign(sun.shadow.camera, { left: -500, right: 500, top: 500, bottom: -500, near: 10, far: 2200 });
  scene.add(sun);
  const fill = new THREE.DirectionalLight('#9DB8FF', .5); fill.position.set(400, 300, 500); scene.add(fill);

  const M = (o) => new THREE.MeshStandardMaterial(Object.assign({ roughness: .85, metalness: .05 }, o));
  function add(geo, mat, x, y, z, cast) { const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.castShadow = cast !== false; m.receiveShadow = true; scene.add(m); return m; }

  // 땅·바다·해변·먼 산
  add(new THREE.PlaneGeometry(5000, 5000).rotateX(-Math.PI / 2), M({ map: grassTex() }), 0, 0, 0, false);
  add(new THREE.PlaneGeometry(6000, 2400).rotateX(-Math.PI / 2), M({ color: '#3F93C9', roughness: .3, metalness: 0 }), 0, .4, -2150, false);
  const glit = add(new THREE.PlaneGeometry(260, 900).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color: '#FFB27A', transparent: true, opacity: .35, blending: THREE.AdditiveBlending, depthWrite: false }), -330, .6, -1500, false);
  add(new THREE.PlaneGeometry(6000, 60).rotateX(-Math.PI / 2), M({ color: '#E3D3AE' }), 0, .5, -930, false);
  const mtn = new THREE.PlaneGeometry(6000, 900, 120, 20); const pos = mtn.attributes.position;
  for (let i = 0; i < pos.count; i++) { const x = pos.getX(i), y = pos.getY(i); const k = (y + 450) / 900; pos.setZ(i, k * (180 + 120 * Math.sin(x / 260) + 80 * Math.sin(x / 97 + 1.3)) * (1 - k * .2)); }
  mtn.computeVertexNormals(); mtn.rotateX(-Math.PI / 2); mtn.rotateY(Math.PI);
  add(mtn, M({ color: '#4F6B55', roughness: 1 }), 0, 0, 1500, false);

  // 주변 산업단지(배경)
  const ctx = M({ map: panelTex('#BAC2CB', 'rgba(0,0,0,.12)') });
  [[-520, -120, 120, 26, 90], [-300, -420, 180, 24, 90], [-40, -520, 140, 30, 80], [230, -470, 160, 22, 100], [-420, -680, 200, 18, 90], [120, -720, 150, 26, 80], [420, -620, 130, 20, 110], [-560, 120, 90, 18, 120], [520, 120, 110, 22, 90], [-420, 330, 160, 20, 70], [420, 340, 120, 24, 80]]
    .forEach(([x, z, w, h, d]) => add(new THREE.BoxGeometry(w, h, d), ctx, x, h / 2, z));

  // 부지·도로·주차장·울타리
  add(new THREE.PlaneGeometry(500, 360).rotateX(-Math.PI / 2), M({ color: '#A7ADA5', roughness: .95 }), 0, .6, -10, false);
  add(new THREE.PlaneGeometry(26, 1600).rotateX(-Math.PI / 2), M({ map: roadTex(14) }), 280, .7, 0, false);
  const rv = add(new THREE.PlaneGeometry(26, 2200).rotateX(-Math.PI / 2), M({ map: roadTex(26) }), 0, .7, 200, false); rv.rotation.y = Math.PI / 2;
  add(new THREE.PlaneGeometry(150, 70).rotateX(-Math.PI / 2), M({ map: lotTex() }), 160, .8, 130, false);
  const carCols = ['#E7E9EC', '#1F2A36', '#9AA4AE', '#B8322F', '#2F5D9A'];
  for (let i = 0; i < 16; i++) add(new THREE.BoxGeometry(6, 4, 11), M({ color: carCols[i % 5], metalness: .6, roughness: .35 }), 92 + (i % 9) * 16, 2, 112 + (i > 8 ? 36 : 0));
  const fence = M({ color: '#2F3A44', metalness: .5 });
  add(new THREE.BoxGeometry(500, 4, 1), fence, 0, 2, 170); add(new THREE.BoxGeometry(1, 4, 360), fence, 250, 2, -10); add(new THREE.BoxGeometry(1, 4, 360), fence, -250, 2, -10);

  // 데이터센터 1단계
  const roof = roofTex(), bt = brickTex();
  add(new THREE.BoxGeometry(210, 52, 130), [M({ map: bt }), M({ map: bt }), M({ map: roof }), M({}), M({ map: bt }), M({ map: bt })], -110, 26, -30);
  const wm = M({ map: whiteTex(), emissiveMap: whiteEmis(), emissive: '#FFFFFF', emissiveIntensity: 1.2, roughness: .4 });
  add(new THREE.BoxGeometry(150, 38, 96), [wm, wm, M({ map: roof }), M({}), wm, wm], 85, 19, 0);
  add(new THREE.BoxGeometry(70, 26, 70), M({ map: panelTex('#C6CDD4', 'rgba(0,0,0,.1)') }), 195, 13, -10);
  add(new THREE.BoxGeometry(60, 16, 18), M({ color: '#6FA7D8', metalness: .9, roughness: .08, transparent: true, opacity: .85, emissive: '#7FC4FF', emissiveIntensity: .35 }), 85, 8, 58);
  const cool = M({ color: '#D9DEE3', metalness: .5, roughness: .4 }), fanM = M({ color: '#2A3138', metalness: .6 });
  const fans = [];
  for (let i = 0; i < 7; i++) for (let j = 0; j < 3; j++) {
    const x = -195 + i * 28, z = -75 + j * 44;
    add(new THREE.BoxGeometry(20, 7, 20), cool, x, 55.5, z);
    fans.push(add(new THREE.BoxGeometry(14, .8, 2.2), fanM, x, 59.4, z, false));
  }
  for (let i = 0; i < 4; i++) add(new THREE.BoxGeometry(22, 6, 16), cool, 30 + i * 36, 41, 0);
  const leds = [];
  for (let k = 0; k < 3; k++) { const mat = new THREE.MeshBasicMaterial({ color: '#46D9FF' }); leds.push(mat); add(new THREE.BoxGeometry(212, 1.2, .6), mat, -110, 14 + k * 14, 35.4, false); }
  const ledSide = new THREE.MeshBasicMaterial({ color: '#46D9FF' }); leds.push(ledSide);
  add(new THREE.BoxGeometry(152, 1.2, .6), ledSide, 85, 36, 48.4, false);
  // 2단계(계획)
  const g2 = new THREE.BoxGeometry(360, 50, 100);
  add(g2, M({ color: '#9FB6D6', transparent: true, opacity: .16, depthWrite: false }), -30, 25, -190, false);
  const edge = new THREE.LineSegments(new THREE.EdgesGeometry(g2), new THREE.LineBasicMaterial({ color: '#BFE6FF', transparent: true, opacity: .9 }));
  edge.position.set(-30, 25, -190); scene.add(edge);
  // 변전소
  add(new THREE.BoxGeometry(80, 2, 60), M({ color: '#8C939A' }), 200, 1.5, 120, false);
  const tr = M({ color: '#5E6873', metalness: .5, roughness: .5 });
  for (let i = 0; i < 3; i++) { add(new THREE.BoxGeometry(14, 16, 12), tr, 175 + i * 22, 9, 112); add(new THREE.CylinderGeometry(1, 1, 34, 8), M({ color: '#B8BDC2' }), 175 + i * 22, 17, 136); }
  // 발전소(부지 옆 땅 위)
  add(new THREE.BoxGeometry(160, 70, 90), M({ map: panelTex('#C9CFD5', 'rgba(0,0,0,.1)') }), 390, 35, -170);
  add(new THREE.CylinderGeometry(8, 12, 200, 28), M({ color: '#ECEFF2' }), 450, 100, -215);
  for (let k = 0; k < 2; k++) add(new THREE.CylinderGeometry(8.2, 8.6 + k * .4, 14, 28), M({ color: '#D63A2C' }), 450, 186 - k * 30, -215);
  const beacon = new THREE.MeshBasicMaterial({ color: '#FF3B30' });
  add(new THREE.SphereGeometry(2.6, 12, 10), beacon, 450, 202, -215, false);
  // 나무·가로등
  const leafs = [M({ color: '#3D7A3A' }), M({ color: '#4E8C45' }), M({ color: '#2F6A34' })], trunk = M({ color: '#6B4E2E' });
  function tree(x, z, s) { add(new THREE.CylinderGeometry(1, 1.4, 7 * s, 6), trunk, x, 3.5 * s, z); add(new THREE.IcosahedronGeometry(7.5 * s, 1), leafs[(Math.random() * 3) | 0], x, 12 * s, z); }
  for (let x = -240; x <= 240; x += 20) tree(x, 182, R(.85, 1.15));
  for (let z = -180; z <= 170; z += 22) { tree(262, z, R(.85, 1.15)); tree(-262, z, R(.85, 1.15)); }
  const lampM = new THREE.MeshBasicMaterial({ color: '#FFD9A0' });
  for (let x = -260; x <= 260; x += 52) { add(new THREE.CylinderGeometry(.5, .5, 14, 6), M({ color: '#444' }), x, 7, 214); add(new THREE.SphereGeometry(1.6, 8, 6), lampM, x, 14.5, 214, false); }
  // 달리는 차
  const cars = [];
  for (let i = 0; i < 6; i++) {
    const g = new THREE.Group(); g.add(new THREE.Mesh(new THREE.BoxGeometry(11, 4.5, 6), M({ color: carCols[i % 5], metalness: .6, roughness: .3 })));
    const hl = new THREE.Mesh(new THREE.BoxGeometry(.6, 1.4, 4.6), new THREE.MeshBasicMaterial({ color: '#FFF3C4' })); hl.position.x = 5.8; g.add(hl);
    const tl = new THREE.Mesh(new THREE.BoxGeometry(.6, 1.4, 4.6), new THREE.MeshBasicMaterial({ color: '#FF2D2D' })); tl.position.x = -5.8; g.add(tl);
    g.position.set(R(-900, 900), 3, i % 2 ? 196 : 205); g.userData = { v: (i % 2 ? -1 : 1) * R(1.4, 2.2) }; if (i % 2) g.rotation.y = Math.PI;
    scene.add(g); cars.push(g);
  }

  const comp = new EffectComposer(renderer);
  comp.addPass(new RenderPass(scene, cam));
  comp.addPass(new UnrealBloomPass(new THREE.Vector2(W(), H()), .55, .6, .82));
  comp.addPass(new OutputPass());

  const tags = [];
  function tag(text, p, color) {
    const d = document.createElement('div'); d.textContent = text;
    d.style.cssText = 'position:absolute;z-index:1;transform:translate(-50%,-100%);white-space:nowrap;font:800 13px/1.2 Pretendard,system-ui,sans-serif;color:#fff;background:' + color + ';padding:4px 11px;border-radius:999px;box-shadow:0 3px 10px rgba(0,0,0,.35);border:1.5px solid rgba(255,255,255,.7);pointer-events:none';
    el.appendChild(d); tags.push([d, new THREE.Vector3(p[0], p[1], p[2])]);
  }
  tag('1단계 · 데이터홀', [-150, 78, 20], 'rgba(185,71,31,.95)');
  tag('1단계 · 모듈동', [85, 58, 10], 'rgba(27,58,107,.95)');
  tag('2단계(계획)', [-30, 72, -205], 'rgba(90,110,140,.9)');
  tag('변전', [200, 40, 125], 'rgba(183,121,31,.95)');
  tag('발전소', [450, 225, -215], 'rgba(70,80,95,.9)');

  let t = 0, alive = true, last = performance.now();
  const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); comp.setSize(W(), H()); cam.aspect = W() / H(); cam.updateProjectionMatrix(); });
  ro.observe(el);
  function frame(now) {
    if (!alive || !el.isConnected) { alive = false; ro.disconnect(); renderer.dispose(); return; }
    const dt = Math.min(50, now - last) / 16.7; last = now; t += 0.0022 * dt;
    const a = t * 0.9, r = 780;   // 건물(1단계 캠퍼스) 가운데를 한 바퀴씩 계속 돎
    cam.position.set(Math.sin(a) * r - 20, 270 + Math.sin(t * 1.7) * 20, Math.cos(a) * r - 60);
    cam.lookAt(-20, 25, -60);
    fans.forEach((f) => { f.rotation.y += .25 * dt; });
    leds.forEach((m, i) => { const k = .5 + .5 * Math.sin(now / 260 - i * .9); m.color.setRGB(.15 + .2 * k, .55 + .4 * k, 1); });
    beacon.color.setRGB(Math.sin(now / 400) > 0 ? 1 : .25, .1, .08);
    glit.material.opacity = .25 + .1 * Math.sin(now / 700);
    cars.forEach((c) => { c.position.x += c.userData.v * dt; if (c.position.x > 1000) c.position.x = -1000; if (c.position.x < -1000) c.position.x = 1000; });
    comp.render();
    const w = W(), h = H(), v = new THREE.Vector3();
    tags.forEach(([d, p]) => { v.copy(p).project(cam); d.style.left = ((v.x + 1) / 2 * w) + 'px'; d.style.top = ((1 - v.y) / 2 * h) + 'px'; d.style.display = v.z < 1 ? '' : 'none'; });
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return { stop() { alive = false; } };
}
