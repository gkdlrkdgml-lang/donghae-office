"""긴급재난문자(행안부 재난안전데이터공유플랫폼 DSSP-IF-00247) — 강원 18개 시·군 수신분.

온라인 재난상황판(donghae-disaster-report)과 같은 중계(구글 앱스스크립트)를 써서 키를 여기 두지 않습니다.
GitHub Secrets 에 SAFETY_DATA_KEY 가 있으면 직접 호출합니다.
python collect/dmsg.py [--sig]
"""
import datetime as dt
import hashlib
import json
import os
import sys
import urllib.parse
import urllib.request

PROXY = 'https://script.google.com/macros/s/AKfycbwoNQvr9k6Dqc37MPk3QHZl65iodbkRj2r1JYzpDpHXzIh7_4GFeNUmQVA6FiSXOxdt/exec'
GW = ['강릉', '고성', '동해', '삼척', '속초', '양구', '양양', '영월', '원주', '인제', '정선', '철원', '춘천', '태백', '평창', '홍천', '화천', '횡성']


def _rows(region, extra=''):
    k = os.environ.get('SAFETY_DATA_KEY', '').strip()
    if k:
        url = 'https://www.safetydata.go.kr/V2/api/DSSP-IF-00247?' + urllib.parse.urlencode({'serviceKey': k, 'pageNo': 1, 'numOfRows': 50, 'returnType': 'json', 'rgnNm': region})
    else:
        url = PROXY + '?region=' + urllib.parse.quote(region) + extra
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40) as r:
        d = json.loads(r.read().decode('utf-8', 'ignore'))
    if isinstance(d, dict) and d.get('error'):
        raise RuntimeError('중계 오류 %s' % d['error'])
    h = (d or {}).get('header') or {}
    if h.get('resultCode') not in (None, '00', '0'):
        raise RuntimeError('재난안전데이터 %s %s' % (h.get('resultCode'), h.get('errorMsg') or h.get('resultMsg')))
    arr = d.get('body') if isinstance(d, dict) and isinstance(d.get('body'), list) else (((d.get('response') or {}).get('body') or {}).get('items') or {}).get('item') or d.get('items') or []
    out = []
    for x in arr:
        msg = x.get('MSG_CN') or x.get('msg') or ''
        if msg:
            out.append({'when': str(x.get('CRT_DT') or x.get('crtDt') or ''), 'region': x.get('RCPTN_RGN_NM') or x.get('rcptnRgnNm') or '',
                        'step': x.get('EMRG_STEP_NM') or '', 'kind': x.get('DST_SE_NM') or '', 'msg': msg.strip()})
    return out


def _ts(w):
    d = ''.join(c for c in w if c.isdigit())
    try:
        return dt.datetime.strptime(d[:12], '%Y%m%d%H%M')
    except ValueError:
        return None


def fetch(hours=48):
    rows = _rows('강원')
    seen, out = set(), []
    lim = dt.datetime.now() - dt.timedelta(hours=hours)
    for r in rows:
        t = _ts(r['when'])
        if t and t < lim:
            continue
        if not any(g in r['region'] or g + '시' in r['msg'] or g + '군' in r['msg'] for g in GW) and '강원' not in r['region']:
            continue
        k = r['when'] + r['msg'][:60]
        if k in seen:
            continue
        seen.add(k)
        r['sg'] = sorted({g for g in GW if g in r['region']})
        r['ts'] = t.strftime('%Y-%m-%d %H:%M') if t else ''
        out.append(r)
    out.sort(key=lambda r: r['ts'], reverse=True)
    return {'v': 1, 'list': out[:60], 'hours': hours}


def sig(d):
    return hashlib.md5(json.dumps([[x['ts'], x['msg'][:40]] for x in d['list']], ensure_ascii=False).encode()).hexdigest()[:12]


if __name__ == '__main__':
    d = fetch()
    print(sig(d) if '--sig' in sys.argv else json.dumps(d, ensure_ascii=False)[:3000])
