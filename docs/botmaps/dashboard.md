# 영암9 마스터 지도 #5: 대시보드 (`dashboard` + `guest_dashboard`) 완전 해부

> **기준일:** 2026-12-09 (코드·라우트·캐시·인프라 전수 확인 기준)  
> **작성:** 아라 (읽기 전용 분석가) · **검수:** 누리 12-09 (코드 대조 — 큰 틀린 곳 없음, 손님 접속은 Tailscale 공유로 보충, 메모 1·2·3·5 고침)  
> **대상 서비스:** `yeongam9-dashboard.service` (`interface/dashboard.py` `:5000` + 동시 기동 데몬 `interface/guest_dashboard.py` `:5100`)  
> **한 줄 비유:** 대시보드는 영암9의 **모바일 종합 상황실 + 큰형님 전용 창구**예요. 한 프로세스 안에서 **5000번(대장 전용 Tailscale 상황실)**은 봇 손익·긴급중단·리나 수동매도(`/lina`)·아침 후보(`/picks`)·섹터 히트맵(`/map`)·자금 날씨판(`/weather`)·이벤트 달력(`/calendar`)·봇 지도(`/bots`)·메시지 피드(`/feed`)·엔진 대항전(`/engines`)을 모두 보여 주고, **5100번(손님 공유 화면)**은 대장 보유종목과 제어 기능을 완전히 도려낸 채 오늘의 후보만 안전한 IP 화이트리스트에 공개해요.

---

## 1. 한눈에 보는 대시보드 2중 구조 (`:5000` vs `:5100`)

대시보드는 `yeongam9-dashboard.service` 하나가 뜨면서 포트 2개를 동시에 열어요 (`interface/dashboard.py:809-818`).

| 구분 | 본 대시보드 (`:5000`, `dashboard.py`) | 손님 화면 (`:5100`, `guest_dashboard.py`) |
|---|---|---|
| **접근 대상** | 대장 PC · 스마트폰 (Tailscale + 서버 방화벽) | **큰형님: Tailscale 기기 공유**(접근 규칙 `autogroup:shared` → 서버 `tcp:5100`만, 12-09) · 예비로 `guest_ips.txt`+ufw |
| **제공 화면** | 9개 화면 (`/`, `/lina`, `/feed`, `/bots`, `/engines`, `/weather`, `/map`, `/picks`, `/calendar`) + `/botmap` 리다이렉트 | 1개 화면 (`/`) — 오늘의 후보 9종 카드(고무공·반도체·반작용·🏔️버팀목·미국 닻·저PBR·💰저PBR 2·방송 추천·방패, ★12-25 버팀목·저PBR 2 추가) |
| **제어 기능** | 전봇 긴급중단(PIN 없음 — 막는 쪽이라 바로), 재개·손실한도 변경·`/lina` 전량 매도·해제(**PIN**, 12-09~) | **없음 (완전 읽기 전용)** — 계좌·리나·제어 경로는 모두 `404` |
| **🧲 조용한 매집(12-29~)** | `/picks` 당일 부각 밑 — 기관·외인 10거래일↑ 연속 순매수(🤝 둘 다 5일↑)·누적 ≥ 시총 0.5%·그 기간 +20% 이하 · 🏦 자사주 취득 공시 겹침은 따로 · `/api/quiet_accum`(kiwoom_flow.db, 날짜 같으면 캐시) · 대장 키움용, 봇 X | 손님 화면에도(쉬운 설명) |
| **⚡ 당일 부각(12-29~)** | `/picks` 맨 위 — ★ 01-02~ 카드마다 **TOP5**(전 TOP3, 대장) — ① 계단식(프리장~09:30 +5%↑·되밀림 3% 안) ② 오늘의 섹터 연동(상위 테마·아침 방송 조명 테마·달력·뉴스) ③ 시총 대비 거래 폭발(회전율×최근 10분 활발) ④ 눌림 돌파(아침 +5% 고점 → 3% 눌림 → 재돌파, 11·13·14시 — 12-29 정정, 첫 계단 돌파는 cards_extra 기록만) ⑤ 장중 외인·기관 동반(10분) ⑥ 뉴스·공시 초입 · 카드마다 TOP3·⭐ 겹침·잔량비·체결강도 · `/api/hot_picks`(1분마다 새로) · **대장 키움 단타용, 봇 X** | 손님 화면 맨 위에도(쉬운 설명, `hot_view.card(guest=True)`) |
| **🏔️ 버팀목 칸(12-25~)** | `/picks` — 김태성표 반대편(고점 -10% 이내·5일 외인/기관 순매수·이익↑·대금 30억↑, 쌍끌이 🤝 먼저) · 대장 키움 실 테스트용, 봇 연결 X · 이름 옆 지금 등락(`picks_codes`에 포함) | 손님 화면에도(12-25, 쉬운 설명) |
| **💰 저PBR2 칸(12-25~)** | `/picks` 저PBR 밑 — 시총 1,000~5,000억·PBR 1 미만·영업이익 +70%↑(연간·분기·추정 중 하나, 저기저 30억 미만 안 셈)·증권사/부채 200%↑/분기 적자/정지 뺌, 점프 많은 순 10개(`intelligence/lowpbr2.py`, 아라 #32 기준) · 대장 키움 실 테스트용 | 손님 화면에도(12-25, 쉬운 설명) |
| **긴 카드 접기(12-25~)** | `interface/fold_js.py` — 카드 줄이 5개 넘으면 6번째부터 "▼ 나머지 N개 더 보기"(교체 후보·지켜보기·기준 시각 같은 꼬리 글씨는 밖에) | 같음(글씨만 크게) |
| **보유 종목 노출** | 표시함 (`/`, `/lina`, `/picks` 내 보유, `/map` 노란 테두리) | **서버단 삭제** (`strip_private()`로 `semi`/`counter`의 `hold` 키 제거) |
| **시세 캐시** | 한투 `for_quotes()` 직접 조회 + 15초~120초 모듈 캐시 | `dashboard.py`의 `/api/anchor_live`·`/api/lowpbr_live`·`/api/mk_cards` 핸들러와 캐시를 **그대로 공유** (한투 API 중복 호출 방지) |

---

## 2. 전체 데이터 흐름 지도 (End-to-End Map)

```mermaid
flowchart TB
    %% 데이터 원천
    subgraph SRC["💾 데이터 원천 (DB · JSON · 문서)"]
        MDB[("master_trades.db<br/>positions · trades · risk")]
        BOTDB[("sbot/daybot/cbot_trade_history.db<br/>엔진 대항전(/engines)")]
        LDB[("three_month_leader_log.db<br/>국면·외인수급·sector_obs·manual_watch_log")]
        FINDB[("kr_theme_finance.db<br/>일봉(5일전 종가) · 종목마스터")]
        MWDB[("intelligence/money_weather.db<br/>board_daily · news_board · events")]
        PICKS_DB[("intelligence/mk_cards.db · low_pbr_watch.db<br/>sector_monitor.db")]
        JSONS["JSON & 설정 파일<br/>morning_picks.json · manual_watch_state.json<br/>sbot/daybot_state.json · kr_heatmap_groups.json<br/>semi_pick_fin/high.json · guest_ips.txt"]
        DOCS["문서 & Git<br/>docs/botmaps/{daybot,sbot,kiki,lina}.md<br/>docs/CHANGELOG_KO.md · git log"]
    end

    %% 외부 실시간 API
    subgraph EXT["🌐 외부 실시간 API"]
        KIS["한투 KisAPI.for_quotes()<br/>FHKST11300006 복수시세 (NX/J)<br/>+ daybot/swing 잔고·매도"]
        KW["키움 KiwoomAPI<br/>잔고·매도 (/lina 전량매도)"]
        NAVER["Naver 시세·지수 API<br/>/map 히트맵 (프리장 NXT 포함)"]
        YF["Yahoo Finance 일봉<br/>/map 미국 짝꿍(PAIRS)"]
        DISC["Discord REST API v10<br/>/feed (키키·리나·산야 최근 100건)"]
    end

    %% 대시보드 서버 프로세스
    subgraph DASH["📱 yeongam9-dashboard.service (Flask + Werkzeug)"]
        MAIN["본 대시보드 (:5000, dashboard.py)<br/>/ (5초 폴링) · /lina(15초) · /map(30초) · /feed(20초)<br/>/picks · /weather · /calendar · /bots · /engines"]
        CACHE["공유 인메모리 캐시<br/>_ANCHOR_LIVE(60s) · _MKCARD_LIVE(120s)<br/>_LOWPBR_LIVE(120s) · _LOWPBR_KIM · _C5"]
        GUEST["손님 서버 (:5100, guest_dashboard.py)<br/>_gate() IP문지기 → strip_private()<br/>/ · /api/picks · /api/anchor_live · /api/lowpbr_live · /api/mk_cards"]
        NAV["bot_overview.NAV<br/>상단 8개 탭 + 단축키 1~8 + ?tv=1"]
    end

    %% 사용자 & 쓰기 대상
    subgraph ACT["👤 사용자 & 상태 변경 쓰기"]
        BOSS["대장 (Tailscale)<br/>조회 · 긴급제어 · PIN 매도/해제"]
        GUEST_U["손님 (큰형님 · Tailscale 공유, 5100만)<br/>후보 조회 전용"]
        WRITE["상태 변경 반영<br/>master_risk(paused_all, 한도)<br/>manual_watch_state.json · manual_watch_log<br/>K/D/S 시장가 매도 + 리나 채널 알림"]
    end

    MDB & BOTDB & LDB & FINDB & MWDB & PICKS_DB & JSONS & DOCS --> MAIN
    KIS & KW & NAVER & YF & DISC --> MAIN
    MAIN <--> CACHE
    NAV --> MAIN
    CACHE -->|"핸들러 공유"| GUEST
    JSONS -->|"morning_picks · guest_ips"| GUEST

    BOSS <--> MAIN
    GUEST_U <--> GUEST
    MAIN -->|"POST /api/pause, resume, set_limit, /api/lina/act"| WRITE
```

---

## 3. 대시보드에 연결된 모든 프로그램 목록 & 간단 설명

### 3.1 본 대시보드 본체 & 9개 화면 뷰 모듈 (`interface/`)
| 파일명 | 담당 경로 | 핵심 설명 |
|---|---|---|
| [dashboard.py](file:///home/free4tak/k-bot/stock_bot/interface/dashboard.py) | `/`, `/api/*`, 서버 엔트리포인트 | Flask 앱 기동(`:5000`), 메인 요약·리스크·보유 포지션·테마 TOP5 화면(5초 폴링), 손님 서버(`:5100`) 스레드 기동, `/api/anchor_live`·`/api/mk_cards`·`/api/lowpbr_live` 실시간 시세 캐시 총괄. |
| [home_board.py](file:///home/free4tak/k-bot/stock_bot/interface/home_board.py) ★12-31 | `/api/home`, `POST /api/home_private` | 🏠 홈 '대장 아침 한 장' 자료(읽기 전용·AI 0): 오늘 날씨(`money_weather.db` 태세·100점·AI 검토) · 대장 키움 오늘/이달 실현손익(`manual_daily.db`, **PIN 뒤**) · 🛰️ '지금 돌아가는 것' 13칸(서비스 켜짐 + DB 마지막 시각 → ✅ 제때·⚠️ 늦음·🔴 꺼짐·⏸️ 쉬는 시간/기록 없음, 휴장은 한투 `opnd_yn`) |
| [tunnel_board.py](file:///home/free4tak/k-bot/stock_bot/interface/tunnel_board.py) ★12-31 | `/api/tunnel` (`/engines`의 🚇 매수 터널 보기) | 매수 터널 `buy_tunnel.db` 읽기 전용 — 판정별 그 뒤 성적(follow 채점)·관문별 skip 성적·판정 목록, 실제/👻 그림자(`bot=*_shadow`) 구분, 기간 day/week/all(12-28~) |
| [kiwoom_care_view.py](file:///home/free4tak/k-bot/stock_bot/interface/kiwoom_care_view.py) | `/care`, `POST /api/care`, `POST /api/care/note` | ★ 01-02 📝 매수 메모(왜 샀나·어디까지·나갈 조건, ✏️ 편집 중엔 새로고침 멈춤, 등록 3일 안 빈 메모는 '📝 메모 없음' 칩 — `intelligence/buy_notes.py`, git 밖 DB, 판 뒤에도 남김) · ★ 01-02 🔥 보유 과열 표시(🟠 과열 2단계·🔴 3단계·🟡 주의, 마우스 올리면 이유) + '🔥 과열' 거르기 — `hold_overheat.latest()` 최근 3일 · ★ 12-17 🛡️ KIWOOM CARE — 리나 등록(실시간) + 보유 점검(누리·아라 평가)을 종목당 카드 하나로(넓으면 카드 2단·폰 1단, 필터·정렬), **PIN 열 때마다**(저장 X). 데이터는 `lina_watch_view.build()` + `holdings_review.items()`를 종목코드로 합침. 버튼은 `/api/lina/act`·`/api/holdings_review/*` 재사용. `/lina`·`/holdings`는 `/care`로 넘김. |
| [lina_watch_view.py](file:///home/free4tak/k-bot/stock_bot/interface/lina_watch_view.py) | (`/api/lina` PIN 필수), `/api/lina/act` | 리나 등록종목(`K/D/S`) 현황, 추적 단계(추적 전/추적 중/30% 익절 뒤), 다음 매도선까지 남은 %, 15초 시세 캐시, **`DASHBOARD_PIN` 검증 후 전량 시장가 매도/해제**. |
| [picks_view.py](file:///home/free4tak/k-bot/stock_bot/interface/picks_view.py) | `/picks` | 7대 카드(`🏀 고무공`, `🔬 반도체`, `⚖️ 반작용`, `⚓ 미국 닻`, `💰 저PBR+김태성+5일등락`, `📺 유튜브 카드`, `🛡️ 방패`) 종합 화면(새로고침 기반). ★12-15 고무공·반도체·반작용 종목 줄 아래 **💎 딱지 + 📒 최근 특징주 한 줄**(누르면 3눈금·특징주 자세히, `fv_card.inject` — 손님 화면도 같음). |
| [heatmap_view.py](file:///home/free4tak/k-bot/stock_bot/interface/heatmap_view.py) | `/map` | Squarified Treemap 섹터 전광판(30초 폴링). **12-11: finviz식 화면(빨강~회색~초록 부드러운 색, 굵은 큰 글씨, 진한 분야 머리줄).** 거래대금/시총/균등 크기, `AI 분야` vs 기타 구분선, `🟡 내 종목`, `👑 대장주`, `🇺🇸 미국 짝꿍`, `🛡️ 방패`, `🌦️ 날씨`, `?tv=1` 전광판 모드. |
| [weather_view.py](file:///home/free4tak/k-bot/stock_bot/interface/weather_view.py) | `/weather`, `/api/weather` | 키키 자금시장 날씨판 시각화 — 1층 글로벌·2층 한국·3층 뉴스·AI 검토(`board_daily`)·3단계 분야 날씨·`sbot/daybot` 적용 태세(`!날씨해제` 여부)·21일 내 이벤트·최근 기록. |
| [stocknews_view.py](file:///home/free4tak/k-bot/stock_bot/interface/stocknews_view.py) ★12-13 | `/stocknews` | 📰 종목 뉴스 이력 — 탭 3개: 종목(이름·코드 → 대장 수기 특징주 2019~2025 + 한투 뉴스) · 키워드 · 강세+뉴스(최근 거래일 거래대금 50억↑ 강세 순 + 뉴스 한 줄). `/api/stocknews/{stock,keyword,movers?sort=up|down|value}` → `intelligence/news_ledger.py`(`news_ledger.db`·`kr_theme_finance.db`·`kr_heatmap_groups.json`·`mk_cards.db`·봇/리나 상태 파일 읽기 전용). 12-13 아라 리뷰 반영: 수기·뉴스 따로 한도+필터, 옛 사명(`ALIASES`), 종목 상태 한 줄, 테마 배지. ★12-15 종목 찾으면 상단에 **💎 적정주가 3눈금 카드**(`fair_value.one` — 오늘 계산 없으면 그 자리에서 계산·저장 `now`, `fv_card.FV_JS`). ★12-15 그 위에 **🧾 객관 평가서**(`intelligence/stock_report.build` — 한투 증권사 요약 `broker_view.summary` × 💎 ①·② → ✅·⚠️·한 방향 판정, `fv_card.REP_JS`; 🎯 후보·손님 화면 줄에도 🧾 ✅n ⚠️m). |
| [paste_view.py](file:///home/free4tak/k-bot/stock_bot/interface/paste_view.py) ★12-15 | `/paste` | 📥 붙여넣기(대장 — 장 끝나고 2분): ① 키움 [0700] 인포스탁 오전장/오후장 특징주 본문 → 미리보기 표 → 저장(`news_ledger.db:manual_feature`, 같은 날·코드 중복 막음) ② 세이브티커 마감 리포트 → 날짜(본문 '26년 12월 14일' → 없으면 어젯밤 미국 장) → `~/다운로드/YYYYMMDD마감.txt`(날씨판이 읽는 자리, 같은 날짜 있으면 덮어쓰기 확인·옛 파일 .old). 저장은 `DASHBOARD_PIN`(브라우저 기억). 뒷단 `intelligence/paste_ingest.py`. ★12-16 **한투 HTS HTML 파일 끌어다 놓기**(여러 개 OK): 브라우저가 UTF-8 → 안 되면 euc-kr(한투 파일 CP949)로 풀어 `/api/paste/features/fromhtml`(PIN 없음, 글로 풀기만) → 같은 미리보기, 장 날짜는 파일 이름(`20261215_144355.html`), 출처 '대장 한투 인포스탁 … HTML 파일 올리기'. 여러 날짜 파일을 한꺼번에 올리면 날짜별로 묶어 따로 미리보기·저장(12-16 버그 수정: 첫/마지막 하나만 들어가던 것). 다음 단계 = Syncthing 폴더 자동 동기화. ★12-21 테마동향(→ `theme_trend`·`theme_issue`) · ★12-23 **인포스탁 '내일의 이슈&테마 스케줄'**도 같은 칸에 올리면 → 📅 이벤트 달력(`money_weather.db events`, origin 인포스탁 스케줄, 글자로 종류 나눔 — 회사 일정은 제목 같을 때만 합침). **손님 :5100엔 없음**(시험으로 확인). |
| [calendar_view.py](file:///home/free4tak/k-bot/stock_bot/interface/calendar_view.py) | `/calendar` | `event_hub.calendar_data()` 기반 1년치 이벤트 달력(별점 `★`, 그날 반응 `📊`, 반복 주기 색상, 분야, 앞으로 30일, 미리 사기 창 `WINDOWS`). ★12-12 달력 위 '이달의 단골 테마' 카드 — `/api/calendar`의 `season`(`intelligence/season_themes.month_2026`, 보는 달 따라 바뀜, 방향타). |
| [discord_feed.py](file:///home/free4tak/k-bot/stock_bot/interface/discord_feed.py) | `/feed`, `/api/feed` | Discord REST API로 **키키·리나·산야** 3채널 최근 100건씩 읽어 시간순 통합(20초 캐시), `⚙️ 시스템 / 💹 종목 / 🌐 시황 / 💬 기타` 자동 분류. |
| [bot_overview.py](file:///home/free4tak/k-bot/stock_bot/interface/bot_overview.py) | `/bots`, `/engines`, `NAV` | `/bots`(🧭 지도 + 📜 변경이력 `CHANGELOG_KO.md` + `git log`), `/engines`(엔진 대항전 UI), 그리고 6개 뷰에 주입하는 **공통 상단 네비게이션 `NAV`**(`1~8`, `n/p`, `◀/▶`) 정의. |
| [bot_maps.py](file:///home/free4tak/k-bot/stock_bot/interface/bot_maps.py) | `/bots`의 `🧭 지도` 탭 | `docs/botmaps/{daybot,sbot,kiki,lina}.md`를 마크다운+Mermaid로 렌더링하고, 용어 풀이(`GLOSSARY`)·폴백 카드 구조 제공. |
| [engine_board.py](file:///home/free4tak/k-bot/stock_bot/interface/engine_board.py) | `/api/engines` | `sbot`·`daybot`·`cbot` 개별 거래 DB(`buy_tag`/`sell_reason`/`dip_trades`)와 리나 `manual_watch_log`를 `day/week/month` 기간별로 줄 세워 수익 비교. *(참고: `engines_view.py` 파일은 없음)* |

### 3.2 손님용 분리 서버 (`:5100`)
| 파일명 | 역할 | 핵심 설명 |
|---|---|---|
| [guest_dashboard.py](file:///home/free4tak/k-bot/stock_bot/interface/guest_dashboard.py) | **손님용 Flask 서버 & IP 문지기 (`:5100`)** | `guest_ips.txt`(키키 `!손님ip`로 관리) + Tailscale(`100.64.0.0/10`) + 로컬(`127.0.0.0/8`) 외 IP는 `403` 차단. `/api/picks`에서 `strip_private()`로 `hold` 제거, 실시간 API 3종은 `dashboard.py` 캐시 공유. |
| [guest_view.py](file:///home/free4tak/k-bot/stock_bot/interface/guest_view.py) | **손님용 HTML 화면** | 큰형님 눈높이에 맞춘 `17px` 큰 글씨 + 각 카드 `<details>` 설명 + 내부 용어(`new/SUB/isee5/방패_`/봇 명령어) 순화 + `:5000` 링크/`hold` 완전 배제. |

### 3.3 백엔드 데이터 공급 · 매매 · 시세 & 인프라 모듈
- **매매·계좌·리스크 (`core/`, `lina_bot/`):** [master_db.py](file:///home/free4tak/k-bot/stock_bot/core/master_db.py), [unified_risk.py](file:///home/free4tak/k-bot/stock_bot/core/unified_risk.py), [kis_api.py](file:///home/free4tak/k-bot/stock_bot/core/kis_api.py), [trade_accounts.py](file:///home/free4tak/k-bot/stock_bot/core/trade_accounts.py), [manual_autosell.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/manual_autosell.py), [notifier.py](file:///home/free4tak/k-bot/stock_bot/interface/notifier.py).
- **후보·히트맵·날씨·달력 (`intelligence/`):** [morning_picks.py](file:///home/free4tak/k-bot/stock_bot/intelligence/morning_picks.py), [kr_heatmap.py](file:///home/free4tak/k-bot/stock_bot/intelligence/kr_heatmap.py), [low_pbr_watch.py](file:///home/free4tak/k-bot/stock_bot/intelligence/low_pbr_watch.py), [mk_cards.py](file:///home/free4tak/k-bot/stock_bot/intelligence/mk_cards.py), [us_pairs.py](file:///home/free4tak/k-bot/stock_bot/intelligence/us_pairs.py), [semi_pick.py](file:///home/free4tak/k-bot/stock_bot/intelligence/semi_pick.py), [weather_board.py](file:///home/free4tak/k-bot/stock_bot/intelligence/weather_board.py), [sector_weather.py](file:///home/free4tak/k-bot/stock_bot/intelligence/sector_weather.py), [weather_control.py](file:///home/free4tak/k-bot/stock_bot/core/weather_control.py), [event_hub.py](file:///home/free4tak/k-bot/stock_bot/intelligence/event_hub.py).
- **인프라 & 제어:**
  - [yeongam9-dashboard.service](file:///home/free4tak/k-bot/stock_bot/deploy/systemd/yeongam9-dashboard.service): `Restart=always`, `RestartSec=10`.
  - [bot.sh](file:///home/free4tak/k-bot/stock_bot/bot.sh), [sudoers-yeongam9](file:///home/free4tak/k-bot/stock_bot/deploy/sudoers-yeongam9:23) (`restart` 무비번), [kiki_cmd.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki_cmd.py) (`!재시작 dashboard` / `!전체재시작`), [kiki.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki.py) (`!손님ip`), [make_review_packs.py](file:///home/free4tak/k-bot/stock_bot/scripts/make_review_packs.py) (`kiki` 팩 시작 파일 포함), [backup.sh](file:///home/free4tak/k-bot/stock_bot/deploy/backup.sh). *(참고: `kiki_system.WATCHDOG_BOTS`에는 대시보드가 포함되지 않아 로그 기반 자동 재시작 대상은 아님)*

---

## 4. 전체 URL 라우트 · API · 캐시 · DB · 파일 완전 해부

### 4.1 본 대시보드 (`:5000`, `interface/dashboard.py`) 30개 라우트
| 구분 | 경로 | 메서드 | 담당 / 데이터 소스 | 캐시 · 헤더 · 인증 |
|---|---|---|---|---|
| **메인** | `/` | GET | `dashboard.py` 인라인 `HTML` (5초 폴링) | 캐시 없음 · **`NAV` 없음** |
| | `/api/summary` | GET | `master_db.get_today_summary()` | 없음 |
| | `/api/positions` | GET | sbot·daybot 상태 파일(평단·수량) + 한투 지금 시세(12-09~, 은퇴 봇 유령 줄 정리) | 시세 30초 캐시 |
| | `/api/risk` | GET | `unified_risk.get_status()` | 없음 |
| | `/api/themes` | GET | `intelligence/sector_monitor.db` (`sector_flow` 최근 10분 상위 5) | 없음 |
| | `/api/performance` | GET | `master_db.get_performance(days=30)` | 없음 *(현재 메인 JS 미호출)* |
| | `/api/pause` | POST | `unified_risk.pause_all("대시보드")` | **PIN 없음** |
| | `/api/resume` | POST | `unified_risk.resume_all()` | **PIN 없음** |
| | `/api/set_limit` | POST | `unified_risk.set_daily_loss_limit()` | **PIN 없음** (기본 fallback `266000`) |
| **리나 수동매매** | `/lina` | GET | `lina_watch_view.HTML` + `NAV` (15초 폴링) | 없음 |
| | `/api/care` | POST | `lina_watch_view.build()` + `holdings_review.items()` + 정리 기록 | **`DASHBOARD_PIN` 필수**, 15초마다(화면) |
| | `/api/lina` | GET/POST | `lina_watch_view.build()` (`manual_watch_state.json` + 한투 시세) | **15초 캐시** · ★ 12-17부터 PIN 없으면 403 |
| | `/api/lina/act` | POST | `lina_watch_view.act()` (전량 매도 / 해제) | **`DASHBOARD_PIN` 필수** + `_sell_lock` |
| **메시지 피드** | `/feed` | GET | `discord_feed.HTML` + `NAV` (20초 폴링) | 없음 |
| | `/api/feed` | GET | `discord_feed.build()` (Discord REST v10 3채널) | **20초 캐시** (`CACHE_SEC=20`) |
| **봇 지도 · 대항전** | `/bots` | GET | `bot_overview.page()` (`bot_maps` + `CHANGELOG_KO` + `git`) | `Cache-Control: no-store` |
| | `/api/bots` | GET | `bot_overview.build()` | 없음 |
| | `/botmap` | GET | `redirect("bots")` (12-09 통합) | - |
| | `/engines` | GET | `bot_overview.engines_html()` | 없음 |
| | `/api/engines` | GET | `engine_board.board(p)` (`p=day\|week\|month`) | 없음 |
| **날씨판** | `/weather` | GET | `weather_view.HTML` + `NAV` | 없음 |
| | `/api/weather` | GET | `weather_view.build()` (`weather_board` + `sector_weather` + DB + state) | 없음 |
| **섹터 히트맵** | `/map` | GET | `heatmap_view.HTML` + `NAV` (30초 폴링) | `Cache-Control: no-store` |
| | `/api/map` | GET | `kr_heatmap.build()` (그룹 30분 / 시세 30초 / 미짝꿍 10분) | `Cache-Control: no-store` |
| **오늘의 후보** | `/picks` | GET | `picks_view.HTML` + `NAV` | `Cache-Control: no-store` |
| | `/api/picks` | GET | `morning_picks.load()` (`morning_picks.json`) | `Cache-Control: no-store` |
| | `/api/anchor_live` | GET | `us_pairs.anchor_codes()` + 한투 `for_quotes()` (`NX`/`J`) | **60초 캐시** + `no-store` |
| | `/api/mk_cards` | GET | `mk_cards.repeated()`(최근 10방송일 3번 이상 — 12-09 2번 → 12-16 3번) + 한투 `for_quotes()` (`NX`/`J`) | **120초 캐시** + `no-store` |
| | `/api/lowpbr_live` | GET | `low_pbr_watch` + 김태성(`semi_pick`) + 5일전 종가 + 한투 `for_quotes()` | **120초 캐시** + `no-store` |
| **후보 💎·📒** ★12-15 | `/api/picks_extra` | GET | `picks_extra_data(picks_codes)` — `fair_value.many`(저장된 것만) + `manual_feature` 최근 14일 최대 3개, 5분 캐시, 공개 칸만(`FV_PUBLIC`, 장부 출처 문구 없음) — 손님 화면도 같은 함수 | `Cache-Control: no-store` |
| **후보 지금 등락** ★12-13 | `/api/picks_live` | GET | 고무공·반도체·반작용 카드 종목(`picks_codes`) `get_multi_price` — 세션별 NXT/KRX, 60초 캐시 | `Cache-Control: no-store` |
| **종목 뉴스 이력** | `/stocknews` · `/api/stocknews/<stock|keyword|movers>?q=` | GET | `stocknews_view.HTML` + `NAV` / `news_ledger.resolve·history·keyword·movers` | `Cache-Control: no-store` |
| **붙여넣기** ★12-15 | `/paste` · `/api/paste/<features|close>/<preview|save>` · `/api/paste/features/fromhtml`(12-16) | GET · POST | `paste_view.HTML` + `NAV` / `paste_ingest.parse_features·save_features(via 키움/한투)·html_to_text·date_from_filename·guess_close_date·save_close` | save는 PIN 필수 |
| **이벤트 달력** | `/calendar` | GET | `calendar_view.HTML` + `NAV` | `Cache-Control: no-store` |
| | `/api/calendar` | GET | `event_hub.calendar_data()` (`money_weather.db:events`) | `Cache-Control: no-store` |

### 4.2 손님용 대시보드 (`:5100`, `interface/guest_dashboard.py`) 5개 라우트
- 모든 요청에 `@app.before_request _gate()` 선행: `127.0.0.0/8`, `100.64.0.0/10`(Tailscale), `guest_ips.txt` 외 IP는 즉시 `403`. 모든 응답에 `Cache-Control: no-store`.
1. `GET /` → `guest_view.HTML`
2. `GET /api/picks` → `strip_private(morning_picks.load())` (`semi.hold`·`counter.hold` 키 제거)
3. `GET /api/anchor_live` → `dashboard.api_anchor_live()` 위임
4. `GET /api/lowpbr_live` → `dashboard.api_lowpbr_live()` 위임
5. `GET /api/mk_cards` → `dashboard.api_mk_cards()` 위임

### 4.3 읽고/쓰는 DB · JSON · 문서 파일
- **DB (읽기 전용 대부분, 일부 쓰기):**
  - `master_trades.db` (**R/W** — `master_positions`, `master_trades`, `master_risk`, `risk_resume`)
  - `lina_bot/three_month_leader_log.db` (**R/W** — `/lina` 전량매도·해제 시 `manual_watch_log` **W**; `market_regime`, `market_investor`, `market_index`, `sector_obs` **R**)
  - `intelligence/sector_monitor.db` (`sector_flow` **R**), `intelligence/money_weather.db` (`board_daily`, `news_board`, `events` **R**), `intelligence/mk_cards.db` (`cards` **R**), `intelligence/low_pbr_watch.db` (`picks`, `daily`, `returns` **R**)
  - `lina_bot/kr_theme_finance.db` (`kr_stock_daily_data`, `kr_stock_master` **R**)
  - `sbot_trade_history.db`, `daybot_trade_history.db`, `cbot_trade_history.db`(★12-13 보관 폴더, `core/retired.hist()`) (`/engines` **R**)
- **JSON · 텍스트 · 문서:**
  - `lina_bot/manual_watch_state.json` (**R/W** — `/lina` 전량매도/해제, `/map` 내 종목 표시)
  - `guest_ips.txt` (**R** — `:5100` 허용 IP 검증; 쓰기는 키키 `!손님ip`)
  - `intelligence/morning_picks.json`, `sbot_state.json`, `daybot_state.json`, `intelligence/kr_heatmap_groups.json`, `intelligence/semi_pick_fin.json` (v2), `intelligence/semi_pick_high.json` (**R**)
  - `docs/botmaps/{daybot,sbot,kiki,lina}.md`, `docs/CHANGELOG_KO.md` (**R**)

### 4.4 공통 네비게이션 (`bot_overview.NAV`)
- `interface/nav.py`는 없고 [bot_overview.py](file:///home/free4tak/k-bot/stock_bot/interface/bot_overview.py) 안에 `NAV` 상수로 정의돼 6개 화면(`/lina`, `/feed`, `/weather`, `/map`, `/picks`, `/calendar`)과 `/bots`·`/engines`에 붙어요.
- ★ **12-31 개편(대장 "노안이라 한 포인트 크게·미래 지향적으로")**: 메뉴를 묶음으로 — 🌅 아침(날씨·테마·맵·후보·달력·종목) · 💼 계좌(CARE·메시지) · 🤖 봇(지도·대항전) · 🤝 협업(회의실·붙여넣기) · 🏡 생활(`/life` = 할 일·가계부·혈당 하위 탭) · 🌾 농업(`/agri` = 농사·스마트팜) · 🏠 홈. 유리 질감 상단 막대, `/map` 빼고 글자 1.1배(`body.z11`). 옛 주소 `/todo`·`/money`·`/sugar`·`/farm`·`/smartfarm`은 그대로 열림(묶음 화면의 해당 탭). 홈(`/`)은 맨 위 KPI 3칸(날씨·대장 키움 PIN·봇 오늘) → ⚡ 당일 부각·🧲 조용한 매집 → 🛰️ 지금 돌아가는 것 → 옛 봇 운영판은 접어 둠(`details.botops`).
- ★ **12-31 화면별 개편(PC 기준, 1200~1300px↑에서 여러 단)**: `/care` 3단 · `/feed` 3칸(키키 | 리나 | 산야 큰 칸, 1:1:2) · `/bots` 지도 칩 = 하나씩 전환(`showMap`, localStorage `bots_map`, mermaid는 보이는 카드만 `renderMaps`) · `/weather` 3단(관제~2층 / 분야 공격 / 분야 그 밖) · `/theme` 4단(상승 이유 ①② / 상승 상위 / 하락 — 손님 화면도 같은 HTML) · `/picks` 당일 부각 아래 왼쪽 메뉴(`#pkm`)+오른쪽 한 카드(`#pkg`, localStorage `picks_pane`) · `/calendar` 달력 맨 위·미리 사기 창 표시 없음·아래 3단. 좁은 화면은 전부 한 줄로 쌓임.
- (옛 설명) 9개 탭 + 단축키(`1~9` 번호키, `n`/`p` 이전·다음, 우측 하단 `◀`/`▶` 버튼, `?tv=1` 파라미터 유지): `lina → feed → bots → engines → weather → map → picks → calendar → 🏠 홈(/)` (12-09 홈 추가).

---

## 5. 외부 데이터 & 실시간 시세 전환 규칙

| 외부 대상 | 사용 화면/API | 호출 주기 & 세션 규칙 |
|---|---|---|
| **한투 `KisAPI.for_quotes()`** (`FHKST11300006`) | `/api/anchor_live` (60s)<br>`/api/mk_cards` (120s)<br>`/api/lowpbr_live` (120s)<br>`/api/lina` (15s) | `anchor_session()`: `08:00~09:00` **`NX`**(프리장) · `09:00~15:30` **`J`**(정규장) · `15:30~20:00` **`NX`**(애프터) · 그 외 `J`. *(단, `/api/lina`는 `market="J"` 고정)* |
| **한투·키움 계좌 주문 API** | `/api/lina/act` | `trade_accounts.kis_for(daybot\|swing)` 또는 `KiwoomAPI`로 실잔고 확인 후 시장가 매도. |
| **Naver 금융/지수** | `/map` (`/api/map`) | `kr_heatmap.quotes()` (100종목 청크, 30초 캐시) — `PREOPEN`+`PRE_MARKET`일 땐 NXT 프리장가 자동 선택. |
| **Yahoo Finance 일봉** | `/map` 미국 짝꿍 (`us_pairs`) | `query1.finance.yahoo.com` (10분 캐시, 밤사이 미국 정규장 등락). |
| **Discord REST API v10** | `/feed` (`/api/feed`) | 봇 토큰 2종(`DISCORD_BOT_TOKEN`, `DISCORD_BOT_TOKEN_N`)으로 키키·리나·산야 채널 최근 100건 직접 조회(20초 캐시). |
| **CDN (`marked`, `mermaid`) & `git`** | `/bots` | `marked@12.0.2`, `mermaid@10.9.1` 브라우저 렌더링 + `subprocess.run(["git", ...])` 최근 14일/80건 커밋 로그. |

---

## 6. 대시보드 내부 동작 · 보안 · 설정값 해부

### 6.1 `5000`번 vs `5100`번 보안 · 접근제어 · 매도 흐름도

```mermaid
flowchart TD
    REQ["외부 / 내부 요청"] --> PORT{"포트 구분"}
    PORT -->|":5000 (Tailscale 전용)"| RT{"요청 경로?"}
    RT -->|"GET 화면 · API"| OK1["조회 응답 (보유종목·손익 포함)"]
    RT -->|"POST /api/pause · resume · set_limit"| NOPIN["PIN 검사 없이 즉시 실행<br/>master_risk 변경"]
    RT -->|"POST /api/lina/act"| PIN{"DASHBOARD_PIN<br/>hmac.compare_digest"}
    PIN -->|"틀림 / 미설정"| DENY1["거부 (pin: false)"]
    PIN -->|"일치 (_sell_lock 획득)"| ACT{"action?"}
    ACT -->|"release"| REL["_pop(key) → manual_watch_log → 리나 알림"]
    ACT -->|"sell"| SESS{"정규장 09:00~15:20 &<br/>등록 qty > 0?"}
    SESS -->|"아니오"| DENY2["차단 (장외·오매도 방지)"]
    SESS -->|"예"| EXEC["min(등록qty, 가용qty) 시장가 매도<br/>→ _pop → -0.224% 보정 기록 → 리나 알림"]

    PORT -->|":5100 (guest_dashboard)"| GATE{"_gate() IP 확인<br/>127.0.0.0/8 · 100.64.0.0/10<br/>또는 guest_ips.txt?"}
    GATE -->|"미등록 IP"| F403["403 차단 (+ 서버 ufw 방화벽)"]
    GATE -->|"허용 IP"| GRT{"경로?"}
    GRT -->|"그 외 경로 (/lina, /api/pause 등)"| F404["404 없음"]
    GRT -->|"GET /api/picks"| STRIP["strip_private():<br/>semi.hold · counter.hold 제거 후 반환"]
    GRT -->|"GET /api/anchor_live · lowpbr_live · mk_cards"| SHARE["dashboard.py 핸들러·캐시 공유"]
```

### 6.2 저PBR 김태성 백그라운드 채우기 & `/picks` 처리 흐름
1. `/api/lowpbr_live` 요청 시 `_lowpbr_kim()`이 당일 `semi_pick.HIGH_CACHE`(6개월 고점)와 `semi_pick.FIN_CACHE`(`FIN_VER=2` 재무)를 확인해요.
2. 비어 있으면 백그라운드 데몬 스레드 `fill()`을 1회 띄워 채우고(`_LOWPBR_KIM["tried"]` 300초 쿨다운), 완료 즉시 `_LOWPBR_LIVE["t"] = 0`으로 캐시를 비워 다음 요청에 바로 새 계산이 반영되게 해요.
3. 프리장·애프터(`NX`)에 시세가 `0`으로 오는 종목은 상단 실시간 등락 순위(`top`)에서는 빼되, 전일 종가(`low_pbr_watch.last_close()`)를 이용해 하단 `🔬 김태성 기준 통과`(`kim`) 계산에는 포함해요.

### 6.3 핵심 캐시 · 폴링 · 숫자 설정값 표
| 항목 | 파일 · 위치 | 값 |
|---|---|---|
| 메인 `/` · `/lina` · `/feed` · `/map` JS 폴링 | `dashboard.py:362`, `lina_watch_view:290`, `discord_feed:166`, `heatmap_view:182` | `5초` / `15초` / `20초` / `30초` (`/picks`는 수동 새로고침) |
| 실시간 한투 시세 서버 캐시 | `lina_watch_view:27`, `dashboard.py:551, 601, 742` | `/lina` `15초`, `anchor_live` `60초`, `mk_cards` `120초`, `lowpbr_live` `120초` |
| `/map` 그룹 · 네이버시세 · 미국짝꿍 캐시 | `kr_heatmap.py`, `us_pairs.py:21` | 그룹 `30분(1800s)`, 시세 `30초`, 미국짝꿍 `10분(600s)`, 분야날씨 `1일 1회` |
| `/api/lowpbr_live` 김태성 재시도 쿨다운 & 상한 | `dashboard.py:675, 694, 728` | 실패 쿨다운 `300초`, `top`/`kim` 각 상위 `15종목`, `5일 등락` 하루 1회 캐시 |
| `/api/themes` 최근 창 | `dashboard.py:405-408` | 최근 `10분` `sector_flow` 상위 `5개` |
| `/api/feed` 채널 조회 & `/calendar` 조회 범위 | `discord_feed.py:91`, `event_hub.py:490` | 채널당 최근 `100건` / `오늘 -60일 ~ +366일` (`앞으로 30일` 요약) |
| `/lina` 매도선 근접 표시 & 수수료 보정 | `lina_watch_view.py:26, 28` | `NEAR_PCT = 1.0%`, `FEE_DRAG_PCT = 0.224%` |
| 손님 화면 IP & 허용 대역 | `guest_dashboard.py:25-26` | 포트 `5100`, 상시 허용 `127.0.0.0/8` + `100.64.0.0/10` + `guest_ips.txt` |

---

## 7. 아라가 전수 조사 중 발견한 연결점 메모 (누리 전달용)

> 아라가 대시보드 관련 파일들을 전수 대조하며 찾은 **UI·보안·문서·레거시 불일치**들이에요. (추정이 포함된 부분은 "추정"이라고 표시했어요.)

1. ✅ **(12-09 고침 — 첫 화면에 메뉴, 메뉴 끝에 🏠 홈(9번 키), 2칸 배치, 한도 기본값 70만)** **메인 `/` 화면만 상단 `NAV` 누락 + 2칸만 쓰는 `.grid-3` + 구 한도 `266000` + `cbot` CSS 잔재 (`interface/dashboard.py:99, 127-145, 207, 274, 290, 434`)**
   - `/lina`·`/feed`·`/bots`·`/engines`·`/weather`·`/map`·`/picks`·`/calendar` 8개 화면은 `bot_overview.NAV`로 서로 이동할 수 있는데, 정작 첫 화면 `/`에는 `NAV`가 없고 `NAV` 메뉴에도 `/`로 돌아오는 탭이 없어요.
   - 또 `#summary-cards`가 3열(`.grid-3`)인데 12-06 `cbot` 카드를 빼면서 2개만 렌더링돼 오른쪽 1열이 비어 보이고, 한도 input placeholder·JS 기본값·`/api/set_limit` fallback이 아직 옛 한도 **`266000`**(현행 `unified_risk` `700,000`원)으로 적혀 있어요.

2. ✅ **(12-09 — 재개·한도 변경에 PIN, 긴급중단은 막는 쪽이라 PIN 없이 유지. 캐시 잠금은 겹쳐도 시세 한 번 더 받는 정도라 그대로)** **긴급 제어 API 3종 무인증 + `:5000`/`:5100` 공유 캐시 락 부재 (`interface/dashboard.py:419-436, 551-765`)**
   - `/api/lina/act`는 `DASHBOARD_PIN`을 검사하지만, 전봇을 멈추는 `/api/pause`, `/api/resume`, `/api/set_limit`은 PIN 체크가 없어요(Tailscale 전용이라 외부 노출은 막혀 있으나, 본 화면 실수 클릭이나 같은 Tailscale 내 접근에는 무방비).
   - `:5000` Flask 스레드와 `:5100` `guest_dashboard` 스레드가 `_ANCHOR_LIVE`, `_MKCARD_LIVE`, `_LOWPBR_LIVE`, `_C5`, `_LOWPBR_KIM` dict를 별도 `threading.Lock` 없이 함께 읽고 쓰므로 동시 만료 시 중복 한투 API 호출 가능성이 있어요(추정).

3. ✅ **(12-09 — 손님 화면 08~20시 2분 자동 새로고침, 실적 라벨·계산 중·예상치 없음 안내 추가. 색은 의도: 큰형님은 증권사 앱처럼 빨강 오름)** **손님 화면(`guest_view.py`) vs 대장 화면(`picks_view.py`) 표시 불일치 4건**
   - **상승/하락 색 반전:** `guest_view.py:13`은 빨강 상승/파랑 하락(`--g:#f87171, --r:#60a5fa`)인데 `picks_view.py:13`은 초록 상승/빨강 하락(`--g:#4ade80, --r:#f87171`)을 써요(`dashboard.py:61-62`는 변수명 `--green:#ef4444`와 실제 색이 반대).
   - **저PBR 실적 라벨 누락:** `picks_view.py:80`은 컨센서스가 없을 때 `r.grow_src==='실적'`을 `📊 최근 4분기 영업익 작년보다`로 구분하지만 `guest_view.py:120`은 구분 없이 무조건 `영업익 ...`으로 표기해요.
   - **대기/제외 안내 누락:** `picks_view.py:81-82`의 `kim_ready`(계산 중)와 `nocons`(추정치 없음 N개) 안내가 `guest_view.py`엔 없어요.
   - **새로고침 문구 차이:** `guest_view.py:38` 안내는 *"2분마다 지금 시세로 바뀌어요"*라고 적혀 있으나 JS `setInterval` 자동 갱신은 없어서 실제로는 새로고침해야 바뀐 시세가 보여요.

4. ✅ **(12-10 — 시세는 프리장·애프터에 NXT로. 매도 기록가는 정규장 매도라 그대로)** **`lina_watch_view.py`의 KRX(`"J"`) 고정 및 `sell_price` 기록 방식 (`interface/lina_watch_view.py:98-111, 204-213`)**
   - `/picks` 실시간 API 3종은 `anchor_session()`으로 프리장·애프터에 `NX` 시세를 받지만, `lina_watch_view._prices()`는 기본 `market="J"`로만 조회해요. 또 전량 매도 시 `manual_watch_log`에 적는 `sell_price`가 실제 체결가가 아니라 `_prices()` 15초 캐시 조회가 기반이에요.

5. ✅ **(12-09 — 이 지도 게시로 '대시보드·데이터' 옛 목록 지움, daybot·sbot 지도의 /botmap 주소 고침. MAPS 옛 dict는 .md 없을 때 대비로 남김)** **`bot_overview.py` `infra` 목록 & `bot_maps.py` 동기화 필요 (`interface/bot_overview.py:91-118`, `bot_maps.py`, `docs/botmaps/{daybot,sbot}.md`)**
   - `bot_overview.py`의 `infra`("대시보드 · 데이터")가 현재 `/bots`에 접혀 남는 유일한 카드인데, 화면 목록에 **`/weather`가 빠져 있고**, 쌓는 데이터에 이미 접힌 **"코인: 업비트 봉 09:05 · 펀딩비·미결제·김프 09:10 · 30초 시세"**(`111줄`) 및 옛 크론(`FDR 20:40`, `쏠림 30분`, `MBN 14:30`) 설명이 남아 있어요.
   - `daybot.md:4`, `sbot.md:4` 문서엔 여전히 옛 주소 `/botmap`으로 적혀 있고, `bot_maps.py:13-385` 안의 `daybot`/`sbot` `MAPS`·`PARTS`·`STORY` dict는 `.md` 파일 우선 분기(`438-441줄`)에 가려 미사용 레거시로 남아 있어요.

6. **기타 경미한 잔재 (`weather_view.py`, `engine_board.py`, `calendar_view.py`, `discord_feed.py`)**
   - ✅(12-13 — `weather_board`는 cbot_state.json 대신 alternative.me 공포탐욕 직접) `weather_view.py:78, 82, 113` 및 `weather_board.py:26, 130-149`에 `coin` API 필드/`cbot_state.json` 읽기 잔재가 남아 있어요.
   - `engine_board.py:2, 19-21, 71-76` docstring이 아직 `/bots 세 번째 탭`으로 적혀 있고, `month` 조회 시 `cbot` 과거 매도 내역을 함께 집계해요.
   - `calendar_view.py`는 `event_hub.calendar_data()`가 내려주는 `origin` 필드를 UI에 표시하지 않고, `discord_feed.py:8, 37`엔 산야 옛 설명과 코인 키워드(`비트 24시간|펀딩`)가 남아 있어요.

- ✅ 12-16 `/bots` 🧭 지도에 **🔌 키움·한투 API 지도** 카드 추가(`bot_maps.MAPS`에 `dir: apimaps` — `docs/apimaps/kiwoom.md`·`kis.md`, 아라 초안·누리 실측).

- ✅ 12-17 📋 `/holdings` 보유 점검(`interface/holdings_view.py` + `intelligence/holdings_review.py` → `holdings_review.db:review`) · API `/api/holdings_review[/done|/undo]` POST, PIN 필수(매번 입력, localStorage X) · 지금 시세 `multi_price` · NAV '📋 보유' · 손님 :5100 없음(시험으로 확인).

- ✅ 12-17 💬 `/meeting` 삼자 회의실(`interface/meeting_room.py`, 아라 작성·누리 검토) — `01_회의실.md`(아라 폴더) 덧붙이기(flock) · `POST /api/meeting`(읽기)·`/api/meeting/post`(쓰기) 둘 다 PIN · NAV 💬 회의실 · 손님 :5100 없음.
- ✅ 12-17 🛡️ KIWOOM CARE 종목당 카드 하나(리나 실시간 + 누리·아라 평가 합침), 넓으면 카드 2단·폰 1단, 필터·정렬, 키움 외(한투 봇 계좌) 리나 등록은 맨 아래 작은 칸.
- ✅ 12-17 🛡️ **KIWOOM CARE** `/care`: 📋 리나 + 📋 보유 점검 합침(①실시간 관리·②평가·대응, 넓으면 2단·폰은 탭), PIN 열 때마다, `/lina`·`/holdings`는 넘김, `holdings_view.py` 삭제, NAV 한 칸.
- ✅ 12-17 `/lina` 카드에 ⚡단타 체크(평단 -8% 줄 표시, PIN·확인 창) → `/api/lina/act` action `danta_on`/`danta_off`.
- ✅ 12-21 홈 3단(아라 0cac2fb): `interface/work_board.py`(협업판 일감 표 읽기·완료·추가, flock) · `POST /api/tasks[/toggle|/add]` 모두 PIN · PIN은 회의실과 같이 브라우저 기억(dash_pin).
- ✅ 12-22 손님 :5100에 `/theme`·`/api/theme_today` 추가(대장 OK — 시장 정보만) · 손님 홈 h1 옆 링크.
- ✅ 12-22 대장 생활 코너(아라 f4fcbc6): `interface/life_store.py`(DB `~/다운로드/대장/생활/daejang_life.db` · todo·ledger·farm_plot·farm_log·farm_photo) · `interface/life_view.py` · `/todo` `/money` `/farm` `/smartfarm` + `/api/todo|money|farm…` 전부 PIN(`_life_pin_ok`, 헤더 X-Dash-Pin도) · 사진 PIL 검사·uuid 이름·realpath 확인 · 손님 없음.
- ✅ 12-25 🩸 혈당 `/sugar`(대장 "식전 한 번·밤 한 번, 그래프로"): `life_store.add_glucose/glucose_summary/delete_glucose`(표 `glucose`) · `/api/sugar|sugar/add|sugar/del` PIN · 입력(지금 15시 전이면 식전·뒤면 밤 자동 선택)·7·30일 평균·최고/최저·SVG 그래프(2주·1달·3달·1년, 100 기준선 — 넘으면 빨강·이하 파랑, 대장 "주식처럼") · 홈 타일·메뉴에 🩸 · 손님 없음.
