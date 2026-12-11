"""에너지·전력: 한전 전력데이터 개방포털(bigdata.kepco.co.kr) Open API.

키: GitHub Secret KEPCO_KEY (한전 포털에서 받은 40자리 키)
- 계약종별 전력사용량(주택용·일반용·교육용·산업용·농사용·가로등·심야) → 시·군 월별
- 가구 평균 전력사용량·요금 → 시·군 월별
- 산업분류별 전력사용량 → 최신 달만
지난 달 자료는 바뀌지 않으므로 한 번 받은 달은 다시 받지 않습니다.
"""
import json
import os
import time

from common import http_get, log, now, ym_shift

BASE = 'https://bigdata.kepco.co.kr/openapi/v1/'
METRO = '51'   # 강원(한전 코드표에서는 32도 강원이지만 51로 불러도 강원 18개 시·군이 나옴)
KEEP = 25      # 25개월 보관(13개월 추이 + 전년 같은 달 비교)
BUDGET = 420   # 한 번 돌 때 전력 수집에 쓰는 최대 시간(초). 못 채운 달은 다음 실행 때 이어 받음


def _get(path, params):
    key = os.environ.get('KEPCO_KEY', '').strip()
    if not key:
        raise RuntimeError('KEPCO_KEY 없음')
    q = dict(params)
    q.update({'apiKey': key, 'returnType': 'json', 'metroCd': METRO})
    last = None
    for i in range(3):   # 한전 서버가 자주 끊겨서 몇 번 더 시도합니다(마지막은 국내 중계로)
        try:
            if i < 2:
                t = http_get(BASE + path, q, tries=1, timeout=25)
            else:
                from common import kr_get
                t = kr_get(BASE + path, q, timeout=60)
            j = json.loads(t)
            return j.get('data') or []
        except Exception as e:  # noqa: BLE001
            last = e
            if '404' in str(e):
                return []      # 아직 공표 안 된 달
            time.sleep([3, 8, 0][i])
    raise RuntimeError(str(last).replace(key, '***')[:200])


def _num(x):
    try:
        return float(str(x).replace(',', ''))
    except (TypeError, ValueError):
        return None


def _month(y, m, names):
    """한 달치: 계약종별 + 가구평균. 18개 시·군이 다 있어야 그 달을 씁니다."""
    rows = _get('powerUsage/contractType.do', {'year': y, 'month': m})
    out = {}
    for r in rows:
        n = names.get(r.get('city'))
        if not n:
            continue
        d = out.setdefault(n, {'total': 0.0, 'cust': 0.0, 'bill': 0.0, 'by': {}})
        k = str(r.get('cntr', '')).replace(' ', '')
        u, c, b = _num(r.get('powerUsage')), _num(r.get('custCnt')), _num(r.get('bill'))
        if u is None:
            continue
        d['by'][k] = {'kwh': u, 'cust': c, 'bill': b}
        d['total'] += u
        d['cust'] += c or 0
        d['bill'] += b or 0
    if len(out) < len(names):
        return None
    time.sleep(3)
    try:   # 가구평균이 실패해도 계약종별은 살려 두고, 가구평균은 다음 실행 때 다시 받습니다
        for r in _get('powerUsage/houseAve.do', {'year': y, 'month': m}):
            n = names.get(r.get('city'))
            if n in out:
                out[n]['house'] = {'cnt': _num(r.get('houseCnt')), 'kwh': _num(r.get('powerUsage')), 'bill': _num(r.get('bill'))}
    except Exception as e:  # noqa: BLE001
        log('전력 가구평균 %s%s 실패: %s' % (y, m, e))
    return out


def _biz(y, m, names):
    out = {}
    for r in _get('powerUsage/industryType.do', {'year': y, 'month': m}):
        n = names.get(r.get('city'))
        u = _num(r.get('powerUsage'))
        if n and u is not None:
            out.setdefault(n, {})[r.get('biz')] = u
    return out


def collect(C, prev=None):
    names = {r['full']: r['name'] for r in C['regions']}
    prev = prev or {}
    t0 = time.time()
    months = dict(prev.get('months') or {})
    errors = []
    cur = '%04d%02d' % (now().year, now().month)
    # 0) 한전 서버가 막혀 있으면(503·응답 없음) 받아 둔 자료를 그대로 두고 오늘은 더 시도하지 않음
    #    2026-11 한전 개인정보 유출 사고 뒤 한전 대외 서비스(전력데이터 개방포털 등)가 차단·점검 중
    if months:
        last = sorted(months)[-1]
        try:
            _get('powerUsage/houseAve.do', {'year': last[:4], 'month': last[4:]})
        except Exception as e:  # noqa: BLE001
            if any(w in str(e) for w in ('503', '502', 'Bad Gateway', 'aborted', 'timed out', '시간', 'Temporarily')):
                out = dict(prev)
                out['down'] = now().strftime('%Y-%m-%d')
                out['down_since'] = prev.get('down_since') or out['down']
                out['errors'] = ['한전 서버 응답 없음(해외·국내 중계 모두) · %s 기준 유지' % prev.get('ym')]
                log('전력: 한전 서버 막힘 → 받아 둔 %s 유지, 오늘은 다시 시도 안 함' % prev.get('ym'))
                return out
    # 1) 가장 최근 공표된 달 찾기(보통 2달 전)
    latest = None
    for back in range(1, 7):
        ym = ym_shift(cur, -back)
        if ym in months and months[ym]:
            if all('house' in v for v in months[ym].values()):
                latest = ym
                break
        try:
            d = _month(ym[:4], ym[4:], names)
        except Exception as e:  # noqa: BLE001
            errors.append('%s %s' % (ym, e))
            if months.get(ym):
                latest = ym   # 이미 받은 계약종별이 있으면 그 달을 그대로 씀
                break
            continue
        if d and months.get(ym) and not any('house' in v for v in d.values()):
            latest = ym
            break
        if d:
            months[ym] = d
            latest = ym
            break
        time.sleep(1)
    if not latest:
        raise RuntimeError('최근 6개월 자료를 받지 못함: %s' % '; '.join(errors[-3:]))
    # 2) 비어 있는 지난 달 채우기(최근 25개월)
    for back in range(1, KEEP):
        if time.time() - t0 > BUDGET:
            errors.append('시간 초과 · 나머지 달은 다음에')
            break
        ym = ym_shift(latest, -back)
        if ym in months and all('house' in v for v in months[ym].values()):
            continue
        try:
            d = _month(ym[:4], ym[4:], names)
            if d and (ym not in months or any('house' in v for v in d.values())):
                months[ym] = d
        except Exception as e:  # noqa: BLE001
            errors.append('%s %s' % (ym, e))
        time.sleep(3)
    keep = sorted(months)[-KEEP:]
    months = {k: months[k] for k in keep if k <= latest}
    # 3) 최신 달 산업분류
    biz, biz_ym = prev.get('biz') or {}, prev.get('biz_ym')
    if biz_ym != latest or not biz:
        try:
            b = _biz(latest[:4], latest[4:], names)
            if b:
                biz, biz_ym = b, latest
        except Exception as e:  # noqa: BLE001
            errors.append('산업분류 %s' % e)
    if errors:
        log('전력 일부 실패: %s' % '; '.join(errors[:5]))
    return {'at': now().strftime('%Y-%m-%d'), 'ym': latest, 'months': months,
            'biz': biz, 'biz_ym': biz_ym,
            'errors': errors[:5], 'source': '한전 전력데이터 개방포털'}
