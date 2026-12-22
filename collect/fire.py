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
import urllib.parse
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
    try:   # 확산예측도(국립산림과학원, 1단계 10ha 이상일 때 올라옴)
        import datetime as dt
        t = dt.date.today()
        body = json.dumps({'param': {'startDtm': (t - dt.timedelta(days=2)).strftime('%Y%m%d'), 'endDtm': t.strftime('%Y%m%d')},
                           'pager': {'currentPage': 1, 'perPage': 50, 'pageSize': 50}}).encode()
        rq = urllib.request.Request(BASE + '/pubConn/occur/getPublicShowFireInfoList.do', data=body, headers={'User-Agent': 'Mozilla/5.0', 'Content-Type': 'application/json',
                                                                                                           'Referer': BASE + '/pubConn/movePage/sub1.do'})
        with urllib.request.urlopen(rq, timeout=30) as r:
            det = {str(x.get('frfr_info_id')): x for x in json.loads(r.read().decode('utf-8', 'ignore')).get('frfrInfoList') or []}
        for x in out:
            d0 = det.get(str(x['id'])) or {}
            if d0.get('attch_file_crse'):
                x['img_src'], x['img_nm'] = d0['attch_file_crse'], d0.get('sttn_map_upld_nm') or d0.get('attch_file_nm') or ''
            if d0.get('potfr_end_dtm'):
                x['end'] = d0['potfr_end_dtm']
    except Exception:  # noqa: BLE001
        pass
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
    import datetime as dt
    act = [x for x in d['list'] if x['stc'] == '02']
    n = dt.datetime.now()
    big = any(x.get('step') in ('02', '03') for x in act)   # 대응 2·3단계면 10분마다, 그 밖 진화 중이면 15분마다 뉴스 갱신
    recent = any(x.get('end') and str(x['end'])[:10] >= (n - dt.timedelta(days=2)).strftime('%Y-%m-%d') for x in d['list'])   # 주불 진화 날 포함 모레까지
    tick = (n.strftime('%H') + str(n.minute // (10 if big else 15))) if act else (n.strftime('%H') if recent else '')   # 주불 진화 뒤 모레까지 1시간마다(잔불·피해 기사)
    return hashlib.md5(json.dumps([[x['id'], x['stc'], x['step'], x.get('img_src')] for x in d['list']] + [tick]).encode()).hexdigest()[:12]


def image(src):
    """확산예측도 그림(PNG) 받기."""
    rq = urllib.request.Request(BASE + '/gis/getSttnImageDataMapping.do?attchFileCrse=' + urllib.parse.quote(src), headers={'User-Agent': 'Mozilla/5.0', 'Referer': BASE + '/pubConn/movePage/sub1.do'})
    with urllib.request.urlopen(rq, timeout=60) as r:
        return r.read()


SITES = '(site:ytn.co.kr OR site:mbceg.co.kr OR site:kwnews.co.kr OR site:kado.net)'   # YTN·MBC강원영동·강원일보·강원도민일보


def _decode(link):
    """구글 뉴스 링크 → 언론사 원문 주소."""
    import re
    aid = link.split('/articles/')[1].split('?')[0]
    rq = urllib.request.Request('https://news.google.com/rss/articles/' + aid, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(rq, timeout=30) as r:
        pg = r.read().decode('utf-8', 'ignore')
    sg = re.search(r'data-n-a-sg="([^"]+)"', pg).group(1)
    ts = re.search(r'data-n-a-ts="([^"]+)"', pg).group(1)
    req = [[['Fbv4je', json.dumps(['garturlreq', [['X', 'X', ['X', 'X'], None, None, 1, 1, 'US:en', None, 1, None, None, None, None, None, 0, 1], 'X', 'X', 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], aid, int(ts), sg]), None, 'generic']]]
    rq = urllib.request.Request('https://news.google.com/_/DotsSplashUi/data/batchexecute', urllib.parse.urlencode({'f.req': json.dumps(req)}).encode(),
                                headers={'User-Agent': 'Mozilla/5.0', 'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'})
    with urllib.request.urlopen(rq, timeout=30) as r:
        out = r.read().decode('utf-8', 'ignore')
    return json.loads(json.loads(out.split('\n\n')[1])[0][2])[1]


def _body(url):
    import re
    rq = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(rq, timeout=30) as r:
        h = r.read().decode('utf-8', 'ignore')
    t = re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>|<[^>]+>', ' ', h)
    return re.sub(r'\s+', ' ', t)


NUMS = [('rate', r'진화율\s*(?:은|이|도)?\s*(\d{1,3}(?:\.\d)?)\s*%'), ('heli', r'헬기\s*([\d,]+)\s*대'), ('crew', r'(?:인력|진화대원|대원)\s*([\d,]+)\s*명'),
        ('equip', r'장비\s*([\d,]+)\s*대'), ('evac', r'([\d,]+)\s*명[^\d.]{0,6}대피|대피[^\d.]{0,8}([\d,]+)\s*명'), ('area', r'영향구역\s*(?:은|이)?\s*(?:약\s*)?([\d.,]+)\s*ha')]


def rss(q):
    """구글 뉴스 검색 RSS → [{t, src, at, url}] (제목 끝 「 - 언론사」 뺌)."""
    import email.utils
    import xml.etree.ElementTree as ET
    rq = urllib.request.Request('https://news.google.com/rss/search?q=%s&hl=ko&gl=KR&ceid=KR:ko' % urllib.parse.quote(q), headers={'User-Agent': 'Mozilla/5.0'})
    for k in range(4):   # 구글이 잠깐 막으면(429) 쉬었다 다시
        try:
            with urllib.request.urlopen(rq, timeout=30) as r:
                root = ET.fromstring(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code != 429 or k == 3:
                raise
            __import__('time').sleep(30 * (k + 1))
    out = []
    for it in root.iter('item'):
        t = (it.findtext('title') or '').strip()
        src = (it.findtext('source') or '').strip()
        if src and t.endswith(' - ' + src):
            t = t[:-(len(src) + 3)]
        try:
            pd = email.utils.parsedate_to_datetime(it.findtext('pubDate')).astimezone().strftime('%Y-%m-%d %H:%M')
        except Exception:  # noqa: BLE001
            pd = ''
        out.append({'t': t, 'src': src, 'at': pd, 'url': it.findtext('link') or ''})
    return out


def dc_news(old, since):
    """동해 AI 데이터센터 기사 누적(YTN·MBC강원영동·강원일보·강원도민일보 등). 지난 기사는 지우지 않고 제목으로 겹침 제거."""
    import re
    have = {a['t'] for a in old}
    new = []
    for q in ('동해 데이터센터 ' + SITES, '동해 AI 데이터센터'):
        __import__('time').sleep(3)
        for a in rss(q):
            if a['t'] in have or (a['at'] and a['at'][:10] < since) or not re.search(r'데이터\s?센터', a['t']) or '동해' not in a['t'] + a['src']:
                continue
            have.add(a['t'])
            new.append(a)
    return sorted(old + new, key=lambda a: a['at'], reverse=True)


def dh_news(old):
    """동해시 소식 기사(구글 뉴스) 30일 누적 — 「오늘의 특이사항」 뉴스 칸. 제목에 동해시(또는 동해+시 안 지명)가 있는 것만."""
    import re, datetime
    have = {a['t'] for a in old}
    cut = (datetime.datetime.utcnow() + datetime.timedelta(hours=9) - datetime.timedelta(days=30)).strftime('%Y-%m-%d')
    new = []
    for q in ('동해시', '동해시 ' + SITES):
        __import__('time').sleep(3)
        for a in rss(q):
            if a['t'] in have or (a['at'] and a['at'][:10] < cut):
                continue
            if not re.search(r'동해시|동해\s?(시장|시청|시의회|항|묵호|북평|망상|천곡|추암|무릉|해경|소방|경찰)', a['t']):
                continue
            have.add(a['t']); new.append(a)
    return sorted([a for a in old if (a['at'] or '9') >= cut] + new, key=lambda a: a['at'], reverse=True)[:200]


INC_RE = r'화재|불이 ?나|불나|불…|불길|폭발|서 불(\s|$|,|\.)|교통사고|추돌|충돌|전복|뺑소니|추락|붕괴|끼임|감전|질식|매몰|실종|표류|조난|숨져|숨진|사망|중상|다쳐|부상|침수|정전|누출'
INC_NO = r'훈련|예방|캠페인|대책|점검|교육|체험|홍보|지원|보상|복구|성금|기탁|철거|정상화|예비비|생업|회복|후속|감식|원인|조사|수사|안전점|피난약자|잇단|비상…|대비|당부|주의보|유의|막는다|막는|막아|나선다|나서|강화|활용|진화대|진화 인력|간담회|회의|협약'


def inc_day(txt, at, w=''):
    """사고가 난 날(YYYY-MM-DD): 본문의 「지난 19일 ○○에서 난 불」「20일 새벽」「어제」 같은 말 — 사고 낱말 가까이에서 찾음. 없으면 ''."""
    import re, datetime
    if not at:
        return ''
    a = datetime.date(int(at[:4]), int(at[5:7]), int(at[8:10]))
    def fix(dd, mm=None):   # 달이 안 적혀 있으면 기사 달, 기사 날보다 뒤면 지난달
        try:
            if mm:
                x = datetime.date(a.year, mm, dd)
                return x if x <= a else (datetime.date(a.year - 1, mm, dd) if mm >= 11 and a.month <= 2 else None)   # 기사보다 뒤 날짜는 앞으로 할 일
            x = datetime.date(a.year, a.month, dd)
            if x > a + datetime.timedelta(days=0) and a.day > 7:   # 달 초가 아닌데 뒤 날짜 = 앞으로 할 일(「25일까지」)
                return None
            if x > a:
                x = (a.replace(day=1) - datetime.timedelta(days=1)).replace(day=dd)
            return x if (a - x).days <= 60 else None
        except ValueError:
            return None
    if w:
        x = fix(int(w[3:5]), int(w[:2]))
        if x:
            return x.isoformat()
    EV = r'불이?\s?(?:나|났|붙)|불길|화재|발생|사고|신고|숨지|숨진|사망|다쳐|부상|실종|침수|폭발|붕괴|추락|전소|탔'
    for sn in re.split(r'(?<=[.다])\s+', txt)[:40]:   # 앞쪽 문장부터(보통 첫 문장에 언제 났는지 씀)
        if not re.search(EV, sn):
            continue
        got = []   # 한 문장에 날짜가 여럿이면(「22일 … 지난 19일 난 불」) 가장 이른 날 = 사고 난 날
        for m in re.finditer(r'(?:(\d{1,2})월\s*)?(\d{1,2})일\s*(?:오전|오후|새벽|밤|낮|저녁|아침|자정|정오|\d{1,2}시|께|쯤|경|에|부터|[,·]|\s)', sn):
            if re.search(r'\d\s*$|오는\s*(?:\d{1,2}월\s*)?$', sn[:m.start()]) or re.match(r'\s*(?:[가-힣]+\s*){0,2}(?:에\s*)?따르면|\s*(?:까지|부터|예정)', sn[m.start() + len(m.group(0).rstrip()) - (0):]):
                continue   # 「365일」 같은 숫자, 「2일 동해시에 따르면」(보도 날짜)은 뺌
            x = fix(int(m.group(2)), int(m.group(1)) if m.group(1) else None)
            if x:
                got.append(x)
        if got:
            return min(got).isoformat()
        r = re.search(r'(어제|전날|지난밤|그저께|그제|오늘|이날)\s*(?:오전|오후|새벽|밤|낮|저녁|아침)?', sn)
        if r:
            return (a - datetime.timedelta(days={'어제': 1, '전날': 1, '지난밤': 1, '그저께': 2, '그제': 2}.get(r.group(1), 0))).isoformat()
    return ''


def inc_parse(txt, at):
    """기사 본문에서 발생 시각·피해 현황(숫자 있는 말만) 뽑기. at = 기사 시각(YYYY-MM-DD HH:MM)."""
    import re
    w = ''
    m = re.search(r'(\d{1,2})일\s*(오전|오후|새벽|밤|낮|저녁)?\s*(\d{1,2})시\s*(?:(\d{1,2})분)?\s*(?:께|쯤|경)', txt)
    if m and at:
        h = int(m.group(3)); h += 12 if m.group(2) in ('오후', '저녁', '밤') and h < 12 else 0
        w = '%s-%02d %02d:%02d' % (at[5:7], int(m.group(1)), h, int(m.group(4) or 0))
    day = inc_day(txt, at, w)
    d = []
    pats = [r'(?:점포|상가|가게|주택|건물|공장|창고|차량|선박|어선|객실|가구)\s*(?:약\s*)?\d[\d,]*\s*(?:여\s*)?(?:곳|채|동|대|척|개|가구|실)(?:가량|여|이|가|을)?\s*(?:불에 탄|불에 타|전소|소실|부분\s?소실|파손|침수|피해)',
            r'(?:(?:해경|해양경찰관|소방관|소방대원|대원|주민|직원|상인|운전자|승객|어민|선원|경찰관|근로자|작업자|관광객|탑승자|일가족)\s*)?\d[\d,]*\s*(?:여\s*)?명[이가은는]?\s*(?:이|가)?\s*(?:숨졌|숨지|사망|부상|다쳤|다쳐|연기를 들이마|연기를 흡입|연기 흡입|중상|경상|구조|대피|고립)',
            r'\d[\d,]*\s*(?:개\s*)?(?:점포|상가|동|채|척)[이가]?\s*(?:전소|소실|불에 탔|부분\s?소실)', r'인명\s*피해는?\s*(?:없|발생하지)', r'재산\s*피해[^.]{0,15}?\d[\d,]*\s*(?:만|억)\s*원']
    for p in pats:
        for x in re.finditer(p, txt):
            v = re.sub(r'\s+', ' ', x.group(0)).strip()
            v = re.sub(r'인명\s*피해는?\s*(없|발생하지)', '인명 피해 없음', v)
            v = re.sub(r'(을|이|가)\s*(불에 탄|불에 타)$', ' 소실', v).replace('연기를 들이마', '연기 흡입').replace('연기를 흡입', '연기 흡입').replace('다쳤', '부상').replace('다쳐', '부상').replace('숨졌', '사망').replace('숨지', '사망')
            v = re.sub(r'명(이|가|은|는)\s', '명 ', v)
            key = lambda o: re.sub(r'\D', '', o) + (re.findall(r'소실|전소|피해|파손|침수|흡입|부상|사망|중상|경상|구조|대피|고립|없음|원', o) or [''])[-1]
            if len(v) <= 26 and key(v) not in [key(o) for o in d]:
                d.append(v)
    # 장소: 기사에 적힌 곳 그대로(예: 묵호항 어판장) · 동 이름(예: 묵호진동)
    wh = re.search(r'(?:묵호항|동해항|묵호|북평|망상|천곡|추암|무릉|삼화|송정|발한|부곡|어달|대진|한섬|용정|지가|구미|쇄운)[가-힣]{0,3}\s?(?:[가-힣]{0,6}?(?:어판장|활어회센터|회센터|시장|상가|공장|아파트|주택|창고|교차로|해변|해수욕장|부두|역|터널|산업단지|휴게소|항))', txt)
    dg = re.search(r'동해시\s+([가-힣]{1,4}\d?동)\b', txt)
    return {'v': 2, 'when': w, 'day': day, 'dmg': d[:4], 'where': wh.group(0).strip() if wh else '', 'dong': dg.group(1) if dg else ''}


def inc_detail(items, limit=4):
    """오늘의 특이사항 사건·사고: 최근 3일 사고 기사 본문에서 발생 시각·피해 현황(한 번에 limit건)."""
    import re, datetime
    cut = (datetime.datetime.utcnow() + datetime.timedelta(hours=9) - datetime.timedelta(days=3)).strftime('%Y-%m-%d')
    n = 0
    for a in items:
        if n >= limit or ('inc' in a and a['inc'].get('v') == 2) or (a.get('at') or '') < cut or not re.search(INC_RE, a['t']) or re.search(INC_NO, a['t']):
            continue
        n += 1
        try:
            a['inc'] = inc_parse(a['t'] + ' . ' + _body(_decode(a['url'])), a.get('at') or '')
        except Exception:  # noqa: BLE001 — 본문을 못 받으면 제목만(다음 갱신 때 본문 다시 시도)
            a['inc'] = inc_parse(a['t'], a.get('at') or ''); a['inc'].pop('v', None)
    return n


def news(x):
    """진화 중 산불 관련 최신 기사(제목·언론사·시각)와 제목 속 숫자(진화율·헬기·인력·대피·영향구역)."""
    import re
    parts = x['addr'].replace('강원특별자치도 ', '').split()
    city0 = re.sub(r'(시|군)$', '', parts[0]) if parts else ''
    items = [a for a in rss('%s 산불 %s' % (city0, SITES))   # 기사 제목은 보통 「강릉 산불」처럼 시·군 이름만 씀
             if not (a['at'] and a['at'][:10] < (x['at'] or '')[:10])   # 발생 전 기사(지난 산불)는 뺌
             and re.search(r'산불|불길|진화|대피|헬기', a['t']) and re.search(city0 or '산불', a['t'])]   # 이 산불과 상관없는 기사 뺌
    items.sort(key=lambda a: a['at'], reverse=True)
    city = re.sub(r'(시|군)$', '', parts[0]) if parts else '산불'
    for a in items[:4]:   # 최신 기사 4개는 본문까지(가용 현황은 보통 본문에 있음)
        try:
            a['real'] = _decode(a['url'])
            txt = _body(a['real'])
            a['body'] = ' '.join(sn for sn in re.split(r'(?<=[.다])\s', txt) if (city in sn or '산불' in sn) and re.search(r'진화|헬기|인력|장비|대피|영향구역', sn))[:3000]
            __import__('time').sleep(1)
        except Exception:  # noqa: BLE001
            a['body'] = ''
    nums = {}
    for a in items:   # 최신 기사부터, 항목마다 처음 나온 숫자(제목 → 본문)
        for k, pat in NUMS:
            if k in nums:
                continue
            m = re.search(pat, a['t']) or re.search(pat, a.get('body') or '')
            if m:
                nums[k] = {'v': next(g for g in m.groups() if g), 'src': a['src'], 'at': a['at']}
    for a in items:   # 「주불 진화(완료)」 기사가 나오면 진화율 100%
        if re.search(r'주불\s*(?:을|이)?\s*(?:모두\s*)?(?:진화|잡)', a['t'] + ' ' + (a.get('body') or '')[:600]) and not re.search(r'주불\s*진화\s*(?:에\s*)?(?:총력|중|작업)', a['t']):
            nums['rate'] = {'v': '100', 'src': a['src'], 'at': a['at']}
            break
    for a in items:
        a.pop('body', None)
        if a.get('real'):
            a['url'] = a.pop('real')
    return {'items': items[:6], 'nums': nums}


def ls_sig(d=None):
    """산사태(예보·예측·위기경보) 서명 — 산불 서명 뒤에 붙여 10분 감시에서 함께 봄. 실패하면 빈 값."""
    import hashlib
    try:
        import landslide
        return hashlib.md5(landslide.sig(d).encode()).hexdigest()[:10]
    except Exception:  # noqa: BLE001
        return ''


def ls_mark():
    """감시가 산사태를 확인한 시각을 data/ls_check.txt에 남김 — 자료가 안 바뀌어도 화면에 「몇 시 몇 분 확인」이 맞게 보이도록."""
    try:
        import store, datetime
        t = (datetime.datetime.utcnow() + datetime.timedelta(hours=9)).strftime('%Y-%m-%d %H:%M')
        store.put('data/ls_check.txt', t.encode(), 'text/plain')
    except Exception:  # noqa: BLE001
        pass


def ls_rain():
    """산사태 1분 감시가 필요한지 — 비가 와서 산림청 예보·예측·실황이 어디든(전국) 나와 있으면 1, 없으면 0."""
    try:
        import landslide
        d = landslide.fetch()
        return int(bool(d['forecast'] or d['expect'] or d.get('rltm') or d.get('forecast_all') or d.get('expect_all') or d.get('rltm_all')))
    except Exception:  # noqa: BLE001
        return 0


if __name__ == '__main__':
    d = fetch()
    if '--sig' in sys.argv:
        print(sig(d) + '|' + ls_sig())
    else:
        print(json.dumps(d, ensure_ascii=False)[:3000])
