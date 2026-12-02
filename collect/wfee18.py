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


def find(full, k, kind='조례'):
    j = landlaw._get(landlaw.SEARCH, {'target': 'ordin', 'query': full + (' 수도' if k == 'w' else ' 하수도'), 'display': '50'})
    for h in landlaw._as_list((j.get('OrdinSearch') or {}).get('law')):
        nm = h.get('자치법규명', '').replace(full, '')
        pat = PAT[k] if kind == '조례' else PAT[k].replace('조례$', '조례\\s*시행\\s*규칙$')
        if (h.get('지자체기관명') or '').endswith(full) and h.get('자치법규종류') == kind \
                and re.search(pat, nm) and not re.search(SKIP[k], nm):
            return h
    return None


NOISE = '서식|신청|안내판|대장|점용|원인자|분뇨|감면|과태료|수질하수도|구분표|의무제외|오수량|검사'


def _file_text(url):
    d = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=60).read()
    if d[:4] == b'%PDF':
        import subprocess, tempfile
        with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
            f.write(d); f.flush()
            return subprocess.run(['pdftotext', '-layout', f.name, '-'], capture_output=True, text=True, timeout=60).stdout
    return hwp.hwp_text(d)


def _one(h):
    L = landlaw._get(landlaw.SERVICE, {'target': 'ordin', 'MST': h.get('자치법규일련번호')}).get('LawService') or {}
    info = L.get('자치법규기본정보') or {}
    out = {'name': info.get('자치법규명'), 'mst': h.get('자치법규일련번호'), 'date': info.get('시행일자'), 'annex': [], 'arts': []}
    for a in landlaw._as_list((L.get('조문') or {}).get('조')):   # 요금을 조문에 바로 적은 곳
        body = a.get('조내용') or ''
        if a.get('조문여부') == 'Y' and '가정' in body and re.search(r'요금|사용료', a.get('조제목') or '') and re.search(r'\d+\s*원', body):
            out['arts'].append({'t': a.get('조제목'), 'md': body})
    for b in landlaw._as_list((L.get('별표') or {}).get('별표단위')):
        t = b.get('별표제목') or ''
        if re.search(NOISE, t) and not re.search('별표.*(,|및|~|_)|요율|요금표', t):
            continue
        url = (b.get('별표첨부파일명') or '').replace('http://', 'https://')
        try:
            md = _file_text(url)
        except Exception as e:  # noqa: BLE001
            md = ''
            out.setdefault('errs', []).append('%s %s' % (t, str(e)[:120]))
        if re.search(r'가\s*정|구\s*경', re.sub(r'<[^>]+>', '', md)):
            out['annex'].append({'t': t, 'url': url, 'md': md})
        time.sleep(0.3)
    return out


def fetch_raw(full, k, old=None):
    """조례(없으면 시행규칙)의 요금 별표·조문 원문. 개정(MST)이 같으면 지난 것 그대로."""
    h = find(full, k)
    if not h:
        raise RuntimeError('조례 못 찾음')
    if old and old.get('mst') == h.get('자치법규일련번호') and (old.get('annex') or old.get('arts')):
        return old
    out = _one(h)
    if not any(re.search(r'가\s*정', re.sub(r'<[^>]+>', '', a['md'])) and re.search(r'\d\s*[~∼〜-]\s*\d|이상', a['md']) for a in out['annex'] + out['arts']):
        r = find(full, k, '규칙')
        if r:
            out['rule'] = _one(r)
    return out
