"""강원 18개 시·군 가정용 상·하수도 요금(조례 별표 요금표).

국가법령정보 자치법규 API(LAW_OC) → 「○○시 수도급수 조례」·「○○시 하수도 사용 조례」의 요금 별표(한글 파일)
→ kordoc(hwp.hwp_text)로 표(HTML) 읽기 → 2026년에 적용되는 가정용 ㎥당 단가(누진 구간)와 13mm 기본요금.
물이용부담금(한강수계)은 조례 요금이 아니라 넣지 않음.
"""
import re
import time
import urllib.request

import hwp
import landlaw

PAT = {'w': r'(상)?수도\s*(급수)?\s*(사용)?\s*조례$', 's': r'하수도\s*(사용)?\s*조례$'}
SKIP = {'w': '마을|소규모|직영|회계|설치|원인자|대행|위탁|하수도', 's': '마을|직영|회계|설치|원인자|대행|위탁|분뇨|개인'}


def find(full, k):
    j = landlaw._get(landlaw.SEARCH, {'target': 'ordin', 'query': full + (' 수도' if k == 'w' else ' 하수도'), 'display': '50'})
    for h in landlaw._as_list((j.get('OrdinSearch') or {}).get('law')):
        nm = h.get('자치법규명', '')
        if (h.get('지자체기관명') or '').endswith(full) and h.get('자치법규종류') == '조례' \
                and re.search(PAT[k], nm) and not re.search(SKIP[k], nm.replace(full, '')):
            return h
    return None


def fetch_raw(full, k, old=None):
    """조례 하나의 요금 별표 원문(HTML 표). 개정(MST)이 같으면 지난 것 그대로."""
    h = find(full, k)
    if not h:
        raise RuntimeError('조례 못 찾음')
    mst = h.get('자치법규일련번호')
    if old and old.get('mst') == mst and old.get('annex'):
        return old
    L = landlaw._get(landlaw.SERVICE, {'target': 'ordin', 'MST': mst}).get('LawService') or {}
    info = L.get('자치법규기본정보') or {}
    out = {'name': info.get('자치법규명'), 'mst': mst, 'date': info.get('시행일자'), 'annex': []}
    for b in landlaw._as_list((L.get('별표') or {}).get('별표단위')):
        t = b.get('별표제목') or ''
        if not re.search('요율|요금|사용료|정액', t) or re.search('수질|점용|감면|원인자|분뇨|과태료|구분표|서식|신청', t):
            continue
        url = (b.get('별표첨부파일명') or '').replace('http://', 'https://')
        d = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
        out['annex'].append({'t': t, 'url': url, 'md': hwp.hwp_text(d)})
        time.sleep(0.3)
    return out
