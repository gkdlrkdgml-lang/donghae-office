"""자동 갱신 점검: 수집 결과(state.json)를 보고 오래 실패한 자료가 있으면 GitHub 이슈로 알립니다.

- 실패했고 마지막 성공이 2일 넘게 지난 자료 → 「⚠ AI 시장실 자동 갱신 점검」 이슈를 열거나 갱신(저장소 주인에게 메일이 갑니다)
- 모두 정상이면 열린 이슈를 닫습니다.
GH_TOKEN 이 없으면 결과만 출력합니다.
"""
import datetime as dt
import json
import re
import os
import subprocess
import sys

TITLE = '⚠ AI 시장실 자동 갱신 점검'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def gh(*a):
    return subprocess.run(['gh'] + list(a), capture_output=True, text=True)


def problems():
    p = os.path.join(ROOT, 'web', 'data', 'state.json')
    if not os.path.exists(p):
        return ['수집 결과 파일이 없습니다(수집이 중간에 멈춤)']
    st = json.load(open(p, encoding='utf-8')).get('status', {})
    now = dt.datetime.now()
    out = []
    for k, v in sorted(st.items()):
        if v.get('ok'):
            continue
        lo = v.get('last_ok')
        try:
            age = (now - dt.datetime.strptime(lo, '%Y-%m-%d %H:%M')).days if lo else 999
        except ValueError:
            age = 999
        if age >= 2:
            out.append('`%s` — 마지막 성공 %s · 오류: %s' % (k, lo or '없음', str(v.get('msg', ''))[:160]))
    return out


# 월별 자료가 늦어지는지: 매월 20일부터, (이번 달 - LAG달)보다 옛 달이면 「늦어짐」(성공이어도)
LAG = {'population': 1, 'vital': 1, 'youth': 1, 'waterq': 1, 'cars': 2, 'migration': 2, 'tasis': 2, 'demand': 2,
       'bokjiro': 2, 'port': 2, 'wipan': 2, 'power': 2}


def late():
    p = os.path.join(ROOT, 'web', 'data', 'state.json')
    if not os.path.exists(p):
        return []
    st = json.load(open(p, encoding='utf-8')).get('status', {})
    n = dt.date.today()
    if n.day < 20:
        return []
    out = []
    for k, lag in LAG.items():
        m = re.search(r'20\d{4}', str((st.get(k) or {}).get('msg') or ''))
        if not m:
            continue
        y, mo = n.year, n.month - lag
        while mo < 1:
            y, mo = y - 1, mo + 12
        if m.group() < '%04d%02d' % (y, mo):
            out.append('`%s` — 최신 %s월분에서 멈춤(%04d년 %d월분이 나왔어야 함) · %s' % (k, m.group()[4:].lstrip('0'), y, mo, str((st.get(k) or {}).get('msg'))[:80]))
    return out


def report(items, extra=''):
    body = '\n'.join(['자동 수집에서 2일 넘게 갱신되지 않았거나 새 달 자료가 늦어진 자료가 있습니다. 확인 시각 %s' % dt.datetime.now().strftime('%Y-%m-%d %H:%M'), ''] + ['- ' + x for x in items] + ([extra] if extra else []))
    print(body if items else '자동 갱신 점검: 모두 정상')
    sm = os.environ.get('GITHUB_STEP_SUMMARY')
    if sm:
        open(sm, 'a', encoding='utf-8').write('## 자동 갱신 점검\n\n' + (body if items else '모두 정상') + '\n')
    if not os.environ.get('GH_TOKEN'):
        return
    r = gh('issue', 'list', '--state', 'open', '--search', TITLE + ' in:title', '--json', 'number', '-q', '.[0].number')
    num = r.stdout.strip()
    if items:
        if num:
            gh('issue', 'edit', num, '--body', body)
        else:
            gh('issue', 'create', '--title', TITLE, '--body', body)
    elif num:
        gh('issue', 'close', num, '--comment', '모두 정상으로 돌아와 닫습니다 (%s)' % dt.datetime.now().strftime('%Y-%m-%d %H:%M'))


DIGEST = '📬 대시보드 매일 아침 갱신 소식'
DAILY = {'fire', 'rail', 'weather', 'air', 'cnctr', 'wq', 'wx_year', 'air_year', 'bus', 'parking', 'ev', 'taxi', 'events', 'festivals', 'places', 'licenses'}   # 매일 바뀌는 것 → 한 줄로 묶어 알림
NAME = {'fire': '산불', 'rail': '철도', 'weather': '날씨', 'air': '대기', 'cnctr': '혼잡', 'wq': '수질', 'wx_year': '올해 기상', 'air_year': '올해 대기', 'bus': '버스', 'parking': '주차', 'ev': '전기차 충전', 'taxi': '택시', 'events': '행사', 'festivals': '축제', 'places': '관광지', 'licenses': '인허가',
        'population': '인구 현황', 'vital': '출생·사망 신고', 'youth': '청년·고령 인구', 'migration': '전입·전출', 'dong_population': '행정동 인구', 'age': '연령별 인구',
        'stores': '상가 신규·폐업', 'cars': '자동차 등록', 'power': '전력 사용', 'demand': '전력 수요', 'tasis': '교통 통계', 'employ': '고용', 'economy': '지역 경제(GRDP)',
        'eco_ind': '경제 지표', 'finance': '예산', 'finance_final': '결산', 'bokjiro': '복지 서비스', 'social': '복지 시설·수급', 'visitors': '관광 방문자', 'attr': '관광지 방문',
        'water': '상하수도 통계', 'ordin': '조례', 'hospitals': '의료기관', 'tsafe': '교통안전', 'death': '사망 분석', 'apt': '아파트 거래', 'port': '항만', 'rail': '철도',
        'waterq': '수돗물 수질검사', 'waterfee': '상하수도 요금'}


def short(v, k=None):
    """「2026-10-30까지 …」, 「202610 기준 18개 시·군」 → 날짜·기간만 짧게."""
    import re
    m = re.search(r'(20\d\d)[-.]?(\d\d)[-.]?(\d\d)?', str(v))
    if not m:
        return str(v)[:30]
    if k == 'employ':   # 지역별고용조사: 01 상반기, 02 하반기
        return '%s년 %s반기' % (m.group(1), '상' if m.group(2) == '01' else '하')
    return '%s년 %d월' % (m.group(1), int(m.group(2))) + (' %d일' % int(m.group(3)) if m.group(3) and len(m.group(0)) > 6 else '')


KPEND = 'cache/kakao_pending.json'   # 카톡을 못 보냈으면 여기 두고 다음 갱신 때 다시 보냄


def kakao_send_all(msgs):
    """카톡 보내기: 3번까지 다시 시도(10초·30초 쉬고). 끝내 실패하면 저장해 두고 다음 갱신 때 다시 보냄."""
    import time
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import kakao, store
    last = None
    for i in range(3):
        try:
            tok = kakao.access()
            for m in msgs:
                kakao.send(m, tok)
            print('카카오 보냄 %d통' % len(msgs))
            try:
                store.put(KPEND, b'[]', 'application/json')
            except Exception:  # noqa: BLE001
                pass
            return True
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep([10, 30, 0][i])
    store.put(KPEND, json.dumps(msgs, ensure_ascii=False).encode('utf-8'), 'application/json')
    print('카카오 실패(다음 갱신 때 다시 보냄): %s' % last)
    return False


def kakao_retry():
    """지난번에 못 보낸 카톡이 있으면 다시 보냄(매 갱신)."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import store
        raw = store.get(KPEND)
        msgs = json.loads(raw) if raw else []
        if msgs:
            kakao_send_all([m if m.startswith('(늦게') else '(늦게 보냄) ' + m for m in msgs])
    except Exception as e:  # noqa: BLE001
        print('카카오 다시 보내기 실패: %s' % e)


def digest():
    p = '/tmp/digest.json'
    if not os.path.exists(p):
        return
    d = json.load(open(p, encoding='utf-8'))
    items = [x for x in d['items'] if x[0] not in DAILY]
    daily = [NAME.get(x[0], x[0]) for x in d['items'] if x[0] in DAILY]
    rail = [x[2] for x in d['items'] if x[0] == 'rail']
    if rail:
        m = re.search(r'동해 (\d+)편', rail[0])
        if m:
            daily[daily.index('철도')] = '철도(동해 %s편)' % m.group(1)
    dline = ('매일 갱신: ' + ', '.join(daily)) if daily else ''
    lines = ['- **%s**: %s → %s' % (NAME.get(k, k), short(a, k) if a else '-', short(b, k)) for k, a, b in items]
    if dline:
        lines.append('- ' + dline)
    body = '### %s 아침 · 대시보드에서 바뀐 자료\n\n' % d['date'] + ('\n'.join(lines) if lines else '어제 아침 이후 새로 바뀐 자료는 없습니다.') + \
        '\n\n<sub>https://gkdlrkdgml-lang.github.io/donghae-office/</sub>'
    print(body)
    try:   # 카카오톡 나에게 보내기(설정돼 있으면)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import kakao
        d8 = d['date'][5:].replace('-', '/')
        lines = ['· %s → %s' % (NAME.get(k, k), short(b, k)) for k, a, b in items] + (['· ' + dline] if dline else [])
        lines = lines or ['어제 이후 바뀐 자료 없음']
        lt = [re.sub(r'`', '', x).split(' · ')[0] for x in late()]   # 월별 자료가 늦어지면 카톡에도
        lines += ['⚠ 늦어짐: ' + x for x in lt]
        msgs, cur = [], '📬 %s 대시보드 갱신' % d8
        for ln in lines:   # 카톡 글자 수 제한(200자) → 넘치면 나눠 보냄
            if len(cur) + 1 + len(ln) > 190:
                msgs.append(cur); cur = '(이어서)'
            cur += '\n' + ln
        msgs.append(cur)
        kakao_send_all(msgs)
    except Exception as e:  # noqa: BLE001
        print('카카오 실패: %s' % e)
    if not os.environ.get('GH_TOKEN'):
        return
    num = gh('issue', 'list', '--state', 'open', '--search', DIGEST + ' in:title', '--json', 'number', '-q', '.[0].number').stdout.strip()
    if not num:
        r = gh('issue', 'create', '--title', DIGEST, '--body', '매일 아침 첫 수집이 끝나면, 대시보드에서 새 기간·값으로 바뀐 자료만 이 이슈에 댓글로 남깁니다. 이 이슈를 닫지 마세요.')
        num = r.stdout.strip().rsplit('/', 1)[-1]
    gh('issue', 'comment', num, '--body', body)


if __name__ == '__main__':
    if not os.path.exists('/tmp/digest.json'):
        kakao_retry()
    digest()
    if '--stale' in sys.argv:   # 감시: 수집이 오래 안 돌았을 때
        report(['정상 수집이 %s시간째 없습니다. GitHub 예약 실행이 밀린 것으로 보여 감시가 수집을 다시 시작했습니다.' % sys.argv[-1]])
    else:
        report(problems() + late())
