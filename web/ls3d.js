// 동해시 법정동 산사태 3D 지도 — 법정동 경계를 세워서(발령·예측·실황 동은 높고 진하게) 천천히 돎
import * as THREE from './vendor/three/three.module.min.js';
import { EffectComposer } from './vendor/three/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from './vendor/three/jsm/postprocessing/RenderPass.js';
import { UnrealBloomPass } from './vendor/three/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from './vendor/three/jsm/postprocessing/OutputPass.js';

// feats: GeoJSON Feature[] (EPSG:4326, properties.cd 8자리·name), kind: {cd: '경보'|'주의보'|...}, tiles: [{url, w, s, e, n}]
export function mount(el, feats, kind, tiles) {  // eslint-disable-line
  const W = () => Math.max(200, el.clientWidth), H = () => Math.max(160, el.clientHeight);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); renderer.setSize(W(), H());
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.domElement.style.cssText = 'display:block;width:100%;height:100%';
  el.style.position = 'relative'; el.appendChild(renderer.domElement);
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, W() / H(), 1, 20000);
  scene.background = new THREE.Color('#0F2036'); scene.fog = new THREE.Fog('#0F2036', 2600, 6500);

  // 위경도 → 평면(m/10)
  // 화면 범위 = 발령·예측·실황 동만(여러 곳이면 모두 들어가게). 둘레 동은 범위 안에 걸치는 것만 흐리게.
  const hit = feats.filter((f) => kind[f.properties.cd]);
  let w = 180, e = -180, s = 90, n = -90;
  (hit.length ? hit : feats).forEach((f) => ring(f.geometry).forEach((r) => r.forEach(([x, y]) => { w = Math.min(w, x); e = Math.max(e, x); s = Math.min(s, y); n = Math.max(n, y); })));
  const mx = Math.max(e - w, n - s) * 0.35 + 0.004;
  feats = feats.filter((f) => kind[f.properties.cd] || ring(f.geometry).some((r) => r.some(([x, y]) => x > w - mx && x < e + mx && y > s - mx && y < n + mx)));
  const lon0 = (w + e) / 2, lat0 = (s + n) / 2, kx = Math.cos(lat0 * Math.PI / 180) * 11132, ky = 11054;
  const P = (x, y) => [(x - lon0) * kx, -(y - lat0) * ky];
  function ring(g) { return g.type === 'Polygon' ? g.coordinates : g.type === 'MultiPolygon' ? [].concat(...g.coordinates) : []; }
  function polys(g) { return g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : []; }

  scene.add(new THREE.HemisphereLight('#9FB8E0', '#1A2638', 1.1));
  const sun = new THREE.DirectionalLight('#CFE0FF', 1.3); sun.position.set(-600, 1200, 700); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -1500, right: 1500, top: 1500, bottom: -1500, far: 4000 }); scene.add(sun);

  // 바닥: 지도 타일(같은 곳에 저장된 OSM)
  (tiles || []).forEach((t) => {
    const a = P(t.w, t.n), b = P(t.e, t.s);
    new THREE.TextureLoader().load(t.url, (tx) => {
      tx.colorSpace = THREE.SRGBColorSpace;
      const m = new THREE.Mesh(new THREE.PlaneGeometry(b[0] - a[0], b[1] - a[1]), new THREE.MeshStandardMaterial({ map: tx, roughness: 1, color: '#5E7595' }));
      m.rotation.x = -Math.PI / 2; m.position.set((a[0] + b[0]) / 2, -0.5, (a[1] + b[1]) / 2); m.receiveShadow = true; scene.add(m);
    });
  });

  const EXT = Math.max((e - w) * kx, (n - s) * ky, 300);
  const COL = { '경보': '#D62F2F', '예비경보': '#F06A1D', '주의보': '#F2A516' };
  const tags = [], pulse = [];
  feats.forEach((f) => {
    const k = kind[f.properties.cd], h = (k === '경보' ? .09 : k ? .065 : .01) * EXT;
    const top = k ? COL[k] || '#F2A516' : '#9CC7A4';
    polys(f.geometry).forEach((pg) => {
      const sh = new THREE.Shape(pg[0].map(([x, y]) => { const p = P(x, y); return new THREE.Vector2(p[0], -p[1]); }));
      pg.slice(1).forEach((hole) => sh.holes.push(new THREE.Path(hole.map(([x, y]) => { const p = P(x, y); return new THREE.Vector2(p[0], -p[1]); }))));
      const g = new THREE.ExtrudeGeometry(sh, { depth: h, bevelEnabled: false }); g.rotateX(-Math.PI / 2);
      const m = new THREE.Mesh(g, k ? [new THREE.MeshStandardMaterial({ color: top, emissive: top, emissiveIntensity: .9, roughness: .4 }), new THREE.MeshStandardMaterial({ color: top, emissive: top, emissiveIntensity: .45, roughness: .5 })]
        : [new THREE.MeshStandardMaterial({ color: '#2E5E7E', transparent: true, opacity: .45, roughness: .2, metalness: .3 }), new THREE.MeshStandardMaterial({ color: '#1E4560', transparent: true, opacity: .35 })]);
      m.castShadow = !!k; m.receiveShadow = true; scene.add(m);
      if (k) pulse.push(m);
      const edge = new THREE.LineSegments(new THREE.EdgesGeometry(g, 30), new THREE.LineBasicMaterial({ color: k ? '#FFE0C2' : '#6FE3FF', transparent: true, opacity: k ? .95 : .8 })); scene.add(edge);
      if (k) pulse.push(edge);
    });
    // 이름표: 가장 큰 고리의 가운데
    let cx = 0, cy = 0, c = 0; ring(f.geometry)[0].forEach(([x, y]) => { cx += x; cy += y; c++; });
    const p = P(cx / c, cy / c), d = document.createElement('div');
    d.textContent = f.properties.name + (k ? ' · ' + k : '');
    d.style.cssText = 'position:absolute;transform:translate(-50%,-100%);white-space:nowrap;pointer-events:none;font:800 ' + (k ? 16 : 12) + 'px Pretendard,system-ui,sans-serif;padding:' + (k ? '5px 12px' : '1px 7px') + ';border-radius:999px;color:' + (k ? '#fff' : '#CFEFFF') + ';background:' + (k ? COL[k] || '#F2A516' : 'rgba(10,30,50,.6)') + ';border:1px solid ' + (k ? 'rgba(255,255,255,.8)' : 'rgba(111,227,255,.5)') + ';box-shadow:0 0 ' + (k ? '18px ' + (COL[k] || '#F2A516') : '6px rgba(0,0,0,.4)');
    el.appendChild(d); tags.push([d, new THREE.Vector3(p[0], h + 6, p[1]), !!k]);
  });

  // 빗줄기(호우 느낌)
  const RN = 1500, rp = new Float32Array(RN * 6), ext = Math.max((e - w) * kx, (n - s) * ky) * 0.8;
  for (let i = 0; i < RN; i++) { const x = (Math.random() - .5) * 2 * ext, z = (Math.random() - .5) * 2 * ext, y = Math.random() * 900; rp.set([x, y, z, x - 4, y - 28, z], i * 6); }
  const rg = new THREE.BufferGeometry(); rg.setAttribute('position', new THREE.BufferAttribute(rp, 3));
  scene.add(new THREE.LineSegments(rg, new THREE.LineBasicMaterial({ color: '#9FC7FF', transparent: true, opacity: .25 })));
  const comp = new EffectComposer(renderer); comp.addPass(new RenderPass(scene, cam));
  comp.addPass(new UnrealBloomPass(new THREE.Vector2(W(), H()), .9, .5, .6)); comp.addPass(new OutputPass());
  const R0 = Math.max((e - w) * kx, (n - s) * ky, 300) * 1.9;
  let t = 0, alive = true, last = performance.now();
  const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); comp.setSize(W(), H()); cam.aspect = W() / H(); cam.updateProjectionMatrix(); }); ro.observe(el);
  function frame(now) {
    if (!alive || !el.isConnected) { alive = false; ro.disconnect(); renderer.dispose(); return; }
    t += Math.min(50, now - last) * 0.00006; last = now;
    const a = t * Math.PI * 2;
    cam.position.set(Math.sin(a) * R0, R0 * 0.8, Math.cos(a) * R0); cam.lookAt(0, 20, 0);
    const pa = rg.attributes.position.array;
    for (let i = 0; i < RN; i++) { let y = pa[i * 6 + 1] - 14; if (y < 0) y += 900; pa[i * 6 + 1] = y; pa[i * 6 + 4] = y - 28; }
    rg.attributes.position.needsUpdate = true;
    const pz = 1 + .12 * Math.sin(now / 380);
    pulse.forEach((o) => { o.scale.y = pz; });
    comp.render();
    const v = new THREE.Vector3(), ww = W(), hh = H();
    tags.forEach(([d, p]) => { v.copy(p).project(cam); d.style.left = ((v.x + 1) / 2 * ww) + 'px'; d.style.top = ((1 - v.y) / 2 * hh) + 'px'; d.style.display = v.z < 1 ? '' : 'none'; });
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return { stop() { alive = false; } };
}
