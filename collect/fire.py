"""산림청 산불상황관제시스템(국가산불정보시스템) 공개 산불 정보 — 키 없음.

- 오늘 산불 목록(강원 18개 시·군만): 발생 시각·주소·진행 상태·좌표 → 동해시청에서의 거리
- 산불 위기경보 단계
관리자 반영(10분 감시)·정상 수집 때마다 받습니다.
python collect/fire.py          # 받아서 출력
python collect/fire.py --sig     # 목록 서명만 출력(감시용)
"""
import hashlib
import json
import math
import sys
import urllib.request

BASE = 'https://fd.forest.go.kr/ffas'
ME = (37.5247, 129.1143)   # 동해시청
NEAR_KM = 60


def _get(path, data=b''):  # data=None 이면 GET
    rq = urllib.request.Request(BASE + path, data=data, headers={'User-Agent': 'Mozilla/5.0', 'X-Requested-With': 'XMLHttpRequest',
                                                                  'Referer': BASE + '/pubConn/movePage/sub1.do'})
    with urllib.request.urlopen(rq, timeout=30) as r:
        return json.loads(r.read().decode('utf-8', 'ignore'))


def _km(lat, lon):
    p1, p2 = math.radians(ME[0]), math.radians(lat)
    dp, dl = p2 - p1, math.radians(lon - ME[1])
    return 6371 * 2 * math.asin(math.sqrt(math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2))


def fetch():
    rows = _get('/pubConn/selectPublicFireShowList.do', b'pageIndex=1&searchCnt=200').get('fireShowInfoList') or []
    out = []
    for r in rows:
        if not (r.get('frfrSttmnAddr') or '').startswith('강원'):   # 강원 18개 시·군만
            continue
        try:
            lat, lon = float(r.get('frfrLctnYcrd')), float(r.get('frfrLctnXcrd'))
            km = round(_km(lat, lon), 1)
        except (TypeError, ValueError):
            lat = lon = km = None
        out.append({'id': r.get('frfrInfoId'), 'at': r.get('frfrFrngDtm') or '', 'addr': (r.get('frfrSttmnAddrDe') or r.get('frfrSttmnAddr') or '').strip(),
                    'st': r.get('frfrPrgrsStcdNm') or '', 'stc': r.get('frfrPrgrsStcd') or '', 'step': r.get('frfrStepIssuCd') or '00',
                    'lat': lat, 'lon': lon, 'km': km})
    out.sort(key=lambda x: (x['km'] is None, x['km'] or 0))
    warn = None
    try:
        w = _get('/new/getFireWarningList.do')
        warn = w
    except Exception:  # noqa: BLE001
        pass
    year = None
    try:   # 올해 시도별 산불 건수(강원 순위용)
        year = _get('/new/getSttnTopCntSidoList.do?year=%s' % __import__('datetime').date.today().year, None).get('sttnTopCntSidoList')
    except Exception:  # noqa: BLE001
        pass
    return {'v': 1, 'list': out, 'warn': warn, 'near_km': NEAR_KM, 'year': year}


def add_wind(d):
    """진화 중인 산불 지점의 기상청 초단기실황 풍향(VEC, 불어오는 방향 °)·풍속(WSD m/s). DATA_GO_KR_KEY 필요."""
    import datetime as dt
    import tour
    t = dt.datetime.now() - dt.timedelta(minutes=45)
    bd, bt = t.strftime('%Y%m%d'), t.strftime('%H00')
    for x in d['list']:
        if x['stc'] != '02' or x['lat'] is None:
            continue
        try:
            nx, ny = tour.kma_grid(x['lat'], x['lon'])
            rows = tour._call(tour._src('https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst',
                                        {'dataType': 'JSON', 'base_date': bd, 'base_time': bt, 'nx': str(nx), 'ny': str(ny), 'numOfRows': '20', 'pageNo': '1'}), {}, 'fire_wind')
            w = {r.get('category'): r.get('obsrValue') for r in rows}
            if w.get('VEC') is not None:
                x['wind'] = {'vec': float(w['VEC']), 'wsd': float(w.get('WSD') or 0), 'at': bt[:2] + '시'}
        except Exception:  # noqa: BLE001
            pass
    return d


def sig(d):
    return hashlib.md5(json.dumps([[x['id'], x['stc'], x['step']] for x in d['list']]).encode()).hexdigest()[:12]


if __name__ == '__main__':
    d = fetch()
    if '--sig' in sys.argv:
        print(sig(d))
    else:
        print(json.dumps(d, ensure_ascii=False)[:3000])
