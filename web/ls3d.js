// 동해시 법정동 산사태 3D 지도 — 법정동 경계를 세워서(발령·예측·실황 동은 높고 진하게) 천천히 돎
import * as THREE from './vendor/three/three.module.min.js';

// feats: GeoJSON Feature[] (EPSG:4326, properties.cd 8자리·name), kind: {cd: '경보'|'주의보'|...}, tiles: [{url, w, s, e, n}]
export function mount(el, feats, kind, tiles) {
  const W = () => Math.max(200, el.clientWidth), H = () => Math.max(160, el.clientHeight);
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1)); renderer.setSize(W(), H());
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.domElement.style.cssText = 'display:block;width:100%;height:100%';
  el.style.position = 'relative'; el.appendChild(renderer.domElement);
  const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(32, W() / H(), 1, 20000);

  // 위경도 → 평면(m/10)
  let w = 180, e = -180, s = 90, n = -90;
  feats.forEach((f) => ring(f.geometry).forEach((r) => r.forEach(([x, y]) => { w = Math.min(w, x); e = Math.max(e, x); s = Math.min(s, y); n = Math.max(n, y); })));
  const lon0 = (w + e) / 2, lat0 = (s + n) / 2, kx = Math.cos(lat0 * Math.PI / 180) * 11132, ky = 11054;
  const P = (x, y) => [(x - lon0) * kx, -(y - lat0) * ky];
  function ring(g) { return g.type === 'Polygon' ? g.coordinates : g.type === 'MultiPolygon' ? [].concat(...g.coordinates) : []; }
  function polys(g) { return g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : []; }

  scene.add(new THREE.HemisphereLight('#FFFFFF', '#8FA3B8', 1.2));
  const sun = new THREE.DirectionalLight('#FFFFFF', 1.6); sun.position.set(-600, 1200, 700); sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -1500, right: 1500, top: 1500, bottom: -1500, far: 4000 }); scene.add(sun);

  // 바닥: 지도 타일(같은 곳에 저장된 OSM)
  (tiles || []).forEach((t) => {
    const a = P(t.w, t.n), b = P(t.e, t.s);
    new THREE.TextureLoader().load(t.url, (tx) => {
      tx.colorSpace = THREE.SRGBColorSpace;
      const m = new THREE.Mesh(new THREE.PlaneGeometry(b[0] - a[0], b[1] - a[1]), new THREE.MeshStandardMaterial({ map: tx, roughness: 1 }));
      m.rotation.x = -Math.PI / 2; m.position.set((a[0] + b[0]) / 2, -0.5, (a[1] + b[1]) / 2); m.receiveShadow = true; scene.add(m);
    });
  });

  const COL = { '경보': '#D62F2F', '예비경보': '#F06A1D', '주의보': '#F2A516' };
  const tags = [];
  feats.forEach((f) => {
    const k = kind[f.properties.cd], h = k === '경보' ? 140 : k ? 100 : 18;
    const top = k ? COL[k] || '#F2A516' : '#9CC7A4';
    polys(f.geometry).forEach((pg) => {
      const sh = new THREE.Shape(pg[0].map(([x, y]) => { const p = P(x, y); return new THREE.Vector2(p[0], -p[1]); }));
      pg.slice(1).forEach((hole) => sh.holes.push(new THREE.Path(hole.map(([x, y]) => { const p = P(x, y); return new THREE.Vector2(p[0], -p[1]); }))));
      const g = new THREE.ExtrudeGeometry(sh, { depth: h, bevelEnabled: false }); g.rotateX(-Math.PI / 2);
      const m = new THREE.Mesh(g, [new THREE.MeshStandardMaterial({ color: top, roughness: .55, transparent: !k, opacity: k ? 1 : .55, emissive: k ? top : '#000', emissiveIntensity: k ? .25 : 0 }),
        new THREE.MeshStandardMaterial({ color: new THREE.Color(top).multiplyScalar(.7), roughness: .7, transparent: !k, opacity: k ? 1 : .55 })]);
      m.castShadow = !!k; m.receiveShadow = true; scene.add(m);
      const edge = new THREE.LineSegments(new THREE.EdgesGeometry(g, 30), new THREE.LineBasicMaterial({ color: '#FFFFFF', transparent: true, opacity: .9 })); scene.add(edge);
    });
    // 이름표: 가장 큰 고리의 가운데
    let cx = 0, cy = 0, c = 0; ring(f.geometry)[0].forEach(([x, y]) => { cx += x; cy += y; c++; });
    const p = P(cx / c, cy / c), d = document.createElement('div');
    d.textContent = f.properties.name + (k ? ' · ' + k : '');
    d.style.cssText = 'position:absolute;transform:translate(-50%,-100%);white-space:nowrap;pointer-events:none;font:800 ' + (k ? 15 : 12) + 'px Pretendard,system-ui,sans-serif;padding:' + (k ? '4px 10px' : '1px 6px') + ';border-radius:999px;color:' + (k ? '#fff' : '#1B2A3D') + ';background:' + (k ? COL[k] || '#F2A516' : 'rgba(255,255,255,.8)') + ';box-shadow:0 2px 6px rgba(0,0,0,.25)';
    el.appendChild(d); tags.push([d, new THREE.Vector3(p[0], h + 6, p[1]), !!k]);
  });

  const R0 = Math.max((e - w) * kx, (n - s) * ky) * 1.2;
  let t = 0, alive = true, last = performance.now();
  const ro = new ResizeObserver(() => { renderer.setSize(W(), H()); cam.aspect = W() / H(); cam.updateProjectionMatrix(); }); ro.observe(el);
  function frame(now) {
    if (!alive || !el.isConnected) { alive = false; ro.disconnect(); renderer.dispose(); return; }
    t += Math.min(50, now - last) * 0.00006; last = now;
    const a = t * Math.PI * 2;
    cam.position.set(Math.sin(a) * R0, R0 * 0.8, Math.cos(a) * R0); cam.lookAt(0, 20, 0);
    renderer.render(scene, cam);
    const v = new THREE.Vector3(), ww = W(), hh = H();
    tags.forEach(([d, p]) => { v.copy(p).project(cam); d.style.left = ((v.x + 1) / 2 * ww) + 'px'; d.style.top = ((1 - v.y) / 2 * hh) + 'px'; d.style.display = v.z < 1 ? '' : 'none'; });
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  return { stop() { alive = false; } };
}
