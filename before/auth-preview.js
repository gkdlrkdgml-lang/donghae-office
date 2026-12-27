// 미리보기 전용: 로그인 없이 시연용 가짜 값(data/data.js)으로 화면만 보여 줌. 시장실 사이트에는 올리지 않음.
window.DHAuth = { gate: function () { return Promise.resolve(); }, loadData: function () { return Promise.resolve(window.DONGHAE_DATA); },
  logout: function () { return Promise.resolve(); }, fatal: function (e) { document.body.insertAdjacentHTML('beforeend', '<pre style="position:fixed;top:0;left:0;z-index:9999;background:#fff">' + e + '</pre>'); },
  client: { storage: { from: function () { return { download: function () { return Promise.resolve({ data: null, error: 'preview' }); } }; } } } };
