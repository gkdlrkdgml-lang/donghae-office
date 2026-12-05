"""산림청 산사태정보시스템(sansatai.forest.go.kr, 키 없음) — 예보 발령·예측정보·위기경보. 강원만 골라 씀."""
import json
import urllib.request

B = 'https://sansatai.forest.go.kr/mhms_pub/mhms'


def _get(path):
    rq = urllib.request.Request(B + path, headers={'User-Agent': 'Mozilla/5.0', 'Referer': B + '/forecast/forecastPage.do'})
    with urllib.request.urlopen(rq, timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def _gw(name):
    return (name or '').startswith('강원')


def fetch():
    fc = (_get('/forecast/forecastList.do') or {}).get('list') or []          # 지금 발령 중인 주의보·경보
    ex = (_get('/forecast/expectList.do') or {}).get('list') or []            # 예측정보(발령 기준 넘은 곳, 매시)
    rt = (_get('/forecast/rltmList.do') or {}).get('list') or []              # 실황정보(지금까지 내린 비 기준, 매시)
    wl = _get('/main/landslideWarningList.do') or []                         # 위기경보(관심·주의·경계·심각)
    nm = lambda x: (x.get('lgdngNm') or '').replace('강원특별자치도 ', '').replace('강원도 ', '')

    def emd(x, rltm=False):   # 예측·실황 하위 읍·면·동(법정동, 8자리 코드)
        try:
            u = '/forecast/rltmDetail.do?rltmInfoId=%s' % x.get('rltmInfoId') if rltm else '/forecast/expectDetail.do?prctnInfoId=%s' % x.get('prctnInfoId')
            L = (_get(u) or {}).get('list') or []
            return [{'name': (y.get('lgdngNm') or '').split()[-1], 'kind': y.get('frcstIssuKindCd'), 'cd': y.get('rltmInfoEmndnCd' if rltm else 'prctnInfoEmndnCd')} for y in L]
        except Exception:  # noqa: BLE001
            return []
    return {
        'forecast': [{'name': nm(x), 'kind': x.get('frcstIssuKindCd'), 'at': (x.get('frstFrcstIssuDtm') or '')[:16]} for x in fc if _gw(x.get('lgdngNm'))],
        'forecast_all': len(fc),
        'expect': [{'name': nm(x), 'kind': x.get('frcstIssuKindCd'), 'at': (x.get('prctnInfoAnlssDtm') or '')[:16], 'emd': emd(x)} for x in ex if _gw(x.get('lgdngNm'))],
        'expect_all': len(ex),
        'expect_at': max([(x.get('prctnInfoAnlssDtm') or '')[:16] for x in ex] or ['']),
        'rltm': [{'name': nm(x), 'kind': x.get('frcstIssuKindCd'), 'at': (x.get('rltmInfoAnlssDtm') or '')[:16], 'emd': emd(x, True)} for x in rt if _gw(x.get('lgdngNm'))],
        'rltm_all': len(rt),
        'rltm_at': max([(x.get('rltmInfoAnlssDtm') or '')[:16] for x in rt] or ['']),
        'warning': [{'phase': x.get('lndslPhase'), 'areas': x.get('lndslDstrtNm'), 'at': (x.get('lndslFrcstIssueDtm') or '')[:16]} for x in wl],
    }


def sig(d=None):
    d = d or fetch()
    return json.dumps([d['forecast'], [(x['name'], x['kind'], x['at']) for x in d['expect'] + d.get('rltm', [])], d['warning']], ensure_ascii=False, sort_keys=True)
