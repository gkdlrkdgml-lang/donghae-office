# 시험 전용(probe lg5): sources.lpay 와 같은 코드. 수집기에는 아직 넣지 않음.
import json, os, urllib.parse
from common import now, log, kr_get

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

