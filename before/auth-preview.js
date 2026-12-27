// 미리보기 전용: 로그인 없이 시연용 가짜 값(data/data.js)으로 화면만 보여 줌. 시장실 사이트에는 올리지 않음.
window.DHAuth = { gate: function () { return Promise.resolve(); }, loadData: function () { return Promise.resolve(window.DONGHAE_DATA); },
  logout: function () { return Promise.resolve(); }, fatal: function (e) { document.body.insertAdjacentHTML('beforeend', '<pre style="position:fixed;top:0;left:0;z-index:9999;background:#fff">' + e + '</pre>'); },
  client: { storage: { from: function () { return { download: function () { return Promise.resolve({ data: null, error: 'preview' }); } }; } } } };

// 미리보기 점검용(?full): 실제 메뉴 전부로 위쪽 줄 폭 확인
if (/full/.test(location.search)) {
  var _M = [{"id": "main", "label": "한눈에 보기", "show": true}, {"id": "admin", "label": "인구", "show": true}, {"id": "economy", "label": "경제", "show": true}, {"id": "port", "label": "항만"}, {"id": "rail", "label": "철도"}, {"id": "welfare", "label": "보건 및 의료", "show": true}, {"id": "social", "label": "복지", "show": true}, {"id": "tour", "label": "관광", "show": true}, {"id": "finance", "label": "예산", "show": true}, {"id": "land", "label": "토지 및 건축", "show": true}, {"id": "traffic", "label": "교통", "show": true}, {"id": "agri", "label": "농업 및 수산", "show": true}, {"id": "env", "label": "환경", "show": true}, {"id": "water", "label": "상하수도", "show": true, "more": true}, {"id": "power", "label": "에너지·전력", "show": true, "more": true}, {"id": "fire", "label": "재난 및 산불"}, {"id": "flow", "label": "흘러가기", "show": true}];
  var _ld = window.DHAuth.loadData;
  window.DHAuth.loadData = function () { return _ld().then(function (d) { d.menu = _M; return d; }); };
  if (/dbg/.test(location.search)) setTimeout(function () {
    var n = document.getElementById('nav'), h = document.querySelector('header'), r = document.querySelector('header .hright'), b = document.querySelector('header .brand');
    var w = 0; [].forEach.call(n.children, function (c) { w += c.getBoundingClientRect().width; });
    var s = document.getElementById('stage').getBoundingClientRect().width / 1920;
    var t = 'nav ' + n.scrollWidth + '/' + n.clientWidth + ' · items ' + Math.round(w / s) + ' · header ' + h.scrollWidth + '/' + h.clientWidth + ' · brand ' + Math.round(b.getBoundingClientRect().width / s) + ' · right ' + Math.round(r.getBoundingClientRect().width / s) + ' · font ' + getComputedStyle(n.children[0]).fontFamily.slice(0, 30) + ' · loaded ' + document.fonts.check('25px "Pretendard Variable"');
    document.body.insertAdjacentHTML('beforeend', '<div id="dbg" style="position:fixed;left:0;bottom:0;z-index:9999;background:#000;color:#0f0;font:16px monospace;padding:6px">' + t + '</div>');
  }, 3500);
}
