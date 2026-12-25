import time
"""점검 스크립트: 키를 넣은 뒤 한 번 실행합니다.

각 API를 동해시 기준으로 한 번씩 불러서
  - 성공/실패, 오류 코드
  - 응답에 들어 있는 항목 이름(영문) 목록
  - 첫 번째 줄 예시
를 화면에 보여주고 probe_결과.txt 로 저장합니다. 이 파일을 Claude에게 보내 주시면 settings.json을 맞춰 드립니다.
(키 값은 파일에 남기지 않습니다.)
"""
import json
import urllib.parse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from common import (settings, codes, load_env, http_get, parse_body, find_items, check_error, ym_shift, now, ROOT)  # noqa: E402

lines = []


def say(s=''):
    print(s)
    lines.append(s)


def probe(name, src, extra):
    say('=' * 70)
    say('[%s] %s' % (name, src.get('url') or '(주소 없음)'))
    key = os.environ.get(src.get('key_env', ''), '').strip()
    say('  키 형태: 길이 %d, %%포함=%s, 끝이 ==: %s' % (len(key), '%' in key, key.endswith('==')))
    if '%' in key:
        import urllib.parse
        key = urllib.parse.unquote(key)
    if not key:
        say('  → .env에 %s 가 없습니다' % src.get('key_env'))
        return
    if not src.get('url'):
        say('  → settings.json에 요청 주소가 아직 없습니다')
        return
    params = dict(src.get('params', {}))
    params.update(extra)
    params[src.get('key_param', 'serviceKey')] = key
    if 'numOfRows' in params:
        params['numOfRows'] = '5'
    if 'pSize' in params:
        params['pSize'] = '5'
    try:
        text = http_get(src['url'], params, tries=1)
    except Exception as e:  # noqa: BLE001
        say('  → 호출 실패: %s' % e)
        return
    say('  응답 앞부분: ' + text[:1500].replace(key, '***').replace('\n', ' '))
    try:
        obj = parse_body(text)
    except Exception as e:  # noqa: BLE001
        say('  → 응답을 읽지 못함: %s' % e)
        return
    err = check_error(obj)
    if err:
        say('  → 오류 코드: %s' % err)
        return
    items = find_items(obj)
    say('  목록 %d건' % len(items))
    if items:
        say('  항목 이름: ' + ', '.join(items[0].keys()))
        say('  첫 줄: ' + json.dumps(items[0], ensure_ascii=False)[:800])


def kepco_probe():
    kp = os.environ.get('KEPCO_KEY', '').strip()
    say('[한전] 키 길이 %d' % len(kp))
    if not kp:
        return
    B = 'https://bigdata.kepco.co.kr/openapi/v1/'
    tests = [('코드-시도', 'commonCode.do', {'codeTy': 'metroCd'}),
             ('코드-시군', 'commonCode.do', {'codeTy': 'cityCd'}),
             ('코드-계약', 'commonCode.do', {'codeTy': 'cntrCd'}),
             ('코드-발전원', 'commonCode.do', {'codeTy': 'genSrcCd'})]
    for y, m in (('2026', '10'), ('2026', '09'), ('2026', '06'), ('2025', '12')):
        tests += [('가구평균 %s%s' % (y, m), 'powerUsage/houseAve.do', {'year': y, 'month': m, 'metroCd': '51'}),
                  ('계약종별 %s%s' % (y, m), 'powerUsage/contractType.do', {'year': y, 'month': m, 'metroCd': '51'}),
                  ('산업분류 %s%s' % (y, m), 'powerUsage/industryType.do', {'year': y, 'month': m, 'metroCd': '51'})]
    for y in ('2026', '2025'):
        tests += [('신재생 %s' % y, 'renewEnergy.do', {'year': y, 'metroCd': '51'})]
    for nm, path, prm in tests:
        try:
            q = dict(prm); q.update({'apiKey': kp, 'returnType': 'json'})
            t = http_get(B + path, q, tries=1, timeout=30)
            say('[한전] %s → %s' % (nm, t[:1500].replace(kp, '***').replace('\n', ' ')))
        except Exception as e:  # noqa: BLE001
            say('[한전] %s 실패 %s' % (nm, str(e)[:250]))


def fixyouth_probe():
    # 2026-11-23 사용자 요청: 그날 인구 입력의 15~64세 칸 값(12,301)은 청년 19~34세 → age19_34로 옮김
    import admin_sync, urllib.request as ur
    key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
    h = {'apikey': key, 'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': 'donghae-office-collector/1.0', 'Prefer': 'return=representation'}
    base = admin_sync._url() + '/rest/v1/entries'
    with ur.urlopen(ur.Request(base + '?select=id,data&ref_date=eq.2026-11-23&section=eq.pop&deleted=is.false', headers=h), timeout=30) as r:
        rows = json.loads(r.read().decode('utf-8'))
    for e in rows:
        d = dict(e['data'] or {})
        if d.get('age15_64') == 12301 and 'age19_34' not in d:
            d['age19_34'] = d.pop('age15_64')
            req = ur.Request(base + '?id=eq.%s' % e['id'], data=json.dumps({'data': d}).encode(), headers=h, method='PATCH')
            with ur.urlopen(req, timeout=30) as r:
                say('[FY] 고침 %s' % r.read().decode('utf-8')[:400])
        else:
            say('[FY] 그대로 %s' % json.dumps(d, ensure_ascii=False))


def refdate_probe():
    # 2026-11-23 사용자 요청: 11-23로 올린 인구 입력의 기준일은 11-20
    import admin_sync, urllib.request as ur
    key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
    h = {'apikey': key, 'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': 'donghae-office-collector/1.0', 'Prefer': 'return=representation'}
    base = admin_sync._url() + '/rest/v1/entries'
    with ur.urlopen(ur.Request(base + '?select=id,ref_date,section,author_name&ref_date=in.(2026-11-20,2026-11-23)', headers=h), timeout=30) as r:
        say('[RD] 전 %s' % r.read().decode('utf-8'))
    req = ur.Request(base + '?ref_date=eq.2026-11-23&author_name=eq.' + __import__('urllib.parse').parse.quote('인구담당자'), data=json.dumps({'ref_date': '2026-11-20'}).encode(), headers=h, method='PATCH')
    with ur.urlopen(req, timeout=30) as r:
        say('[RD] 고침 %d건' % len(json.loads(r.read().decode('utf-8'))))


def statemsg_probe():
    import store, gzip
    st = json.loads(gzip.decompress(store.get('cache/state.json.gz')).decode('utf-8'))
    for k, v in sorted((st.get('status') or {}).items()):
        say('[SM] %s | %s | %s | %s' % (k, v.get('ok'), v.get('at'), str(v.get('msg') or v.get('error') or '')[:160]))
    D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
    def walk(o, path, depth):
        if depth > 3 or not isinstance(o, dict):
            return
        for k, v in o.items():
            if k in ('ym', 'period', 'year', 'month', 'latest', 'prd', 'base_ym', 'date', 'ymd', 'prev_ym') and isinstance(v, (str, int)):
                say('[PD] %s.%s = %s' % (path, k, v))
            elif isinstance(v, dict):
                walk(v, path + '.' + k, depth + 1)
    walk(D, 'D', 0)


def lic_probe():
    from urllib.parse import unquote
    from common import http_get
    k = unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
    for svc in ('general_restaurants', 'rest_cafes', 'lodgings'):
        for n in ('2', '100'):
            t0 = time.time()
            try:
                t = http_get('https://apis.data.go.kr/1741000/%s/info' % svc, {'serviceKey': k, 'pageNo': '1', 'numOfRows': n, 'returnType': 'json', 'cond[OPN_ATMY_GRP_CD::EQ]': '4211000'}, tries=1, timeout=90)
                say('[LC] %s %s %.1fs %s' % (svc, n, time.time() - t0, t[:300].replace('\n', ' ')))
            except Exception as e:  # noqa: BLE001
                say('[LC] %s %s %.1fs 실패 %s' % (svc, n, time.time() - t0, str(e)[:300]))


def adminchk_probe():
    import admin_sync, store, gzip, urllib.request as ur
    key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
    h = {'apikey': key, 'Accept': 'application/json', 'User-Agent': 'donghae-office-collector/1.0'}
    with ur.urlopen(ur.Request(admin_sync._url() + '/rest/v1/entries?select=ref_date,section,data,author_name,deleted,created_at&deleted=is.false&order=created_at.desc&limit=6', headers=h), timeout=30) as r:
        for e in json.loads(r.read().decode('utf-8')):
            say('[AC] E %s %s %s %s %s' % (e['created_at'][:16], e['ref_date'], e['section'], e['author_name'], json.dumps(e['data'], ensure_ascii=False)[:900]))
    D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
    A = D.get('admin') or {}
    say('[AC] ym %s live %s' % (A.get('ym'), json.dumps(D.get('admin_live'), ensure_ascii=False)[:600]))
    say('[AC] 동해 %s' % json.dumps((A.get('regions') or {}).get('동해'), ensure_ascii=False)[:900])
    say('[AC] youth %s' % json.dumps(A.get('youth'), ensure_ascii=False)[:600])
    say('[AC] hsmb %s %s' % (json.dumps(((A.get('vital') or {}).get('hsmb') or {}).get('cur', {}).get('동해'), ensure_ascii=False), ((A.get('vital') or {}).get('hsmb') or {}).get('live')))
    _V = A.get('vital') or {}
    _H = _V.get('hsmb') or {}
    say('[AC] vital ym %s keys %s' % (_V.get('ym'), list(_V.keys())))
    say('[AC] hsmbkeys %s live %s' % ({k: type(v).__name__ for k, v in _H.items()}, _H.get('live')))
    for k in ('cur', 'prev'):
        v = _H.get(k)
        say('[AC] hsmb %s %s' % (k, json.dumps(v.get('동해') if isinstance(v, dict) else v, ensure_ascii=False)[:300]))
    for k in ('ym', 'prev_ym'):
        say('[AC] hsmb %s %s' % (k, _H.get(k)))
    say('[AC] admm_live %s' % json.dumps(A.get('admm_live'), ensure_ascii=False))
    for k, v in list((A.get('admm') or {}).items())[:12]:
        say('[AC] admm %s %s' % (k, json.dumps(v, ensure_ascii=False)[:200]))


def supabase_probe():
    import admin_sync, urllib.request as ur
    key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
    h = {'apikey': key, 'Accept': 'application/json', 'User-Agent': 'donghae-office-collector/1.0'}
    for path in ('profiles?select=login_id,name,dept,role,scopes,created_at&order=created_at',
                 'entries?select=id,ref_date,section,author_name,deleted,created_at&order=created_at.desc&limit=20'):
        try:
            with ur.urlopen(ur.Request(admin_sync._url() + '/rest/v1/' + path, headers=h), timeout=30) as r:
                say('[supabase] %s → %s' % (path.split('?')[0], r.read().decode('utf-8')[:3000]))
        except Exception as e:  # noqa: BLE001
            say('[supabase] %s 실패 %s' % (path.split('?')[0], e))


def supabase_test(mode):
    """연결 시험: 공식 값과 같은 숫자로 공식 기준월 말일 입력을 넣었다 지움(화면 값은 바뀌지 않음)."""
    import admin_sync, urllib.request as ur
    key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
    h = {'apikey': key, 'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': 'donghae-office-collector/1.0', 'Prefer': 'return=representation'}
    base = admin_sync._url() + '/rest/v1/'
    def call(method, path, body=None):
        req = ur.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method)
        with ur.urlopen(req, timeout=30) as r:
            return r.read().decode('utf-8')
    if mode == 'add':
        st = json.load(open(os.path.join(ROOT, 'web', 'data', 'state.json'), encoding='utf-8'))
        A = st['admin']; ym = A['ym']; tot = A['regions']['동해']['total']
        import calendar
        d = '%s-%s-%02d' % (ym[:4], ym[4:], calendar.monthrange(int(ym[:4]), int(ym[4:]))[1])
        uid = json.loads(call('GET', 'profiles?select=id&role=eq.super&limit=1'))[0]['id']
        say('[supabase-test] 추가 → ' + call('POST', 'entries', {'ref_date': d, 'section': 'pop', 'data': {'total': tot}, 'author': uid, 'author_name': '연결 시험'}))
    else:
        say('[supabase-test] 삭제 → ' + call('DELETE', 'entries?author_name=eq.' + __import__('urllib.parse').parse.quote('연결 시험')))


def land_probe():
    """국토·건축: 브이월드(지오코더·연속지적·토지이용계획·토지특성·토지임야), 건축HUB 건축물대장, 국가법령 조례."""
    import urllib.parse as up
    S = settings()
    vk = (S.get('map') or {}).get('vworld_key', '')
    dom = 'https://gkdlrkdgml-lang.github.io'
    def vw(url, prm, tag):
        q = dict(prm); q.update({'key': vk, 'domain': dom})
        try:
            t = http_get(url, q, tries=1, timeout=30)
            say('[land] %s → %s' % (tag, t[:1500].replace(vk, '***').replace('\n', ' ')))
            return t
        except Exception as e:  # noqa: BLE001
            say('[land] %s 실패 %s' % (tag, str(e)[:300]))
            return ''
    t = vw('https://api.vworld.kr/req/address', {'service': 'address', 'request': 'getcoord', 'version': '2.0', 'crs': 'epsg:4326', 'address': '강원특별자치도 동해시 천곡로 77', 'refine': 'true', 'simple': 'false', 'format': 'json', 'type': 'road'}, '지오코더')
    x, y = '129.1143', '37.5247'   # 지오코더 실패 시 동해시청 근처 좌표
    try:
        pt = json.loads(t)['response']['result']['point']; x, y = pt['x'], pt['y']
    except Exception:  # noqa: BLE001
        pass
    vw('https://api.vworld.kr/req/wmts/1.0.0/%s/Base/7/48/109.png' % vk, {}, 'WMTS 연결확인')
    pnu = ''
    if x:
        t = vw('https://api.vworld.kr/req/data', {'service': 'data', 'request': 'GetFeature', 'data': 'LP_PA_CBND_BUBUN', 'geomFilter': 'POINT(%s %s)' % (x, y), 'format': 'json', 'size': '1', 'geometry': 'false', 'attribute': 'true', 'crs': 'EPSG:4326'}, '연속지적')
        try:
            pnu = json.loads(t)['response']['result']['featureCollection']['features'][0]['properties']['pnu']
        except Exception:  # noqa: BLE001
            pass
        vw('https://api.vworld.kr/req/data', {'service': 'data', 'request': 'GetFeature', 'data': 'LT_C_UQ111', 'geomFilter': 'POINT(%s %s)' % (x, y), 'format': 'json', 'size': '5', 'geometry': 'false', 'attribute': 'true', 'crs': 'EPSG:4326'}, '용도지역레이어')
    pnu = pnu or '5117010100108060000'   # 동해시청(천곡동 806), 브라우저 시험에서 확인
    say('[land] PNU=%s' % pnu)
    if pnu:
        vw('https://api.vworld.kr/ned/data/getLandUseAttr', {'pnu': pnu, 'format': 'json', 'numOfRows': '50', 'pageNo': '1'}, '토지이용계획')
        for yr in ('2026', '2025'):
            vw('https://api.vworld.kr/ned/data/getLandCharacteristics', {'pnu': pnu, 'stdrYear': yr, 'format': 'json', 'numOfRows': '5', 'pageNo': '1'}, '토지특성 %s' % yr)
        vw('https://api.vworld.kr/ned/data/ladfrlList', {'pnu': pnu, 'format': 'json', 'numOfRows': '5', 'pageNo': '1'}, '토지임야')
        dk = up.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        prm = {'serviceKey': dk, 'sigunguCd': pnu[:5], 'bjdongCd': pnu[5:10], 'platGbCd': '0' if pnu[10] == '1' else '1', 'bun': pnu[11:15], 'ji': pnu[15:19], '_type': 'json', 'numOfRows': '5', 'pageNo': '1'}
        for op in ('getBrTitleInfo', 'getBrBasisOulnInfo'):
            try:
                t = http_get('https://apis.data.go.kr/1613000/BldRgstHubService/' + op, prm, tries=1, timeout=40)
                say('[land] 건축물대장 %s → %s' % (op, t[:1800].replace(dk, '***')))
            except Exception as e:  # noqa: BLE001
                say('[land] 건축물대장 %s 실패 %s' % (op, str(e)[:300]))
    oc = os.environ.get('LAW_OC', '').strip()
    say('[land] LAW_OC 길이 %d' % len(oc))
    if oc:
        for q in ('동해시 도시계획 조례', '동해시 건축 조례'):
            try:
                t = http_get('https://www.law.go.kr/DRF/lawSearch.do', {'OC': oc, 'target': 'ordin', 'type': 'JSON', 'query': q, 'display': '5'}, tries=1, timeout=30)
                say('[land] 조례검색 %s → %s' % (q, t[:2500].replace('\\n', ' ').replace('\n', ' ')))
            except Exception as e:  # noqa: BLE001
                say('[land] 조례검색 %s 실패 %s' % (q, str(e)[:300]))


def ordin_probe():
    oc = os.environ.get('LAW_OC', '').strip()
    t = http_get('https://www.law.go.kr/DRF/lawService.do', {'OC': oc, 'target': 'ordin', 'MST': '2091767', 'type': 'JSON'}, tries=2, timeout=60)
    os.makedirs(os.path.join(ROOT, 'probe_out'), exist_ok=True)
    open(os.path.join(ROOT, 'probe_out', 'ordin.json'), 'w', encoding='utf-8').write(t)
    say('[ordin] 길이 %d 앞 %s' % (len(t), t[:600].replace('\n', ' ')))
    j = json.loads(t)['LawService']
    say('[ordin] 키 %s' % list(j.keys()))
    jo = j.get('조문') or {}
    say('[ordin] 조문 키 %s' % (list(jo.keys()) if isinstance(jo, dict) else type(jo)))
    arts = jo.get('조') if isinstance(jo, dict) else jo
    arts = arts if isinstance(arts, list) else [arts]
    say('[ordin] 조 개수 %d, 첫 조 키 %s' % (len(arts), list(arts[0].keys()) if arts and isinstance(arts[0], dict) else arts[:1]))
    for a in arts:
        txt = json.dumps(a, ensure_ascii=False)
        if '건폐율' in txt[:200] or '용적률' in txt[:200]:
            say('[ordin] 조문 %s' % txt[:4000])
    say('[ordin] 별표 %s' % json.dumps(j.get('별표') or '', ensure_ascii=False)[:1500])


def lock_probe():
    import urllib.request, urllib.error, random
    def code(url, data=None, h=None):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h or {}), timeout=30)
            return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()[:300]
    site = 'https://gkdlrkdgml-lang.github.io/donghae-office/'
    for u in ['', 'auth.js', 'data/data.js', 'data/state.json', 'data/stores_snap.json']:
        say('공개 사이트 %s → %s' % (u or '(첫 화면)', code(site + u + '?x=%d' % random.randint(1, 9999))[0]))
    sb = 'https://zkdsystvrakicrkckcrd.supabase.co'
    k = 'sb_publishable_EA-Zz_6YVEloxXYANEgZoQ_81RAqrv0'
    say('익명 저장소 읽기 → %s %s' % code(sb + '/storage/v1/object/dash/data/data.json.gz', h={'apikey': k}))
    say('공개 주소 읽기 → %s %s' % code(sb + '/storage/v1/object/public/dash/data/data.json.gz'))
    say('land 익명 → %s %s' % code(sb + '/functions/v1/land', b'{"pnu":"5117010100108060000"}', {'apikey': k, 'Content-Type': 'application/json', 'Origin': 'https://gkdlrkdgml-lang.github.io'}))
    sk = os.environ.get('SUPABASE_SERVICE_KEY', '')
    st, b = code(sb + '/storage/v1/object/dash/data/version.txt', h={'apikey': sk})
    say('서버 키 version.txt → %s %s' % (st, b[:40]))
    # 임시 보기 전용 계정으로 실제 로그인 → 자료 받기 → 계정 삭제
    import json as J, secrets
    ah = {'apikey': sk, 'Content-Type': 'application/json'}
    em, pw = 'zz_locktest_%d@dh-office.local' % random.randint(1000, 9999), secrets.token_urlsafe(16)
    st, b = code(sb + '/auth/v1/admin/users', J.dumps({'email': em, 'password': pw, 'email_confirm': True, 'user_metadata': {'login_id': em.split('@')[0], 'name': '잠금시험'}}).encode(), ah)
    uid = J.loads(b if st == 200 else b'{}').get('id') if st == 200 else None
    if not uid:
        r = urllib.request.urlopen(urllib.request.Request(sb + '/auth/v1/admin/users', data=J.dumps({'email': em, 'password': pw, 'email_confirm': True}).encode(), headers=ah), timeout=30)
        uid = J.loads(r.read())['id']
    try:
        for role in ['pending', 'viewer']:
            req = urllib.request.Request(sb + '/rest/v1/profiles?id=eq.' + uid, data=J.dumps({'role': role}).encode(), method='PATCH', headers=dict(ah, Prefer='return=minimal'))
            urllib.request.urlopen(req, timeout=30)
            r = urllib.request.urlopen(urllib.request.Request(sb + '/auth/v1/token?grant_type=password', data=J.dumps({'email': em, 'password': pw}).encode(), headers={'apikey': k, 'Content-Type': 'application/json'}), timeout=30)
            tok = J.loads(r.read())['access_token']
            uh = {'apikey': k, 'Authorization': 'Bearer ' + tok}
            st, b = code(sb + '/storage/v1/object/dash/data/data.json.gz', h=uh)
            say('%s 계정 자료 받기 → %s (%d바이트)' % (role, st, len(b)))
            st, b = code(sb + '/storage/v1/object/dash/cache/state.json.gz', h=uh)
            say('%s 계정 캐시 받기(막혀야 함) → %s' % (role, st))
            st, b = code(sb + '/functions/v1/land', b'{"pnu":"5117010100108060000"}', dict(uh, **{'Content-Type': 'application/json'}))
            say('%s 계정 건축물대장 → %s %s' % (role, st, b[:60]))
    finally:
        req = urllib.request.Request(sb + '/auth/v1/admin/users/' + uid, method='DELETE', headers=ah)
        say('임시 계정 삭제 → %s' % urllib.request.urlopen(req, timeout=30).status)


def agri_probe():
    import urllib.request, urllib.parse, json as J
    def get(url, prm):
        u = url + '?' + urllib.parse.urlencode(prm)
        try:
            r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60)
            return r.read().decode('utf-8', 'replace')
        except Exception as e:  # noqa: BLE001
            return 'ERR %s %s' % (e, getattr(e, 'read', lambda: b'')()[:200])
    import sources
    for org, tbl in [('101','DT_1EA1011'),('101','DT_1EB002'),('101','DT_1AG25102'),('101','DT_1AG25101'),('101','DT_1AG25110'),('101','DT_1AG25501'),('101','DT_1AG25411'),('101','DT_1FS25103'),('101','DT_1FS25113'),('101','DT_1FS25115'),('101','DT_1FS25120'),('101','DT_1YL20121'),('101','DT_1A02002'),('101','DT_1FS000'),('101','DT_1NG0001'),('101','DT_1EA1014'),('101','DT_1EA1040')]:
        try:
            meta = sources.kosis_meta({'key_env': 'KOSIS_KEY', 'meta_url': 'https://kosis.kr/openapi/statisticsData.do', 'params': {'orgId': org, 'tblId': tbl}})
            od = {}
            for m in meta: od.setdefault(m.get('OBJ_ID'), []).append(m)
            say('== %s %s' % (tbl, ' / '.join('%s(%s:%d%s)' % (k, (v[0].get('OBJ_NM') or ''), len(v), ' 동해O' if any('동해' in str(x.get('ITM_NM')) for x in v) else '') for k, v in od.items())))
            it = od.get('ITEM') or []
            say('   항목: ' + ', '.join(str(x.get('ITM_NM')) + ('[' + str(x.get('UNIT_NM')) + ']' if x.get('UNIT_NM') else '') for x in it[:14]))
            for k, v in od.items():
                if k != 'ITEM' and not any('동해' in str(x.get('ITM_NM')) for x in v):
                    say('   %s: %s' % (k, ', '.join(str(x.get('ITM_NM')) for x in v[:10])))
        except Exception as e:  # noqa: BLE001
            say('== %s 오류 %s' % (tbl, e))
    import urllib.parse as UP
    key = UP.unquote(os.environ.get('DATA_GO_KR_KEY', ''))
    for nm, url, prm in [
        ('위판(일자별위탁판매, 파일→API)', 'https://api.odcloud.kr/api/15102791/v1/uddi:', {}),
        ('수협 위판정보 API', 'https://apis.data.go.kr/1192000/select0040List/getselect0040List', {'pageNo': 1, 'numOfRows': 5, 'type': 'json'}),
    ]:
        t = get(url, dict(prm, serviceKey=key))
        say('== %s → %s' % (nm, t[:400].replace('\n', ' ')))


def agri2_probe():
    import agri
    o = None
    o = agri.collect(codes())
    say('오류: %s' % o['errors'])
    for k, t in o['tables'].items():
        yrs = sorted(t['data'])
        d = t['data'][t['year']]
        say('== %s %s 연도 %s~%s 지역 %d' % (k, t['tbl'], yrs[0], yrs[-1], len(d)))
        say('   동해: ' + str({a: b for a, b in list((d.get('동해') or {}).items())[:16]}))
        say('   강원: ' + str({a: b for a, b in list((d.get('강원') or {}).items())[:6]}))


def chk_probe():
    import store, gzip, json as J
    d = J.loads(gzip.decompress(store.get('data/data.json.gz')))
    O = (((d.get('life') or {}).get('ordin') or {}).get('regions') or {}).get('동해') or {}
    say('조례 별표 판정용 %s' % [(u['zone'], u['kind'], len(u['items'])) for u in O.get('uses') or []])
    for k, v in sorted((d.get('status') or {}).items()):
        say('[ST] %s ok=%s at=%s %s' % (k, v.get('ok'), v.get('at'), str(v.get('msg') or v.get('error') or '')[:150]))
    say('조례 관련 조문 %s' % [a.get('title') for a in O.get('related') or []])
    say('ordin 상태 %s 오류 %s' % (d['status'].get('ordin'), ((d.get('life') or {}).get('ordin') or {}).get('errors')))
    A = (d.get('life') or {}).get('agri') or {}
    say('메뉴 %s' % [m['id'] for m in d['menu']])
    say('agri 표 %s 오류 %s' % ({k: v['year'] for k, v in (A.get('tables') or {}).items()}, A.get('errors')))
    say('상태 %s' % (d['status'].get('agri')))
    W = d['life'].get('wipan') or {}
    say('위판 %s 달 %d 오류 %s' % (W.get('ym'), len(W.get('months') or {}), W.get('errors')))
    c = ((W.get('months') or {}).get(W.get('ym')) or {}).get('coops') or {}
    say('최신 달 수협 %s' % {k: (v['name'], round(v['amt'] / 1e8, 2), round(v['kg'] / 1000, 1), list(v['sp'])[:3]) for k, v in c.items()})
    say('빈 달 %s' % [m for m, r in (W.get('months') or {}).items() if not (r.get('coops') or {}).get('306')])
    N = d['life'].get('ncpms') or {}
    say('예찰 %s' % [(x['crop'], x.get('date'), list(x.get('sites', {}))) for x in N.get('survey', [])])
    say('상태 위판 %s / 예찰 %s' % (d['status'].get('wipan'), d['status'].get('ncpms')))
    for i in d['indicators']:
        if i['id'] in ('ag_farms', 'ag_land', 'ag_old', 'ag_eco', 'fs_hh'):
            say('%s 동해 %s / %d' % (i['id'], i.get('me'), i.get('n')))


def wipan_probe():
    import urllib.request, urllib.parse, json as J
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', ''))
    pth = '/15102792/v1/uddi:28a31c94-9371-486c-a4fd-ce808459a04f'
    def q(prm, per=1):
        u = 'https://api.odcloud.kr/api' + pth + '?' + urllib.parse.urlencode(dict({'page': 1, 'perPage': per, 'serviceKey': key}, **prm))
        return J.loads(urllib.request.urlopen(u, timeout=90).read().decode())
    for nm in ['동해시', '강릉', '속초', '삼척', '양양', '고성군', '주문진', '원덕', '근덕', '강원']:
        r = q({'cond[산지조합명::LIKE]': nm})
        ex = (r.get('data') or [{}])[0]
        say('%s → %s건 %s %s' % (nm, r.get('matchCount'), ex.get('산지조합명'), ex.get('산지조합코드')))
    r = q({'cond[산지조합코드::GTE]': 300, 'cond[산지조합코드::LTE]': 312}, 1)
    say('코드300~312 → %s' % r.get('matchCount'))
    import time
    t0 = time.time(); r = q({'cond[산지조합명::EQ]': '동해시수산업협동조합'}, 5000); say('5000건 받기 %.1f초 currentCount %s' % (time.time() - t0, r.get('currentCount')))


def ncpms_probe():
    import urllib.request, urllib.parse, json as J
    k = urllib.parse.quote(os.environ.get('NCPMS_KEY', '').strip(), safe='')
    def call(**p):
        u = 'https://ncpms.rda.go.kr/npmsAPI/service?apiKey=' + k + '&' + urllib.parse.urlencode(dict({'serviceType': 'AA003'}, **p))
        t = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read().decode('utf-8', 'replace')
        try:
            return J.loads(t).get('service', {})
        except Exception:  # noqa: BLE001
            return {'raw': t[:300]}
    s31 = call(serviceCode='SVC31', proxyUrl='http://x', div_id='r')
    say('SVC31 키 %s 오류 %s' % (list(s31)[:5], s31.get('errorCode')))
    for crop in ['FC010101', 'FT010601', 'VC011205', 'VC021001', 'FC030301']:
        s = call(serviceCode='SVC51', searchKncrCode=crop, displayCount=5, startPoint=1)
        L = s.get('list') or []
        say('== %s 회차 %s 오류 %s' % (crop, s.get('totalCount'), s.get('errorCode')))
        for r in L[:3]:
            say('   %s %s %s차 %s %s' % (r.get('insectKey'), r.get('examinYear'), r.get('examinTmrd'), r.get('inputStdrDatetm'), urllib.parse.unquote(str(r.get('examinSpchcknNm')))))
        if L:
            ik = L[0]['insectKey']
            s52 = call(serviceCode='SVC52', insectKey=ik).get('structList') or []
            sid = sorted({(x.get('sidoCode'), urllib.parse.unquote(str(x.get('sidoNm')))) for x in s52})
            say('   시도 %s' % sid)
            gw = [c for c, n in sid if '강원' in n]
            if gw:
                s53 = call(serviceCode='SVC53', insectKey=ik, sidoCode=gw[0]).get('structList') or []
                sg = sorted({(x.get('sigunguCode'), urllib.parse.unquote(str(x.get('sigunguNm')))) for x in s53})
                say('   강원 시군 %s' % sg)
                dh = [x for x in s53 if '동해' in urllib.parse.unquote(str(x.get('sigunguNm')))]
                say('   동해 %s' % [(urllib.parse.unquote(str(x.get('dbyhsNm'))), x.get('inqireValue')) for x in dh[:8]])


def ncpms2_probe():
    import ncpms, json as J
    s = ncpms.call(serviceCode='SVC31', proxyUrl='http://localhost', div_id='r')
    for m in (s.get('pestModelByKncrList') or [])[:4]:
        say('RAW %s | %s | %s' % (m.get('validAlarmRiskIdex'), ncpms._dec(m.get('dbyhsMdlNm')), ncpms._dec(m.get('pestConfigStr'))[:400]))
    o = ncpms.collect()
    say('경보 %d개' % len(o['alerts']))
    for a in o['alerts'][:12]:
        say('  %s' % J.dumps(a, ensure_ascii=False))
    for x in o['survey']:
        say('  예찰 %s' % J.dumps(x, ensure_ascii=False)[:600])


def annex_probe():
    import landlaw, urllib.request
    os.makedirs(os.path.join(ROOT, 'probe_out'), exist_ok=True)
    it = landlaw.find_ordinance('동해시')
    say('[annex] 조례 %s' % json.dumps(it, ensure_ascii=False)[:400])
    j = landlaw._get(landlaw.SERVICE, {'target': 'ordin', 'MST': it.get('자치법규일련번호')})
    L = j.get('LawService') or {}
    bs = landlaw._as_list((L.get('별표') or {}).get('별표단위'))
    say('[annex] 별표 %d개, 첫 키 %s' % (len(bs), list(bs[0].keys()) if bs else None))
    open(os.path.join(ROOT, 'probe_out', 'annex.json'), 'w', encoding='utf-8').write(json.dumps(bs, ensure_ascii=False, indent=1))
    for i, b in enumerate(bs[:30]):
        say('[annex] %s | %s' % (b.get('별표제목'), {k: (str(v)[:80]) for k, v in b.items() if k != '별표제목'}))
        u = (b.get('별표첨부파일명') or '').replace('http://', 'https://')
        if u:
            try:
                r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60)
                d = r.read(); cd = r.headers.get('Content-Disposition', '')
                open(os.path.join(ROOT, 'probe_out', 'annex_%02d.bin' % i), 'wb').write(d)
                say('   파일 %d바이트 %s %s 앞 %r' % (len(d), r.headers.get('Content-Type'), cd[:120], d[:8]))
            except Exception as e:  # noqa: BLE001
                say('   파일 실패 %s' % str(e)[:200])
    # 국토계획법 시행령 별표
    try:
        s = landlaw._get(landlaw.SEARCH, {'target': 'law', 'query': '국토의 계획 및 이용에 관한 법률 시행령', 'display': '5'})
        law = [x for x in landlaw._as_list((s.get('LawSearch') or {}).get('law')) if x.get('법령명한글') == '국토의 계획 및 이용에 관한 법률 시행령'][0]
        say('[annex] 시행령 %s' % json.dumps(law, ensure_ascii=False)[:300])
        lj = landlaw._get(landlaw.SERVICE, {'target': 'law', 'MST': law.get('법령일련번호')})
        open(os.path.join(ROOT, 'probe_out', 'decree.json'), 'w', encoding='utf-8').write(json.dumps(lj, ensure_ascii=False))
        lb = landlaw._as_list(((lj.get('법령') or {}).get('별표') or {}).get('별표단위'))
        say('[annex] 시행령 별표 %d개 첫 키 %s' % (len(lb), list(lb[0].keys()) if lb else None))
        for b in lb[:25]:
            say('   %s %s 내용길이 %d' % (b.get('별표번호'), b.get('별표제목'), len(str(b.get('별표내용') or ''))))
    except Exception as e:  # noqa: BLE001
        say('[annex] 시행령 실패 %s' % str(e)[:300])


def kbus_probe():
    import tour
    from common import codes
    r = tour.bus_firms(codes())
    say('[KB] year %s' % r['year'])
    for k, v in r['regions'].items():
        say('[KB] R %s %s' % (k, json.dumps(v, ensure_ascii=False)))
    for k, v in r['rural'].items():
        say('[KB] U %s %s' % (k, json.dumps(v, ensure_ascii=False)))


def busco_probe():
    import urllib.request, urllib.parse
    from collections import Counter
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', ''))
    ep = 'https://api.data.go.kr/openapi/tn_pubr_public_bus_corp_api'
    rows, page = [], 1
    while page <= 40:
        u = ep + '?' + urllib.parse.urlencode({'serviceKey': key, 'pageNo': page, 'numOfRows': 1000, 'type': 'json'})
        j = json.loads(urllib.request.urlopen(u, timeout=60).read().decode('utf-8'))
        b = j.get('body') or (j.get('response') or {}).get('body') or {}
        it = (b.get('items') or {}).get('item') or []
        if isinstance(it, dict): it = [it]
        if page == 1: say('[BC] 총 %s' % b.get('totalCount'))
        rows += it
        if len(it) < 1000: break
        page += 1
    say('[BC] 받은 %d건 운영구분 %s' % (len(rows), Counter(r.get('operSeNm') for r in rows).most_common(15)))
    gw = [r for r in rows if '강원' in str(r.get('ctpvNm'))]
    say('[BC] 강원 %d건 시군 %s' % (len(gw), Counter(r.get('sggNm') for r in gw).most_common(20)))
    for r in gw:
        say('[BC]   %s | %s | %s | 노선 %s | %s대 | 직원 %s | %s | %s' % (r.get('sggNm'), r.get('bzentyNm'), r.get('operSeNm'), r.get('rteCnt'), r.get('busHldCntom'), r.get('tnoemp'), r.get('dataCrtrYmd'), r.get('insttNm')))


def rebuild_probe():
    import urllib.request, urllib.error, re as R
    key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
    base = R.search(r"url:\s*'([^']+)'", open(os.path.join(ROOT, 'web', 'admin-config.js'), encoding='utf-8').read()).group(1).rstrip('/')
    req = urllib.request.Request(base + '/functions/v1/rebuild', data=b'{}', method='POST', headers={'Authorization': 'Bearer ' + key, 'apikey': key, 'Content-Type': 'application/json'})
    try:
        say('[RB] %s' % urllib.request.urlopen(req, timeout=60).read().decode()[:300])
    except urllib.error.HTTPError as e:
        say('[RB] HTTP %s %s' % (e.code, e.read()[:300].decode('utf-8', 'replace')))


def lofinlist_probe():
    import sources
    S, C = settings(), codes()
    a = sources.budget_accounts(S, C)
    say('[LL] 연도 %s 동해 %s 시군수 %s' % (sorted(a), {y: a[y].get('동해') for y in a}, {y: len(a[y]) for y in a}))


def lofin_probe():
    import sources
    S, C = settings(), codes()
    for k in ('finance', 'finance_final'):
        try:
            by = sources.finance_years(S, C, k); say('[lofin] %s 연도별 동해 %s' % (k, {y: by[y].get('동해') for y in sorted(by)})); continue
            ys = sorted(set(str(r.get('fyr')) for r in rows))
            dh = [r for r in rows if '동해' in str(r)]
            say('[lofin] %s 직접/중계 성공 %d줄 연도 %s 동해 예 %s 첫줄 %s' % (k, len(rows), ys, str(dh[:1])[:300], str(rows[:1])[:400]))
        except Exception as e:  # noqa: BLE001
            say('[lofin] %s 실패 %s' % (k, str(e)[:300]))


def bld_probe():
    import urllib.request, urllib.parse
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', ''))
    for op in ('getBrTitleInfo', 'getBrRecapTitleInfo', 'getBrBasisOulnInfo'):
        for prm in ({'bun': '0806', 'ji': '0000'}, {'bun': '0806'}):
            q = dict({'sigunguCd': '51170', 'bjdongCd': '10100', 'platGbCd': '0', 'serviceKey': key, '_type': 'json', 'numOfRows': '20', 'pageNo': '1'}, **prm)
            try:
                t = urllib.request.urlopen('https://apis.data.go.kr/1613000/BldRgstHubService/' + op + '?' + urllib.parse.urlencode(q), timeout=40).read().decode()
                j = json.loads(t); b = j['response']['body']; it = (b.get('items') or {}) if isinstance(b.get('items'), dict) else {}
                it = it.get('item') or []; it = it if isinstance(it, list) else [it]
                say('[bld] %s %s → %s건 %s' % (op, prm, b.get('totalCount'), [(x.get('platPlc'), x.get('bun'), x.get('ji'), x.get('bldNm'), x.get('mainPurpsCdNm'), x.get('useAprDay')) for x in it[:8]]))
            except Exception as e:  # noqa: BLE001
                say('[bld] %s %s 실패 %s' % (op, prm, str(e)[:200]))


def dcbld_probe():
    """건축HUB 건축인허가 기본개요에서 2026년 9월 이후 허가·연면적 1만㎡ 넘는 동해시 건물(데이터센터 찾기)."""
    import urllib.request, urllib.parse
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', ''))
    for bj in range(10100, 13100, 100):
        pg = 1
        while True:
            q = {'sigunguCd': '51170', 'bjdongCd': str(bj), 'serviceKey': key, '_type': 'json', 'numOfRows': '1000', 'pageNo': str(pg)}
            try:
                j = json.loads(urllib.request.urlopen('https://apis.data.go.kr/1613000/ArchPmsHubService/getApBasisOulnInfo?' + urllib.parse.urlencode(q), timeout=60).read().decode())
            except Exception as e:  # noqa: BLE001
                say('[DB] %s 실패 %s' % (bj, str(e)[:120])); break
            b = j['response']['body']; it = (b.get('items') or {}) if isinstance(b.get('items'), dict) else {}
            it = it.get('item') or []; it = it if isinstance(it, list) else [it]
            for x in it:
                if str(x.get('archPmsDay') or '') >= '20260801' or float(x.get('totArea') or 0) > 20000 or '데이터' in (x.get('bldNm') or ''):
                    say('[DB] %s %s %s %s 허가%s 착공%s 연면적%s %s' % (bj, x.get('platPlc'), x.get('bldNm'), x.get('mainPurpsCdNm'), x.get('archPmsDay'), x.get('realStcnsDay'), x.get('totArea'), x.get('mgmPmsrgstPk')))
            if it:
                say('[DM] %s 최신허가 %s 건수 %s' % (bj, max(str(x.get('archPmsDay') or '') for x in it), b.get('totalCount')))
            if pg * 1000 >= int(b.get('totalCount') or 0):
                break
            pg += 1


def annex3_probe():
    import landlaw, urllib.request, hwp
    it = landlaw.find_ordinance('동해시')
    j = landlaw._get(landlaw.SERVICE, {'target': 'ordin', 'MST': it.get('자치법규일련번호')})
    bs = landlaw._as_list(((j.get('LawService') or {}).get('별표') or {}).get('별표단위'))
    for b in bs:
        u = (b.get('별표첨부파일명') or '').replace('http://', 'https://')
        d = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
        md = hwp.hwp_text(d)
        p = landlaw.parse_uses(md, b.get('별표제목')) or {}
        say('[B] ===== %s | 항목 %d | 머리말 %s' % (b.get('별표제목'), len(p.get('items') or []), p.get('note')))
        for x in p.get('items') or []:
            say('[B] %s. ho=%s | %s' % (x['k'], ','.join(x['ho']), x['t']))
            for s_ in x['subs']:
                say('[B]      %s' % s_)
        for e in p.get('extra') or []:
            say('[B] !! 남은 줄: %s' % e)
        if not p:
            for ln in md.split('\n'):
                say('[B] md %s' % ln)


def annex2_probe():
    import landlaw, urllib.request, hwp
    it = landlaw.find_ordinance('동해시')
    j = landlaw._get(landlaw.SERVICE, {'target': 'ordin', 'MST': it.get('자치법규일련번호')})
    bs = landlaw._as_list(((j.get('LawService') or {}).get('별표') or {}).get('별표단위'))
    for b in bs:
        if b.get('별표번호') not in ('0004', '0008', '0016', '0019', '0013'):
            continue
        u = (b.get('별표첨부파일명') or '').replace('http://', 'https://')
        d = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
        try:
            t = hwp.hwp_text(d)
        except Exception as e:  # noqa: BLE001
            t = '실패 %s' % e
        say('[A조례] ===== %s' % b.get('별표제목'))
        for ln in t.split('\n'):
            say('[A조례] ' + ln)
    s = landlaw._get(landlaw.SEARCH, {'target': 'law', 'query': '국토의 계획 및 이용에 관한 법률 시행령', 'display': '5'})
    law = [x for x in landlaw._as_list((s.get('LawSearch') or {}).get('law')) if x.get('법령명한글') == '국토의 계획 및 이용에 관한 법률 시행령'][0]
    lj = landlaw._get(landlaw.SERVICE, {'target': 'law', 'MST': law.get('법령일련번호')})
    for b in landlaw._as_list(((lj.get('법령') or {}).get('별표') or {}).get('별표단위')):
        if b.get('별표번호') in ('0005', '0009', '0017', '0020', '0014') and b.get('별표가지번호') in (None, '', '00'):
            c = b.get('별표내용')
            c = '\n'.join(sum(c, [])) if isinstance(c, list) and c and isinstance(c[0], list) else ('\n'.join(c) if isinstance(c, list) else str(c))
            say('[A시행령] ===== %s %s' % (b.get('별표번호'), b.get('별표제목')))
            for ln in c.split('\n'):
                say('[A시행령] ' + ln)


def train_probe():
    from urllib.parse import unquote as _unq
    k = _unq(os.environ.get('DATA_GO_KR_KEY', '').strip())
    R = 'https://apis.data.go.kr/B551457/run/v2/travelerTrainRunInfo2'
    for extra in ({'cond[stn_nm::EQ]': '동해'}, {'stn_nm': '동해'}, {'cond[run_ymd::EQ]': '20260901', 'cond[stn_nm::EQ]': '동해'}, {'cond[run_ymd::EQ]': '20261124'}):
        try:
            q = {'serviceKey': k, 'returnType': 'json', 'numOfRows': '1000', 'pageNo': '1'}; q.update(extra)
            j = json.loads(http_get(R, q, tries=1, timeout=60))
            bd = j['response']['body']; it = (bd.get('items') or {}).get('item') or []
            print('[열차] %s 총 %s 이번 %d 날짜 %s 역 %s' % (extra, bd.get('totalCount'), len(it), sorted(set(x['run_ymd'] for x in it))[:3], sorted(set(x['stn_nm'] for x in it))[:8]))
        except Exception as e:  # noqa: BLE001
            print('[열차] %s 실패 %s' % (extra, str(e)[:250]))
    T = 'https://apis.data.go.kr/1613000/TrainInfo/'
    for cc in ('32', '11', '21', '26', '37', '33'):
        try:
            j = json.loads(http_get(T + 'GetCtyAcctoTrainSttnList', {'serviceKey': k, '_type': 'json', 'numOfRows': '200', 'pageNo': '1', 'cityCode': cc}, tries=1, timeout=40))
            it = j['response']['body']['items']['item']
            print('[역목록] %s %s' % (cc, ' '.join('%s=%s' % (x['nodename'], x['nodeid']) for x in it)))
        except Exception as e:  # noqa: BLE001
            print('[역목록] %s 실패 %s' % (cc, str(e)[:200]))


def railjson_probe():
    import base64, gzip
    import rail
    rail.KEEP_DAYS, rail.ROW_DAYS, rail.BUDGET = 21, 21, 300
    rail.TT_EXTRA = ['강릉', '삼척']
    o = rail.collect(None)
    b = base64.b64encode(gzip.compress(json.dumps(o, ensure_ascii=False).encode())).decode()
    for i in range(0, len(b), 3000):
        print('[RJ]%05d %s' % (i // 3000, b[i:i + 3000]))
    print('[RJ] 끝 %d' % len(b))


def econ3_probe():
    from urllib.parse import unquote as _unq
    k = _unq(os.environ.get('DATA_GO_KR_KEY', '').strip())
    def t(name, url, q):
        prm = {'serviceKey': k}; prm.update(q)
        try:
            r = http_get(url, prm, tries=1, timeout=40)
            print('[%s] %s' % (name, r[:700].replace('\n', ' ')))
        except Exception as e:  # noqa: BLE001
            print('[%s] 실패 %s' % (name, str(e)[:300]))
    t('아파트', 'https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade', {'LAWD_CD': '51170', 'DEAL_YMD': '202610', 'numOfRows': '5', 'pageNo': '1'})
    #t('아파트전월세', 'https://apis.data.go.kr/1613000/RTMSDataSvcAptRent/getRTMSDataSvcAptRent', {'LAWD_CD': '51170', 'DEAL_YMD': '202610', 'numOfRows': '3', 'pageNo': '1'})
    B = 'https://apis.data.go.kr/1192000/'
    import re as _re
    for svc, op in (('SsopVsslEtryndHarbor2', 'YM'), ('SsopCargFrghtCoastal2', 'Ym')):
        for q in ({'sym': '202601', 'eym': '202612'},):
            prm = {'serviceKey': k, 'numOfRows': '999', 'pageNo': '1'}; prm.update(q)
            try:
                r = http_get(B + svc + '/' + op, prm, tries=1, timeout=40)
                yms = sorted(set(_re.findall(r'<useYm>(\d+)</useYm>', r)))
                tot = _re.findall(r'<totalCount>(\d+)', r)
                dh = [m for m in _re.findall(r'<item>(.*?)</item>', r, _re.S) if '동해' in m or '묵호' in m]
                print('[항만] %s/%s 총%s 월%s 동해묵호%d %s' % (svc, op, tot, yms[-4:], len(dh), (dh[0] if dh else r[:300]).replace('\n', ' ')[:500]))
            except Exception as e:  # noqa: BLE001
                print('[항만] %s/%s 실패 %s' % (svc, op, str(e)[90:200]))


def portapt_probe():
    import base64, gzip
    import port, apt
    o = {}
    for nm, mod in (('port', port), ('apt', apt)):
        try:
            o[nm] = mod.collect(None)
        except Exception as e:  # noqa: BLE001
            print('[PA] %s 실패 %s' % (nm, e))
    b = base64.b64encode(gzip.compress(json.dumps(o, ensure_ascii=False).encode())).decode()
    for i in range(0, len(b), 3000):
        print('[PA]%05d %s' % (i // 3000, b[i:i + 3000]))
    print('[PA] 끝 %d' % len(b))


def nlic_probe():
    import base64, gzip
    import port
    it = port.items(None)
    print('[NL] 달', sorted(it))
    b = base64.b64encode(gzip.compress(json.dumps(it, ensure_ascii=False).encode())).decode()
    for i in range(0, len(b), 3000):
        print('[NJ]%05d %s' % (i // 3000, b[i:i + 3000]))


def kwater_probe():
    import base64, gzip
    import waterq
    o = {'waterq': waterq.collect(None), 'waterfee': waterq.fee()}
    print('[KW] 달', sorted(o['waterq']['months']), len(o['waterfee']['tables']))
    b = base64.b64encode(gzip.compress(json.dumps(o, ensure_ascii=False).encode())).decode()
    for i in range(0, len(b), 3000):
        print('[KQ]%05d %s' % (i // 3000, b[i:i + 3000]))


def fee_probe():
    import ssl as _ssl, urllib.request as _ur, re as _re
    ctx = _ssl.create_default_context(); ctx.set_ciphers('DEFAULT:@SECLEVEL=1')
    h = _ur.urlopen(_ur.Request('https://www.dh.go.kr/sudo/waterpay/ncoe/fee/feeCalcStand.do', headers={'User-Agent': 'Mozilla/5.0'}), timeout=40, context=ctx).read().decode('utf-8', 'ignore')
    print('[FE] 길이', len(h))
    for t in _re.findall(r'<table.*?</table>', h, _re.S):
        cap = _re.search(r'<caption>(.*?)</caption>', t, _re.S)
        print('[FE] TABLE', _re.sub(r'\s+', ' ', cap.group(1)) if cap else '')
        for tr in _re.findall(r'<tr.*?</tr>', t, _re.S):
            cells = [_re.sub(r'\s+', ' ', _re.sub(r'<[^>]+>', ' ', c)).strip() for c in _re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', tr, _re.S)]
            print('[FE] |', ' | '.join(cells))
    for m in _re.findall(r'<(h[2-5]|p|li)[^>]*>([^<]{4,120})</', h)[:60]:
        if any(w in m[1] for w in ('요금', '사용료', '부담금', '시행', '년', '적용')):
            print('[FE] txt', m[1].strip())


def death_probe():
    import base64, gzip
    import death
    o = death.collect(None)
    d = o['regions']['동해'][o['years'][-1]]
    print('[DT] 해', o['years'], sorted(o['mon'])[-3:], {k: sorted(v)[-2:] for k, v in o['pre'].items()})
    b = base64.b64encode(gzip.compress(json.dumps(o, ensure_ascii=False).encode())).decode()
    for i in range(0, len(b), 3000):
        print('[DJ]%05d %s' % (i // 3000, b[i:i + 3000]))


def death2_probe():
    kk = os.environ.get('KOSIS_KEY', '').strip()
    for tb in ['DT_1B82A01', 'DT_1B8000F', 'DT_1B8000G', 'DT_1B8000H']:
        try:
            print('[D2] PRD', tb, http_get('https://kosis.kr/openapi/statisticsData.do', {'method': 'getMeta', 'type': 'PRD', 'orgId': '101', 'tblId': tb, 'format': 'json', 'jsonVD': 'Y', 'apiKey': kk})[:300])
        except Exception as e:
            print('[D2] PRD err', tb, e)
    for prd in ['M', 'Y']:
        try:
            t = http_get('https://kosis.kr/openapi/Param/statisticsParameterData.do', {'method': 'getList', 'format': 'json', 'jsonVD': 'Y', 'orgId': '101', 'tblId': 'DT_1B82A01', 'prdSe': prd, 'newEstPrdCnt': '3', 'itmId': 'ALL', 'objL1': '32040+32+', 'objL2': 'ALL', 'apiKey': kk})
            print('[D2] DATA', prd, t[:900])
        except Exception as e:
            print('[D2] DATA err', prd, e)
    for q in ['월별 사망자수 시도', '인구동향 사망 월']:
        hits = json.loads(http_get('https://kosis.kr/openapi/statisticsSearch.do', {'method': 'getList', 'apiKey': kk, 'searchNm': q, 'format': 'json', 'jsonVD': 'Y', 'resultCount': '10'}))
        for x in hits:
            print('[D2] %s | %s/%s %s (%s~%s)' % (q, x.get('ORG_ID'), x.get('TBL_ID'), x.get('TBL_NM'), x.get('STRT_PRD_DE'), x.get('END_PRD_DE')))


def visit_probe():
    import datetime as _dt
    import life
    t = _dt.date.today()
    for b in range(12, 45, 2):
        d = (t - _dt.timedelta(days=b)).strftime('%Y%m%d')
        try:
            r = life._visit_rows(d, d)
            print('[VS]', d, len(r) if r else 0)
        except Exception as e:
            print('[VS]', d, 'err', e)


def status_probe():
    import subprocess
    subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'store.py'), 'pull'], capture_output=True)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    st = json.load(open(os.path.join(root, 'web', 'data', 'state.json'), encoding='utf-8'))
    for k, v in sorted(st.get('status', {}).items(), key=lambda x: (x[1].get('ok', False), x[0])):
        print('[ST] %s %s | %s | 마지막성공 %s | %s' % ('OK ' if v.get('ok') else 'BAD', k, v.get('at'), v.get('last_ok', '-'), str(v.get('msg', ''))[:150]))
    L = st.get('life', {})
    print('[ST] visit_last', L.get('visit_last'), '| vitalm', (L.get('vitalm') or {}).get('ym'), '| death', (L.get('death') or {}).get('years', [None])[-1:])


def tasis_probe():
    import sources
    for ym in ['202611', '202610', '202609']:
        try:
            r = sources._tasis_map(ym, '00')
            print('[TS]', ym, len(r) if r else 0)
        except Exception as e:
            print('[TS]', ym, 'err', e)


def fire_probe():
    import base64
    import urllib.request as ur
    for i, u in enumerate(['https://menu.mtn.co.kr/upload/article/2026/10/02/2026100211182992684_00_480.png']):
        try:
            with ur.urlopen(ur.Request(u, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://news.mtn.co.kr/'}), timeout=40) as r:
                b = r.read()
            print('[IM]', i, len(b))
            e = base64.b64encode(b).decode()
            for j in range(0, len(e), 3000):
                print('[IC]%d %05d %s' % (i, j // 3000, e[j:j + 3000]))
        except Exception as ex:
            print('[IM]', i, 'ERR', ex)


def main():
    if os.environ.get('PROBE_ONLY') == 'opstat':
        sys.path.insert(0, os.path.dirname(__file__)); import probe_dl; probe_dl.run11(say); return
    if os.environ.get('PROBE_ONLY') == 'dhsisul':
        sys.path.insert(0, os.path.dirname(__file__)); import probe_dl; probe_dl.run10(say); return
    if os.environ.get('PROBE_ONLY') == 'ts11':
        sys.path.insert(0, os.path.dirname(__file__)); import probe_dl; probe_dl.run9(say); return
    if os.environ.get('PROBE_ONLY') == 'stat':   # 수집 상태: 실패·오래된 것
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        say('[ST] 생성 %s' % D.get('generated_at'))
        for k, v in sorted((D.get('status') or {}).items(), key=lambda x: x[1].get('at') or ''):
            if not v.get('ok') or (v.get('at') or '') < '2026-12-10' or '실패' in str(v.get('msg')) or '막힘' in str(v.get('msg')):
                say('[ST] %s ok=%s at=%s last_ok=%s | %s' % (k, v.get('ok'), v.get('at'), v.get('last_ok'), str(v.get('msg'))[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'dl8':
        sys.path.insert(0, os.path.dirname(__file__)); import probe_dl; probe_dl.run8(say); return
    if os.environ.get('PROBE_ONLY') == 'dl7':
        sys.path.insert(0, os.path.dirname(__file__)); import probe_dl; probe_dl.run7(say); return
    if os.environ.get('PROBE_ONLY') == 'dl6':
        sys.path.insert(0, os.path.dirname(__file__)); import probe_dl; probe_dl.run6(say); return
    if os.environ.get('PROBE_ONLY') == 'dl5':
        sys.path.insert(0, os.path.dirname(__file__)); import probe_dl; probe_dl.run(say); return
    if os.environ.get('PROBE_ONLY') == 'dlweb4':   # 관광데이터랩: 기준 기간을 주는 호출 찾아 실제로 불러 보기
        import re as _re, common as _cm
        B = 'https://datalab.visitkorea.or.kr'
        t = _cm.http_get(B + '/datalab/portal/loc/getAreaDataForm.do', {}, tries=1, timeout=40)
        j = _cm.http_get(B + '/js/portal/loc/local.js', {}, tries=1, timeout=40)
        allq = sorted(set(_re.findall(r"qid['\"]?\s*[:=]\s*['\"]([A-Za-z0-9_]+)", t + j)))
        say('[D4] qid %d개: %s' % (len(allq), ' '.join(allq)[:900]))
        for m in _re.finditer(r'.{0,400}itemEndDteVal.{0,100}', t + j, _re.S):
            say('[D4] ctx ' + _re.sub(r'\s+', ' ', m.group(0))[:600]); break
        for m in _re.finditer(r'getTempleteData\.do.{0,500}', t, _re.S):
            say('[D4] call ' + _re.sub(r'\s+', ' ', m.group(0))[:500])
        return
    if os.environ.get('PROBE_ONLY') == 'dlweb3':   # 관광데이터랩: 화면의 최신 기준 달·qid
        import re as _re, common as _cm
        B = 'https://datalab.visitkorea.or.kr'
        t = _cm.http_get(B + '/datalab/portal/loc/getAreaDataForm.do', {}, tries=1, timeout=40)
        for m in _re.finditer(r'.{0,80}(?:BaseYm|baseYm|BASE_YM|maxYm|lastYm|기준월|기준일).{0,80}', t):
            say('[D3] ' + _re.sub(r'\s+', ' ', m.group(0))[:200])
        for q in sorted(set(_re.findall(r"qid['\"]?\s*:\s*['\"]([A-Za-z0-9_]+)", t)))[:60]: say('[D3] qid %s' % q)
        j = _cm.http_get(B + '/js/portal/loc/local.js', {}, tries=1, timeout=40)
        for q in sorted(set(_re.findall(r"qid['\"]?\s*:\s*['\"]([A-Za-z0-9_]+)", j)))[:60]: say('[D3] js qid %s' % q)
        return
    if os.environ.get('PROBE_ONLY') == 'dlweb2':   # 관광데이터랩: 지역 화면 스크립트의 자료 주소·인자, 동해 화면의 기준 달
        import re as _re, common as _cm
        B = 'https://datalab.visitkorea.or.kr'
        for js in ('/js/portal/loc/local.js', '/js/portal/loc/local_chart.js'):
            try:
                t = _cm.http_get(B + js, {}, tries=1, timeout=40)
                say('[D2] %s %d자' % (js, len(t)))
                for m in _re.finditer(r'url\s*:\s*["\']([^"\']+)["\'][^}]{0,300}', t):
                    say('[D2]   ' + _re.sub(r'\s+', ' ', m.group(0))[:260])
            except Exception as e:  # noqa: BLE001
                say('[D2] %s 실패 %s' % (js, str(e)[:120]))
        for u, q in (('/datalab/portal/loc/getAreaDataForm.do', {'areaCode': '51', 'signguCode': '51170'}), ('/datalab/portal/loc/getAreaDataForm.do', {})):
            try:
                t = _cm.http_get(B + u, q, tries=1, timeout=40)
                say('[D2] %s %s %d자' % (u, q, len(t)))
                for x in sorted(set(_re.findall(r'(?:20\d\d)[.\-/년]\s?\d{1,2}(?:[.\-/월]\s?\d{1,2}일?)?', t)))[-12:]: say('[D2]   날짜 %s' % x)
                for x in sorted(set(_re.findall(r'name=["\']([A-Za-z_]+)["\'][^>]*value=["\']([^"\']{0,30})', t)))[:30]: say('[D2]   입력 %s=%s' % x)
            except Exception as e:  # noqa: BLE001
                say('[D2] %s 실패 %s' % (u, str(e)[:120]))
        return
    if os.environ.get('PROBE_ONLY') == 'dlweb':   # 관광데이터랩 웹사이트: 접속·내부 자료 주소 찾기
        import re as _re, common as _cm
        for u in ('https://datalab.visitkorea.or.kr/datalab/portal/main/getMainForm.do', 'https://datalab.visitkorea.or.kr/datalab/portal/loc/getAreaDataForm.do', 'https://datalab.visitkorea.or.kr/'):
            try:
                t = _cm.http_get(u, {}, tries=1, timeout=40)
                say('[DW] %s %d자 title=%s' % (u, len(t), (_re.findall(r'<title>([^<]*)', t) or [''])[0][:60]))
                for x in sorted(set(_re.findall(r'["\'](/datalab/[^"\'?#]{4,120}\.do)', t)))[:60]: say('[DW]   %s' % x)
                for x in sorted(set(_re.findall(r'src=["\']([^"\']+\.js)', t)))[:30]: say('[DW]   js %s' % x)
                for x in sorted(set(_re.findall(r'(20\d\d[.\-년 ]+\d{1,2}[.\-월 ]+\d{0,2}[일]?\s*(?:기준|업데이트|갱신))', t)))[:10]: say('[DW]   기준 %s' % x)
            except Exception as e:  # noqa: BLE001
                say('[DW] %s 실패 %s' % (u, str(e)[:150]))
        return
    if os.environ.get('PROBE_ONLY') == 'vlast':   # 관광데이터랩: 화면 자료 마지막 날 vs 원천(11월 말·12월 초)
        import store, gzip, life as _lf
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        L = D.get('life') or {}
        say('[VL] 화면 visit_last=%s 월=%s status=%s' % (L.get('visit_last'), sorted((L.get('visit_months') or {}).keys())[-2:], (D.get('status') or {}).get('visitors')))
        for d in ('20261031', '20261115', '20261130', '20261201', '20261205'):
            try: say('[VL] 원천 %s 행 %d' % (d, len(_lf._visit_rows(d, d))))
            except Exception as e: say('[VL] 원천 %s 실패 %s' % (d, str(e)[:120]))  # noqa: E701
        return
    if os.environ.get('PROBE_ONLY') == 'incnow':   # 화면 자료의 사건·사고 후보 기사(최근 3일)
        import store, gzip, re as _re
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        say('[IN] 생성 %s' % D.get('generated_at'))
        for a in ((D.get('life') or {}).get('dhnews') or []):
            if _re.search(r'묵호.*(화재|불)|(화재|불).*묵호', a.get('t', '')):
                say('[IN] %s | %s | %s | %s' % (a.get('at'), a.get('t')[:60], a.get('src'), a.get('inc')))
                try:
                    import fire as _f
                    b = _f._body(_f._decode(a['url']))
                    b = _re.sub(r'\s+', ' ', b)
                    for mm in list(_re.finditer(r'화재|불이|불로', b))[:6]:
                        say('[IB] ' + b[max(0, mm.start() - 150):mm.start() + 150])
                    say('[IB] fire.inc_parse=%s' % _f.inc_parse(a['t'] + ' . ' + b, a.get('at') or ''))
                except Exception as e:  # noqa: BLE001
                    say('[IB] 본문 실패 %s' % str(e)[:100])
        return
    if os.environ.get('PROBE_ONLY') == 'mdata2':   # 인구·자동차·청년·방문자·전력·고용 연월(읽기만)
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        A = D.get('admin') or {}; L = D.get('life') or {}
        say('[M2] admin.ym %s vital %s migration %s youth %s' % (A.get('ym'), (A.get('vital') or {}).get('ym'), (A.get('migration') or {}).get('ym'), (A.get('youth') or D.get('youth') or {}).get('ym')))
        say('[M2] cars %s employ %s vitalm %s' % ((L.get('cars') or {}).get('ym'), (L.get('employ') or {}).get('period'), sorted((L.get('vitalm') or {}).get('months') or [])[-1:] if isinstance((L.get('vitalm') or {}).get('months'), (list, dict)) else (L.get('vitalm') or {}).get('ym')))
        P = L.get('power') or {}
        say('[M2] power ym %s down %s errors %s' % (P.get('ym'), P.get('down'), str(P.get('errors'))[:300]))
        say('[M2] visit_months %s demand %s lpay %s' % (sorted(L.get('visit_months') or [])[-1:], (L.get('demand') or {}).get('ym'), (L.get('lpay') or {}).get('latest')))
        return
    if os.environ.get('PROBE_ONLY') == 'mdata':   # 화면 자료에 들어간 월별 자료의 연월·상태
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        L = D.get('life') or {}; ST = D.get('status') or {}
        for k in ('port', 'wipan', 'power', 'bokjiro', 'waterq', 'attr', 'employ', 'stores', 'tasis', 'licenses', 'social', 'apt'):
            v = L.get(k) or {}
            say('[MD] %s ym=%s at=%s keys=%s | %s' % (k, v.get('ym') or v.get('month') or v.get('latest'), v.get('at'), list(v.keys())[:8], str(ST.get(k))[:120]))
        return
    if os.environ.get('PROBE_ONLY') == 'bjdata':   # 화면 자료에 들어간 복지로 연월
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        B = (D.get('life') or {}).get('bokjiro') or {}
        say('[BJD] at=%s ym=%s prev=%s regions=%d' % (B.get('at'), B.get('ym'), B.get('prev_ym'), len(B.get('regions') or {})))
        say('[BJD] status %s' % ((D.get('status') or {}).get('bokjiro')))
        for k in ('soc_rcp', 'soc_dis', 'soc_fac'):
            v = (D.get('indicators') or {}).get(k) or {}
            say('[BJD] %s %s' % (k, str(v.get('basis') or v.get('src') or v)[:150]))
        return
    if os.environ.get('PROBE_ONLY') == 'wfee':
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        WF = (D.get('life') or {}).get('wfee18') or {}
        say('[WX] errors %s' % WF.get('errors'))
        for k, v in (WF.get('regions') or {}).items():
            say('[WX] %s bill=%s w=%s s=%s base=%s' % (k, v.get('bill'), (v.get('w') or {}).get('cost'), (v.get('s') or {}).get('cost'), (v.get('base') or {}).get('v')))
        F = (D.get('life') or {}).get('waterfee') or {}
        say('[WF] fetched %s' % F.get('fetched'))
        for t in F.get('tables') or []:
            say('[WF] == %s %s' % (t.get('kind'), t.get('cap')))
            for r in t.get('rows') or []:
                say('[WF] ' + ' | '.join(map(str, r)))
        for i in D.get('indicators') or []:
            if i.get('id') in ('w_price', 'w_real'):
                say('[WI] %s %s %s' % (i.get('id'), i.get('period') or i.get('src'), json.dumps(i.get('values') or i.get('vals') or {k: v for k, v in i.items() if k not in ('id',)}, ensure_ascii=False)[:1500]))
        return
    if os.environ.get('PROBE_ONLY') == 'dcbld':
        return dcbld_probe()
    if os.environ.get('PROBE_ONLY') == 'dcnews':
        import fire
        print('[DCN]' + json.dumps(fire.dc_news([], '2026-06-29'), ensure_ascii=False))
        return
    if os.environ.get('PROBE_ONLY') == 'fire':
        return fire_probe()
    if os.environ.get('PROBE_ONLY') == 'tasis':
        return tasis_probe()
    if os.environ.get('PROBE_ONLY') == 'status':
        return status_probe()
    if os.environ.get('PROBE_ONLY') == 'visit':
        return visit_probe()
    if os.environ.get('PROBE_ONLY') == 'death2':
        return death2_probe()
    if os.environ.get('PROBE_ONLY') == 'death':
        return death_probe()
    if os.environ.get('PROBE_ONLY') == 'fee':
        return fee_probe()
    if os.environ.get('PROBE_ONLY') == 'kwater':
        return kwater_probe()
    if os.environ.get('PROBE_ONLY') == 'nlic':
        return nlic_probe()
    if os.environ.get('PROBE_ONLY') == 'portapt':
        return portapt_probe()
    if os.environ.get('PROBE_ONLY') == 'econ3':
        return econ3_probe()
    if os.environ.get('PROBE_ONLY') == 'railjson':
        load_env(); railjson_probe(); return
    if os.environ.get('PROBE_ONLY') == 'train':
        load_env(); train_probe(); return
    if os.environ.get('PROBE_ONLY') == 'ncpms2':
        ncpms2_probe(); return
    if os.environ.get('PROBE_ONLY') == 'ncpms':
        ncpms_probe(); return
    if os.environ.get('PROBE_ONLY') == 'wipan':
        wipan_probe(); return
    if os.environ.get('PROBE_ONLY') == 'chk':
        chk_probe(); return
    if os.environ.get('PROBE_ONLY') == 'agri2':
        agri2_probe(); return
    if os.environ.get('PROBE_ONLY') == 'agri':
        agri_probe(); return
    if os.environ.get('PROBE_ONLY') == 'lock':
        lock_probe(); return
    load_env()
    if os.environ.get('PROBE_ONLY') == 'kbus':
        kbus_probe(); return
    if os.environ.get('PROBE_ONLY') == 'busco':
        busco_probe(); return
    if os.environ.get('PROBE_ONLY') == 'rebuild':
        rebuild_probe(); return
    if os.environ.get('PROBE_ONLY') == 'lofinlist':
        lofinlist_probe(); return
    if os.environ.get('PROBE_ONLY') == 'lofin':
        lofin_probe(); return
    if os.environ.get('PROBE_ONLY') == 'bld':
        bld_probe(); return
    if os.environ.get('PROBE_ONLY') == 'annex3':
        annex3_probe(); return
    if os.environ.get('PROBE_ONLY') == 'annex2':
        annex2_probe(); return
    if os.environ.get('PROBE_ONLY') == 'annex':
        annex_probe(); return
    if os.environ.get('PROBE_ONLY') == 'ordin':
        ordin_probe()
        return
    if os.environ.get('PROBE_ONLY') == 'land':
        land_probe()
        return
    if os.environ.get('PROBE_ONLY', '').startswith('sbtest_'):
        supabase_test(os.environ['PROBE_ONLY'][7:])
        return
    if os.environ.get('PROBE_ONLY') == 'fixyouth':
        fixyouth_probe(); return
    if os.environ.get('PROBE_ONLY') == 'refdate':
        refdate_probe(); return
    if os.environ.get('PROBE_ONLY') == 'lic':
        lic_probe(); return
    if os.environ.get('PROBE_ONLY') == 'statemsg':
        statemsg_probe(); return
    if os.environ.get('PROBE_ONLY') == 'adminchk':
        adminchk_probe(); return
    if os.environ.get('PROBE_ONLY') == 'supabase':
        supabase_probe()
        return
    if os.environ.get('PROBE_ONLY') == 'jumin':   # 행안부 주민등록 통계 사이트(전입·전출 어디서·어디로) 열리는지
        import urllib.request as ur, ssl
        cx = ssl.create_default_context(); cx.check_hostname = False; cx.verify_mode = ssl.CERT_NONE
        for u in ('https://rdoa.jumin.go.kr/openStats/selectConPpltnData', 'https://jumin.mois.go.kr/', 'https://rdoa.jumin.go.kr/openStats/'):
            try:
                with ur.urlopen(ur.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=25, context=cx) as r:
                    b = r.read().decode('utf-8', 'replace')
                say('[JM] %s → %d %d자' % (u, r.status, len(b)))
                import re as _re
                say('[JM] 제목 ' + ' | '.join(_re.findall(r'<title>(.*?)</title>', b, _re.S))[:200])
                for m in sorted(set(_re.findall(r'(?:href|action|url)\s*[=:]\s*["\']([^"\']*(?:openStats|select)[^"\']*)', b)))[:80]:
                    say('[JM] 링크 ' + m)
                for m in sorted(set(_re.findall(r'(전입[^<"]{0,30}|전출[^<"]{0,30}|이동[^<"]{0,20})', b)))[:40]:
                    say('[JM] 글 ' + m)
            except Exception as e:  # noqa: BLE001
                say('[JM] %s 실패 %s' % (u, str(e)[:160]))
        try:
            import common
            b = common.kr_get('https://rdoa.jumin.go.kr/openStats/selectConPpltnData')
            say('[JM] 중계 %s' % str(b)[:300])
        except Exception as e:  # noqa: BLE001
            say('[JM] 중계 실패 %s' % str(e)[:200])
        return
    if os.environ.get('PROBE_ONLY') == 'inc':   # 오늘의 특이사항 사건·사고: 동해시 기사 → 본문에서 시각·장소·피해
        sys.path.insert(0, os.path.dirname(__file__)); import fire
        hn = fire.dh_news([])
        n = fire.inc_detail(hn, 8)
        print('[INC] 기사', len(hn), '상세', n)
        for a in hn:
            if 'inc' in a: print('[INC]', a['at'], a['t'][:50], '|', a['src'], '|', a['inc'])
        return
    if os.environ.get('PROBE_ONLY') == 'wlaw3':
        import wfee18, base64, gzip as _gz
        C = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'config', 'codes.json'), encoding='utf-8'))
        R = {}
        for r in C['regions']:
            for k in ('w', 's'):
                try:
                    R.setdefault(r['name'], {})[k] = wfee18.fetch_raw(r['full'], k)
                except Exception as e:  # noqa: BLE001
                    R.setdefault(r['name'], {})[k] = {'err': str(e)[:200]}
        b = base64.b64encode(_gz.compress(json.dumps(R, ensure_ascii=False).encode())).decode()
        for i in range(0, len(b), 3000):
            say('[W3]' + b[i:i + 3000])
        return
    if os.environ.get('PROBE_ONLY') == 'wlaw2':
        import landlaw, hwp, urllib.request, re as _re, time as _t
        C = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'config', 'codes.json'), encoding='utf-8'))
        PAT = {'w': r'(상)?수도\s*(급수)?\s*(사용)?\s*조례$', 's': r'하수도\s*(사용)?\s*조례$'}
        for r in C['regions']:
            for k, q in (('w', '수도'), ('s', '하수도')):
                try:
                    j = landlaw._get(landlaw.SEARCH, {'target': 'ordin', 'query': r['full'] + ' ' + q, 'display': '50'})
                    hits = [it for it in landlaw._as_list((j.get('OrdinSearch') or {}).get('law')) if (it.get('지자체기관명') or '').endswith(r['full']) and it.get('자치법규종류') == '조례']
                    pick = [h for h in hits if _re.search(PAT[k], h.get('자치법규명', '')) and not _re.search('마을|소규모|직영|회계|설치|원인자|대행|위탁|하수도' if k == 'w' else '마을|직영|회계|설치|원인자|대행|위탁|분뇨|개인', h.get('자치법규명', '').replace(r['full'], ''))]
                    if not pick:
                        say('[W2] %s %s 못 찾음: %s' % (r['name'], k, ' / '.join(h.get('자치법규명') for h in hits[:12]))); continue
                    L = landlaw._get(landlaw.SERVICE, {'target': 'ordin', 'MST': pick[0]['자치법규일련번호']}).get('LawService') or {}
                    info = L.get('자치법규기본정보') or {}
                    say('[W2] %s %s %s 시행 %s' % (r['name'], k, info.get('자치법규명'), info.get('시행일자')))
                    for b in landlaw._as_list((L.get('별표') or {}).get('별표단위')):
                        t = b.get('별표제목') or ''
                        if not _re.search('요율|요금|사용료 산정|사용료|정액', t) or _re.search('수질|점용|감면|원인자|분뇨|과태료|구분표', t):
                            continue
                        url = (b.get('별표첨부파일명') or '').replace('http://', 'https://')
                        d = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
                        md = hwp.hwp_text(d)
                        say('[W2]   ## %s (%d자)' % (t, len(md)))
                        for ln in md.split('\n'):
                            if ln.strip() and _re.search('가정|가 정|구경|13|일반|적용|년|단가|원', ln):
                                say('[W2]     ' + _re.sub(r'\s+', ' ', ln)[:260])
                        _t.sleep(0.3)
                except Exception as e:  # noqa: BLE001
                    say('[W2] %s %s 실패 %s' % (r['name'], k, str(e)[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'wlaw':
        import landlaw, re as _re, time as _t
        C = json.load(open(os.path.join(os.path.dirname(__file__), '..', 'config', 'codes.json'), encoding='utf-8'))
        for r in C['regions']:
            for kw in ('수도 급수 조례', '하수도 사용 조례'):
                try:
                    j = landlaw._get(landlaw.SEARCH, {'target': 'ordin', 'query': r['full'] + ' ' + kw.split()[0], 'display': '30'})
                    hits = [it for it in landlaw._as_list((j.get('OrdinSearch') or {}).get('law')) if (it.get('지자체기관명') or '').endswith(r['full'])]
                    say('[WL] %s %s 후보: %s' % (r['name'], kw, ' / '.join('%s(%s)' % (h.get('자치법규명'), h.get('자치법규종류')) for h in hits[:8])))
                    pick = [h for h in hits if h.get('자치법규종류') == '조례' and (('하수도' in kw) == ('하수도' in h.get('자치법규명', ''))) and _re.search('급수|사용|수도 조례|하수도 조례', h.get('자치법규명', ''))]
                    if not pick:
                        continue
                    L = landlaw._get(landlaw.SERVICE, {'target': 'ordin', 'MST': pick[0]['자치법규일련번호']}).get('LawService') or {}
                    info = L.get('자치법규기본정보') or {}
                    say('[WL] %s 선택 %s 시행 %s' % (r['name'], info.get('자치법규명'), info.get('시행일자')))
                    for a in landlaw._as_list((L.get('조문') or {}).get('조')):
                        if '요금' in (a.get('조제목') or '') or '사용료' in (a.get('조제목') or ''):
                            say('[WL]   조 %s: %s' % (a.get('조제목'), _re.sub(r'\s+', ' ', a.get('조내용') or '')[:400]))
                    for b in landlaw._as_list((L.get('별표') or {}).get('별표단위')):
                        say('[WL]   별표 %s | %s' % (b.get('별표제목'), (b.get('별표첨부파일명') or '')[:120]))
                    _t.sleep(0.4)
                except Exception as e:  # noqa: BLE001
                    say('[WL] %s %s 실패 %s' % (r['name'], kw, str(e)[:150]))
        return
    if os.environ.get('PROBE_ONLY') == 'hosp':   # 심평원 병원정보 강원 코드 확인
        import urllib.request, urllib.parse
        k = os.environ.get('DATA_GO_KR_KEY', '').strip()
        k = urllib.parse.unquote(k) if '%' in k else k
        import urllib.error
        for sd, ep in (('320000', 'hospInfoServicev2/getHospBasisList'), ('320000', 'pharmacyInfoService/getParmacyBasisList'), ('320000', 'MadmDtlInfoService2.7/getDtlInfo2.7'), ('', 'hospInfoServicev2/getHospBasisList')):
            q = urllib.parse.urlencode({'serviceKey': k, 'sidoCd': sd, 'numOfRows': '2', 'pageNo': '1', '_type': 'json'})
            try:
                t = ep + ' ' + urllib.request.urlopen('https://apis.data.go.kr/B551182/' + ep + '?' + q, timeout=40).read().decode('utf-8', 'replace')
            except urllib.error.HTTPError as e:
                t = ep + ' ERR %s %s' % (e.code, e.read()[:500].decode('utf-8', 'replace').replace('\n', ' '))
            except Exception as e:  # noqa: BLE001
                t = ep + ' ERR ' + str(e)
            say('[HP] %s %s' % (sd, t[:700]))
        from common import kr_get
        for ep in ('hospInfoServicev2/getHospBasisList', 'pharmacyInfoService/getParmacyBasisList'):
            try:
                t = kr_get('https://apis.data.go.kr/B551182/' + ep, {'serviceKey': k, 'sidoCd': '320000', 'numOfRows': '2', 'pageNo': '1', '_type': 'json'})
                t = t if isinstance(t, str) else (t.decode('utf-8', 'replace') if isinstance(t, bytes) else json.dumps(t, ensure_ascii=False))
            except Exception as e:  # noqa: BLE001
                t = 'ERR ' + str(e)
            say('[HP] 중계 %s %s' % (ep, t[:700]))
        return
    if os.environ.get('PROBE_ONLY') == 'tourdesc':   # 관광공사 개요(overview) — 관광지도 설명 보충 → [TD] JSON
        import urllib.request, urllib.parse, re as _re
        k = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        T = json.load(open(os.path.join(ROOT, 'config', 'tourmap.json'), encoding='utf-8'))
        out = {}
        for sp in T['spots']:
            if not sp.get('cid'):
                continue
            q = urllib.parse.urlencode({'serviceKey': k, 'MobileOS': 'ETC', 'MobileApp': 'donghae', '_type': 'json', 'contentId': sp['cid']})
            try:
                d = json.loads(urllib.request.urlopen('https://apis.data.go.kr/B551011/KorService2/detailCommon2?' + q, timeout=30).read().decode('utf-8'))
                it = ((((d.get('response') or {}).get('body') or {}).get('items') or {}) or {}).get('item') or []
                ov = (it[0] if it else {}).get('overview') or ''
            except Exception as e:  # noqa: BLE001
                ov = 'ERR ' + str(e)[:80]
            out[sp['name']] = _re.sub(r'<[^>]+>', ' ', ov).strip()
        say('[TD] ' + json.dumps(out, ensure_ascii=False))
        return
    if os.environ.get('PROBE_ONLY') == 'tourlist':   # 관광공사 동해 관광정보 전부(좌표·사진) → [TL] JSON
        import urllib.request, urllib.parse
        k = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        allx = []
        for ct in ('12', '14', '15', '25', '28', '32', '38'):
            q = urllib.parse.urlencode({'serviceKey': k, 'MobileOS': 'ETC', 'MobileApp': 'donghae', '_type': 'json', 'numOfRows': '500', 'pageNo': '1', 'lDongRegnCd': '51', 'lDongSignguCd': '170', 'contentTypeId': ct, 'arrange': 'A'})
            try:
                d = json.loads(urllib.request.urlopen('https://apis.data.go.kr/B551011/KorService2/areaBasedList2?' + q, timeout=40).read().decode('utf-8'))
                it = ((((d.get('response') or {}).get('body') or {}).get('items') or {}) or {}).get('item') or []
            except Exception as e:  # noqa: BLE001
                say('[TL] 오류 %s %s' % (ct, str(e)[:200])); it = []
            for x in it:
                allx.append([x.get('title'), ct, x.get('mapy'), x.get('mapx'), x.get('addr1'), x.get('tel'), x.get('firstimage'), x.get('contentid')])
        say('[TL] ' + json.dumps(allx, ensure_ascii=False))
        return
    if os.environ.get('PROBE_ONLY') == 'tourgeo':   # 관광지도 명소 좌표(카카오 장소 검색) → [TG] JSON
        import urllib.request, urllib.parse
        k = os.environ.get('KAKAO_REST_KEY', '').strip()
        T = json.load(open(os.path.join(ROOT, 'config', 'tourmap.json'), encoding='utf-8'))
        res = {}
        for sp in T['spots']:
            hit = None
            for q in ('동해시 ' + sp['name'], sp['name'], sp.get('addr') or ''):
                if not q:
                    continue
                for ep in ('search/keyword.json', 'search/address.json'):
                    try:
                        rq = urllib.request.Request('https://dapi.kakao.com/v2/local/%s?%s' % (ep, urllib.parse.urlencode({'query': q, 'size': 5})), headers={'Authorization': 'KakaoAK ' + k})
                        d = json.loads(urllib.request.urlopen(rq, timeout=20).read().decode('utf-8'))
                    except Exception as e:  # noqa: BLE001
                        d = {}
                    for x in d.get('documents') or []:
                        ad = (x.get('address_name') or '') + ' ' + (x.get('road_address_name') or '')
                        if '동해시' in ad:
                            hit = {'lat': round(float(x['y']), 6), 'lng': round(float(x['x']), 6), 'kname': x.get('place_name') or x.get('address_name'), 'kaddr': x.get('road_address_name') or x.get('address_name'), 'q': q}
                            break
                    if hit:
                        break
                if hit:
                    break
            if not hit:   # 카카오 안 되면 오픈스트리트맵(Nominatim, 1초 간격)
                import time as _t
                for q in (sp['name'] + ', 동해시', sp['name'], (sp.get('addr') or '').replace('동해시 ', '동해시 ') ):
                    if not q.strip(', '):
                        continue
                    _t.sleep(1.1)
                    try:
                        rq = urllib.request.Request('https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode({'q': q, 'format': 'json', 'limit': 5, 'countrycodes': 'kr', 'viewbox': '128.95,37.62,129.20,37.42', 'bounded': 1, 'accept-language': 'ko'}), headers={'User-Agent': 'donghae-office/1.0 (gkdlrkdgml-lang@users.noreply.github.com)'})
                        d = json.loads(urllib.request.urlopen(rq, timeout=20).read().decode('utf-8'))
                    except Exception as e:  # noqa: BLE001
                        d = []
                    if d:
                        x = d[0]; hit = {'lat': round(float(x['lat']), 6), 'lng': round(float(x['lon']), 6), 'kname': x.get('display_name', '')[:60], 'q': q, 'src': 'osm'}
                        break
            res[sp['name']] = hit
        say('[TG] ' + json.dumps(res, ensure_ascii=False))
        return
    if os.environ.get('PROBE_ONLY') == 'snow':   # 기상청 API허브 적설
        import urllib.request, datetime
        k = os.environ.get('KMA_HUB_KEY', '').strip()
        say('[SN] 키 길이 %d' % len(k))
        tm = (datetime.datetime.utcnow() + datetime.timedelta(hours=9)).strftime('%Y%m%d%H00')
        for u in ('https://apihub.kma.go.kr/api/typ01/url/kma_snow1.php?sd=tot&tm=%s&help=1&authKey=%s' % (tm, k),
                  'https://apihub.kma.go.kr/api/typ01/url/kma_snow1.php?sd=day&tm=%s&help=0&authKey=%s' % (tm, k)):
            try:
                t = urllib.request.urlopen(u, timeout=40).read().decode('euc-kr', 'replace')
            except Exception as e:  # noqa: BLE001
                t = 'ERR ' + str(e)
            lines = t.splitlines()
            say('[SN] %d줄 머리: %s' % (len(lines), ' / '.join(lines[:14])[:1500]))
            say('[SN] 강원 동해안: %s' % [l for l in lines if any(n in l for n in ('동해', '강릉', '삼척', '대관령', '태백', '106', '105'))][:10])
        return
    if os.environ.get('PROBE_ONLY') == 'its':   # 국가교통정보센터 돌발상황·재난상황 — 동해 둘레(시험)
        import urllib.request, urllib.parse
        k = os.environ.get('ITS_KEY', '').strip()
        say('[IT] 키 길이 %d' % len(k))
        box = {'minX': '128.95', 'maxX': '129.20', 'minY': '37.42', 'maxY': '37.62'}
        for ep, prm in (('eventInfo', dict(box, type='all', eventType='all', getType='json')),
                        ('eventInfo', dict(type='all', eventType='all', getType='json', minX='128.0', maxX='129.6', minY='37.0', maxY='38.6')),
                        ('disasterInfo', dict(box, getType='json')), ('disaster', dict(box, getType='json'))):
            from common import kr_get
            try:
                t = kr_get('https://openapi.its.go.kr:9443/' + ep, dict(prm, apiKey=k))
                t = t if isinstance(t, str) else (t.decode('utf-8', 'replace') if isinstance(t, bytes) else json.dumps(t, ensure_ascii=False))
            except Exception as e:  # noqa: BLE001
                t = 'ERR ' + str(e) + ' ' + (e.read()[:300].decode('utf-8', 'replace') if hasattr(e, 'read') else '')
            say('[IT] %s %s → %s' % (ep, prm.get('minX'), t.replace(chr(10), ' ')[:2500]))
        return
    if os.environ.get('PROBE_ONLY') == 'wipanm':   # 위판 원본에 올라온 달
        import wipan
        mi = wipan.months_index()
        say('[WM] %s' % (sorted(mi)[-5:] if isinstance(mi, dict) else str(mi)[-400:]))
        return
    if os.environ.get('PROBE_ONLY') == 'holiday':   # 한국천문연구원 특일정보(공휴일)
        import urllib.request, urllib.parse
        k = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        for y in ('2026', '2027'):
            q = urllib.parse.urlencode({'serviceKey': k, 'solYear': y, 'numOfRows': '50', '_type': 'json'})
            try:
                t = urllib.request.urlopen('https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo?' + q, timeout=40).read().decode('utf-8', 'replace')
            except Exception as e:  # noqa: BLE001
                t = 'ERR ' + str(e) + ' ' + (e.read()[:300].decode('utf-8', 'replace') if hasattr(e, 'read') else '')
            say('[HD] %s %s' % (y, t.replace(chr(10), ' ')[:1500]))
        return
    if os.environ.get('PROBE_ONLY') == 'portitems':   # 품목별 물동량 받아 둔 달 + 원본에 새 달 있는지
        import store, gzip, port
        st = json.loads(gzip.decompress(store.get('cache/state.json.gz')).decode('utf-8'))
        it = ((st.get('life') or st).get('port') or {}).get('items') or {}
        say('[PI] 받아 둔 달: %s' % sorted(it))
        for ym in ('202609', '202610', '202611'):
            try:
                d = port._nlic_month(int(ym[:4]), int(ym[4:]))
                say('[PI] 원본 %s: %s' % (ym, None if not d else '%d개 항만, 동해 %s' % (len(d), [k for k in d if '동해' in k])))
            except Exception as e:  # noqa: BLE001
                say('[PI] 원본 %s 오류 %s' % (ym, str(e)[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'status':   # 원천별 마지막 성공·메시지(달 자료가 몇 월분인지)
        import store, gzip
        st = json.loads(gzip.decompress(store.get('cache/state.json.gz')).decode('utf-8')).get('status', {})
        for k in sorted(st):
            v = st[k] or {}
            say('[ST] %s | %s | %s' % (k, v.get('ok_at') or v.get('at') or '', str(v.get('msg') or v.get('err') or '')[:150]))
        return
    if os.environ.get('PROBE_ONLY') == 'ls_hist':
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        say('[LH] %s %s' % (D.get('generated_at'), json.dumps(((D.get('life') or {}).get('landslide') or {}).get('hist'), ensure_ascii=False)[:800]))
        return
    if os.environ.get('PROBE_ONLY') == 'ls_seed':   # 수집 전에 지나간 동해 21시 실황 경보(산림청 알림톡) 이력에 넣기
        import store, gzip
        st = json.loads(gzip.decompress(store.get('cache/state.json.gz')).decode('utf-8'))
        L = st.setdefault('life', {}).setdefault('landslide', {})
        h = L.setdefault('hist', [])
        if not any(x.get('name') == '동해시' and x.get('at') == '2026-12-05 21:00' for x in h):
            h.insert(0, {'type': '실황', 'name': '동해시', 'kind': '경보', 'at': '2026-12-05 21:00', 'src': '산림청 산사태방지과 알림톡',
                         'emd': [{'name': '묵호진동', 'kind': '경보'}, {'name': '어달동', 'kind': '경보'}, {'name': '대진동', 'kind': '경보'}]})
        store.put('cache/state.json.gz', gzip.compress(json.dumps(st, ensure_ascii=False).encode('utf-8'), 6), 'application/gzip')
        say('[LS] seed ok %d' % len(h))
        return
    if os.environ.get('PROBE_ONLY') == 'monthly_reset':   # 월별 자료를 다음 수집 때 다시 확인(캐시 날짜만 지움)
        import store, gzip
        st = json.loads(gzip.decompress(store.get('cache/state.json.gz')).decode('utf-8'))
        for k in ('power', 'port', 'wipan', 'bokjiro', 'waterq', 'attr', 'visitors', 'employ'):
            if isinstance((st.get('life') or {}).get(k), dict):
                st['life'][k]['at'] = '2000-01-01'
                say('[MR] %s' % k)
        store.put('cache/state.json.gz', gzip.compress(json.dumps(st, ensure_ascii=False).encode('utf-8'), 6), 'application/gzip')
        return
    if os.environ.get('PROBE_ONLY') == 'wfee_reset':   # 18개 수도요금을 다음 수집 때 다시 받게(캐시 날짜만 지움)
        import store, gzip
        st = json.loads(gzip.decompress(store.get('cache/state.json.gz')).decode('utf-8'))
        w = (st.get('life') or {}).get('wfee18') or {}
        w['at'] = '2000-01-01'
        for v in (w.get('raw') or {}).values():
            for d in v.values():
                d['errs'] = d.get('errs') or ['다시 받기']
        store.put('cache/state.json.gz', gzip.compress(json.dumps(st, ensure_ascii=False).encode('utf-8'), 6), 'application/gzip')
        say('[WR] reset ok')
        return
    if os.environ.get('PROBE_ONLY') == 'sansatai':   # 산사태정보시스템 주소·자료 찾기
        import urllib.request, re as _re
        seen = set()
        def get(u, data=None):
            rq = urllib.request.Request(u, data=data, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://sansatai.forest.go.kr/'})
            return urllib.request.urlopen(rq, timeout=30).read().decode('utf-8', 'replace')
        B = 'https://sansatai.forest.go.kr/mhms_pub'
        import urllib.parse as _up, json as _j
        h = get(B + '/mhms/forecast/rltmListPage.do')
        for m in sorted(set(_re.findall(r'url\s*:\s*["\']([^"\']+\.do)', h))):
            say('[SC1] url ' + m)
        k = h.find('rltmDetail'); say('[SC1] ' + _re.sub(r'\s+', ' ', h[max(0, k - 300):k + 500]))
        r = _j.loads(get(B + '/mhms/forecast/rltmList.do'))
        L = r.get('list') or []
        say('[SC0] 실황 전체 %d건, 분석시각 %s' % (len(L), sorted({x.get('rltmInfoAnlssDtm') for x in L})))
        E = _j.loads(get(B + '/mhms/forecast/expectList.do')).get('list') or []
        say('[SC0] 예측 전체 %d건, 분석시각 %s, 강원 %s' % (len(E), sorted({x.get('prctnInfoAnlssDtm') for x in E}), [(x.get('lgdngNm'), x.get('frcstIssuKindCd')) for x in E if '강원' in (x.get('lgdngNm') or '')]))
        say('[SC0] 강원 실황: %s' % [(x.get('lgdngNm'), x.get('frcstIssuKindCd'), x.get('rltmInfoAnlssDtm')) for x in L if '강원' in (x.get('lgdngNm') or '')])
        import landslide as _ls
        d = _ls.fetch(); say('[SC0] fetch rltm=%s expect=%s fc=%s' % ([(x['name'], x['kind'], x['at'], [e['name'] for e in x['emd']]) for x in d['rltm']], [(x['name'], x['kind']) for x in d['expect']], d['forecast']))
        say('[SC2] 실황 %d건 %s' % (len(L), [(x.get('lgdngNm'), x.get('frcstIssuKindCd'), x.get('rltmInfoId'), x.get('rltmInfoAnlssDtm')) for x in L[:12]]))
        for x in [y for y in L if '강원' in (y.get('lgdngNm') or '')][:3]:
            for u in ['/mhms/forecast/rltmDetail.do?' + _up.urlencode({'rltmInfoId': x.get('rltmInfoId')})]:
                try:
                    d = _j.loads(get(B + u))
                    say('[SC3] %s → %s' % (u, [(y.get('lgdngNm'), y.get('frcstIssuKindCd'), y.get('rltmInfoEmndnCd')) for y in d.get('list') or []]))
                except Exception as e:  # noqa: BLE001
                    say('[SC3] %s 실패 %s' % (u, str(e)[:150]))
        for u in []:
            try:
                h = get(u)
                say('[SS] %s %d자 제목 %s' % (u, len(h), (_re.search(r'<title>(.*?)</title>', h, _re.S) or [0, ''])[1].strip()[:60]))
                for m in sorted(set(_re.findall(r'["\'](/[A-Za-z0-9_/.-]+\.(?:do|jsp|js|json))', h))):
                    if m not in seen:
                        seen.add(m); say('[SS]   ' + m)
                for m in _re.findall(r'<a[^>]+href="([^"]+)"[^>]*>\s*([^<]{2,30})<', h)[:80]:
                    say('[SA] %s | %s' % (m[1].strip(), m[0]))
            except Exception as e:  # noqa: BLE001
                say('[SS] %s 실패 %s' % (u, str(e)[:150]))
        return
    if os.environ.get('PROBE_ONLY') == 'bokjiro':   # 복지로 통계표마다 공개된 최근 달
        import sources
        for key, v in sources.BJ_SETS.items():
            n, cl, tbl = v[0], v[1], v[2]
            try:
                yms = sources._bj_post('selectParamStatYm.do', {'datsClCrit': 'WS', 'datsClNo': cl, 'datsNo': n, 'datTbl': tbl},
                                       sources.BOKJIRO + 'SociGuaStatDetailIframe.do?datsNo=22&datsClNo=1041&datsClCrit=WS')
                say('[BJ] %s %s' % (key, [x.get('statYm') for x in (yms or {}).get('paramStatYm') or []][:3]))
            except Exception as e:  # noqa: BLE001
                say('[BJ] %s 실패 %s' % (key, str(e)[:120]))
        return
    if os.environ.get('PROBE_ONLY') == 'edusport':   # 평생학습 강좌·체육 프로그램 표준데이터(동해시 있는지)
        from urllib.parse import unquote
        key = unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        for path in ('tn_pubr_public_lftm_lrn_lctre_api', 'tn_pubr_public_lifelong_lrn_lctre_api', 'tn_pubr_public_lfdlrn_lctre_api', 'tn_pubr_public_lifelong_lctre_api',
                     'tn_pubr_public_sprt_fclty_prgrm_api', 'tn_pubr_public_pblsprt_fclty_prgrm_api', 'tn_pubr_public_sports_lctre_api', 'tn_pubr_public_phstrn_fclty_api'):
            try:
                import common as _cm
                t = _cm.http_get('https://api.data.go.kr/openapi/' + path, {'serviceKey': key, 'type': 'json', 'numOfRows': '1000', 'pageNo': '1'}, tries=1, timeout=40)
                j = json.loads(t); body = (j.get('response') or j).get('body') or {}
                it = (body.get('items') or {}); it = it.get('item', it) if isinstance(it, dict) else it
                it = [it] if isinstance(it, dict) else (it or [])
                dh = [x for x in it if '동해' in json.dumps(x, ensure_ascii=False)]
                say('[ES] %s 전체 %s · 첫쪽 동해 %d · 항목 %s' % (path, body.get('totalCount'), len(dh), list((it or [{}])[0].keys())[:14]))
                for x in dh[:3]: say('[ES]   %s' % json.dumps(x, ensure_ascii=False)[:300])
            except Exception as e:  # noqa: BLE001
                say('[ES] %s 실패 %s' % (path, str(e)[:120]))
        return
    if os.environ.get('PROBE_ONLY') == 'finfinal':   # 지방재정365 최종(JFIED)·세입예산(ARBGT) 2026 내용 확인(읽기만)
        import sources as _s
        S, C = settings(), codes()
        for key in ('finance_final', 'budget_accounts', 'finance'):
            src = S['sources'][key]
            for y in ('2026', '2025'):
                try:
                    rr = [r for r in _s._call(src, {'fyr': y}, '%s_%s' % (key, y)) if r.get('fyr')]
                    dh = [r for r in rr if '동해' in str(r.get('laf_hg_nm'))]
                    say('[FF] %s %s 전체 %d · 항목 %s' % (key, y, len(rr), sorted(rr[0].keys()) if rr else []))
                    if dh: say('[FF]   동해 %s' % json.dumps(dh[0], ensure_ascii=False)[:400])
                except Exception as e:  # noqa: BLE001
                    say('[FF] %s %s 실패 %s' % (key, y, str(e)[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'fin27':   # 2027 당초예산: 지방재정365 원본에 강원 몇 곳 올라왔나(읽기만)
        import sources as _s
        S, C = settings(), codes()
        for key in ('finance', 'budget_accounts'):
            src = S['sources'][key]
            for y in ('2027', '2026'):
                try:
                    rr = [r for r in _s._call(src, {'fyr': y}, '%s_%s' % (key, y)) if r.get('fyr')]
                    gw = [r for r in rr if '강원' in str(r.get('wa_laf_hg_nm', '') or r.get('sido_nm', '') or json.dumps(r, ensure_ascii=False))]
                    nm = sorted(set(str(r.get('laf_hg_nm') or r.get('sgg_nm') or '') for r in gw))
                    say('[F7] %s %s 전체 %d · 강원 %d줄 · 시군 %d %s' % (key, y, len(rr), len(gw), len(nm), nm[:20]))
                    dh = [r for r in gw if '동해' in json.dumps(r, ensure_ascii=False)]
                    if dh: say('[F7]   동해 %s' % json.dumps(dh[0], ensure_ascii=False)[:400])
                except Exception as e:  # noqa: BLE001
                    say('[F7] %s %s 실패 %s' % (key, y, str(e)[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'wpchk':   # 위판: 저장된 달 + 원본 swagger에 올라온 달(읽기만)
        import urllib.request as _u, gzip as _g, common as _cm, re as _r
        sk = os.environ.get('SUPABASE_SERVICE_KEY', '')
        b = _u.urlopen(_u.Request('https://zkdsystvrakicrkckcrd.supabase.co/storage/v1/object/dash/data/data.json.gz', headers={'apikey': sk, 'Authorization': 'Bearer ' + sk}), timeout=60).read()
        try: b = _g.decompress(b)
        except Exception: pass
        W = ((json.loads(b).get('life') or {}).get('wipan')) or {}
        say('[WC] saved at %s errors %s months %s' % (W.get('at'), W.get('errors'), sorted(W.get('months') or {})[-4:]))
        dd = sorted(((W.get('daily') or {}) if isinstance(W.get('daily'), dict) else {}).keys())[-3:]
        say('[WC] daily last %s keys %s' % (dd, list(W.keys())))
        sw = json.loads(_cm.http_get('https://infuser.odcloud.kr/oas/docs', {'namespace': '15102792/v1'}, tries=3, timeout=60))
        tl = sorted(set(_r.findall(r'(\d{8})', ' '.join((v.get('get') or {}).get('summary', '') for v in (sw.get('paths') or {}).values()))))
        say('[WC] swagger 날짜 %s · paths %d' % (tl[-5:], len(sw.get('paths') or {})))
        return
    if os.environ.get('PROBE_ONLY') == 'portchk':   # 항만: 저장된 달 + 원본 API 최신 달 확인(읽기만)
        import urllib.request as _u, gzip as _g, port as _pt, common as _cm
        sk = os.environ.get('SUPABASE_SERVICE_KEY', '')
        b = _u.urlopen(_u.Request('https://zkdsystvrakicrkckcrd.supabase.co/storage/v1/object/dash/data/data.json.gz', headers={'apikey': sk, 'Authorization': 'Bearer ' + sk}), timeout=60).read()
        try: b = _g.decompress(b)
        except Exception: pass
        P = ((json.loads(b).get('life') or {}).get('port')) or {}
        say('[PC] saved at %s keys %s' % (P.get('at'), list(P.keys())))
        for k in ('vessel', 'cargo', 'items'):
            v = P.get(k)
            if isinstance(v, dict): say('[PC] %s 달 %s' % (k, sorted(v)[-4:]))
            elif isinstance(v, list): say('[PC] %s list %d last %s' % (k, len(v), json.dumps(v[-1:], ensure_ascii=False)[:200]))
        for path, prm in (('SsopVsslEtryndHarbor2/YM', 'ym'), ('SsopCargFrghtCoastal2/Ym', 'ym')):
            for ym in ('202610', '202611', '202612'):
                try:
                    t = _cm.http_get(_pt.B + path, {'serviceKey': _pt._key(), 'pageNo': '1', 'numOfRows': '3', 'sym': ym, 'eym': ym}, tries=2, timeout=60)
                    import re as _r; say('[PC] %s %s → total %s · ym %s' % (path, ym, _pt._tag(t, 'totalCount'), sorted(set(_r.findall(r'<useYm>(\d+)</useYm>', t)))))
                except Exception as e:  # noqa: BLE001
                    say('[PC] %s %s 실패 %s' % (path, ym, str(e)[:150]))
        return
    if os.environ.get('PROBE_ONLY') == 'fdump':   # 화면 확인용: 경제 화면에 필요한 실제 값만 로그로(공개 통계·집계값만)
        import urllib.request as _u, gzip as _g
        sk = os.environ.get('SUPABASE_SERVICE_KEY', '')
        b = _u.urlopen(_u.Request('https://zkdsystvrakicrkckcrd.supabase.co/storage/v1/object/dash/data/data.json.gz', headers={'apikey': sk, 'Authorization': 'Bearer ' + sk}), timeout=60).read()
        try: b = _g.decompress(b)
        except Exception: pass
        D = json.loads(b); L = D.get('life') or {}
        out = {'me': D.get('me'), 'life': {k: L.get(k) for k in ('licenses', 'stores', 'lpay', 'economy', 'tasis', 'employ')}, 'indicators': [i for i in (D.get('indicators') or []) if i.get('id') in ('biz_close_rate', 'biz_active', 'emp_rate', 'biz_new', 'biz_net', 'biz_yoy')]}
        if out['life'].get('stores'): out['life']['stores'] = {k: v for k, v in out['life']['stores'].items() if k != 'regions'} | {'regions': {n: {'total': r.get('total')} for n, r in (L['stores'].get('regions') or {}).items()}}
        t = json.dumps(out, ensure_ascii=False)
        for i in range(0, len(t), 3000): say('[FD]%05d %s' % (i // 3000, t[i:i + 3000]))
        return
    if os.environ.get('PROBE_ONLY') == 'sfile4':   # 다운로드 함수 내용 찾기(읽기만)
        import re as _re, urllib.request as _u
        def gt(u):
            for k in range(4):
                try: return _u.urlopen(_u.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=90).read().decode('utf-8', 'ignore')
                except Exception: import time; time.sleep(15)
            return ''
        h = gt('https://www.data.go.kr/data/15083033/fileData.do')
        srcs = [x for x in _re.findall(r'<script[^>]+src="([^"]+)"', h) if 'tcs' in x or 'dss' in x or 'file' in x.lower() or 'detail' in x.lower()]
        say('[S4] srcs %s' % srcs)
        for sc in srcs:
            js = gt('https://www.data.go.kr' + sc if sc.startswith('/') else sc)
            for kw in ('fn_fileDataDown', 'openFileDetailPopup', 'fileDownload.do', 'selectFileDataDownload', 'histSn', 'HistSn'):
                for m in list(_re.finditer(kw, js))[:3]:
                    say('[S4] %s %s … %s' % (sc[-30:], kw, _re.sub(r'\s+', ' ', js[m.start():m.start() + 700])))
        for m in list(_re.finditer('openFileDetailPopup', h))[:3]:
            say('[S4] page … %s' % _re.sub(r'\s+', ' ', h[m.start():m.start() + 700]))
        return
    if os.environ.get('PROBE_ONLY') == 'sfile3':   # 주기성 과거 데이터 목록 → 2026-06-30 파일 받아 9월 목록과 비교(읽기만)
        import re as _re, urllib.request as _u, urllib.parse as _up, http.cookiejar as _cj, store as _st, gzip as _g, zipfile as _z, io as _io, csv as _csv
        op = _u.build_opener(_u.HTTPCookieProcessor(_cj.CookieJar())); H = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.data.go.kr/data/15083033/fileData.do', 'X-Requested-With': 'XMLHttpRequest'}
        def go(u, data=None, t=90):
            import time as _tm
            for k in range(5):
                try:
                    return op.open(_u.Request(u, data=_up.urlencode(data).encode() if data else None, headers=H), timeout=t).read()
                except Exception as e:  # noqa: BLE001
                    say('[S3] retry %d %s' % (k, str(e)[:60])); _tm.sleep(20)
            raise RuntimeError('data.go.kr 응답 없음')
        go('https://www.data.go.kr/data/15083033/fileData.do')
        dp = 'uddi:86f46f63-829a-46c1-abdd-d8e66846b6da'
        hh = go('https://www.data.go.kr/tcs/dss/selectHistAndCsvData.do', {'publicDataPk': '15083033', 'publicDataDetailPk': dp}).decode('utf-8', 'ignore')
        say('[S3] hist len %d' % len(hh))
        for kw in ('url', 'ajax', 'openFileDetailPopup', 'fn_'):
            for m in list(_re.finditer(kw, hh))[:6]:
                if kw == 'openFileDetailPopup' and 'class=' in hh[m.start() - 30:m.start()]: continue
                say('[S3] js %s … %s' % (kw, _re.sub(r'\s+', ' ', hh[max(0, m.start() - 80):m.start() + 400])))
        pairs = []
        for m in _re.finditer(r'data-public-pk="(uddi:[0-9a-f-]+)"\s+data-public-detail-sn="(\d+)"', hh):
            d = _re.search(r'_(\d{8})', hh[m.end():m.end() + 400])
            if d: pairs.append((d.group(1), m.group(1), m.group(2)))
        for m in _re.finditer(r'uddi:[0-9a-f-]+', hh):
            say('[S3] ctx … %s' % _re.sub(r'\s+', ' ', hh[max(0, m.start() - 220):m.end() + 40])[:300])
            if m.start() > 6000: break
        cand = [(u, n) for d, u, n in pairs if d == '20260630']
        say('[S3] pairs %s' % pairs[:8])
        if not cand: return
        u6, n6 = cand[0]
        ph = go('https://www.data.go.kr/tcs/dss/selectDpkDetailInfo.do', {'publicDataDetailPk': u6, 'publicDataHistSn': n6}).decode('utf-8', 'ignore')
        fd = _re.findall(r"fn_fileDataDown\(([^)]*)\)", ph); say('[S3] popup calls %s' % fd[:3])
        args = [x.strip().strip("'\"") for x in (fd[0].split(',') if fd else [])]
        if len(args) < 4 or not args[2]: return
        j = go('https://www.data.go.kr/tcs/dss/selectFileDataDownload.do', {'publicDataPk': args[0], 'publicDataDetailPk': args[1], 'atchFileId': args[2], 'fileDetailSn': args[3], 'publicDataTyCode': 'PR0051'}).decode('utf-8', 'ignore')
        JJ = json.loads(j); say('[S3] dl status %s atch %s sn %s' % (JJ.get('status'), JJ.get('atchFileId'), JJ.get('fileDetailSn')))
        class _A: pass
        a = _A(); a.group = lambda k=1: JJ.get('atchFileId') or args[2]
        class _S: pass
        sn = _S(); sn.group = lambda k=1: str(JJ.get('fileDetailSn') or args[3])
        z = go('https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=%s&fileDetailSn=%s' % (a.group(1), sn.group(1) if sn else '1'), t=900)
        say('[S3] file %d bytes %r' % (len(z), z[:4]))
        zf = _z.ZipFile(_io.BytesIO(z)); names = zf.namelist(); say('[S3] names %s' % names)
        gw = [n for n in names if '강원' in n] or names
        b = _st.get('cache/stores_snap.json') or _st.get('cache/stores_snap.json.gz') or b''
        say('[S3] snap bytes %d %r' % (len(b), b[:6]))
        try: b = _g.decompress(b)
        except Exception: pass
        P = json.loads(b).get('ids') or {}
        old = {}
        for n in gw:
            raw = zf.read(n)
            try: txt = raw.decode('utf-8-sig')
            except Exception: txt = raw.decode('cp949', 'ignore')
            rd = _csv.reader(_io.StringIO(txt)); hd = next(rd); say('[S3] cols %s' % hd[:14])
            ci, si, gi = hd.index('상가업소번호'), hd.index('시도명'), hd.index('시군구명')
            for row in rd:
                if len(row) > gi and '강원' in row[si]:
                    g = _re.sub(r'(시|군)$', '', row[gi].split()[0]); old.setdefault(g, set()).add(row[ci])
        for g in sorted(P):
            o, c = old.get(g) or set(), set(P[g])
            say('[S3] %s 6월 %d · 9월 %d · 폐업 %d · 신규 %d · 폐업률 %.2f%%' % (g, len(o), len(c), len(o - c), len(c - o), (len(o - c) / len(o) * 100) if o else -1))
        return
    if os.environ.get('PROBE_ONLY') == 'sfile2':   # 공공데이터포털 상가정보 페이지에서 지난 분기 파일 단서 찾기(읽기만)
        import re as _re, urllib.request as _u
        def gt(u):
            return _u.urlopen(_u.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read().decode('utf-8', 'ignore')
        h = gt('https://www.data.go.kr/data/15083033/fileData.do')
        say('[S2] len %d' % len(h))
        for kw in ('uddi:', '주기성', 'fileDownload', 'fn_fileData', 'Hist', 'hist', 'atchFile', 'download'):
            for m in list(_re.finditer(_re.escape(kw), h))[:4]:
                say('[S2] %s … %s' % (kw, h[max(0, m.start() - 120):m.start() + 160].replace('\n', ' ')))
        return
    if os.environ.get('PROBE_ONLY') == 'sfile':   # 상가정보 파일(공공데이터포털, 지난 분기) ↔ 저장된 9월 목록 비교(읽기만)
        import store as _st, gzip as _g, re as _re, zipfile as _z, io as _io, csv as _csv, urllib.request as _u
        b = _st.get('cache/stores_snap.json') or _st.get('cache/stores_snap.json.gz')
        try: b = _g.decompress(b)
        except Exception: pass
        snap = json.loads(b); say('[SF] snap %s regions %d' % (snap.get('stdrYm'), len(snap.get('ids') or {})))
        h = _u.urlopen(_u.Request('https://www.data.go.kr/data/15083033/fileData.do', headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read().decode('utf-8', 'ignore')
        for m in sorted(set(_re.findall(r"fileDownload[^\n]{0,200}", h)))[:8]: say('[SF] link %s' % m[:200])
        ids = _re.findall(r"atchFileId[\"']?\s*[:=]\s*[\"']([A-Z0-9_]+)", h); sn = _re.findall(r"fileDetailSn[\"']?\s*[:=]\s*[\"']?(\d+)", h)
        say('[SF] atch %s sn %s' % (sorted(set(ids))[:5], sorted(set(sn))[:5]))
        say('[SF] title %s' % _re.findall(r'상가\(상권\)정보_(\d{8})', h)[:5])
        if not ids: return
        url = 'https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=%s&fileDetailSn=%s' % (ids[0], (sn or ['1'])[0])
        z = _u.urlopen(_u.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.data.go.kr/data/15083033/fileData.do'}), timeout=600).read()
        say('[SF] download %d bytes head %r' % (len(z), z[:4]))
        zf = _z.ZipFile(_io.BytesIO(z)); names = zf.namelist(); say('[SF] files %s' % names[:20])
        gw = [n for n in names if '강원' in n or 'gangwon' in n.lower()] or names
        cnt = {}
        for n in gw:
            raw = zf.read(n)
            for enc in ('utf-8-sig', 'cp949'):
                try: txt = raw.decode(enc); break
                except Exception: continue
            rd = _csv.reader(_io.StringIO(txt)); hd = next(rd); say('[SF] %s cols %s' % (n, hd[:16]))
            ci = hd.index('상가업소번호'); gi = hd.index('시군구명'); si = hd.index('시도명')
            for row in rd:
                if len(row) <= gi or '강원' not in row[si]: continue
                g = _re.sub(r'(시|군)$', '', row[gi].split()[0]); cnt.setdefault(g, set()).add(row[ci])
        P = snap.get('ids') or {}
        for g in sorted(P):
            old = cnt.get(g) or set(); cur = set(P[g])
            if not old: say('[SF] %s 파일에 없음' % g); continue
            say('[SF] %s 6월 %d · 9월 %d · 폐업(6월에 있고 9월에 없음) %d · 신규 %d' % (g, len(old), len(cur), len(old - cur), len(cur - old)))
        return
    if os.environ.get('PROBE_ONLY') == 'sat':   # 동해항 위성사진 타일(위치 짚기용, 화면엔 안 씀) — Esri World Imagery z16
        import urllib.request as _u, base64 as _b, math as _m
        z = int(os.environ.get('PROBE_Z') or 16)
        def tx(lon): return int((lon + 180) / 360 * 2 ** z)
        def ty(lat): r = _m.radians(lat); return int((1 - _m.log(_m.tan(r) + 1 / _m.cos(r)) / _m.pi) / 2 * 2 ** z)
        for y in range(ty(37.512), ty(37.478) + 1):
            for x in range(tx(129.108), tx(129.150) + 1):
                try:
                    b = _u.urlopen(_u.Request('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/%d/%d/%d' % (z, y, x), headers={'User-Agent': 'donghae-office/1.0'}), timeout=30).read()
                    t = _b.b64encode(b).decode()
                    for i in range(0, len(t), 6000): say('[ST]%d_%d_%d_%03d %s' % (z, x, y, i // 6000, t[i:i + 6000]))
                except Exception as e:  # noqa: BLE001
                    say('[SE] %d %d %s' % (x, y, str(e)[:80]))
        return
    if os.environ.get('PROBE_ONLY') == 'osmport':   # 동해항 3D 미리보기용: OSM 부두·건물·해안선 + 저장된 항만 월별 값(읽기만)
        import urllib.request as _u, urllib.parse as _up, gzip as _g, base64 as _b
        bb = os.environ.get('PROBE_BB') or '37.505,129.100,37.535,129.175'
        q = '[out:json][timeout:90];(way["man_made"~"pier|breakwater|groyne|quay"](%s);way["building"](%s);way["landuse"~"industrial|port|harbour"](%s);way["natural"="coastline"](%s);relation["natural"="water"](%s);way["natural"="water"](%s);way["harbour"](%s);way["seamark:type"~"harbour|berth"](%s);node["seamark:type"~"berth"](%s);way["highway"~"primary|secondary|trunk"](%s);way["railway"="rail"](%s););out geom tags;' % ((bb,) * 11)
        d = None
        import time as _tm
        for host in ('https://overpass-api.de/api/interpreter', 'https://maps.mail.ru/osm/tools/overpass/api/interpreter', 'https://overpass.kumi.systems/api/interpreter', 'https://overpass-api.de/api/interpreter'):
            try:
                d = _u.urlopen(_u.Request(host, data=_up.urlencode({'data': q}).encode(), headers={'User-Agent': 'donghae-office/1.0'}), timeout=150).read()
                json.loads(d); break
            except Exception as e:  # noqa: BLE001
                say('[OP] %s 실패 %s %r' % (host, str(e)[:100], (d or b'')[:120])); d = None; _tm.sleep(10)
        if d:
            J = json.loads(d); el = J.get('elements') or []
            out = []
            for e in el:
                g = e.get('geometry') or []
                if e.get('type') == 'relation':
                    g = [pt for m in (e.get('members') or []) for pt in (m.get('geometry') or [])]
                out.append({'t': e.get('type'), 'tags': {k: v for k, v in (e.get('tags') or {}).items() if k in ('man_made', 'building', 'landuse', 'natural', 'name', 'name:ko', 'harbour', 'seamark:type', 'seamark:name', 'highway', 'railway', 'building:levels', 'height')}, 'g': [[round(p['lat'], 6), round(p['lon'], 6)] for p in g] if g else ([[e['lat'], e['lon']]] if 'lat' in e else [])})
            say('[OP] elements %d' % len(out))
            z = _b.b64encode(_g.compress(json.dumps(out, ensure_ascii=False).encode())).decode()
            for i in range(0, len(z), 4000): say('[OZ]%05d %s' % (i // 4000, z[i:i + 4000]))
        sk = os.environ.get('SUPABASE_SERVICE_KEY', '')
        b = _u.urlopen(_u.Request('https://zkdsystvrakicrkckcrd.supabase.co/storage/v1/object/dash/data/data.json.gz', headers={'apikey': sk, 'Authorization': 'Bearer ' + sk}), timeout=60).read()
        try: b = _g.decompress(b)
        except Exception: pass
        P = ((json.loads(b).get('life') or {}).get('port')) or {}
        me = P.get('me') or '동해.묵호'
        sub = {}
        for k, v in P.items():
            if isinstance(v, dict) and v and all(len(str(x)) == 6 for x in list(v)[:3]):
                sub[k] = {ym: (v[ym] or {}).get(me) for ym in sorted(v)[-14:]}
        say('[OQ] ' + json.dumps({'me': me, 'keys': list(P.keys()), 'sub': sub}, ensure_ascii=False))
        return
    if os.environ.get('PROBE_ONLY') == 'attrchk2':   # 전국 자료의 시·도 이름(강원 표기 확인)
        import sources as _s, common as _cm, urllib.parse as _up
        k = _up.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        for ym in ('202606',):
            rows, page = [], 1
            while page < 9:
                try:
                    t = _cm.http_get(_s.ATTR_URL, {'serviceKey': k, 'YM': ym, 'numOfRows': '100', 'pageNo': str(page), '_type': 'json'}, tries=3, timeout=60)
                except Exception as e:  # noqa: BLE001
                    say('[A2] %s 실패 %s' % (ym, str(e)[:100])); break
                bd = (json.loads(t).get('response') or {}).get('body') or {}
                it = ((bd.get('items') or {}).get('item') or []) if isinstance(bd.get('items'), dict) else []
                it = it if isinstance(it, list) else [it]
                rows += it
                if page * 100 >= int(bd.get('totalCount') or 0) or not it: break
                page += 1
            sd = {}
            for x in rows: sd[str(x.get('sido'))] = sd.get(str(x.get('sido')), 0) + 1
            say('[A2] %s 줄 %d · 시도 %s' % (ym, len(rows), json.dumps(sd, ensure_ascii=False)))
            gw = [x for x in rows if '강원' in json.dumps(x, ensure_ascii=False) or '동해' in str(x.get('gungu'))]
            say('[A2]   강원 %d줄 예 %s' % (len(gw), json.dumps(gw[:2], ensure_ascii=False)[:300]))
        return
    if os.environ.get('PROBE_ONLY') == 'attrchk':   # 유료관광지 입장객: 원본에 몇 월까지 있나(읽기만)
        import sources as _s, common as _cm, urllib.parse as _up
        k = _up.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        for ym in ('202602', '202603', '202604', '202605', '202606', '202607', '202608', '202609', '202610', '202611'):
            for sido in ('강원특별자치도', ''):
                try:
                    q = {'serviceKey': k, 'YM': ym, 'numOfRows': '5', 'pageNo': '1', '_type': 'json'}
                    if sido: q['SIDO'] = sido
                    t = _cm.http_get(_s.ATTR_URL, q, tries=2, timeout=40)
                    bd = (json.loads(t).get('response') or {}).get('body') or {}
                    hd = (json.loads(t).get('response') or {}).get('header') or {}
                    say('[AC] %s %s → total %s · %s' % (ym, sido or '전국', bd.get('totalCount'), hd.get('resultMsg')))
                except Exception as e:  # noqa: BLE001
                    say('[AC] %s %s 실패 %s' % (ym, sido or '전국', str(e)[:120]))
        return
    if os.environ.get('PROBE_ONLY') == 'mstat':   # 자료마다 마지막 성공·메시지(최신 달) 보기(읽기만)
        import store as _st, gzip as _g
        b = _st.get('cache/state.json') or _st.get('cache/state.json.gz') or b''
        try: b = _g.decompress(b)
        except Exception: pass
        S = json.loads(b).get('status') or {}
        for k in sorted(S):
            v = S[k] or {}
            say('[MS] %-14s %-5s ok=%s · %s' % (k, v.get('state') or v.get('ok'), v.get('last_ok') or v.get('at'), str(v.get('msg') or v.get('error') or '')[:150]))
        return
    if os.environ.get('PROBE_ONLY') == 'clz':   # 음식점·상가 폐업률 계산용 실제 값
        import urllib.request as _u, gzip as _g
        sk = os.environ.get('SUPABASE_SERVICE_KEY', '')
        b = _u.urlopen(_u.Request('https://zkdsystvrakicrkckcrd.supabase.co/storage/v1/object/dash/data/data.json.gz', headers={'apikey': sk, 'Authorization': 'Bearer ' + sk}), timeout=60).read()
        try: b = _g.decompress(b)
        except Exception: pass
        D = json.loads(b); L = D.get('life') or {}
        LI = L.get('licenses') or {}
        say('[CZ] lic at %s stale %s' % (LI.get('at'), LI.get('stale')))
        for k, v in (LI.get('kinds') or {}).items():
            say('[CZ] %s active %s total %s open %s close %s' % (k, v.get('active'), v.get('total'), json.dumps(v.get('open'), sort_keys=True), json.dumps(v.get('close'), sort_keys=True)))
        S = L.get('stores') or {}
        say('[CZ] stores stdrYm %s keys %s' % (S.get('stdrYm'), list(S.keys())))
        for c in (S.get('changes') or [])[-3:]:
            say('[CZ] change %s->%s %s' % (c.get('from'), c.get('to'), json.dumps({r: [x.get('open'), x.get('close')] for r, x in (c.get('regions') or {}).items()}, ensure_ascii=False)))
        say('[CZ] totals %s' % json.dumps({r: x.get('total') for r, x in (S.get('regions') or {}).items()}, ensure_ascii=False))
        LP = L.get('lpay') or {}; mm = LP.get('months') or []
        say('[CZ] lpay at %s latest %s n %d last %s sample %s' % (LP.get('at'), LP.get('latest'), len(mm), json.dumps(mm[-1:], ensure_ascii=False), LP.get('sample')))
        ind = [i for i in (D.get('indicators') or []) if i.get('id') == 'biz_close_rate']
        say('[CZ] biz_close_rate %s' % (json.dumps({k: ind[0].get(k) for k in ('basis', 'me')}, ensure_ascii=False)[:300] if ind else '없음'))
        return
    if os.environ.get('PROBE_ONLY') == 'lg5':   # 동해페이 수집기 시험(저장 안 함) + 연령대 코드 설명
        import sources as _sr, common as _cm, re as _r
        R = _sr.lpay({}, pop=None)
        say('[L5] JSON ' + json.dumps(R, ensure_ascii=False))
        for pk in ('15108292', '15108296'):
            h = _cm.http_get('https://www.data.go.kr/data/%s/openapi.do' % pk, {}, tries=2, timeout=40)
            for kw in ('par_ag', '연령', 'mbl_joiner', '가입자', 'card_pblcn', 'mbl_user_cnt'):
                for m in list(_r.finditer(kw, h))[:2]:
                    say('[L5] %s %s … %s' % (pk, kw, _r.sub(r'\s+', ' ', _r.sub(r'<[^>]+>', ' ', h[max(0, m.start() - 100):m.start() + 250]))))
        return
    if os.environ.get('PROBE_ONLY') == 'lg4':   # 동해페이: 최신 달 찾기
        import common as _cm, urllib.parse as _up
        K = _up.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        for base in ('https://apis.data.go.kr/B190001/localGiftsPaymentV3/paymentsV3', 'https://apis.data.go.kr/B190001/localGiftsOperateV2/operationsV2'):
            for extra in ({'cond[usage_rgn_cd::EQ]': '51170', 'cond[crtr_ym::GTE]': '202608'}, {'cond[usage_rgn_cd::EQ]': '51170', 'cond[crtr_ym::GTE]': '202610'}):
                q = {'serviceKey': K, 'page': 1, 'perPage': 1000, 'returnType': 'JSON'}; q.update(extra)
                try:
                    j = json.loads(_cm.kr_get(base, q)); d = j.get('data') or []
                    yms = sorted(set(x.get('crtr_ym') for x in d))
                    say('[L4] %s %s → 일치 %s · 달 %s' % (base[-12:], extra, j.get('matchCount'), yms))
                    if 'cond[usage_rgn_cd::EQ]' in extra and yms:
                        last = yms[-1]; z = [x for x in d if x.get('crtr_ym') == last]
                        say('[L4]   %s 합계 결제 %s원 %s건 · 줄 %d' % (last, sum(x.get('stlm_amt') or 0 for x in z), sum(x.get('stlm_nocs') or 0 for x in z), len(z)))
                        for ym in yms: say('[L4]   %s %s' % (ym, sum(x.get('stlm_amt') or x.get('mbl_chg_amt') or 0 for x in d if x.get('crtr_ym') == ym)))
                    else:
                        rg = {}
                        for x in d: rg.setdefault(x.get('crtr_ym'), set()).add(x.get('usage_rgn_cd'))
                        say('[L4]   전국 달별 지역 수 %s' % {k: len(v) for k, v in sorted(rg.items())})
                except Exception as e:  # noqa: BLE001
                    say('[L4] %s %s 실패 %s' % (base[-12:], extra, str(e)[:200].replace(K, 'KEY')))
        return
    if os.environ.get('PROBE_ONLY') == 'lg3':   # 동해페이: 서울 중계로 불러 보기
        import common as _cm, urllib.parse as _up, re as _r
        K = _up.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
        for base in ('https://apis.data.go.kr/B190001/localGiftsPaymentV3/paymentsV3', 'https://apis.data.go.kr/B190001/localGiftsOperateV2/operationsV2'):
            for extra in ({}, {'cond[usage_rgn_cd::EQ]': '51170'}, {'cond[usage_rgn_cd::EQ]': '42170'}):
                q = {'serviceKey': K, 'page': 1, 'perPage': 3, 'returnType': 'JSON'}; q.update(extra)
                try:
                    r = _cm.kr_get(base, q)
                    t = _r.sub(r'\s+', ' ', _r.sub(r'<[^>]+>', ' ', _r.sub(r'(?s)<style.*?</style>', '', r))) if r.lstrip().startswith('<') else r
                    say('[L3] %s %s → %s' % (base[-12:], extra, t[:700].replace(K, 'KEY')))
                except Exception as e:  # noqa: BLE001
                    say('[L3] %s %s 실패 %s' % (base[-12:], extra, str(e)[:200].replace(K, 'KEY')))
        return
    if os.environ.get('PROBE_ONLY') == 'lg2':   # 지역사랑상품권: 요청 변수 + 동해 자료 받아 보기
        import common as _cm, re as _re
        import urllib.parse as _up
        K = _up.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())   # 다른 수집기와 같이 풀어서 넘김(두 번 인코딩 방지)
        for pk, base, op in (('15108292', 'https://apis.data.go.kr/B190001/localGiftsPaymentV3', '/paymentsV3'), ('15108296', 'https://apis.data.go.kr/B190001/localGiftsOperateV2', '/operationsV2')):
            h = _cm.http_get('https://www.data.go.kr/data/%s/openapi.do' % pk, {}, tries=1, timeout=30)
            i = h.find('swaggerJson = `'); j = h.find('`', i + 16)
            try:
                sw = json.loads(h[i + 15:j].replace('\\\\', '\\'))
                say('[LG] %s host %s base %s paths %s' % (pk, sw.get('host'), sw.get('basePath'), list((sw.get('paths') or {}).keys())))
                prm = sw['paths'][op]['get'].get('parameters', [])
                say('[LG] %s params %s' % (op, json.dumps([(q.get('name'), q.get('required'), (q.get('description') or '')[:40]) for q in prm], ensure_ascii=False)))
            except Exception as e:  # noqa: BLE001
                say('[LG] %s 명세 읽기 실패 %s · %s' % (op, e, h[i:i + 200]))
            for rg in ('51170', '42170'):
                for extra in ({'cond[usage_rgn_cd::EQ]': rg}, {'usage_rgn_cd': rg}):
                    q = {'serviceKey': K, 'page': 1, 'perPage': 5, 'returnType': 'JSON', 'type': 'json', 'pageNo': 1, 'numOfRows': 5}
                    q.update(extra)
                    try:
                        r = _cm.http_get(base + op, q, tries=1, timeout=30)
                        import re as _r2; say('[LG] %s %s %s → %d자 %s' % (op, rg, list(extra)[0], len(r), _r2.sub(r'\s+', ' ', _r2.sub(r'<[^>]+>', ' ', _r2.sub(r'(?s)<style.*?</style>', '', r)))[:500].replace(K, 'KEY') if r.lstrip().startswith('<!') else r[:600].replace(K, 'KEY')))
                    except Exception as e:  # noqa: BLE001
                        say('[LG] %s %s %s 실패 %s' % (op, rg, list(extra)[0], str(e)[:200].replace(K, 'KEY') if K else str(e)[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'lg1':   # 조폐공사 지역사랑상품권 API 주소 찾기
        import common as _cm, re as _re
        for pk in ('15108292', '15108296'):
            try:
                h = _cm.http_get('https://www.data.go.kr/data/%s/openapi.do' % pk, {}, tries=1, timeout=30)
                say('[LG] %s len %d' % (pk, len(h)))
                for m in sorted(set(_re.findall(r'https?://apis\.data\.go\.kr/[A-Za-z0-9_/]+', h)))[:20]:
                    say('[LG] url ' + m)
                i = h.find('swaggerJson')
                if i > 0: say('[LG] swg ' + h[i:i + 2500].replace('\n', ' '))
                for m in _re.findall(r'"(?:paths|operationId|summary)"[^,]{0,160}', h)[:40]:
                    say('[LG] op ' + m)
            except Exception as e:  # noqa: BLE001
                say('[LG] %s 실패 %s' % (pk, str(e)[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'clr':   # 폐업률 계산 재료(국세청 연간 가동·폐업)
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        E = (D.get('life') or {}).get('economy') or {}
        say('[CL] years %s year %s' % (E.get('years'), E.get('year')))
        for y in E.get('years') or []:
            A = (E.get('active') or {}).get(y) or {}; X = (E.get('closed') or {}).get(y) or {}
            rs = []
            for n in A:
                a = (A.get(n) or {}).get('total'); x = (X.get(n) or {}).get('total')
                if a and x: rs.append((round(x / (a + x) * 100, 2), n, a, x))
            rs.sort(reverse=True)
            say('[CL] %s %s' % (y, json.dumps(rs, ensure_ascii=False)))
        say('[CL] kinds %s' % json.dumps(((E.get('closed') or {}).get(E.get('year')) or {}).get('동해'), ensure_ascii=False))
        return
    if os.environ.get('PROBE_ONLY') == 'vd':   # 데이터랩 일별 방문자 마지막 날
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        VD = (D.get('life') or {}).get('visit_days') or {}
        ks = sorted(k for k in VD.keys() if k[:2] == '20') if isinstance(VD, dict) else []
        say('[VD] gen %s keys %s last %s' % (D.get('generated_at'), list(VD.keys())[:6] if isinstance(VD, dict) else type(VD).__name__, ks[-3:]))
        for k, v in (VD.items() if isinstance(VD, dict) else []):
            if not k.startswith('20'):
                say('[VD] %s %s' % (k, json.dumps(v, ensure_ascii=False)[:300]))
        st = (D.get('status') or {})
        for k in ('visit_days', 'tour_daily', 'datalab', 'visitors'):
            if k in st: say('[VD] status %s %s' % (k, json.dumps(st[k], ensure_ascii=False)[:300]))
        return
    if os.environ.get('PROBE_ONLY') == 'ver':   # 공개 화면 판 번호
        import common as _cm, re as _re, time as _t
        v = _cm.http_get('https://gkdlrkdgml-lang.github.io/donghae-office/version.json', {'t': str(_t.time())}, tries=1)
        h = _cm.http_get('https://gkdlrkdgml-lang.github.io/donghae-office/index.html', {'t': str(_t.time())}, tries=1)
        say('[VR] version.json %s · index APP_V %s' % (v.strip(), _re.findall(r"var APP_V = '([^']*)'", h)))
        return
    if os.environ.get('PROBE_ONLY') == 'wk':   # 복지 종사자 카드 자료
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        say('[WK] gen %s me %s wm %s' % (D.get('generated_at'), D.get('me'), json.dumps(D.get('welfare_manual'), ensure_ascii=False)))
        BJ = (D.get('life') or {}).get('bokjiro') or {}
        say('[WK] bokjiro ym %s regions %s' % (BJ.get('ym'), list((BJ.get('regions') or {}).keys())[:20]))
        import common as _cm
        h = _cm.http_get('https://gkdlrkdgml-lang.github.io/donghae-office/index.html', {'v': str(__import__('time').time())}, tries=1)
        say('[WK] pages index len %d has_wk %s has_dhs %s' % (len(h), '복지시설 종사자' in h, 'screenDhsisul' in h))
        SO = (D.get('life') or {}).get('social') or {}
        say('[WK] social keys %s fac_dh %s' % (list(SO.keys())[:12], json.dumps((SO.get('facilities') or {}).get('동해'), ensure_ascii=False)[:200]))
        return
    if os.environ.get('PROBE_ONLY') == 'kkpend':   # 2026-12-16 아침 카톡(카카오 시간 초과로 못 보냄) 다시 보내기
        sys.path.insert(0, os.path.dirname(__file__)); import health
        msgs = ['📬 12/16 대시보드 갱신\n· dcnews → 기사 283건\n· 전력 수요 → 2026년 11월\n· 전력 사용 → 2026년 9월\n· 관광 방문자 → 2026년 11월 16일',
                '(이어서)\n· 매일 갱신: 대기, 올해 대기, 혼잡, 인허가, 철도(동해 35편), 날씨, 올해 기상']
        say('[KK] %s' % health.kakao_send_all(['(늦게 보냄) ' + m for m in msgs]))
        return
    if os.environ.get('PROBE_ONLY') == 'dgk':   # 공공데이터포털(apis.data.go.kr) 응답 확인
        import common as _cm, time as _t
        u = 'https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst'
        for how, f in (('direct', lambda: _cm.http_get(u, {'serviceKey': os.environ.get('DATA_GO_KR_KEY', ''), 'numOfRows': 1, 'pageNo': 1, 'dataType': 'JSON', 'base_date': _t.strftime('%Y%m%d'), 'base_time': '0500', 'nx': 97, 'ny': 127}, tries=1, timeout=20)), ('kr', lambda: _cm.kr_get(u, {'serviceKey': os.environ.get('DATA_GO_KR_KEY', ''), 'numOfRows': 1, 'pageNo': 1, 'dataType': 'JSON', 'base_date': _t.strftime('%Y%m%d'), 'base_time': '0500', 'nx': 97, 'ny': 127}))):
            t0 = _t.time()
            try:
                r = f(); say('[DG] %s ok %.1fs %s' % (how, _t.time() - t0, r[:120]))
            except Exception as e:  # noqa: BLE001
                say('[DG] %s 실패 %.1fs %s' % (how, _t.time() - t0, str(e)[:400].replace(os.environ.get('DATA_GO_KR_KEY', '') or '@@', 'KEY')))
        return
    if os.environ.get('PROBE_ONLY') == 'incx':   # 오늘의 특이사항 사건·사고 원본 기사
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        L = D.get('life') or {}
        say('[IN] keys %s' % [k for k in L.keys() if 'news' in k])
        for key in ('dhnews',):
            v = L.get(key); say('[IN] %s type %s len %s' % (key, type(v).__name__, len(v) if v else 0))
        for x in (L.get('dhnews') or [])[:200]:
            t = json.dumps(x, ensure_ascii=False)
            if '대진' in t or '화재' in t:
                say('[IN] ' + t[:900])
        for x in (((D.get('dc') or {}).get('news')) or [])[:200]:
            t = json.dumps(x, ensure_ascii=False)
            if '대진' in t:
                say('[IN] dc ' + t[:900])
        return
    if os.environ.get('PROBE_ONLY') == 'vit':   # 인구 월간 변동: 공식 출생·사망 달, 관리자 입력 기간
        import store, gzip
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        A = D.get('admin') or {}; V = A.get('vital') or {}; me = D.get('me')
        say('[VT] V.ym %s birth cur %s prev %s death cur %s prev %s' % (V.get('ym'), (V.get('birth') or {}).get('cur', {}).get(me), (V.get('birth') or {}).get('prev', {}).get(me), (V.get('death') or {}).get('cur', {}).get(me), (V.get('death') or {}).get('prev', {}).get(me)))
        MG = A.get('migration') or {}
        say('[VT] MG ym %s in %s out %s prev_in %s prev_out %s' % (MG.get('ym'), MG.get('in'), MG.get('out'), MG.get('prev_in'), MG.get('prev_out')))
        LV = (D.get('admin_live') or {}).get('vital')
        say('[VT] LV vital %s' % json.dumps(LV and {'date': LV.get('date'), 'v': LV.get('v')}, ensure_ascii=False))
        say('[VT] A.ym %s live %s' % (A.get('ym'), A.get('live')))
        return
    if os.environ.get('PROBE_ONLY') == 'kepco10':   # 한전 전력: 10·11월이 원본에 있는지, 왜 못 받는지
        import power, store, gzip, time as _t
        from common import http_get, kr_get
        key = os.environ.get('KEPCO_KEY', '').strip(); say('[KP] key len %d' % len(key))
        for ym in ('202609', '202610', '202611'):
            q = {'year': ym[:4], 'month': ym[4:], 'apiKey': key, 'returnType': 'json', 'metroCd': power.METRO}
            for how, fn in (('직접', lambda: http_get(power.BASE + 'powerUsage/contractType.do', q, tries=1, timeout=40)), ('국내중계', lambda: kr_get(power.BASE + 'powerUsage/contractType.do', q, timeout=60))):
                t0 = _t.time()
                try:
                    t = fn(); j = json.loads(t); rows = j.get('data') or []
                    say('[KP] %s %s %.0f초 행 %d 시군 %d | %s' % (ym, how, _t.time() - t0, len(rows), len(set(r.get('city') for r in rows)), str({k: v for k, v in j.items() if k != 'data'})[:150]))
                except Exception as e:  # noqa: BLE001
                    say('[KP] %s %s %.0f초 실패 %s' % (ym, how, _t.time() - t0, str(e).replace(key, '***')[:200]))
                _t.sleep(2)
        D = json.loads(gzip.decompress(store.get('data/data.json.gz')).decode('utf-8'))
        say('[KP] 화면 자료 errors %s' % ((D.get('life') or {}).get('power') or {}).get('errors'))
        return
    if os.environ.get('PROBE_ONLY') == 'dsis3':   # 시설관리공단 자료: 공단 파일 지금 기간 vs 저장된 값
        import store, common
        try:
            import gzip as _gz; b = store.get('cache/state.json.gz'); st = json.loads(_gz.decompress(b)) if b else None
        except Exception as e:  # noqa: BLE001
            st = None; say('[DS] state 못 받음 %s' % e)
        L = ((st or {}).get('life') or {}).get('dhsisul') or {}
        say('[DS] 저장된 값: at=%s period=%s basis=%s' % (L.get('at'), L.get('period'), L.get('basis')))
        say('[DS] 상태: %s' % json.dumps(((st or {}).get('status') or {}).get('dhsisul'), ensure_ascii=False)[:300])
        j = json.loads(common.http_get('https://www.dhsisul.org/operation/data/operation.json', {}, tries=2, timeout=30))
        say('[DS] 공단 파일 지금: period=%s basis=%s 키=%s' % (j.get('period'), j.get('basis'), list(j)[:12]))
        return
    if os.environ.get('PROBE_ONLY') == 'licnow':   # 화면 자료의 인허가 이번 달 개업·폐업
        import gzip as _g, urllib.request as _u
        sk = os.environ.get('SUPABASE_SERVICE_KEY', '')
        b = _u.urlopen(_u.Request('https://zkdsystvrakicrkckcrd.supabase.co/storage/v1/object/dash/data/data.json.gz', headers={'apikey': sk, 'Authorization': 'Bearer ' + sk}), timeout=60).read()
        try: b = _g.decompress(b)
        except Exception: pass
        LC = (json.loads(b).get('life') or {}).get('licenses') or {}
        say('[LC] at=%s 업종=%s' % (LC.get('at'), list((LC.get('kinds') or {}).keys())))
        for n, k in (LC.get('kinds') or {}).items():
            say('[LC] %s 영업 %s · 개업 %s · 폐업 %s' % (n, k.get('active'), {m: v for m, v in (k.get('open') or {}).items() if m >= '202610'}, {m: v for m, v in (k.get('close') or {}).items() if m >= '202610'}))
        return
    if os.environ.get('PROBE_ONLY') == 'npsfile':   # 국민연금 가입 사업장 내역 월별 파일(15083277) — 동해시만 세기
        import re as _r, urllib.request as _u, urllib.parse as _up, http.cookiejar as _cj, io as _io, csv as _csv, zipfile as _z
        op = _u.build_opener(_u.HTTPCookieProcessor(_cj.CookieJar()))
        H = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.data.go.kr/data/15083277/fileData.do', 'X-Requested-With': 'XMLHttpRequest'}
        def go(u, data=None, t=120):
            return op.open(_u.Request(u, data=_up.urlencode(data).encode() if data else None, headers=H), timeout=t).read()
        h = go('https://www.data.go.kr/data/15083277/fileData.do').decode('utf-8', 'ignore')
        say('[NP] 제목 ' + ' | '.join(_r.findall(r'<title>(.*?)</title>', h, _r.S))[:150])
        for m in _r.findall(r'(수정일[^<]{0,40}|업데이트 주기[^<]{0,40}|차기 등록 예정일[^<]{0,40}|데이터 기준일자?[^<]{0,40})', h)[:8]:
            say('[NP] ' + m)
        fd = _r.search(r"fn_fileDataDown\(([^)]*)\)", h)
        a = [x.strip().strip("'\"") for x in fd.group(1).split(',')] if fd else []
        say('[NP] fd %s' % a)
        if len(a) >= 4:
            J = json.loads(go('https://www.data.go.kr/tcs/dss/selectFileDataDownload.do', {'publicDataPk': a[0], 'publicDataDetailPk': a[1], 'atchFileId': a[2], 'fileDetailSn': a[3], 'publicDataTyCode': 'PR0051'}))
            say('[NP] J %s' % {k: J.get(k) for k in list(J)[:12]})
            b = go('https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=%s&fileDetailSn=%s' % (J.get('atchFileId') or a[2], J.get('fileDetailSn') or a[3]), t=900)
            say('[NP] 받음 %d bytes, 앞 %r' % (len(b), b[:4]))
            if b[:2] == b'PK':
                zf = _z.ZipFile(_io.BytesIO(b)); n = zf.namelist()[0]; say('[NP] zip ' + str(zf.namelist())); b = zf.read(n)
            try: txt = b.decode('utf-8-sig')
            except UnicodeDecodeError: txt = b.decode('cp949', 'ignore')
            rd = _csv.reader(_io.StringIO(txt)); hd = next(rd); say('[NP] 열 ' + ' | '.join(hd))
            n = 0; dh = []; yms = {}
            for row in rd:
                n += 1
                line = ','.join(row)
                if n <= 2: say('[NP] 예 ' + line[:400])
                ym = row[0] if row else ''; yms[ym] = yms.get(ym, 0) + 1
                if len(row) > 10 and row[9] == '51' and row[10] == '170' and row[3] == '1': dh.append(row)
            say('[NP] 전체 %d줄 · 자료년월 %s · 동해시 %d곳' % (n, sorted(yms.items())[-3:], len(dh)))
            idx = {k: i for i, k in enumerate(hd)}
            def col(nm):
                for k in idx:
                    if nm in k: return idx[k]
            ci, cn, cl, ca = col('가입자수'), col('신규'), col('상실'), col('사업장명')
            tot = sum(int(r[ci] or 0) for r in dh if ci is not None and len(r) > ci and r[ci].strip().isdigit())
            nw = sum(int(r[cn] or 0) for r in dh if cn is not None and len(r) > cn and r[cn].strip().isdigit())
            ls = sum(int(r[cl] or 0) for r in dh if cl is not None and len(r) > cl and r[cl].strip().isdigit())
            say('[NP] 동해시 가입자 %d · 신규 %d · 상실 %d' % (tot, nw, ls))
            for r in dh[:3]: say('[NP] 동해 예 ' + ','.join(r)[:300])
        return
    if os.environ.get('PROBE_ONLY') == 'mvmn2':   # 새 수집기 그대로 돌려 보기(화면 반영 안 함)
        import sources
        S, C = settings(), codes()
        r = sources.migration(S, C)
        say('[M2] ym=%s src=%s 전입=%s 전출=%s 시내=%s prev(%s) 전입=%s 전출=%s' % (r.get('ym'), r.get('src'), r.get('in'), r.get('out'), r.get('inner'), r.get('prev_ym'), r.get('prev_in'), r.get('prev_out')))
        say('[M2] 어디서 ' + json.dumps(r.get('from_sgg', [])[:8], ensure_ascii=False))
        say('[M2] 어디로 ' + json.dumps(r.get('to_sgg', [])[:8], ensure_ascii=False))
        say('[M2] 시도 전입 ' + json.dumps(r.get('from_sido', []), ensure_ascii=False))
        say('[M2] 시도 전출 ' + json.dumps(r.get('to_sido', []), ensure_ascii=False))
        return
    if os.environ.get('PROBE_ONLY') == 'mvmn':   # 행안부 지역별 인구이동 현황(15108093) 호출 주소·인자 찾기 + 시험
        import urllib.request as ur, re as _re
        b = ''   # 안내 페이지는 건너뜀(주소 찾음: ppltnDataStus/selectPpltnDataStus)
        for m in sorted(set(_re.findall(r'apis\.data\.go\.kr/1741000/[A-Za-z0-9/_]+', b))):
            say('[MV] 주소 ' + m)
        t = _re.sub(r'<[^>]+>', ' ', b); t = _re.sub(r'\s+', ' ', t)
        i = t.find('요청변수')
        say('[MV] 요청 ' + t[i:i + 2500] if i >= 0 else '[MV] 요청변수 글 없음')
        import urllib.parse as up
        key = up.unquote(os.environ.get('DATA_GO_KR_KEY', ''))
        for m in sorted(set(_re.findall(r'(?:oprtinSeqNo|oprtinUrl|selectApiDetailFunction|fn_[A-Za-z]+\([^)]*\))[^\n]{0,160}', b)))[:20]:
            say('[MV] js ' + m)
        base = {'srchFrYm': '202611', 'srchToYm': '202611', 'regSeCd': '1'}
        for mi, mo, lv in (('5117000000', '0000000000', '2'), ('0000000000', '5117000000', '2'), ('5117000000', '1000000000', '2'),
                           ('5117000000', '', '2'), ('5117000000', '5100000000', '2'), ('5117000000', '5117000000', '3'), ('5117000000', '0000000000', '1')):
            prm = dict(base, lv=lv, mvinAdmmCd=mi, mvtAdmmCd=mo)
            q = dict(prm, serviceKey=key, type='JSON', numOfRows='300', pageNo='1')
            u = 'https://apis.data.go.kr/1741000/ppltnDataStus/selectPpltnDataStus?' + up.urlencode(q)
            r = ''
            for _ in range(3):
                try:
                    r = ur.urlopen(ur.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read().decode('utf-8', 'replace'); break
                except Exception as e:  # noqa: BLE001
                    r = 'ERR ' + str(e)[:120]
            m = _re.search(r'"resultMsg":\s*"([^"]*)"', r); c = _re.search(r'"totalCount":\s*"?(\d+)', r)
            say('[MV] in=%s out=%s lv=%s → %s %s' % (mi, mo, lv, m and m.group(1), c and c.group(1)))
            try:
                it = json.loads(r)['Response']['items']['item']; it = it if isinstance(it, list) else [it]
                say('[MV]   열 ' + ','.join(k for k in it[0] if 'AgeNmpr' not in k))
                rows = sorted(it, key=lambda x: -int(x.get('totNmprCnt') or 0))
                for x in rows[:8]:
                    say('[MV]   ' + ' | '.join('%s=%s' % (k, v) for k, v in x.items() if 'AgeNmpr' not in k))
                say('[MV]   합계 tot=%s' % sum(int(x.get('totNmprCnt') or 0) for x in it))
            except Exception as e:  # noqa: BLE001
                say('[MV]   ' + r[:300].replace('\n', ' '))
        for m in sorted(set(_re.findall(r'(?:oprtinSeqNo|publicDataDetailPk|publicDataPk)["\']?\s*[:=]\s*["\']?([A-Za-z0-9\-]+)', b)))[:10]:
            say('[MV] pk ' + m)
        return
    if os.environ.get('PROBE_ONLY') == 'authusers':   # 로그인 계정: 이메일·바뀐 시각·마지막 로그인(비밀번호는 안 봄)
        import admin_sync, urllib.request as ur
        key = os.environ.get('SUPABASE_SERVICE_KEY', '').strip()
        h = {'apikey': key, 'Authorization': 'Bearer ' + key, 'User-Agent': 'donghae-office-collector/1.0'}
        with ur.urlopen(ur.Request(admin_sync._url() + '/auth/v1/admin/users?per_page=100', headers=h), timeout=30) as r:
            for u in json.loads(r.read().decode('utf-8')).get('users', []):
                say('[AU] %s | 바뀜 %s | 마지막 로그인 %s | 잠김 %s' % (u.get('email'), u.get('updated_at'), u.get('last_sign_in_at'), u.get('banned_until')))
        return
    if os.environ.get('PROBE_ONLY') == 'kepco':
        import power
        for ym in ('202610', '202611'):
            try:
                d = power._get('powerUsage/contractType.do', {'year': ym[:4], 'month': ym[4:]})
                say('[KP] %s %d건' % (ym, len(d)))
            except Exception as e:  # noqa: BLE001
                say('[KP] %s 실패 %s' % (ym, str(e)[:150]))
        return
    S, C = settings(), codes()
    ym = ym_shift('%04d%02d' % (now().year, now().month), -2)
    me = [r for r in C['regions'] if r['name'] == C['me']][0]
    say('점검 시각 %s · 기준월 %s' % (now().strftime('%Y-%m-%d %H:%M'), ym))
    probe('population', S['sources']['population'], {'stdgCd': C['sido']['stdg'], 'srchFrYm': ym, 'srchToYm': ym})
    probe('dong_population', S['sources']['dong_population'], {'stdgCd': me['stdg'], 'srchFrYm': ym, 'srchToYm': ym})
    say('=' * 70)
    say('[age_kosis 메타]')
    try:
        import sources
        src = S['sources']['age']['kosis']
        meta = sources.kosis_meta(src)
        objs = {}
        for m in meta:
            objs.setdefault((m.get('OBJ_ID'), m.get('OBJ_NM')), []).append(m)
        for (oid, onm), ms in objs.items():
            say('  분류 %s %s · %d개 · 예: %s' % (oid, onm, len(ms), ', '.join('%s=%s' % (x.get('ITM_ID'), x.get('ITM_NM')) for x in ms[:6])))
        say('  첫 메타 줄: ' + json.dumps(meta[0], ensure_ascii=False)[:400] if meta else '  메타 없음')
        oid, rcodes = sources.kosis_region_codes(meta, C, tuple(src.get('region_code_prefix', [])))
        say('  강원 시·군 코드(%s): %s' % (oid, rcodes))
        ages, basis = sources.age_kosis(S, C)
        say('  연령 자료: %d개 시·군, 기준 %s, 동해 칸: %s' % (len(ages), basis, sorted(ages.get('동해', []))[:30]))
        dh = rcodes.get('동해', '')
        kids = [m for m in meta if m.get('OBJ_ID') == oid and str(m.get('ITM_ID', '')).startswith(dh) and str(m.get('ITM_ID')) != dh]
        say('  동해 하위 코드 %d개: %s' % (len(kids), ', '.join('%s=%s(up %s)' % (x.get('ITM_ID'), x.get('ITM_NM'), x.get('UP_ITM_ID')) for x in kids)))
        say('  연령 분류 이름: %s' % ', '.join('%s=%s' % (m.get('ITM_ID'), m.get('ITM_NM')) for m in meta if m.get('OBJ_ID') not in (oid, 'ITEM')))
    except Exception as e:  # noqa: BLE001
        say('  → 실패: %s' % e)
    import re as _re2
    for nm, url in (('death', 'https://apis.data.go.kr/1741000/admmSexdAgeErsr/selectAdmmSexdAgeErsr'),
                    ('hsmb', 'https://apis.data.go.kr/1741000/admmHsmbHh/selectAdmmHsmbHh'),
                    ('birth', 'https://apis.data.go.kr/1741000/admmSexdBrthReg/selectAdmmSexdBrthReg')):
        for lv in ():
            try:
                from urllib.parse import unquote as _uq; key = _uq(os.environ.get('DATA_GO_KR_KEY', '').strip())
                t = http_get(url, {'serviceKey': key, 'type': 'JSON', 'numOfRows': '30', 'pageNo': '1', 'lv': lv, 'regSeCd': '1', 'admmCd': me['stdg'], 'srchFrYm': ym, 'srchToYm': ym})
                items = find_items(parse_body(t))
                say('[%s lv%s] %d건' % (nm, lv, len(items)))
                for it in items[:12]:
                    say('   ' + json.dumps({k: v for k, v in it.items() if not _re2.match(r'^(male|feml)\d+Age', k)}, ensure_ascii=False)[:600])
            except Exception as e:  # noqa: BLE001
                say('[%s lv%s] 실패 %s' % (nm, lv, str(e)[:400]))
    from datetime import timedelta as _td
    _t = now() - _td(hours=3)
    _bd = _t.strftime('%Y%m%d')
    for nm, url, pr in () and (('cnctr', 'https://apis.data.go.kr/B551011/TatsCnctrRateService/tatsCnctrRatedList', {'areaCd': '51', 'signguCd': '51170', 'MobileOS': 'ETC', 'MobileApp': 'donghae', '_type': 'json', 'numOfRows': '5', 'pageNo': '1'}),
                        ('festival', 'https://apis.data.go.kr/B551011/KorService2/searchFestival2', {'eventStartDate': '20240101', 'areaCode': '32', 'sigunguCode': '3', 'MobileOS': 'ETC', 'MobileApp': 'donghae', '_type': 'json', 'numOfRows': '5', 'pageNo': '1', 'arrange': 'A'}),
                        ('festival_ld', 'https://apis.data.go.kr/B551011/KorService2/searchFestival2', {'eventStartDate': '20240101', 'lDongRegnCd': '51', 'lDongSignguCd': '170', 'MobileOS': 'ETC', 'MobileApp': 'donghae', '_type': 'json', 'numOfRows': '5', 'pageNo': '1', 'arrange': 'A'}),
                        ('spots', 'https://apis.data.go.kr/B551011/KorService2/areaBasedList2', {'areaCode': '32', 'sigunguCode': '3', 'contentTypeId': '12', 'MobileOS': 'ETC', 'MobileApp': 'donghae', '_type': 'json', 'numOfRows': '3', 'pageNo': '1', 'arrange': 'Q'}),
                        ('weather', 'https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst', {'dataType': 'JSON', 'base_date': _bd, 'base_time': '0500', 'nx': '97', 'ny': '127', 'numOfRows': '20', 'pageNo': '1'}),
                        ('visit_old', 'https://apis.data.go.kr/B551011/DataLabService/locgoRegnVisitrDDList', {'MobileOS': 'ETC', 'MobileApp': 'donghae', '_type': 'json', 'startYmd': '20230801', 'endYmd': '20230801', 'numOfRows': '3', 'pageNo': '1'})):
        try:
            from urllib.parse import unquote as _uq2
            q = dict(pr); q['serviceKey'] = _uq2(os.environ.get('DATA_GO_KR_KEY', '').strip())
            t = http_get(url, q, tries=1)
            say('[신규 %s] 됨: %s' % (nm, t[:1500].replace('\n', ' ')))
        except Exception as e:  # noqa: BLE001
            say('[신규 %s] 안 됨: %s' % (nm, str(e)[-300:]))
    from urllib.parse import unquote as _uq7
    kk = _uq7(os.environ.get('DATA_GO_KR_KEY', '').strip())
    tries = []
    for base, extra in (('BusStop/getBusStop', {}), ('NumberofRoutesServingEachStop/getNumberofRoutesServingEachStop', {}), ('NumberofRoutesServingEachStop/getNumberofRoutesServingEachStop', {'opr_ymd': '20251101'}),
                        ('StopbyRouteTripVolume/getDailyStopbyRouteTripVolume', {'opr_ymd': '20251101'})):
        for c, g in (('51', '51170'), ('42', '42170'), ('32', '32040')):
            q = dict(extra, ctpv_cd=c, sgg_cd=g, dataType='JSON')
            tries.append(('%s %s/%s' % (base.split('/')[0], c, g), 'https://apis.data.go.kr/1613000/' + base, q))
    tries = []
    for base in ['http://openapi.tour.go.kr/openapi/service/TourismResourceStatsService/getPchrgTrrsrtVisitorList',
                 'https://openapi.tour.go.kr/openapi/service/TourismResourceStatsService/getPchrgTrrsrtVisitorList'] + \
                ['https://apis.data.go.kr/%s/TourismResourceStatsService/getPchrgTrrsrtVisitorList' % o for o in ('B551011', 'B551014', 'B553077', '1371000', 'B490007', 'B552015', 'B553662', 'B551010')]:
        for sd in ('강원특별자치도', '강원도'):
            tries.append(('stat %s %s' % (base.split('//')[1][:40], sd), base, {'YM': '202506', 'SIDO': sd, 'GUNGU': '동해시', '_type': 'json'}))
    for nm, url, extra in tries:
        try:
            q = {'serviceKey': kk, 'numOfRows': '5', 'pageNo': '1'}
            q.update(extra)
            t = http_get(url, q, tries=1)
            say('[찾기 %s] 됨 %s' % (nm, t[:2500].replace('\n', ' ')))
        except Exception as e:  # noqa: BLE001
            m = str(e)
            code = 'NO_SERVICE' if 'NO_OPENAPI' in m or '404' in m else 'NOT_REG' if 'NOT_REGISTERED' in m else m[-200:].replace('\n', ' ')
            say('[찾기 %s] %s' % (nm, code))
    _kk = os.environ.get('KOSIS_KEY', '')
    from urllib.parse import unquote as _uq9
    _dk = _uq9(os.environ.get('DATA_GO_KR_KEY', '').strip())
    for svc in ('general_restaurants', 'rest_cafes', 'lodgings', 'bakeries', 'rural_homestays'):
        for q in ({'cond[ROAD_NM_ADDR::LIKE]': '동해시'}, {'cond[LOTNO_ADDR::LIKE]': '강원특별자치도 동해시'}):
            try:
                t = http_get('https://apis.data.go.kr/1741000/%s/info' % svc, dict(q, serviceKey=_dk, pageNo='1', numOfRows='2', returnType='json'), tries=1)
                say('[인허가 %s %s] %s' % (svc, list(q)[0], t[:1500].replace('\n', ' ')))
            except Exception as e:  # noqa: BLE001
                say('[인허가 %s] 실패 %s' % (svc, str(e)[-300:]))
    try:
        import urllib.request as _ur2
        bd = json.dumps({'dc_search': {'STT_OFR_TBL_NM': 'TTQSNAI01T082143', 'STT_PBL_YR': '2026', 'STT_PBL_MM': '08', 'SCH_TFB_BC_CL': 'BC', 'SCH_CLUS_CL': 'sex', 'SCH_TFB_BC_CD': '00', 'SCH_TFB_BC_NM': '업태전체', 'SCH_SIDO_CD': '51', 'SCH_SIDO_NM': '강원특별자치도', 'SCH_SGG_CD': '00000', 'SCH_SGG_NM': '전체'}}, ensure_ascii=False).encode()
        rq = _ur2.Request('https://tasis.nts.go.kr/wqAction.do?actionId=ATWEPFFA001R04', data=bd, headers={'Content-Type': 'application/json; charset=UTF-8', 'User-Agent': 'Mozilla/5.0', 'Referer': 'https://tasis.nts.go.kr/websquare/websquare.html?w2xPath=/cm/index.xml'})
        with _ur2.urlopen(rq, timeout=30) as r:
            say('[TASIS] %s %s' % (r.status, r.read()[:600].decode('utf-8', 'replace')))
    except Exception as e:  # noqa: BLE001
        say('[TASIS] 실패 %s' % e)
    try:
        import urllib.request as _ur
        body = 'datsClCrit=WS&datsClNo=1004&datsNo=22&datTbl=TIP_DPWL_DSRT_DSTP_DSPSN_STN&radioType=1&statYm=202610&statYy=2026&statMm=10&selbox=%ED%95%B4%EB%8B%B9%EC%9B%94&statCtprvCd=51&statSggCd=5117000000&meaCol=REG_DSPSN_NT&chartType=bar&spdmRtYN=N&dimCols=DSDGR_NM%20AS%20DIMCOL0&grpCol0=DSDGR_NM&DIMCOL0=DSDGR_NM&ordCol0=DSDGR_NM_ORD0'
        rq = _ur.Request('https://www.bokjiro.go.kr/ssis-tbu/twatga/sociGuaStat/selectChartData.do', data=body.encode(), headers={'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.bokjiro.go.kr/ssis-tbu/twatga/sociGuaStat/SociGuaStatDetailIframe.do?datsNo=22&datsClNo=1041&datsClCrit=WS'})
        with _ur.urlopen(rq, timeout=30) as r:
            say('[복지로] %s %s' % (r.status, r.read()[:500].decode('utf-8', 'replace')))
        with _ur.urlopen(_ur.Request('https://www.bokjiro.go.kr/ssis-tbu/twatga/sociGuaStat/SociGuaStatDetailIframe.do?datsNo=56&datsClNo=1071&datsClCrit=WS', headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as r:
            h = r.read().decode('utf-8', 'replace')
            import re as _r7
            say('[복지로 페이지] datTbl=%s meaCol=%s dims=%s' % (_r7.findall(r'datTbl[^>]*value="([^"]*)"', h)[:3], _r7.findall(r'name="meaCol"[^>]*', h)[:4], _r7.findall(r'name="dimCols"[^>]*', h)[:6]))
    except Exception as e:  # noqa: BLE001
        say('[복지로] 실패 %s' % e)
    try:
        t = http_get('https://infuser.odcloud.kr/oas/docs', {'namespace': '15062448/v1'})
        import re as _re8
        paths = _re8.findall(r'"(/15062448/v1/uddi:[^"]+)"', t)
        say('[사회보장 swagger] %s' % paths)
        from urllib.parse import unquote as _uq8
        for pth in paths[-3:]:
            try:
                r = http_get('https://api.odcloud.kr/api' + pth, {'serviceKey': _uq8(os.environ.get('DATA_GO_KR_KEY', '').strip()), 'page': '1', 'perPage': '3', 'returnType': 'JSON'}, tries=1)
                say('[사회보장 호출] %s → %s' % (pth, r[:700]))
            except Exception as e:  # noqa: BLE001
                say('[사회보장 호출] %s 실패 %s' % (pth, str(e)[-300:]))
    except Exception as e:  # noqa: BLE001
        say('[사회보장 swagger] 실패 %s' % e)
    import sources as _s9
    for org, tb in ():
        try:
            meta = _s9.kosis_meta({'key_env': 'KOSIS_KEY', 'meta_url': 'https://kosis.kr/openapi/statisticsData.do', 'params': {'orgId': org, 'tblId': tb}})
            objs = {}
            for m in meta:
                objs.setdefault(m.get('OBJ_ID'), []).append(m)
            say('[물메타] %s: %s' % (tb, ' / '.join('%s(%s개, %s): %s' % (k, len(v), v[0].get('OBJ_NM'), ', '.join('%s=%s' % (x.get('ITM_ID'), x.get('ITM_NM')) for x in v[:40])) for k, v in objs.items())))
            say('[물메타] %s 동해: %s' % (tb, ', '.join('%s:%s=%s(상위 %s)' % (x.get('OBJ_ID'), x.get('ITM_ID'), x.get('ITM_NM'), x.get('UP_ITM_ID')) for x in meta if '동해' in str(x.get('ITM_NM')) or str(x.get('ITM_NM')).startswith('강원'))))
            t = http_get('https://kosis.kr/openapi/statisticsData.do', {'method': 'getMeta', 'type': 'PRD', 'orgId': org, 'tblId': tb, 'format': 'json', 'jsonVD': 'Y', 'apiKey': _kk})
            say('[물주기] %s: %s' % (tb, t[:200]))
            prm = {'method': 'getList', 'format': 'json', 'jsonVD': 'Y', 'orgId': org, 'tblId': tb, 'prdSe': 'Y', 'newEstPrdCnt': '1', 'apiKey': _kk}
            i = 0
            for k, v in objs.items():
                if k == 'ITEM':
                    prm['itmId'] = 'ALL'
                    continue
                i += 1
                dh = [x for x in v if '동해' in str(x.get('ITM_NM'))]
                prm['objL%d' % i] = (dh[0]['ITM_ID'] + '+') if dh else 'ALL'
            t = http_get('https://kosis.kr/openapi/Param/statisticsParameterData.do', prm)
            j = json.loads(t)
            say('[물자료] %s %s: %s' % (tb, {k: v for k, v in prm.items() if k.startswith('obj')}, ' | '.join('%s %s %s %s=%s%s' % (r.get('PRD_DE'), r.get('C1_NM'), r.get('C2_NM', ''), r.get('ITM_NM'), r.get('DT'), r.get('UNIT_NM', '')) for r in j[:60]) if isinstance(j, list) else str(j)[:300]))
        except Exception as e:  # noqa: BLE001
            say('[물메타] %s 실패 %s' % (tb, e))
    for q in ():
        try:
            t = http_get('https://kosis.kr/openapi/statisticsSearch.do', {'method': 'getList', 'apiKey': _kk, 'searchNm': q, 'format': 'json', 'jsonVD': 'Y', 'resultCount': '40'})
            j = json.loads(t)
            say('[KOSIS검색] %s → %s' % (q, ' | '.join('%s/%s %s(%s~%s %s)' % (x.get('ORG_ID'), x.get('TBL_ID'), x.get('TBL_NM'), x.get('STRT_PRD_DE'), x.get('END_PRD_DE'), x.get('PRD_SE', '')) for x in j if str(x.get('ORG_ID')) in ('117', '322', '331', '350', '101', '110', '106', '126', '116', '460'))[:2500] if isinstance(j, list) else str(j)[:300]))
        except Exception as e:  # noqa: BLE001
            say('[KOSIS검색] %s 실패 %s' % (q, e))
    from urllib.parse import unquote as _unq
    _dk = _unq(os.environ.get('DATA_GO_KR_KEY', '').strip())
    tests = [
        ('전자파1', 'https://apis.data.go.kr/B552729/kcaApiService_emf/getEmfExposureIndex', {'address': '동해시', 'distance': '1000', 'pageNo': '1', 'numOfRows': '3'}),
        ('전자파2', 'https://apis.data.go.kr/B552729/kcaApiService_emf/getEmfExposureIndex', {'address': '강원특별자치도 동해시 천곡동', 'distance': '500', 'pageNo': '1', 'numOfRows': '3', 'type': 'json'}),
        ('생활전자파간이', 'https://apis.data.go.kr/B552729/KCCEWISLE/bemf', {'pageNo': '1', 'numOfRows': '3'}),
        ('생활전자파소형', 'https://apis.data.go.kr/B552729/KCCEWISLE/meas', {'pageNo': '1', 'numOfRows': '3'}),
    ]
    for nm, url, prm in tests:
        try:
            q = dict(prm); q['serviceKey'] = _dk
            t = http_get(url, q, tries=1, timeout=120)
            say('[환경API] %s → %s' % (nm, t[:1000].replace(_dk, '***').replace('\n', ' ')))
        except Exception as e:  # noqa: BLE001
            say('[환경API] %s 실패 %s' % (nm, str(e)[:300].replace('\n', ' ')))
    _kp = os.environ.get('KEPCO_KEY', '').strip()
    if _kp:
        for nm, url, prm in (('코드', 'https://bigdata.kepco.co.kr/openapi/v1/commonCode.do', {'codeTy': 'metroCd'}),
                             ('계약종별', 'https://bigdata.kepco.co.kr/openapi/v1/powerUsage/contractType.do', {'year': '2026', 'month': '09', 'metroCd': '51'}),
                             ('가구평균', 'https://bigdata.kepco.co.kr/openapi/v1/powerUsage/houseAve.do', {'year': '2026', 'month': '09', 'metroCd': '51'})):
            try:
                q = dict(prm); q.update({'apiKey': _kp, 'returnType': 'json'})
                t = http_get(url, q, tries=1, timeout=30)
                say('[한전] %s → %s' % (nm, t[:1200].replace(_kp, '***')))
            except Exception as e:  # noqa: BLE001
                say('[한전] %s 실패 %s' % (nm, str(e)[:250]))
    else:
        say('[한전] KEPCO_KEY 없음')
    if os.environ.get('PROBE_FULL') != '1':
        return
    probe('admm_population', {'url': 'https://apis.data.go.kr/1741000/admmPpltnHhStus/selectAdmmPpltnHhStus', 'key_env': 'DATA_GO_KR_KEY',
                               'params': {'type': 'JSON', 'numOfRows': '100', 'pageNo': '1', 'lv': '3', 'regSeCd': '1'}},
          {'admmCd': me['stdg'], 'srchFrYm': ym, 'srchToYm': ym})
    probe('age_mois', S['sources']['age']['mois'], {})
    import urllib.request
    kk = os.environ.get('KOSIS_KEY', '')
    import sources as _s
    for tb in ('DT_1B26003_A02', 'DT_1B26001_A01'):
        try:
            src = {'key_env': 'KOSIS_KEY', 'meta_url': 'https://kosis.kr/openapi/statisticsData.do', 'params': {'orgId': '101', 'tblId': tb}}
            meta = _s.kosis_meta(src)
            objs = {}
            for m in meta:
                objs.setdefault(m.get('OBJ_ID'), []).append(m)
            say('[메타] %s: %s' % (tb, ' / '.join('%s(%s개, %s): %s' % (k, len(v), v[0].get('OBJ_NM'), ', '.join('%s=%s' % (x.get('ITM_ID'), x.get('ITM_NM')) for x in v[:6])) for k, v in objs.items())))
            dh = [x for x in meta if '동해' in str(x.get('ITM_NM'))]
            say('[메타] %s 동해 코드: %s' % (tb, ', '.join('%s:%s=%s' % (x.get('OBJ_ID'), x.get('ITM_ID'), x.get('ITM_NM')) for x in dh)))
            t = http_get('https://kosis.kr/openapi/statisticsData.do', {'method': 'getMeta', 'type': 'PRD', 'orgId': '101', 'tblId': tb, 'format': 'json', 'jsonVD': 'Y', 'apiKey': kk})
            say('[주기] %s: %s' % (tb, t[:300]))
        except Exception as e:  # noqa: BLE001
            say('[메타] %s 실패 %s' % (tb, e))
    for q in ('1세별 주민등록인구', '각세별 주민등록인구'):
        try:
            t = http_get('https://kosis.kr/openapi/statisticsSearch.do', {'method': 'getList', 'apiKey': kk, 'searchNm': q, 'format': 'json', 'jsonVD': 'Y', 'resultCount': '15'})
            j = json.loads(t)
            say('[검색] %s → %s' % (q, ' | '.join('%s/%s %s(%s~%s %s)' % (x.get('ORG_ID'), x.get('TBL_ID'), x.get('TBL_NM'), x.get('STRT_PRD_DE'), x.get('END_PRD_DE'), x.get('PRD_SE', '')) for x in (j if isinstance(j, list) else []))[:1800] if isinstance(j, list) else str(j)[:300]))
        except Exception as e:  # noqa: BLE001
            say('[검색] %s 실패 %s' % (q, e))
    for u in ():
        try:
            with urllib.request.urlopen(u, timeout=25) as r:
                say('  연결 %s → %s' % (u, r.status))
        except Exception as e:  # noqa: BLE001
            say('  연결 %s → 실패 %s' % (u, e))
    probe('finance', S['sources']['finance'], {})
    probe('finance_final', S['sources']['finance_final'], {})
    path = os.path.join(ROOT, 'probe_결과.txt')
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    print('\n저장: %s' % path)


if __name__ == '__main__':
    main()
