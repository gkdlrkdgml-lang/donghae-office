// 동해시 3D 관광지도 — 위성지도 바닥 위에 관광지별 빛기둥(높이·색 = 그날 집중률), 붐비는 곳은 바닥 물결이 빨리 퍼짐
import * as THREE from './vendor/three/three.module.min.js';
import { EffectComposer } from './vendor/three/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from './vendor/three/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from './vendor/three/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from './vendor/three/jsm/postprocessing/OutputPass.js';

// opt: { tiles: [{url, alt, w, s, e, n}], pts: [{name, lat, lng, v, col, rank}], sel, ang, spin, onPick(name), onAng(a) }
export function mount(el, opt) {
  const W = () => Math.max(200, el.clientWidth), H = () => Math.max(160, el.clientHeight);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0;
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); renderer.setSize(W(), H());
  renderer.domElement.style.cssText = 'display:block;width:100%;height:100%;cursor:grab';
  el.style.position = 'relative'; el.appendChild(renderer.domElement);
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(34, W() / H(), 1, 30000);

  // 하늘: 저녁 남색 → 수평선 주황(동해 바다 쪽 노을)
  const sky = document.createElement('canvas'); sky.width = 4; sky.height = 256;
  const sg = sky.getContext('2d'), gr = sg.createLinearGradient(0, 0, 0, 256);
  gr.addColorStop(0, '#0B1A33'); gr.addColorStop(.55, '#26406B'); gr.addColorStop(.85, '#C97C5D'); gr.addColorStop(1, '#F2B880');
  sg.fillStyle = gr; sg.fillRect(0, 0, 4, 256);
  const skyT = new THREE.CanvasTexture(sky); skyT.colorSpace = THREE.SRGBColorSpace; scene.background = skyT;
  scene.fog = new THREE.Fog('#3A4F78', 2600, 7000);

  // 위경도 → 평면(1 = 10m)
  const T = opt.tiles || [];
  let w = 180, e = -180, s = 90, n = -90;
  T.forEach((t) => { w = Math.min(w, t.w); e = Math.max(e, t.e); s = Math.min(s, t.s); n = Math.max(n, t.n); });
  const lon0 = (w + e) / 2, lat0 = (s + n) / 2, kx = Math.cos(lat0 * Math.PI / 180) * 11132, ky = 11054;
  const P = (x, y) => [(x - lon0) * kx, -(y - lat0) * ky];
  const EXT = Math.max((e - w) * kx, (n - s) * ky);

  scene.add(new THREE.HemisphereLight('#BFD3F2', '#2A2F3A', 1.15));
  const sun = new THREE.DirectionalLight('#FFD9B0', 1.6); sun.position.set(EXT, EXT * .6, -EXT * .3); scene.add(sun);

  // 바닥: 브이월드 위성(없으면 일반 지도) — 둘레는 어두운 바다색 판
  const far = new THREE.Mesh(new THREE.PlaneGeometry(EXT * 8, EXT * 8), new THREE.MeshBasicMaterial({ color: '#14304F' }));
  far.rotation.x = -Math.PI / 2; far.position.y = -2; scene.add(far);
  const loader = new THREE.TextureLoader();
  T.forEach((t) => {
    const a = P(t.w, t.n), b = P(t.e, t.s);
    // 먼저 일반 지도(저장해 둔 OSM), 위성(브이월드)이 불러지면 위성으로 바꿈
    const mat = new THREE.MeshStandardMaterial({ roughness: .95, color: '#9FB0C8' });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(b[0] - a[0] + .6, b[1] - a[1] + .6), mat);
    m.rotation.x = -Math.PI / 2; m.position.set((a[0] + b[0]) / 2, 0, (a[1] + b[1]) / 2);
    const put = (tx, sat) => { tx.colorSpace = THREE.SRGBColorSpace; tx.anisotropy = 8; mat.map = tx; mat.color.set(sat ? '#D8E0EC' : '#9FB0C8'); mat.needsUpdate = true; if (!m.parent) scene.add(m); };
    loader.load(t.url, (tx) => put(tx), undefined, () => { if (t.alt) loader.load(t.alt, (tx) => put(tx)); });
    if (t.sat) loader.load(t.sat, (tx) => put(tx, true));
  });

  // 빛기둥
  const DEEP = { '#BFE3CC': '#2FB37A', '#F6D57A': '#F2C230' };   // 화면 표 색은 연해서 기둥은 진하게
  const R = EXT * .0055, HMAX = EXT * .2, picks = [], rings = [], tags = [];
  (opt.pts || []).forEach((p) => {
    const [x, z] = P(p.lng, p.lat), v = Math.max(0, Math.min(100, p.v || 0)), h = Math.max(.03, v / 100) * HMAX;
    const col = new THREE.Color(DEEP[p.col] || p.col), on = opt.sel === p.name;
    const g = new THREE.Group(); g.position.set(x, 0, z);
    const core = new THREE.Mesh(new THREE.CylinderGeometry(R, R * 1.15, h, 32, 1, false),
      new THREE.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: on ? .9 : .45, roughness: .35, metalness: .1 }));
    core.position.y = h / 2; core.userData.name = p.name; g.add(core); picks.push(core);
    const glow = new THREE.Mesh(new THREE.CylinderGeometry(R * 1.9, R * 2.2, h * 1.02, 32, 1, true),
      new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: on ? .22 : .1, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
    glow.position.y = h / 2; g.add(glow);
    const cap = new THREE.Mesh(new THREE.CylinderGeometry(R * 1.25, R * 1.25, R * .35, 32), new THREE.MeshBasicMaterial({ color: col.clone().multiplyScalar(1.6) }));
    cap.position.y = h; g.add(cap);
    if (on) {
      const beam = new THREE.Mesh(new THREE.CylinderGeometry(R * .25, R * .25, HMAX * 1.4, 16, 1, true),
        new THREE.MeshBasicMaterial({ color: '#FFFFFF', transparent: true, opacity: .35, depthWrite: false, blending: THREE.AdditiveBlending }));
      beam.position.y = h + HMAX * .7; g.add(beam);
    }
    // 바닥 물결: 붐빌수록 빨리·크게
    for (let i = 0; i < 2; i++) {
      const r = new THREE.Mesh(new THREE.RingGeometry(R * 1.5, R * 1.9, 48), new THREE.MeshBasicMaterial({ color: col, transparent: true, opacity: .6, side: THREE.DoubleSide, depthWrite: false, blending: THREE.AdditiveBlending }));
      r.rotation.x = -Math.PI / 2; r.position.y = 1.5; g.add(r); rings.push([r, i / 2, .25 + v / 100 * .9, 1 + v / 100 * 2.5]);
    }
    scene.add(g);
    if (!on && p.rank >= 12) { return; }   // 이름은 붐비는 12곳 + 고른 곳만
    const big = on || p.rank < 5, d = document.createElement('div');
    d.innerHTML = '<b>' + p.name + '</b>' + (big ? '<span style="margin-left:6px;padding:1px 8px;border-radius:999px;background:' + p.col + ';color:' + (p.fg || '#fff') + '">' + Math.round(v) + '</span>' : '');
    d.style.cssText = 'position:absolute;transform:translate(-50%,-100%);white-space:nowrap;cursor:pointer;font:800 ' + (big ? (on ? 19 : 16) : 12) + 'px Pretendard,system-ui,sans-serif;padding:' + (big ? '4px 10px' : '1px 6px') +
      ';border-radius:10px;color:#fff;background:' + (on ? 'rgba(31,111,209,.92)' : big ? 'rgba(12,24,44,.78)' : 'rgba(12,24,44,.5)') + ';border:1px solid ' + (on ? '#fff' : 'rgba(255,255,255,.25)') + ';box-shadow:0 4px 14px rgba(0,0,0,.35);z-index:' + (on ? 3 : big ? 2 : 1);
    d.onclick = () => opt.onPick && opt.onPick(p.name);
    el.appendChild(d); tags.push([d, new THREE.Vector3(x, h + R * 1.2, z)]);
  });

  const comp = new EffectComposer(renderer); comp.addPass(new RenderPass(scene, cam));
  comp.addPass(new UnrealBloomPass(new THREE.Vector2(W(), H()), .4, .35, .82)); comp.addPass(new OutputPass());

  // 카메라: 자동으로 천천히 돎 · 끌면 돌리기 · 휠로 확대
  let ang = opt.ang || 0, spin = opt.spin !== false, dist = EXT * 1.25, tilt = .6, alive = true, last = performance.now(), drag = null, moved = 0;
  const cv = renderer.domElement;
  cv.addEventListener('pointerdown', (ev) => { drag = [ev.clientX, ev.clientY, ang, tilt]; moved = 0; cv.style.cursor = 'grabbing'; cv.setPointerCapture(ev.pointerId); });
  cv.addEventListener('pointermove', (ev) => {
    if (!drag) return; const dx = ev.clientX - drag[0], dy = ev.clientY - drag[1]; moved = Math.max(moved, Math.abs(dx) + Math.abs(dy));
    ang = drag[2] - dx * .006; tilt = Math.max(.25, Math.min(1.25, drag[3] + dy * .004));
  });
  cv.addEventListener('pointerup', (ev) => {
    cv.style.cursor = 'grab'; const was = drag; drag = null;
    if (was && moved < 5) { // 누름 = 기둥 고르기
      const r = cv.getBoundingClientRect(), m = new THREE.Vector2((ev.clientX - r.left) / r.width * 2 - 1, -(ev.clientY - r.top) / r.height * 2 + 1);
      const rc = new THREE.Raycaster(); rc.setFromCamera(m, cam); const hit = rc.intersectObjects(picks)[0];
      if (hit && opt.onPick) opt.onPick(hit.object.userData.name);
    }
  });
  cv.addEventListener('wheel', (ev) => { ev.preventDefault(); dist = Math.max(EXT * .35, Math.min(EXT * 2.2, dist * (ev.deltaY > 0 ? 1.1 : .9))); }, { passive: false });

  const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); comp.setSize(W(), H()); cam.aspect = W() / H(); cam.updateProjectionMatrix(); }); ro.observe(el);
  function frame(now) {
    if (!alive || !el.isConnected) { alive = false; ro.disconnect(); renderer.dispose(); return; }
    const dt = Math.min(60, now - last) / 1000; last = now;
    if (spin && !drag) ang += dt * .05;
    if (opt.onAng) opt.onAng(ang);
    cam.position.set(Math.sin(ang) * dist * Math.cos(tilt), dist * Math.sin(tilt), Math.cos(ang) * dist * Math.cos(tilt)); cam.lookAt(0, 0, 0);
    rings.forEach(([r, ph, sp, sc]) => { const k = ((now / 1000) * sp + ph) % 1; r.scale.setScalar(1 + k * sc); r.material.opacity = .6 * (1 - k); });
    comp.render();
    const v = new THREE.Vector3(), ww = W(), hh = H();
    tags.forEach(([d, p]) => { if (!d) return; v.copy(p).project(cam); d.style.left = ((v.x + 1) / 2 * ww) + 'px'; d.style.top = ((1 - v.y) / 2 * hh) + 'px'; d.style.display = v.z < 1 && Math.abs(v.x) < 1.1 && Math.abs(v.y) < 1.1 ? '' : 'none'; });
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return {
    stop() { alive = false; },
    setSpin(b) { spin = b; },
    turn(d) { ang += d; },
  };
}
