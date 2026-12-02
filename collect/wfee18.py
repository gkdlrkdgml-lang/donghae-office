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
        md = ''
        for k in range(2):   # 한 번 실패하면 다시
            try:
                md = _file_text(url)
                break
            except Exception as e:  # noqa: BLE001
                if k:
                    out.setdefault('errs', []).append('%s %s' % (t, str(e)[:120]))
                time.sleep(2)
        if re.search(r'가\s*정|구\s*경', re.sub(r'<[^>]+>', '', md)):
            out['annex'].append({'t': t, 'url': url, 'md': md})
        time.sleep(0.3)
    return out


def fetch_raw(full, k, old=None):
    """조례(없으면 시행규칙)의 요금 별표·조문 원문. 개정(MST)이 같으면 지난 것 그대로."""
    h = find(full, k)
    if not h:
        raise RuntimeError('조례 못 찾음')
    if old and old.get('mst') == h.get('자치법규일련번호') and (old.get('annex') or old.get('arts')) and not old.get('errs') \
            and not (old.get('rule') or {}).get('errs'):
        return old
    out = _one(h)
    if not any(re.search(r'가\s*정', re.sub(r'<[^>]+>', '', a['md'])) and re.search(r'\d\s*[~∼〜-]\s*\d|이상', a['md']) for a in out['annex'] + out['arts']):
        r = find(full, k, '규칙')
        if r:
            out['rule'] = _one(r)
    return out


# ── 요금표 읽기 ─────────────────────────────────────────────
RANGE = re.compile(r'^\s*(?:\d단계\s*)?(\d[\d,]*)\s*(?:㎥|톤|m3)?\s*(?:[~∼〜～\-–ㅡ]\s*(\d[\d,]*)|(이상|초과|이하|까지)|[~∼〜～])\s*(?:㎥|톤|m3)?\s*(?:이하|까지|이상)?\s*$')


def _cell(h):
    h = re.sub(r'<br\s*/?>', '\n', h)
    h = re.sub(r'<[^>]+>', '', h).replace('&nbsp;', ' ').replace('\\', '').replace('∮', '')
    return '\n'.join(x.strip() for x in h.split('\n') if x.strip())


def tables(md):
    """HTML 표·마크다운 표 → 칸 펼친 격자 목록."""
    out = []
    for tb in re.findall(r'<table.*?</table>', md, re.S):
        grid, span = [], {}
        for tr in re.findall(r'<tr.*?</tr>', tb, re.S):
            row, c = [], 0
            for m in re.finditer(r'<(td|th)([^>]*)>(.*?)</\1>', tr, re.S):
                while (len(grid), c) in span:
                    row.append(span.pop((len(grid), c))); c += 1
                rs = int((re.search(r'rowspan="?(\d+)', m.group(2)) or [0, 1])[1])
                cs = int((re.search(r'colspan="?(\d+)', m.group(2)) or [0, 1])[1])
                t = _cell(m.group(3))
                for k in range(cs):
                    row.append(t)
                    for r in range(1, rs):
                        span[(len(grid) + r, c)] = t
                    c += 1
            while (len(grid), c) in span:
                row.append(span.pop((len(grid), c))); c += 1
            grid.append(row)
        out.append(grid)
    rows = []
    for ln in md.split('\n') + ['']:
        if ln.strip().startswith('|'):
            cs = [_cell(x) for x in ln.strip().strip('|').split('|')]
            if not all(re.fullmatch(r'\s*:?-+:?\s*', x) for x in cs):
                rows.append(cs)
        elif rows:
            out.append(rows); rows = []
    return out


def explode(grid):
    """한 칸에 줄바꿈으로 여러 값이 든 줄(구간·값 묶음)을 여러 줄로."""
    out = []
    for r in grid:
        n = max([len(c.split('\n')) for c in r if re.search(r'\d', c)] or [1])
        parts = [c.split('\n') for c in r]
        if n > 1 and sum(len(p) == n for p in parts) >= 2:
            for i in range(n):
                out.append([p[i] if len(p) == n else c for p, c in zip(parts, r)])
        else:
            out.append(r)
    return out


def num(c):
    c = re.sub(r'^(톤|㎥)\s*당\s*', '', c.replace(',', '').replace('원', '').strip())
    return float(c) if re.fullmatch(r'\d+(\.\d+)?', c) else None


def period(label, now):
    """머리 글에서 적용 시기 (연, 월). 현행 = (0, 0). 없으면 None."""
    ms = re.findall(r'(20\d\d)\s*[년.]\s*(?:(\d{1,2})\s*월?)?', label) or [('20' + y, '') for y in re.findall(r"[‘'’](\d\d)\b", label)]
    if ms:
        y, m = ms[0]
        return (int(y), int(m or 1))
    if re.search(r'현\s*행|조정\s*단가|이후', label):
        return (0, 0)
    return None


def pick_cols(head, cols, now):
    """값 칸 가운데 지금(now) 적용되는 칸. 합류·분류 둘이면 합류식."""
    lab = {j: ' '.join(h[j] for h in head if j < len(h)) for j in cols}
    cols = [j for j in cols if not re.search(r'인상\s*금액|비\s*고|증감|인상\s*률', lab[j])]
    per = {j: period(lab[j], now) for j in cols}
    dated = [j for j in cols if per[j] is not None and per[j] <= now]
    if dated:
        best = max(per[j] for j in dated)
        cols = [j for j in dated if per[j] == best]
    elif any(per[j] is not None for j in cols):
        return None, ''      # 모두 앞으로 적용될 값뿐
    if len(cols) > 1:
        cols = [j for j in cols if '결정' in lab[j]] or [j for j in cols if '합류' in lab[j]] or [j for j in cols if '기본' not in lab[j]] or cols
    j = cols[0] if cols else None
    return j, (lab.get(j) or '')


def household(grid, now):
    """가정용 누진 구간 [(시작, 끝, 단가)]와 고른 시기 글."""
    grid = explode(grid)
    hi = [i for i, r in enumerate(grid) if any(re.sub(r'\s', '', c).startswith('가정') for c in r[:3])]
    if not hi:
        return None
    head = grid[:hi[0]]
    rows = [grid[i] for i in hi if not any(re.search(r'평\s*균|합\s*계|소\s*계', c) for c in grid[i])]
    w = max(len(r) for r in rows)
    rng = [j for j in range(w) if all(j < len(r) and RANGE.match(r[j]) for r in rows)]
    val = [j for j in range(w) if j not in rng and all(j < len(r) and num(r[j]) is not None for r in rows)]
    if not val:
        return None
    j, lab = pick_cols(head, val, now)
    if j is None:
        return None
    tj = max([t for t in rng if t < j] or [None]) if rng else None
    tiers = []
    for r in rows:
        v = num(r[j])
        if tj is None:
            tiers = [(0, None, v)]; break
        m = RANGE.match(r[tj])
        a = int(m.group(1).replace(',', ''))
        b = int(m.group(2).replace(',', '')) if m.group(2) else None
        if m.group(3) in ('이하', '까지'):      # 「20톤 이하」 = 1~20
            a, b = 1, a
        if (a, b, v) not in tiers:
            tiers.append((a, b, v))
    labs = {c: ' '.join(h[c] for h in head if c < len(h)) for c in range(w)}
    alt = None
    if '합류' in lab:   # 같은 시기 분류식 단가도 함께
        pj = period(lab, now)
        bj2 = [c for c in val if c != j and '분류' in labs.get(c, '') and period(labs[c], now) == pj]
        if bj2:
            alt = [(t[0], t[1], num(r[bj2[0]])) for t, r in zip(tiers, rows)] if len(tiers) == len(rows) else None
    bj = [c for c in val if c < j and '기본' in labs.get(c, '')]          # 사용료 표 안 기본요금(영월 하수도 등)
    out = {'tiers': tiers, 'when': re.sub(r'\s+', ' ', lab).strip()}
    if alt:
        out['alt'] = alt
    if bj:
        out['base'] = num(rows[0][bj[-1]])
    return out


def cost(tiers, q):
    s = 0
    for a, b, v in tiers:
        lo = max(a - 1, 0) if a > 0 else 0
        hi = q if b is None else min(b, q)
        if hi > lo:
            s += (hi - lo) * v
    return s


def base13(grid, now):
    grid = explode(grid)
    for i, r in enumerate(grid):
        if r and re.fullmatch(r'(13|15)\s*(㎜|mm|MM|m/m|미리)?', r[0].strip()):
            val = [j for j in range(1, len(r)) if num(r[j]) is not None]
            j, lab = pick_cols(grid[:i], val, now)
            if j is not None:
                return {'mm': int(re.match(r'\d+', r[0]).group()), 'v': num(r[j]), 'when': re.sub(r'\s+', ' ', lab).strip()}
    return None


TONS = 15   # 한 달 사용량 예시(동해시 요금 화면과 같음)


def parse_region(raw, now):
    """시·군 하나: 상수도·하수도 가정용 구간 단가, 기본요금, 한 달 15톤 요금."""
    out = {}
    for k in ('w', 's'):
        d = raw.get(k) or {}
        src = (d.get('annex') or []) + (d.get('arts') or []) + ((d.get('rule') or {}).get('annex') or [])
        hh = base = None
        for a in src:
            gs = tables(a['md'])
            for g in gs:
                hh = hh or household(g, now)
            head = a['t'] + re.sub(r'<[^>]+>', '', a['md'])[:300]
            if k == 'w' and not base and re.search(r'정액|기본\s*요금|손료', head) and '분담금' not in head:
                for g in gs:
                    base = base or base13(g, now)
        if hh:
            out[k] = {'tiers': hh['tiers'], 'when': hh['when'], 'name': d.get('name'), 'date': d.get('date'),
                      'cost': cost(hh['tiers'], TONS), 'base': hh.get('base')}
            if hh.get('alt'):   # 합류식이 기본, 분류식은 함께 표시
                out[k]['alt'] = hh['alt']
                out[k]['cost_b'] = cost(hh['alt'], TONS)
        if base:
            out['base'] = base
    if out.get('w') and out.get('s') and out.get('base'):
        out['bill'] = out['base']['v'] + out['w']['cost'] + out['s']['cost'] + (out['s'].get('base') or 0)
        if out['s'].get('cost_b') is not None:
            out['bill_b'] = out['bill'] - out['s']['cost'] + out['s']['cost_b']
    return out


def collect(C, prev=None):
    """18개 시·군 조례 요금표(개정 없으면 지난 원문 재사용) → 읽은 결과."""
    import datetime
    prev = prev or {}
    n = datetime.date.today()
    now = (n.year, n.month)
    raw, res, errs = {}, {}, []
    for r in C['regions']:
        raw[r['name']] = {}
        for k in ('w', 's'):
            try:
                raw[r['name']][k] = fetch_raw(r['full'], k, ((prev.get('raw') or {}).get(r['name']) or {}).get(k))
            except Exception as e:  # noqa: BLE001
                errs.append('%s %s %s' % (r['name'], k, str(e)[:100]))
                old = ((prev.get('raw') or {}).get(r['name']) or {}).get(k)
                if old:
                    raw[r['name']][k] = old
            time.sleep(0.3)
        res[r['name']] = parse_region(raw[r['name']], now)
    for nm, v in raw.items():   # 별표 파일을 못 읽은 곳은 기록(다음 날 다시 받음)
        for k, d in v.items():
            for e in (d.get('errs') or []) + ((d.get('rule') or {}).get('errs') or []):
                errs.append('%s %s %s' % (nm, k, e[:80]))
    if not any(v.get('bill') for v in res.values()):
        raise RuntimeError('요금을 하나도 읽지 못함: %s' % '; '.join(errs[:3]))
    return {'at': n.isoformat(), 'tons': TONS, 'regions': res, 'raw': raw, 'errors': errs[:8],
            'source': '국가법령정보센터 자치법규(각 시·군 수도급수·하수도 사용 조례 요금 별표)'}
