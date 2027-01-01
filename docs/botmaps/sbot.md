# 🧭 영암9 봇 마스터 지도 #2: `sbot` 완전 해부

> **기준일:** 2026-12-08 최신 소스코드 기준 (`.env`·키·상태파일·로그 미열람, 12-08 오후 수정 반영본 포함)  
> **작성:** 아라 (읽기 전용 분석) · 대시보드 `/bots` 🧭 지도 탭 및 운영 파악용 전체 지도

---

## 1. 한눈에 보는 `sbot`과 하루 이야기

> **한 줄 정의:**  
> 한투 **2번 스윙 계좌(`KIS_*2`, 약칭 `S`)**에서 5개 후보 소스(**KIS 관심그룹 `NEW·SUB` · AI 모멘텀 · 완화 · 유튜브 `MTN·매경` · 대형주 급락 `S7`**)를 한 줄 점수표로 경쟁시켜 **기본 6슬롯(+익절 중 보너스)**, 시드 계단 **종목당 120만~200만 원**으로 중·단기 스윙 매매하고, **고정 `-10%` 손절 / `+5%`에 `30%` 1차 익절 → 고점 대비 `-3%` 트레일링**으로 청산하는 봇이에요.  
> *(보유 기한 강제청산·2차 물타기·ATR 손절/목표가·추세 소스·토마토TV·키움 조건검색·코스피 게이트는 모두 꺼진 상태예요.)*

### 📖 이야기로 따라가는 `sbot`의 하루
1. **전날~새벽 준비 작업:** 어젯밤 `20:10`에 전 종목 일봉 DB(`kr_theme_finance.db`)가 쌓이고, 새벽 `07:50`엔 크론이 최근 3일 핫테마 기준 네이버 뉴스 감성(`news_sentiment.db`)을 모아 둡니다. (★12-16 `sbot_analyzer`가 읽는 "최근 3일 감성"이 날짜 형식 차이로 전체 기간이던 것 고침) 아침 `07:10`·`08:55`엔 관제탑 키키가 `sbot_state.json`에 **오늘 날씨**를 적어 둡니다.
2. **08:00 출근 · 프리장 매도 감시:** `sbot`은 자정이 아니라 `08:00` 장전 세션 진입 첫 루프에 일일 초기화(`sold_today`, `score_cache` 등 리셋)를 하고, 한투 웹소켓(`H0STCNI0` 체결통보)을 켜 예수금을 실시간으로 받습니다. `08:00~08:50` 사이 보유 종목에 매도 조건이 걸리면 NXT 지정가(`-2호가`)로 매도합니다. **★12-23 장외(프리장·애프터장)는 익절만 — 평단 +0.5% 아래 자동 매도(손절 등)는 보류(12-23 아라 검토로 +0.5% 여유), 다음 정규장(09:00)에서 다시 판단**(`market_hours.offhours_loss_block`, 대장 즉시매도는 그대로). `08:30`엔 시드 계단(600만→1,200만)을 점검합니다.
3. **09:20 이후 장중 사냥:** 정규장 개장 직후엔 `09:19`까지 시장을 지켜보다 `09:20`부터 매수를 엽니다.
   - `youtube-live` 서비스가 장중(`07:00~20:00`) MTN·매경 방송 음성을 1시간마다 받아적어 `youtube_picks.db`에 쌓고, 리나가 `08:55`/`14:35`에 `ai_momentum_picks.db`를 채우며, `yeongam9-sector` 서비스가 30초·1분 단위로 `sector_monitor.db`에 섹터·체결강도를 기록합니다.
   - `sbot`은 `KIS new·sub` 관심그룹, 모멘텀, 완화, 유튜브, `S7` 대형주 급락(8대 대형주 10일 고점 `-10%↓`) 후보를 한꺼번에 모은 뒤 **60일 일간 변동성 3% 미만 종목은 거르고**(하락장·`S7` 예외), 통합 바닥점수 `110` 동점 시 `모멘텀 > S7 > 완화 > 관심그룹 > 유튜브` 순으로 줄을 세워 삽니다.
   - 단, 국면 `<35%`·투매(`cap_alert`)·날씨 `방어` 날엔 **하락장 1슬롯**만 돌리고, `10:00~14:30` 코스피200·코스닥150이 시가 대비 `-1.5%` 아래면(`intraday_guard`) 그날 남은 시간 매수를 즉시 멈춥니다.
   - ★12-15 아침 태세가 방어·쉼이던 날 대장이 `!날씨해제`하면 **나눠 사기**: 자동 신규 매수 한 건 뒤 30분 쉬고, 11:50 전엔 남은 슬롯 절반(최소 1)까지만(`_execute_buys_unified` → `weather_control.pace_check`, 매수 시각은 `pace_buys`). 대장 명령 매수·2차 매수는 그대로.
4. **매도 & 전 시간대 체결 확인:** 산 뒤엔 고정 `-10%` 손절, `+5%`에 30% 익절 → 고점 `-3%` 트레일링으로 관리합니다. 대장이 `!h` 홀드를 걸면 손절 체크만 건너뛰고 `+5%`에 닿으면 자동으로 홀드가 풀립니다. **모든 시간대 매도는 접수 즉시 장부에 적지 않고, 실계좌 잔고에서 빠진 걸 확인한 뒤(정규장 5분, 장외 2분 대기)** 기록합니다.
5. **15:30~20:00 애프터장 & 뒷단 연결:** `15:30` 이후엔 애프터장 매도(NXT `-2호가` / 비NXT `16:00~` KRX `-3호가`, **12-23~ 익절만**)와 **저녁 보충매수**(목표 금액 70% 미만 체결 시 매수가 이하일 때)가 돕니다. 사고판 기록은 `sbot_trade_history.db`와 `master_trades.db`에 남고, 리나(20분 장부 동기화)와 키키(16:00 성적표·합산 손실 70만 감시·10초 손익 알림)가 이를 소비합니다.

---

## 2. 전체 데이터 흐름 지도 (어디서 와서 어디로 가나)

```mermaid
flowchart LR
    subgraph EXT["1. 외부 세계 (데이터 · AI · 주문 창구)"]
        KIS2["한투 OpenAPI (2번 계좌 KIS_*2)<br/>+ 웹소켓 H0STCNI0"]
        YT["유튜브 라이브<br/>(MTN · 매경 07:00~20:00)"]
        CLAUDE["Anthropic Claude API<br/>(sbot_analyzer · youtube 추출)"]
        NAVER["네이버 뉴스 API · MBN뉴스<br/>한경 컨센서스(HTML)"]
        KIWOOM_S["키움 REST (섹터모니터 · 키키 관심)"]
    end

    subgraph UP["2. 앞단 공급 프로그램 (재료 채우기)"]
        SV_YT["youtube-live 서비스 (상시)<br/>음성→Whisper→Haiku 추출"]
        SV_SEC["sector 서비스 (상시 30초/1분)<br/>sector_monitor.py"]
        LINA_MOM["리나 08:55 / 14:35<br/>AI 모멘텀 스캐너"]
        LINA_CAP["리나 15:40 / 18:30 / 크론 20:10<br/>투매 · 지수 · 일봉"]
        CRON_NEWS["크론 07:50 news_crawler<br/>+ 09:00·11:00·14:00 키키 HTS"]
        KIKI_CTL["키키 07:10·08:55 날씨판<br/>1분 unified_risk(합산70만)"]
    end

    subgraph STORE["3. 중간 장부(DB) · 메모장(JSON)"]
        DB_YT[("intelligence/youtube_picks.db<br/>youtube_picks · telegram_buzz")]
        DB_MOM[("intelligence/ai_momentum_picks.db<br/>momentum_picks")]
        DB_SEC[("intelligence/sector_monitor.db<br/>sector_flow · stock_momentum")]
        DB_NS[("intelligence/news_sentiment.db<br/>news_sentiment")]
        DB_TF[("lina_bot/kr_theme_finance.db<br/>일봉 · 마스터 · 테마")]
        DB_TL[("lina_bot/three_month_leader_log.db<br/>market_regime")]
        JS_CAP[("lina_bot/cap_alert_state.json<br/>전날 투매 비율")]
        JS_LW[("lina_bot/manual_watch_state.json<br/>리나 등록 @s")]
        JS_ST[("sbot_state.json<br/>peak_tracker · hold · 날씨 · 시드 · 상태")]
    end

    subgraph BOT["4. sbot 본체 (systemd yeongam9-sbot, 60초 루프)"]
        CP["candidate_pool<br/>(모멘텀·완화·유튜브)"]
        AI["sbot_analyzer + sbot_ai_cache.db<br/>(KIS new·sub 상위10 AI 점수)"]
        SB_MAIN["SBot 메인 루프 (60초)<br/>매수 · 매도 · 체결확인 · 보충매수 · 동기화"]
        SB_WS["웹소켓 스레드<br/>실시간 예수금 (cash)"]
        IG[("intraday_guard.json<br/>장중 -1.5% 감지")]
    end

    subgraph OUT["5. 기록 장부 & 뒷단 소비처"]
        DB_SH[("sbot_trade_history.db<br/>trades · candidate_log")]
        DB_MT[("master_trades.db<br/>master_trades · positions · risk")]
        DB_AL[("account_ledger.db<br/>fills(주체판정) · orders")]
        DOWN_DASH["대시보드 (/) · /engines · /weather<br/>/bots · /bots · /map · /lina"]
        DOWN_KIKI["키키 (!s상태/매도/정지/홀드/성과)<br/>10초 손익알림 · 15:35/16:00 성적표"]
        DOWN_WATCH["sbot_exit_watch (3분)<br/>리나 @s 익절/20분 장부동기화 · sector_engine"]
        INFRA["워치독 (30초) · heartbeat.sh (5분)<br/>kiki_system 로그감시 · backup.sh"]
    end

    YT --> SV_YT --> DB_YT --> CP
    KIWOOM_S --> SV_SEC --> DB_SEC --> SB_MAIN
    DB_SEC --> CRON_NEWS
    NAVER --> CRON_NEWS --> DB_NS --> AI
    NAVER --> CP
    LINA_MOM --> DB_MOM --> CP
    LINA_CAP --> DB_TF --> CP
    LINA_CAP --> DB_TL --> SB_MAIN
    LINA_CAP --> JS_CAP --> SB_MAIN
    KIKI_CTL --> JS_ST
    KIKI_CTL --> DB_MT
    JS_LW --> SB_MAIN

    KIS2 <--> CP
    CP --> SB_MAIN
    AI <--> CLAUDE
    AI <--> SB_MAIN
    KIS2 --> SB_WS --> SB_MAIN
    KIS2 <--> SB_MAIN
    SB_MAIN <--> IG
    SB_MAIN <--> JS_ST
    SB_MAIN <--> DB_MT

    SB_MAIN --> DB_SH
    SB_MAIN --> DB_MT
    DB_SH --> DB_AL
    KIS2 --> DB_AL

    DB_SH --> DOWN_DASH
    DB_MT --> DOWN_DASH
    JS_ST --> DOWN_DASH
    DB_SH --> DOWN_KIKI
    DB_MT --> DOWN_KIKI
    JS_ST --> DOWN_KIKI
    JS_ST --> DOWN_WATCH
    DB_SH --> DOWN_WATCH
    DB_AL --> DOWN_WATCH
    SB_MAIN --> INFRA
```

---

## 3. `sbot`에 연결된 모든 프로그램 목록 & 간단 설명

### A. 본체 및 직접 불러 쓰는 핵심 부품 (16개)
| 파일 경로 | 프로그램 이름(역할) | 무슨 일을 하는지 (사람 말 설명) | 실행 방식 |
| :--- | :--- | :--- | :--- |
| `bots/sbot.py` | **`sbot` 본체** | 5소스 후보 통합·60일 저변동성 필터·랭킹 매수, 매도 체크, 전 시간대 체결 확인(`_pending_sells`), 저녁 보충매수, 리나 `@s` 이관, 대장 추가매수 병합, 키키 명령 처리 | `systemd` 상시 (60초 루프) |
| `core/candidate_pool.py` | **후보 공급 합류기** | `ai_momentum_picks.db`(모멘텀), 촉매+차트건전성(완화), `youtube_picks.db`(유튜브)를 모아 `sbot`에 공급 (`ENABLE_TREND=False`로 추세는 꺼짐) | `sbot`이 매 루프/1일 1회 호출 |
| `core/youtube_count.py` | **유튜브 중복 전문가 제거기** | 같은 전문가가 2일 안에 다른 방송(MTN·매경)에서 같은 종목을 추천하면 1번만 세도록 필터링 | `candidate_pool`·`youtube_stock_monitor` 호출 |
| `core/sbot_analyzer.py` | **AI 종목 점수 채점기** | `KIS new·sub` 룰점수 상위 10개 종목에 대해 일봉·5일 수급·과거 이력·뉴스 감성(`news_sentiment.db`)·한경 컨센서스를 붙여 Claude AI 0~100점 채점 (24시간·±5% `sbot_ai_cache.db` 캐시) | `sbot` 매수 분석 시 호출 |
| `core/consensus.py` | **한경 컨센서스 가점기** | 최근 7일 한경 컨센서스 리포트 수·BUY 비율 80%↑·목표가 괴리 20%↑ 시 AI 점수·완화 후보에 가산점 부여 | `sbot_analyzer`·`candidate_pool` 호출 |
| `core/sbot_strategy.py` | **스윙 매매 전략 규칙** | 룰 점수(30점 기본+추세/수급/거래대금), VI·상한가·양봉 필터, 고정 `-10%` 손절·`+5%` `30%` 1차 익절·고점 `-3%` 트레일링 판정 | `sbot` 매 루프 호출 |
| `core/sbot_db.py` | **sbot 장부 관리자** | `sbot_trade_history.db`에 `trades`(매수·물타기·부분/전량매도·수동매도·추가매수 병합·리나 이관·취소 삭제 `void_buy`)와 `candidate_log`(scored/buy/observe) 저장 | `sbot` 주문/체결마다 |
| `core/risk_manager.py` | **ATR 캐시·시간 보정기** | ATR/현재가 30분 캐시(기록용), 시간대 점수 보정, 시장 상태 매수 허용 여부 판정 (`USE_KELLY_FOR_KISNEW=False`로 켈리 금액 계산은 현재 비활성) | `sbot` 분석/매수 시 호출 |
| `core/intraday_guard.py` | **장중 급락 감지기** | `10:00~14:30` 1분마다 KODEX200·코스닥150이 시가 대비 `-1.5%↓`이면 `intraday_guard.json`에 기록하고 그날 신규 매수 중단 | `sbot` 매수 직전 체크 |
| `core/account_sync.py` | **기동 시 DB 정합성 동기화** | `sbot` 재시작 시 실계좌 잔고와 `sbot_trade_history.db`를 맞춰 누락 매수 추가·이미 없는 미청산 행 정리 | `sbot` 시작 시 1회 |
| `core/kis_api.py` | **한투 API 창구 (`KIS_*2`)** | 스윙 계좌 REST 호출(초당 ~12회 스로틀), KRX/NXT 분기, 반올림 매수(`round_qty` +30%) | `sbot` 수시 호출 |
| `core/kis_websocket.py` | **한투 실시간 전화선** | `H0STCNI0` 체결통보 수신으로 예수금(`cash`)·포지션 실시간 갱신 (장외/주말/휴일엔 중지) | `sbot` 내 데몬 스레드 |
| `core/seed_ladder.py` | **종목당 금액(12-25 매수 터널 규칙)** | 매일 `08:30` 계좌 총액 ÷ 6칸, 10만 단위 내림 **양방향**(600만 100만·660만 110만·590만 90만) · 1,200만 초과 시 출금 알림 | `sbot` 08:30 일 1회 |
| `core/lowpbr_pick.py` | **💎 저PBR 전용 칸 후보 '김태성표'(12-28~)** | 저PBR 바구니(`low_pbr_watch.db`, 주 1회 ~180) 중 ① 이익 증가(추정치 올해>작년 / 없으면 최근 4분기·분기 전년비) ② 키움 5일 외인 OR 기관 + ③ 20일선 위 → 6개월 고점 대비 많이 빠진 순 5개 · 재료는 대시보드 semi_pick 캐시(7일 안) · 하루 한 번 · 통과 0개면 칸을 일반에 양보 · 저변동 제외 예외 · `SBOT_LOWPBR=off`로 끔 | `sbot` 통합 후보(`grade=lowpbr`) |
| `core/buy_tunnel.py` | **🚇 매수 터널(12-28~)** | 엔진 매수(통합 후보 `grade`)만 `_do_buy` 앞에서: 관문 skip(정규장만·칸 6(저PBR 1칸 — 김태성표 후보 있는 날만 예약, 없으면 6칸 일반)+잉여·고가주 20%·30일 재매수·물량 일정·같은 분야 2·과열 +5%) / 대기(09:10 전·장중 쉼·셋 다 10분 하락·잔량비<1·거래량<10만, 다음 루프에 다시) / 점수 기록 · 금액 = min(봇 금액, 칸 금액) · 하락장·방어 1칸과 **아침 쉼 1칸 = 그날 '공격' 분야만** · 대장 명령 매수·보충·물타기는 안 거침 · `BUY_TUNNEL=on/log/off` · 기록 `intelligence/buy_tunnel.db` | `sbot` 매수마다  ★ **12-31 👻 그림자 판정**(대장 "터널이 쉬고 있어 곤란"): 칸이 다 차 관찰 기록(30분마다)만 할 때 후보 위 8개를 `_tunnel_shadow` → `buy_tunnel.shadow('sbot')` — `sbot_shadow`/`daybot_shadow`로 따로 기록, 칸 부족만 빼고 관문 끝까지, **주문 0 · 대기 목록 안 씀**, 종목당 하루 1번(대기는 10분 뒤), 15:40 요약에 👻 줄 · 성적은 리나 20:45 채점  ★ **01-01 4-b 과열(전날 종가)**: 20일선 이격 +15%↑·5일 +20%↑·전날 회전율 10%↑ → skip(자사주 예외), 5일 +15~20% 꼬리표만 |
| `core/market_regime.py` · `weather_control.py` | **시장 국면 · 날씨판 연동** | 20일선 위 비율(`<35%` 하락장 / `<50%` 약한 장) 계산, 키키가 적은 날씨(`쉼`·`방어`) 읽기 | `sbot` 매수 시 참조 |
| `core/master_db.py` · `common_utils.py` · `interface/notifier.py` | **통합 장부 · 도구 · 알림** | `master_trades.db` 갱신·`sbo2` 교차보유/긴급중단 확인, 파일락 상태 저장, `[SBOT]` 디스코드 알림 | `sbot` 매 루프·매매마다 |

### B. 앞단(Upstream) 공급 프로그램 — `sbot`이 읽는 재료를 만드는 곳 (13개)
| 파일 경로 | 무엇을 만드나 (출력) | 무슨 일을 하는지 (사람 말 설명) | 누가 · 언제 돌리나 |
| :--- | :--- | :--- | :--- |
| `intelligence/youtube_live_monitor.py` & `youtube_stock_monitor.py` | `youtube_picks.db` (`youtube_picks`, `telegram_buzz`) + 전사문 로그 | MTN·매경 유튜브 라이브 음성을 1시간 단위로 받아 Whisper 전사 → Haiku 5.5로 추천 종목·가격·전문가 추출 (토마토TV는 12-05 중단) | `systemd yeongam9-youtube-live` (상시 `07:00~20:00`) |
| `lina_bot/lina_bot.py` (`daily_momentum_am/pm_report`) & `intelligence/ai_momentum_db.py` | `ai_momentum_picks.db` (`momentum_picks`) | 아침 MBN 전략·뉴스·쏠림지수를 AI로 분석해 핵심 테마→VCP/추세 통과 모멘텀 픽 생성 | `lina_bot` 평일 `08:55` · `14:35` |
| `lina_bot/swing_master.py` & `lina_bot/trend_analyzer.py` | 완화(`light`)·촉매 후보 | 촉매 종목(`_get_catalyst_stocks`)과 차트 건전성(`check_light_chart_health`) 계산 | `candidate_pool` 1일 1회 호출 |
| `intelligence/sector_monitor.py` | `sector_monitor.db` (`sector_flow`, `stock_momentum`) | 키움 REST(`ka90001` 등) + 시세로 상위 10개 테마 거래대금(1분)과 종목별 체결강도·거래량비율(30초) 수집 | `systemd yeongam9-sector` (장중 상시) |
| `intelligence/news_crawler.py` | `news_sentiment.db` (`news_sentiment`) | `sector_monitor.db` 최근 3일 상위 테마 키워드로 네이버 뉴스 API 검색·감성 점수 저장 | `cron` 평일 `07:50` |
| `lina_bot/collect_daily_data.py` & `update_stock_master.py` | `kr_theme_finance.db` | 전 상장종목 일봉·수급(`20:10`) 및 코스피/코스닥 마스터(`월 07:50`) 수집 → `sbot` 60일 변동성·20일 거래대금·국면·이름 보충에 사용 | `cron` 평일 `20:10` / 월 `07:50` |
| `lina_bot/lina_bot.py` (15:40 투매 감시) | `lina_bot/cap_alert_state.json` | 장 마감 직전 신저가 종목 비율 40%↑ 투매 경보 저장 → 다음 날 `sbot` 하락장 `1슬롯` 작동 | `lina_bot` 평일 `15:40` |
| `intelligence/market_flow.py` | `three_month_leader_log.db` | 지수·수급·신용 수집 (`market_regime`의 전 거래일 기준 제공) | `lina_bot` 평일 `18:30` |
| `interface/kiki.py` (`money_weather_collector`, `hts_sync_task`) | `sbot_state.json` (`weather`, `paused`, `watchlist`) | 매일 `07:10`·`08:55` 날씨판 적용 및 `09:00/11:00/14:00` 키움 관심그룹(`업종*`/`테마*`/`new`) 동기화 | `kiki` 스케줄 루프 |
| `core/unified_risk.py` | `master_trades.db` (`master_risk`) | `daybot`(-20만)+`sbot`(-50만) 합산 손실 `70만 원` 초과 시 전봇 긴급중단(`paused_all=1`) 발동 | `kiki_system` **1분마다** |

### C. 뒷단(Downstream) 소비·연동 프로그램 — `sbot` 데이터를 읽어 쓰거나 명령하는 곳 (22개+)
| 분류 | 파일 경로 | 연결 대상 데이터 | 무슨 일을 하는지 (사람 말 설명) |
| :--- | :--- | :--- | :--- |
| **탈출 감시** | `intelligence/sbot_exit_watch.py` | `sbot_state.json` (`positions_detail`), `KIS_*2` | 평일 `09:03~15:18` **3분마다**(`cron`) 예전 보유 종목의 `+5%` 반등(30% 정리 검토)·고점 `-4%` 꺾임·`-5%` 추가 하락을 키키로 알림(주문 없음) |
| **대시보드** | `interface/dashboard.py` | `master_trades.db`, `master_risk`, `sbot_state.json` | 메인 `/` 손익 카드(`sbot-pnl`), 보유 포지션 테이블, 합산 손실 게이지, `/api/pause`·`resume`·`set_limit` 제어 |
| **대시보드** | `interface/engine_board.py` | `sbot_trade_history.db` (`trades`) | `/engines` 엔진별 성적표 (`expert` NEW·`sub` SUB·`s7`·`momentum`·`light`·`youtube`·`수동` 비교) |
| **대시보드** | `interface/weather_view.py` · `bot_overview.py` · `bot_maps.py` | `sbot_state.json`, `CHANGELOG_KO.md` | `/weather` sbot 날씨 태세, `/bots` 기능·이력, `/bots` 🧭 지도 탭 봇 지도 표시 |
| **대시보드** | `interface/heatmap_view.py` (`kr_heatmap.py`) · `lina_watch_view.py` | `sbot_state.json` (`peak_tracker`, `weather`), `manual_watch_state.json` (`@s`) | `/map` 전광판 내 보유(`🟡`) 표시, `/lina` 스윙 계좌 리나 등록 종목 평가·전량매도·해제 |
| **키키 관제** | `interface/kiki.py` & `kiki_cmd.py` & `kiki_data.py` | `sbot_state.json`, `sbot_trade_history.db`, `sbot_ai_cache.db` | `!s상태/매도/정지/시작/재시작`, `!매도`, `!점수기준`, `!s관심`, `!분석`, **`!h`/`!r` 홀드 설정·해제**, `!날씨/해제`, `!리스크`, `!성과` + **10초 손익 변동(`±1만 원`) 실시간 알림(`status_listener`)** |
| **키키 감시·브리핑** | `interface/kiki_monitor.py` · `kiki_briefing.py` · `kiki_system.py` | `sbot_state.json`, `sbot_trade_history.db`, `master_trades.db`, `logs/sbot.log` | 5분/30분/1시간 능동 감시, `15:35` 일일 리뷰, 모닝/저녁 브리핑, `logs/sbot.log` 에러 2분 연속 시 자동 재시작 |
| **성적·장부** | `intelligence/evening_report.py` | `master_trades.db`, `sbot_state.json`, `account_ledger.db` | 평일 `16:00` `sbot` 당일/이달 손익, 시드 계단(`🪜`), 주체별 실현(`📒`), 내일 약한 장 절반 안내 생성 |
| **성적·장부** | `core/account_ledger.py` | 한투 `TTTC0081R`(`KIS_*2`), `sbot_trade_history.db`, `account_ledger.db` | 리나가 20분마다 스윙 계좌 원본 체결을 긁어와 `봇`·`리나`·`대장` 주체를 판정하고 선입선출 실현손익 계산 |
| **성적·통계** | `core/performance.py` | `sbot_trade_history.db`, `master_trades.db` | `!성과상세` 승률·PF·MDD·샤프지수 집계 |
| **리나 연동** | `lina_bot/lina_bot.py` · `manual_autosell.py` · `core/trade_accounts.py` | `manual_watch_state.json` (`@s`), 한투 `S` 계좌 | 대장이 `@s`로 등록하거나 리나가 스윙 계좌로 매수하면 `sbot`은 즉시 장부 `'리나로 이관'` 후 손을 뗌. 리나가 일반 규칙 익절 및 3분마다 잔고 확인 자동 해제 |
| **사후 분류·복구** | `intelligence/sector_engine.py` · `weather_ai.py` · `fix_manual_master.py` | `sbot_trade_history.db` (`candidate_log`), `master_trades.db` | `sbot` 후보를 섹터 장부(`seen`)에 기록, 보유 현황을 날씨 AI 검토에 활용, 수동매도 누락분 복구 |

### D. 실행 · 감시 · 백업 · 보조 스크립트 (12개)
- **`deploy/systemd/yeongam9-sbot.service`**: `python3 -u bots/sbot.py` 상시 실행 (`Restart=on-failure`, 30초, 로그 `logs/sbot.log`).
- **`deploy/systemd/yeongam9-watchdog-sbot.timer` + `.service` + `watchdog_sbot.sh`**: **30초마다** `/tmp/hb_sbot` 확인 → **300초(5분)** 이상 무응답이고 서비스가 active이면 강제 재시작.
- **`deploy/systemd/yeongam9-youtube-live.service` & `yeongam9-sector.service`**: `sbot` 앞단 핵심 서비스 2개(`youtube_live_monitor.py`, `sector_monitor.py`) 상시 실행.
- **`deploy/heartbeat.sh` (`cron` 5분)**: `sbot · daybot · kiki · lina` 생존 여부를 Healthchecks.io로 외부 신고.
- **`bot.sh` · `deploy/sudoers-yeongam9` · `open_bot_logs.sh` · `deploy/backup.sh` · `restore.sh` · `scripts/rotate_logs.py` · `data_check.py` · `sell_at_breakeven.py` · `make_review_packs.py`**: `sbot` 제어, 부팅 로그창, 매주 토 `03:17` SQLite WAL 백업(`sbot_trade_history.db`, `sbot_ai_cache.db` 포함), 월 1회 50MB↑ 로그 압축, DB 신선도 점검, 본전 매도 명령, 리뷰 팩 추출.

### E. (참고) 꺼져 있거나 비활성화된 옛 기능
- `candidate_pool.ENABLE_TREND = False` (추세 소스), `YT_EXCLUDE_CHANNELS = ("토마토TV 증권통",)` (토마토TV), `USE_KELLY_FOR_KISNEW = False` (켈리 금액), `sbot_strategy.USE_ATR_STOP/TARGET = False` (ATR 손절/목표가), `ENABLE_BUY2 = False` (2차 물타기), `MARKET_STATUS_GATE = "0"` (코스피 -2%/-4.5% 게이트), `intelligence/market_safety_stop.py` (`cron` 주석 처리), 키움 조건검색·미너비니·보유기한 강제청산(제거됨).

---

## 4. 사용 DB · 테이블 · JSON 파일 완전 해부

### ① SQLite 데이터베이스 목록 & 내부 테이블 스키마

| DB 파일 경로 | 테이블명 | 주요 컬럼(칸) | 누가 쓰나 | 누가 읽나 |
| :--- | :--- | :--- | :--- | :--- |
| **`sbot_trade_history.db`** | **`trades`** | `id, code, stock_name, buy_price, buy_time, sell_price, sell_time, qty, profit_rate, sell_reason, ai_score, ai_reason, buy_tag, hold_days, grade, stage_reached, atr_val_at_entry` | `sbot` (`sbot_db.py`), `account_sync` | `sbot`(일손실·30일 승률·메타·`buy_tag`), `engine_board`, `kiki_cmd/data`, `performance`, `account_ledger` |
| **`sbot_trade_history.db`** | **`candidate_log`** | `id, ts, code, stock_name, grade, score, rank_score, price, ai_reason, rank, mode(scored/buy/observe)` | `sbot` (`log_candidates`) | `sector_engine`, `data_check`, 백테스트 |
| **`master_trades.db`** | **`master_trades` / `master_positions` / `master_risk` / `risk_resume`** | 통합 매매(`bot_type='sbot'`), 실시간 보유(`stage` 포함), 전봇 리스크(`sbot_loss_krw`, `paused_all`) | `sbot`, `daybot`, `unified_risk` | `dashboard`, `evening_report`, `kiki_monitor`, `lina_bot` |
| **`bots/sbot_ai_cache.db`** | **`ai_cache`** | `code(PK), score, reason, analyzed_at, price_at` | `sbot_analyzer` | `sbot_analyzer` (24시간·±5% 캐시), `kiki_cmd.cmd_analyze` |
| **`intelligence/youtube_picks.db`** | **`youtube_picks` / `youtube_picks_archive` / `telegram_buzz`** | `youtube_picks`: `id, pick_date, stock_name, channel, video_id, video_title, evaluation, expert, created_at`<br>`telegram_buzz`: `id, pick_date, stock_name, channel, video_id, reason, created_at` | `youtube_live_monitor` / `youtube_stock_monitor` | `candidate_pool` (`youtube_picks` 21일 2회+), 산야 참고 알림 |
| **`intelligence/ai_momentum_picks.db`** | **`momentum_picks`** | `id, date, session(am/pm), stock_name, code, reasoning, buy_price, stop_price, tgt_price, consensus_bonus, consensus_reason, result, result_date, result_price, last_checkin, phase, theme, created_at` | `lina_bot` (`08:55`, `14:35`) | `candidate_pool` (`refresh_momentum_candidates`) |
| **`intelligence/sector_monitor.db`** | **`sector_flow` / `stock_momentum`** | `sector_flow`: `ts, theme_cd, theme_nm, flu_rt, rising_num, total_num, trde_amt, flow_rate`<br>`stock_momentum`: `ts, code, theme_cd, theme_nm, change_rate, vol_ratio, trde_amt, cntg_str, accel, rank_in_theme` | `sector_monitor.py` (`yeongam9-sector`) | `sbot` (테마 가산점 +5/+10 · `vol_ratio` 30초 캐시), `news_crawler` |
| **`intelligence/news_sentiment.db`** | **`news_sentiment`** | `id, date, keyword, title, description, link, pub_date, sentiment(긍정/부정/중립), nouns, created_at` | `news_crawler.py` (`07:50` cron) | `sbot_analyzer` (최근 3일 감성 힌트) |
| **`account_ledger.db`** | **`fills` / `orders`** | 스윙 계좌(`2`) 원본 체결 내역 + 주체(`bot`/`lina`/`manual`) + 리나 주문 기록 | `account_ledger.sync` (리나 20분) | `evening_report` (`📒` 주체별 실현) |
| **`lina_bot/kr_theme_finance.db`** | **`kr_stock_daily_data` / `kr_stock_master` / `kr_theme_stocks`** | 일봉(종목명 키)·수급 / 코드↔이름 / 테마 구성 | `collect_daily_data`, `update_stock_master` | `sbot`(60일 변동성·20일 거래대금·종목명), `candidate_pool`, `market_regime` |
| **`lina_bot/three_month_leader_log.db`** | **`market_regime` / `manual_watch_log`** | 전 거래일 20일선 위 비율 / 리나 수동 등록 이력 | `market_regime`, `lina_bot` | `sbot` (`_market_breadth`), `account_ledger` |

### ② JSON 상태·설정 파일 & `sbot_state.json` 전체 키 해부
- **`intraday_guard.json` (루트 경로):** `{"date", "at", "etf", "drop"}` → `sbot`이 `10:00~14:30` `-1.5%↓` 감지 시 기록, 재시작해도 당일 유지.
- **`lina_bot/cap_alert_state.json`:** `{"date", "share", ...}` → 리나가 `15:40` 신저가 투매(40%↑) 시 기록, `sbot`이 다음 날 하락장 1슬롯 모드로 전환.
- **`lina_bot/manual_watch_state.json`:** `코드@s` 키 → 리나 등록 스윙 종목. `sbot`이 발견 즉시 매수 제외 및 기존 장부 `'리나로 이관'` 후 손 뗌.
- **`token_{CANO2}.dat`:** 스윙 계좌 한투 OAuth 토큰 피클 캐시.

**`sbot_state.json` 내부 키 전체 목록:**
| 키 | 내용 | 쓰는 곳 → 읽는 곳 |
| :--- | :--- | :--- |
| `last_status` | `cash`, `psbl_cash`, `total_profit`, `positions`(개수), `score_enter`, `last_update`, `market_status`, `market_rate`, `daily_loss`, `code_name_map`, `new_codes`, `positions_detail` (`name, entry_price, current, rate, qty, buy_tag`) | `sbot._save_status` → `kiki`(`!s상태`, 10초 손익알림), `sbot_exit_watch`, `dashboard` |
| `peak_tracker` | 종목별 추적 상태 `{stage, stop_price, target1, target_next, atr_val, buy2_done, buy1_price, peak_rate, peak_price, buy_date, (hold, half_sold, remain_qty, last_entry)}` | `sbot` → `sbot`(재시작 복원), `kr_heatmap` |
| `hold_codes` | `!h` 홀드 설정된 종목 코드 리스트 (잔고 조회 실패에도 손절선 보호 유지용) | `sbot` (`!h` 명령 / `stage>=1` 자동해제) → `sbot` |
| `down_slot_codes` | 하락장/날씨방어 슬롯으로 매수해 보유 중인 종목 리스트 (`DOWN_SLOTS=1` 체크) | `sbot` → `sbot` |
| `sold_today` / `sold_today_date` | 당일 손실·본절 매도 또는 1차 미체결 취소 종목 `{code: 시각}` & 날짜 | `sbot` → `sbot` |
| `weather` | `{date, state, score, label, override, (override_at, orig_state)}` — ★12-15 `orig_state` = 해제 전 원래 태세 | `kiki`(`weather_control`) → `sbot`, `weather_view`, `kr_heatmap` |
| `pace_buys` | `{date, times:[HHMM…]}` | ★12-15 자동 신규 매수 시각 — 아침 방어·쉼을 대장이 해제한 날 **나눠 사기**(`weather_control.pace_check`: 매수 한 건 뒤 30분, 11:50 전엔 남은 슬롯 절반·최소 1) 판단용 |
| `paused` / `pause_reason` | 매수 정지 플래그 & 사유(`"weather_rest"` / `"manual"` / `""`) | `weather_control`·`kiki_cmd` → `sbot`, `kiki` |
| `daily_loss` / `loss_date` | 손절 카운터 (`!s시작` 재개 시 `kiki_cmd`가 `0`으로 리셋) | `sbot`, `kiki_cmd` → `sbot` |
| `seed_checked` / `seed_level` / `seed_total` | 오늘 점검일 / 그날 총액(12-25~ 계단 = 총액) / 마지막 계좌 총액 | `sbot`(`seed_ladder`) → `sbot`, `evening_report` |
| `watchlist` / `watchlist_expire` / `watchlist_source` / `hts_watchlist` / `hts_updated_at` | 키키가 `09:00/11:00/14:00` 및 명령으로 동기화해 두는 관심종목 목록 | `kiki` → `kiki_cmd` |
| `pending_cmd` / `cmd_result` | 키키 원격 명령(`sell` / `buy` / `hold`) ↔ `sbot` 처리 결과 | `kiki_cmd`·`sell_at_breakeven` ↔ `sbot` |
| `score_enter` | 기본 매수 진입 기준점(85) | `sbot` |

---

## 5. 외부 데이터 & 증권사 API 통신 목록

### ① 한국투자증권 OpenAPI (`KIS_*2` 2번 계좌, `core/kis_api.py` · `core/kis_websocket.py`)
- **REST 호출 TR:** `CTCA0903R`(휴장일), `TTTC8434R`(실잔고), `TTTC8908R`(주문가능현금), `FHKST01010100`(시세·시총·호가 통합 `"UN"`), `FHKST01010200`(호가잔량), `FHKST03010100`(일봉·ATR·S7 10일 고점), `FHKST01010900`(투자자 동향), `FHPUP03500100`(코스피·코스닥 지수), `HHKCM113004C7`/`C6`(`NEW`·`SUB` 관심그룹), `TTTC0012U`/`0802U`(매수), `TTTC0011U`/`0801U`(매도), `TTTC0013U`/`0803U`(취소), `TTTC8715R`(기간별 손익).
- **WebSocket:** `H0STCNI0` 실시간 체결통보로 `self._ws.cash`(예수금)·포지션 갱신 (`H0STCNT0` 시세 틱 구독은 사용하지 않음).

### ② 그 외 외부 사이트 · AI API
| 외부 출처 | 용도 | 누가 호출하나 |
| :--- | :--- | :--- |
| **Anthropic Claude API** | KIS `new·sub` 상위 10개 AI 점수 (`sbot_analyzer`), 유튜브 자막 종목·전문가 추출 (`youtube_stock_monitor`/`live`) | `sbot_analyzer` (`DEFAULT_MODEL`), `youtube_live_monitor` (`haiku-5-5`) |
| **유튜브 라이브** | MTN·매경 `/live` 오디오 스트림 실시간 캡처 (`yt-dlp`+`ffmpeg` → `Whisper`) | `youtube_live_monitor.py` |
| **키움 REST (`ka90001` 등)** | 실시간 상위 테마·종목 모멘텀 수집 (`sector_monitor.py`) + 키키 관심그룹 동기화 | `yeongam9-sector`, `kiki.py` |
| **네이버 뉴스 API** | `openapi.naver.com/v1/search/news.json` 최근 3일 상위 테마 뉴스 감성 수집 | `news_crawler.py` (`07:50` cron) |
| **한경 컨센서스 · MBN 뉴스** | 애널리스트 리포트 가점 (`consensus.hankyung.com`) · MBN 뉴스 종목 매칭 (`candidate_pool`) | `sbot_analyzer`, `candidate_pool` |
| **Healthchecks.io · 디스코드** | 5분 생존 신고(`heartbeat.sh`) · `[SBOT]` 알림 및 `!s` 명령(`notifier`, `kiki`) | `cron`, `sbot`, `kiki` |

---

## 6. `sbot` 내부 동작 해부 (스레드 · 시간표 · 흐름 · 안전장치 · 상수)

### ① 실행 구조
- **메인 루프 (`60초`):** `HB_FILE` 갱신 → 토큰 갱신 → `pending_cmd` 선처리(주말·야간 포함) → 주말·휴장·시드계단·장외(`20:00~08:00`) 체크 → 잔고 동기화 & `_pending_sells` 정산 & 수동매도/`@s` 이관/추가매수 반영 → 1루프 경과 미체결 매수 취소 → 통합 후보풀 수집·분석·매수 → 전 포지션 매도 체크 → 저녁 보충매수(`15:30~`) → 상태 저장.
- **웹소켓 스레드 (`_ws`):** 체결통보(`H0STCNI0`) 수신 전용 (장외·주말·휴장엔 정지).
- **병렬 조회 풀 (`ThreadPoolExecutor(2)`):** 종목 분석 시 시세와 호가를 동시에 조회할 때만 잠깐 사용.

### ② 하루 통합 시간표 (앞단·본체·뒷단 모두 포함)
| 시각 | 주체 | 동작 내용 |
| :--- | :--- | :--- |
| **07:00~20:00** | `youtube-live` | MTN·매경 라이브 1시간 청크 캡처·전사·추천 종목 추출(`youtube_picks.db`) |
| **07:10** | `키키` | 자금시장 날씨 1차 판정 → `sbot_state.json`에 `weather`·`paused` 기록 |
| **07:50** | `cron` | `news_crawler.py` 네이버 뉴스 감성 수집(`news_sentiment.db`) *(월요일은 `update_stock_master.py`)* |
| **08:00** | `sbot` · `리나` | `sbot` **일일 초기화** · 웹소켓 재개 · 프리장 매도 감시(`08:00~08:50` NXT `-2호가`) · 리나 `@s` 익절·자동해제 감시 시작 |
| **08:30** | `sbot` | 시드 계단 일 1회 점검 (`600만~1,200만`, 100만 터치마다 종목당 +5만, 1,200만 초과 시 출금 알림) |
| **08:50~09:00** | `sbot` | 장개시 동시호가 매도 차단 |
| **08:55** | `리나` · `키키` | 리나 AI 모멘텀 AM 픽 저장(`ai_momentum_picks.db`) · 키키 최종 날씨 판정 기록 |
| **09:00~15:30** | `sector` · `키키` | `yeongam9-sector` 상시 수집 · 키키 `09:00/11:00/14:00` HTS 관심그룹 동기화 · AI DB 캐시 창(`09:00~15:30`) |
| **09:03~15:18** | `cron` (3분) | `sbot_exit_watch.py` 예전 보유 종목 반등/꺾임 알림 |
| **09:20~20:00** | `sbot` | **신규 매수 창 오픈** (슬롯/현금 부족 시 `15:00` 전까지 30분마다 `observe` 후보 기록) |
| **10:00~14:30** | `sbot` | `intraday_guard` 장중 `-1.5%↓` 하락 확대 감시 |
| **14:35** | `리나` | AI 모멘텀 PM 픽 저장 |
| **15:20~15:30** | `sbot` | 장종료 동시호가 매도 차단 |
| **15:30~20:00** | `sbot` · `리나` · `키키` | `15:30~` 애프터장 매도(NXT `-2호가` / `16:00~` 비NXT KRX `41` `-3호가`) + **저녁 보충매수** · `15:35` 키키 리뷰 · `15:40` 리나 투매 판단(`cap_alert`) · `16:00` 성적표(`evening_report`) · `18:00~20:00` AI 저녁 캐시 |
| **20:00~08:00** | `sbot` | 장외 대기 (웹소켓 정지, 60초 sleep) · `20:10` 일봉 수집(`collect_daily_data`) |

### ③ 매수 · 매도 흐름도 (Mermaid)

```mermaid
flowchart TD
    S["매수 점검(60초)"] --> G1{"정지·날씨 쉼·합산 손실 중단?"}
    G1 -->|"예"| X1["신규 매수 안 함"]
    G1 -->|"아니오"| G2{"일 손실 -50만?"}
    G2 -->|"예"| X2["오늘 신규 매수 끝"]
    G2 -->|"아니오"| G3{"장중 하락 감지(10:00~14:30 -1.5%)?"}
    G3 -->|"예"| X3["오늘 남은 시간 쉼"]
    G3 -->|"아니오"| R{"하락장(국면 35%↓)·전날 투매·날씨 방어?"}
    R -->|"예"| R1["1슬롯만"]
    R -->|"아니오"| R2["6슬롯(+익절 중 보너스)"]
    R1 --> C["후보: 관심그룹·모멘텀·완화·유튜브·S7"]
    R2 --> C
    C --> F["거르기: 보유·오늘 손실로 판 종목·리나 @s·시총3000억/거래30억·60일 변동폭 3%↓(하락장·S7 예외)"]
    F --> A["KIS new·sub 상위10 AI 점수 + 가산점 → 85점↑"]
    A --> RK["한 줄 순위(바닥110, 동점: 모멘텀>S7>완화>관심그룹>유튜브)"]
    RK --> AM["금액: 종목당 120만(계단) · 약한 장(국면 50%↓) 절반 · 마지막 슬롯 20만~최대"]
    AM --> O["지정가 +1호가 주문 · 수량 반올림(목표 +30%까지)"]
    O --> V["1루프(60초) 뒤 미체결 취소 → 실잔고 보정(0주면 DB 삭제)"]
```

```mermaid
flowchart TD
    P["보유 종목 현재가"] --> LINA{"리나 @s 등록?"}
    LINA -->|"예"| TRF["장부 '리나로 이관' 후 제외"]
    LINA -->|"아니오"| H{"!h 홀드?"}
    H -->|"예(stage 0)"| HOLD["손절 제외 (익절 감시는 계속)"]
    H -->|"아니오"| S0{"단계 0: -10% 고정 손절선?"}
    S0 -->|"닿음"| ALL["전량 매도"]
    S0 -->|"아니오"| T1{"+5% 도달?"}
    HOLD --> T1
    T1 -->|"예"| P30["30% 익절 → 손절선 올림 → 단계 1(홀드 해제)"]
    P30 --> S1{"단계 1: 고점 -3%?"}
    S1 -->|"예"| ALL
    ALL --> TM{"매도 가능 시간?"}
    P30 --> TM
    TM -->|"08:50~09:00 · 15:20~15:30 · 20:00~08:00"| W["보류"]
    TM -->|"가능"| EX["정규장 시장가 / 프리·애프터 NXT 지정가(비NXT 16시~ KRX 41)"]
    EX --> PD["체결 대기(_pending_sells: 정규장 5분·장외 2분) → 실잔고로 확인 뒤 기록"]
    PD -->|"안 팔림"| RB["남은 주문 취소 · 미체결 시 단계 0 복원 · 다음 루프에 다시"]
```

### ④ 안전장치 12종 & 숫자 설정값 표
- **안전장치:** ① 주말·휴장·장외(`20:00~08:00`) 차단 ② 동시호가(`08:50~09:00`, `15:20~15:30`)·`09:20` 전 매수 차단 ③ `paused` & `master_db.is_paused_all()` ④ 자체 일손실 한도(`-50만 원`) ⑤ 국면`<35%`·투매·날씨 `방어` 시 하락장 `1슬롯`, `<50%` 시 금액 절반 ⑥ `intraday_guard`(`10:00~14:30` `-1.5%↓`) ⑦ 자투리/현금 하한(분석 `20만`, 일반 `50%` 미만·마지막 `20만` 미만 제외) ⑧ 당일 손실·본절·미체결 취소 재매수 금지(`sold_today`) ⑨ 보유중·리나 `@s`·`sbo2` 제외 ⑩ 60일 변동성 `<3%` 제외(하락장·`S7` 예외) + 4소스 시총 `3,000억`/거래 `30억` ⑪ 빈 잔고 `{}` 거부·3회 실패 재시작·정산지연 가드(`90초`/`300초`) ⑫ 전 시간대 `_pending_sells` 체결 확인 뒤 장부 기록(미체결 시 주문 취소 & 단계 복원).

| 분류 | 상수 / 항목 | 값 | 위치 |
| :--- | :--- | :--- | :--- |
| **슬롯** | `MAX_POSITIONS` / `BONUS_SLOT_MIN_CASH` / `DOWN_SLOTS` | `6`(+익절중 보너스) / `50만` / 하락장 `1` | `bots/sbot.py` |
| **시드·금액** | `seed_ladder` (`sbot`) / `BUY_1ST_AMT_BASE` | `600~1,200만` (`120~200만`, 100만당 +5만) | `seed_ladder.py`, `sbot.py` |
| **금액 하한** | `FLAT_BUY_MIN_RATIO` / `SBOT_MIN_BUY_CASH` / `BUY_ROUND_OVER` | `0.5`(50%) / `20만` / `+30%` 반올림 | `bots/sbot.py` |
| **보충매수** | `EVENING_TOPUP_START` / `MIN_FILL_RATIO` | `1530` 이후 / `70%` 미만(매수가 이하) | `bots/sbot.py` |
| **매도 규칙** | `STOP_CAP_RATE` / `STAGE1` / `FIRST_TP_RATIO` / `TRAIL_PCT` | `-10%` 고정 / `+5%` / `30%` / 고점 `-3%` | `core/sbot_strategy.py` |
| **국면·한도** | `PAUSE_BELOW_PCT` / `WEAK_MARKET_RATIO` / `DAILY_LOSS` / 통합 | `35%` / `0.5` / `-50만` / `70만 원` | `sbot.py`, `unified_risk.py` |
| **후보·유동** | `LOW_VOL_PCT` / `POOL_CAP_MIN_EOK` / `VALUE_MIN` / `S7` | `3.0%` / `3,000억` / `30억` / `-10%`(10일) | `bots/sbot.py` |
| **AI 점수** | `BUY_SCORE_MIN` / `BUY_SCORE_ENTER` / `RANK_SCORE_FLOOR` | `45` / `85`(동적 ±) / `110` | `bots/sbot.py` |
| **시간·대기** | `SELL_CHECK` / `BUY_TIME` / `LOOP` / `PENDING_SELL` / `GUARD` | `0800~2000` / `0920~2000` / `60초` / `300·120초` / `90·300초` | `bots/sbot.py` |

---

## 7. 아라가 전수 조사 중 발견한 연결점 메모 (12-08 최신 반영 포함)

1. **오늘(12-08) 이미 반영 완료된 7건 확인:**
   - `_pending_sells` 체결 대기 중 수동 일부매도 이중 기록 방지(`sbot.py:2418`), 30% 1차 익절 미체결 취소 시 `stage=0` 복원(`sbot.py:904`), 저녁 보충매수 일손실·정지·미체결 체크 및 실현금 재조회(`sbot.py:1828-1873`), `SECTOR_MONITOR_DB` 경로 통일(`sbot.py:100`), 반올림 초과분 현금 차감(`sbot.py:1788`), `_save_status` `buy_tag` 채움(`sbot.py:2781-2809`) 모두 반영 확인됐어요.
2. **12-19 소스 평가 때 함께 다룰 보류/잔여 항목:**
   - `core/sbot_analyzer.py`: 기본 모델(`haiku-4-5` 및 공용 `ANTHROPIC_MODEL` 공유), `15:30~18:00` DB 캐시 공백, `volume_ratio` 미전달(항상 `0.0%`), `new` +7점 프롬프트·코드 이중 가산.
   - `bots/sbot.py`: 하락장 1슬롯(`DOWN_SLOTS=1`) 날 `is_last_slot=True`로 최소 현금 20만 완화(`1707-1713행`), 2차/보충매수 취소 시 실잔고 재확인 미수행(`2600-2606행`), `candidate_pool` 빈 풀 연쇄 스킵(`candidate_pool.py:540, 589`).
3. **키키·문서 연결 작은 어긋남:**
   - ℹ️ **(12-12 의도적으로 둠 — 3호 봇 때 재사용 검토, `docs/RETIRED.md` 3번)** `kiki.py`에는 `!매수`/`!s매수` 라우터가 없지만 `sbot.py:1148`엔 `pending_cmd` `"buy"` 처리가 남아 있어요.
   - `intraday_guard.py` 실제 파일 경로는 루트 `intraday_guard.json`인데 `bot_maps.py:316`에는 `core/intraday_guard.json`으로 표기돼 있어요.

- ✅ 12-16 **매수 금지 종목** `core/never_buy.py`(유한양행 — 대장 "아무리 좋아도 사지 말자"): `_get_unified_candidates`에서 빼고 `_do_buy` 직전에도 막음. 같은 날 유한양행 -8.44% 손절은 12-05 고정 -10% 전(11-30) ATR 손절선 74,484가 남아 있던 것 — 남은 보유 5종목은 전부 -10% 확인.
- ✅ 12-19 안건 2(아라 a77ff24): `youtube` 소스 = 화면 카드(`mk_cards.db` kind=추천, 최근 10방송일 3회↑ 또는 두 방송 교차, 상장 마스터 필터, +15%↑ 오른 건 제외) · DB 없거나 비면 받아쓰기(`youtube_picks.db`) 폴백 · 후보 테마 `유튜브카드:`로 표시(1~2주 따로 성적) · 첫 실측 33종목.
- ✅ 12-19 안건 1 `candidate_pool.ENABLE_TREND=False` 영구 제외 확정.
- ✅ 12-21 안건 7·12: `sbot_analyzer` 하이쿠 5.5(`SBOT_SCORE_MODEL` 기본 claude-haiku-5-5)·`MAX_TOKENS=2000`·`SCORE_SHIFT=12`(받은 점수 −12) · 컨센서스 가점 제거 · 캐시 09:00~20:00 · new +7은 `apply_new_bonus`만 · `data["volume_ratio"]=_get_vol_ratio()`.
