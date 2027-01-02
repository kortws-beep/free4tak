# 영암9 봇 마스터 지도 #3: 키키 (`kiki`) 완전 해부

> **기준일:** 2026-12-09 (12-12 뉴스 장부 반영 · 코드·DB·인프라 전수 확인 기준)  
> **작성:** 아라 (읽기 전용 분석가) · **검수:** 누리 12-09 (코드 대조 — 큰 틀린 곳 없음, 손님 화면 접속 방식·heartbeat 크론 보충)  
> **대상 서비스:** `yeongam9-kiki.service` (`interface/kiki.py` + `interface/kiki_system.py` 외 직속 모듈 5종)  
> **한 줄 비유:** 키키는 매매 봇들(`sbot`, `daybot`)의 **사령관 겸 관제탑**이에요. 아침엔 자금시장 날씨를 3층으로 재서 봇들이 오늘 우산을 쓸지 말지 정해 주고, 낮엔 1분마다 한투 서버·미국 장·다른 봇 로그·합산 손실 한도를 감시하며, 대장이 디스코드에 건네는 `!명령어`와 자연어 지시를 직접 실행하거나 각 봇에 전달해요.

---

## 1. 한눈에 보는 키키와 하루 이야기

과거에는 키키가 디스코드 비서·브리핑 역할만 하고, 봇 감시나 장마감 성적표는 리나(`lina_bot`)가 맡았어요. 하지만 **2026-12-06 대장 역할 재편**으로 리나에 있던 **시스템 관제 4종(로그 감시·재시작, 합산 손실 한도, 한투 연결 감시, 16:00 봇 성적표)**이 모두 키키(`interface/kiki_system.py`)로 옮겨왔어요. 동시에 `cbot`(코인봇)이 접히면서 날씨판 메시지와 AI 판단에서도 코인 문구가 걷히고 **주식 중심 관제탑**으로 정리됐어요(2026-12-09 반영).

### 키키의 평일 하루 (시간순 이야기)
1. **07:10 (아침 1차 날씨판 & 분야 날씨):** 미국 장이 마감한 직후, `money_weather.py`가 야후 파이낸스에서 미국 지수·금리·VIX·달러·원자재·ETF 33종을 긁어오고, `news_weather.py`가 밤사이 뉴스·특징주·MTN 아침 요약·세이브티커 다운로드 파일을 모아 Haiku AI로 점수를 매겨요. 이어서 `weather_board.py`(1·2층 규칙)와 `weather_ai.py`(Sonnet AI 검토, "더 조심"만 허용)가 최종 태세(`🟢 공격 / 🟡 보통 / 🟠 방어 / 🔴 쉼`)를 확정해 `sbot_state.json`·`daybot_state.json`에 써 넣고 디스코드에 보고해요. 직후 `sector_weather.py`로 관심그룹별 분야 날씨도 기록·공유해요(관찰용).
2. **07:30 (모닝 브리핑):** `kiki_briefing.py`가 국내 지수(네이버), 미 지수(한투), Finnhub 실적·경제 일정, 어젯밤 이슈 웹검색, 환율, 영암 도포면 날씨, `news_sentiment.db` 감성을 묶어 아침 브리핑을 올려요.
3. **07:50 ~ 20:10 (한투 API 대문 감시):** 1분마다 `kis_health.py`가 한투 서버(`openapi.koreainvestment.com:9443`)와 대조군(`1.1.1.1:443`)에 소켓을 두드려 5분 이상 끊기면 DM 알림을 보내요.
4. **08:55 (장 시작 직전 최종 날씨 재판정):** 07:10 이후 늦게 들어온 세이브티커 마감 리포트와 07:00~08:55 사이 뉴스까지 반영해 날씨판을 한 번 더 돌려요. 바뀌었으면 새 태세를 봇 상태에 덮어쓰고(단, 대장이 `!날씨해제`를 눌렀다면 그날은 보호!) 채널에 알려요.
   - ★ 2027-01-02 **휴일 저녁 20:00(3차, 기록·표시만)**: 우리 장 쉬는 날(주말·`event_hub.KR_CLOSED`) 그날 07:00~20:00 뉴스(네이버 + **세이브 속보** + 특징주)로 판정 → `news_board` phase 3 · 키키 채널 🌙 · 봇 태세 안 바꿈 · 개장일 1차가 휴일 판정들을 **'휴일 동안 날씨 흐름'**으로 이어 읽음(`news_weather.holiday_flow`) · 1·2·3차 모두 세이브 속보 제목도 재료(`save_news`, 카더라는 낮게)
5. **09:00 / 11:00 / 14:00 (키움 HTS 관심종목 동기화):** `hts_sync_task`가 키움 WebSocket(`업종`/`테마`/`new` 그룹)에서 관심종목을 가져와 `sbot_state.json`(과 레거시 `sbo2_state.json`)에 30일 기한으로 넣어줘요.
6. **09:00 ~ 15:20 (장중 미국·아시아 실시간 감시):** 1분마다 `us_intraday_watch.py`가 `QQQ`, `SMH`, `NQ=F`, 닛케이, 대만 가권, 코스피200, 코스닥150을 수집해 `us_intraday.db`에 쌓고, ★12-15부터 **장중 날씨 판정(관찰)**: 09:15~15:10에 A 국내 지수(코스피200·코스닥150) 장중 고점 대비 -1.2%(방어)/-2.0%(쉼) 3분 연속 · B `QQQ`(시작·고점 대비 중 나쁜 쪽) -0.8%/-1.5%(선물 -0.4%/-0.8% 확인, `QQQ` 없으면 선물) · C 국내 -1.0%/-1.6% + 미국 -0.4%/-0.8% 2분 연속이면 "지금이면 방어/쉼이었을 것" DM + `money_weather.db:intraday_weather` 기록(봇 태세는 안 건드림 → 12-19·20 평가에서 실전 결정). 09:00 첫 기록은 개장 전 값이라 기준·고점에서 빼고, 한투 BAQ는 10:05 뒤에만 대신 씀.
7. **장중 상시 감시 (1분·10초·5분·30분·1시간):**
   - `kiki_system` 1분 루프: `sbot`·`daybot`·`sector` 로그에서 토큰/호출한도 오류 2분 연속 포착 시 한투 서버 생존을 먼저 확인한 뒤 `sudo systemctl restart`로 자동 복구, `unified_risk.py`로 당일 합산 손실 70만 원 한도 감시.
   - `status_listener`(10초): `sbot` 손익 1만 원 이상 변동 시 즉시 알림.
   - `kiki_monitor`(5분·30분·1시간): 연패·큰 손실·승률 35% 미만·시장 국면 변화 시 Haiku AI로 맥락을 붙여 능동 알림(23:00~07:00 조용시간엔 위험 알림만).
8. **11:50 (점심 2차 점검):** `midday_check`가 나스닥·S&P 선물과 코스피/코스닥 저점 반등폭, 오전 뉴스(07:00~11:30)를 묶어 AI 리뷰를 올려요(기록·표시 전용).
9. **15:35 & 16:00 (장마감 성적표 2연타):** 15:35 `kiki_monitor`가 `sbot`·`daybot` 미실현 보유종목과 당일 손익을 요약하고, 16:00엔 `kiki_system`이 `evening_report.py`를 호출해 당일·월간 실현손익, 계좌 원장(`account_ledger.db`) 실체결 손익, 시장 국면, 시드 계단까지 정식 장마감 성적표를 발송해요.
10. **20:00 (저녁 브리핑) & 수시 명령 대응:** 저녁 브리핑으로 하루 시황과 실현손익을 정리하고, 밤낮없이 대장의 `!명령어` 또는 자연어 질문(`AIAssistant`)을 처리해요.

---

## 2. 전체 데이터 흐름 지도 (End-to-End Map)

```mermaid
flowchart TB
    %% 외부 입력
    subgraph EXT["🌐 외부 데이터 & 입력"]
        YF["Yahoo Finance<br/>글로벌 33종 · 장중 QQQ/NQ=F"]
        KIS_API["한투 KIS REST/시세<br/>지수·주간BAQ·국내ETF·계좌"]
        KIS_TCP["한투 TCP :9443<br/>+ 1.1.1.1:443 대조군"]
        KW_WS["키움 REST + WS<br/>HTS 관심그룹 동기화"]
        NEWS_EXT["Naver 뉴스/증시/로컬<br/>Tavily · Finnhub · 기상청"]
        SAVE["~/다운로드 세이브티커<br/>장전 PDF · 마감 ODT/PDF"]
        USER["대장 (Discord)<br/>!명령어 · 자연어 질문"]
    end

    %% 앞단 DB 공급
    subgraph UP["📥 앞단 공급 DB (리나 / 크롤러)"]
        LEADER_DB[("lina_bot/three_month_leader_log.db<br/>국면·외인수급·sector_obs")]
        FIN_DB[("lina_bot/kr_theme_finance.db<br/>일봉·종목마스터")]
        MTN_DB[("intelligence/mtn_morning.db<br/>MTN 아침 요약")]
        FEAT_DB[("intelligence/feature_news.db<br/>특징주 뉴스")]
        SENT_DB[("intelligence/news_sentiment.db<br/>뉴스 감성")]
        MACRO_DB[("intelligence/macro_calendar.db<br/>거시 일정")]
    end

    %% 키키 본체 & 부품
    subgraph KIKI["🦊 키키 본체 (yeongam9-kiki.service)"]
        CORE["kiki.py (디스코드 봇)<br/>명령 라우터 · AIAssistant · 스케줄러"]
        CMD["kiki_cmd.py<br/>제어·조회·HTS동기화·성과"]
        BRIEF["kiki_briefing.py<br/>07:30 모닝 · 20:00 저녁"]
        MON["kiki_monitor.py<br/>위험·관찰·인사이트·15:35 리뷰"]
        SYS["kiki_system.py (1분 관제)<br/>LogWatch · Risk · KIS · 16:00성적표 · 미장"]
        DATA["kiki_data.py<br/>읽기전용 DB/상태 집계"]
    end

    %% 지능 & 감시 엔진
    subgraph INTEL["🌦️ 날씨판 · 장중감시 · 한투감시"]
        MW["money_weather.py<br/>1층 수집 · 11:50 점검"]
        NW["news_weather.py + saveticker_files<br/>3층 뉴스판 (Haiku 5.5)"]
        WB["weather_board.py + weather_ai.py<br/>1·2·3층 + Sonnet 5 검토"]
        SW["sector_weather.py<br/>분야별 날씨"]
        WC["weather_control.py<br/>봇 태세/정지 반영"]
        USW["us_intraday_watch.py<br/>09:00~15:20 나스닥 감시"]
        KISH["kis_health.py<br/>07:50~20:10 연결 감시"]
        RISK["unified_risk.py<br/>일일 -70만 한도 차단"]
        EVR["evening_report.py<br/>16:00 장마감 성적표"]
    end

    %% 키키가 쓰는 DB & 파일
    subgraph STORAGE["💾 키키 저장소 (DB · 상태 · 설정)"]
        MW_DB[("intelligence/money_weather.db<br/>6개 테이블")]
        US_DB[("intelligence/us_intraday.db<br/>ticks · alerts")]
        MASTER_DB[("master_trades.db<br/>trades · positions · risk")]
        BOT_STATE["sbot_state.json / daybot_state.json<br/>pending_cmd · weather · paused · watchlist"]
        GUEST_TXT["guest_ips.txt<br/>손님 허용 IP 목록"]
        AI_DB[("intelligence/ai_usage.db<br/>LLM 토큰 사용량")]
    end

    %% 뒷단 소비자
    subgraph DOWN["📤 뒷단 소비자 & 실행 대상"]
        BOTS["bots/sbot.py · bots/daybot.py<br/>매수 제어·매도/홀드 명령 소비"]
        SYSTEMD["systemd 서비스 제어<br/>sudo systemctl restart"]
        DASH["dashboard.py (:5000)<br/>날씨·리스크·달력·피드"]
        GUEST["guest_dashboard.py (:5100)<br/>손님용 오늘의 후보 (hold 제외)"]
        DISCORD["디스코드 채널 & DM<br/>알림 · 브리핑 · 명령 응답"]
    end

    YF --> MW & USW
    KIS_API --> BRIEF & USW & CMD
    KIS_TCP --> KISH
    KW_WS --> CMD
    NEWS_EXT --> CORE & BRIEF & NW
    SAVE --> NW
    USER <--> CORE

    LEADER_DB --> WB & SW & EVR
    FIN_DB --> WB & CORE
    MTN_DB & FEAT_DB --> NW
    SENT_DB --> BRIEF & CMD
    MACRO_DB --> MW

    CORE <--> CMD & BRIEF & MON & DATA
    CORE --> MW & NW & WB & SW & WC
    CORE --> SYS
    SYS --> RISK & KISH & EVR & USW

    MW & NW & WB & SW --> MW_DB
    USW --> US_DB
    RISK --> MASTER_DB
    WC & CMD --> BOT_STATE
    CORE --> GUEST_TXT
    NW & WB & MON & BRIEF & CMD --> AI_DB

    BOT_STATE --> BOTS
    MASTER_DB --> BOTS & EVR & MON & DASH
    SYS --> SYSTEMD
    CMD --> SYSTEMD
    MW_DB --> DASH
    GUEST_TXT --> GUEST
    CORE & MON & SYS & RISK --> DISCORD
```

---

## 3. 키키에 연결된 모든 프로그램 목록 & 간단 설명

### 3.1 키키 본체와 직속 부품 (`interface/`)
| 파일명 | 역할 | 핵심 설명 |
|---|---|---|
| [kiki.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki.py) | **키키 본체 · 지휘실** | 디스코드 봇(`!`) 기동, `on_ready`로 11개 비동기 루프 실행, `!명령어` 라우팅(`execute_command`), `AIAssistant`(Claude + Tavily/네이버 웹검색 + 기상청 날씨)로 자연어 응대, 위험 명령 30초 재확인(`_pending_confirm`). |
| [kiki_cmd.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki_cmd.py) | **명령 실행기** | 봇 상태 조회, 강제 매도(`pending_cmd`), 홀드(`!h`/`!r`), 정지/재개, `sudo systemctl restart`, 관심종목 관리, 키움 WS HTS 동기화, AI 거래 평가(`Claude`), `!리스크`, `!뉴스`, `!테마`, `!전체성과` 실행. |
| [kiki_data.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki_data.py) | **읽기 전용 데이터 창구** | `sbot`, `daybot`, `sbo2`, `cbot` 상태 JSON과 거래 DB(`PRAGMA query_only = ON`)를 안전하게 읽어 당일 실현손익 합산, 미청산 포지션, 최근 매매 성적을 반환. |
| [kiki_monitor.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki_monitor.py) | **능동 알리미 (Lv1)** | 대장이 묻지 않아도 5분(위험)/30분(관찰)/1시간(인사이트) 주기로 봇 상태를 훑고, 임계치 초과 시 `claude-haiku-5-5`로 맥락을 붙여 알림(`OK`면 침묵). 매일 15:35 보유종목·손익 리뷰 발송(AI 미호출). |
| [kiki_briefing.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki_briefing.py) | **아침·저녁 브리핑** | 평일 07:30 모닝 브리핑(미 지수·국장·Finnhub 실적/경제·웹검색·환율·도포면 날씨·감성·봇 현황)과 20:00 저녁 브리핑(국장·테마·환율·당일 실현손익)을 생성·발송. |
| [kiki_system.py](file:///home/free4tak/k-bot/stock_bot/interface/kiki_system.py) | **1분 시스템 관제탑** | 12-06 리나에서 이관된 5대 관제(로그 오류 감시·자동 재시작, 통합 손실 리스크, 한투 9443 연결 감시, 16:00 성적표, 09:00~15:20 미국 장중 감시)를 매분 1초 실행. |

### 3.2 키키가 직접 돌리는 지능 · 감시 부품 (`intelligence/`, `core/`)
| 파일명 | 역할 | 핵심 설명 |
|---|---|---|
| [money_weather.py](file:///home/free4tak/k-bot/stock_bot/intelligence/money_weather.py) | **글로벌 1층 지표 & 점심 점검** | 야후 파이낸스에서 해외 지수·금리·VIX·원자재·미국 섹터 ETF 33종을 수집해 `money_weather.db`에 저장. `macro_calendar.db` 일정을 `events`로 복사하고, 평일 11:50에 선물·국장 저점 반등(`midday_check`)을 기록. |
| [weather_board.py](file:///home/free4tak/k-bot/stock_bot/intelligence/weather_board.py) | **날씨판 1·2층 규칙 판정기** | 1층 글로벌 7개 지표(6종목) + 2층 한국(국면·외인현물·외인선물·코스피 20일 고점) + 3층 뉴스 점수를 합쳐 태세(`공격/보통/방어/쉼`) 결정. 2층이나 뉴스가 `-2` 이하면 1층 기준에서 1칸씩 **하향만** 허용(상향 불가). ★12-27 **100점제(기록·표시만)**: 항목마다 0~100점(예전 경계 = 25·75점) → 글로벌·한국·전체 점수를 메시지에 한 줄 + `money_weather.db:board_score100` — 태세 판단은 옛 투표 그대로, 구역은 2차 보정 때. |
| [news_weather.py](file:///home/free4tak/k-bot/stock_bot/intelligence/news_weather.py) | **날씨판 3층 뉴스판** | 네이버 뉴스 20개 키워드 + `feature_news.db` + (`phase=1` 한정) `mtn_morning.db`·세이브티커 파일을 수집해 `claude-haiku-5-5`로 `-2 ~ +2` 점수와 호재/악재 요약 생성. ★12-12: 시각순 정렬·**900건까지**(예전 앞 220건만 → 뒤 키워드·특징주 잘림, 아라 발견) · 1차 창 시작 = **직전 평일 12:00**(월요일=금요일) · 읽은 기사 전부 `news_ledger.db:weather_news` · 장전 PDF 글자 `logs/saveticker_preopen/` 보관. 키키 `_weather_pipeline`이 `money_weather.morning_snapshot`(07:10·08:55 선물·원달러 → `morning_snap`, 기록만)도 부름.  ★ 12-31 1차 기간·세이브 리포트 = **직전 우리 장 날**(`saveticker_files.last_kr_day` — 날씨판 DB ^KS11) 기준: 연휴 뒤엔 쉰 사이 미국 장마다 장전·마감을 오래된 순으로(1-4 = 12-30·12-31) |
| [saveticker_files.py](file:///home/free4tak/k-bot/stock_bot/intelligence/saveticker_files.py) | **세이브티커 파일 판독기** | `~/다운로드` 폴더에서 어젯밤 발행 장전 `.pdf`(전 거래일 날짜, 12-10 고침 — 전엔 오늘 날짜를 찾아 늘 빠짐)와 직전 미 거래일 마감 `.odt/.odf/.txt/.pdf`를 읽어 텍스트(각 3,500자)를 뽑고, 마감 파일은 `logs/saveticker_close/YYYY-MM-DD.txt`에 보관. |
| [weather_ai.py](file:///home/free4tak/k-bot/stock_bot/intelligence/weather_ai.py) | **날씨판 AI 최종 검토자** | `claude-sonnet-5`가 1·2·3층 점수, 향후 7일 일정, 현재 봇 보유종목을 보고 규칙 판정을 검토. **"동의"** 또는 **"한 칸 더 조심"**만 가능하며 절대 풀어줄 수 없음(1차만 적용, 2차는 의견만). |
| [sector_weather.py](file:///home/free4tak/k-bot/stock_bot/intelligence/sector_weather.py) | **3단계 분야별 날씨** | 리나가 쌓은 `three_month_leader_log.db:sector_obs`를 어제까지 기준으로 읽어 관심그룹별 5개 항목을 채점하고 `money_weather.db:sector_board`에 저장. 현재는 **관찰·보고 전용**(봇 미연동). |
| [weather_control.py](file:///home/free4tak/k-bot/stock_bot/core/weather_control.py) | **봇 태세 실제 적용기** | 확정된 주식 태세를 `sbot_state.json`, `daybot_state.json`의 `weather` 키에 기록. `쉼`이면 `paused=True, pause_reason="weather_rest"`, 그 외면 날씨 정지만 자동 해제. 당일 `!날씨해제` 시 `override=True`로 재계산 덮어쓰기 방지. ★12-12 해제하면 `money_weather.db board_daily`에 `layer=override`(시각·대상 봇·원래 태세) 기록. |
| [us_intraday_watch.py](file:///home/free4tak/k-bot/stock_bot/intelligence/us_intraday_watch.py) | **장중 미·아시아 감시기** | 개장일 09:00~15:20 매 1분 `QQQ`, `SMH`, `NQ=F`, 닛케이, 대만, 코스피200, 코스닥150을 `us_intraday.db`에 적재. ★12-15 09:01 대비·장중 고점 대비로 A 국내·B 미국·C 동조 판정 → "걸렸을 것" DM + `money_weather.db:intraday_weather`(관찰, 봇 제어 안 함). |
| [kis_health.py](file:///home/free4tak/k-bot/stock_bot/core/kis_health.py) | **한투 API 서버 생존 감시기** | 평일 07:50~20:10 TCP 9443 포트 접속을 점검해 5분 연속 불통 시 DM 알림, 복구 시 복구 알림. `kiki_system.LogWatch`가 봇 재시작 전 한투 서버 장애 여부를 판별하는 데도 사용. |

### 3.3 앞단 · 데이터 공급 프로그램 (키키에게 재료를 넣어 주는 봇/모듈)
| 파일명 | 공급하는 데이터 | 연결 방식 |
|---|---|---|
| [lina_bot.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/lina_bot.py) | 거시/세이브티커 이벤트, 시장 국면, 외인 수급, 분야별 3분 관측 | `event_hub_loop`로 `money_weather.db:events`를 채우고, `three_month_leader_log.db`를 쌓아 키키 날씨판·분야날씨에 공급. |
| [event_hub.py](file:///home/free4tak/k-bot/stock_bot/intelligence/event_hub.py) | `events` 스키마 확장 및 세이브티커/MTN/반복일정 파싱 | `lina_bot`이 주기적으로 호출해 `money_weather.db:events`에 적재 → 키키 `weather_ai`와 대시보드 달력이 읽음. |
| [market_regime.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/market_regime.py) | 코스피/코스닥 20일선 상회 비율(`breadth`) | `weather_board.layer_kr`와 `evening_report`가 호출해 당일 국면을 산출하고 `three_month_leader_log.db`에 캐시. |
| [mtn_morning_brief.py](file:///home/free4tak/k-bot/stock_bot/intelligence/mtn_morning_brief.py) | MTN 장전 아침 방송 요약 | `mtn_morning.db`에 적재 → 키키 `news_weather(phase=1)`가 읽음. |
| [feature_news.py](file:///home/free4tak/k-bot/stock_bot/intelligence/feature_news.py) | 네이버 특징주 뉴스 | `feature_news.db`에 적재 → 키키 `news_weather`가 읽음. |
| [news_crawler.py](file:///home/free4tak/k-bot/stock_bot/intelligence/news_crawler.py) | 키워드별 뉴스 감성 점수 | `news_sentiment.db`에 적재 → 키키 `kiki_briefing` 및 `!뉴스` 명령이 읽음. |
| [dip_leader.py](file:///home/free4tak/k-bot/stock_bot/intelligence/dip_leader.py) *(추정 경로: `intelligence/` 또는 루트)* | 11:50 점심 코스피/코스닥 지수·반등폭 | `money_weather.midday_check()`가 `dip_leader.index_status()`를 호출해 국내 지수 및 저가 대비 반등률 산출. |

### 3.4 뒷단 · 키키의 명령/상태를 받아 가는 소비자
| 파일명 | 소비하는 데이터 / 제어 | 연결 방식 |
|---|---|---|
| [sbot.py](file:///home/free4tak/k-bot/stock_bot/bots/sbot.py) | `pending_cmd`, `paused`, `weather`, `score_enter`, `watchlist`, `paused_all` | 키키가 `sbot_state.json`과 `master_risk`에 쓴 제어 값을 매 루프 읽어 매수 중단/축소(`방어` 시 1슬롯) 및 강제매도·홀드 실행. |
| [daybot.py](file:///home/free4tak/k-bot/stock_bot/bots/daybot.py) | `pending_cmd`, `paused`, `weather`, `paused_all` | 키키가 `daybot_state.json`과 `master_risk`에 쓴 값을 읽어 매수 정지, `방어` 시 금액 절반/반작용 슬롯 제한, `!날씨해제` 시 `_release_window` 적용, 강제매도 실행. |
| [unified_risk.py](file:///home/free4tak/k-bot/stock_bot/core/unified_risk.py) | 당일 합산 실현손익 감시 & 전체 비상정지 | `kiki_system.risk_once()`가 매 1분 호출. `-700,000원` 도달 시 `master_risk.paused_all = 1` 설정 후 `Notifier(route="kiki")`로 긴급 경보 발송. |
| [evening_report.py](file:///home/free4tak/k-bot/stock_bot/intelligence/evening_report.py) | 16:00 장마감 종합 성적표 | `kiki_system.evening_once()`가 거래일 16:00에 호출. `master_trades.db`, `account_ledger.db`, `market_regime`, `seed_ladder`를 모아 디스코드 전송. |
| [master_db.py](file:///home/free4tak/k-bot/stock_bot/core/master_db.py) | 통합 매매·보유·리스크 DB 창구 | 키키 `kiki_cmd`, `kiki_monitor`, `weather_ai`, `unified_risk`, `evening_report`가 공통으로 R/W. |
| [dashboard.py](file:///home/free4tak/k-bot/stock_bot/interface/dashboard.py) & [weather_view.py](file:///home/free4tak/k-bot/stock_bot/interface/weather_view.py) | 날씨 탭(`:5000/weather`), 달력(`/calendar`), 리스크 제어(`/api/risk`), 피드(`/feed`) | 키키가 `money_weather.db`, `master_risk`, 봇 state `weather`에 써 둔 데이터를 웹 UI로 시각화. 대시보드의 일시정지/재개 버튼도 같은 `unified_risk` 공유. |
| [guest_dashboard.py](file:///home/free4tak/k-bot/stock_bot/interface/guest_dashboard.py) | 손님용 공유 화면(`:5100`) | **실제 접속은 Tailscale 기기 공유**(큰형님 계정에 서버만 공유, Tailscale 접근 규칙으로 `autogroup:shared` → 서버 `tcp:5100`만 허용 — 12-09 대장 결정). 화면은 Tailscale·로컬·`guest_ips.txt` 외 403, 대장 보유(`hold`)는 서버에서 지우고 보냄. `!손님ip`·ufw 방식은 Tailscale 못 쓰는 분용 예비. *(누리 검수 보충)* |
| [notifier.py](file:///home/free4tak/k-bot/stock_bot/interface/notifier.py) | 디스코드 메시지 발송 유틸리티 | `unified_risk` 등이 `route="kiki"`로 키키 채널에 알림을 보낼 때 사용(1초 속도제한, 실패 시 `logs/notify_failed.log`). |
| [ai_usage.py](file:///home/free4tak/k-bot/stock_bot/core/ai_usage.py) | LLM API 토큰 사용량 기록 | `news_weather`, `weather_ai`, `kiki_monitor`, `kiki_cmd`, `kiki_briefing`이 호출 시마다 `intelligence/ai_usage.db`에 입력/출력 토큰 기록. |

### 3.5 인프라 · 서비스 · 워치독 · 크론 · 백업
| 파일명 | 역할 | 키키 관련 동작 |
|---|---|---|
| [yeongam9-kiki.service](file:///home/free4tak/k-bot/stock_bot/deploy/systemd/yeongam9-kiki.service) | systemd 서비스 유닛 | `venv/bin/python3 -u interface/kiki.py` 실행. `Restart=on-failure` (`RestartSec=30s`, 300초 내 5회 제한). 로그: `logs/kiki.log`. *(전용 워치독 타이머/스크립트는 없음)* |
| [bot.sh](file:///home/free4tak/k-bot/stock_bot/bot.sh) | 봇 수동/운영 제어 스크립트 | `BOTS="sbot daybot kiki sector dashboard lina youtube-live"`에 포함돼 `start/stop/restart/status/logs/follow` 지원. (`watchdog` 서브커맨드에서는 제외) |
| [open_bot_logs.sh](file:///home/free4tak/k-bot/stock_bot/open_bot_logs.sh) | 로그 터미널 일괄 실행기 | `ptyxis` 새 창으로 `tail -F logs/kiki.log` 실행. |
| [sudoers-yeongam9](file:///home/free4tak/k-bot/stock_bot/deploy/sudoers-yeongam9) | 비밀번호 없는 `systemctl` 권한 | 키키(`kiki_cmd`, `kiki_system`)가 `sbot, daybot, cbot, lina, kiki, youtube-live, sector, dashboard`를 `sudo -n systemctl restart` 할 수 있게 허용. |
| [heartbeat.sh](file:///home/free4tak/k-bot/stock_bot/deploy/heartbeat.sh) | 외부 생존 핑 (`Healthchecks.io`) | `sbot daybot kiki lina`의 `systemctl is-active`를 확인해 죽으면 `/fail` 전송. 실서버 crontab엔 등록됨(누리 확인), `deploy/crontab.txt` 사본(11-06)만 옛것. |
| [backup.sh](file:///home/free4tak/k-bot/stock_bot/deploy/backup.sh) (+ `offsite_upload.sh`, `usb_copy.sh`) | 주간 전체 백업 (`crontab.txt` 토 03:17) | `money_weather.db`, `us_intraday.db`, `master_trades.db`, `ai_usage.db` 등 0B 초과 모든 `.db`를 `sqlite3 .backup()` 후 Google 암호화(`gcrypt`)·외장SSD(`SSD0`)로 3중 백업. |
| [restore.sh](file:///home/free4tak/k-bot/stock_bot/deploy/restore.sh) | 재해 복구 스크립트 | systemd 유닛 복사 → `./bot.sh enable` → crontab·sudoers 설치 시 `yeongam9-kiki.service` 자동 복구. |
| [rotate_logs.py](file:///home/free4tak/k-bot/stock_bot/scripts/rotate_logs.py) | 월간 로그 압축 (`crontab.txt` 매월 1일 04:17) | `50MB` 이상인 `logs/kiki.log`, `logs/kis_health.log`, `logs/notify_failed.log`를 copytruncate 후 `.log.gz` 압축(최근 6개 보관). |
| [data_check.py](file:///home/free4tak/k-bot/stock_bot/scripts/data_check.py) | DB 건강검진 스크립트 | `money_weather.db` 6개 테이블, `us_intraday.db:ticks`, `ai_usage.db:calls`, `master_trades.db` 등의 최신 날짜·행 수 점검. |
| [make_review_packs.py](file:///home/free4tak/k-bot/stock_bot/scripts/make_review_packs.py) | 코드 리뷰 팩 생성기 | `AREAS["kiki"]`에 `kiki.py`, `kiki_cmd.py`, `kiki_briefing.py`, `kiki_monitor.py`, `kiki_data.py`, `dashboard.py`를 묶음(`kiki_system.py`는 현재 누락). |

### 3.6 꺼졌거나 은퇴/이관된 잔재
* **`cbot` (코인봇, 12-06 중단):** `!c상태`/`!c매도`/`!c정지` 등은 중단 안내 문구만 출력하고 `!c성과`만 과거 DB 조회 허용. `upbit_maintenance_watcher`는 주석 비활성화(`kiki.py:1176`), `weather_control` 대상과 날씨 메시지·AI 프롬프트에서도 제거됨(단, `status_listener`, `kiki_monitor` 주석/분기, `evening_report` 미사용 함수, `kiki_briefing` 야간 출력에는 일부 레거시 코드 잔존).
* **`sbo2` (스윙봇2, 은퇴):** `kiki_data.get_active_bots()` 및 `!전체상태`/`!전체재시작`에서는 제외됐지만, `hts_sync_task` / `!관심HTS`는 아직도 `sbo2_state.json`에 관심종목을 함께 기록하고 `!sbo2*` 라우터·저녁 브리핑 합산 코드가 남아 있음.
* **텔레그램 모니터 (10-03 보안 폐기):** `!t재시작`/`!텔레재시작`/`!이벤트` 명령은 모두 폐기 안내 문구만 반환.
* **리나 4대 감시 루프 이관 (12-06):** `risk_watch_loop`, `evening_report_loop`, `api_error_watchdog`, `kis_health_loop`는 `lina_bot.py`에서 꺼지고 `interface/kiki_system.py`로 이관 완료.
* **`bot_overview.py` / `bot_maps.py` 동기화 전 상태:** `bot_overview.py`의 키키 소개는 구버전(`!s/!daybot/!c`, 업비트 시세 감시) 그대로이고, `bot_maps.py`·`docs/botmaps/kiki.md`에는 키키 지도가 아직 비어 있음.

---

## 4. 사용 DB · 테이블 · JSON · 설정/로그 파일 완전 해부

### 4.1 `intelligence/money_weather.db` (날씨판 전용 DB, WAL 모드)
*(참고: 일부 과거 문서에 적히곤 하는 `weather_daily`라는 테이블은 없고, 실제 이름은 `board_daily`예요.)*

| 테이블 | 전체 컬럼 | 키키 R/W | 누가 쓰고 누가 읽나 |
|---|---|---|---|
| `global_daily` | `date, symbol, name, area, open, high, low, close, chg, provider, updated_at` (`PK: date, symbol`) | **R / W** | **W:** `kiki.py` 07:10/08:55 → `money_weather.collect()`<br>**R:** `weather_board.layer_global()`, `money_weather.latest()` |
| `events` | `id, date, time_kst, kind, title, scope, impact, source, created_at` (`UNIQUE: date, kind, title`) + `event_hub` 확장(`recurrence, sectors, origin, detail, stars, reaction`) | **R** (간접) | **W:** `lina_bot`(`event_hub`), `money_weather.import_macro_calendar()`<br>**R:** 키키 `weather_ai.review()`(향후 7일), `weather_view`(21일), `dashboard:/api/calendar`, `lina_bot` 08:58 |
| `board_daily` | `date, layer, score, state, items, created_at` (`PK: date, layer`) — `layer`: `global, kr, coin, stock_total, coin_total, ai_review1, ai_review2` | **R / W** | **W:** `weather_board.save_board()`, `weather_ai.save()`<br>**R:** `money_weather.midday_check()`, `weather_view.build()`, `lina_bot` |
| `midday_check` | `date(PK), time, nq, es, kospi, kospi_bounce, kosdaq, kosdaq_bounce, first_stock, first_coin, provider` | **W** | **W:** `kiki.py` 11:50 → `money_weather.midday_check()`<br>**R:** `scripts/data_check.py` |
| `news_board` | `date, phase, win, score, summary, detail, n, sources, model, created_at` (`PK: date, phase`) | **R / W** | **W:** `kiki.py` 07:10/08:55(`phase=1`) & 11:50(`phase=2`) → `news_weather.run()`<br>**R:** `weather_board`, `weather_ai`, `weather_view._news()`, `lina_bot` |
| `sector_board` | `date, grp, score, state, leader, items, source` (`PK: date, grp`) | **W** | **W:** `kiki.py` 07:10 → `sector_weather.save()`<br>**R:** `scripts/data_check.py` (`weather_view.py`는 `sector_obs`를 직접 계산) |

### 4.2 `intelligence/us_intraday.db` (장중 미국·아시아 실시간 DB)
| 테이블 | 전체 컬럼 | 키키 R/W | 비고 |
|---|---|---|---|
| `ticks` | `ts, sym, price, quote_ts` + 인덱스 `ix_ticks(ts, sym)` | **R / W** | 개장일 09:00~15:20 매 1분 `QQQ, SMH, NQ=F, ^N225, ^TWII, 069500, 229200` 시세 누적 및 09:01 대비·장중 고점 대비 수익률 계산(★12-15 09:00 첫 기록은 개장 전 값이라 뺌). |
| `alerts` | `date, at, level, basis, detail` | **W** | 장중 날씨 판정(★12-15 A·B·C) 발동 시 하루 레벨당 1회 기록(같은 내용이 `money_weather.db:intraday_weather`에도). |
| `release_obs` | `date, at, from_lv, to_lv, alert_at, kospi_rb, kosdaq_rb, nq10, kospi_px` | **W** | ★12-25 2차 ① **자동 해제 관찰** — 걸린 뒤 저점 대비 코스피200·코스닥150 둘 다 +0.7%↑ & 나스닥 선물 10분 안 빠짐이면 "여기서 한 단계 풀었을 것" DM·기록(하루 레벨당 1회, **봇 태세는 안 바꿈** → 01-16 1차 점검 때 실전 결정). `report`에 그 뒤 코스피200 흐름 같이. |

### 4.3 매매 · 리스크 · 시장 · 뉴스 · AI 사용량 DB
| DB 파일 | 테이블 & 핵심 컬럼 | 키키 R/W | 키키 내 사용처 & 타 모듈 연계 |
|---|---|---|---|
| `master_trades.db` | `master_trades`(청산 내역), `master_positions`(보유 스냅샷), `master_risk`(`total_loss_krw, daybot_loss_krw, sbot_loss_krw, risk_level, paused_all, daily_loss_limit` 등), `risk_resume`(`date PK`) | **R / W** | **R:** `cmd_total_performance`, `kiki_monitor` 15:35 리뷰, `weather_ai` 보유종목 맥락, `evening_report` 16:00.<br>**R/W:** `kiki_system.risk_once`(`unified_risk`), `!리스크`/`!리스크중단`/`!리스크재개`. |
| `sbot_trade_history.db` | `trades` (`code, stock_name, buy_price, sell_price, qty, profit_rate, sell_reason, ai_score, buy_tag, hold_days, grade` 등) + `candidate_log` | **R** | `kiki_data` 손익 집계, `kiki_cmd` `!상태`/`!매도`/`!분석오늘`/`!분석이번주`/`!성과`. |
| `daybot_trade_history.db` | `trades` (`buy_tag, hold_days` 등) + `candidate_log` | **R** | `kiki_data` 당일 손익 합산, `kiki_cmd` `!daybot상태`/`!매도`/`!분석오늘`/`!분석이번주`. |
| `bots/sbot_ai_cache.db` | `ai_cache(code PK, score, reason, analyzed_at, price_at)` | **R** | `kiki_cmd.cmd_analyze` (`!분석 005930`). *(참고: `kiki.py:170`의 `AI_CACHE_DB = "ai_cache.db"`는 미사용 상수)* |
| `lina_bot/three_month_leader_log.db` | `market_regime`, `market_regime_rows`, `market_investor`, `market_index`, `sector_obs` | **R / W** | `weather_board.layer_kr`와 `evening_report`가 `market_regime.latest()` 호출 시 당일 캐시가 없으면 계산 후 **INSERT**. `sector_obs`는 `sector_weather`가 R. |
| `lina_bot/kr_theme_finance.db` | `kr_stock_daily_data`, `kr_stock_master(code, name)` | **R** | `market_regime.latest()`(20일선 계산)와 `weather_ai._positions()`(종목명 보충)가 읽기 전용 조회. |
| `intelligence/mtn_morning.db` | `mtn_morning(date PK, featured, summary)` | **R** | `news_weather(phase=1)`가 07:10·08:55에 당일 아침 방송 요약 읽기. |
| `intelligence/feature_news.db` | `news(link PK, pub_ts, title, descr, code, name, pct, dir, collected_at)` | **R** | `news_weather`가 시간창 내 특징주 뉴스 읽기. |
| `intelligence/news_sentiment.db` | `news_sentiment(id, date, keyword, title, description, link, pub_date, sentiment, nouns, created_at)` | **R** | `kiki_briefing`(07:30 감성 요약) 및 `!뉴스` 명령 조회. |
| `intelligence/ai_usage.db` | `calls(ts, feature, model, tin, tout)` | **W** | `common_utils.extract_claude_text()` 및 `news_weather`, `weather_ai`가 기록. *(단, `kiki.AIAssistant.interpret()`는 누락)* |
| `account_ledger.db` | `fills`, `orders` | **R** | `evening_report.build()`가 16:00 실체결 기준 월간 손익 집계에 사용. |
| `cbot_trade_history.db`, `sbo2_trades.db` (★12-13 보관 폴더 — `core/retired.hist()`) | `trades` | **R (지난 성적만)** | `!c성과` 및 과거 호환 분기(`kiki_data`, `kiki_cmd`). |
| `backtest/data/backtest_data.db` | `daily_flow` | **R (오류/사문화)** | `kiki_briefing._get_foreign_flow_summary()`가 잘못된 경로(`interface/backtest/...`)와 중단된 테이블 참조. |

### 4.4 JSON · 텍스트 · 설정 · 로그 · 토큰 파일
| 파일 경로 | 키키 R/W | 키키가 읽고 쓰는 핵심 키 / 용도 |
|---|---|---|
| [sbot_state.json](file:///home/free4tak/k-bot/stock_bot/sbot_state.json) | **R / W** | **W:** `pending_cmd`(`sell`/`hold`), `paused`, `pause_reason`, `daily_loss`, `loss_date`, `score_enter`, `watchlist`, `watchlist_expire`, `watchlist_source`, `hts_watchlist`, `hts_updated_at`, `weather`(`date, state, score, label, override, override_at`).<br>**R:** `last_status`, `active_sectors`, `total_profit`, `seed_total`, `seed_level`, `market_status`. |
| [daybot_state.json](file:///home/free4tak/k-bot/stock_bot/daybot_state.json) | **R / W** | **W:** `pending_cmd`(`sell`), `paused`, `pause_reason`, `daily_loss`, `loss_date`, `weather`(`date, state, score, label, override, override_at`).<br>**R:** `positions`, `code_name_map`, `seed_total`, `seed_level`. |
| `kiki_history.json` | **R / W** | `AIAssistant` 일일 대화 내역(최대 20턴 보관, 프롬프트에 최근 10턴 입력). |
| `guest_ips.txt` | **R / W** | `!손님ip` 명령으로 관리하는 `:5100` 손님 화면 허용 IP 및 메모 목록(`.gitignore` 대상). |
| `intelligence/money_weather_done.txt`<br>`intelligence/money_weather_final.txt` | **R / W** | 07:10 1차 날씨판과 08:55 최종 재판정이 같은 날 중복 실행되지 않도록 날짜(`YYYY-MM-DD`) 기록. |
| `intelligence/latest_ai_summary.txt` | **R** | `!뉴스` 명령 실행 시 최근 AI 뉴스 요약 함께 출력. |
| `~/다운로드/*.pdf`, `*마감*.odf/.odt/.txt/.pdf`<br>`logs/saveticker_close/*.txt` | **R** (아카이브 **W**) | `news_weather(phase=1)` → `saveticker_files`가 세이브티커 장전/마감 파일 본문을 읽고 마감 파일은 `logs/saveticker_close/`에 보관. |
| `logs/sbot.log`, `logs/daybot.log`, `logs/sector_monitor.log` | **R** | `kiki_system.LogWatch`가 매분 신규 라인만 추적해 토큰/호출한도 오류 탐지. |
| `logs/kis_health.log` | **W** | `kis_health.Watch` 장애 시작·5분 경보·복구 이력 기록. |
| `logs/kiki.log`, `logs/notify_failed.log` | **W** | `kiki.py` 표준 출력(`systemd` append) 및 `Notifier` 최종 전송 실패 백업. |
| `token_{cano}.dat`, `token_quote.dat` | **R / W** | `KisAPI`를 거칠 때(`cmd_sell`, `is_trading_day`, `kiki_briefing`, `us_intraday_watch`) 토큰 파일 공유. |
| ~~`cbot_state.json`, `lina_bot/sbo2_state.json`~~ (★12-13 보관 폴더로 — 키키는 더 안 읽음, 날씨판 공포탐욕은 alternative.me 직접) | **없음** | `kiki_cmd`, `kiki_data`, `weather_board.layer_coin`, `_sync_watchlist_to_state` 잔존 참조. |

---

## 5. 외부 데이터 & API 통신 목록

| 외부 대상 | 통신 프로토콜 / 방식 | 담당 모듈 & 호출 시점 |
|---|---|---|
| **Discord** | `discord.py` WebSocket + REST (`commands.Bot`) | `kiki.py` 상시 연결, `kiki_cmd`·`kiki_briefing`·`kiki_monitor`·`kiki_system` 출력, `notifier.py` 위험 경보 발송. |
| **Anthropic Claude (`claude-sonnet-5`)** | Anthropic API (`ANTHROPIC_MODEL` 기본값, `kiki_briefing.py` 기본값은 `claude-sonnet-4-20250514`) | `kiki.AIAssistant.interpret()`(자연어 대화·웹검색 최대 3라운드), `weather_ai.review()`(07:10/08:55/11:50), `kiki_cmd` AI 거래평가, `kiki_briefing` 브리핑 요약. |
| **Anthropic Claude (`claude-haiku-5-5`)** | Anthropic API (`KIKI_ALERT_MODEL` / `NEWS_WEATHER_MODEL`) | `news_weather.judge()`(07:10/08:55/11:50 뉴스 채점), `kiki_monitor`(5분/30분/1시간 능동 알림 2차 판정). |
| **한국투자증권 REST (`KisAPI`)** | HTTPS (`openapi.koreainvestment.com`) + `/dev/shm` 프로세스 공유 락 | `kiki_system.is_trading_day()`(개장일 확인), `kiki_briefing` 해외 지수, `kiki_cmd.cmd_sell` 미확인 종목 실계좌 보유 확인, `us_intraday_watch` 국내 ETF(`069500`, `229200`) 및 미국 주간거래 `BAQ`(`HHDFS00000300`). |
| **한국투자증권 TCP 소켓** | Raw TCP Connect (`openapi.koreainvestment.com:9443` vs `1.1.1.1:443`) | `kis_health.Watch` (평일 07:50~20:10 매 1분 + `LogWatch` 재시작 직전 서버 생존 확인). API 호출 한도 미소모. |
| **키움증권 REST + WebSocket** | `api.kiwoom.com/oauth2/token` + `wss://.../api/dostk/websocket` (`INTSLST`/`INTSTKL`) | `kiki.hts_sync_task`(09:00/11:00/14:00) 및 `!관심HTS` (`kiki_cmd._fetch_kiwoom_watchlist_ws` 자체 구현). |
| **Yahoo Finance (`yfinance`)** | HTTPS 스크래핑/API | `money_weather.collect()`(07:10/08:55 일봉 33종), `midday_check()`(11:50 `NQ=F`/`ES=F` 5분봉), `us_intraday_watch`(09:00~15:20 `1m prepost=True threads=False`). |
| **Naver Search / Local / Finance** | `openapi.naver.com/v1/search/{news,local}.json` + `m.stock.naver.com/api/index/...` | `news_weather` 20개 키워드 뉴스 수집, `kiki_briefing` 코스피/코스닥 지수 및 저녁 테마, `AIAssistant` `search_korea`/`search_global` 2순위 폴백. |
| **Tavily Search API** | HTTPS (`TAVILY_API_KEY`) | `AIAssistant` 웹검색 1순위 (`search_global` 금융 키워드 시 `advanced`, `search_korea` `basic`), `kiki_briefing` 어젯밤/저녁 시황 검색. |
| **Google News RSS** | HTTPS XML 피드 | `AIAssistant.search_global` 3순위 폴백(Tavily·Naver 모두 실패/결과 부족 시). |
| **Finnhub API** | HTTPS (`/calendar/earnings`, `/calendar/economic`) | `kiki_briefing` 07:30 모닝 브리핑 (반도체·빅테크 19종목 실적 및 미국 경제지표 일정). |
| **기상청 초단기실황 API** | `apis.data.go.kr/.../getUltraSrtNcst` (`KMA_API_KEY`) | `AIAssistant` 날씨 질문(영암 도포면 등 9개 좌표) 및 `kiki_briefing` 07:30 도포면 날씨. |
| **로컬 수동 파일 & OS 제어** | `~/다운로드/*` (`pdftotext`, `zipfile`) + `sudo -n systemctl` + `git` CLI | `saveticker_files` 리포트 파싱, `kiki_cmd`/`kiki_system` 서비스 재시작, `kiki_cmd` 미연결 `cmd_git`. |
| **Healthchecks.io** | HTTPS Ping (`HC_PING_URL`) | `deploy/heartbeat.sh`가 키키 포함 4대 서비스 생존 보고(5분마다). 실서버 crontab에 등록돼 있음(누리 확인 12-09) — `deploy/crontab.txt` 사본만 옛것. |

---

## 6. 키키 내부 동작 해부

### 6.1 백그라운드 루프 · 스레드 구조
`kiki.py`는 `discord.ext.tasks` 대신 `on_ready()`에서 `asyncio.ensure_future()`로 루프들을 직접 띄워요.
1. `status_listener()` — **10초** 주기: `sbot` `total_profit` 변동 `> 10,000원` 즉시 알림 (레거시 `cbot > 3,000원` 코드 잔존).
2. `auto_briefing()` — 내부 `_watchlist_expire_loop()` **30초**마다 수동 관심종목 만료 정리 + 평일 **07:30** 모닝 브리핑 / **20:00** 저녁 브리핑(기동 시각이 평일 08:00~09:00이면 모닝 브리핑 즉시 1회 실행).
3. `hts_sync_task()` — **30초** 체크: 평일 **09:00 / 11:00 / 14:00** (+5분 창)에 키움 HTS 관심종목 동기화.
4. `kiki_monitor` 4종 — `proactive_danger_watcher`(**5분**), `proactive_watch_monitor`(**30분**), `proactive_insight_provider`(**1시간**, 평일 09~15시), `proactive_daily_review`(**1분** 체크, 평일 15:35~15:40 1회).
5. `money_weather_collector()` — **60초** 체크(`_money_weather_started` 중복방지 가드 있음): **07:10** 1차 날씨판+분야날씨, 평일 **08:55~10:00** 최종 재판정, 평일 **11:50~15:30** 2차 점심 점검.
6. `kiki_system.start()` — **60초**(`_every_minute`) 주기:
   - `log_watch_once()` (상시)
   - `risk_once()` (상시)
   - `kis_once()` (평일 07:50~20:10)
   - `evening_once()` (개장일 16:00)
   - `us_watch_once()` (개장일 09:00~15:20, `ThreadPoolExecutor(max_workers=1, thread_name_prefix="us_watch")` 단일 스레드로 실행해 파일 디스크립터 누수·중복 겹침 차단).

### 6.2 키키의 하루 통합 시간표 (KST)
| 시각 | 주기 / 조건 | 담당 모듈 | 하는 일 | 봇 제어 여부 |
|---|---|---|---|---|
| **상시 (10초)** | 매일 | `kiki.status_listener` | `sbot` 총수익 1만 원 이상 변동 시 알림 | 알림만 |
| **상시 (1분)** | 매일 | `kiki_system.log_watch_once` | `sbot/daybot/sector` 로그 2분 연속 토큰·한도 오류 시 한투 확인 후 재시작 | **서비스 재시작** |
| **상시 (1분)** | 매일 | `kiki_system.risk_once` | `master_trades` 당일 손실 합산, `-70만` 도달 시 `paused_all=1` | **전체 매수 차단** |
| **상시 (5분/30분/1시간)** | 23~07시 위험만 | `kiki_monitor` | 연패·큰손실·저승률·국면변화·수익변동 감지 + Haiku 판단 | 알림만 |
| **07:10** | 매일 1회 | `money_weather_collector` | 1층(글로벌)+2층(국내)+3층(뉴스)+AI검토 → 태세 적용 + 분야날씨 | **봇 태세·정지 적용** |
| **07:30** | 평일 1회 | `kiki.auto_briefing` | 모닝 브리핑 (국장·미장·일정·환율·날씨·감성·봇 현황) | 알림만 |
| **07:50 ~ 20:10** | 평일 1분 | `kiki_system.kis_once` | `openapi.koreainvestment.com:9443` 5분 불통/복구 DM | 알림만 |
| **08:48** | 거래일 1회 | `kiki_system.save_remind_once` | 어젯밤 미국 장 세이브 마감 리포트가 ~/다운로드에 없으면 "저장해 주세요" 알림(12-10~, 있으면 조용) | 알림만 |
| **08:55 ~ 10:00** | 평일 1회 | `money_weather_collector` | 늦게 온 세이브 마감·최신 뉴스 반영 최종 재판정(`!날씨해제` 보호) | **변동 시 재적용** |
| **09:00 / 11:00 / 14:00** | 평일 | `kiki.hts_sync_task` | 키움 WS `업종/테마/new` → `sbot_state` 관심종목 30일 동기화 | **관심종목 갱신** |
| **09:00 ~ 15:20** | 개장일 1분 | `kiki_system.us_watch_once` | `QQQ/SMH/NQ=F/아시아/국내ETF` 기록, `-1%`/`-2%` DM 경보 | 관찰 DM만 |
| **11:50 ~ 15:30** | 평일 1회 | `money_weather_collector` | 미 선물(`NQ=F/ES=F`)·코스피/코스닥 반등·오전 뉴스 + AI 의견 | 기록·표시만 |
| **15:35 ~ 15:40** | 평일 1회 | `kiki_monitor` | `sbot/daybot` 보유종목 등락률 + 금일 손익 브리핑 | 알림만 |
| **16:00** | 개장일 1회 | `kiki_system.evening_once` | `evening_report` 장마감 성적표 + 계좌 원장 + 시드 계단 | 알림만 |
| **20:00** | 평일 1회 | `kiki.auto_briefing` | 저녁 브리핑 (국장·오늘 주도주·환율·실현손익) | 알림만 |

### 6.3 자금시장 날씨판 3층 + AI 검토 + 봇 제어 흐름도

```mermaid
flowchart TD
    T["07:10 1차 / 08:55 최종 (upto_now=True)"] --> L1["1층 글로벌 (money_weather.collect)<br/>^SOX 5일 · ^IXIC 1일 · ^VIX 수준&급등<br/>^TNX 5일 · 달러인덱스 5일 · BTC 5일 (7지표)"]
    T --> L2["2층 한국 (weather_board.layer_kr)<br/>국면 breadth · 외인현물 · 외인선물 · 코스피 20일고점"]
    T --> L3["3층 뉴스 (news_weather.run phase=1)<br/>네이버20키워드 + 특징주DB + MTN요약 + 세이브티커<br/>→ Haiku 5.5가 -2 ~ +2 채점"]

    L1 --> R1["1층 기준 태세(state_of):<br/>≥3 🟢공격 / ≥0 🟡보통 / ≥-3 🟠방어 / else 🔴쉼"]
    L2 -->|"2층 점수 ≤ -2"| DOWN1["1칸 하향 (더 조심)"]
    L3 -->|"뉴스 점수 ≤ -2"| DOWN2["추가 1칸 하향 (상향 불가)"]
    R1 --> RULE["규칙 태세 확정 (stock_total_rule)"]
    DOWN1 --> RULE
    DOWN2 --> RULE

    RULE --> AI["weather_ai.review (Sonnet 5)<br/>입력: 1·2·3층 + 7일 일정 + 현재 보유종목"]
    AI -->|"동의 / 오류 / 거절"| KEEP["규칙 태세 그대로 유지"]
    AI -->|"한 칸 더 조심"| TIGHT["1칸 추가 하향 (풀어주기 금지)"]

    KEEP --> SAVE[("money_weather.db<br/>board_daily · news_board")]
    TIGHT --> SAVE
    SAVE --> CHK{"오늘 대장이<br/>!날씨해제 했나?<br/>(override=True)"}
    CHK -->|"예 (07:10/08:55 재실행)"| KEEP_OV["보통 해제 유지 (덮어쓰기 방지)"]
    CHK -->|"아니오 (또는 수동 !날씨해제)"| APPLY{"최종 태세?"}
    APPLY -->|"🔴 쉼"| PAUSE["paused=True (reason=weather_rest)<br/>단, 타 사유 정지는 건드리지 않음"]
    APPLY -->|"🟢공격 · 🟡보통 · 🟠방어"| UNPAUSE["pause_reason==weather_rest일 때만<br/>자동 정지 해제 + state['weather'] 갱신"]
```

### 6.4 `kiki_system` 5대 관제 & 한투 연결·로그 감시 흐름도

```mermaid
flowchart LR
    M["매분 1초 (_every_minute)"] --> LW["log_watch_once<br/>sbot/daybot/sector 신규 로그"]
    LW -->|"토큰오류 4종 또는 '이전 캐시 유지'<br/>2분 연속(STREAK=2) & 쿨다운 300초 통과"| KIS_CHK{"kis_health.can_connect<br/>openapi...:9443 살아있나?"}
    KIS_CHK -->|"불통 (한투 서버 장애)"| SKIP["재시작 건너뜀 (무한재시작 방지)<br/>kis_once 경보에 위임"]
    KIS_CHK -->|"정상 & systemd active"| RST["sudo -n systemctl restart yeongam9-{bot}<br/>+ 디스코드 알림"]

    M --> RK["risk_once<br/>unified_risk.check_risk()"]
    RK -->|"당일 손실 ≤ -70만 & 당일 재개 이력 없음"| PALL["master_risk.paused_all = 1<br/>+ Notifier 위험 알림"]

    M -->|"평일 07:50~20:10"| KH["kis_once (kis_health.Watch)<br/>TCP 9443 vs 1.1.1.1:443"]
    KH -->|"5분 연속 끊김"| DM1["한투 연결 장애 DM"]
    KH -->|"알림 후 복구"| DM2["복구 DM (N분 끊겼음)"]

    M -->|"개장일 09:00~15:20<br/>단일스레드 us_watch"| UW["us_intraday_watch.Watch.tick()<br/>YF 1m (미수신/20분지연 시 한투 BAQ 보완)"]
    UW -->|"QQQ (폴백 NQ=F) 09:00 대비<br/>-1% 방어 / -2% 쉼"| DM3["관찰 모드 DM (하루 레벨당 1회)"]

    M -->|"개장일 16:00"| EV["evening_once<br/>evening_report.build()"]
    EV --> DISC["장마감 성적표 채널 발송"]
```

### 6.5 전체 `!명령어` & 자연어 AI 위험명령 확인 절차

#### 자연어 & 위험 명령 안전장치 (`on_message`, `kiki.py:1210-1283`)
1. **사용자/채널 필터:** 지정된 `CHANNEL_ID`와 `ALLOWED_USER_IDS`에 포함된 대장만 명령 실행 가능.
2. **`!`로 시작하는 직접 명령:** `execute_command`로 바로 실행.
3. **일반 텍스트(자연어):** `AIAssistant.interpret()`(타임아웃 30초)가 의도를 파악해 일반 답변을 주거나 `CMD:...` 형식을 반환.
4. **30초 확인 대기 (`_pending_confirm`):** AI가 내놓은 `CMD:`가 위험 명령 22종(`!매도`, `!s매도`, `!sbo2매도`, `!daybot매도`, `!c매도`, `!c전체매도`, `!정지`, `!s정지`, `!sbo2정지`, `!daybot정지`, `!c정지`, `!e정지`, `!h `, `!r `, `!재시작`, `!s재시작`, `!sbo2재시작`, `!daybot재시작`, `!c재시작`, `!섹터재시작`, `!전체재시작`, `!리스크중단`, `!점수기준`)에 해당하면 바로 실행하지 않고 **"실행할까요? (네/아니오)"**로 되물어본 뒤 30초 안에 긍정(`네/응/ㅇ/yes/y/ㅇㅇ/고고/해줘`)을 받아야 실행해요.
5. **리나 명령 침묵 (`LINA_COMMANDS`):** `!섹터`, `!주도주`, `!단타`, `!3개월수급`, `!국면`, `!성적표`, `!투매`, `!고무공`은 같은 채널에서 쳐도 키키는 조용히 리나에게 양보해요.

#### 전체 `!명령어` 목록 (`execute_command` 기준)
| 분류 | 명령어 | 동작 |
|---|---|---|
| **스윙봇 (`sbot`)** | `!상태`, `!s상태`, `!상태 sbot` | `sbot` 상태·보유·손익 조회 |
| | `!점수기준 N` | `sbot` AI 진입 점수 기준(`score_enter`) 변경 (0~100) |
| | `!s매도 종목/코드` | `sbot_state.json`에 매도 `pending_cmd` 전달 (최대 100초 대기) |
| | `!정지` / `!s정지`, `!시작` / `!s시작`, `!재시작` / `!s재시작` | `sbot` 매매 일시중단/재개 또는 `yeongam9-sbot` 재시작 |
| | `!관심 [코드]`, `!s관심 [코드]` | `sbot` 수동 관심종목 조회 또는 +7일 만료 추가 |
| | `!테마` | `sbot` 활성 섹터·관심종목·HTS 목록 조회 |
| **단타봇 (`daybot`)** | `!daybot상태`, `!상태 daybot` | `daybot` 보유 종목·당일 손익 조회 |
| | `!daybot매도 종목/코드`, `!daybot정지`, `!daybot시작`, `!daybot재시작` | `daybot` 매도 전달 / 일시중단·재개 / 서비스 재시작 |
| **공통 매매·홀드** | `!매도 종목명/코드` | `daybot` → `sbot` 순으로 보유 봇 자동 판별 후 매도 지시 |
| | `!h 종목`, `!r 종목` | `sbot` → `sbo2` → `cbot` 순 탐색 후 손절 제외 홀드 설정/해제 |
| **날씨·리스크·정보** | `!날씨` | 현재 자금시장 날씨판(1·2·3층·AI 검토) 출력 |
| | `!날씨해제 [주식\|전체]` | 오늘 날씨판 제어(`쉼/방어`)를 `보통`으로 해제(당일 재판정에도 유지) |
| | `!리스크`, `!리스크중단`, `!리스크재개` | 통합 손실 한도 조회 / 전 봇 비상중단 / 당일 해제 (`risk_resume`) |
| | `!뉴스`, `!브리핑`, `!저녁브리핑` | 최신 뉴스 감성·요약 / 모닝·저녁 브리핑 즉시 실행 |
| | `!관심HTS`, `!hts관심` | 키움 WS에서 `업종/테마/new` 관심그룹 즉시 동기화 |
| **성과·AI 분석** | `!분석오늘` / `!오늘분석`, `!분석이번주` / `!이번주분석`, `!분석 코드` | 당일·7일 거래 내역 Claude 분석 / `sbot_ai_cache.db` 종목 점수 조회 |
| | `!성과`, `!전체성과 [일수]`, `!성과상세 [일수]` | 당일·최근 20건 / `master_db` 기간별 / 상세 성과 분석 |
| **손님 화면·전체** | `!손님ip [추가 IP 메모 \| 빼기 IP]` | `:5100` 손님 대시보드 허용 IP(`guest_ips.txt`) 조회·추가·삭제 + `ufw` 안내 |
| | `!전체상태`, `!전체재시작`/`!재시작전체`/`!all재시작`, `!섹터재시작`/`!sector재시작`, `!도움말` | 전체 봇 상태 / `sbo2` 제외 전체 재시작 / 섹터 모니터 재시작 / 도움말 |
| **레거시 / 폐기** | `!c성과` (허용), `!c상태/매도/정지/시작/재시작`, `!sbo2*`, `!t재시작`, `!이벤트` | 코인 성적만 조회 가능, 코인 제어·텔레그램 명령은 중단/폐기 안내만 출력 |

### 6.6 안전장치 목록 (안전·중복 방지·장애 보호 장치)
1. **허용 사용자 & 채널 제한:** `CHANNEL_ID`와 `ALLOWED_USER_IDS` 일치 시에만 작동.
2. **자연어 위험명령 30초 2단계 확인:** AI가 해석한 매도·정지·재시작·리스크중단·점수변경·홀드는 반드시 대장의 `"네"` 재확인을 거침.
3. **날씨판 "조심만 가능" 원칙:** 2층(국내)과 3층(뉴스)은 하향만 가능하며, `weather_ai`(Sonnet 5) 역시 `"동의"` 또는 `"한 칸 더 조심"`만 선택 가능(봇이 멋대로 규제를 푸는 것 원천 차단).
4. **대장 `!날씨해제` 당일 보호:** `override=True`가 기록되면 같은 날 07:10/08:55 재실행·봇 재부팅 시에도 날씨판이 대장 해제를 덮어쓰지 않음.
5. **타 사유 정지 보호 (`weather_control`):** 이미 대장 수동 정지나 일일 손실 한도로 멈춘 봇(`pause_reason != "weather_rest"`)은 날씨가 풀려도 자동으로 재개하지 않음.
6. **중복 실행 파일 잠금 (`_MW_DONE`, `_MW_FINAL`):** 재시작 시 07:10/08:55 날씨판 중복 실행과 채널 도배 방지.
7. **한투 장애 시 연쇄 재시작 방지 (`LogWatch`):** `kis_health.can_connect(9443)`으로 한투 서버 자체가 죽었을 땐 봇 재시작을 건너뛰고(300초 쿨다운), 정상일 때만 `STREAK=2` 조건으로 재시작.
8. **합산 손실 일일 차단 + 재개 기억:** `unified_risk`가 당일 `-70만` 초과 시 전 봇 차단하고, 대장이 `!리스크재개`하면 `risk_resume` 테이블에 당일을 기록해 1분 뒤 다시 잠기는 현상 방지.
9. **AI 비용 폭주·조용시간 보호 (`kiki_monitor`):** 시간당 AI 호출 상한 `20회`, 알림 종류별 `TTL(30~240분)`, `23:00~07:00`에는 위험 경보 외 침묵.
10. **손님 화면 잠금:** 큰형님은 Tailscale 공유 + 접근 규칙으로 서버 5100번만 닿음(대시보드 5000·원격·SSH 불가). 예비로 `!손님ip`(사설 IP 거부) + `ufw` 이중 잠금. *(누리 검수 보충)*
11. **상태 파일 원자적 쓰기·잠금:** `common_utils`와 `kiki_briefing`의 파일 잠금(`fcntl` + 임시파일 교체)으로 봇과 키키의 동시 쓰기 충돌 방지.

### 6.7 핵심 숫자 설정값 표
| 항목 | 상수 / 위치 | 값 |
|---|---|---|
| 기본 AI / 능동알림·뉴스 모델 | `kiki.DEFAULT_MODEL`, `kiki_monitor.ALERT_MODEL`, `news_weather.MODEL` | `claude-sonnet-5` / `claude-haiku-5-5` *(참고: `kiki_briefing:107`은 `claude-sonnet-4-20250514`)* |
| 자연어 대화 기록 & 타임아웃 | `CHAT_HISTORY_MAX` (`kiki.py:174`), `on_message` (`1254`), `_pending_confirm` (`1229`) | 최대 `20턴`(입력 `10턴`) / AI `30초` / 확인 `30초` / 웹검색 최대 `3라운드` |
| 모닝·저녁 브리핑 & 리뷰 시각 | `kiki.auto_briefing`, `kiki_monitor`, `kiki_system.EVENING_REPORT_HHMM` | 모닝 `07:30` / 마감리뷰 `15:35~15:40` / 성적표 `16:00` / 저녁 `20:00` |
| 날씨판 수집·재판정·점심점검 | `MONEY_WEATHER_HHMM`, `FINAL_WEATHER_HHMM`, `MIDDAY_CHECK_HHMM` (`kiki.py:999-1001`) | 1차 `07:10` / 최종 `08:55~10:00` / 점심 `11:50~15:30` |
| 날씨판 태세 경계 | `weather_board.STATES` (`:28`), `sector_weather.STATES` (`:28`) | 주식: `≥3 공격`, `≥0 보통`, `≥-3 방어`, `< -3 쉼` / 분야: `≥2 / ≥0 / ≥-2` |
| 뉴스판 입력 상한 & 시간창 | `news_weather.py` (`:38-45`, `:121`) | 1차(전일12~당일07, 최종시 now) · 2차(07~11:30), 뉴스 최대 `220건`, `max_tokens=4000` |
| 세이브티커 읽기 상한 | `saveticker_files.py` | 장전 PDF 앞 `3,500자` / 마감 리포트 앞 `3,500자` |
| 장중 미·아시아 감시 | `us_intraday_watch.py:23-27` | 개장일 `09:00~15:20`, `STALE_MIN=20분`, `CONFIRM_MIN=-0.5%`, `LEVELS=(-2.0 쉼, -1.0 방어)` |
| 한투 연결 감시 | `kis_health.py:15-18`, `kiki_system.py:165` | 평일 `07:50~20:10`, TCP `:9443`, `TIMEOUT=8초`, `ALERT_MIN=5분` |
| 로그 감시 자동 재시작 | `kiki_system.py:22-27` | `STREAK=2분`, `RESTART_COOLDOWN_SECONDS=300초` |
| 통합 일일 손실 한도 | `unified_risk.DAILY_LOSS_LIMIT` (`:58`), `WARN_RATIO` | `-700,000원` (경고 `70%` = `-490,000원`) |
| 능동 모니터 주기·임계치 | `kiki_monitor.py` | 위험 `5분`(연패 `≥2`, 당일손실 `≤-10만`) / 관찰 `30분`(승률 `<35%`) / 인사이트 `1시간`(변동 `≥3만`) / AI `20회/시` / 조용 `23~07시` |
| HTS 동기화 & 수동 관심 만료 | `SYNC_TIMES` (`kiki.py:1291`), `kiki_cmd.py:665, 963` | `09:00 / 11:00 / 14:00` (`+30일` 만료), 수동 `!관심` (`+7일` 만료) |
| 명령 결과 대기 & 손익 알림 | `wait_cmd_result` (`kiki_cmd.py:93`), `status_listener` (`kiki.py:1487`) | `20회 × 5초 = 100초` / `sbot` 변동 `> 10,000원` |

---

## 7. 아라가 전수 조사 중 발견한 연결점 메모 (누리 전달용)

> 아라가 코드를 전수 대조하며 찾은 **실제 불일치·연결 누락·정리 후보**들이에요. (추정이 섞인 항목은 "추정"이라고 표시했어요.)

1. ✅/⏳ **(12-12 — sbo2 기록 끊음: 관심 HTS 동기화·`!h`가 sbot만(sbo2 상태 파일에 옛 보유 6종목이 남아 `!h`가 죽은 sbo2로 갈 수 있었음), 도움말 정리. 키움 WebSocket 중복·토큰 재발급은 그대로 — 하루 3번이라 급하지 않음, 키움 작업 때 같이)** **키움 WebSocket 코드 중복 & 토큰 매번 재발급 + `sbo2` 잔존 기록 (`interface/kiki_cmd.py:811-959`)**
   - **현상:** `core/kiwoom_api.py`에 `get_watchlist_groups_ws`가 이미 있는데 키키는 이를 import하지 않고 `kiki_cmd.py` 안에서 자체 WebSocket 로직을 따로 돌리고 있어요. 게다가 `_get_kiwoom_token_sync()`가 캐시 파일 없이 호출할 때마다 새 토큰을 발급받고, `_sync_watchlist_to_state()`는 은퇴한 `"sbo2"`에도 관심종목을 같이 쓰고 있어요.
   - **개선 제안:** `core/kiwoom_api.py` 공용 함수로 통일하고 동기화 대상에서 `sbo2`를 정리하면 중복·토큰 낭비를 줄일 수 있어요.

2. ✅ **(12-09 고침 — `kiki:자연어 비서`로 기록)** **`AIAssistant.interpret()` 호출만 `ai_usage.db` 토큰 집계에서 빠짐 (`interface/kiki.py:679-717`)**
   - **현상:** `news_weather`, `weather_ai`, `kiki_monitor`, `kiki_cmd`, `kiki_briefing`은 모두 `extract_claude_text()` 또는 `ai_usage.record()`를 통해 `intelligence/ai_usage.db`에 기록되지만, `kiki.py`의 자연어 비서 `interpret()`만 직접 `res.content`를 꺼내 쓰기 때문에 기록이 누락돼요. 특히 웹검색 툴 호출 시 한 질문에 최대 4번(`max_rounds=3` + 최종답변) Sonnet 5를 부르는데 비용 대시보드에 잡히지 않아요.
   - **개선 제안:** `interpret()` 루프 각 응답마다 `ai_usage.record(res, "kiki_chat")`를 넣으면 토큰 집계가 정확해져요.

3. ✅ **(12-09 고침 — `_loops_started` 가드로 처음 한 번만)** **디스코드 재접속(`on_ready` 재호출) 시 루프 중복 기동 위험 (`interface/kiki.py:1157-1186`)**
   - **현상:** `money_weather_collector()`에는 `_money_weather_started` 가드가 달려 있고 주석에도 *"on_ready는 재접속 때 다시 불림 — 한 번만 띄움"*이라고 적혀 있는데, 정작 바로 위의 `status_listener()`, `auto_briefing()`, `hts_sync_task()`, `proactive_*` 4개 루프와 `kiki_system.start()`에는 이 가드가 없어요.
   - **영향 (추정):** 네트워크 끊김 등으로 디스코드가 재연결될 경우 알림·브리핑·1분 감시 루프가 2벌 이상 겹쳐 돌 가능성이 있어요.

4. **키키 전용 워치독 없음 + 은퇴한 `nbot` 의존 잔존 + `heartbeat.sh` 크론 확인 필요 (`deploy/`)**
   - **현상:** `yeongam9-kiki.service`의 3번째 줄에 `After=yeongam9-nbot.service`가 아직 남아 있고, `sbot`/`daybot`과 달리 키키 무응답(hang)을 잡아내는 전용 워치독 타이머는 없어요. 또한 `deploy/heartbeat.sh`에는 키키 감시가 들어있지만 `deploy/crontab.txt`(11-06 스냅샷)에는 `heartbeat.sh` 줄이 등록돼 있지 않아요(→ 누리 확인: 실서버 crontab엔 등록돼 있음. 사본 파일만 옛것).

5. ✅ **(12-09 고침 — 중복 분기·`!sbo2재시작` 정리, 저녁 브리핑·`!전체성과`에 daybot, `!h` daybot은 '홀드 기능 없음' 안내. daybot 홀드 자체는 매매 기능이라 12-19 뒤 · `cmd_git` 미연결은 그대로)** **`!성과상세` 분기 중복 + `!sbo2재시작` 미등록 + `cmd_hold`·성과표에서 `daybot` 비대칭 (`interface/kiki.py`, `kiki_cmd.py`, `kiki_briefing.py`)**
   - **현상:**
     - `kiki.py:959-964`와 `975-978`에 `!성과상세` 조건문이 똑같이 두 번 들어가 있어요(앞쪽 분기가 항상 먼저 잡음).
     - `kiki.py:835`에 `!sbo2재시작` 라우터는 있는데 `kiki_cmd.py:75-91` `RESTART_SERVICES`에는 `"sbo2"`가 없어요.
     - `!h`/`!r` (`cmd_hold` in `kiki_cmd.py:361`)은 `("sbot", "sbo2", "cbot")`만 탐색해 `daybot` 종목에는 안 먹혀요.
     - `!전체성과` (`kiki_cmd.py:1119`)와 `20:00` 저녁 브리핑 (`kiki_briefing.py:745-767`) 출력 목록에 `sbot`/`sbo2`/`cbot`만 있고 **`daybot` 개별 행이 빠져 있어요** (단, `cmd_performance`의 `get_today_realized_all()`에는 `daybot`이 포함됨).
     - `cmd_git` 계열 함수(`kiki_cmd.py:1311-1420`)는 구현돼 있지만 `kiki.py` 라우터에는 연결돼 있지 않아요.

6. ✅ **(12-09 모델은 고침 — `.env`에 설정값이 없어 실제로 sonnet-4로 돌고 있었음 → sonnet-5. 외국인 수급 경로는 그대로)** **`kiki_briefing.py` 모델 기본값 차이 & 사문화된 외국인 수급 경로 (`interface/kiki_briefing.py:107, 377-395`)**
   - **현상:** `kiki.py`는 기본 모델을 `claude-sonnet-5`로 두는 반면 `kiki_briefing.py:107`은 fallback 기본값이 구형 `claude-sonnet-4-20250514`로 적혀 있어요(환경변수 `ANTHROPIC_MODEL`이 설정돼 있으면 덮어쓰여 문제없을 수 있으나 미설정 시 구모델 호출).
   - 또 `_get_foreign_flow_summary()`가 `interface/` 기준 상대경로(`interface/backtest/data/backtest_data.db`)와 중단된 `daily_flow` 테이블을 가리켜 사실상 빈 문자열을 반환해요.

7. ✅ **(12-09 고침 — 이 지도 게시·키키 옛 기능 목록 지움·리뷰 팩에 kiki_system 추가)** **대시보드 봇 지도·소개 & 리뷰 팩 동기화 필요 (`interface/bot_overview.py`, `bot_maps.py`, `scripts/make_review_packs.py`)**
   - **현상:** 대시보드 `/bots`용 `bot_overview.py:121-126`의 키키 설명이 예전 상태(`!s/!daybot/!c`, 업비트 감시) 그대로이고, `bot_maps.py`·`docs/botmaps/kiki.md`에는 키키 지도가 아직 없어요. 또한 `scripts/make_review_packs.py:44-46`의 `AREAS["kiki"]` 목록에 `interface/kiki_system.py`가 빠져 있어요.

- ✅ 12-16 장중 날씨 관찰 알림에 `effect_line()` — 실전(하향만)이었다면 바뀌었을지 한 줄(쉼인 날 '방어였을 것' = 변화 없음). 안건 17 실전 전환 때 같은 문구 쓸 것.
- ✅ 12-19 안건 17 실전: `us_intraday_watch.LIVE=True` · A 기준 -2.0/-3.0 · `_brake` → `weather_control.apply_intraday`(내리기만·대장 해제 30분 쿨다운·재해제 시 그날 끝 `no_intraday`) · `intraday_weather.mode=실전`.
- ✅ 12-21 16:00 성적표 `evening_report.kiwoom_line()` — `manual_daily.db:daily_total`(broker=키움) 오늘·이달 + 목표(`KIWOOM_GOAL` 달별, 기본 500만) + 봇+키움 합계.
