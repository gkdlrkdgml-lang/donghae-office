"""관광데이터랩 웹사이트 점검(probe only=dl5): 화면이 쓰는 자료 기간·방문자 호출을 찾아 실제로 불러 봄."""
import re
import json
import urllib.request
import urllib.parse
import ssl

B = 'https://datalab.visitkorea.or.kr'
UA = {'User-Agent': 'Mozilla/5.0', 'X-Requested-With': 'XMLHttpRequest', 'Referer': B + '/datalab/portal/loc/getAreaDataForm.do'}


def get(u):
    req = urllib.request.Request(B + u, headers=UA)
    return urllib.request.urlopen(req, timeout=40, context=ssl.create_default_context()).read().decode('utf-8', 'replace')


def post(u, data):
    req = urllib.request.Request(B + u, data=urllib.parse.urlencode(data).encode(), headers=dict(UA, **{'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8'}))
    return urllib.request.urlopen(req, timeout=40, context=ssl.create_default_context()).read().decode('utf-8', 'replace')


def run(say):
    t = get('/datalab/portal/loc/getAreaDataForm.do') + get('/js/portal/loc/local.js')
    k = t.find('var dayEnd = data.list[0].endDteVal')
    seg = t[max(0, k - 2500):k]
    say('[D5] before ' + re.sub(r'\s+', ' ', seg)[-1500:])
    # 그 앞의 qid·url
    qs = re.findall(r"qid['\"]?\s*:\s*['\"]([A-Za-z0-9_]+)", seg)
    us = re.findall(r"url\s*:\s*['\"]([^'\"]+)", seg)
    say('[D5] qid %s url %s' % (qs[-3:], us[-3:]))
    for q in qs[-2:]:
        for u in (us[-1:] or ['/visualize/getTempleteData.do']):
            try:
                r = post(u, {'qid': q})
                say('[D5] %s %s → %s' % (u, q, r[:700]))
            except Exception as e:  # noqa: BLE001
                say('[D5] %s %s 실패 %s' % (u, q, str(e)[:150]))


def run6(say):
    for u in ('/portal/getSrchDteDivInitVal.do', '/datalab/portal/getSrchDteDivInitVal.do'):
        try:
            r = post(u, {'menuGrpCd': '1', 'menuCd': '10102030000002020091512'})
            say('[D6] %s → %s' % (u, r[:1500]))
        except Exception as e:  # noqa: BLE001
            say('[D6] %s 실패 %s' % (u, str(e)[:150]))


def run7(say):
    r = json.loads(post('/portal/getSrchDteDivInitVal.do', {'menuGrpCd': '1', 'menuCd': '10102030000002020091512'}))
    for x in r.get('list') or []:
        say('[D7] tab=%s 주기=%s 기간 %s~%s 기본 %s~%s' % (x.get('tabDiv'), x.get('cyclDiv'), x.get('bgngDteVal'), x.get('endDteVal'), x.get('bgngStngVal'), x.get('endStngVal')))


def run8(say):
    """일별 더한 누계 시험: 11/1~11/10 시·군별 합(외지인·외국인) + 전년 같은 기간"""
    import life
    for a, b in (('20261101', '20261110'), ('20251101', '20251110')):
        rows = life._visit_rows(a, b)
        agg = {}
        for r in rows:
            n = str(r.get('signguNm'))
            if '강릉' in n or '동해' in n:
                d = str(r.get('touDivCd') or r.get('touDivNm'))
                agg.setdefault(n, {}).setdefault(d, 0)
                agg[n][d] += float(r.get('touNum') or 0)
        say('[D8] %s~%s %s' % (a, b, {k: {d: round(v) for d, v in x.items()} for k, x in agg.items()}))


def run9(say):
    """국세통계포털 우리동네가게: 11월이 원천에 있는지"""
    import sources
    for m in ('202610', '202611'):
        try:
            v = sources._tasis_map(m, '00')
            say('[TS] %s 시·군 %d %s' % (m, len(v or {}), str(list((v or {}).items())[:3])))
        except Exception as e:  # noqa: BLE001
            say('[TS] %s 실패 %s' % (m, str(e)[:200]))


def run10(say):
    """동해시시설관리공단 운영현황 페이지(https://www.dhsisul.org/operation/) 내용 보기"""
    import re, common as _cm
    url = 'https://www.dhsisul.org/operation/'
    txt = None
    for how, f in (('direct', lambda: _cm.http_get(url, {}, tries=1, timeout=30)), ('kr', lambda: _cm.kr_get(url, {}))):
        try:
            txt = f(); say('[DS] %s ok len=%d' % (how, len(txt))); break
        except Exception as e:  # noqa: BLE001
            say('[DS] %s 실패 %s' % (how, str(e)[:200]))
    if not txt:
        return
    for m in re.findall(r'<(?:script|link|iframe|img)[^>]+(?:src|href)=["\']([^"\']+)', txt)[:60]:
        say('[DS] ref ' + m)
    for m in re.findall(r'(?:fetch|axios\.get|\$\.ajax|url\s*:)\s*\(?["\']([^"\']+)', txt)[:30]:
        say('[DS] api ' + m)
    body = re.sub(r'<script[\s\S]*?</script>|<style[\s\S]*?</style>', ' ', txt)
    body = re.sub(r'<br\s*/?>|</(?:tr|p|div|li|h\d)>', '\n', body)
    body = re.sub(r'<[^>]+>', ' ', body)
    body = re.sub(r'[ \t\r\f\v]+', ' ', body)
    lines = [l.strip() for l in body.split('\n') if l.strip()]
    for l in lines[:400]:
        say('[DT] ' + l[:300])
    say('[DS] raw head ' + txt[:1500].replace('\n', ' '))


def run11(say):
    """시설관리공단 운영현황 자료 파일"""
    import common as _cm
    for u in ('https://www.dhsisul.org/operation/data/operation.json', 'https://www.dhsisul.org/operation/operation-data.php'):
        try:
            t = _cm.http_get(u, {}, tries=1, timeout=30)
            say('[DJ] %s len=%d' % (u, len(t)))
            for i in range(0, min(len(t), 12000), 900):
                say('[DJ] ' + t[i:i + 900].replace('\n', ' '))
        except Exception as e:  # noqa: BLE001
            say('[DJ] %s 실패 %s' % (u, str(e)[:200]))
