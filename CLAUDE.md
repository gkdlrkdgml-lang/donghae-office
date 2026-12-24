# 동해시 AI 시장실 — 작업 인계 메모 (Claude용)

사용자: 강희(동해시 안전과). **존댓말**, 짧고 바로 해결하는 답을 선호. 만든 결과는 묻지 말고 바로 보여 주기.

## 무엇인가
- 1920×1080 TV용 시장실 대시보드. 사이트: https://gkdlrkdgml-lang.github.io/donghae-office/
- `collect/` 파이썬 수집기 → GitHub Actions(`collect.yml`)가 돌며 `web/data/data.js`를 만들고 Pages로 배포.
  `gh workflow run collect.yml -f mode=force`: 캐시(stale) 무시하고 모든 API 다시 호출(--force-all, 보고 전 점검용, 30분 넘게 걸릴 수 있음). 매주 월 03:17 예약으로도 자동 실행. 월·분기 통계(economy·eco_ind·social·water·employ)는 7일마다 다시 받음(2026-11-24, 예전 15~30일).
  **push만으로는 다시 배포되지 않음** → `gh workflow run collect.yml --ref main` (돌고 있는 실행이 끝난 뒤).
- 화면은 `web/index.html` 한 파일(바닐라 JS). 2026-11-25: 메뉴는 둘째 줄(25px 굵게), 항만(경제 다음)·철도 탭 추가, 흘러가기는 윗줄 단추, settings menu `more: true` 탭(상하수도)은 윗줄 「더보기 ▾」 목록. 탭 순서: 한눈에 보기, 인구(id admin), 경제, 보건 및 의료, 복지, 관광, 예산, 토지 및 건축, 교통, 농업 및 수산(10번, 사용자 지정), 환경, 상하수도, 에너지·전력, 흘러가기(액자는 2026-11-23 사용자 요청으로 메뉴에서 뺌, 화면 코드는 남음). 메뉴 간격 gap 7px·padding 6px(더 넓히면 1920 폭을 넘음).
- 인쇄(2026-11-23): 위쪽 줄 오른쪽 🖨 단추(#printBtn) → `dhPrint()`가 지금 보이는 탭을 A4 가로 1장(@media print, #stage zoom 0.562, 비서실장·설치 단추 숨김), 파일 이름 「동해시 AI 시장실 탭 아래탭 날짜」. 위쪽 줄이 딱 1920px(header padding 18px, hright gap 9px) — 더 넣으면 넘침.
- 흘러가기(`screenFlow`): 메뉴·아래 탭을 골라 정해진 간격(10초~2분)으로 계속 돌림. 선택·진행은 localStorage `dh_flow`(30분 새로 고침 뒤에도 이어서). 아래 탭은 `.title .subtabs button` 또는 `[data-subtab]` 글자로 찾아 누름. 메뉴·아래 탭을 사람이 누르거나 Esc·스페이스·「멈춤」이면 멈춤.
- 지표 정의: `config/settings.json` indicators(dir: 1 높을수록 좋음, -1 낮을수록 좋음, 0 판정 안 함). 순위는 **좋은 쪽이 1위**.
- 수집 결과 캐시는 `L[key]['at']`, `stale(key, days)`로 다시 받을지 결정.

## 꼭 지킬 규칙
- **정확한 값만.** 가짜·추정 숫자 금지(예측은 「예상치」로 분명히 표시). 자료 없는 메뉴는 숨김.
- **가능한 한 2026년 최신 자료**, API로 자동 수집(수동 입력 지양). 연도·기간을 화면에 정확히 표시.
- 지역을 누르면 그 지역 + 동해·강원 평균 비교. 18개 시·군 비교를 중요하게 봄.
- 흰색·네이비·컬러풀 디자인, 제목은 한 줄. 크게 보기에서 수치가 보이게.
- API 키는 **GitHub Secrets에만**(채팅에 붙이지 않기). 공공데이터포털 키(`DATA_GO_KR_KEY`)는 **Encoding 키** → 코드에서 `urllib.parse.unquote()` 한 뒤 보낼 것(안 그러면 「등록되지 않은 서비스키」).
- 한국 정부 사이트는 작업 환경에서 직접 안 열림 → `collect/probe.py`에 시험 코드를 넣고 `gh workflow run probe.yml` 후 로그를 grep.
- 커밋: `git -c user.name="강희" -c user.email="gkdlrkdgml-lang@users.noreply.github.com" commit ...`

## 주요 자료원(이미 연결됨)
KOSIS(여러 표), 국세통계포털 TASIS(월별 가동·신규 사업자), 행안부 인허가 API(음식점·숙박 개업·폐업),
소상공인 상가정보(분기 목록 → `web/data/stores_snap.json`과 비교해 폐업 계산, 첫 폐업 숫자는 12월 기준 목록이 나오면),
복지로 복지통계, 심평원·NMC 의료기관, 관광자원통계 GW(`B551940`, 유료관광지 월 입장객),
환경부 상·하수도 통계, 지방공기업 경영정보, 기상청 ASOS 일자료, 에어코리아 대기오염통계(7월~만 제공), 국립환경과학원 수질 DB.

## PWA(2026-11-22)
- `web/manifest.webmanifest`(display fullscreen, 아이콘 img/icon-192·512·mask-512), sw.js(같은 출처만 캐시, CACHE v3). Chrome·Edge에서 설치하면 주소창 없이 전체 화면 → 1920×1080 무대(#stage, 화면에 맞춰 확대·축소)가 꽉 참.
  `web/install.js`(DHInstall): 화면 왼쪽 아래 「⤓ 바탕화면에 설치」 단추(#pwaBtn, 앱으로 열었으면 숨김) + 로그인 창 아래 링크. 사용자 요청: 안내 말고 바로 설치 → 단추는 브라우저가 설치 가능하다고 알려 줄 때(beforeinstallprompt)만 보이고 누르면 바로 설치 창. 아이패드·아이폰만 예외(설치 API가 없어 공유→홈 화면에 추가 안내).

## 전체 로그인 잠금(2026-11-22, 무료 방식)
- 시장실 화면(`index.html`)은 `web/auth.js`가 먼저 로그인 → 승인 계정(role viewer 보기 전용·admin·super)만 열림. 세션은 `dh_admin_auth`(admin.html과 공유), 클라이언트는 `window.DH_SB` 하나.
- 자료는 **GitHub에 없음**: `collect/store.py`가 Supabase 비공개 버킷 `dash`에 `data/data.json.gz`(화면 자료, 승인 계정 읽기)·`cache/*.json.gz`(state·stores_snap, 서버 키만) 올리고 받음. collect.yml이 pull → run → push, Pages 올리기 전 `web/data` 삭제. `web/data/`는 .gitignore.
- 화면은 저장소에서 받아 gzip 풀어 `window.DONGHAE_DATA`; 실패 시 Cache API `dh-data-v1`의 마지막 자료.
- Edge Function `land`도 승인 계정 JWT 필요. 잠금 점검: `gh workflow run probe.yml -f only=lock`(임시 보기 전용 계정 만들어 시험 후 삭제).
- 새 TV·PC는 한 번 로그인. 계정은 admin.html 「관리자 관리」에서 역할 「보기 전용」 지정. 정책 SQL: `supabase/lock.sql`.
- git 예전 기록에는 잠금 전 자료가 남아 있음(사용자가 지우라고 하지 않음).

## 관리자 입력 — 아이디·비밀번호 방식(2026-11-22 바꿈, Supabase)
- 사용자 요청: 관리자 아이디를 만들어 관리자(약 15명)가 로그인해서 동해시 자료(행정·경제, 기준일별)를 넣게.
- `web/admin.html`: 아이디·비밀번호 로그인 / 가입 신청 → 최고관리자가 승인·분야(행정 admin, 경제 economy) 지정·사용 중지·비밀번호 초기화.
  아이디는 `아이디@dh-office.local`(안 되면 `@dh-office.example.com`) 이메일로 Supabase Auth에 저장. 맨 처음 가입자 = 최고관리자(super).
- Supabase 연결 정보: `web/admin-config.js`(url, anon 공개키). DB 구성: `supabase/setup.sql`(profiles, entries, RLS, admin_set_password).
  Supabase 설정에서 Authentication → Email → 「Confirm email」 꺼야 함.
- 반영: `collect/admin_sync.py`가 service_role 키(GitHub Secret `SUPABASE_SERVICE_KEY`)로 entries를 받아 `manual/admin_input.json`(예전 형식)으로 만듦 →
  `run.py`의 `apply_admin_input()`이 build 때 복사본에만 덮어씀(동해 총인구·세대·남녀, 65세·15~64세 → 고령·생산연령 비율 재계산, 동별, admin_live).
  `.github/workflows/admin_watch.yml`이 10분마다 바뀜(state.json `admin_sig`)을 보고 `collect.yml mode=admin` 실행.
  (예약 실행은 GitHub가 10분 간격을 지키지 않음 — 실제 4~7시간.) → 2026-11-23: admin.html 저장·삭제 때 `rebuildNow()` → Supabase 함수 `rebuild`(admin·super JWT, 1분 1회) → GitHub API로 collect.yml mode=admin 실행. GitHub 토큰은 Secret `GH_DISPATCH_TOKEN`(fine-grained, 이 저장소 Actions 읽기·쓰기) → deploy_functions가 Supabase 비밀값으로 넣음. 토큰 없으면 「몇 시간 안에 반영」 안내.
- 입력값 적용 규칙: 기준일이 공식 최신 달(인구·동별·인구변동) 또는 고용률 공식 반기 끝날보다 늦을 때만 사용, 아니면 API 값.
  고용 입력이 공식 반기보다 이르면 고용률·취업자만 버리고 일자리 사업 참여자·일자리 창출(공식 자료 없음)은 그대로 씀.
  동별 입력: 법정동(A.dongs) + 행정동은 dong 데이터 안 `_admm`{행정동:{total, age65}} → A.admm 덮어씀(행정동 3D 지도·행정동 표, 고령 비율 재계산, prev_total=공식 최신 달 값, 입력 안 한 동은 prev_total 비움), A.admm_live={date, official_ym}.
  인구 비교 화면 제목·KPI는 관리자 입력일 때 「동해시는 날짜 기준 관리자 입력」, 「10월보다」「2025년 10월보다」로 표시(지난달·1년 새 대신).
  인구는 공식 최신 달 대비(「10월 대비」) + 「지난 입력(날짜)보다」 증감 표시. 인구 증감률(전년 대비) 순위는 공식값 유지(같은 날짜 1년 전 값이 없어서).
- 인구 입력 칸 「1인가구」(hh1 → A.vital.hsmb.cur[동해].one, prev=공식, hsmb.live=날짜) · 「청년 19~34세」(age19_34, 2026-11-23 사용자 요청) → A.youth.cur.youth(청년층 카드), 15~64세는 선택. admin.html 경고: 15~64세가 총인구 40% 미만·행정동 합계(인구·65세 이상)가 시 전체와 다르면.
- 입력 칸 미리 채우기(2026-11-23 사용자 요청): 로그인 뒤 칸이 비어 있으면 분야마다 가장 최근 입력을 불러옴(loadLast, 기준일=가장 최근 입력 날짜) + 안내 #loadedNote, 고친 칸은 노란색(input.chg, base 스냅샷). 「최근 입력 불러오기」「칸 모두 비우기」 단추.
- admin.html 맨 위 「지금 시장실 화면에 나오는 동해시 값」(drawNow: 총인구·세대·출생사망·취업자·일자리 사업 참여자·일자리 창출·고용률, 공식/관리자 입력 출처 표시) + 저장된 입력 표에 「시장실 반영」 칸(status: 반영 중 / 공식 자료가 더 최신→공식 값 / 반영 대기 / 더 최근 입력이 반영 중). D.admin_live·D.admin.ym·life.employ.period로 판단. 사용자: 반영된 입력이 없어 헷갈린다고 해서 만듦.
- 동해시 로고(왼쪽 위)를 누르면 admin.html로 감(숨은 버튼). 글자 「동해시 AI 시장실」(#appTitle)을 누르면 새로 고침(F5와 같음). 시험: `gh workflow run probe.yml -f only=supabase` (명단·입력 확인).

## 국토·건축 탭(2026-11-22 만듦) — `web/land.js`
- 부지 검토(로그인 없이 — 사용자가 이력·로그인 불필요하다고 함. 최근 검토는 브라우저 localStorage `dh_land_recent`에만): 지번·도로명·PNU → 브이월드(브라우저 JSONP: 지오코더·연속지적·토지이용계획·토지특성·토지임야)
  + 건축물대장은 Supabase Edge Function `land`(supabase/functions/land, 승인 계정 JWT 필요 + IP당 10분 60회, DATA_GO_KR_KEY는 Supabase 비밀값) → 신호등 판정·근거 조문·토지이음 링크·1장 브리핑(인쇄).
  브이월드는 GitHub 서버(해외)에서 막힘 → 반드시 브라우저에서 호출. 판정 규칙은 참고자료/신호등 엔진 + 동해시 조례 원문 수치. 사용자 요청: 「도시과 확인 필요」 같은 문구 넣지 말 것(근거·원본을 최대한 보여 주기).
- 지도 레이어(2026-11-22): 브이월드 WMS(EPSG:900913, STYLES=레이어명) 켜고 끄기 — 연속지적·도시계획도로(lt_c_upisuq151)·상수원보호(lt_c_um710)·법정동(lt_c_ademd)·시군경계·용도지역·지구단위·산업단지, 일반/항공사진(WMTS Satellite+Hybrid). 선택은 localStorage `dh_land_layers`.
  레이어 이름 출처: UrbanWatcherKr/korean-land-mcp, clazic/vworld(.2ddata_cache). **경제자유구역 레이어는 브이월드에 없음** → 토지이용계획 목록의 「경제자유구역」으로 판정만. 과거 항공사진은 공개 API 없음 → 국토정보플랫폼·카카오맵 링크.
  상수원보호구역은 `near('LT_C_UM710', 필지, 3km)`로 경계까지 거리 계산(안=빨강, 1km 이내=노랑, 그 밖=참고, 없음=초록). 토지이용계획 규칙(RULES)에 공장설립제한·수질보전특별대책·접도·홍수관리·자연공원·백두대간·경자구역 등 추가.
- 검토 이력: 서버 저장 안 함(표 `site_reviews`는 만들어 두었으나 미사용). SQL은 `gh workflow run db_sql.yml -f file=…`로 실행(SUPABASE_ACCESS_TOKEN).
- 예정 용도 판정(2026-11-22): 동해시 조례 별표 1~22(시행령+조례 통합 「건축할 수 있는/없는 건축물」, 한글 파일)를 류주임 **kordoc**(npx, `collect/hwp.py`, 워크플로에 setup-node)으로 읽어 `ordin.regions.동해.uses`에 저장 → land.js `useJudge`가 건축법 시행령 별표 1 호 번호로 판정(있는 목록: 없음=빨강, 조건=노랑 / 없는 목록: 없음=초록, 조건=노랑), 해당 조항 원문 표시. 자연취락지구면 별표 22도 판정.
  세부 용도(SUBS: 건축법 시행령 별표 1의 목 글자+낱말, 「제외」 괄호·「중」 목록·「같은 호 가목부터 라목」 해석) + 바닥면적·층수·도로폭 입력(도로폭 없으면 토지특성 도로접면 광대 25+/중로 12~25/소로 8~12/세로 8 미만으로 판단) → ✔/✖ 표시. 지구단위계획·개발제한구역·특정용도제한·개발진흥지구면 초록을 노랑으로 낮추고 우선 적용 법조 표시. 별표 형식 바뀌면 `uses_v` 올려 다시 읽기. 22개 표 대조: `probe.yml -f only=annex3`.
  남는 조건: 「주거지역으로부터 5m 밖」은 브이월드 LT_C_UQ111(300m 안) 주거지역 경계 거리로 자동(필지 경계 기준, 「주택 밀집지역」은 자동 안 함), 그 밖의 조건은 판정 칸 안 「조건 갖춤/못 갖춤」「해당함/해당 안 함」 단추(qAns, 화면 안에서만 기억)로 사람이 고르면 다시 판정.
  걸침 면적: zoneShares(필지 안 70×70 격자점 × LT_C_UQ111 경계) → 제84조 가중 건폐율·용적률(rule.mixed), 필지 안 주거지역이 100㎡ 이하면 「경계 어긋남 조각일 수 있음」 안내를 단추 옆에. 검토가 끝나면 「판정 근거」 칸을 빨갛게 5번 깜빡이고 「👇 여기를 꼭 확인하세요」(6초).
- 3D 보기(2026-11-22): 지도 오른쪽 위 빨간 「🏢 3D로 보기」 단추(아래 줄에 두면 칸 밖으로 밀려 안 보였음) → `open3D`(MapLibre 4.7.1, `web/vendor/maplibre`, 처음 누를 때만 불러옴). 브이월드 LT_C_SPBD(도로명주소 건물, 250m, size 1000) 지상층수(gro_flo_co 추정 — 실제 속성명 미확인, 없으면 1층으로 표시하고 경고) × 3.3m로 세움, 검토 필지 건물은 빨강·건축물대장 높이(heit). 배경은 브이월드 Base 타일(안 되면 OSM). #stage 밖 body에 붙임(확대·축소 때문에).
  3D 건물 정보: 마우스 올리기 또는 누르기(태블릿) → 말풍선(Popup closeOnClick:false, 누르면 고정·빈 곳 누르면 닫힘). 지도 칸 mwrap에 isolation:isolate(3D 단추 z-index가 「크게 보기」 창 위로 올라오던 문제, 2026-11-23).
  CAD 도면: 3D 창 「📐 CAD 도면 올리기(DXF)」 → `vendor/dxf/dxf-parser.js`(MIT)로 브라우저 안에서만 읽음(서버 저장 안 함). 닫힌 폴리라인 큰 순 12개 중 외곽선 고르기, 단위 $INSUNITS(없으면 크기로 mm/m 추정), 층수·층고·회전·동서/남북 이동 → 파란 건물로 세우고 건축면적·연면적(예상치)·건폐율·용적률(조례 한도 비교, 걸침이면 가중값)·대지 경계 안 여부 표시. 도면 건물이 있으면 기존 빨간 건물은 숨김. DWG는 DXF로 저장해서 올려야 함.
- 조례 비교: `collect/landlaw.py`가 18개 시·군 도시계획(군계획) 조례에서 용도지역별 건폐율·용적률 추출(주 1회, LAW_OC). 일부 시·군은 조문 형식이 달라 몇 개 용도지역 값이 빠짐(원주·홍천·화천·인제 상업지역 용적률 등) → 빠진 곳은 비교에서 제외(추정 안 함).
- Edge Function 배포: `supabase/functions/**` 고치고 push하면 deploy_functions.yml이 자동 배포.
- 참고 코드: chrisryugj/archhub-mcp, korean-law-mcp (MIT). 다음 할 일: 국토·건축 현황 통계(노후·내진 미적용 추정·인허가, 18개 시·군 비교).

## AI 비서실장 이정후(화면 길잡이, 2026-11-22) — `web/guide.js` (화면 이름 표시: 「AI 비서실장 이정후」)
- 사용자 요청: AI 없이 「어디를 보세요」 정도만. 오른쪽 아래 비서실장 전신(150px)+말풍선 「저를 누르시면 원하시는 화면으로 모시겠습니다」(처음 6초만, 마우스 올리면 다시 — 사용자가 계속 떠 있으면 거슬린다 함) → 가운데 대화창(바깥 누르면 닫힘, 바로 가기 누르면 닫힘)(낱말 찾기 표 G → 메뉴·아래 탭 바로 가기). 숫자는 말하지 않음. 흘러가기(#flow 화면·#flowBadge 있을 때)·액자에서는 단추 숨김. 한눈에 보기에서는 오른쪽 아래 「판정 제외」 칸 대신 비서실장 칸(aidePanel, 누르면 대화창)이 있어 떠 있는 캐릭터는 숨김. 로그인 뒤 startApp 다음에 불러옴.
- 화면(메뉴+아래 탭)이 바뀔 때마다 말풍선 8초 — **시·군을 눌러 바꿀 수 있는 화면에서만**(rankList·colChart가 시·군 항목에 `data-reg="1"`, guide.js가 #view MutationObserver로 확인; 사용자: 인구는 「인구 비교」에서만). 문구(2026-11-23): 「왼쪽 순위표·막대의 시·군 이름을 누르면 그 시·군 자료 · 다시 누르면 동해시 · 제목 옆 둥근 단추로 세부 화면」, 토지 탭은 주소 넣고 검토·조례 비교 안내(guide.js TIP/TIP0, tabTip).
- 대화창을 열어도 터치 화면에서는 입력칸 자동 포커스 안 함(키보드가 바로 올라와서, 2026-11-23). 마우스만 있는 PC·TV만 자동 포커스.
- 캐릭터: 시장님 캐릭터(.blend, 블렌더 MCP로 사용자가 만듦)를 바탕으로 둥근 갈색 안경·정장·목걸이 공무원증, 주름 뺌(머리는 시장님 머리 그대로 — 새 머리는 사용자가 어색하다 함).
  그림 `web/img/aide.webp`(전신, 투명), `aide_face.webp`(버튼). 원본 .blend는 사용자에게 보냄(저장소에는 없음).

## 농업 및 수산 탭(2026-11-22) — `collect/agri.py`, index.html `screenAgriTabs`(아래 탭 농업/수산)
- KOSIS(KOSIS_KEY): 2025 농림어업총조사 확정(5년 주기 → prdSe **F**) DT_1AG25102(전·겸업 농가, B=계 / 경영주 연령), DT_1AG25501(가축), DT_1AG25411(과수), DT_1FS25103(해수면 어가), DT_1FS25113(어법), DT_1FS25115(어획 품종), DT_1FS25120(어선);
  해마다: DT_1EA1011(시군 농가·농가인구, 2024까지), DT_1EB002(시군 논밭 경지면적, 2025까지), DT_1YL20121(친환경 인증, 2025까지). 주 1회(stale 'agri' 7). 지표 ag_farms·ag_land·ag_old·ag_eco·fs_hh(dir 0).
- 사용자 요청: 최신 자료를 앞에, 18개 시·군 비교는 뒤(인구처럼). 아래 탭: 수협 위판 · 최신 → 농업 현황 → 수산 현황 → 비교 · 18개 시·군(screenAgriCmp).
- 수협 위판 `collect/wipan.py`: 공공데이터포털 15102792(활용신청 완료 2026-11-22, DATA_GO_KR_KEY) odcloud 달별 파일(swagger infuser.odcloud.kr/oas/docs?namespace=15102792/v1 제목 끝 날짜로 달 찾음),
  cond[산지조합코드::GTE]=305·LTE=312 = 강원 8개 수협(305 강원고성 306 동해시 307 삼척 308 속초 309 양양 310 대포 311 강릉시 312 원덕). 동해 25개월(어종·일별), 나머지 13개월. 지난 달 캐시, 한 번 6분. 위판장명 「동해 위판장」은 경남고성 수협이라 쓰지 않음.
- 농진청 병해충 예찰 `collect/ncpms.py`(GitHub Secret NCPMS_KEY, ncpms.rda.go.kr/npmsAPI/service, serviceType AA003, SVC51 회차 → SVC53 sidoCode=42 강원). **동해는 예찰 조사 지역이 아님** → 이웃 강릉(4215)·삼척(4223) 값을 「농업 현황」 왼쪽 위 칸에(동해 자료 아님 표시). 전국 예측 경보(SVC31)는 위험 단계 뜻이 확인 안 돼 안 씀.
- 15개 탭이라 위쪽 줄 메뉴 글자 14.5px·간격 좁힘, 「최종 갱신」은 두 줄.

## 국내 중계(2026-11-22) — `supabase/functions/kr`
- 해외(GitHub 서버) 접속이 막힌 국내 사이트를 Supabase 함수가 서울 지역(`x-region: ap-northeast-2`)에서 대신 부름. 서비스 키(SUPABASE_SERVICE_KEY)만 허용, 허용 주소만(lofin365 hub·portal 안내 화면·resources/js·데이터셋 안내 POST). `common.kr_get`, settings 소스에 `kr_relay: true`면 바로 해 보고 실패 시 중계.
- 지방재정365(재정자립도 당초 DCFCE·최종 JFIED, 예산 규모): **fyr(회계연도) 필수** → 해마다 따로 받음(당초 내년~2년 전, 최종 올해~2년 전), 못 받은 해만 manual/lofin_*.json. LOFIN_KEY 없으면 LOFIN_KEY_FINAL 사용(key_env_alt). 점검: `probe.yml -f only=lofin`.
- 회계별 세입예산: 지방재정365 hub **ARBGT**(fyr 필수, pfa_amt1 세입총계·2 일반·3 공기업특별·4 기타특별·5 기금, 원 → 백만원) 자동(내년~작년), manual/budget_accounts_*.json은 못 받은 해 대비용.
- 다른 지방재정365 API 찾는 법: data.go.kr 「지방재정365_○○」 페이지 「바로가기」 → pdtaId → 중계로 POST `/lf/pfinDtaOpen/dtst/dtstSvi/retvDtstDtsApi.do`(pdtaId) → 요청주소 hub 코드·인자·출력 항목이 나옴(probe `lofinlist` 참고).

## 시내버스 운수회사(2026-11-23)
- 전국버스업체표준데이터 `api.data.go.kr/openapi/tn_pubr_public_bus_corp_api`(활용신청 완료, DATA_GO_KR_KEY, 응답이 response 없이 {header, body:{items:{item}}}) → `tour.bus_corp` → L['buscorp'](주 1회). 시·군이 직접 올린 곳만(2026-11 강원 5곳: 동해·춘천·강릉·양양·철원). 동해: 강원여객 동해영업소 19대·동해상사고속 동해영업소 18대(시내+마을), 전세 3곳 69대, 2025-12-04 기준.
- 18개 시·군 모두: KOSIS 강원 기본통계 「업종별 운수업체」(211 DT_211002_J004, 2024까지, 시내·마을·시외·전세버스·택시 업체수·대수) → `tour.bus_firms` → L['busfirm'](주 1회). 군 지역 농어촌버스는 이 표에 없음 → 시·군 기본통계 표(SGG_TBL)에서 「농어촌버스」 있는 곳만(2026-11: 평창 2024·인제·양구 2023), 연도 표시. 카드·「버스·택시 운수업체」 표(표준데이터 없는 시·군)·18개 시·군 막대.
- 화면: 교통 › 시내버스 카드 「시내·마을버스 ○대」 + 「운수회사」 표(자료 없는 시·군은 정류장 순위). 사용자 결정: 공영제·민영제·준공영제는 공개 자료가 없어 **표시하지 않음**.

## 남은 일
- **전력 탭(「에너지·전력」) — 2026-11-21 만듦**: `collect/power.py`(한전 `KEPCO_KEY`, metroCd 51).
  계약종별·가구평균은 시·군 월별 25개월 보관(지난 달은 다시 안 받음), 산업분류는 최신 달만. 지표 pw_total·pw_house·pw_house_bill·pw_yoy·pw_ind_share(모두 dir 0).
  한전 서버가 자주 끊김(TLS timeout) → 한 번에 7분까지만 받고 나머지 달은 다음 실행에서 채움. 신재생(`renewEnergy.do`)은 아직 응답 못 받음 → 되면 추가.
  `gh workflow run probe.yml -f only=kepco`로 한전만 빠르게 점검 가능.
- **전자파(전파진흥원)**: `B552729/kcaApiService_emf/getEmfExposureIndex`, `B552729/KCCEWISLE/{bemf,meas,movebemf,fixbemf}` —
  신청은 승인됐으나 기관 서버가 504(연결실패). 살아나면 환경 탭에 추가.
- 쓰레기(폐기물) 2026년 자료는 공개 API 없음 → 동해시 자원순환 부서 월별 자료를 받으면 붙이기.
- 상수도 2025년 통계는 2027년 1월 공표 예정(자동 반영).
- **상하수도 최신화(2026-11-25 사용자 요청, 진행 중)**: K-water B500001 rwis 실시간 수질(waterQuality/list)·수위(waterLevel/list)·유량(waterFlux/waterFlux), ~~상수도시설(fcltySvc)~~ 신청 중지됨(2026-12-01 사용자 확인, 쓰지 않음), 법정수질(qltWtrSvc…) — 2026-11-25 23:54 활용신청, 첫 시험은 빈 응답(키 반영 대기·인자 확인 필요, probe `kwater`). 요금: 동해시 2026년 가정용 상수도 1,220원/톤·하수도 820원/톤(2025년 950·660) → sudo.dh.go.kr 요금표 주 1회 읽기 + 18개 시·군 가정용 요금 비교(표준데이터 15139217) + 월 15톤 예시. 끝나면 새 소식 「상하수도 최신 자료로 교체」.

## 최신 업데이트 알림(2026-11-25) — index.html `NEWS`
- 사용자 규칙: **탭·내용(볼거리)을 추가했을 때, 그리고 화면 자료를 더 최신 자료로 바꿨을 때**(예: 「상하수도 · 최신 자료로 교체(2026년 요금·실시간 수질)」) 공지. **이용자(시장님) 관점의 말**로 짧게. 내부 작업·준비 중·수집 방식 변경은 공지하지 않음. 작업이 끝나면 **꼭 NEWS에 넣고 id를 바꿔** 다시 뜨게 할 것.
- 자료는 **되도록 가장 최신**으로(2026년, 실시간·월별 우선), 화면에 기준일 표시.
- 항목은 **최대 5개**(새 항목을 넣으면 가장 오래된 것 삭제, 화면도 5개까지만). 설명은 **한 줄(약 30자 이내)** — 두 줄 넘어가면 보기 싫다고 함(넘치면 말줄임).
- 팝업 아래에는 항상 「📲 바탕화면에 설치」 줄(설치돼 있으면 숨김, DHInstall.open) — 사용자 요청으로 고정. 위쪽 줄에도 「📲 앱 설치」 단추(#instBtn).
- 항목 형식 [꼬리표, 제목, 설명, 바로가기] — 바로가기는 메뉴 id 또는 「economy:apt」처럼 아래 탭까지(누르면 팝업 닫고 이동).
- `NEWS.day`(YYYY-MM-DD) = 올린 날, `NEWS.id`는 내용이 바뀔 때마다 새 값(같은 날 다시 띄우려면 b·c 붙임) → day부터 **7일 동안 화면을 열거나 새로 고칠 때마다** 팝업(30분 자동 새로 고침 때는 안 띄움, sessionStorage dh_auto_reload)(확인·30초 자동 닫힘, localStorage `dh_news_seen`). 제목 옆 「새 소식」으로 언제든 다시 보기.

## 비서실장 낱말 공부(2026-11-25 사용자 규칙)
- **탭·아래 탭을 새로 만들거나 옮길 때마다 `web/guide.js`의 G 표에 바로가기와 낱말(k)을 넣을 것.** 사용자가 부를 만한 말(동네 이름·별칭·영문 약자·현장 용어)까지 넉넉히, 한 글자 낱말(「역」「배」 등)은 다른 말에 잘못 걸리니 빼기. 더보기 안의 탭은 t를 「더보기 › …」로.

- 보건 및 의료 › 사망 분석: collect/death.py (KOSIS 101/DT_1B34E13, 강원 시·군 5년, 7일마다). 군 지역은 연령표준화 사망률 미공표.
- 인구 › 출생·사망 월별: run.py가 행안부 mois_monthly로 life.vitalm(지난해 1월~최신 월, 18개 시·군) 쌓음. 사망 분석 카드도 이걸 씀.
- 자동 갱신 안전장치: (1) admin_watch(10분 예약)가 6분 넘게 돈 정상 수집이 8시간 없으면 collect full 을 바로 실행, 24시간이면 이슈 (2) collect 끝에 collect/health.py — 2일 넘게 실패한 자료를 「⚠ AI 시장실 자동 갱신 점검」 이슈로 알리고 정상화되면 닫음 (3) 30일 커밋 없으면 .keepalive 커밋(60일 무활동 시 GitHub 예약 중지 방지).
- 관광공사에 없는 축제는 config/events.json 에 직접 등록(도째비페스타 2026 등). 축제 분석은 관광데이터랩 일별 방문자(약 4주 늦게 공개)로 계산.

## 코드 작성 원칙 (Ponytail 방식: 덜 만들고, 부주의하지 않게)
작업 전에 위에서부터 차례로 따져 보고, 먼저 해결되는 단계에서 멈춥니다.
1. 안 만들어도 되나? — 설정(config/*.json)이나 기존 화면 옵션으로 되면 코드 추가 안 함.
2. 이미 있는 걸 쓰나? — panel·cardsRow·rankList·lineChart·tabsBar·regPick, collect/common.py의 http_get·log, sources.kosis_meta·mois_monthly 등을 먼저 재사용. 비슷한 함수 새로 만들지 않음.
3. 기존 것을 조금 고치면 되나? — 새 파일보다 기존 함수에 인자·분기 하나 추가.
4. 그래도 새로 써야 하면 가장 짧고 단순하게. 추상화·설정 옵션·범용화는 두 번째로 필요해질 때 함.
5. 바꾼 곳만 바꿈. 관련 없는 정리·리팩터링·포맷 변경 금지.
6. 줄이지 않는 것: 비밀값 보호(키는 GitHub Secrets만), 데이터 손실 방지(지난 값 유지·캐시), 오류 처리와 실패 기록(fail/health), 출처·기간 표시, 화면 넘침 방지.
게으른 건 해법이지 읽기가 아님 — 고치기 전에 닿는 코드를 먼저 읽고 실제 흐름을 확인합니다.
- 산불 탭(14번): collect/fire.py — 산림청 산불상황관제시스템 공개 목록(fd.forest.go.kr/ffas/pubConn/selectPublicFireShowList.do, 키 없음)·위기경보(new/getFireWarningList.do). run.py가 모든 실행(관리자 반영 포함)에서 받고, admin_watch(10분)가 목록 서명(fire_sig)이 바뀌면 바로 반영 실행.
- 산불 탭: 강원 18개 시·군만. 바람 = 진화 중 지점의 기상청 초단기실황(VEC·WSD) → 지도 노란 부채꼴(참고). 재난문자는 넣지 않기로 함(안전데이터 키 IP 제한). admin_watch가 fire_sig 바뀌면 바로 반영(진화 중이면 15분, 대응 2·3단계면 10분, 주불 진화 뒤 모레까지 1시간마다 뉴스 갱신). 산림청 공개 자료엔 진화율·헬기·인력(가용 현황) 없음.
- 경제 › AI 데이터센터(2026-12-01): 일정·규모는 config/datacenter.json(단계 완료 시 done 수정), run.py build가 D.dc로 내보냄. 관련 기사는 fire.dc_news(구글 뉴스 RSS, YTN·MBC강원영동·강원일보·강원도민일보 등)가 매 실행 누적(state life.dcnews, 지우지 않음). 3D는 web/dc3d.js(three.js, 조감도 본뜬 개념 모형, 건물 중심 자동 회전, 바다는 멀리 수평선). 평당가 그래프 수치는 크게 보기에서만. 남은 일: 건축HUB(getApBasisOulnInfo, bjdongCd 필요)로 착공·사용승인 자동 표시.
- 디자인(2026-12-02): 밝은 회백 배경+흰 유리 카드(backdrop-filter 안 씀), 세로 막대는 입체 기둥(.ptrack .fill, .col .c), colChart 색은 judgeColor(초록·노랑·빨강, 동해 파랑).
- 18개 시·군 수도요금(2026-12-02 사용자 요청, 예전 지방공기업 ㎥당 평균은 실제 요금과 안 맞아 교체): collect/wfee18.py — 법제처 자치법규 API로 각 시·군 「수도급수 조례」「하수도 사용 조례」(요금 없으면 시행규칙) 요금 별표(한글 → kordoc HTML 표) 읽어 지금 적용 시기 가정용 구간 단가·13~15mm 기본요금 → 한 달 15톤 요금. 지표 w_price 값이 됨(낮을수록 좋음). 화면: 상하수도 › 요금 오른쪽 18개 표. 태백(정액요금 별표 파일 형식 미지원)·철원(기본요금 별표 없음)은 합계 제외. 물이용부담금 제외. 점검: probe only=wlaw3(원문), 로컬에서 wfee18.parse_region.
- 월초 집중(2026-12-02 사용자 요청): run.py MONTHLY 집합(전력·항만·위판·복지·수질·관광지·고용·상가·국세·인허가·사회·아파트)은 매월 1~15일 수집할 때마다 새 달 자료 확인(평소 1~3일 간격). 인구·자동차·인구이동은 원래 매번.
- 늦어짐 감시(2026-12-02): health.py late() — 매월 20일부터 월별 자료(LAG 표)가 이번 달-LAG보다 옛 달이면 점검 이슈 + 아침 카톡에 「⚠ 늦어짐」.
- 복지 종사자(2026-12-04 시장님 요청): config/welfare_manual.json(동해 workers 2110, 기준 2026년 11월) → D.welfare_manual → 복지 탭 「복지시설 종사자」 카드·원그래프 가운데. 숫자 바뀌면 파일만 수정.
- 산사태(2026-12-05): collect/landslide.py — sansatai.forest.go.kr/mhms_pub/mhms forecast/forecastList.do(발령), forecast/expectList.do(예측, 매시), main/landslideWarningList.do(위기경보), 키 없음·GitHub에서 접속됨. 매 실행 받음, 서명은 fire.py --sig 뒤에 붙어 10분 감시. 화면: 재난 및 산불 › 산사태(fireTab ls) — 실황 rltmList.do·rltmDetail.do(21시 동해 경보 실례), 예측 expectDetail.do — 하위 구역은 법정동 8자리 코드. 3D 지도 web/ls3d.js(three.js, 해당 법정동만 크게·둘레 동 흐리게, 동해에 해당 없으면 「없습니다」 문구): 경계는 브라우저에서 브이월드 LT_C_ADEMD_INFO(emd_cd like 51170) JSONP, 바닥은 img/tiles o_13 OSM 타일. (gw_emd.geojson은 행정동 2013 — 지금 화면에선 안 씀) 산림청은 해제를 따로 공시하지 않음 — end는 목록에서 빠진 첫 분석 시각이라 화면엔 「해제」 대신 「목록 제외」로 씀. 지도는 지금 발령만 표시(빠지면 바로 사라짐), 이력 표의 🗺 동해 줄을 누르면 lsPick으로 그때 구역 표시. hist는 강원 48시간·동해 1년 보관(run.py cutD). 감시: admin_watch(10분)가 산림청 예보·예측·실황이 전국 어디든 있을 때(fire.ls_rain, 비 올 때)만 산사태 서명을 1분마다 7번 더 봄 → 바뀌면 바로 admin 반영, 화면은 1분마다 version.txt 확인. 감시가 확인할 때마다 data/ls_check.txt(KST 시각)를 남기고, 산사태 화면 제목줄(#lsChk)은 이것과 fetched 중 늦은 시각을 「확인」으로 보여 줌(1분마다 갱신).
- 메뉴(2026-12-05 사용자 요청): 에너지·전력은 더보기(more), 산불 탭 이름 「재난 및 산불」.
- QR(2026-12-06): 맨 위 「▦ QR」(#qrBtn, dhQR) → img/qr.svg(시장실 주소, python qrcode로 만듦) 팝업(📋 주소 복사 버튼 포함), 그 옆 「📋 주소 복사」(#cpBtn, dhCopy).
- 3D 관광지도(2026-12-06 새 단장): web/t3d.js(three.js) — OSM 바닥(img/tiles/o_13, 없으면 OSM 원격) 위에 브이월드 위성이 불러지면 덮음(CORS 안 되면 OSM 그대로), 관광지 빛기둥(높이·색 = 집중률, 여유·보통 색은 진하게 DEEP), 바닥 물결 속도 = 붐빔, 이름표는 상위 12곳+고른 곳, 끌어서 돌리기·휠 확대·누르면 선택(onPick). 예전 s_13 위성 타일은 브이월드 오류 HTML이라 지움.
- 오늘의 특이사항(2026-12-07 사용자 요청): 한눈에 보기 아래 탭 [한눈에 보기(rank, 기본) · 오늘의 특이사항(brief)]. screenBrief — 근무일마다 보고 하나(앞 근무일 다음 날~그날): 월요일·공휴일 뒤엔 쉬는 날까지 묶음(공휴일 = life.holiday, 천문연 특일정보 B090041 getRestDeInfo, 주 1회 — 활용신청 필요, 없으면 주말만), 아래 「지난 보고」 날짜 단추로 누적(digest.arch 90일 → D.brief.arch). 오늘 보고만: 날씨·미세먼지·관광 집중률·기차(rail.today 동해·묵호·망상해변·추암 편수·다음 열차) — 4칸. 기간 보고: 산불(fire.list 날짜)·동해 산사태(hist)·새로 들어온 자료(날마다 소식 합침)·행사. 사용자 요청으로 수집 실패·늦어짐 같은 오류 표시는 넣지 않음. 뉴스 칸: D.dc.news·life.dhnews(fire.dh_news, 구글 뉴스 「동해시」 30일, dcnews와 같이 1시간마다)·산불 기사. 행사는 진행 중 + 2주 안 예정. 산사태는 「산사태 위험 ○○」·「주의 필요(발생 아님)」로 쓰고(사용자: 「산사태」만 쓰면 난 줄 앎), 기간 안 발령이 모두 목록에서 빠지면 큰 칸에 「산사태 ○○ 해제」(사용자 요청, 목록 제외 시각). 오늘 보고의 재난 칸에 도로 돌발·재난(roadFetch 공용, 동해시 안 사고·통제·재난 + 인근 전면통제, 공사·작업은 뺌) 붙임.
- 국가교통정보센터(2026-12-07): openapi.its.go.kr:9443은 GitHub·서울 중계 모두 시간 초과, 브라우저(국내)에서는 CORS 허용으로 됨 → ITS_KEY(Secret)를 D.map.its로 내보내 화면에서 부름(브이월드 키와 같은 방식, 사용자 동의). apiKey=test는 2020년 예시만.
- 도로 돌발·통제(2026-12-07): 재난 및 산불 아래 탭 road(screenRoad) — 브라우저가 eventInfo(동해 둘레 ROADBOX.near) 받아 동해시 안 먼저, 지도(동해 점선)·목록·건수, 5분마다 다시. D.map.its 있을 때만 탭 보임. 재난상황정보 disasterInfo(category=D, eventType all/D03 침수·D04 하천범람·D06 땅꺼짐·D07 화재, startDate·endDate 필수, 최근 3일, 해제·복구완료·진화완료 뺌, LocationInfo는 「x y,x y」 또는 WKT POLYGON → 선·면으로 그림)도 같이 받음.
- 도로 CCTV(2026-12-07): screenRoad 지도에 cctvInfo(국도 its·고속도로 ex, cctvType 4 https HLS) 흰 점, 돌발 점·목록 누르면 가까운 CCTV 3곳 영상 창(cctvModal, hls.js web/vendor/hls, http→https로 바꿈). 시험 키(test)는 2020년 예시·만료 주소.
- 전체 관광지도(2026-12-08 사용자 요청, 동해시 관광 리플릿 PDF): config/tourmap.json(명소 78곳 — 권역·분류·주소·전화·설명, 좌표는 관광공사 KorService2 areaBasedList2(lDongRegnCd 51·170) 이름 맞춤 우선, 없으면 OSM Nominatim, 거리 단위만 맞은 곳은 뺌 → 54곳 표시, 코스 6개) → D.tourmap → 관광 › 전체 관광지도(screenTourMap: 권역 볼록 다각형, 분류 아이콘, 코스 순서 선, 오늘 집중률 배지, 일반/위성(브이월드), 누르면 사진·설명·가까운 CCTV·카카오 길찾기). 카카오 장소 검색은 키 권한 없음(403). probe tourlist·tourgeo.

- 관광 › 「전체 관광지도」(2026-12-09): 사용자가 만든 지도 파일(web/tourmap.html, 받은 파일 그대로 — 손대지 말 것. 예외: 사용자 요청으로 넓은 화면에서 .panel·.side 1.3배(zoom) CSS를 </style> 앞에 덧붙임 — 새 파일 받으면 다시 붙일지 물을 것)을 탭 안 iframe으로 띄움(screenTourMapFrame). 새 파일을 받으면 web/tourmap.html만 바꿔 올림. 예전 「3D 관광지도」 탭은 사용자 요청으로 뺌(screenTour3D 코드는 남아 있음). 동해시만 남긴 지형 타일 web/tiles/dem(tools/bake_dem.py, bake_dem.yml).
- 오늘의 특이사항 사건·사고(2026-12-09): life.dhnews 기사 제목에서 화재·교통사고·추락·실종·사망·침수 등(예방·훈련·복구 지원 기사 제외) → 종류+장소로 묶어 「재난·안전」 카드·목록 맨 위. 수집 때 fire.inc_detail이 최근 3일 사고 기사 본문(한 번에 4건)에서 발생 시각(when)·피해(dmg, 숫자 있는 표현만)·장소(where: 기사 속 시설명, dong: 동)를 a['inc']에 저장. 화면은 when·where는 가장 많이 나온 값, 피해는 최신 기사 값.
- 전력(한전 전력데이터 개방포털): 2026-11 한전 개인정보 유출 사고 뒤 한전 대외 서비스 차단·점검(재개 미정). power.collect가 처음에 한 번 확인 → 503·응답 없음이면 받아 둔 자료 유지 + life.power.down=오늘(그날은 다시 시도 안 함). 화면(screenPower)은 down일 때 주황 안내 줄.
- 사건·사고는 발생 날짜(when)가 보고 기간 밖이면 뺌. when은 같은 사건(종류+장소)의 모든 기사(기간 밖 포함) 중 가장 이른 값도 씀. 후속 기사 낱말(철거·정상화·예비비·복구·감식·조사 등)은 제외.

## 산불방지대책(2026-12-12) — 재난 및 산불 › 「산불방지대책」(fireTab 'plan', screenFirePlan)
- 사용자 그림(동해시 산불방지대책 + 행정지도). 왼쪽 `img/fire_map.jpg`(행정지도 부분 자름, 누르면 원본 `img/fire_plan.jpg`), 오른쪽은 원본 글을 HTML로 다시 짬(값·문구·줄바꿈 원본 그대로, 글 자동 줄넘김 없음 — 사용자 요청). 무인감시카메라 산 이름은 한 줄(작은 글씨).
- 탭 순서: 산불 → 산불방지대책 → 산사태 → 도로(사용자 요청). 행정지도·칸마다 「⤢ 크게 보기」(fpZoom: 칸 복제해 화면 가득 scale, 지도는 fire_map.jpg).
- 산불감시원·산림재난대응단 인원: 원본은 빈칸. 최고관리자(super)만 화면 「✏ 인원 입력」 → Supabase entries(section 'fire', data {patrol, resp}) 저장 → rebuild 호출. run.py apply_admin_input가 D.fire_staff{date,v} 만듦. admin.html 입력 목록에서는 fire 제외(neq).
- entries section 검사에 'fire' 추가(사용자가 SQL Editor에서 실행함, 2026-12-12). setup.sql 다시 돌리면 'fire' 빠지니 주의.

## 시설관리공단(2026-12-15) — 관광 › 「시설관리공단」(tourTab 'dhs', screenDhsisul)
- 자료: 공단 홈페이지 https://www.dhsisul.org/operation/ 가 불러오는 `operation/data/operation.json`(공단이 엑셀 올림). run.py 뉴스 블록 뒤에서 하루 한 번만 받아(사용자 요청) life.dhsisul(period·basis·facilities·staff·news), 실패하면 지난 값 유지. 해외(GitHub)에서 바로 받아짐.
- 화면: 시설별 수입(백만원)·방문객 표(전년·금년·증감) + 전년 대비 그래프(막대 수입, 선 방문객, SVG) + 직원 현황 + 공단 주요 소식(한 줄, 넘치면 …). 칸마다 「⤢ 크게 보기」(zoomCss/fpZoom 공용).
- 사용자 그림(동해시설관리공단 운영 현황 인포그래픽)을 본뜸. 값은 공단 자료 그대로(기간제 정원 0, 소식 띄어쓰기도 원문).

## 로그인 방식(2026-12-15, 사용자 요청)
- auth.js: 로그인은 sessionStorage에만(창을 닫으면 풀림, 껐다 켜면 로그인 — 사용자 요청). 열어 둔 채 마지막 움직임(마우스·키보드·터치·스크롤, 30초마다 dh_auth_last) 뒤 4시간 지나면 로그아웃(1분마다 검사). TV·흘러가기도 예외 없음.
- 휴대폰 가운데 정렬: #stage를 position:fixed로(absolute면 휴대폰 화면 틀이 1560px로 넓어져 로그인 창·크게 보기가 한쪽으로 밀림). 로그인 카드는 높이 560px 이하에서 줄이고 안내 문구 숨김.
- 예전 「이 기기에서 계속 로그인」(자동 재로그인 dh_auth_keep)과 오프라인 승인 기록으로 열기는 없앰. 대신 로그인 화면에 「아이디 저장」「비밀번호 저장」(dh_auth_saved, 비밀번호는 섞기만 함·암호화 아님).

## 인구 월간 변동 비교(2026-12-15)
- 관리자 입력(출생·사망·전입·전출, 기간 from~to)은 그 기간 끝 달이 공식 자료 달보다 늦을 때만 씀(출생·사망은 행안부 V.ym, 전입·전출은 KOSIS MG.ym을 따로 판단: useB/useM). 쓰면 공식 최신 달과, 안 쓰면 공식 값을 그 전달과 비교. 카드마다 「N월 대비」 따로(cmpB/cmpM).

## 응답 없는 사이트 건너뛰기(2026-12-16)
- 2026-12-16 아침 공공데이터포털(apis.data.go.kr)이 시간 초과 → 호출마다 2분 넘게 기다리다 갱신이 110분 제한에 걸려 취소(아침 카톡·화면 갱신 안 됨). common.http_get에 _DEAD: 한 사이트가 이번 갱신에서 시간 초과 4번이면 나머지 호출은 바로 실패 처리(지난 값 유지).
- 아침 카톡(health.py): 카카오 서버 시간 초과로 2026-12-16 못 보냄 → 3번 다시 시도, 그래도 실패면 store cache/kakao_pending.json에 두고 다음 갱신 때 「(늦게 보냄)」으로 보냄.

## 화면 새 판 자동 반영(2026-12-16)
- 태블릿이 12/4 이전 화면을 열어 둔 채라 종사자 카드가 안 보였음. collect.yml이 올릴 때 web/version.json({"v": web 마지막 커밋, 지도 타일 제외})을 만들고 index.html의 '__APP_V__'를 그 번호로 바꿈. 화면은 열릴 때 8초 뒤·15분마다·다시 볼 때 version.json 확인 → 다르면 새 index.html을 끝까지 받은 뒤에만 다시 엶(연결 안 되면·입력 중이면 그대로). 같은 판으로 두 번 다시 열지 않음.

## 폐업률 카드 · 동해페이(2026-12-17)
- 경제 › 사업자·고용 카드 순서: 가동 사업자 → 새로 연 사업자 → 고용률 → 고용률(시 집계) → 폐업률 → 동해페이 → 올해 순증(사용자 지정). 경제 화면은 cardsRow(list, true)로 촘촘한 배치(날짜 아래 줄), 순위표 tightRk(18줄 안 잘리게).
- 폐업률 카드 하나에 3줄(c.rows): 음식점(일반+휴게, 인허가 올해 폐업 ÷ (영업 중+올해 폐업)) · 상가(분기 폐업 ÷ 지난 분기 영업 중, 강원 순위) · 전체 사업자(국세청 KOSIS 최신 연도만, biz_close_rate). 「자세히 보기」 큰 파란 버튼(칩과 떨어짐) → 음식점 월별 폐업(작년·올해) + 국세청 폐업 구성 + 18개 시·군 순위. 사용자: 월별 공식 폐업률은 없음, 국세청 연간이 최신.
- 상가 폐업: 상가정보 API는 영업 중 목록만 → 분기 목록 비교. 첫 비교는 공공데이터포털 「주기성 과거 데이터」(15083033, selectHistAndCsvData → selectDpkDetailInfo → selectFileDataDownload → /cmm/cmm/fileDownload.do, 약 340MB zip 강원 csv)로 sources._stores_file_change가 한 번 채움. 6→9월 동해 폐업 503곳(8.4%, 강원 2위).
- 동해페이: 조폐공사 지역사랑상품권 결제(B190001/localGiftsPaymentV3/paymentsV3)·운영(localGiftsOperateV2/operationsV2), 동해 usage_rgn_cd=51170, 코나아이 I0000001. **해외(GitHub) 접속 막힘 → 서울 중계 kr(허용 주소 2개 추가)**. 키는 unquote해서 넘길 것(두 번 인코딩하면 SERVICE_KEY_IS_NOT_REGISTERED). odcloud식 page/perPage/cond[..::EQ|GTE]. sources.lpay 매일 → life.lpay(months: amt·cnt·card_amt·mbl_amt·users·mbl 누적가입·chg·card발행, age 01~06(06=60세 이상)·gend·dong은 최근 완성 달). 이번 달(진행 중)은 뺌. 2024-07~08·2025-01은 자료상 거의 0 → 전년 같은 달 10억 미만이면 증감률 「비교 안 함」. 가입자는 외지인 포함 가능 → 인구 대비 % 쓰지 않음. 충전은 2026-08 이전 0.

- 사건·사고 발생 날짜(2026-12-23 사용자 요청): fire.inc_day가 기사 본문 「지난 19일 …」「어제」에서 사고 난 날(inc.day, 한 문장에 날짜 여럿이면 가장 이른 날, 「○일 ○○에 따르면」 보도 날짜 제외) → 화면은 같은 사건의 가장 이른 day가 보고 기간 전이면 회색 「후속 보도 · 지난 M/D 발생」(큰 칸·건수 제외).

- 관리자 화면 저장 완료 창(2026-12-23 사용자 요청): admin.html say(..., 'ok')일 때 okPop — 가운데 「완료되었습니다」 창(확인·바깥·Enter·Esc, 5초 뒤 닫힘). 오류는 창 없이 위쪽 빨간 글자.

- 인구이동 어디서·어디로(2026-12-23 행정과 요청): sources.mois_od — 행안부 지역별 인구이동 현황(15108093, ppltnDataStus/selectPpltnDataStus, 활용신청 완료, 필수 mvinAdmmCd·mvtAdmmCd 10자리, 1000000000=전국 전체, lv 2 시·군·3 동, regSeCd 1). 매월 2일 공표 → 통계청(KOSIS)보다 새 달이 있으면 MG 전체(전입·전출·시내·어디서·어디로)를 그 달로, prev는 통계청 달. 없거나 실패하면 통계청 그대로. 화면 목록 제목 「YYYY년 M월 행안부/통계청」. 점검 probe only=mvmn2.

- 도로 탭 「동해 주요 지점 CCTV」(2026-12-23 사용자 요청): screenRoad 목록 칸 맨 위 단추 줄, SPOTS [{n, re}] — 이름(정규식)으로 cctvLoad 목록에서 찾아 cctvModal. 지금 백봉령(/백봉령|백복령/)만. 지점 더하려면 SPOTS에 한 줄.

- 동해 다음 해 본예산(2026-12-24 사용자 요청, 시 예산서 PDF): config/budget_next.json(천원, general·enterprise·other·fund·own, prev_general·prev_total=2026 총계 기금 제외) → run.py D.budget_next → screenFinance: 동해시를 볼 때 그 해가 지방재정365 최신 당초(ly)보다 늦으면 카드 5개 큰 글씨를 그 해 값으로(예산 규모=총계 일반+특별·기금 제외, 자체수입·의존재원·재정자립도=자체/일반회계·1인당=일반회계÷지금 인구), 순위 칩은 「ly 기준」, 원그래프도. 지방재정365에 그 해가 들어오면 저절로 안 씀. 다음 해에는 파일만 바꾸면 됨.
