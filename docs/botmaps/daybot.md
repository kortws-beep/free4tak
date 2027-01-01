# 🧭 영암9 봇 마스터 지도 #1: `daybot` 완전 해부

> **기준일:** 2026-12-08 최신 소스코드 기준 (`.env`·키·상태파일·로그 미열람)  
> **작성:** 아라 (읽기 전용 분석) · 대시보드 `/bots` 🧭 지도 탭 및 운영 파악용 전체 지도

---

## 1. 한눈에 보는 `daybot`과 하루 이야기

> **한 줄 정의:**  
> 한투 **1번 기본 계좌(`KIS_*`, 약칭 `D`)**에서 ① 아침 06:00 리나가 뽑아 둔 **단기 스윙 후보(고무공·반도체·반작용)**를 3슬롯(최대 7거래일)으로 돌리고, ② 거래소 공시(KIND)에서 뜨는 **주주가치 자사주 공시**를 전용 1슬롯(5거래일)으로 잡는 자동매매 봇이에요.  
> *(12-03부터 옛 키움 조건검색·음봉·이벤트 단타 신규매수는 끄고(`DAYBOT_OLD_ENGINES=0`), 남아 있던 옛 종목 매도 감시만 유지 중이에요.)*

### 📖 이야기로 따라가는 `daybot`의 하루
1. **전날 밤~새벽(준비 작업):** 어젯밤 20:10에 리나 크론이 전 종목 일봉을 DB에 모아두면, 새벽 06:00에 리나가 그 일봉과 네이버 재무·수정주가를 뒤져 **고무공·반도체·반작용 후보 메모(`morning_picks.json`)**를 만들어 둡니다.
2. **아침 07:10 · 08:55(날씨 지시):** 관제탑 키키가 세계 증시·뉴스를 보고 `daybot`의 개인 메모장(`daybot_state.json`)에 **오늘 날씨**를 적어 둡니다. `쉼`이면 그날 사지 않고(★12-25 매수 터널: 아침 쉼에도 **그날 '공격' 분야 종목 1칸**과 **자사주 칸**은 엶), `방어`면 금액을 절반으로 줄이고 반작용 슬롯만 씁니다.
3. **08:00~08:50(출근·프리장 감시):** `daybot`이 웹소켓 전화선을 다시 연결하고, 보유 종목이 있으면 프리장 NXT 시세로 매도 감시부터 시작합니다. **★12-23 장외(프리장·애프터장)는 익절만 — 평단 +0.5% 아래 자동 매도(손절·기한정리·손실 트레일링)는 `_do_sell`에서 보류 → 09:00 정규장에서**(대장 즉시매도는 그대로). 08:30엔 계좌 총액을 재서 시드 계단(400만→500만)을 올릴지 확인합니다.
4. **09:00~15:20(장중 사냥):** 09:00부터 **자사주 엔진**이 2분마다 거래소 공시를 훑어 좋은 자사주 공시를 찾고, 09:01~10:00 사이엔 **단기 스윙 엔진**이 아침 후보로 빈 슬롯을 채웁니다. (대장이 `!날씨해제`를 누르면 그 시각부터 60분 동안 스윙 창이 한 번 더 열립니다. ★12-15 아침 태세가 방어·쉼이던 날의 해제는 **나눠 사기** — `_pace_block()`을 스윙·음봉·이벤트·일반 엔진 앞과 `_do_buy_locked`(마지막 안전망)에서 봄 — 한 건 산 뒤 30분 쉬고, 11:50 전엔 남은 슬롯 절반까지만. 막힌 스윙 후보·자사주 공시는 '시도함'에서 지워 30분 뒤 다시.)
5. **장중 5초마다(감시와 손익 챙기기):** 한 번 산 종목은 5초마다 시세를 보며 `+3%` 추적 시작 → `+5%` 30% 익절 → 고점 대비 `-3%/-4%` 트레일링, `-15%` 손절, `7거래일째 15:10` 기한 정리를 수행합니다. 주문만 내고 끝내지 않고 **90초 뒤 실제 계좌 잔고로 팔렸는지 확인**한 뒤 장부에 적습니다.
6. **장 마감 후(기록과 연결):** 사고판 내역은 `daybot` 개인 장부(`daybot_trade_history.db`)와 4봇 통합 장부(`master_trades.db`)에 남고, 리나가 20분마다 증권사 원본 체결 내역과 맞춰 **“봇·리나·대장 중 누가 사고팔았는지”**를 `account_ledger.db`에 정리합니다. 16:00엔 키키가 이 장부들을 모아 대장에게 성적표를 보냅니다.

---

## 2. 전체 데이터 흐름 지도 (어디서 와서 어디로 가나)

> **읽는 법:** 네모(`[ ]`)는 일하는 프로그램, 원통(`[( )]`)은 장부(DB)와 메모장(JSON), 화살표(`-->`)는 데이터가 흘러가는 방향이에요.

```mermaid
flowchart LR
    subgraph EXT["1. 외부 세계 (데이터·주문 창구)"]
        KIS_API["한투 OpenAPI<br/>(계좌 KIS_* / 시세 KIS_QUOTE_*)"]
        KIS_WS["한투 웹소켓<br/>(H0STCNI0 체결통보 · H0STCNT0 틱)"]
        KIND_WEB["거래소 KIND<br/>(todaydisclosure.do · 뷰어)"]
        NAVER["네이버 금융<br/>(수정주가 · 재무 · 실시간 시세)"]
        MST["한투 종목마스터 zip<br/>(코스피 · 코스닥)"]
    end

    subgraph UP["2. 앞단 공급 프로그램 (데이터 채우기)"]
        CRON_M["월 07:50 update_stock_master<br/>평일 20:10 collect_daily_data"]
        LINA_FLOW["리나 18:30 market_flow<br/>(지수 · 수급 · 신용)"]
        LINA_MP["리나 06:00 / 09:10 morning_picks<br/>(rubber_ball · semi_pick · counter_pick)"]
        LINA_KD["리나 30분 / daybot 2분<br/>kind_disclosure"]
        KIKI_WX["키키 07:10 / 08:55<br/>weather_control"]
        KIKI_RISK["키키 1분 unified_risk<br/>(합산 70만 손실 감시)"]
        LINA_MAN["리나 수동등록/익절<br/>(D 계좌 @d 관리)"]
    end

    subgraph STORE["3. 중간 장부(DB) · 메모장(JSON)"]
        DB_TF[("lina_bot/kr_theme_finance.db<br/>일봉 · 마스터 · 테마")]
        DB_TL[("lina_bot/three_month_leader_log.db<br/>market_index · market_regime")]
        JS_MP[("intelligence/morning_picks.json<br/>고무공 · 반도체 · 반작용")]
        DB_KD[("intelligence/kind_disclosure.db<br/>disc · detail")]
        JS_LW[("lina_bot/manual_watch_state.json<br/>리나 등록 종목 D·K·S")]
        JS_ST[("daybot_state.json<br/>포지션·날씨·시드·명령·대기열")]
    end

    subgraph BOT["4. daybot 본체 (systemd yeongam9-daybot)"]
        DB_MAIN["메인 루프 (5초)<br/>매도감시 · 체결검증 · 잔고대조 · 보충매수"]
        DB_SCAN["스캔 스레드 (60초)<br/>스윙 엔진 · 자사주 엔진"]
        DB_WS["웹소켓 스레드<br/>실시간 체결가·체결통보"]
    end

    subgraph OUT["5. 기록 장부 & 뒷단 소비처"]
        DB_DH[("daybot_trade_history.db<br/>trades · candidate_log")]
        DB_MT[("master_trades.db<br/>master_trades · positions · risk")]
        DB_AL[("account_ledger.db<br/>fills(주체판정) · orders")]
        DB_MC[("backtest/data/minute_cache.db<br/>신호·매수 종목 1분봉")]
        DOWN_DASH["대시보드 (/) · /engines · /weather<br/>/bots · /bots · /map · /picks · /lina"]
        DOWN_KIKI["키키 (!d상태/매도/정지/성과/분석)<br/>kiki_system (로그감시·16:00 성적표)"]
        DOWN_REP["evening_report · performance<br/>리나 20분 장부동기화 · 16:05 분봉수집"]
        INFRA["워치독 (30초) · heartbeat.sh (5분)<br/>backup.sh · rotate_logs"]
    end

    MST --> CRON_M --> DB_TF
    KIS_API --> CRON_M
    NAVER --> LINA_FLOW --> DB_TL
    DB_TF --> LINA_MP
    NAVER --> LINA_MP
    KIS_API --> LINA_MP --> JS_MP
    KIND_WEB --> LINA_KD --> DB_KD
    KIKI_WX --> JS_ST
    DB_MT --> KIKI_RISK --> DB_MT
    LINA_MAN --> JS_LW

    JS_MP --> DB_SCAN
    DB_KD --> DB_SCAN
    DB_TL --> DB_MAIN
    DB_TF --> DB_MAIN
    JS_LW --> DB_SCAN
    JS_ST <--> DB_MAIN
    DB_MT <--> DB_MAIN
    KIS_API <--> BOT
    KIS_WS --> DB_WS --> DB_MAIN

    DB_MAIN --> DB_DH
    DB_SCAN --> DB_DH
    DB_MAIN --> DB_MT
    DB_DH --> DB_AL
    KIS_API --> DB_AL
    DB_DH --> DB_MC

    DB_DH --> DOWN_DASH
    DB_MT --> DOWN_DASH
    JS_ST --> DOWN_DASH
    DB_DH --> DOWN_KIKI
    DB_MT --> DOWN_KIKI
    JS_ST --> DOWN_KIKI
    DB_AL --> DOWN_REP
    DB_MT --> DOWN_REP
    BOT --> INFRA
```

---

## 3. `daybot`에 연결된 모든 프로그램 목록 & 간단 설명

> **`daybot`과 직·간접적으로 연결된 운영 프로그램을 5개 층으로 빠짐없이 정리했어요.**

### A. 본체 및 직접 불러 쓰는 핵심 부품 (12개)
| 파일 경로 | 프로그램 이름(역할) | 무슨 일을 하는지 (사람 말 설명) | 실행 방식 |
| :--- | :--- | :--- | :--- |
| `bots/daybot.py` | **`daybot` 본체** | 스윙·자사주 매수, 5초 매도 감시, 90초 체결 확인, 잔고 대조, 보충매수, 키키 명령 처리 | `systemd` 상시 실행 |
| `core/swing_pick.py` | **단기 스윙 규칙** | `morning_picks.json`에서 후보를 읽고(국면 50%↑ 고무공 먼저 / 아래면 반도체 먼저, 반작용 1슬롯 우선), `+3%` 추적·`+5%` 30% 익절·`-4%/-3%` 트레일링·`-15%` 손절·`7거래일` 정리 계산 | `daybot`이 매분 호출 |
| `core/buy_tunnel.py` | **🚇 매수 터널(12-28~)** | 모든 엔진 매수가 `_do_buy_locked`에서 지나감: 관문 skip(정규장만·**5칸 = 일반 4 + 자사주 1**(+잉여 50만↑·보통·공격이면 1칸)·고가주 20%·30일 재매수·물량 일정·같은 분야 2(두 봇 합쳐)·과열 +5%(자사주 예외)) / 대기(09:10 전·장중 쉼(자사주 예외)·셋 다 10분 하락·잔량비<1·거래량<10만 → `_tunnel_retry` 1분마다, 15:20 skip) · 금액 = min(엔진 금액, 칸 금액 80만) · **아침 쉼에도 공격 분야 1칸 + 자사주 칸 가동** · 스윙 엔진은 대기 종목을 '시도함'에서 빼 다음 1분에 다시 · ★12-25 2차 ⑤-나②: **고무공은 전일 대비 +2%↑면 대기**(+2% 아래로 내려오면 삼, 끝내 안 내려오면 15:20 skip — 데이봇이 스윙 출처 `sub`를 넘김, 대기 뒤 산 것도 `swing_src` 남김) | `daybot` 매수마다  ★ **12-31 👻 그림자 판정**(대장 "터널이 쉬고 있어 곤란"): 칸 없음·날씨 방어로 주 슬롯 0일 때 스윙 후보 6개를 `_swing_shadow` → `buy_tunnel.shadow('daybot')` — `sbot_shadow`/`daybot_shadow`로 따로 기록, 칸 부족만 빼고 관문 끝까지, **주문 0 · 대기 목록 안 씀**, 종목당 하루 1번(대기는 10분 뒤), 15:40 요약에 👻 줄 · 성적은 리나 20:45 채점  ★ **01-01 4-b 과열(전날 종가)**: 20일선 이격 +15%↑·5일 +20%↑·전날 회전율 10%↑ → skip(자사주 예외), 5일 +15~20% 꼬리표만 |
| `core/buyback_signal.py` | **자사주 공시 판독기** | KIND 공시 본문 HTML을 3단계로 크롤링해 취득 주식수·금액·목적(주주가치)을 캐내고 상장주식 `1%↑`(하락장 시총 `1,000억↑`) 통과 여부 판정 | `daybot`이 매분 호출 |
| `core/kis_api.py` | **한투 API 창구** | 한투 REST 호출(초당 ~12회 스로틀), KRX/NXT 시간대 자동 분기, 반올림 매수(`round_qty`), 잔고·주문가능현금·시세·기간별손익 조회 | `daybot` 수시 호출 |
| `core/kis_websocket.py` | **한투 실시간 전화선** | 웹소켓으로 내 계좌 체결통보(`H0STCNI0`)와 보유 종목 실시간 체결가 틱(`H0STCNT0`) 수신 (세션 외엔 연결 중지) | `daybot` 안 별도 스레드 |
| `core/daybot_db.py` | **daybot 장부 관리자** | `daybot_trade_history.db`에 매수·매도·부분매도·취소삭제(`void_buy`)·당일 실현손익·후보 검토 기록 저장 | `daybot` 주문/체결마다 |
| `core/master_db.py` | **4봇 통합 장부 관리자** | `master_trades.db`에 실시간 보유·체결 기록 갱신, 타 봇 중복 보유 확인, 전봇 긴급중단(`is_paused_all`) 확인 | `daybot` 매 루프·매매마다 |
| `core/seed_ladder.py` | **시드 계단 계산기** | 매일 08:30 계좌 총액(주식 평가+현금)을 확인해 100만 단위 오를 때마다 종목당 금액(115만→150만) 상향, 500만 초과 시 출금 알림 | `daybot` 08:30 일 1회 |
| `core/market_regime.py` | **시장 국면 온도계** | 전 종목 일봉 DB를 계산해 **20일 이동평균선 위 종목 비율(%)** 산출 (`35%` 미만=하락장, `50%` 미만=약한 장) | `daybot` 하루 첫 계산 후 캐시 |
| `core/weather_control.py` | **날씨판 번역기** | 키키가 `daybot_state.json`에 써 둔 오늘 날씨(`쉼`·`방어`·`보통`·`공격`·해제 시각)를 읽어 봇 행동 결정 | 키키 쓰고, `daybot` 읽음 |
| `core/common_utils.py` | **공용 도구함** | 파일 잠금 상태 읽기/쓰기(`read_state`·`update_state` — 명령 유실 방지), 호가 단위 계산(`get_hoga_unit`), 한국 시각·주말 판별 | 전 모듈 공용 |
| `interface/notifier.py` | **디스코드 전령** | 매수·매도·체결실패·시드계단 알림을 키키/산야 디스코드 채널로 전송 (전송 실패 시 `logs/notify_failed.log` 백업) | `daybot` 이벤트마다 |

### B. 앞단(Upstream) 공급 프로그램 — `daybot`이 읽는 재료를 만드는 곳 (12개)
| 파일 경로 | 무엇을 만드나 (출력) | 무슨 일을 하는지 (사람 말 설명) | 누가 · 언제 돌리나 |
| :--- | :--- | :--- | :--- |
| `intelligence/morning_picks.py` | `morning_picks.json`, `morning_picks_history.db` | 고무공·반도체·반작용·닻·방패를 한 파일에 모으고 날짜별 이력(회복 온도계) 저장 | `lina_bot` 평일 `06:00`·`09:10` |
| `intelligence/rubber_ball.py` | `rubber` 후보 목록 | 최근 3개월 상승 유지 + 1개월 고점 `-15%↓` 급락 종목을 반등 점수 순으로 선별(★12-25 2차 ⑤-나①: 1개월 **-40%↓는 맨 뒤 ⚠️깊음** — 손절 22%, `swing_pick`이 데이봇 매수에서 뺌) | `morning_picks` `06:00` 호출 |
| `intelligence/semi_pick.py` | `semi` 후보 + 고점·재무 캐시 | `반도체_` 관심그룹 중 6개월 수정주가 고점 `-50%↓` & 올해 영업이익(추정/최근4분기) 증가 종목 추출 | `morning_picks` `06:00` 호출 |
| `intelligence/counter_pick.py` | `counter` 후보 목록 | AI 비관련 분야(반도체·전력·원전·신재생·로봇 제외)에 `semi_pick`과 같은 기준 적용 | `morning_picks` `06:00` 호출 |
| `intelligence/kr_heatmap.py` | 섹터 그룹·시세 공급 | 한투 관심그룹 목록을 불러와 그룹 분류 및 네이버 실시간 시세 결합 | `semi_pick`·`counter_pick`·`morning_picks` 호출 |
| `intelligence/sector_watch.py` | 관심그룹 종목 목록 | 대장이 한투 앱에 등록한 관심그룹(분야+`new`+`SUB`) 조회 | `rubber_ball` 호출 |
| `intelligence/kind_disclosure.py` | `kind_disclosure.db` (`disc`) | 거래소 KIND '오늘의 공시' 100건씩 수집·분류(수주·실적·자사주 등) 후 종목코드 매칭 | `daybot` 장중 **2분마다** + `lina_bot` **30분마다** |
| `lina_bot/collect_daily_data.py` | `kr_theme_finance.db` (`kr_stock_daily_data`) | 전 상장종목 일봉·외인/기관 수급 수집 (`backfill_investor.py`가 `20:30` 수급 보완) | `cron` 평일 `20:10` (+`20:30`) |
| `lina_bot/update_stock_master.py` | `kr_theme_finance.db` (`kr_stock_master`) | 한투 공식 코스피·코스닥 마스터 zip을 받아 상장종목 코드↔이름 갱신(스팩 제외) | `cron` 매주 월 `07:50` |
| `intelligence/market_flow.py` | `three_month_leader_log.db` (`market_index`) | 네이버·한투·금투협에서 코스피/코스닥 지수·수급·신용 수집 (`daybot`이 거래일 수 계산에 사용) | `lina_bot` 평일 `18:30` |
| `intelligence/weather_ai.py` + `news_weather.py` + `kiki.py` | `daybot_state.json` (`weather`, `paused`) | 자금시장 날씨판 판정 결과를 `weather_control.apply()`로 `daybot` 상태에 기록 | `kiki` 매일 `07:10`, 평일 `08:55` |
| `core/unified_risk.py` | `master_trades.db` (`master_risk`) | 전봇 당일 합산 손실(한도 `70만 원`, 70% 경고)을 감시해 넘으면 `paused_all=1` 발동 | `kiki_system` **1분마다** |

### C. 뒷단(Downstream) 소비·연동 프로그램 — `daybot` 데이터를 읽어 쓰거나 명령하는 곳 (21개)
| 분류 | 파일 경로 | 연결 대상 데이터 | 무슨 일을 하는지 (사람 말 설명) |
| :--- | :--- | :--- | :--- |
| **대시보드** | `interface/dashboard.py` | `master_trades.db`, `master_risk`, `daybot_state.json` | 메인 `/` 손익 카드(5초 갱신), 보유 포지션 배지, 합산 손실 게이지, `/api/pause`·`resume`·`set_limit` 제어 |
| **대시보드** | `interface/engine_board.py` | `daybot_trade_history.db` (`trades`) | `/engines` 엔진별 성적표 — `buyback`·`swing`·`dip_leader` 등 태그별 손익·승률 비교 |
| **대시보드** | `interface/weather_view.py` | `daybot_state.json` (`weather`, `paused`, `override`) | `/weather` 날씨판 — 오늘 날씨에 따른 `daybot` 실제 태세·해제 여부 표시 |
| **대시보드** | `interface/bot_overview.py` & `bot_maps.py` | `CHANGELOG_KO.md`, 봇 구조 | `/bots` 봇 기능 소개·이력 필터, `/bots` 🧭 지도 탭 봇 지도 표시 |
| **대시보드** | `interface/heatmap_view.py` & `picks_view.py` | `daybot_state.json`, `morning_picks.json` | `/map` 히트맵에 내 보유종목(`🟡`) 표시, `/picks` 오늘의 후보 표시 |
| **대시보드** | `interface/lina_watch_view.py` | `manual_watch_state.json` (`@d`), 한투 `D` 계좌 | `/lina` 화면에서 데이봇 계좌에 리나로 등록된 종목 시세·전량매도·해제 실행 |
| **키키 관제** | `interface/kiki.py` & `kiki_cmd.py` | `daybot_state.json`, `daybot_trade_history.db`, `master_trades.db` | `!daybot상태/매도/정지/시작/재시작`, `!매도`, `!전체상태/재시작`, `!날씨/날씨해제`, `!리스크중단/재개`, `!성과/분석` 및 자연어 명령 처리 |
| **키키 데이터** | `interface/kiki_data.py` | `daybot_state.json`, `daybot_trade_history.db` | 활성 봇 조회, DB 미청산 포지션(`buy_tag` 포함), 당일 실현손익 집계 |
| **키키 감시** | `interface/kiki_monitor.py` | `daybot_trade_history.db`, `master_trades.db` | 장중 합산 손실 경보(-10만) 및 매일 `15:35` `sbot·daybot` 일일 요약 리뷰 전송 |
| **키키 시스템** | `interface/kiki_system.py` | `logs/daybot.log`, `master_trades.db` | `daybot.log` 토큰/호출한도 에러 2분 연속 시 자동 재시작(300초 쿨다운), 1분 리스크 체크, 16:00 성적표 호출 |
| **키키 브리핑** | `interface/kiki_briefing.py` | `daybot_state.json` 매핑 보유 | 브리핑 상태 파일 맵 포함 *(참고: 저녁 브리핑 손익 합산엔 daybot 누락)* |
| **성적·장부** | `intelligence/evening_report.py` | `master_trades.db`, `daybot_state.json`, `account_ledger.db` | 매일 `16:00` 데이봇 오늘/이달 손익, 시드 계단(`🪜`), 주체별 실현(`📒`), 한도 경고 리포트 생성 |
| **성적·장부** | `core/account_ledger.py` | 한투 `TTTC0081R`, `daybot_trade_history.db`, `account_ledger.db` | 리나가 20분마다 한투 원본 체결을 긁어와 `봇`·`리나`·`대장` 주체를 판정하고 선입선출 실현손익 계산 |
| **성적·통계** | `core/performance.py` | `daybot_trade_history.db` | `!성과상세` 호출 시 `⚡ 단타봇` 승률·PF·MDD·샤프지수 집계 |
| **리나 연동** | `lina_bot/lina_bot.py` · `manual_autosell.py` · `core/trade_accounts.py` | `manual_watch_state.json` (`@d`), `master_trades.db`, 한투 `D` 계좌 | 대장이 `D` 계좌로 수동 매수/단타한 종목(`@d`)을 리나가 자동 익절·3분마다 잔고 체크 자동 해제(`daybot`은 `@d` 매수·간섭 안 함) |
| **사후 분석** | `intelligence/signal_minute_collect.py` | `daybot_trade_history.db`, `minute_cache.db` | 매일 `16:05` `daybot` 후보·매수 종목의 1분봉을 3거래일간 자동 수집(백테스트용) |
| **사후 분석** | `intelligence/sector_engine.py` | `daybot_trade_history.db` (`candidate_log`) | 매일 `16시 이후` `daybot` 후보로 들어온 종목을 섹터 장부(`seen`)에 기록·미분류 추적 |
| **유틸·복구** | `intelligence/manual_vs_signal.py` · `fix_manual_master.py` | `daybot_trade_history.db`, `master_trades.db` | 수동매매 vs 봇 신호 성과 비교 분석 / 누락된 수동매도 기록 복구 도구 |

### D. 실행 · 감시 · 백업 · 보조 스크립트 (12개)
| 파일 경로 | 역할 요약 | 실행 주기 / 조건 |
| :--- | :--- | :--- |
| `deploy/systemd/yeongam9-daybot.service` *(+루트 사본)* | `python3 -u bots/daybot.py` 데몬 실행 (`Restart=on-failure`, `30초` 대기, 로그 `logs/daybot.log`) | 부팅 시 자동 실행 (상시) |
| `deploy/systemd/yeongam9-watchdog-daybot.timer` & `.service` & `watchdog_daybot.sh` | `/tmp/hb_daybot`이 **300초(5분)** 넘게 안 찍히면 `yeongam9-daybot` 강제 재시작 (의도적 정지 시 건너뜀) | 타이머 **30초마다** 체크 |
| `deploy/heartbeat.sh` | `sbot · daybot · kiki · lina` 서비스 살아있나 확인해 Healthchecks.io 외부 감시 핑 전송 (꺼져 있으면 `/fail`) | `crontab` **5분마다** |
| `bot.sh` & `deploy/sudoers-yeongam9` | `daybot` 시작·정지·재시작·로그·워치독 제어 셸 스크립트 & 비밀번호 없는 `systemctl` 권한 | 수동 명령 / 키키 재시작 |
| `open_bot_logs.sh` & `deploy/open-bot-logs.desktop` | 리눅스 로그인 시 `logs/daybot.log` 실시간 창 자동 띄우기 | 로그인 시 |
| `deploy/backup.sh` & `deploy/restore.sh` | SQLite WAL 안전 백업(`daybot_trade_history.db`, `master_trades.db`, `account_ledger.db` 등) 및 새 서버 복원 | 매주 토 `03:17` cron / 복구 시 |
| `scripts/rotate_logs.py` | `logs/daybot.log`가 50MB 넘으면 압축 보관 후 비우기 | 매월 1일 `04:17` cron |
| `scripts/data_check.py` | `daybot_trade_history.db` 등 전체 DB 마지막 기록일 신선도 점검 (`DATA_CATALOG.md` 기준) | 수동 점검 |
| `scripts/sell_at_breakeven.py` | 특정 종목 본절가 도달 시 `daybot_state.json` `pending_cmd`로 매도 명령 전달 | 필요 시 수동 |
| `scripts/make_review_packs.py` | `bots/daybot.py` 기준 import 2단계 파일을 묶어 리뷰 팩 생성 | 필요 시 수동 |

### E. (참고) 꺼져 있는 옛 단타 엔진 연결 모듈 6종 (`DAYBOT_OLD_ENGINES=0` 비활성)
- `core/kiwoom_api.py`: 키움 조건검색 WebSocket 조회 → `three_month_leader_log.db`(`kiwoom_cond_log`) 기록.
- `core/daybot_db.py::python_scan_hits`: 리나가 기록한 `three_month_leader_log.db`(`leader_obs`, `danta_obs`) 파이썬 검색식 결과 조회.
- `intelligence/sector_monitor.py`: `sector_monitor.db`에서 바통 터치(급가속 섹터) 조회.
- `day_trade_scout_candidates.json`: `intelligence/day_trade_scout.py`가 만든 JSON(2시간 이내 3순위 fallback).
- `core/sector_gate.py`: 하락장 때 당일 주도 섹터 TOP 5(`theme_open_obs`) 종목만 통과시키는 관문.
- `core/dip_leader.py` & `core/event_sector.py`: `14:30` 음봉 급락 반등 엔진 / `mtn_morning.db`(`event_theme`) 기반 폭락일 이벤트 대장주 엔진 *(이미 보유했던 `dip_leader` 종목 매도 감시만 활성)*.

---

## 4. 사용 DB · 테이블 · JSON 파일 완전 해부

### ① SQLite 데이터베이스 목록 & 내부 테이블 스키마

| DB 파일 경로 | 테이블명 | 주요 컬럼(칸) | 누가 쓰나 | 누가 읽나 |
| :--- | :--- | :--- | :--- | :--- |
| **`daybot_trade_history.db`** | **`trades`** | `id, code, stock_name, buy_price, buy_time, sell_price, sell_time, qty, profit_rate, sell_reason, buy_tag, hold_days` | `daybot` (`daybot_db.py`) | `daybot` 일손실 체크, `engine_board`, `kiki_cmd/data/monitor`, `performance`, `account_ledger`, `signal_minute_collect`, `evening_report` |
| **`daybot_trade_history.db`** | **`candidate_log`** | `id, ts, code, stock_name, source_tier, price, change_rate, ask_bid_ratio, bought, skip_reason, raw_market_data, raw_hoga_data` | `daybot` (`daybot_db.py`) | `signal_minute_collect`, `sector_engine`, `data_check`, 백테스트 |
| **`master_trades.db`** | **`master_trades`** | `id, bot_type, code, stock_name, buy_price, buy_time, sell_price, sell_time, qty, profit_rate, profit_krw, sell_reason, ai_score, ai_reason, foreign_5d, institution_5d, market_status, buy_tag, hold_days, is_partial` | `daybot`, `sbot` (`master_db.py`) | `dashboard`, `evening_report`, `unified_risk`, `kiki_monitor`, `performance` |
| **`master_trades.db`** | **`master_positions`** | `bot_type, code, stock_name, entry_price, current_price, qty, buy_time, profit_rate, profit_krw, buy_tag, ai_score, stage, updated_at` | `daybot`, `sbot` | `dashboard`(`/api/positions`), `lina_bot`(이중등록 방지), `evening_report`, `kiki_monitor` |
| **`master_trades.db`** | **`master_risk` / `risk_resume`** | `master_risk`: `id, date, total_loss_krw, daybot_loss_krw, sbot_loss_krw, cbot_loss_krw, total_profit_krw, risk_level, paused_all, daily_loss_limit, updated_at`<br>`risk_resume`: `date` | `unified_risk` (1분마다), `dashboard` / `kiki_cmd` | `daybot`, `sbot`, `dashboard`(`/api/risk`), `evening_report` |
| **`intelligence/kind_disclosure.db`** | **`disc`** | `acptno(PK), date, time, company, code, title, submitter, kind` | `kind_disclosure.py` (`daybot` 2분·`lina` 30분) | `daybot` (`buyback_signal`), `low_pbr_watch` |
| **`intelligence/kind_disclosure.db`** | **`detail`** | `acptno(PK), kind, shares, amount, purpose` | `buyback_signal.py` (KIND 뷰어 파싱 캐시) | `daybot` (`buyback_signal`) |
| **`account_ledger.db`** | **`fills` / `orders`** | `fills`: `account, ord_dt, ord_tmd, odno, side, code, name, qty, price, amount, actor, why, synced_at`<br>`orders`: `ts, account, who, side, code, qty, note` | `account_ledger.sync` (리나 20분), `lina_bot`·`manual_autosell`(`log_order`) | `evening_report`(`📒` 주체별 실현), `account_ledger` 리포트 |
| **`lina_bot/kr_theme_finance.db`** | **`kr_stock_daily_data` / `kr_stock_master` / `kr_theme_stocks`** | 일봉(종목명 키)·외인/기관 수급 / 코드↔이름 / 테마 구성 | `collect_daily_data`(20:10), `update_stock_master`(월 07:50) | `market_regime`, `morning_picks`, `kind_disclosure` |
| **`lina_bot/three_month_leader_log.db`** | **`market_index` / `market_regime` / `manual_watch_log`** | 지수 일봉 / 20일선 위 비율(%) / 리나 수동 등록·해제 이력 | `market_flow`(18:30), `market_regime`, `lina_bot` | `daybot`(거래일 계산·국면), `account_ledger`(리나 이력 매칭) |
| **`intelligence/morning_picks_history.db`** | **`picks`** | 날짜별 `morning_picks.json` 통째 + 💎·👀 개수(회복 온도계) | `morning_picks.py` (`06:00`, `09:10`) | 대시보드·사후 복기 |
| **`backtest/data/minute_cache.db`** | **`signal_targets` / `bars`** | `daybot후보`·`daybot매수` 대상 3일치 한투 1분봉 | `signal_minute_collect.py` (`16:05`) | 백테스트 |

### ② JSON 상태·설정 파일 & `daybot_state.json` 19개 키 해부

- **`intelligence/morning_picks.json`**: `date`, `at`, `rubber`(고무공), `semi.good`(반도체), `counter.good`(반작용), `anchor`, `shield` → 리나가 `06:00`/`09:10`에 쓰고 `daybot` 스윙 엔진과 대시보드 `/picks`가 읽음.
- **`lina_bot/manual_watch_state.json`**: 키 형식 `코드`(K), `코드@d`(D), `코드@s`(S) → 리나가 관리하고, `daybot`은 전체 키를 읽어 매수 중복 제외.
- **`token_{계좌번호}.dat` / `token_quote.dat`**: 한투 OAuth 토큰 피클 캐시(`access_token`, 만료시각).

**`daybot_state.json` 내부 키 19개 전체 목록 (모두 파일 잠금 `update_state` 보호):**
| 키 | 내용 | 쓰는 곳 → 읽는 곳 |
| :--- | :--- | :--- |
| `positions` | 추적 중인 보유종목 상세(`entry_price, qty, buy_time, source_tier, buy_tag, peak_price, buy_ts, held_trading_days, target_amount, partial_done, topup_done, swing_src, swing_release, slot`) | `daybot` → `daybot`, `kiki_cmd` |
| `sold_today` / `sold_today_date` | 당일 손실·본절 매도 `{code: 시각}` & 기준 날짜 (재매수 금지용) | `daybot` → `daybot` |
| `code_name_map` | `{종목코드: 종목명}` 맵 | `daybot` → `daybot`, `kiki_cmd` |
| `sell_verify` / `partial_verify` / `cancel_reconcile` | 매도(전량/30%) 후 90초 실잔고 체결확인 대기열 & 미체결 매수 취소 후 90초 부분체결 확인 대기열 | `daybot` → `daybot` |
| `buyback_state` / `event_state` | 오늘 처리한 자사주 공시 접수번호 `{date, done}` / *(옛 이벤트 엔진 잔재)* | `daybot` → `daybot` |
| `last_update` | 마지막 루프 저장 시각 (`HH:MM:SS`) | `daybot` → `kiki_data` |
| `seed_checked` / `seed_level` / `seed_total` | 시드 계단 오늘 점검일 / 현재 계단(400만~500만) / 마지막 계좌 총액 | `daybot`(`seed_ladder`) → `daybot`, `evening_report` |
| `weather` | `{date, state, score, label, override, (override_at, orig_state)}` — ★12-15 `orig_state` = 해제 전 원래 태세 | `kiki`(`weather_control`) → `daybot`, `weather_view` |
| `pace_buys` | `{date, times:[HHMM…]}` | ★12-15 자동 신규 매수 시각 — 아침 방어·쉼을 대장이 해제한 날 **나눠 사기**(`weather_control.pace_check`: 매수 한 건 뒤 30분, 11:50 전엔 남은 슬롯 절반·최소 1) 판단용 |
| `paused` / `pause_reason` | 매수 정지 플래그 & 사유(`"weather_rest"` / `"manual"` / `""`) | `weather_control`·`kiki_cmd` → `daybot`, `kiki_cmd`, `weather_view` |
| `daily_loss` / `loss_date` | `!daybot시작` 시 `kiki_cmd`가 초기화용으로 같이 기록 (`daybot`은 DB 실손익을 직접 사용) | `kiki_cmd` |
| `pending_cmd` / `cmd_result` | 키키 원격 명령(`{"type":"sell", "code":...}`) ↔ `daybot` 처리 결과 응답 (양쪽 처리 후 `None` 정리) | `kiki_cmd` ↔ `daybot` |

---

## 5. 외부 데이터 & 증권사 API 통신 목록

### ① 한국투자증권 OpenAPI (`core/kis_api.py` · `core/kis_websocket.py`)
- **계좌 분리:** `daybot`은 **무접미사 기본 계좌(`KIS_APPKEY`, `KIS_SECRET`, `KIS_CANO`, `KIS_ACNT_PRDT_CD`)**를 사용 (`token_{CANO}.dat`). 시세만 보는 앞단·대시보드 모듈들은 `KisAPI.for_quotes()`(`KIS_QUOTE_APPKEY`/`SECRET`, `token_quote.dat`)로 분리해 `daybot` 잔고조회와 초당 호출 한도 충돌을 방지해요.
- **실제 `daybot` 본체가 부르는 한투 REST TR 9종 (+ 옛 엔진 3종):**
  - `CTCA0903R`: 휴장일 체크 (`is_market_open`)
  - `TTTC8434R`: 실계좌 잔고 조회 (50종목 초과 연속조회 포함)
  - `TTTC8908R`: 주문가능 현금(미수불가) 조회
  - `FHKST01010100`: `UN`(KRX+NXT 통합) 현재가·등락률·상장주식수·시총
  - `FHKST11300006`: 복수시세 (`NX` 시장 NXT 시세 확인용)
  - `TTTC0012U` *(거부 시 구TR `TTTC0802U`)*: 현금 매수 (`KRX` 정규 `+1호가` / `NXT` 프리·애프터 지정가)
  - `TTTC0011U` *(거부 시 구TR `TTTC0801U`)*: 현금 매도 (`KRX 01` 시장가 / `NXT 00` `-2호가` / 16시~ `KRX 41` 애프터 `-3호가`)
  - `TTTC0013U` *(거부 시 구TR `TTTC0803U`)*: 미체결 매수·매도 주문 취소
  - `TTTC8715R`: 당일 기간별 매매손익(수동매도 실제 체결가 확인)
  - *(옛 엔진 `OLD_ENGINES=1`만)* `FHKST01010200`(호가), `FHKST03010100`(일봉), `HHKCM113004C7`/`C6`(관심그룹)
- **한투 WebSocket (`ws://ops.koreainvestment.com:21000`):**
  - `H0STCNI0` (실시간 체결통보 — 미체결 매수 취소 실패 시 실제 체결 수량 보정)
  - `H0STCNT0` (보유종목 실시간 체결가 틱 — 30초 내 최신 틱이면 REST 대신 1순위로 매도 판단)

### ② 그 외 외부 사이트 · 공공/포털 데이터 (모두 API 키 없이 HTTP 조회)
| 외부 출처 | 주소 / 대상 | 받아 오는 내용 | 누가 받나 |
| :--- | :--- | :--- | :--- |
| **거래소 KIND** | `kind.krx.co.kr/disclosure/todaydisclosure.do` + 뷰어 3단계(`disclsviewer.do` → `.htm`) | 오늘/전일 공시 목록, 자사주 공시 본문(취득주식수·금액·목적) | `kind_disclosure.py`, `buyback_signal.py` |
| **네이버 금융** | `polling.finance.naver.com` / `api.finance.naver.com/siseJson.naver` / `m.stock.naver.com/api/stock/{code}/finance/{annual\|quarter}` / `m.stock.naver.com/api/index/{KOSPI\|KOSDAQ}/price` | 실시간 시세·시총, 6개월 수정주가 최고가, 연간·분기 영업이익, 코스피·코스닥 일봉 | `kr_heatmap.py`, `semi_pick.py`, `market_flow.py` |
| **한투 종목마스터** | `new.real.download.dws.co.kr/common/master/{kospi\|kosdaq}_code.mst.zip` | 전 상장주권 코드↔종목명 (스팩 제외) | `update_stock_master.py` (매주 월 07:50) |
| **금투협 (KOFIA)** | `freesis.kofia.or.kr/meta/getMetaDataList.do` | 예탁금·미수·반대매매·신용 | `market_flow.py` (평일 18:30) |
| **Healthchecks.io** | `.env` `HC_PING_URL` | `yeongam9-daybot` 등 4개 서비스 5분 생존 신고 | `deploy/heartbeat.sh` (cron 5분) |
| **디스코드** | 키키 · 산야 채널 | 매수/매도/시드/장애 알림 및 `!daybot` 명령 | `notifier.py`, `kiki.py` |

---

## 6. `daybot` 내부 동작 해부 (스레드 · 시간표 · 흐름 · 안전장치 · 상수)

### ① 3개 스레드 분업 구조
1. **메인 루프 (`DayBot.run`, 세션 5초 / 외 60초):** 하트비트·토큰·명령 처리 → 주말/휴장/시드계단/중단 체크 → 30초 미체결 취소 → 120초(만기 시 30초) 실계좌 잔고 대조 및 체결 검증 → 전 포지션 5초 매도 감시 → 보충매수 → 상태 저장.
2. **백그라운드 스캔 스레드 (`_scan_thread`, 1개만 동시 실행):** API 지연으로 메인 루프 하트비트가 멈추지 않게 **단기 스윙(60초 주기)**·**자사주(60초 주기, KIND 2분 수집)** 매수 탐색을 전담 (`_order_lock`으로 보충매수와 현금 충돌 차단, `_positions_lock`으로 상태 보호).
3. **웹소켓 스레드 (`_ws`):** 체결통보·실시간 체결가 수신 (주말·휴장·`19:50~08:00`에는 정지).

### ② 하루 통합 시간표 (앞단·본체·뒷단 모두 포함)
| 시각 | 주체 | 동작 내용 |
| :--- | :--- | :--- |
| **00:00 첫 루프** | `daybot` | 주말·휴장일 확인 · `sold_today` 리셋 · 전 보유종목 `held_trading_days +1` |
| **06:00** | `리나` | `morning_picks.json` 선계산 (고무공·반도체·반작용·닻) |
| **07:10** | `키키` | 자금시장 날씨 1차 판정 → `daybot_state.json`에 `weather`·`paused` 기록 |
| **(월 07:50)** | `cron` | 상장종목 마스터 갱신(`update_stock_master.py`) |
| **08:00** | `daybot` · `리나` | `daybot` 5초 감시 세션 시작(08:00~08:50 NXT `-2호가` 매도) · 리나 수동등록 익절/자동해제 감시 시작 |
| **08:30** | `daybot` | 시드 계단 일 1회 점검 (`400만→500만` 터치 시 종목당 금액·방어금·일손실 한도 상향) |
| **08:50~09:00** | `daybot` | 주문 불가 시간 (매도 보류) |
| **08:55** | `키키` | 최종 날씨 판정 기록 |
| **09:00** | `daybot` | **자사주 엔진** 가동(전일 `15:20~`·장전 공시는 `09:05~`, 장중 공시는 `+2분~`) · **보충매수** 가동 |
| **09:01~10:00** | `daybot` | **단기 스윙 엔진** 집중 매수 창 (대장 `!날씨해제` 시 해제 시각부터 `60분간` 재오픈, 최대 `15:20`) |
| **09:10** | `리나` | `morning_picks.json`에 방패(`shield`) 추가 및 산야 DM 요약 |
| **15:10** | `daybot` | 보유 기한 정리 개시 (스윙 **7거래일째**, 자사주 트레일링 미진입 **5거래일째** 전량 매도) |
| **15:20~15:30** | `daybot` | 신규 매수 전체 마감 · 장종료 동시호가 매도 보류 |
| **15:30~19:50** | `daybot` · `키키` | 애프터장 매도 재개(**12-23~ 익절만** · NXT `15:30~` `-2호가` / 비NXT `16:00~` KRX `41` `-3호가`) · `15:35` 키키 일일 리뷰 |
| **16:00 / 16:05** | `키키` · `리나` | `16:00` 저녁 성적표(`evening_report`) 전송 / `16:05` `daybot` 후보·매수 종목 1분봉 수집(`signal_minute_collect`) |
| **18:30 / 20:10** | `리나` · `cron` | `18:30` 지수·수급(`market_flow`) / `20:10` 전 종목 일봉 수집(`collect_daily_data`) |
| **19:30 / 19:50** | `daybot` | `19:30` 보충매수 마감 · `19:50` 세션 종료(웹소켓 정지, 야간 60초 대기, 당일 강제청산 없음) |

### ③ 매수 · 매도 핵심 규칙 요약 (`2026-12-08` 최신 검수 반영본 기준)
- **단기 스윙 매수(3슬롯, 반작용 1 고정):**
  - 국면 `35%` 미만(하락장)이면 **주 1 + 반작용 1**, `35%` 이상이면 **3슬롯(반작용 1 우선)**, `50%` 이상은 **고무공→반도체**, `50%` 미만은 **반도체→고무공** 순.
  - 날씨 `방어`면 **반작용 슬롯만** + 금액 절반(`57.5만`); `보통/공격`이면 국면과 무관하게 **전액(`115만`, 계단 최대 `150만`)**.
  - 필터: 보유중 · 당일 손실/본절 재매수금지(`sold_today`) · 리나 등록 전 계좌(`manual_watch_state.json`) · 타 봇 보유(`master_positions`) · 체결대기 중 제외. 주문은 지정가 `+1호가`(수량 반올림 목표 `+30%`까지 허용), 30초 미체결 취소 후 90초 뒤 실잔고 보정.
- **자사주 매수(전용 1슬롯, 50만 원 고정):** KIND 공시 중 주주가치 목적 & 상장주식 `1%↑`(하락장 시총 `1,000억↑`) 통과 종목.
- **매도 규칙:**
  - **스윙:** 손절 `-15%` / 기한 `7거래일째 15:10` / `+3%` 추적 시작 → `+5%`에 `30%` 부분익절(소량 2~3주도 1주 익절) → 트레일링(1차 전 고점 `-4%`, 1차 후 고점 `-3%`).
  - **자사주:** 트레일링 전 손절 `-10%`·`5거래일째 15:10`, `+5%` 도달 시 `30%` 익절 + 고점 `-2%` 트레일링(최소 `+1%` 보장, 기한 연장).
  - **공통 검증:** 매도 접수 후 90초 뒤 실계좌 강제 조회로 체결 확인 후 기록(미체결 시 묶인 매도 주문 선취소 후 다시 감시).

### ④ 매수·매도 흐름도 (Mermaid)

```mermaid
flowchart TD
    S["매수 점검"] --> G1{"정지·날씨 쉼·합산 손실 중단?"}
    G1 -->|"예"| X1["신규 매수 안 함"]
    G1 -->|"아니오"| G2{"daybot 일 손실 한도(시드 5%)?"}
    G2 -->|"예"| X2["오늘 신규 매수 끝"]
    G2 -->|"아니오"| R["국면 확인(20일선 위 종목 비율)"]
    R --> W1{"09:01~10:00 또는 날씨 해제 뒤 60분?"}
    R --> B1{"자사주 전용 1슬롯 비었나?"}
    W1 -->|"예"| P["오늘의 후보 읽기"]
    P --> D{"국면 35% 미만(하락장)?"}
    D -->|"예"| D2["고무공·반도체 1 + 반작용 1"]
    D -->|"아니오"| N2["3슬롯(반작용 1 고정) — 50%↑ 고무공 먼저 / 아래면 반도체 먼저"]
    N2 --> DF{"날씨 방어?"}
    DF -->|"방어"| CO["반작용 슬롯만"]
    D2 --> AMT["금액: 방어면 절반(57.5만), 보통·공격이면 전액(115만) — 국면 무관"]
    DF -->|"보통·공격"| AMT
    CO --> AMT
    B1 -->|"예"| K["KIND 공시: 주주가치 목적 & 상장주식 1%↑ (하락장은 시총 1천억↑)"]
    K --> KA["금액 50만 고정"]
    AMT --> F["거르기: 보유·오늘 판 종목·리나 등록·다른 봇 보유·체결 대기"]
    KA --> F
    F --> C{"주문가능 현금 20만↑?"}
    C -->|"아니오"| SK["다음 분에 다시"]
    C -->|"예"| O["지정가 +1호가 · 수량 반올림(목표 +30%까지)"]
    O --> V["30초 미체결이면 취소 → 실제 잔고로 맞춤"]
```

```mermaid
flowchart TD
    P["보유 종목 현재가(웹소켓 → 안 되면 조회)"] --> T{"무엇으로 샀나"}
    T -->|"스윙"| S1{"-15% 이하?"}
    S1 -->|"예"| ALL["전량 매도"]
    S1 -->|"아니오"| S2{"7거래일째 15:10 이후?"}
    S2 -->|"예"| ALL
    S2 -->|"아니오"| S3{"+3% 닿았나(추적 시작)"}
    S3 -->|"추적 중"| S4{"+5% 30% 익절 했나"}
    S4 -->|"아직"| S5{"+5%?"}
    S5 -->|"예"| P30["30% 익절(2~3주면 1주)"]
    S5 -->|"아니오, 고점 -4%"| ALL
    S4 -->|"했음"| S6{"고점 -3%?"}
    S6 -->|"예"| ALL
    T -->|"자사주"| B1{"트레일링 전: -10% 또는 5거래일째 15:10?"}
    B1 -->|"예"| ALL
    B1 -->|"+5%"| B2["30% 익절 → 고점 -2% 트레일링(최소 +1%)"]
    B2 --> ALL
    ALL --> TM{"매도 가능 시간?"}
    P30 --> TM
    TM -->|"08:50~09:00 · 15:20~15:30 · 20:00~08:00"| WAIT["보류"]
    TM -->|"가능"| EX["정규장 시장가 / 프리·애프터 NXT 지정가"]
    EX --> VF["90초 뒤 실제 잔고로 체결 확인 → 기록, 안 팔린 건 취소 후 다시"]
```

### ⑤ 안전장치 12종 & 숫자 설정값 표
- **안전장치:** ① 옛 엔진 스위치(`OLD_ENGINES=0`) ② 날씨 `쉼` & `!daybot정지` ③ 전봇 합산 손실 한도(`70만 원`, `master_db.is_paused_all`) ④ 날씨 `방어`(반작용만·금액 절반) ⑤ 자체 일손실 한도(시드 계단 `-5%`) ⑥ 주말·휴장일 및 시간대 차단 ⑦ 당일 손실·본절 재매수 금지 ⑧ 중복·리나(전 계좌)·타 봇·체결대기 차단 ⑨ 최소 현금 하한(일반 `50만`, 마지막/지정 `20만`) ⑩ `_order_lock` · `_scan_thread` · `_positions_lock` 동시성 잠금 ⑪ 빈 잔고 `{}` 3회 방어 & 매수 직후 90초 수동매도 오탐 보호 ⑫ 매도 실패 60초 백오프 & 미체결 매도 선취소.

| 분류 | 항목 / 상수 | 값 | 위치 |
| :--- | :--- | :--- | :--- |
| **슬롯** | `swing_pick.SLOTS / COUNTER_SLOTS / DOWN_MAIN_SLOTS` | `3` (반작용 `1` 고정) / 하락장 주 `1`+반작용 `1` | `core/swing_pick.py` |
| **자사주** | 전용 슬롯 / `AMOUNT` / `MIN_RATIO` / `DOWN_MIN_CAP_EOK` | `1` / `500,000원` / `1.0%` / `1,000억` | `core/buyback_signal.py` |
| **금액** | `seed_ladder` (`daybot`) / `BUY_AMT_PER_SLOT` / `DOWN_AMOUNT` | `400~500만` / `115만~150만` / 절반(`57.5~75만`) | `seed_ladder.py`, `daybot.py` |
| **하한·보충** | `MIN_ANALYSIS_CASH` / `LAST_SLOT_MIN_CASH` / `BUY_ROUND_OVER` / `TOPUP_MIN_FILL` | `50만` / `20만` / `+30%` / `70%` | `bots/daybot.py` |
| **스윙 매도** | `START` / `TP1` / `RATIO` / `TRAIL1` / `TRAIL2` / `STOP` / `HOLD_DAYS` | `+3%` / `+5%` / `30%` / `-4%` / `-3%` / `-15%` / `7거래일` | `core/swing_pick.py` |
| **자사주 매도** | `STOP` / `HOLD_DAYS` / `TAKE_PROFIT` / `TRAILING` / `MIN_LOCKED` | `-10%` / `5거래일` / `+5%(30%)` / `-2%` / `+1%` | `buyback_signal.py`, `daybot.py` |
| **한도·국면** | `DAILY_LOSS_LIMIT` / 합산한도 / `PAUSE_BELOW_PCT` | 시드 `-5%` / `70만 원` / `35%` | `daybot.py`, `unified_risk.py` |
| **시간·주기** | 세션 / 스윙창 / 해제창 / 루프 / 취소 / 검증 / 대조 | `0800~1950` / `0901~1000` / `60분` / `5초` / `30초` / `90초` / `120초` | `bots/daybot.py` |

---

## 7. 아라가 전수 조사 중 발견한 연결점 빈틈 (참고 메모)

1. **`/bots` 🧭 지도 탭 (`interface/bot_maps.py`) 보강 여지:** 현재 `/bots` 🧭 지도 탭에도 `PARTS`가 들어가 있지만, 위에서 찾은 **실제 연결 프로그램 40여 개 중 상당수(`engine_board`, `weather_view`, `heatmap_view`, `lina_watch_view`, `evening_report`, `unified_risk`, `performance`, `collect_daily_data`, `update_stock_master`, `market_flow`, `signal_minute_collect`, `manual_autosell`, `backup/restore`, `watchdog` 상세 등)**와 **DB 실제 테이블·컬럼**이 축약되거나 빠져 있어요.
2. **키키 일부 요약에서 `daybot` 누락 확인:**
   - `interface/kiki_briefing.py`의 저녁 브리핑 합산과 `interface/kiki_cmd.py`의 `cmd_total_performance`(기간 누적 개별 줄)가 `sbot` 위주로 되어 있고 `daybot` 줄이 빠져 있어요.
   - 키키 홀드 명령(`!h`, `cmd_hold`)과 10초 급등락 알림(`status_listener`)은 `daybot`을 지원하지 않아요.
3. **인프라 문서 작은 차이:**
   - `deploy/systemd/yeongam9-daybot.service`(정본)와 루트 `yeongam9-daybot.service`(사본)의 섹션 위치가 다르고, `deploy/crontab.txt`는 11-06 스냅샷이라 12-08 신설된 `deploy/heartbeat.sh`가 아직 문서엔 없어요.

- ✅ 12-16 **매수 금지 종목** `core/never_buy.py`(유한양행, 대장)를 `_do_buy_locked` 직전에 확인 → `_buy_fail('매수 금지 종목')`.
- ✅ 12-18 로그: `_swing_heartbeat`(스윙 대기 사유 10분마다 💓) · `_pace_block` 10분 재출력·해제 알림(아라 6de1e8b, 매매 로직 변경 X).
- ✅ 12-19 안건 4 자사주 `buyback_signal.AMOUNT=1,000,000`(seed_ladder reserve는 50만 유지) · 안건 9 `_bear_turn_today()`(market_regime.history 2개로 ≥35→<35 판정) → `swing_pick.exit_action(stop_pct=BEAR_TURN_STOP_PCT 10)` + sbot `hold_codes` 재확인 알림.
- ✅ 12-21 콘솔 `_print_holdings_view()`(1분, `_check_all_positions_for_exit`에서 받은 시세만) — sbot `📦 [SWING] 보유종목`과 같은 모양.
