"""원천별 수집기. 각 함수는 성공하면 결과 dict, 실패하면 예외를 냅니다.

결과는 언제나 18개 시·군 이름({'동해': 값, ...})을 기준으로 맞춰 돌려줍니다.
"""
import json
import os
import urllib.parse

from common import (http_get, parse_body, find_items, check_error, pick, to_num,
                    match_region, read_manual, save_raw, ym_shift, now, log, load_json, save_json, kr_get)


def _call(src, extra, raw_name):
    key = os.environ.get(src['key_env'], '').strip() or os.environ.get(src.get('key_env_alt') or '_', '').strip()
    if '%' in key:  # Encoding 키를 넣었어도 동작하도록 한 번 풀어 줍니다.
        key = urllib.parse.unquote(key)
    if not key:
        raise RuntimeError('%s 키가 없습니다(GitHub Secrets에 넣어 주세요)' % src['key_env'])
    if not src.get('url'):
        raise RuntimeError('요청 주소가 settings.json에 아직 없습니다')
    params = dict(src.get('params', {}))
    params.update(extra)
    params[src.get('key_param', 'serviceKey')] = key
    rows = []
    page = 1
    size = int(params.get('numOfRows', 100))
    while True:
        if 'numOfRows' in params:
            params['pageNo'] = str(page)
        if src.get('kr_relay'):   # 해외 접속이 막힌 사이트: 바로 해 보고 안 되면 서울 중계로
            try:
                text = http_get(src['url'], params, tries=1, timeout=20)
            except Exception as e:  # noqa: BLE001
                log('%s 해외 접속 실패(%s) → 국내 중계' % (raw_name, str(e)[:80]))
                text = kr_get(src['url'], params)
        else:
            text = http_get(src['url'], params)
        obj = parse_body(text)
        err = check_error(obj)
        if isinstance(obj, dict) and obj.get('err'):
            err = 'KOSIS 오류 %s %s' % (obj.get('err'), obj.get('errMsg', ''))
        if err:
            save_raw(raw_name + '_error', text)
            raise RuntimeError('API 오류 응답: %s' % err)
        items = find_items(obj)
        rows.extend(items)
        if page == 1:
            save_raw(raw_name, text)
        if 'numOfRows' not in params or len(items) < size or page >= 20:
            break
        page += 1
    return rows


# ---------------------------------------------------------------- 주민등록 인구(시·군)
def population_month(S, C, ym):
    src = S['sources']['population']
    rows = _call(src, {'stdgCd': C['sido']['stdg'], 'srchFrYm': ym, 'srchToYm': ym}, 'population_%s' % ym)
    f = src['fields']
    out = {}
    for r in rows:
        name = match_region(pick(r, f['sgg_name']), C['regions'])
        if not name:
            continue
        tot = to_num(pick(r, f['total']))
        if tot is None:
            continue
        # 같은 시·군이 여러 줄(읍면동)로 오면 더합니다.
        cur = out.setdefault(name, {'total': 0, 'hh': 0, 'male': 0, 'female': 0})
        cur['total'] += tot
        for k in ('hh', 'male', 'female'):
            v = to_num(pick(r, f[k]))
            if v is not None:
                cur[k] += v
    return out


def population(S, C):
    """가장 최근 공표 달과 그 1년 전 달의 시·군 인구를 가져옵니다."""
    today = now()
    base = '%04d%02d' % (today.year, today.month)
    last_err = None
    for back in (1, 2, 3):
        ym = ym_shift(base, -back)
        try:
            cur = population_month(S, C, ym)
        except Exception as e:  # noqa: BLE001
            last_err = e
            continue
        if len(cur) >= 15:
            prev = population_month(S, C, ym_shift(ym, -12))
            try:
                prev_m = population_month(S, C, ym_shift(ym, -1))
            except Exception:  # noqa: BLE001
                prev_m = {}
            return {'ym': ym, 'prev_ym': ym_shift(ym, -12), 'prevm_ym': ym_shift(ym, -1), 'cur': cur, 'prev': prev, 'prev_m': prev_m}
        last_err = RuntimeError('%s 응답에서 시·군을 %d곳만 찾음' % (ym, len(cur)))
    raise last_err or RuntimeError('인구 자료 없음')


def dong_population(S, C, ym):
    src = S['sources']['dong_population']
    me = [r for r in C['regions'] if r['name'] == C['me']][0]
    rows = _call(src, {'stdgCd': me['stdg'], 'srchFrYm': ym, 'srchToYm': ym}, 'dong_%s' % ym)
    f = src['fields']
    out = {}
    for r in rows:
        name = pick(r, f['dong_name'])
        tot = to_num(pick(r, f['total']))
        if not name or tot is None:
            continue
        cur = out.setdefault(str(name), {'total': 0, 'hh': 0})
        cur['total'] += tot
        hh = to_num(pick(r, f['hh']))
        if hh is not None:
            cur['hh'] += hh
    return out


# ---------------------------------------------------------------- 성·연령별 인구 (정확한 값)
import re as _re

_RANGE = _re.compile(r'(\d+)\s*[-~]\s*(\d+)\s*세')
_OVER = _re.compile(r'(\d+)\s*(?:세\s*이상|세?\s*\+)')
_ONE = _re.compile(r'^(\d+)세(남자|여자)?$')


def _age_lower(label):
    """'15 - 19세' → (15, 19), '100세 이상' → (100, None), '계'·'합계' → None"""
    t = str(label)
    m = _RANGE.search(t)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = _OVER.search(t)
    if m:
        return int(m.group(1)), None
    return None


def _disjoint(groups):
    """'15~64세' 같은 묶음 칸이 5세 칸과 같이 오면 겹치므로, 좁은 칸부터 골라 겹치지 않게 만듭니다."""
    def width(g):
        return (g[1] if g[1] is not None else 999) - g[0]
    chosen = []
    for g in sorted(groups, key=width):
        hi = g[1] if g[1] is not None else 999
        if all(hi < c[0] or g[0] > (c[1] if c[1] is not None else 999) for c in chosen):
            chosen.append(g)
    return sorted(chosen)


def _ratios(groups):
    """groups: [(하한, 상한, 인원)] → 총인구, 15~64세, 65세 이상. 경계가 칸 사이에 정확히 걸릴 때만 계산합니다."""
    groups = _disjoint(groups)
    total = sum(g[2] for g in groups)
    working = elderly = 0.0
    for lo, hi, n in groups:
        top = hi if hi is not None else 200
        if lo >= 15 and top <= 64:
            working += n
        elif lo >= 65:
            elderly += n
        elif lo < 15 and top < 15:
            pass
        else:
            raise RuntimeError('연령 칸 %s~%s세가 15세·65세 경계에 걸쳐 있어 정확히 계산할 수 없습니다' % (lo, hi))
    if not total:
        raise RuntimeError('연령 인구 합계가 0')
    return total, working / total * 100, elderly / total * 100


def kosis_meta(src):
    """통계표의 분류·항목 코드 목록(getMeta type=ITM)."""
    key = os.environ.get(src['key_env'], '')
    if not key:
        raise RuntimeError('%s 키가 없습니다(GitHub Secrets에 넣어 주세요)' % src['key_env'])
    p = src['params']
    text = http_get(src['meta_url'], {'method': 'getMeta', 'type': 'ITM', 'orgId': p['orgId'], 'tblId': p['tblId'],
                                      'format': 'json', 'jsonVD': 'Y', 'apiKey': key})
    obj = parse_body(text)
    if isinstance(obj, dict) and obj.get('err'):
        raise RuntimeError('KOSIS 메타 오류 %s %s' % (obj.get('err'), obj.get('errMsg', '')))
    return obj if isinstance(obj, list) else find_items(obj)


def kosis_region_codes(meta, C, prefixes):
    """메타에서 강원 18개 시·군의 분류 코드와 그 분류의 objL 번호를 찾습니다."""
    by_obj = {}
    for m in meta:
        by_obj.setdefault(m.get('OBJ_ID'), []).append(m)
    for obj_id, items in by_obj.items():
        codes = {}
        for m in items:
            nm = str(m.get('ITM_NM', '')).strip()
            code = str(m.get('ITM_ID', ''))
            for r in C['regions']:
                if nm == r['full'] and (not prefixes or code.startswith(prefixes)):
                    codes[r['name']] = code
        if len(codes) >= 15:
            return obj_id, codes
    return None, {}


def age_kosis(S, C):
    src = S['sources']['age']['kosis']
    meta = kosis_meta(src)
    obj_id, codes = kosis_region_codes(meta, C, tuple(src.get('region_code_prefix', [])))
    if not codes:
        raise RuntimeError('KOSIS 메타에서 강원 시·군 코드를 찾지 못함')
    # 분류 순서(objL1, objL2 …)는 메타에 나온 OBJ_ID 순서를 따릅니다.
    order = []
    for m in meta:
        oid = m.get('OBJ_ID')
        if oid and oid != 'ITEM' and oid not in order:
            order.append(oid)
    extra = {}
    for i, oid in enumerate(order[:8]):
        extra['objL%d' % (i + 1)] = '+'.join(codes.values()) + '+' if oid == obj_id else 'ALL'
    # 항목은 '총인구' 하나만
    itm = [m for m in meta if m.get('OBJ_ID') == 'ITEM']
    tot = [m for m in itm if '총' in str(m.get('ITM_NM', '')) or str(m.get('ITM_NM', '')).strip() in ('계', '인구수')]
    if tot:
        extra['itmId'] = str(tot[0].get('ITM_ID')) + '+'
    rows = _call(src, extra, 'age_kosis')
    prefixes = tuple(src.get('region_code_prefix', []))
    # 총인구 항목만 씁니다(남·여 항목 제외).
    items = {}
    for r in rows:
        items.setdefault(r.get('ITM_ID'), r.get('ITM_NM', ''))
    pick_itm = None
    for k, v in items.items():
        if '총' in v or v.strip() in ('계', '인구수', '총인구수'):
            pick_itm = k
            break
    if pick_itm is None and items:
        pick_itm = list(items)[0]
    by = {}
    ym = None
    for r in rows:
        if r.get('ITM_ID') != pick_itm:
            continue
        code = str(r.get('C1', ''))
        if prefixes and not code.startswith(prefixes):
            continue
        name = match_region(r.get('C1_NM'), C['regions'])
        if not name:
            continue
        rng = _age_lower(r.get('C2_NM', ''))
        v = to_num(r.get('DT'))
        if rng is None or v is None:
            continue
        ym = r.get('PRD_DE') or ym
        by.setdefault(name, []).append((rng[0], rng[1], v))
    return by, ym


def admm_kosis(S, C):
    """우리 시 행정동별 인구와 고령인구 비율(KOSIS 같은 통계표, 5세 단위로 정확히 셈)."""
    src = S['sources']['age']['kosis']
    meta = kosis_meta(src)
    obj_id, rcodes = kosis_region_codes(meta, C, tuple(src.get('region_code_prefix', [])))
    mine = rcodes.get(C['me'])
    if not mine:
        raise RuntimeError('KOSIS 메타에서 우리 시 코드를 찾지 못함')
    kids = {str(m.get('ITM_ID')): str(m.get('ITM_NM', '')).strip() for m in meta
            if m.get('OBJ_ID') == obj_id and str(m.get('UP_ITM_ID', '')) == mine}
    if not kids:
        raise RuntimeError('KOSIS 메타에 행정동 코드가 없음')
    order = []
    for m in meta:
        oid = m.get('OBJ_ID')
        if oid and oid != 'ITEM' and oid not in order:
            order.append(oid)
    extra = {'newEstPrdCnt': '2'}
    kids_all = dict(kids)
    kids_all[mine] = '__city__'
    for i, oid in enumerate(order[:8]):
        extra['objL%d' % (i + 1)] = '+'.join(kids_all) + '+' if oid == obj_id else 'ALL'
    itm = [m for m in meta if m.get('OBJ_ID') == 'ITEM' and ('총' in str(m.get('ITM_NM', '')) or str(m.get('ITM_NM', '')).strip() in ('계', '인구수'))]
    if itm:
        extra['itmId'] = str(itm[0].get('ITM_ID')) + '+'
    rows = _call(src, extra, 'admm_kosis')
    groups, periods = {}, set()
    for r in rows:
        if itm and r.get('ITM_ID') != str(itm[0].get('ITM_ID')):
            continue
        name = kids_all.get(str(r.get('C1', '')))
        rng = _age_lower(r.get('C2_NM', ''))
        v = to_num(r.get('DT'))
        pd = r.get('PRD_DE')
        if not name or rng is None or v is None or not pd:
            continue
        periods.add(pd)
        groups.setdefault((pd, name), []).append((rng[0], rng[1], v))
    if not periods:
        raise RuntimeError('KOSIS 행정동 응답이 비었음')
    ym = max(periods)
    pv = max([p for p in periods if p != ym] or [None]) if len(periods) > 1 else None
    out, city = {}, {}
    for (pd, name), g in groups.items():
        total, w, e = _ratios(g)
        if name == '__city__':
            city[pd] = {'total': round(total), 'g': g}
            continue
        if pd == ym:
            out.setdefault(name, {}).update({'total': round(total), 'working_age': w, 'elderly': e})
        elif pd == pv:
            out.setdefault(name, {})['prev_total'] = round(total)
    out = {k: v for k, v in out.items() if 'total' in v}

    def cnt(g, lo, hi):  # lo~hi세 인구(5세 칸이 경계에 걸치면 None)
        t = 0
        for a, b, v in g:
            if b is None:
                b = 999
            if a >= lo and b <= hi:
                t += v
            elif a <= hi and b >= lo:
                return None
        return round(t)
    cm = {}
    for pd, c in city.items():
        cm[pd] = {'elderly': cnt(c['g'], 65, 999), 'youth20_34': cnt(c['g'], 20, 34)}
    return out, ym, {'ym': ym, 'prev_ym': pv, 'cur': cm.get(ym), 'prev': cm.get(pv)}


def _kosis_rows(tbl, extra, raw):
    src = {'key_env': 'KOSIS_KEY', 'key_param': 'apiKey', 'url': 'https://kosis.kr/openapi/Param/statisticsParameterData.do',
           'params': {'method': 'getList', 'format': 'json', 'jsonVD': 'Y', 'orgId': '101', 'tblId': tbl, 'prdSe': 'M'}}
    return _call(src, extra, raw)


def migration(S, C, code='51170'):
    """KOSIS 국내인구이동: 우리 시 총전입·총전출·순이동(최근 2개월)과 어디서 와서 어디로 갔는지(최근 1개월)."""
    rows = _kosis_rows('DT_1B26001_A01', {'objL1': code + '+', 'itmId': 'T10+T20+T25+', 'newEstPrdCnt': '2'}, 'migration_total')
    tot = {}
    for r in rows:
        tot.setdefault(r.get('PRD_DE'), {})[{'T10': 'in', 'T20': 'out', 'T25': 'net'}.get(r.get('ITM_ID'))] = to_num(r.get('DT'))
    if not tot:
        raise RuntimeError('이동자수 응답이 비었음')
    ym = max(tot)
    pv = max([p for p in tot if p != ym] or [None])

    def od(direction, pd):
        if direction == 'in':   # 어디서 왔나: 전출지 ALL → 전입지 우리 시
            ex = {'objL1': 'ALL', 'objL2': code + '+', 'objL3': '0+', 'itmId': 'T70+', 'startPrdDe': pd, 'endPrdDe': pd}
            key = 'C1'
        else:                   # 어디로 갔나: 전출지 우리 시 → 전입지 ALL
            ex = {'objL1': code + '+', 'objL2': 'ALL', 'objL3': '0+', 'itmId': 'T70+', 'startPrdDe': pd, 'endPrdDe': pd}
            key = 'C2'
        rr = _kosis_rows('DT_1B26003_A02', ex, 'migration_od_%s_%s' % (direction, pd))
        sido_nm = {str(r.get(key)): str(r.get(key + '_NM', '')).strip() for r in rr if len(str(r.get(key, ''))) == 2}
        sgg, sido = [], {}
        for r in rr:
            c = str(r.get(key, '')); nm = str(r.get(key + '_NM', '')).strip(); v = to_num(r.get('DT'))
            if not v or len(c) != 5 or c == code or c.endswith('000'):
                continue  # 시·군·구만, 우리 시 안 이동은 뺍니다
            sn = sido_nm.get(c[:2], c[:2])
            sgg.append([nm, v, c, sn])
            sido[sn] = sido.get(sn, 0) + v
        return sorted(sgg, key=lambda x: -x[1]), sorted([[k, v] for k, v in sido.items()], key=lambda x: -x[1])
    res = {'ym': ym, 'prev_ym': pv, 'total_cur': tot.get(ym), 'total_prev': tot.get(pv)}
    res['from_sgg'], res['from_sido'] = od('in', ym)
    res['to_sgg'], res['to_sido'] = od('out', ym)
    res['in'] = sum(x[1] for x in res['from_sgg']); res['out'] = sum(x[1] for x in res['to_sgg'])
    if pv:
        try:
            pi, _ = od('in', pv); po, _ = od('out', pv)
            res['prev_in'] = sum(x[1] for x in pi); res['prev_out'] = sum(x[1] for x in po)
        except Exception:  # noqa: BLE001
            pass
    # 시내(동 사이) 이동 = 총전입 - 관외 전입
    if tot.get(ym, {}).get('in') is not None:
        res['inner'] = tot[ym]['in'] - res['in']
    try:   # 행안부 주민등록 인구이동(매월 2일 공표, 통계청보다 한 달쯤 빠름)에 더 새 달이 있으면 그 달로 바꿈(2026-12-23 행정과 요청)
        mo = mois_od(code, ym)
        if mo:
            mo['prev_ym'] = ym; mo['total_prev'] = tot.get(ym)
            mo['prev_in'] = res['in']; mo['prev_out'] = res['out']
            mo['kosis_ym'] = ym
            return mo
    except Exception as e:  # noqa: BLE001 — 안 되면 통계청 자료 그대로
        log('행안부 인구이동 실패(통계청 자료 사용): %s' % str(e)[:150])
    return res


MOIS_MVMN = 'https://apis.data.go.kr/1741000/ppltnDataStus/selectPpltnDataStus'


def mois_od(code, after_ym):
    """행안부 지역별 인구이동 현황(15108093): after_ym보다 새 달이 있으면 어디서 왔나·어디로 갔나·동 사이 이동.
    필수 mvinAdmmCd(전입)·mvtAdmmCd(전출) — 「1000000000」을 넣으면 전국 전체로 나옴(시험으로 확인)."""
    me10 = code + '00000'
    t = now()
    for back in (1, 2):
        y, m = t.year, t.month - back
        while m < 1:
            y, m = y - 1, m + 12
        cand = '%04d%02d' % (y, m)
        if cand <= after_ym:
            return None
        src = {'url': MOIS_MVMN, 'key_env': 'DATA_GO_KR_KEY', 'params': {'type': 'JSON', 'numOfRows': '1000', 'regSeCd': '1', 'srchFrYm': cand, 'srchToYm': cand}}
        try:
            fin = _call(src, {'lv': '2', 'mvinAdmmCd': me10, 'mvtAdmmCd': '1000000000'}, 'mvmn_in_' + cand)
        except Exception as e:  # noqa: BLE001
            if 'NODATA' in str(e) or '3' == str(e)[-1:]:
                continue
            raise
        if not fin:
            continue
        fout = _call(src, {'lv': '2', 'mvinAdmmCd': '1000000000', 'mvtAdmmCd': me10}, 'mvmn_out_' + cand)

        def group(rows, side):   # side: 상대 지역 쪽 접두어(mvt=전출지, mvin=전입지)
            sgg, sido, inner = [], {}, 0
            for r in rows:
                c = str(r.get(side + 'AdmmCd') or '')[:5]; v = to_num(r.get('totNmprCnt')) or 0
                if c == code:
                    inner += v; continue
                nm = str(r.get(side + 'SggNm') or '').strip(); sn = str(r.get(side + 'CtpvNm') or '').strip()
                if not v or not nm:
                    continue
                sgg.append([nm, v, c, sn]); sido[sn] = sido.get(sn, 0) + v
            return sorted(sgg, key=lambda x: -x[1]), sorted([[k, v] for k, v in sido.items()], key=lambda x: -x[1]), inner
        res = {'ym': cand, 'src': '행정안전부 주민등록 인구이동'}
        res['from_sgg'], res['from_sido'], inner = group(fin, 'mvt')
        res['to_sgg'], res['to_sido'], _ = group(fout, 'mvin')
        res['in'] = sum(x[1] for x in res['from_sgg']); res['out'] = sum(x[1] for x in res['to_sgg'])
        res['inner'] = inner
        res['total_cur'] = {'in': res['in'] + inner, 'out': res['out'] + inner, 'net': res['in'] - res['out']}
        log('행안부 인구이동 %s: 전입 %s · 전출 %s · 시내 %s' % (cand, res['in'], res['out'], inner))
        return res
    return None


MOIS_MONTHLY = {
    'birth': 'https://apis.data.go.kr/1741000/admmSexdBrthReg/selectAdmmSexdBrthReg',
    'death': 'https://apis.data.go.kr/1741000/admmSexdAgeErsr/selectAdmmSexdAgeErsr',
    'hsmb': 'https://apis.data.go.kr/1741000/admmHsmbHh/selectAdmmHsmbHh',
}


def mois_monthly(S, C, kind, ym, lv):
    """행안부 행정동별 월간 자료(출생·사망·세대원수별 세대). lv=2 시·군 18개, lv=3 우리 시 행정동."""
    src = {'url': MOIS_MONTHLY[kind], 'key_env': 'DATA_GO_KR_KEY',
           'params': {'type': 'JSON', 'numOfRows': '100', 'pageNo': '1', 'lv': lv, 'regSeCd': '1'}}
    me = [r for r in C['regions'] if r['name'] == C['me']][0]
    rows = _call(src, {'admmCd': me['stdg'], 'srchFrYm': ym, 'srchToYm': ym}, '%s_%s_lv%s' % (kind, ym, lv))
    out = {}
    for r in rows:
        key = str(r.get('dongNm') or '').strip() if lv == '3' else match_region(r.get('sggNm'), C['regions'])
        if not key:
            continue
        if kind == 'hsmb':
            out[key] = {'one': to_num(r.get('hhNmprCnt1')), 'two': to_num(r.get('hhNmprCnt2')), 'total': to_num(r.get('totHhCnt'))}
        else:
            out[key] = {'total': to_num(r.get('totNmprCnt')), 'male': to_num(r.get('maleNmprCnt')), 'female': to_num(r.get('femlNmprCnt'))}
    return out


def vital(S, C, ym):
    """출생·사망·1인세대: 이번 달과 지난달(시·군 18개), 이번 달 행정동별."""
    pv = ym_shift(ym, -1)
    res = {'ym': ym, 'prev_ym': pv}
    for kind in ('birth', 'death', 'hsmb'):
        cur = mois_monthly(S, C, kind, ym, '2')
        if len(cur) < 15:  # 이번 달이 아직 안 나왔으면 한 달 앞으로
            raise RuntimeError('%s %s 자료 부족(%d)' % (kind, ym, len(cur)))
        res[kind] = {'cur': cur, 'prev': mois_monthly(S, C, kind, pv, '2'), 'dong': mois_monthly(S, C, kind, ym, '3')}
    return res


def youth_elderly(S, C):
    """KOSIS 1세별 주민등록인구(DT_1B04006): 우리 시 청년(19~34세)·고령(65세+) 정확한 인원, 최근 2개월."""
    src = {'key_env': 'KOSIS_KEY', 'meta_url': 'https://kosis.kr/openapi/statisticsData.do', 'params': {'orgId': '101', 'tblId': 'DT_1B04006'}}
    meta = kosis_meta(src)
    full = [r['full'] for r in C['regions'] if r['name'] == C['me']][0]
    reg = [m for m in meta if str(m.get('ITM_NM', '')).strip() == full and str(m.get('ITM_ID', ''))[:2] in ('51', '32', '42')]
    if not reg:
        raise RuntimeError('1세별 표에서 %s 코드를 찾지 못함' % full)
    robj, rcode = reg[0]['OBJ_ID'], str(reg[0]['ITM_ID'])
    order = []
    for m in meta:
        if m.get('OBJ_ID') and m['OBJ_ID'] != 'ITEM' and m['OBJ_ID'] not in order:
            order.append(m['OBJ_ID'])
    extra = {'newEstPrdCnt': '2'}
    for i, oid in enumerate(order[:8]):
        extra['objL%d' % (i + 1)] = rcode + '+' if oid == robj else 'ALL'
    itm = [m for m in meta if m.get('OBJ_ID') == 'ITEM' and '총' in str(m.get('ITM_NM', ''))]
    if itm:
        extra['itmId'] = str(itm[0]['ITM_ID']) + '+'
    rows = _kosis_rows('DT_1B04006', extra, 'age_1y')
    by = {}
    for r in rows:
        if itm and r.get('ITM_ID') != str(itm[0]['ITM_ID']):
            continue
        lab = ''
        for k in ('C2_NM', 'C3_NM', 'C4_NM'):
            if _re.search(r'\d+\s*세', str(r.get(k, ''))):
                lab = str(r.get(k)).strip()
                break
        m1 = _re.match(r'^(\d+)\s*세$', lab)
        m2 = _OVER.search(lab)
        v = to_num(r.get('DT'))
        if v is None or not (m1 or m2):
            continue  # 1세 칸과 'N세 이상'만(합계·묶음 제외)
        by.setdefault(r.get('PRD_DE'), {})[int((m1 or m2).group(1))] = v
    if not by:
        raise RuntimeError('1세별 응답이 비었음')
    out = {}
    for pd, ages in by.items():
        out[pd] = {'youth': round(sum(v for k, v in ages.items() if 19 <= k <= 34)),
                   'elderly': round(sum(v for k, v in ages.items() if k >= 65)), 'total': round(sum(ages.values()))}
    ym = max(out)
    pv = max([p for p in out if p != ym] or [None])
    return {'ym': ym, 'prev_ym': pv, 'cur': out[ym], 'prev': out.get(pv)}


def age_mois(S, C):
    src = S['sources']['age']['mois']
    rows = _call(src, {}, 'age_mois')
    f = src['fields']
    by = {}
    for r in rows:
        sido = str(pick(r, f['sido_name']) or '')
        if sido and '강원' not in sido:
            continue
        name = match_region(pick(r, f['sgg_name']), C['regions'])
        if not name:
            continue
        acc = by.setdefault(name, {})
        for k, v in r.items():
            m = _ONE.match(str(k).replace(' ', ''))
            n = to_num(v)
            if n is None:
                continue
            if m:
                a = int(m.group(1))
            elif str(k).startswith('100세이상'):
                a = 100
            else:
                continue
            acc[a] = acc.get(a, 0) + n
    out = {}
    for name, acc in by.items():
        out[name] = [(a, a if a < 100 else None, n) for a, n in acc.items()]
    return out, None


def age(S, C, ym=None):
    """생산연령(15~64)·고령(65+) 비율. 정확한 연령 경계로만 계산하고, 추정은 하지 않습니다."""
    cfg = S['sources']['age']
    order = [cfg.get('mode', 'kosis')] + [m for m in ('kosis', 'mois') if m != cfg.get('mode', 'kosis')]
    errors = []
    for mode in order:
        try:
            by, basis = (age_kosis if mode == 'kosis' else age_mois)(S, C)
            if len(by) < 15:
                raise RuntimeError('시·군을 %d곳만 찾음' % len(by))
            res = {}
            for name, groups in by.items():
                total, w, e = _ratios(groups)
                bands = {}
                for lo, hi, n in _disjoint(groups):
                    b = str(min(lo // 10 * 10, 100))
                    bands[b] = bands.get(b, 0) + n
                res[name] = {'total': total, 'working_age': w, 'elderly': e, 'bands': bands}
            return res, basis, mode
        except Exception as e:  # noqa: BLE001
            errors.append('%s: %s' % (mode, e))
    raise RuntimeError(' / '.join(errors))


# ---------------------------------------------------------------- 재정자립도 (당초·최종)
AMOUNTS = {}  # 예산 규모·자체수입(원): {'finance'|'finance_final': {연도: {시군: {...}}}}


def finance_years(S, C, key='finance'):
    """{연도: {시군: 값}} 전체를 돌려줍니다."""
    src = S['sources'][key]
    if not src.get('url'):
        raise RuntimeError('%s 요청 주소가 settings.json에 아직 없습니다' % key)
    code = src['url'].rstrip('/').rsplit('/', 1)[-1]
    mdir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'manual')
    files = sorted(fn for fn in (os.listdir(mdir) if os.path.isdir(mdir) else [])
                   if fn.startswith('lofin_%s' % code) and fn.endswith('.json'))
    # 회계연도(fyr)가 필수 → 해마다 따로 받음(지방재정365는 해외 접속이 막혀 서울 중계로). 못 받은 해는 저장 파일로 채움
    y0 = now().year
    years = [y0 + 1, y0, y0 - 1, y0 - 2] if key == 'finance' else [y0, y0 - 1, y0 - 2]
    rows, got, errs = [], set(), []
    for y in years:
        try:
            rr = [r for r in _call(src, {'fyr': str(y)}, '%s_%s' % (key, y)) if r.get('fyr')]
            if rr:
                rows += rr
                got.add(str(y))
        except Exception as e:  # noqa: BLE001
            errs.append('%s %s' % (y, str(e)[:80]))
    if errs and not got:
        log('%s API 실패(%s) → 저장 파일 사용' % (key, '; '.join(errs[:2])))
    for fn in files:
        with open(os.path.join(mdir, fn), encoding='utf-8') as fp:
            rows += [r for r in find_items(json.load(fp)) if str(r.get('fyr') or '')[:4] not in got]
    if not rows:
        raise RuntimeError('; '.join(errs) or '자료 없음')
    f = src['fields']
    by = {}
    for r in rows or []:
        sido = pick(r, f.get('sido_name', []))
        if sido and '강원' not in str(sido):
            continue
        name = match_region(pick(r, f['region_name']), C['regions'])
        v = to_num(pick(r, f['fin_indep']))
        y = pick(r, f['year'])
        if name and v is not None and y:
            by.setdefault(str(y)[:4], {})[name] = v
            bud, own = to_num(r.get('pfa_amt2')), to_num(r.get('pfa_amt3'))
            if bud:
                AMOUNTS.setdefault(key, {}).setdefault(str(y)[:4], {})[name] = {'budget': bud, 'own': own}
    by = {y: d for y, d in by.items() if len(d) >= 15}
    if not by:
        raise RuntimeError('%s 응답에서 강원 시·군 값을 찾지 못함' % key)
    return by


def budget_accounts(S, C):
    """지방재정365 세입예산(ARBGT, 통합회계 당초): {연도: {시군: {total, general, enterprise, other, fund}}} — 단위 백만원."""
    src = S['sources']['budget_accounts']
    y0 = now().year
    out = {}
    for y in (y0 + 1, y0, y0 - 1):
        try:
            rows = [r for r in _call(src, {'fyr': str(y)}, 'budget_accounts_%s' % y) if r.get('fyr')]
        except Exception as e:  # noqa: BLE001
            log('세입예산 %s 실패 %s' % (y, str(e)[:100]))
            continue
        d = {}
        for r in rows:
            if '강원' not in str(r.get('wa_laf_hg_nm', '')):
                continue
            name = match_region(r.get('laf_hg_nm'), C['regions'])
            if not name:
                continue
            m = lambda k: round((to_num(r.get(k)) or 0) / 1e6)
            d[name] = {'total': m('pfa_amt1'), 'general': m('pfa_amt2'), 'enterprise': m('pfa_amt3'), 'other': m('pfa_amt4'), 'fund': m('pfa_amt5')}
        if len(d) >= 15:
            out[str(y)] = d
    return out


def finance(S, C):
    """순위용: 가장 최근 연도의 당초 재정자립도. API가 안 되면 manual/fin_indep.csv."""
    manual, basis = read_manual('fin_indep')
    try:
        by = finance_years(S, C, 'finance')
        y = max(by)
        return {'values': by[y], 'basis': '%s년 당초예산' % y, 'from': 'api', 'by_year': by}
    except Exception as e:  # noqa: BLE001
        if manual:
            log('재정 API 대신 수기 입력값을 씁니다(%s)' % e)
            return {'values': manual, 'basis': basis or '수기 입력', 'from': 'manual', 'by_year': {}}
        raise


# ---------------------------------------------------------------- 자동차 등록(국토교통부, KOSIS 116/DT_MLTM_5498, 월)
CAR_TBL, CAR_GW = 'DT_MLTM_5498', '13102873443A.0011'
CAR_KIND = {'승용': 'passenger', '승합': 'van', '화물': 'truck', '특수': 'special', '총계': 'total'}
CAR_USE = {'T1': 'gov', 'T2': 'own', 'T3': 'biz', 'T4': 'all'}


def vehicles(S, C):
    """강원 시·군 자동차 등록대수: 최근 13개월(차종×용도) + 동해 37개월 총계 추이."""
    base = {'orgId': '116', 'objL1': CAR_GW + '+', 'objL2': 'ALL', 'objL3': 'ALL', 'itmId': 'ALL'}
    rows = _kosis_rows(CAR_TBL, dict(base, newEstPrdCnt='2'), 'cars')
    last = max((str(r.get('PRD_DE')) for r in rows), default=None)
    if last:
        ya = ym_shift(last, -12)
        try:
            rows += _kosis_rows(CAR_TBL, dict(base, startPrdDe=ya, endPrdDe=ya), 'cars_year')
        except Exception as e:  # noqa: BLE001
            log('자동차 1년 전 실패: %s' % e)
    by = {}
    me_code = None
    for r in rows:
        name = match_region(str(r.get('C2_NM', '')).strip(), C['regions'])
        kind = CAR_KIND.get(str(r.get('C3_NM', '')).strip())
        use = CAR_USE.get(str(r.get('ITM_ID', ''))[-2:])
        v = to_num(r.get('DT'))
        if not name or not kind or not use or v is None:
            continue
        if name == C['me']:
            me_code = r.get('C2')
        ym = str(r.get('PRD_DE'))
        by.setdefault(ym, {}).setdefault(name, {}).setdefault(kind, {})[use] = v
    if not by:
        raise RuntimeError('자동차 등록 응답에서 강원 시·군을 찾지 못함')
    yms = sorted(by)
    ym = yms[-1]
    if len(by[ym]) < 15:
        raise RuntimeError('자동차 등록 %s: 시·군 %d곳만 있음' % (ym, len(by[ym])))
    pm, ya = ym_shift(ym, -1), ym_shift(ym, -12)
    res = {'ym': ym, 'prev_ym': pm, 'year_ym': ya, 'regions': by[ym],
           'prev': {k: v.get('total', {}).get('all') for k, v in by.get(pm, {}).items()},
           'year': {k: v.get('total', {}).get('all') for k, v in by.get(ya, {}).items()}}
    if me_code:
        try:
            tr = _kosis_rows(CAR_TBL, {'orgId': '116', 'objL1': CAR_GW + '+', 'objL2': me_code + '+', 'objL3': 'ALL', 'itmId': '13103873443T4+', 'newEstPrdCnt': '37'}, 'cars_trend')
            t = {}
            for r in tr:
                kind = CAR_KIND.get(str(r.get('C3_NM', '')).strip())
                if kind:
                    t.setdefault(str(r.get('PRD_DE')), {})[kind] = to_num(r.get('DT'))
            res['trend'] = [[k, t[k]] for k in sorted(t)]
        except Exception as e:  # noqa: BLE001
            log('자동차 추이 실패: %s' % e)
    return res


# ---------------------------------------------------------------- 교통안전(KOSIS): 교통사고·교통단속·도로·운수업체
SIDO_NAMES = ('서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기', '강원', '충청', '충북', '충남', '전라', '전북', '전남', '경상', '경북', '경남', '제주')


def _gw_rows(rows, name_key, code_key):
    """시·도 머리행 다음에 오는 시·군 행 가운데 강원 것만 고릅니다(고성군처럼 이름이 겹치는 경우 대비)."""
    out, in_gw = [], False
    for r in sorted(rows, key=lambda x: str(x.get(code_key))):
        nm = str(r.get(name_key, '')).strip()
        if nm.startswith(SIDO_NAMES) and (nm.endswith('도') or nm.endswith('시') and ('특별' in nm or '광역' in nm)):
            in_gw = nm.startswith('강원')
            continue
        if in_gw:
            out.append(r)
    return out


def traffic_safety(S, C):
    res = {}
    # 1) 교통사고(행안부, 시군구, 연)
    try:
        rows = _kosis_rows('DT_110001_A046', {'orgId': '110', 'objL1': 'ALL', 'objL2': 'ALL', 'itmId': 'ALL', 'newEstPrdCnt': '1'}, 'acc')
        acc = {}
        for r in _gw_rows(rows, 'C1_NM', 'C1'):
            name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
            if name:
                acc.setdefault(name, {})[str(r.get('C2'))] = to_num(r.get('DT'))
        if len(acc) >= 15:
            res['acc'] = {'year': str(rows[0].get('PRD_DE')), 'regions': acc}
        else:
            log('교통사고: 강원 %d곳만 찾음' % len(acc))
    except Exception as e:  # noqa: BLE001
        log('교통사고 실패: %s' % e)
    # 2) 교통단속 위반(강원 경찰서별, 연)
    try:
        rows = _kosis_rows('DT_211002_P029', {'orgId': '211', 'objL1': 'ALL', 'objL2': 'ALL', 'itmId': 'ALL', 'newEstPrdCnt': '1'}, 'enf')
        enf = {}
        for r in rows:
            st = str(r.get('C1_NM', '')).replace('경찰서', '').strip()
            name = match_region(st, C['regions'])
            v = to_num(r.get('DT'))
            if name and v is not None:
                enf.setdefault(name, {})[str(r.get('C2_NM', '')).strip()] = v
        if enf:
            res['enf'] = {'year': str(rows[0].get('PRD_DE')), 'regions': enf}
    except Exception as e:  # noqa: BLE001
        log('교통단속 실패: %s' % e)
    # 3) 도로(강원 시군, 연): 도로종류 × 시군 × 항목
    try:
        rows = _kosis_rows('DT_211002_I011', {'orgId': '211', 'objL1': 'ALL', 'objL2': 'ALL', 'objL3': 'ALL', 'itmId': 'T001', 'newEstPrdCnt': '1'}, 'road')
        road = {}
        for r in rows:
            a, b = str(r.get('C1_NM', '')).strip(), str(r.get('C2_NM', '')).strip()
            reg, kind = (a, b) if match_region(a, C['regions']) else (b, a)
            name = match_region(reg, C['regions'])
            if not name or reg.endswith('군') and name in ('춘천', '원주', '삼척'):  # 옛 춘천군·원주군·삼척군 제외
                continue
            v = to_num(r.get('DT'))
            if v is not None:
                road.setdefault(name, {}).setdefault(kind, {})[str(r.get('C3_NM') or r.get('ITM_NM', '')).strip()] = v
        if road:
            res['road'] = {'year': str(rows[0].get('PRD_DE')), 'regions': road}
    except Exception as e:  # noqa: BLE001
        log('도로 실패: %s' % e)
    # 4) 운수업 사업체수(통계청, 시군구, 연)
    try:
        rows = _kosis_rows('DT_1YL5902', {'orgId': '101', 'objL1': 'ALL', 'itmId': 'T10', 'newEstPrdCnt': '1'}, 'transport_biz')
        gw = [r for r in rows if str(r.get('C1', '')).startswith(('32', '51')) and len(str(r.get('C1', ''))) == 5]
        biz = {}
        for r in gw:
            name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
            if name:
                biz[name] = to_num(r.get('DT'))
        if len(biz) >= 15:
            res['biz'] = {'year': str(rows[0].get('PRD_DE')), 'regions': biz}
        else:
            log('운수업: 강원 %d곳만 찾음' % len(biz))
    except Exception as e:  # noqa: BLE001
        log('운수업 실패: %s' % e)
    if not res:
        raise RuntimeError('교통안전 통계를 하나도 받지 못함')
    return res


ECO_TBL = {'active': ('DT_133N_A9811', '15133JYB0A'), 'new': ('DT_133001N_9822', 'A04'), 'closed': ('DT_133001N_9816', 'A04')}
ECO_KIND = {'총계': 'total', '법인': 'corp', '개인사업자': 'indiv', '일반사업자': 'general', '간이사업자': 'simple', '면세사업자': 'exempt'}


def economy(S, C, years=5):
    """국세청(KOSIS) 시·군·구 가동·신규·폐업 사업자(연): 강원 18개 시·군, 최근 years년."""
    res = {}
    for key, (tbl, gw) in ECO_TBL.items():
        rows = _kosis_rows(tbl, {'orgId': '133', 'prdSe': 'Y', 'objL1': 'ALL', 'objL2': 'ALL', 'itmId': 'ALL', 'newEstPrdCnt': str(years)}, 'eco_' + key)
        by = {}
        for r in rows:
            code = str(r.get('C1', ''))
            if not code.startswith(gw) or code == gw:
                continue
            name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
            kind = ECO_KIND.get(str(r.get('C2_NM', '')).strip())
            v = to_num(r.get('DT'))
            if name and kind and v is not None:
                by.setdefault(str(r.get('PRD_DE')), {}).setdefault(name, {})[kind] = v
        if not by:
            raise RuntimeError('%s: 강원 시·군 자료 없음' % tbl)
        res[key] = by
    yrs = sorted(set(res['active']) & set(res['new']) & set(res['closed']))
    return {'at': now().strftime('%Y-%m-%d'), 'years': yrs, 'year': yrs[-1] if yrs else None, 'active': res['active'], 'new': res['new'], 'closed': res['closed']}


def _gw5(rows, key='C1'):
    """시군구 코드 5자리(32xxx)인 강원 행만."""
    return [r for r in rows if str(r.get(key, '')).startswith('32') and len(str(r.get(key, ''))) == 5]


def economy_industry(S, C):
    """통계청 기업생멸행정통계: 강원 시·군 산업대분류별 활동·신생·소멸 기업 수(최근 2년)."""
    rows = _kosis_rows('DT_6BD1132', {'orgId': '101', 'prdSe': 'Y', 'objL1': 'ALL', 'objL2': 'ALL', 'itmId': 'T01+T02+T03+', 'newEstPrdCnt': '1'}, 'eco_ind')
    last = max((str(r.get('PRD_DE')) for r in rows), default=None)
    if last:
        try:
            p = str(int(last) - 1)
            rows += _kosis_rows('DT_6BD1132', {'orgId': '101', 'prdSe': 'Y', 'objL1': 'ALL', 'objL2': 'ALL', 'itmId': 'T01+T02+T03+', 'startPrdDe': p, 'endPrdDe': p}, 'eco_ind_prev')
        except Exception as e:  # noqa: BLE001
            log('업종 전년 실패: %s' % e)
    by = {}
    K = {'T01': 'active', 'T02': 'born', 'T03': 'died'}
    for r in _gw5(rows):
        name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
        ind_ = str(r.get('C2_NM', '')).strip()
        v = to_num(r.get('DT'))
        k = K.get(str(r.get('ITM_ID')))
        if name and k and v is not None:
            by.setdefault(str(r.get('PRD_DE')), {}).setdefault(name, {}).setdefault(ind_, {})[k] = v
    if not by:
        raise RuntimeError('업종별 기업 자료 없음')
    return {'at': now().strftime('%Y-%m-%d'), 'year': max(by), 'years': sorted(by), 'data': by}


def social(S, C):
    """복지: 사회복지시설(행안부), 기초수급자·등록장애인 비율(행안부), 등록장애인 정도·성별(복지부), 노인여가복지시설(통계청)."""
    res = {'at': now().strftime('%Y-%m-%d')}
    # 1) 사회복지시설 수·생활인원
    rows = _kosis_rows('DT_110001_A043', {'orgId': '110', 'prdSe': 'Y', 'objL1': 'ALL', 'objL2': 'ALL', 'itmId': 'ALL', 'newEstPrdCnt': '1'}, 'soc_fac')
    F = {}
    cur = None
    for r in _gw_rows(rows, 'C1_NM', 'C1'):
        name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
        v = to_num(r.get('DT'))
        if name and v is not None:
            F.setdefault(name, {})[str(r.get('C2'))] = v
            res['fac_year'] = str(r.get('PRD_DE'))
    FK = {'B002': 'total', 'B003': 'residents', 'B005': '아동', 'B008': '노인', 'B011': '장애인', 'B014': '한부모가족', 'B017': '정신요양', 'B020': '노숙인',
          'B006': '아동_인원', 'B009': '노인_인원', 'B012': '장애인_인원', 'B015': '한부모가족_인원', 'B018': '정신요양_인원', 'B021': '노숙인_인원'}
    res['facilities'] = {n: {FK[k]: v for k, v in d.items() if k in FK} for n, d in F.items()}
    # 2) 기초생활보장 수급자·등록장애인 수·비율
    rows = _kosis_rows('DT_110001_A045', {'orgId': '110', 'prdSe': 'Y', 'objL1': 'ALL', 'objL2': 'ALL', 'itmId': 'ALL', 'newEstPrdCnt': '1'}, 'soc_rcp')
    RK = {'H002': 'recipients', 'H003': 'recipients_rate', 'H005': 'disabled', 'H006': 'disabled_rate', 'H007': 'pop'}
    R = {}
    for r in _gw_rows(rows, 'C1_NM', 'C1'):
        name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
        k = RK.get(str(r.get('C2')))
        v = to_num(r.get('DT'))
        if name and k and v is not None:
            R.setdefault(name, {})[k] = v
            res['rcp_year'] = str(r.get('PRD_DE'))
    res['recipients'] = R
    # 3) 등록장애인 장애정도·성별(복지부, 더 최신)
    try:
        rows = _kosis_rows('DT_11761_N009', {'orgId': '117', 'prdSe': 'Y', 'objL1': 'ALL', 'objL2': 'ALL', 'objL3': 'ALL', 'itmId': 'ALL', 'newEstPrdCnt': '1'}, 'soc_dis')
        Dd = {}
        for r in _gw5(rows):
            name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
            v = to_num(r.get('DT'))
            if name and v is not None:
                Dd.setdefault(name, {})['%s_%s' % (r.get('C2'), r.get('C3'))] = v
                res['dis_year'] = str(r.get('PRD_DE'))
        res['disabled'] = {n: {'total': d.get('TT_T001'), 'severe': d.get('01_T001'), 'mild': d.get('02_T001'), 'male': d.get('TT_T002'), 'female': d.get('TT_T003')} for n, d in Dd.items()}
    except Exception as e:  # noqa: BLE001
        log('등록장애인 실패: %s' % e)
    # 4) 노인여가복지시설
    try:
        rows = _kosis_rows('DT_1YL20961', {'orgId': '101', 'prdSe': 'Y', 'objL1': 'ALL', 'itmId': 'ALL', 'newEstPrdCnt': '1'}, 'soc_old')
        O = {}
        for r in _gw5(rows):
            name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
            v = to_num(r.get('DT'))
            k = {'T10': 'per1000', 'T001': 'facilities', 'T002': 'pop60'}.get(str(r.get('ITM_ID')))
            if name and k and v is not None:
                O.setdefault(name, {})[k] = v
                res['old_year'] = str(r.get('PRD_DE'))
        res['elderly'] = O
    except Exception as e:  # noqa: BLE001
        log('노인여가복지시설 실패: %s' % e)
    # 5) 장기요양기관(건강보험공단): 계·재가·노인의료복지시설, 기관수·정원
    try:
        rows = _kosis_rows('DT_35006_N021', {'orgId': '350', 'prdSe': 'Y', 'objL1': 'ALL', 'objL2': '001+002+003+', 'itmId': '002+003+', 'newEstPrdCnt': '1'}, 'soc_ltc')
        LT = {}
        for r in rows:
            code = str(r.get('C1', ''))
            if not code.startswith('15350AC400I1') or code == '15350AC400I1':
                continue
            name = match_region(str(r.get('C1_NM', '')).strip(), C['regions'])
            v = to_num(r.get('DT'))
            if name and v is not None:
                k = {'001': 'all', '002': 'home', '003': 'facility'}.get(str(r.get('C2')), str(r.get('C2')))
                LT.setdefault(name, {})[k + ('_n' if str(r.get('ITM_ID')) == '002' else '_cap')] = v
                res['ltc_year'] = str(r.get('PRD_DE'))
        res['ltc'] = LT
    except Exception as e:  # noqa: BLE001
        log('장기요양기관 실패: %s' % e)
    if not res['facilities'] and not R:
        raise RuntimeError('복지 자료 없음')
    return res


def employment(S, C):
    """지역별고용조사(반기): 강원 시·군 취업자·고용률(전체, 15~64세, 15~29세), 최근 4개 반기."""
    rows = _kosis_rows('DT_1ES3A03_A01S', {'orgId': '101', 'prdSe': 'H', 'objL1': 'ALL', 'objL2': '000+060+010+', 'itmId': 'T00+T12+', 'newEstPrdCnt': '4'}, 'emp')
    by = {}
    AG = {'000': 'all', '060': '1564', '010': '1529'}
    for r in rows:
        code = str(r.get('C1', ''))
        if not (code.startswith('32') and len(code) == 4):
            continue
        name = match_region(str(r.get('C1_NM', '')).strip().split()[-1], C['regions'])
        ag = AG.get(str(r.get('C2')))
        v = to_num(r.get('DT'))
        if not name or not ag or v is None:
            continue
        k = ('emp_' if str(r.get('ITM_ID')) == 'T00' else 'rate_') + ag
        by.setdefault(str(r.get('PRD_DE')), {}).setdefault(name, {})[k] = v
    if not by:
        raise RuntimeError('고용 자료 없음')
    ps = sorted(by)
    return {'at': now().strftime('%Y-%m-%d'), 'period': ps[-1], 'periods': ps, 'data': by}


BOKJIRO = 'https://www.bokjiro.go.kr/ssis-tbu/twatga/sociGuaStat/'
BJ_SETS = {  # 키: (datsNo, datsClNo, datTbl, 분류열, 값열)
    'disabled': (22, 1004, 'TIP_DPWL_DSRT_DSTP_DSPSN_STN', 'DSDGR_NM', 'REG_DSPSN_NT'),
    'basic': (1, 1001, 'TIP_NBLG_PNR_STN', 'PNR_DNM', 'PNR_NT'),
    'basic_hh': (1, 1001, 'TIP_NBLG_PNR_STN', 'PNR_DNM', 'SFML_NT'),
    'pension': (56, 1007, 'TIP_BSPN_TRGT_SPDM_STN', 'SEX_NM', 'PNR_NT'),
    'facility': (62, 1008, 'TIP_WLFCL_TYP_DIV_FACL_STN', 'WLFCL_TNM', 'WLFCL_NT'),
    'single': (16, 1003, 'TIP_OPRN_FAM_FAM_TYP_SPDM_STN', 'OPRN_FAM_TNM', 'PNR_NT'),
    'medaid': (59, 1002, 'TIP_MDSL_CLSF_PNR_STN', 'MDSL_CLSF_NM', 'PNR_NT'),
}


def _bj_post(path, body, ref):
    import urllib.request as _ur
    import time as _t
    last = None
    for i in range(3):
        try:
            rq = _ur.Request(BOKJIRO + path, data=urllib.parse.urlencode(body).encode(), headers={
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8', 'User-Agent': 'Mozilla/5.0', 'Referer': ref})
            with _ur.urlopen(rq, timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:  # noqa: BLE001
            last = e
            _t.sleep(2 + i * 3)
    raise RuntimeError('복지로 호출 실패 %s: %s' % (path, last))


def _bj_query(key, ym, sgg):
    n, cl, tbl, dim, mea = BJ_SETS[key]
    ref = BOKJIRO + 'SociGuaStatDetailIframe.do?datsNo=%d&datsClNo=%d&datsClCrit=WS' % (n, cl)
    body = {'datsClCrit': 'WS', 'datsClNo': cl, 'datsNo': n, 'datTbl': tbl, 'radioType': '1', 'statYm': ym, 'statYy': ym[:4], 'statMm': ym[4:],
            'selbox': '해당월', 'statCtprvCd': '51', 'statSggCd': sgg, 'meaCol': mea, 'chartType': 'bar', 'spdmRtYN': 'N',
            'dimCols': '%s AS DIMCOL0' % dim, 'grpCol0': dim, 'DIMCOL0': dim, 'ordCol0': dim + '_ORD0'}
    d = _bj_post('selectChartData.do', body, ref)
    if not isinstance(d, dict) or 'chartData' not in d:
        raise RuntimeError('복지로 %s 응답 오류: %s' % (key, str(d)[:200]))
    return {str(r.get('DIMCOL0', '')).strip(): to_num(r.get('meaCol')) for r in d['chartData']}


def bokjiro(C):
    """복지로 복지통계(사회보장정보시스템 행복이음, 월별): 강원 18개 시·군 최신 월 + 동해 전년 같은 달."""
    n, cl, tbl, _, _ = BJ_SETS['disabled']
    yms = _bj_post('selectParamStatYm.do', {'datsClCrit': 'WS', 'datsClNo': cl, 'datsNo': n, 'datTbl': tbl},
                   BOKJIRO + 'SociGuaStatDetailIframe.do?datsNo=22&datsClNo=1041&datsClCrit=WS')
    ym = str(((yms or {}).get('paramStatYm') or [{}])[0].get('statYm') or '')
    if len(ym) != 6:
        raise RuntimeError('복지로 최신 연월을 찾지 못함')
    out, errs = {}, []
    import time as _t
    for reg in C['regions']:
        sgg = reg.get('stdg')
        if not sgg:
            continue
        d = {}
        for key in BJ_SETS:
            try:
                d[key] = _bj_query(key, ym, sgg)
            except Exception as e:  # noqa: BLE001
                errs.append('%s %s' % (reg['name'], key))
            _t.sleep(0.2)
        out[reg['name']] = d
    me = [r for r in C['regions'] if r['name'] == C['me']][0]
    prev = {}
    py = ym_shift(ym, -12)
    for key in ('disabled', 'basic', 'pension', 'facility'):
        try:
            prev[key] = _bj_query(key, py, me['stdg'])
        except Exception as e:  # noqa: BLE001
            errs.append('prev %s' % key)
    if not any(v.get('basic') for v in out.values()):
        raise RuntimeError('복지로 자료 없음 (%s)' % ', '.join(errs[:5]))
    if errs:
        log('복지로 일부 실패: %s' % ', '.join(errs[:10]))
    return {'at': now().strftime('%Y-%m-%d'), 'ym': ym, 'prev_ym': py, 'regions': out, 'prev': prev}


TASIS_BC = ['00', '01', '02', '03', '04', '05', '06', '07', '08', '09', '10', '11', '12', '13', '14']
TASIS_BC_NM = {'00': '전체', '01': '농·임·어업', '02': '광업', '03': '제조업', '04': '전기·가스·수도업', '05': '도매업', '06': '소매업', '07': '부동산매매업',
               '08': '건설업', '09': '음식업', '10': '숙박업', '11': '운수·창고·통신업', '12': '부동산임대업', '13': '대리·중개·도급업', '14': '서비스업(기타포함)'}


def _tasis_map(ym, bc):
    import urllib.request as _ur
    bd = json.dumps({'dc_search': {'STT_OFR_TBL_NM': 'TTQSNAI01T082143', 'STT_PBL_YR': ym[:4], 'STT_PBL_MM': ym[4:], 'SCH_TFB_BC_CL': 'BC', 'SCH_CLUS_CL': 'sex',
                                   'SCH_TFB_BC_CD': bc, 'SCH_TFB_BC_NM': '', 'SCH_SIDO_CD': '51', 'SCH_SIDO_NM': '강원특별자치도', 'SCH_SGG_CD': '00000', 'SCH_SGG_NM': '전체'}}, ensure_ascii=False).encode()
    last = None
    for i in range(3):
        try:
            rq = _ur.Request('https://tasis.nts.go.kr/wqAction.do?actionId=ATWEPFFA001R04', data=bd, headers={
                'Content-Type': 'application/json; charset=UTF-8', 'User-Agent': 'Mozilla/5.0', 'Referer': 'https://tasis.nts.go.kr/websquare/websquare.html?w2xPath=/cm/index.xml'})
            with _ur.urlopen(rq, timeout=30) as r:
                j = json.loads(r.read().decode('utf-8'))
            return {str(x.get('LABEL', '')).strip(): to_num(x.get('VAL')) for x in (j.get('dc_mapDataList') or [])}
        except Exception as e:  # noqa: BLE001
            last = e
            __import__('time').sleep(2 + 3 * i)
    raise RuntimeError('국세통계포털 호출 실패 %s %s: %s' % (ym, bc, last))


def tasis(C):
    """국세통계포털 우리동네가게(월별 공개): 강원 18개 시·군 14개 업태 가동사업자 — 최신 월·전월·전년 같은 달 + 13개월 추이."""
    ym = None
    t = now().strftime('%Y%m')
    for k in range(1, 6):
        c = ym_shift(t, -k)
        if _tasis_map(c, '00'):
            ym = c
            break
    if not ym:
        raise RuntimeError('국세통계포털 최신 월을 찾지 못함')

    def grab(m):
        out = {}
        for bc in TASIS_BC:
            vals = _tasis_map(m, bc)
            for lab, v in vals.items():
                name = match_region(lab, C['regions'])
                if name and v is not None:
                    out.setdefault(name, {})[bc] = v
        return out
    cur, pm, py = grab(ym), grab(ym_shift(ym, -1)), grab(ym_shift(ym, -12))
    ye = str(int(ym[:4]) - 1) + '12'
    pye = py if ye == ym_shift(ym, -12) else grab(ye)
    trend = []
    for k in range(12, -1, -1):
        m = ym_shift(ym, -k)
        try:
            v = _tasis_map(m, '00')
            trend.append([m, {match_region(a, C['regions']): b for a, b in v.items() if match_region(a, C['regions'])}])
        except Exception as e:  # noqa: BLE001
            log('국세통계 추이 %s 실패: %s' % (m, e))
    # 존속연수 '6개월 미만' 가동 사업자(최근 6개월 안에 새로 연 곳 중 지금도 영업 중) — 시·군별
    young = {}
    import urllib.request as _ur
    for reg in C['regions']:
        try:
            bd = json.dumps({'dc_search': {'STT_OFR_TBL_NM': 'TTQSNAI01T082145', 'STT_PBL_YR': ym[:4], 'STT_PBL_MM': ym[4:], 'SCH_TFB_BC_CL': 'BC', 'SCH_CLUS_CL': 'ascdYrcnt',
                                           'SCH_TFB_BC_CD': '00', 'SCH_TFB_BC_NM': '', 'SCH_SIDO_CD': '51', 'SCH_SIDO_NM': '', 'SCH_SGG_CD': reg['sgg'], 'SCH_SGG_NM': ''}}, ensure_ascii=False).encode()
            rq = _ur.Request('https://tasis.nts.go.kr/wqAction.do?actionId=ATWEPFFA001R03', data=bd, headers={'Content-Type': 'application/json; charset=UTF-8', 'User-Agent': 'Mozilla/5.0', 'Referer': 'https://tasis.nts.go.kr/websquare/websquare.html?w2xPath=/cm/index.xml'})
            with _ur.urlopen(rq, timeout=30) as r:
                j = json.loads(r.read().decode('utf-8'))
            for blk in (j.get('detailJsonDataList') or []):
                for d in (blk.get('detailList') or []):
                    if str(d.get('BMAN_CD')) == '00' and str(d.get('CLUS_CL_CD')) == '01':
                        young[reg['name']] = {'cur': to_num(d.get('TMN_CNT')), 'prev_m': to_num(d.get('PVMN_CNT')), 'prev_y': to_num(d.get('PYR_SMMN_CNT'))}
        except Exception as e:  # noqa: BLE001
            log('국세통계 존속연수 %s 실패: %s' % (reg['name'], e))
    return {'at': now().strftime('%Y-%m-%d'), 'ym': ym, 'names': TASIS_BC_NM, 'cur': cur, 'prev_m': pm, 'prev_y': py, 'year_end': ye, 'prev_ye': pye, 'trend': trend, 'young': young}


LICENSE_SVCS = [('general_restaurants', '일반음식점'), ('rest_cafes', '휴게음식점'), ('bakeries', '제과점'), ('lodgings', '숙박업'), ('rural_homestays', '농어촌민박')]


def licenses(C, code='4211000', prev=None):
    """행정안전부 지방행정 인허가(공공데이터포털): 동해시 업종별 개업(인허가일)·폐업(폐업일) 월별 건수와 영업 중 업소 수, 최근 개업 업소."""
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
    res = {'at': now().strftime('%Y-%m-%d'), 'kinds': {}, 'recent': []}
    y0 = str(int(now().strftime('%Y')) - 1)
    import time as _t
    pk = (prev or {}).get('kinds') or {}
    res['stale'] = {}
    for svc, nm in LICENSE_SVCS:
        # 일반음식점은 기관 서버가 느려 100건씩 받으면 60초 넘김(504) → 실패하면 25건씩으로 줄여 다시, 그래도 안 되면 지난 값 유지
        rows, n, t0, failed = [], 100, _t.time(), None
        while len(rows) < 12000:
            page = len(rows) // n + 1
            try:
                t = http_get('https://apis.data.go.kr/1741000/%s/info' % svc, {'serviceKey': key, 'pageNo': str(page), 'numOfRows': str(n), 'returnType': 'json',
                                                                             'cond[OPN_ATMY_GRP_CD::EQ]': code}, tries=2 if n < 100 else 1, timeout=90)
            except Exception as e:  # noqa: BLE001
                if n == 100 and len(rows) % 25 == 0:
                    n = 25
                    continue
                failed = e
                break
            body = (json.loads(t).get('response') or {}).get('body') or {}
            items = (body.get('items') or {}).get('item') or []
            if isinstance(items, dict):
                items = [items]
            rows += items
            if not items or len(rows) >= int(body.get('totalCount') or 0):
                break
            if _t.time() - t0 > 600:
                failed = RuntimeError('10분 넘음')
                break
        if failed is not None:
            if nm in pk:
                res['kinds'][nm] = pk[nm]
                res['stale'][nm] = ((prev or {}).get('stale') or {}).get(nm) or (prev or {}).get('at') or ''   # 처음 실패하기 전 날짜를 그대로 둠
                res['recent'] += [x for x in ((prev or {}).get('recent') or []) if x[1] == nm]
                log('  인허가 %s 실패(%s) → 지난 값(%s) 유지' % (nm, str(failed)[:80], res['stale'][nm]))
                continue
            raise failed
        rows = [r for r in rows if str(r.get('OPN_ATMY_GRP_CD')) == code]
        op, cl, active = {}, {}, 0
        for r in rows:
            a = str(r.get('LCPMT_YMD') or '').replace('-', '')
            c = str(r.get('CLSBIZ_YMD') or '').replace('-', '')
            if a[:4] >= y0:
                op[a[:6]] = op.get(a[:6], 0) + 1
                if a >= now().strftime('%Y') + '0101':
                    res['recent'].append([a, nm, r.get('BPLC_NM'), r.get('SNTTN_BZSTAT_NM') or r.get('BZSTAT_SE_NM') or '', (r.get('ROAD_NM_ADDR') or r.get('LOTNO_ADDR') or '').replace('강원특별자치도 동해시 ', '')])
            if c[:4] >= y0:
                cl[c[:6]] = cl.get(c[:6], 0) + 1
            if str(r.get('SALS_STTS_CD')) == '01':
                active += 1
        res['kinds'][nm] = {'open': op, 'close': cl, 'active': active, 'total': len(rows)}
    res['recent'].sort(key=lambda x: x[0], reverse=True)
    res['recent'] = res['recent'][:20]
    if not any(v['total'] for v in res['kinds'].values()):
        raise RuntimeError('인허가 자료 없음')
    return res


WATER_TABLES = (  # (키, 기관, 표, 설명)
    ('sewer', '106', 'DT_106N_07_0100050', '하수도 보급현황(환경부 하수도통계)'),
    ('supply', '106', 'DT_106N_06_0100043', '상수도 보급현황(환경부 상수도통계)'),
    ('wops', '110', 'DT_110020_A006', '상수도 사업운영현황(지방공기업 경영정보)'),
    ('sops', '110', 'DT_110020_B006', '하수도 사업운영현황(지방공기업 경영정보)'),
    ('wfee', '110', 'DT_110020_A004', '상수도 업종별 요금현황(지방공기업 경영정보)'),
    ('wcost', '110', 'DT_110020_A005', '상수도 총괄원가(지방공기업 경영정보)'),
    ('sfee', '110', 'DT_110020_B004', '하수도 업종별 요금현황(지방공기업 경영정보)'),
)


def water(C):
    """상하수도: 강원 18개 시·군의 최근 3년 값(항목 이름 그대로). 표마다 실패해도 나머지는 받습니다."""
    out = {'at': now().strftime('%Y-%m-%d'), 'tables': {}, 'errors': {}}
    for key, org, tbl, desc in WATER_TABLES:
        try:
            meta = kosis_meta({'key_env': 'KOSIS_KEY', 'meta_url': 'https://kosis.kr/openapi/statisticsData.do', 'params': {'orgId': org, 'tblId': tbl}})
            od = {}
            for m in meta:
                od.setdefault(m.get('OBJ_ID'), []).append(m)
            objs = list(od.items())
            params = {'method': 'getList', 'format': 'json', 'jsonVD': 'Y', 'orgId': org, 'tblId': tbl, 'prdSe': 'Y', 'newEstPrdCnt': '3', 'itmId': 'ALL'}
            i = 0
            for oid, items in objs:
                if oid == 'ITEM':
                    continue
                i += 1
                gw = [x for x in items if str(x.get('ITM_NM', '')).strip().startswith('강원')]
                if gw and any('동해' in str(x.get('ITM_NM')) for x in items):
                    g = gw[0].get('ITM_ID')
                    kids = [x.get('ITM_ID') for x in items if x.get('UP_ITM_ID') == g and match_region(str(x.get('ITM_NM')), C['regions'])]
                    params['objL%d' % i] = '+'.join([g] + kids) + '+'
                else:
                    params['objL%d' % i] = 'ALL'
            src = {'key_env': 'KOSIS_KEY', 'key_param': 'apiKey', 'url': 'https://kosis.kr/openapi/Param/statisticsParameterData.do', 'params': params}
            rows = _call(src, {}, 'water_' + key)
            data, units = {}, {}
            for r in rows:
                nm = str(r.get('C1_NM', '')).strip()
                reg = '강원' if nm.startswith('강원') else match_region(nm, C['regions'])
                if not reg:
                    continue
                parts = [str(r.get(c, '')).strip() for c in ('C2_NM', 'C3_NM', 'C4_NM') if r.get(c)]
                ik = ' · '.join(parts) if parts else str(r.get('ITM_NM', '')).strip()
                if org == '110' and parts and r.get('ITM_NM') and len(objs) > 2:
                    ik = ik + ' · ' + str(r.get('ITM_NM')).strip()
                v = to_num(r.get('DT'))
                if v is None:
                    continue
                cell = data.setdefault(str(r.get('PRD_DE')), {}).setdefault(reg, {})
                k2 = ik
                n = 2
                while k2 in cell:   # 같은 이름(합계·면적 등)이 여러 번 나오면 #2, #3
                    k2 = '%s#%d' % (ik, n)
                    n += 1
                cell[k2] = v
                units[k2] = str(r.get('UNIT_NM', '') or '').strip()
            if not data:
                raise RuntimeError('응답이 비었음')
            out['tables'][key] = {'desc': desc, 'tbl': tbl, 'year': max(data), 'data': data, 'units': units}
        except Exception as e:  # noqa: BLE001
            out['errors'][key] = str(e)[:300]
    if not out['tables']:
        raise RuntimeError('상하수도 표를 하나도 받지 못함: %s' % out['errors'])
    return out


STORE_URL = 'https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInDong'


def stores(C, snap_path):
    """소상공인 상가(상권)정보: 강원 18개 시·군 가게 목록(분기마다 갱신).
    - 지금 영업 중인 가게 수·업종별 수
    - 올해 새로 등록된 가게(상가업소번호 7~12번째 자리 = 등록 연월)
    - 지난 분기 목록과 비교한 신규·폐업(분기가 바뀔 때 계산, 첫 수집은 기준만 저장)"""
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
    if not key:
        raise RuntimeError('DATA_GO_KR_KEY 없음')
    cur_ids, out, stdr = {}, {'at': now().strftime('%Y-%m-%d'), 'regions': {}}, None
    for r in C['regions']:
        ids, page, total = {}, 1, None
        while True:
            t = http_get(STORE_URL, {'serviceKey': key, 'divId': 'signguCd', 'key': r['sgg'], 'type': 'json', 'numOfRows': '1000', 'pageNo': str(page)}, tries=3, timeout=60)
            j = json.loads(t)
            hd, bd = j.get('header') or {}, j.get('body') or {}
            stdr = stdr or hd.get('stdrYm')
            total = int(bd.get('totalCount') or 0)
            for x in bd.get('items') or []:
                ids[str(x.get('bizesId'))] = str(x.get('indsLclsNm') or '').strip()
            if page * 1000 >= total or not bd.get('items'):
                break
            page += 1
        if not ids:
            continue
        y = (stdr or '')[:4]
        cat, new_cat, new_m = {}, {}, {}
        for i, c in ids.items():
            cat[c] = cat.get(c, 0) + 1
            ym = i[6:12]
            if ym[:4] == y:
                new_cat[c] = new_cat.get(c, 0) + 1
                new_m[ym] = new_m.get(ym, 0) + 1
        out['regions'][r['name']] = {'total': len(ids), 'cat': cat, 'new': sum(new_cat.values()), 'new_cat': new_cat, 'new_m': new_m}
        cur_ids[r['name']] = ids
    if not out['regions']:
        raise RuntimeError('상가 목록을 받지 못함')
    out['stdrYm'] = stdr
    # 지난 분기 목록과 비교
    prev = load_json(snap_path) if os.path.exists(snap_path) else None
    out['changes'] = (prev or {}).get('changes') or []
    if prev and prev.get('stdrYm') and prev.get('stdrYm') != stdr:
        ch = {'from': prev['stdrYm'], 'to': stdr, 'regions': {}}
        for name, ids in cur_ids.items():
            p = prev['ids'].get(name) or {}
            if not p:
                continue
            opened = [i for i in ids if i not in p]
            closed = [i for i in p if i not in ids]
            oc, cc = {}, {}
            for i in opened:
                oc[ids[i]] = oc.get(ids[i], 0) + 1
            for i in closed:
                cc[p[i]] = cc.get(p[i], 0) + 1
            ch['regions'][name] = {'open': len(opened), 'close': len(closed), 'open_cat': oc, 'close_cat': cc, 'prev_total': len(p)}
        out['changes'] = [c for c in out['changes'] if c.get('to') != stdr] + [ch]
        out['changes'] = out['changes'][-8:]
    if not any(c.get('to') == stdr for c in out['changes']):   # 직전 분기와 비교한 적 없음 → 공공데이터포털 '주기성 과거 데이터' 파일로 한 번 채움(2026-12-17)
        try:
            ch = _stores_file_change(stdr, cur_ids)
            if ch:
                out['changes'] = (out['changes'] + [ch])[-8:]
                log('  상가: 지난 분기 파일(%s)로 신규·폐업 계산' % ch['from'])
                save_json(snap_path, {'stdrYm': stdr, 'ids': cur_ids, 'changes': out['changes']})
        except Exception as e:  # noqa: BLE001
            log('  상가 지난 분기 파일 실패: %s' % str(e)[:120])
    if not prev or prev.get('stdrYm') != stdr:
        save_json(snap_path, {'stdrYm': stdr, 'ids': cur_ids, 'changes': out['changes']})
    return out


def _stores_file_change(stdr, cur_ids):
    """공공데이터포털 상가(상권)정보 '주기성 과거 데이터'에서 직전 분기 강원 파일을 받아 지금 목록과 비교.
    지난 분기에 있었는데 지금 없는 상가업소번호 = 폐업, 반대 = 신규."""
    import re as _r, urllib.request as _u, http.cookiejar as _cj, zipfile as _z, io as _io, csv as _csv, time as _t
    y, m = int(stdr[:4]), int(stdr[4:6]) - 3
    if m <= 0:
        y, m = y - 1, m + 12
    want = '%d%02d%02d' % (y, m, 30 if m in (6, 9) else 31)
    op = _u.build_opener(_u.HTTPCookieProcessor(_cj.CookieJar()))
    H = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.data.go.kr/data/15083033/fileData.do', 'X-Requested-With': 'XMLHttpRequest'}
    def go(u, data=None, t=90):
        for k in range(5):
            try:
                return op.open(_u.Request(u, data=urllib.parse.urlencode(data).encode() if data else None, headers=H), timeout=t).read()
            except Exception:  # noqa: BLE001
                if k == 4:
                    raise
                _t.sleep(20)
    h = go('https://www.data.go.kr/data/15083033/fileData.do').decode('utf-8', 'ignore')
    dp = _r.search(r'id="publicDataDetailPk"[^>]*value="(uddi:[0-9a-f-]+)"', h)
    hh = go('https://www.data.go.kr/tcs/dss/selectHistAndCsvData.do', {'publicDataPk': '15083033', 'publicDataDetailPk': dp.group(1) if dp else ''}).decode('utf-8', 'ignore')
    hit = None
    for mm in _r.finditer(r'data-public-pk="(uddi:[0-9a-f-]+)"\s+data-public-detail-sn="(\d+)"', hh):
        d = _r.search(r'_(\d{8})', hh[mm.end():mm.end() + 400])
        if d and d.group(1) == want:
            hit = (mm.group(1), mm.group(2))
            break
    if not hit:
        log('  상가: %s 파일 없음' % want)
        return None
    ph = go('https://www.data.go.kr/tcs/dss/selectDpkDetailInfo.do', {'publicDataDetailPk': hit[0], 'publicDataHistSn': hit[1]}).decode('utf-8', 'ignore')
    fd = _r.search(r"fn_fileDataDown\(([^)]*)\)", ph)
    a = [x.strip().strip("'\"") for x in fd.group(1).split(',')] if fd else []
    if len(a) < 4 or not a[2]:
        return None
    J = json.loads(go('https://www.data.go.kr/tcs/dss/selectFileDataDownload.do', {'publicDataPk': a[0], 'publicDataDetailPk': a[1], 'atchFileId': a[2], 'fileDetailSn': a[3], 'publicDataTyCode': 'PR0051'}))
    z = go('https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=%s&fileDetailSn=%s' % (J.get('atchFileId') or a[2], J.get('fileDetailSn') or a[3]), t=900)
    zf = _z.ZipFile(_io.BytesIO(z))
    old = {}
    for n in [x for x in zf.namelist() if '강원' in x and x.endswith('.csv')]:
        raw = zf.read(n)
        try:
            txt = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            txt = raw.decode('cp949', 'ignore')
        rd = _csv.reader(_io.StringIO(txt))
        hd = next(rd)
        ci, si, gi, li = hd.index('상가업소번호'), hd.index('시도명'), hd.index('시군구명'), hd.index('상권업종대분류명')
        for row in rd:
            if len(row) > gi and '강원' in row[si]:
                g = _r.sub(r'(시|군)$', '', row[gi].split()[0])
                old.setdefault(g, {})[row[ci]] = row[li].strip()
    ch = {'from': want[:6], 'to': stdr, 'src': 'file', 'regions': {}}
    for name, ids in cur_ids.items():
        p = old.get(name) or {}
        if not p:
            continue
        oc, cc = {}, {}
        for i in ids:
            if i not in p:
                oc[ids[i]] = oc.get(ids[i], 0) + 1
        for i in p:
            if i not in ids:
                cc[p[i]] = cc.get(p[i], 0) + 1
        ch['regions'][name] = {'open': sum(oc.values()), 'close': sum(cc.values()), 'open_cat': oc, 'close_cat': cc, 'prev_total': len(p)}
    return ch if ch['regions'] else None


ATTR_URL = 'https://apis.data.go.kr/B551940/TourismResourceStatsService/getPchrgTrrsrtVisitorList'


def attractions(C, cache=None, n_months=40):
    """한국문화관광연구원 관광자원통계(유료관광지 입장객): 강원 18개 시·군, 관광지별 월 입장객.
    지난달 것은 바뀌지 않으므로 받아 둔 달은 건너뛰고, 최근 4개월과 빈 달만 다시 받습니다."""
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
    if not key:
        raise RuntimeError('DATA_GO_KR_KEY 없음')
    months = dict((cache or {}).get('months') or {})
    names = {r['full']: r['name'] for r in C['regions']}
    cur = now().strftime('%Y%m')
    got, errs = 0, []
    for i in range(1, n_months + 1):
        ym = ym_shift(cur, -i)
        if ym in months and i > 4:
            continue
        try:
            rows, page = [], 1
            while True:
                t = http_get(ATTR_URL, {'serviceKey': key, 'YM': ym, 'SIDO': '강원특별자치도', 'numOfRows': '1000', 'pageNo': str(page), '_type': 'json'}, tries=2, timeout=40)
                bd = (json.loads(t).get('response') or {}).get('body') or {}
                it = (bd.get('items') or {}) if isinstance(bd.get('items'), dict) else {}
                it = it.get('item') or []
                it = it if isinstance(it, list) else [it]
                rows += it
                if page * 1000 >= int(bd.get('totalCount') or 0) or not it:
                    break
                page += 1
            m = {}
            for x in rows:
                g = names.get(str(x.get('gungu', '')).strip())
                v = to_num(x.get('csMvCnt'))
                if not g or v is None:
                    continue
                m.setdefault(g, {})[str(x.get('resNm', '')).strip()] = [int(v), int(to_num(x.get('csForCnt')) or 0)]
            if m:
                months[ym] = m
                got += 1
            elif ym in months and i <= 4:
                pass  # 최근 달이 잠시 비어도 받아 둔 값은 지킴
        except Exception as e:  # noqa: BLE001
            errs.append('%s %s' % (ym, str(e)[:120]))
    if not months:
        raise RuntimeError('관광지 입장객을 받지 못함: %s' % errs[:3])
    return {'at': now().strftime('%Y-%m-%d'), 'months': dict(sorted(months.items())), 'latest': max(months), 'errors': errs[:5]}


ASOS_URL = 'https://apis.data.go.kr/1360000/AsosDalyInfoService/getWthrDataList'
ASOS_STN = {'속초': '90', '철원': '95', '평창': '100', '춘천': '101', '강릉': '105', '동해': '106', '원주': '114',
            '영월': '121', '인제': '211', '홍천': '212', '태백': '216', '정선': '217'}


def _dkey():
    k = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
    if not k:
        raise RuntimeError('DATA_GO_KR_KEY 없음')
    return k


def weather_year():
    """기상청 ASOS 일자료: 강원 12개 관측소의 올해 1월 1일~어제와 작년 같은 기간."""
    key = _dkey()
    end = now() - __import__('datetime').timedelta(days=1)
    y, md = end.year, end.strftime('%m%d')
    out = {'at': now().strftime('%Y-%m-%d'), 'end': end.strftime('%Y%m%d'), 'year': y, 'regions': {}}
    for reg, stn in ASOS_STN.items():
        rec = {}
        for yy in (y, y - 1):
            try:
                t = http_get(ASOS_URL, {'serviceKey': key, 'dataType': 'JSON', 'dataCd': 'ASOS', 'dateCd': 'DAY', 'startDt': '%d0101' % yy,
                                        'endDt': '%d%s' % (yy, md), 'stnIds': stn, 'numOfRows': '400', 'pageNo': '1'}, tries=2, timeout=60)
                it = ((((json.loads(t).get('response') or {}).get('body') or {}).get('items') or {}).get('item')) or []
            except Exception as e:  # noqa: BLE001
                log('ASOS %s %s 실패 %s' % (reg, yy, e))
                continue
            days = []
            for x in it:
                days.append([x.get('tm', '').replace('-', ''), to_num(x.get('avgTa')), to_num(x.get('maxTa')), to_num(x.get('minTa')), to_num(x.get('sumRn')) or 0])
            if not days:
                continue
            rn_m = {}
            for d in days:
                rn_m[d[0][4:6]] = round(rn_m.get(d[0][4:6], 0) + (d[4] or 0), 1)
            ta = [d[1] for d in days if d[1] is not None]
            rec[str(yy)] = {
                'n': len(days),
                'rain': round(sum(d[4] for d in days), 1),
                'rain_days': sum(1 for d in days if d[4] >= 0.1),
                'heat': sum(1 for d in days if d[2] is not None and d[2] >= 33),
                'tropical': sum(1 for d in days if d[3] is not None and d[3] >= 25),
                'cold': sum(1 for d in days if d[3] is not None and d[3] <= -12),
                'avg_ta': round(sum(ta) / len(ta), 1) if ta else None,
                'max_ta': max((d[2], d[0]) for d in days if d[2] is not None) if any(d[2] is not None for d in days) else None,
                'min_ta': min((d[3], d[0]) for d in days if d[3] is not None) if any(d[3] is not None for d in days) else None,
                'rain_m': rn_m,
                'max_rn': max((d[4], d[0]) for d in days),
            }
        if rec:
            out['regions'][reg] = rec
    if not out['regions']:
        raise RuntimeError('ASOS 자료를 받지 못함')
    return out


AIR_STAT_URL = 'https://apis.data.go.kr/B552584/ArpltnStatsSvc/getMsrstnAcctoRDyrg'
AIR_STN_URL = 'https://apis.data.go.kr/B552584/MsrstnInfoInqireSvc/getMsrstnList'


def air_year(C):
    """에어코리아 대기오염통계: 강원 측정소 일평균 → 시·군별(측정소 평균) 올해·작년 같은 기간."""
    key = _dkey()
    end = now() - __import__('datetime').timedelta(days=1)
    y, md = end.year, end.strftime('%m%d')
    t = http_get(AIR_STN_URL, {'serviceKey': key, 'addr': '강원', 'returnType': 'json', 'numOfRows': '200', 'pageNo': '1'}, tries=2, timeout=40)
    stns = {}
    for x in ((json.loads(t).get('response') or {}).get('body') or {}).get('items') or []:
        reg = match_region(str(x.get('addr', '')), C['regions'])
        if reg and x.get('stationName'):
            stns[x['stationName']] = reg
    daily = {}   # {year: {reg: {date: [pm25 list], ...}}}
    for st, reg in stns.items():
        for yy in (y, y - 1):
            try:
                t = http_get(AIR_STAT_URL, {'serviceKey': key, 'msrstnName': st, 'inqBginDt': '%d0101' % yy, 'inqEndDt': '%d%s' % (yy, md),
                                            'returnType': 'json', 'numOfRows': '400', 'pageNo': '1'}, tries=2, timeout=60)
                it = ((json.loads(t).get('response') or {}).get('body') or {}).get('items') or []
            except Exception as e:  # noqa: BLE001
                log('대기통계 %s %s 실패 %s' % (st, yy, e))
                continue
            for x in it:
                d = str(x.get('msurDt', '')).replace('-', '')
                c = daily.setdefault(str(yy), {}).setdefault(reg, {}).setdefault(d, [[], []])
                p25, p10 = to_num(x.get('pm25Value')), to_num(x.get('pm10Value'))
                if p25 is not None and p25 >= 0:   # 음수 = 결측 표시
                    c[0].append(p25)
                if p10 is not None and p10 >= 0:
                    c[1].append(p10)
    out = {'at': now().strftime('%Y-%m-%d'), 'end': end.strftime('%Y%m%d'), 'year': y, 'stations': stns, 'regions': {}}
    for yy, regs in daily.items():
        for reg, days in regs.items():
            p25 = {d: sum(v[0]) / len(v[0]) for d, v in days.items() if v[0]}
            p10 = {d: sum(v[1]) / len(v[1]) for d, v in days.items() if v[1]}
            if not p25:
                continue
            m25 = {}
            for d, v in p25.items():
                m25.setdefault(d[4:6], []).append(v)
            out['regions'].setdefault(reg, {})[yy] = {
                'n': len(p25), 'start': min(p25),
                'pm25': round(sum(p25.values()) / len(p25), 1),
                'pm10': round(sum(p10.values()) / len(p10), 1) if p10 else None,
                'good': sum(1 for v in p25.values() if v <= 15),
                'bad': sum(1 for v in p25.values() if v > 35),
                'bad10': sum(1 for v in p10.values() if v > 80),
                'm25': {m: round(sum(v) / len(v), 1) for m, v in sorted(m25.items())},
            }
    if not out['regions']:
        raise RuntimeError('대기통계를 받지 못함')
    ss = [v[str(y)]['start'] for v in out['regions'].values() if str(y) in v]
    out['start'] = min(ss) if ss else None   # 에어코리아 통계가 주는 첫날(최근 몇 달만 줌)
    return out


WQ_URL = 'https://apis.data.go.kr/1480523/WaterQualityService/getWaterMeasuringList'


def water_quality(cache=None):
    """국립환경과학원 수질 DB: 동해시 하천 측정지점 월별(올해·작년)."""
    key = _dkey()
    y = now().year
    pts = dict((cache or {}).get('points') or {})
    if not pts:   # 처음 한 번: 최근 달 전체 목록에서 동해시 지점 찾기
        for back in range(1, 5):
            ym = ym_shift(now().strftime('%Y%m'), -back)
            page = 1
            while True:
                t = http_get(WQ_URL, {'serviceKey': key, 'resultType': 'JSON', 'numOfRows': '1000', 'pageNo': str(page), 'wmyrList': ym[:4], 'wmodList': ym[4:]}, tries=2, timeout=90)
                j = (json.loads(t).get('getWaterMeasuringList') or {})
                it = j.get('item') or []
                for x in it:
                    if '동해시' in str(x.get('ADDR', '')):
                        pts[x['PT_NO']] = {'nm': x.get('PT_NM'), 'addr': str(x.get('ADDR', '')).strip()}
                if len(it) < 1000:
                    break
                page += 1
            if pts:
                break
    if not pts:
        raise RuntimeError('동해시 수질 측정지점을 찾지 못함')
    rows = {}
    for yy in (y - 1, y):
        t = http_get(WQ_URL, {'serviceKey': key, 'resultType': 'JSON', 'numOfRows': '1000', 'pageNo': '1', 'ptNoList': ','.join(pts), 'wmyrList': str(yy)}, tries=2, timeout=90)
        for x in (json.loads(t).get('getWaterMeasuringList') or {}).get('item') or []:
            ym = '%s%s' % (x.get('WMYR'), str(x.get('WMOD')).zfill(2))
            rows.setdefault(x['PT_NO'], {})[ym] = {k: to_num(str(x.get('ITEM_' + k) or '').strip()) for k in ('BOD', 'COD', 'TOC', 'SS', 'DOC', 'TN', 'TP', 'TEMP', 'PH', 'TCOLI')}
    return {'at': now().strftime('%Y-%m-%d'), 'points': pts, 'data': rows}


LPAY_PAY = 'https://apis.data.go.kr/B190001/localGiftsPaymentV3/paymentsV3'
LPAY_OPS = 'https://apis.data.go.kr/B190001/localGiftsOperateV2/operationsV2'


def lpay(C, rgn='51170', prev=None, pop=None):
    """한국조폐공사 지역사랑상품권(동해페이) 결제·운영정보(공공데이터포털). 해외 접속이 막혀 서울 중계(kr_get)로 받음.
    결제: 달·동·연령대·성별로 나뉜 줄 → 달별 합계 + 최근 완성된 달의 연령대·성별·동별.
    운영: 달별 휴대 가입자(누적)·충전금액·카드 발급. 이번 달(진행 중)은 빼고 지난달까지만."""
    key = urllib.parse.unquote(os.environ.get('DATA_GO_KR_KEY', '').strip())
    y0 = str(int(now().strftime('%Y')) - 2) + '01'
    cur = now().strftime('%Y%m')
    def rows(url):
        out, page = [], 1
        while True:
            t = kr_get(url, {'serviceKey': key, 'page': page, 'perPage': 1000, 'returnType': 'JSON', 'cond[usage_rgn_cd::EQ]': rgn, 'cond[crtr_ym::GTE]': y0}, timeout=120)
            j = json.loads(t)
            d = j.get('data') or []
            out += d
            if not d or len(out) >= int(j.get('matchCount') or 0) or page > 60:
                break
            page += 1
        return out
    P = rows(LPAY_PAY)
    M = {}
    for x in P:
        ym = str(x.get('crtr_ym') or '')
        if not ym or ym >= cur:
            continue
        m = M.setdefault(ym, {'ym': ym, 'amt': 0, 'cnt': 0, 'mbl_amt': 0, 'card_amt': 0, 'users': 0})
        m['amt'] += x.get('stlm_amt') or 0
        m['cnt'] += x.get('stlm_nocs') or 0
        m['mbl_amt'] += x.get('mbl_use_amt') or 0
        m['card_amt'] += x.get('card_use_amt') or 0
        m['users'] += x.get('mbl_user_cnt') or 0
    if not M:
        raise RuntimeError('동해페이 결제 자료 없음')
    last = max(M)
    age, gend, dong = {}, {}, {}
    for x in P:
        if str(x.get('crtr_ym')) != last:
            continue
        a, g, d = x.get('par_ag'), x.get('par_gend'), x.get('emd_nm')
        v = x.get('stlm_amt') or 0
        if a:
            age[a] = age.get(a, 0) + v
        if g:
            gend[g] = gend.get(g, 0) + v
        if d:
            dong[d] = dong.get(d, 0) + v
    try:
        O = rows(LPAY_OPS)
    except Exception as e:  # noqa: BLE001
        log('  동해페이 운영정보 실패: %s' % str(e)[:100])
        O = []
    for x in O:
        ym = str(x.get('crtr_ym') or '')
        if ym not in M:
            continue
        m = M[ym]
        m['chg'] = m.get('chg', 0) + (x.get('mbl_chg_amt') or 0)
        m['mbl'] = max(m.get('mbl', 0), x.get('mbl_joiner_cnt') or 0)
        m['card'] = m.get('card', 0) + (x.get('card_pblcn_qty') or 0)
    months = [M[k] for k in sorted(M)]
    return {'at': now().strftime('%Y-%m-%d'), 'rgn': rgn, 'latest': last, 'months': months, 'age': age, 'gend': gend,
            'dong': dict(sorted(dong.items(), key=lambda q: -q[1])), 'pop': pop}



def nps(C, prev=None):
    """국민연금 가입 사업장 내역(공공데이터포털 파일 15083277, 매월 22일쯤 전달 자료) — 강원 18개 시·군별
    가입 사업장 수(등록 상태)·가입자 수·신규취득·상실. 대상: 법인 3인·개인 10인 이상(2025.7~). 파일 날짜가 같으면 다시 안 받음."""
    import re as _r, urllib.request as _u, http.cookiejar as _cj, io as _io, csv as _csv, zipfile as _z
    op = _u.build_opener(_u.HTTPCookieProcessor(_cj.CookieJar()))
    H = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://www.data.go.kr/data/15083277/fileData.do', 'X-Requested-With': 'XMLHttpRequest'}

    def go(u, data=None, t=120):
        return op.open(_u.Request(u, data=urllib.parse.urlencode(data).encode() if data else None, headers=H), timeout=t).read()
    h = go('https://www.data.go.kr/data/15083277/fileData.do').decode('utf-8', 'ignore')
    fdate = (_r.search(r'가입 사업장 내역_(\d{8})', h) or [None, ''])[1]
    if prev and fdate and prev.get('file') == fdate:
        return prev
    fd = _r.search(r"fn_fileDataDown\(([^)]*)\)", h)
    a = [x.strip().strip("'\"") for x in fd.group(1).split(',')] if fd else []
    if len(a) < 4:
        raise RuntimeError('국민연금 파일 내려받기 정보 없음')
    J = json.loads(go('https://www.data.go.kr/tcs/dss/selectFileDataDownload.do', {'publicDataPk': a[0], 'publicDataDetailPk': a[1], 'atchFileId': a[2], 'fileDetailSn': a[3], 'publicDataTyCode': 'PR0051'}))
    b = go('https://www.data.go.kr/cmm/cmm/fileDownload.do?atchFileId=%s&fileDetailSn=%s' % (J.get('atchFileId') or a[2], J.get('fileDetailSn') or a[3]), t=900)
    if b[:2] == b'PK':
        zf = _z.ZipFile(_io.BytesIO(b)); b = zf.read(zf.namelist()[0])
    try:
        txt = b.decode('utf-8-sig')
    except UnicodeDecodeError:
        txt = b.decode('cp949', 'ignore')
    del b
    sgg = {r['sgg']: r['name'] for r in C['regions']}
    rd = _csv.reader(_io.StringIO(txt))
    hd = next(rd)
    def ix(word):
        for i, k in enumerate(hd):
            if word in k:
                return i
        raise RuntimeError('국민연금 파일 열 없음: %s' % word)
    iy, ist, isd, isg, ic, inw, ils = ix('자료생성년월'), ix('가입상태'), ix('광역시도코드'), ix('시군구코드'), ix('가입자수'), ix('신규'), ix('상실')
    agg, ym = {}, ''
    for row in rd:
        if len(row) <= ils or row[isd] != '51' or row[ist] != '1':
            continue
        nm = sgg.get('51' + row[isg])
        if not nm:
            continue
        ym = ym or row[iy].replace('-', '')
        g = agg.setdefault(nm, [0, 0, 0, 0])
        g[0] += 1
        for j, k in ((1, ic), (2, inw), (3, ils)):
            g[j] += int(row[k]) if row[k].strip().isdigit() else 0
    if not agg or not ym:
        raise RuntimeError('국민연금 파일에서 강원 자료를 못 찾음')
    hist = dict((prev or {}).get('hist') or {})
    hist[ym] = agg
    for k in sorted(hist)[:-13]:
        hist.pop(k)
    log('국민연금 사업장 %s(파일 %s): 강원 %d개 시·군, 동해 %s' % (ym, fdate, len(agg), agg.get(C.get('me', '동해'))))
    return {'ym': ym, 'file': fdate, 'hist': hist, 'at': now().strftime('%Y-%m-%d %H:%M')}
