# 영암9 봇 마스터 지도 #4: 리나 (`lina_bot`) + 산야 (`Sanya`) 완전 해부

> **기준일:** 2026-12-09 (12-12 뉴스 장부 반영 · 코드·DB·크론·인프라 전수 확인 기준)  
> **작성:** 아라 (읽기 전용 분석가) · **검수:** 누리 12-09 (코드 대조 — 큰 틀린 곳 없음, 메모 1·2·5·9 고침, 3·4는 대장 결정이라 의도대로, 6은 실서버 크론 확인)  
> **대상:** `yeongam9-lina.service` (`lina_bot/lina_bot.py` 4,533줄 + 위성 모듈 30여 종 + 야간·새벽 크론 + `yeongam9-youtube-live` / `yeongam9-sector`) 및 **산야 전달 채널(`Notifier route='scan'` / `LINA_SCAN_CHANNEL_ID`)**  
> **한 줄 비유:**  
> - **리나(`lina`)**는 새벽부터 밤까지 뉴스·유튜브·공시·수급·테마를 수집해 아침 후보를 만들고, 대장 수동매매(`K/D/S`)를 추적·자동 익절하는 **정보국장 겸 수동매매 비서**예요.  
> - **산야(`Sanya`)**는 따로 떠 있는 프로그램이 아니라, 리나가 만든 리포트와 방송 카드·검색식 알림을 대장에게 보기 좋게 배달하는 **리나의 리포트 전용 전달 통로(동일 리나 토큰 `DISCORD_BOT_TOKEN_N` + 산야 채널 `LINA_SCAN_CHANNEL_ID`)**예요.

---

## 1. 한눈에 보는 리나·산야와 하루 이야기

2026-12-06 대장 역할 분담으로 영암9의 세 창구는 역할이 명확히 나뉘었어요.
- **키키(`kiki`):** 서버·봇 관제, 자금시장 날씨판, 한투 연결·합산 손실 감시
- **리나(`lina`):** 데이터·수급·뉴스·유튜브 수집, 아침 후보 생성, 대장 수동매매(`K/D/S`) 등록 추적·자동 익절 *(향후 12-19 평가 뒤 수동매매 감시 전담 '3호 봇' 분리를 대비해 `core/trade_accounts.py`로 뼈대 분리 완료)*
- **산야(`Sanya`):** 독립 프로세스나 `systemd` 서비스 없이(`sanya.py`·`yeongam9-sanya.service` 미존재), **`DISCORD_BOT_TOKEN_N`(리나 봇 토큰) + `LINA_SCAN_CHANNEL_ID`(산야 채널)**로 리나의 리포트·방송 카드·검색식 알림을 대장에게 전달하는 전용 채널 역할

### 리나 · 산야의 평일 하루 (시간순 이야기)
1. **05:54 ~ 06:05 (새벽 방송 & 1차 후보 계산 → 산야 첫 배달):**
   - `05:54` 크론(`mtn_morning_brief.py`)이 MTN 아침 방송 소리를 Whisper→Sonnet으로 받아적고, `05:58` 리나가 `mtn_video_capture.py`를 띄워 화면 표/테마 목록까지 720p로 캡처해요.
   - `06:00` 크론(`youtube_daily_digest.py`)이 전날 유튜브 추천 중 21일 내 3회+(12-16~) 언급 종목을 **산야**로 보내고, 리나의 `morning_picks_loop`가 전일 종가 기준 **고무공·반도체·반작용·미국 닻·🏔️ 버팀목**(`PRE_PARTS`, ★12-25 버팀목 = 고점 -10% 이내 + 5일 수급 + 이익↑, `prop_pick.py` — 김태성표와 나란히 `prop_watch.db`에 쌓음)·💰 저PBR2(주간 목록 읽기)를 미리 계산해요. 저PBR2 목록은 월요일 16:40 `low_pbr_watch_loop`가 저PBR 목록과 같이 다시 골라요(`lowpbr2.rebuild`, 네이버 전수 약 3~5분).
2. **07:00 ~ 08:20 (아침 정보 폭격 → 산야 집중 배달):**
   - `07:00` 아침 뉴스 + 세이브 속보(`daily_news_report` → **산야**).
   - `07:20` 미국 닻 ±5%↑ 알림(`us_anchor_alert_loop` → **산야**, 조건 충족일만).
   - `07:30` 융합 브리핑(`daily_morning_report` → `fusion_morning.json` 저장) → ~`07:50` MTN 아침 오디오 요약과 합쳐 **산야**로 전송, 이어 ~`08:20` MTN 전문가 전략과 MTN 화면 표 정리도 **산야**로 전송.
   - `07:50` 매경 '일발장전' 화면 카드 수집기(`mk_cards.py daily`, `07:58~08:52` 녹화)를 띄워 ~`08:55` 추천 카드를 **산야**로 전송.
   - 토요일 `07:30`에는 `anchor_extras_weekly_loop`가 통계 동반 종목(`anchor_pairs.json`)을 갱신해요.
3. **08:00 ~ 08:58 (장 시작 준비 & 장전 시황):**
   - `08:00`부터 등록 종목 자동익절 감시(`manual_watch_trailing_loop`), 체결 원장 동기화(`account_ledger_sync_loop`, 20분), 특징주·한경 컨센서스·KIND 공시 수집(`feature_news_loop`, 30분)이 켜지고, 키움 잔고 중 평단 -10% 이내 미등록 종목을 자동 등록(`kiwoom_auto_register_loop`, 08/10/12/14시 → **리나 채널**)해요.
   - `08:55` AI 모멘텀 1차 픽을 `ai_momentum_picks.db`에 조용히 저장(`sbot`용, DM 없음)하고, `08:58` MBN 투자전략 + 키키 최종 날씨판 + 오늘 일정을 묶은 장전 시황을 **산야**로 보내요.
4. **09:00 ~ 15:20 (정규장 실시간 추적·관찰·자동 익절 & 장중 방송 카드):**
   - `09:10`에 `방패_` 그룹을 더해 **오늘의 후보(`morning_picks.json`)**를 완성하고 **산야**+대시보드에 띄워요.
   - ★12-15 `06:30` `fair_value_loop`가 관심그룹+오늘의 후보 약 400종목의 **💎 적정주가 3눈금**(`intelligence/fair_value.py` → `fair_value.db`, 아침 원본 `am`·09시 넘어 돌면 `late`)을 계산하고, `16:05`엔 봇이 오늘 산 종목 중 빈 것을 채워요(`eod`). 매매엔 안 씀(대시보드 참고 지표). ★ 같은 06:30에 `broker_view.run_daily`가 한투 **증권사별 투자의견(최근 120일)·종목 추정실적(올해·내년)**을 `broker_view.db`에 쌓아요(대장 '얹혀가기' 성적표 재료).
   - 1분마다 `manual_watch_trailing_loop`가 K/D/S 등록 종목의 익절·트레일링·손절선(-15%)·널뛰기(15:10 정리)를 돌리고(알림/매도 → **리나 채널**), 3분마다 잔고를 확인해 HTS에서 이미 판 종목은 자동 해제해요.
   - `09:00~12:00` 3개월수급(`3분` → **산야**), `09:00~15:20` 한투 관심그룹 섹터(`3분` → **산야**) 및 `isee5` 급등(`1분` → **리나 채널**), `10:00~15:15` 본장 테마 순위(`15분`, `daybot` 하락장 섹터 관문), `10:00~15:35` 널뛰기장 최저점 통과 감시(`1분` → **리나 채널**), 거래원 스냅샷(`09:30~15:50` 6회)이 동시에 돌아요.
   - 별도 서비스 `yeongam9-youtube-live`(`07~20시`)는 MTN·매경 60분 청크마다 받아쓰기 10일 내 3회+(12-16~) 언급, 텔레그램방 부각 종목, 장중 가격 낱말 구간 화면 카드를 추출해 **산야**로 쏘고(하루 상한 `$1.0` 도달 시에도 산야 1회 알림), 뒤에서는 D-Bus 세이브 알림 역추적(`save_alerts.py`, 24시간)과 `event_hub`(`06~23시` 30분)가 돌아요.
5. **15:40 ~ 20:30 (장 마감 정리 & 야간 일봉/수급 구축):**
   - `15:40` 투매 비율 계산(`cap_alert_state.json`, `sbot` 안전장치용), `15:45` 외인·기관 잠정 수급, `16:05` 분봉 수집, `16:40` 질 좋은 저PBR 추적(`low_pbr_watch.db`), `18:00~23:50` 단타 국면 턴 알림(**리나 채널**), `18:30` 시장 전체 지수·투자자·선물·금투협(`market_flow`)을 쌓아요.
   - 밤 `20:10~20:30`에는 크론(`collect_daily_data.py`, `backfill_investor.py`)이 전 종목 일봉과 30일 투자자 수급을 채워 다음 날 모든 분석의 밑바탕을 완성해요.
   - ★ 12-29 키움 통합 수급(`kiwoom_flow`, 리나 20:10)은 그날 외국인이 아직 0으로 와서 **다음 거래일 07:00~07:50에 최근 3일 다시 받아 채워요**(0 비율 로그).

---

## 2. 전체 데이터 흐름 지도 (End-to-End Map)

```mermaid
flowchart TB
    %% 외부 소스
    subgraph EXT["🌐 외부 데이터 & 입력"]
        KIS["한국투자 KIS REST/시세<br/>daybot · swing · for_quotes"]
        KW["키움증권 REST + WS<br/>kt00018잔고 · kt10001/10007매도<br/>ka90001/10106테마 · 조건식"]
        YT["YouTube 라이브 (MTN · 매경)<br/>오디오(Whisper) + 화면(Haiku)"]
        MBN["MBN골드 웹 크롤링<br/>뉴스 · 투자전략"]
        WEB["Naver(금융/모바일/뉴스) · Yahoo<br/>KIND 공시 · 한경컨센 · KOFIA(금투협)"]
        DBUS["데스크톱 D-Bus 알림<br/>세이브티커 엿듣기"]
        GCAL["Google Calendar · 기상청 · 대장<br/>Discord 명령 · 섹터 엑셀(.xlsx)"]
    end

    %% 리나 본체 + 크론 + 사이드카
    subgraph LINA["🌸 리나 본체 & 크론 · 사이드카"]
        BOT["lina_bot/lina_bot.py<br/>27개 활성 루프 · 34종 명령/채팅"]
        AUTO["manual_autosell.py<br/>K/D/S 트레일링 · 익절 · 손절선"]
        MORNING["morning_picks.py + 4종 엔진<br/>고무공 · 반도체 · 반작용 · 방패 · 닻"]
        CRON["새벽/야간 크론 (crontab)<br/>일봉 · 투자자 · 마스터 · MTN오디오<br/>유튜브다이제스트 · heartbeat"]
        SIDE["상시 사이드카 서비스<br/>yeongam9-youtube-live (07~20시)<br/>yeongam9-sector (테마흐름)"]
        VIDEO["subprocess 영상판독<br/>mtn_video_capture · mk_cards"]
    end

    %% 저장소
    subgraph DB["💾 리나 핵심 & 위성 저장소"]
        LDB[("three_month_leader_log.db<br/>20개 테이블: 국면·수급·섹터·검색식<br/>manual_watch_log·theme_open_obs")]
        FINDB[("kr_theme_finance.db<br/>일봉 · 종목마스터 · 주달테마")]
        IDBS[("intelligence/*.db (14종)<br/>morning_picks_history · low_pbr_watch<br/>mk_cards · mtn · sector_engine · save_alerts<br/>feature_news · kind · hk · intraday_flow<br/>youtube_picks · ai_momentum · sector_monitor")]
        MW_EV[("money_weather.db : events<br/>달력 이벤트 (event_hub 공급)")]
        STATE["JSON 상태 파일<br/>manual_watch_state.json · morning_picks.json<br/>cap_alert_state.json · fusion_morning.json"]
        ROOT_DB[("account_ledger.db · lina_archive.db<br/>finance.db · us_kr_mapping.db")]
    end

    %% 산야 & 소비자
    subgraph OUT["📤 전달 창구(산야/리나) & 소비자"]
        SANYA["🕊️ 산야 채널 (LINA_SCAN_CHANNEL_ID)<br/>Notifier(route='scan') + SCAN_CHANNEL_ID<br/>아침뉴스·시황·닻·후보·MTN/매경카드<br/>유튜브·3개월수급·섹터감시·Heartbeat경보"]
        LINA_CH["💬 리나 메인 채널 (REPORT_CHANNEL_ID) & DM<br/>!리나등록·자동등록·자동익절·손절·isee5·널뛰기"]
        DAYBOT["⚡ daybot<br/>06:00 후보(고무공·반도체·반작용)<br/>국면 · 섹터관문 · 리나등록 제외"]
        SBOT["🤖 sbot<br/>투매차단(cap_alert) · AI모멘텀 · 유튜브<br/>일봉변동성/거래대금 · 테마가산 · @s제외"]
        KIKI["🦊 키키 (kiki)<br/>국면/외인수급/sector_obs(날씨판)<br/>feature_news · mtn_morning(뉴스판)"]
        WEBUI["📱 대시보드(:5000) & 손님(:5100)<br/>/lina · /picks · /map · /calendar · /feed(산야포함)<br/>손님(hold 제거 후 후보/닻/저PBR/매경카드)"]
    end

    KIS & KW & MBN & WEB & GCAL <--> BOT
    YT --> SIDE & VIDEO
    DBUS --> BOT
    WEB & KIS & KW --> CRON & MORNING & SIDE
    BOT <--> AUTO
    BOT --> MORNING & VIDEO

    BOT & CRON & MORNING & SIDE & VIDEO --> LDB & FINDB & IDBS & STATE & ROOT_DB
    BOT --> MW_EV

    BOT -->|"_sanya() & SCAN_CHANNEL_ID"| SANYA
    CRON & SIDE & VIDEO -->|"Notifier(route='scan')"| SANYA
    BOT --> LINA_CH
    MORNING & LDB & FINDB & STATE --> DAYBOT
    STATE & LDB & FINDB & IDBS --> SBOT
    LDB & FINDB & IDBS & MW_EV --> KIKI
    STATE & IDBS & LDB & FINDB & MW_EV --> WEBUI
    SANYA -.->|"discord_feed가 채널 직접 조회"| WEBUI
```

---

## 3. 리나 · 산야에 연결된 모든 프로그램 목록 & 간단 설명

### 3.1 리나 본체 & `lina_bot/` 직속 모듈
| 파일명 | 역할 | 핵심 설명 |
|---|---|---|
| [lina_bot.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/lina_bot.py) | **리나 본체 (4,533줄)** | 디스코드 봇(`OWNER_DISCORD_ID` 전용), 27개 활성 스케줄러 운영, 34종 명령어·가계부·캘린더·자연어 LLM 응대, 키움·한투 수동 등록/매수(`!리나등록`, `단타`), `_sanya()`/`SCAN_CHANNEL_ID`로 산야 발송. |
| [manual_autosell.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/manual_autosell.py) | **수동등록 자동익절·손절 엔진** | `manual_watch_state.json`을 1분마다 점검해 일반(`+3%` 추적, `+5%` 30% 익절, 고점 `-4%/-3%`), `nul`(익일 `15:10` 정리), 손절선(`-15%` 알림) 실행. `LINA_AUTOSELL=live`면 K/D/S 실제 시장가 매도. ★12-22 프리장(NXT 08:00~08:50) `handle_pre` — 따로 추적·평단 +1%↑만 익절, 키움은 알림만(실거래 확인 전). |
| [kiwoom_auto_register.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/kiwoom_auto_register.py) | **키움 평단 -10% 자동등록기** | `08/10/12/14시` 키움 보유 잔고 중 미등록 & 현재가-평단 `-10%` 이내 종목을 자동 등록 후보로 선별(`456010` 아이씨티케이 제외). |
| [lina_archive.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/lina_archive.py) | **메시지·1분 시세 아카이브** | 리나가 `send_safe_message`로 보낸 메시지와 `isee5` 1분 시세(`quotes_1m`)를 `lina_archive.db`에 저장. |
| [quant_analyzer.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/quant_analyzer.py) | **미국-한국 3단계 융합 추천** | `US_WATCHLIST` 11개 미장 종목 + `us_kr_mapping.db` + `kr_stock_daily_data`(200일선 정배열) 교차 분석 → `07:30` 융합 브리핑 & `!추천종목`. |
| [trend_analyzer.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/trend_analyzer.py) | **중장기 눌림목 추세 분석** | 60일선 우상향·HH/HL·RSI 45~55·거래량 감소를 계산(`!추세`, `candidate_pool` 연동 가능). |
| [swing_analyzer.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/swing_analyzer.py) | **200일선 VCP 스윙 분석** | 리나의 `AI 모멘텀` `_map_themes_to_candidates`에서만 OR 게이트로 사용. |
| [swing_master.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/swing_master.py) | **촉매 종목 캐시 (`catalyst_cache`)** | 미장 `+3%↑` 매핑 + `sector_monitor` 급등 테마를 30분 캐시로 제공(`sbot` `candidate_pool`이 재사용). `07:20` 마스터 리포트는 꺼져 `!마스터`만 작동. |
| [collect_daily_data.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/collect_daily_data.py) | **야간 전 종목 일봉 수집 (크론)** | 평일 `20:10` `kr_theme_stocks` + `kr_stock_master` 일봉·수급을 `kr_stock_daily_data`에 적재. |
| [backfill_investor.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/backfill_investor.py) | **30일 외인·기관 수급 보강 (크론)** | 평일 `20:30` KIS `FHKST01010900`으로 `kr_stock_daily_data` 외인·기관 순매수 업데이트. |
| [update_stock_master.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/update_stock_master.py) | **코스피/코스닥 마스터 갱신 (크론)** | 매주 월요일 `07:50` KIS `.mst.zip`을 받아 `kr_stock_master` 갱신. |

### 3.2 산야 배달 체계 & 산야로 쏘는 연결 프로그램
> **산야의 정체 확인:** `interface/sanya.py`, `bots/sanya.py`, `lina_bot/sanya.py`, `deploy/systemd/yeongam9-sanya.service`는 **모두 존재하지 않아요.** 산야는 별도 봇이 아니라 **리나 봇 토큰(`DISCORD_BOT_TOKEN_N`)으로 `LINA_SCAN_CHANNEL_ID`에 메시지를 보내는 전용 채널**이에요.

| 파일명 | 산야 연결 방식 | 산야로 보내는 내용 & 특징 |
|---|---|---|
| [notifier.py](file:///home/free4tak/k-bot/stock_bot/interface/notifier.py) | **`Notifier(route="scan")`** | `DISCORD_BOT_TOKEN_N` + `LINA_SCAN_CHANNEL_ID`로 Discord REST 전송(1초 간격, 실패 시 2~5회 재시도 후 `logs/notify_failed.log` 백업). |
| [lina_bot.py](file:///home/free4tak/k-bot/stock_bot/lina_bot/lina_bot.py) | **`_sanya()` (`:59-66`) & `SCAN_CHANNEL_ID` (`:106`)** | `_sanya()`는 `mtn_morning_brief.split_msg`로 1,800자 분할 후 `Notifier(route="scan")` 전송(07:00 뉴스·07:20 닻·08:58 시황·09:10 후보). `SCAN_CHANNEL_ID`는 `discord.py`로 직접 전송(3개월수급·한투 섹터 감시). |
| [mtn_morning_brief.py](file:///home/free4tak/k-bot/stock_bot/intelligence/mtn_morning_brief.py) | **`_notify()` (`Notifier route="scan"`, `split_msg`)** | `05:54` 크론. 06:00~07:42 오디오→Whisper→Sonnet 요약(★12-14 1부 시장·2부 국장 재료·언급 종목 + 📅 이번 주 일정 전부, 어색한 고유명사는 `(확인 필요)`, 지시문에 이번 주 요일 달력, max_tokens 16000·effort medium) + `fusion_morning.json` 합본 → **산야**(~07:50, 2통); 07:42~08:11 전문가 전략 → **산야**(~08:20). 다른 스크립트(`mtn_video_capture`, `mk_cards`, `youtube_live_monitor`)도 `_notify`를 빌려 씀. |
| [mtn_video_capture.py](file:///home/free4tak/k-bot/stock_bot/intelligence/mtn_video_capture.py) | **`mb._notify()` 호출** | 리나 `05:58` subprocess. MTN 720p 화면(하단 98px 시세띠 크롭) Haiku 4병렬 판독 → `mtn_screen.db` 저장 → 요약+공급망 표 **산야**(~08:20). |
| [mk_cards.py](file:///home/free4tak/k-bot/stock_bot/intelligence/mk_cards.py) | **`mb._notify()` 호출** | 리나 `07:50` 매경 일발장전(`07:58~08:52`) 추천 카드 + `youtube_live_monitor` 종일 매경/MTN 카드 판독(하루 상한 `$1.0` 초과 시에도 **산야** 1회 알림) → **산야**. |
| [youtube_live_monitor.py](file:///home/free4tak/k-bot/stock_bot/intelligence/youtube_live_monitor.py) · [youtube_stock_monitor.py](file:///home/free4tak/k-bot/stock_bot/intelligence/youtube_stock_monitor.py) | **`Notifier(route="scan")` & `mk_cards.live_job`** | 상시 서비스 `yeongam9-youtube-live`(07~20시). 60분 청크마다 10일내 2회+ 언급·텔레그램방 부각 코너·장중 추천 카드를 **산야**로 전송. |
| [youtube_daily_digest.py](file:///home/free4tak/k-bot/stock_bot/intelligence/youtube_daily_digest.py) | **`Notifier(route="scan")`** | 매일 `06:00` 크론. 25일 경과분 아카이브 후 최근 24시간 픽 중 21일내 3회+(12-16~, 🔥=5회+) 언급 종목을 **산야**로 전송. |
| [discord_feed.py](file:///home/free4tak/k-bot/stock_bot/interface/discord_feed.py) | **산야 채널 읽기(`:84-88`)** | 대시보드 `/feed`가 `LINA_SCAN_CHANNEL_ID` 최근 100건을 `DISCORD_BOT_TOKEN_N`으로 직접 읽어 `🔎 산야` 탭에 시간순 통합 표시(20초 캐시). |
| [heartbeat.sh](file:///home/free4tak/k-bot/stock_bot/deploy/heartbeat.sh) | **외부 Healthchecks.io → 산야** | `sbot daybot kiki lina` 생존 핑 실패/무응답 시 외부 Healthchecks.io가 대장 메일과 **산야 디스코드**로 경보(`CHANGELOG_KO.md:32`). |

### 3.3 리나가 굴리는 후보 · 분석 · 감시 · 장부 엔진 (`intelligence/`)
| 분류 | 파일명 | 핵심 설명 |
|---|---|---|
| **아침 후보 4종 & 히트맵** | [morning_picks.py](file:///home/free4tak/k-bot/stock_bot/intelligence/morning_picks.py) | `06:00`(`rubber·semi·counter·anchor`) + `09:10`(`shield`) 통합 생성 → `morning_picks.json` + `morning_picks_history.db`(5일 신규 💎 표시) + 산야 발송. |
| | [rubber_ball.py](file:///home/free4tak/k-bot/stock_bot/intelligence/rubber_ball.py) | 한투 관심그룹 중 3개월 주도 유지 & 1개월 고점 `-15%↓` + 6개월 되돌림 성격 + 재료🔥(`!고무공`). |
| | [semi_pick.py](file:///home/free4tak/k-bot/stock_bot/intelligence/semi_pick.py) · [counter_pick.py](file:///home/free4tak/k-bot/stock_bot/intelligence/counter_pick.py) | 김태성 기준(6개월 고점 `-50%↓` & 올해 영업이익 증가): `semi_pick`은 `'반도체_'` 그룹(`!반도체`), `counter_pick`은 비AI 분야(`!반작용`). 네이버 재무·수정주가 고점 캐시 공유. |
| | [kr_heatmap.py](file:///home/free4tak/k-bot/stock_bot/intelligence/kr_heatmap.py) | 한투 관심그룹 30분 캐시(`kr_heatmap_groups.json`) + 네이버 실시간 시세(프리장 NXT 포함) → `방패_` 계산 및 `/map`. |
| | [us_pairs.py](file:///home/free4tak/k-bot/stock_bot/intelligence/us_pairs.py) | 관심그룹 미국 짝꿍(`PAIRS` 28개, `RELIABLE` 8개) + 미국 닻 `STOCK_ANCHORS` 9개(`07:20` 산야 알림 & `!닻` & `06:00` 후보). |
| **장중 · 장후 감시** | [three_month_leader.py](file:///home/free4tak/k-bot/stock_bot/intelligence/three_month_leader.py) · [sector_watch.py](file:///home/free4tak/k-bot/stock_bot/intelligence/sector_watch.py) · [spike_watch.py](file:///home/free4tak/k-bot/stock_bot/intelligence/spike_watch.py) | `09:00~12:00` 3개월수급(3분→산야), `09:00~15:20` 한투 관심그룹 섹터 랭킹/대장주(3분→산야), `isee5` 5종목 급등(1분→리나). |
| | [neolttwigi.py](file:///home/free4tak/k-bot/stock_bot/intelligence/neolttwigi.py) · [capitulation_alert.py](file:///home/free4tak/k-bot/stock_bot/intelligence/capitulation_alert.py) | 장중 널뛰기장(국면 `<35%` & 코스피 `-3%↓` 최저점 통과/종가 최저점 알림) & `15:40` 투매 신저가 40%+ 판정(`cap_alert_state.json`). |
| | [low_pbr_watch.py](file:///home/free4tak/k-bot/stock_bot/intelligence/low_pbr_watch.py) · [theme_open_obs.py](file:///home/free4tak/k-bot/stock_bot/intelligence/theme_open_obs.py) | `16:40` 저PBR(<0.8, 3년 흑자, 시총 3천억↑) 추적(`low_pbr_watch.db`) & `10:00~15:15` 15분 테마 순위(`theme_open_obs`→데이봇 관문). |
| | [intraday_flow.py](file:///home/free4tak/k-bot/stock_bot/intelligence/intraday_flow.py) · [market_flow.py](file:///home/free4tak/k-bot/stock_bot/intelligence/market_flow.py) · [signal_minute_collect.py](file:///home/free4tak/k-bot/stock_bot/intelligence/signal_minute_collect.py) | 장중 거래원(6회)·잠정수급(`15:45`), 장후 분봉(`16:05`), `18:30` 지수·투자자·선물·금투협(`market_flow`). |
| **장부 · 공시 · 세이브 · 달력** | [sector_engine.py](file:///home/free4tak/k-bot/stock_bot/intelligence/sector_engine.py) · [infostock_themes.py](file:///home/free4tak/k-bot/stock_bot/intelligence/infostock_themes.py) | 종목→섹터·위치 장부(`sector_engine.db`). 자동 5개 출처 + 인포스탁(`ka10106/ka10107`) + `!분류`/`!정리표` 엑셀 수동 반영. |
| | [event_hub.py](file:///home/free4tak/k-bot/stock_bot/intelligence/event_hub.py) · [save_alerts.py](file:///home/free4tak/k-bot/stock_bot/intelligence/save_alerts.py) | `06~23시` 30분마다 세이브티커 PDF/MTN/규칙 달력을 `money_weather.db:events`에 적재(★12-14 같은 날 비슷한 일정은 새로 안 넣고 빈 칸만 채움 — `_find_same`, ★12-15 같은 시각 + 이름 포함도 같은 일정; 월요일 주간 일정은 대장 캡처를 누리가 넣음; ★12-14 MTN 추출은 받아쓰기 2만 자씩 나눠 여러 번·이번 주 일정 코너 전부·날짜 추측 금지·날짜 없는 같은 일정은 버림); 24시간 D-Bus 세이브 알림 엿듣기→네이버/구글뉴스 역추적(`save_alerts.db`). |
| | [feature_news.py](file:///home/free4tak/k-bot/stock_bot/intelligence/feature_news.py) · [hk_consensus.py](file:///home/free4tak/k-bot/stock_bot/intelligence/hk_consensus.py) · [kind_disclosure.py](file:///home/free4tak/k-bot/stock_bot/intelligence/kind_disclosure.py) | `08:00~18:30` 30분마다 네이버 특징주, 한경 컨센서스, KIND 공시(자사주 등) 동시 수집. |
| | [news_ledger.py](file:///home/free4tak/k-bot/stock_bot/intelligence/news_ledger.py) ★12-12 | `kis_news_loop` **매일 24시간 10분마다** 한투 '뉴스 제목'(FHKST01011800 — 인포스탁 증시요약·종목별 특징 기사·언론·공시, 기사마다 종목 코드) → `news_ledger.db:kis_news`. 한투가 최근 2,000건만 보여 줘서 자주, 이미 받은 기사 만나면 멈춤. 대장 수기 특징주 엑셀(2019~2025)도 `manual_feature`에. 매매 안 함. |
| | [ai_momentum_db.py](file:///home/free4tak/k-bot/stock_bot/intelligence/ai_momentum_db.py) · [sector_monitor.py](file:///home/free4tak/k-bot/stock_bot/intelligence/sector_monitor.py) | `08:55`/`14:35` AI 모멘텀 픽 저장 DB & 상시 서비스 `yeongam9-sector`(키움 테마+체결강도 → `sector_monitor.db`). |

### 3.4 공용 뼈대 · 인프라 · 소비자 · 이관 잔재
- **공용 뼈대 (`core/`):** [trade_accounts.py](file:///home/free4tak/k-bot/stock_bot/core/trade_accounts.py) (`K`/`D`/`S` 계좌 정의), [kiwoom_api.py](file:///home/free4tak/k-bot/stock_bot/core/kiwoom_api.py) (토큰 프로세스 공유·WS 조건식/관심그룹·`kt00018` 잔고·현금/신용 매도), [kis_api.py](file:///home/free4tak/k-bot/stock_bot/core/kis_api.py) (`/dev/shm` 공유 락), [market_regime.py](file:///home/free4tak/k-bot/stock_bot/core/market_regime.py) (20일선 상회 비율 국면), [account_ledger.py](file:///home/free4tak/k-bot/stock_bot/core/account_ledger.py) (실체결/주문 원장).
- **서비스 & 생존 감시:** [yeongam9-lina.service](file:///home/free4tak/k-bot/stock_bot/deploy/systemd/yeongam9-lina.service) (`Restart=on-failure`, `RestartSec=30`), [yeongam9-youtube-live.service](file:///home/free4tak/k-bot/stock_bot/deploy/systemd/yeongam9-youtube-live.service), [yeongam9-sector.service](file:///home/free4tak/k-bot/stock_bot/deploy/systemd/yeongam9-sector.service). 리나는 `bot.sh watchdog`이나 `kiki_system.WATCHDOG_BOTS` 대상에 없고, [heartbeat.sh](file:///home/free4tak/k-bot/stock_bot/deploy/heartbeat.sh)의 4대 서비스 체크(`sbot daybot kiki lina`)로만 생존 핑 감시.
- **소비자:**
  - **`daybot`:** `morning_picks.json`(단기 스윙 후보), `manual_watch_state.json`(매수 제외), `market_regime`/`market_index`/`theme_open_obs`(`sector_gate` 하락장 관문), `kr_theme_finance.db`.
  - **`sbot`:** `cap_alert_state.json`(전날 투매 시 전면 중단), `manual_watch_state.json`(`@s` 제외), `market_regime`, `ai_momentum_picks.db`, `youtube_picks.db`, `kr_theme_finance.db`, `swing_master` 촉매, `sector_monitor.db` 가산점.
  - **`kiki`:** `three_month_leader_log.db`(`market_regime`, `market_investor`, `market_index`, `sector_obs`), `feature_news.db`, `mtn_morning.db`, `money_weather.db:events`(리나 `event_hub` 공급).
  - **대시보드 & 손님 화면:** [dashboard.py](file:///home/free4tak/k-bot/stock_bot/interface/dashboard.py) (`/lina`→[lina_watch_view.py](file:///home/free4tak/k-bot/stock_bot/interface/lina_watch_view.py), `/picks`, `/map`, `/feed`, `/api/anchor_live`, `/api/lowpbr_live`, `/api/mk_cards`) & [guest_dashboard.py](file:///home/free4tak/k-bot/stock_bot/interface/guest_dashboard.py) (`:5100`, `hold` 제거 후 공유).
- **꺼짐 · 이관 · 은퇴:** 12-06 키키 이관 4종(`kis_health_loop`, `api_error_watchdog`, `risk_watch_loop`, `evening_report_loop`), 12-05 대정리 중단 5종(`07:20 마스터`, `09:35 쏠림`, `16:00 모멘텀 체크인`, `주도주검색식3`, `단타000`+종속된 `090930타점`), 10-08 `kiwoom_pool_scan_loop`, 07-25 `생쇼` 루프, `day_trade_scout.py` 크론 주석, `sbo2_trades.db`.

---

## 4. 사용 DB · 테이블 · JSON · 파일 완전 해부

### 4.1 리나의 양대 심장 DB (`three_month_leader_log.db` & `kr_theme_finance.db`)

#### (1) `lina_bot/three_month_leader_log.db` (총 20개 테이블)
| 분류 | 테이블명 | 핵심 컬럼 | 쓰는 주체 / 읽는 주체 |
|---|---|---|---|
| **국면 · 수동로그** | `market_regime` | `date(PK), breadth, n` | **W:** `market_regime.latest()`(리나/키키/데이봇) / **R:** `sbot`, `daybot`, `weather_board`, `neolttwigi`, `evening_report` |
| | `market_regime_rows` | `date(PK), rows, sig` | **W/R:** `market_regime` 일일 계산 캐시 |
| | `manual_watch_log` | `ts, event, code, name, entry_price, sell_price, profit_rate, peak_price, registered_at` | **W:** `lina_bot`, `lina_watch_view` (`/lina` 액션) |
| **장중 관측** | `tml_obs` | `date, time, code, name, price, chg, value, vol_ratio, disparity, strength, passed, others_ok, fails` | **W:** `three_month_leader_watch` / **R:** `lina_bot` 중복 알림 방지 |
| | `sector_obs` | `date, time, grp, rank, avg_chg, up_ratio, value, leader, leader_chg, second, second_chg` | **W:** `sector_watch_loop` / **R:** 키키 `sector_weather` |
| | `sector_alerts` | `date, time, code, name, grp, role, chg, is_new` | **W:** `sector_watch` (+3% 돌파/신규 1·2등주) |
| | `theme_open_obs` | `date, time, rank, theme, avg_chg, up_ratio, n, leader, leader_chg` (`PK: date, time, theme`) | **W:** `theme_obs_loop` (10:00~15:15) / **R:** `daybot`(`sector_gate`), `rubber_ball` |
| | `theme_pre_top` | `date, time, theme_rank, theme, stock_rank, code, name, chg, value, price` | **W:** `theme_open_obs` / **R:** `rubber_ball` |
| **시장 흐름 (`market_flow`)** | `market_index` | `date, idx, open, high, low, close, chg` | **W:** `market_flow`(18:30) / **R:** `weather_board`, `daybot` 거래일 계산 |
| | `market_investor` | `date, market, personal, foreign_, institution` | **W:** `market_flow` / **R:** `weather_board`(외인 현물/선물), `market_flow.morning_line` |
| | `market_program` | `date, market, arb, nonarb, total` | **W:** `market_flow` |
| | `market_updown` | `date, market, upper, rise, lower_, fall, steady` | **W:** `market_flow` / **R:** `capitulation_alert` 참고 |
| | `market_futures`, `market_raw`, `kofia_funds`, `kofia_credit` | 선물/베이시스, 원천JSON, 예탁금/미수/반대매매, 신용잔고/공매도 | **W:** `market_flow`(18:30) / **R:** `market_flow.morning_line` |
| **은퇴/타봇 로그** | `leader_obs`, `danta_obs`, `obs0909`, `kiwoom_cond_log` | 과거 검색식 3종 관측(`12-05` 중단) + `daybot` 키움 조건식 로그 | **W:** `daybot_db`(`kiwoom_cond_log`) / **R:** `daybot_db.python_scan_hits` |

#### (2) `lina_bot/kr_theme_finance.db` (총 3개 테이블)
- `kr_stock_daily_data`: `date, stock_name` (`UNIQUE`), `open_price, high_price, low_price, close_price, volume, trade_value, foreign_net_buy, institution_net_buy, updated_at` (**W:** `collect_daily_data`, `backfill_investor` / **R:** `market_regime`, `quant_analyzer`, `sbot`, `daybot`, `dashboard`)
- `kr_stock_master`: `code(PK), name, market, updated_at` (**W:** `update_stock_master` / **R:** `candidate_pool`, `low_pbr_watch`, `sector_engine`, `weather_ai`, `mk_cards`)
- `kr_theme_stocks`: `stock_name` (`종목명KOSPI 005930` 형식), `theme_name` (**R:** `!테마`, `collect_daily_data`, `sector_engine`)

### 4.2 리나 본체 전용 DB & `intelligence/` 위성 DB
| DB 파일 | 테이블 & 역할 | 주요 R/W 주체 |
|---|---|---|
| `lina_bot/lina_archive.db` | `messages`(리나 채널 전송 이력), `quotes_1m`(`isee5` 1분봉) | **W:** `lina_bot` |
| `lina_bot/finance.db` | `finance_ledger(id, date, type, item, amount)` | **R/W:** `lina_bot` 개인 가계부 |
| `lina_bot/us_kr_mapping.db` | `us_kr_mapping(id, us_ticker, us_name, kr_name, reason, is_static, updated_at)` | **R/W:** `lina_bot` (`!맵핑`, `quant_analyzer`) |
| ~~`lina_bot/sbo2_trades.db`~~ → 보관 폴더(12-13) | `sbo2_candidates` (09-28 중단, 보관용) | **R:** `backtest/buy_feature_analysis`(`core/retired.hist`) |
| `intelligence/morning_picks_history.db` | `picks(date PK, rubber_n, semi_good, ..., shield_avg, ai_avg, data)` | **W:** `morning_picks` / **R:** `morning_picks.mark_new` |
| `intelligence/low_pbr_watch.db` | `picks(week, code, name, pbr, mcap_eok, op)`, `daily(date, code, close, pbr)`, `returns(acptno PK, ...)` | **W:** `low_pbr_watch` (`16:40`) / **R:** `dashboard:/api/lowpbr_live`, `!저PBR` |
| `intelligence/mk_cards.db` | `cards(date, channel, stock, code, kind, buy, target, stop, expert, first_seen, last_seen, frames, raw, created_at)` | **W:** `mk_cards` (`07:50`+종일) / **R:** `/picks`, `/api/mk_cards`, `guest_dashboard` |
| `intelligence/mtn_morning.db` | `mtn_morning(date PK, featured, summary)`, `event_theme(date PK, theme, why)` | **W:** `mtn_morning_brief` (`05:54`) / **R:** 키키 `news_weather`, `daybot`(`event_sector`) |
| `intelligence/mtn_screen.db` | `screens(date, file, kind, title, theme_table, items, caption)`, `theme_lists(...)` | **W:** `mtn_video_capture` (`05:58`) |
| `intelligence/sector_engine.db` | `placement`, `seen`, `infostock_theme`, `infostock_member` | **R/W:** `sector_engine`, `infostock_themes`, `!분류`/`!미분류`/`!정리표` |
| `intelligence/save_alerts.db` | `alerts`, `sources`, `alert_stocks` | **W:** `save_alerts` / **R:** `daily_news_report` (`kind='뉴스'` → 산야) |
| `intelligence/kind_disclosure.db` | `disc(acptno PK, ...)`, `detail`(자사주 상세) | **W:** `feature_news_loop` / **R:** `daybot` 자사주, `low_pbr_watch` |
| `intelligence/feature_news.db` · `hk_consensus.db` | `news(link PK, ...)`, `reports(report_idx PK, ...)` | **W:** `feature_news_loop` / **R:** 키키 `news_weather`, `rubber_ball` |
| `intelligence/intraday_flow.db` | `flow`, `kflow`, `broker`, `day` | **W:** `intraday_flow_loop`, `broker_loop` |
| `intelligence/youtube_picks.db` | `youtube_picks`, `youtube_picks_archive`(25일 경과), `telegram_buzz` | **W:** `yeongam9-youtube-live`, `youtube_daily_digest` / **R:** `sbot`(`candidate_pool`) |
| `intelligence/ai_momentum_picks.db` | `momentum_picks` | **W:** `daily_momentum_am/pm` / **R:** `sbot`(`candidate_pool`), `!모멘텀` |
| `intelligence/sector_monitor.db` | `sector_flow`, `stock_momentum` | **W:** `yeongam9-sector` / **R:** `sbot`, `daybot`, `swing_master` *(참고: `dashboard.py:47` 경로 이슈는 7번 참고)* |
| `intelligence/market_concentration.db` | `concentration_snapshot`, `market_context_summary` | **W:** `crontab` / **R:** `lina_bot` 모멘텀 스캐너(`12-05` 중단 여부 불일치 — 7번 참고) |
| `intelligence/money_weather.db` (`events` 외) | `events`(확장 컬럼 `recurrence, sectors, origin, detail, stars, reaction`) | **W:** 리나 `event_hub_loop` / **R:** 리나 `08:58`(→산야), 키키 `weather_ai`, `dashboard:/calendar` |
| 루트 `account_ledger.db` · `master_trades.db` | `fills`, `orders` / `master_trades` | **W:** `account_ledger_sync_loop`, `manual_autosell` / **R:** 키키 `evening_report` |

### 4.3 JSON · 설정 · 환경변수 · 로그 파일
- [manual_watch_state.json](file:///home/free4tak/k-bot/stock_bot/lina_bot/manual_watch_state.json): 등록 키(`코드` | `코드@d` | `코드@s`), `name, entry_price, peak_price, account, code, last_alert_peak, stage, qty, qty0, registered_at, mode?, nul?, src?, stop_alert, stop_alert_day?, gone_n?, warned_no_qty?`. (`_state_lock` 아래에서 최신 파일 재읽기 후 변경분만 병합해 경합 방지)
- [morning_picks.json](file:///home/free4tak/k-bot/stock_bot/intelligence/morning_picks.json): `date, at, pre_at, shield_at, rubber, semi, counter, anchor, shield, *_err`.
- `lina_bot/cap_alert_state.json` (신저가 40%+ 투매 상태), `lina_bot/catalyst_cache.json` (30분 촉매 캐시), `intelligence/fusion_morning.json` (07:30 융합→MTN 합본 전달), `intelligence/kr_heatmap_groups.json` (30분 관심그룹 캐시), `intelligence/semi_pick_fin.json` (v2)·`semi_pick_high.json` (재무·고점 캐시), `intelligence/anchor_pairs.json` (주간 통계 동반), `intelligence/event_hub_state.json`, `intelligence/youtube_monitor_state.json`, `lina_bot/token.json` (구글 캘린더), `~/다운로드/섹터분류_검토_*.xlsx`.
- **산야 환경변수 & 로그:** `.env` 내 `DISCORD_BOT_TOKEN_N`(리나/산야 공용 토큰) + `LINA_SCAN_CHANNEL_ID`(산야 채널 ID). 실패 백업 `logs/notify_failed.log`, 방송/카드 로그 `logs/mtn_video/daily.log`, `logs/yt_av_test/mk_cards_YYYYMMDD.log`, `logs/youtube_live_monitor.log`, `logs/youtube_live/`(60일 보관).

---

## 5. 외부 데이터 & API 통신 목록

| 외부 대상 | 프로토콜 / 방식 | 담당 모듈 & 용도 |
|---|---|---|
| **Discord (리나/검색식/산야 3채널)** | `discord.Client` + `Notifier(route='scan')` + `discord_feed` | 리나 채널(`REPORT_CHANNEL_ID`), 산야 채널(`LINA_SCAN_CHANNEL_ID` ← `_sanya`, `SCAN_CHANNEL_ID`, `Notifier`), 대시보드 `/feed` 읽기. |
| **Anthropic Claude (`claude-sonnet-5`)** | `Anthropic` API (`extract_claude_text` → `ai_usage`) | `_call_llm`(아침뉴스·융합브리핑·모멘텀·대화), `mtn_morning_brief`, `event_hub` 이벤트 파싱. |
| **Anthropic Claude (`claude-haiku-5-5`)** + **Whisper GPU** | Anthropic API + 로컬 GPU Whisper | `mtn_video_capture`, `mk_cards`(일발장전/종일 카드), `youtube_live_monitor`(음성 받아쓰기 + 종목 추출). |
| **한국투자증권 REST (`KisAPI`)** | HTTPS + `/dev/shm` 공유 락 | `daybot`/`swing` 계좌 잔고·매도(`manual_autosell`, `account_ledger`), `for_quotes` 시세(`spike_watch`, `sector_watch`, `lina_watch_view`, `anchor_live`, `lowpbr_live`), 일봉/투자자(`collect_daily_data`, `backfill_investor`), 마스터 `.mst.zip`. |
| **키움증권 REST + WebSocket** | `api.kiwoom.com` (`_SHARED_TOKEN`) + WS | `kt00018` 잔고, `kt10001`/`kt10007` 현금/신용 시장가 매도, `ka90001`/`ka90002`/`ka10106`/`ka10107` 테마(`sector_monitor`, `infostock`), `ka10008`/`ka10064`/`ka10040` 수급/차트, WS 조건식·관심그룹. |
| **YouTube (`yt-dlp` / 스트림)** | `live_record.py` / `yt_av_test` / `ffmpeg` | `mtn_video_capture`(`05:58`), `mk_cards`(`07:50`), `yeongam9-youtube-live`(07~20시 MTN·매경). |
| **MBN골드 웹** | `curl_cffi.AsyncSession` 로그인 크롤링 | `/mg/news/`(아침뉴스 폴백) · `/mg/strategy/`(`08:58` 장전시황 → 산야). |
| **Naver (금융·모바일API·뉴스API)** | HTTPS 스크래핑 & OpenAPI | `kiwoom_auto_register`, `neolttwigi`(코스피 저가), `kr_heatmap`(NXT 포함 현재가), `semi_pick`/`counter_pick`/`low_pbr_watch`(재무·수정주가 고점), `feature_news`, `save_alerts`(원문 역추적). |
| **KIND · 한경 컨센서스 · KOFIA** | HTTPS 크롤링/스크래핑 | `kind_disclosure`(공시/자사주/주주환원), `hk_consensus`, `market_flow`(금투협 예탁금·신용). |
| **Yahoo Finance · Google News RSS** | HTTPS | `daily_morning_report`(`US_WATCHLIST`), `us_pairs`, `save_alerts` 원문 보조 검색. |
| **Google Calendar · 기상청 · D-Bus · Healthchecks.io** | OAuth `token.json`, `apihub.kma.go.kr`, `unix:path=/run/user/1000/bus`, `HC_PING_URL` | `!일정추가`/조회, 도포면(`nx=57, ny=74`) 날씨, 세이브티커 알림 수신, 장애 시 산야 경보 연동. |

---

## 6. 리나 · 산야 내부 동작 해부

### 6.1 리나 · 산야 하루 통합 시간표 (KST)
| 시각 / 주기 | 구분 | 담당 | 내용 | 출력 / 소비자 |
|---|---|---|---|---|
| **05:54** | 크론 | `mtn_morning_brief.py` | MTN 아침 오디오 받아쓰기 + `07:30` 융합 합본 | **산야** + `mtn_morning.db` |
| **05:58 ~ 06:05** | 리나 루프 | `mtn_video_daily_loop` | MTN 아침 화면 720p 캡처·해독 | **산야** + `mtn_screen.db` |
| **06:00** | 크론+리나 | `youtube_daily_digest` / `morning_picks` | 유튜브 다빈도 리포트 / `고무공·반도체·반작용·닻` 사전계산 | **산야** / `morning_picks.json` |
| **07:00 / 07:20 / 07:30** | 리나 루프 | `news` / `us_anchor` / `morning` | 아침뉴스 / 미국 닻 ±5%↑ / 융합 브리핑 | **산야** / `fusion_morning.json` |
| **07:50 ~ 07:57** | 리나 루프 | `mk_cards_daily_loop` | 매경 일발장전(`07:58~08:52`) 녹화·카드 추출 | **산야** + `mk_cards.db` |
| **07:50 (월)** | 크론 | `update_stock_master.py` | 코스피/코스닥 전 종목 마스터 갱신 | `kr_stock_master` |
| **07:00~20:00 (60분 청크)** | 상시 서비스 | `yeongam9-youtube-live` | 받아쓰기 3회+·텔레그램방·장중 카드(상한 `$1.0`) | **산야** + `youtube_picks/mk_cards` |
| **08:00 ~ 19:50 (1분)** | 리나 루프 | `manual_watch_trailing` | K/D/S 자동익절·트레일링·손절선·3분 잔고정리 | **리나 채널** + 실매도(`live`) |
| **08/10/12/14시** | 리나 루프 | `kiwoom_auto_register` | 키움 평단 -10% 안 미등록 종목 자동 등록 | **리나 채널** + `manual_watch_state` |
| **08:00~18:30 (30분)** | 리나 루프 | `feature_news_loop` | 특징주 · 한경 컨센서스 · KIND 공시 수집 | `feature_news/hk/kind.db` |
| **08:00~20:40 (20분)** | 리나 루프 | `account_ledger_sync` | 데이봇·스윙 실체결 원장 동기화 | `account_ledger.db` |
| **08:55 / 14:35** | 리나 루프 | `daily_momentum_am/pm` | AI 모멘텀 픽 생성 (`MOMENTUM_DM=False`) | `ai_momentum_picks.db`(`sbot`) |
| **08:58** | 리나 루프 | `daily_strategy_report` | MBN 투자전략 + 키키 최종 날씨판 + 오늘 일정 | **산야** |
| **06:30** ★12-15 | 리나 루프 | `fair_value_loop` | 💎 적정주가 3눈금 아침 계산(16:05 봇 매수 보충) | `fair_value.db` → 대시보드 |
| **09:10** | 리나 루프 | `morning_picks_loop` | `방패_` 더해 오늘의 후보 최종 확정 | **산야** + `morning_picks.json` |
| **09:00~12:00 (3분)** | 리나 루프 | `three_month_leader_watch` | 3개월수급 당일 주도주 스캔 | **산야**(`SCAN_CHANNEL_ID`) + `tml_obs` |
| **09:00~15:20 (1분/3분)** | 리나+서비스 | `spike` / `sector_watch` / `sector_monitor` | `isee5` 급등(1분→리나) / 한투 섹터(3분→**산야**) / 키움 테마 | 리나/**산야** + DB |
| **10:00~15:15 (15분)** | 리나 루프 | `theme_obs_loop` | 본장 테마 순위 기록 | `theme_open_obs`(`daybot` 관문) |
| **10:00~15:35 (1분)** | 리나 루프 | `neolttwigi_loop` | 국면 `<35%` & 코스피 `-3%↓` 최저점 통과/종가 알림 | **리나 채널** |
| **09:30~15:50 (6회) & 15:45** | 리나 루프 | `broker_loop` & `intraday_flow` | 외국계 거래원 스냅샷 & 잠정 수급 수집 | `intraday_flow.db` |
| **15:40** | 리나 루프 | `capitulation_alert` | 신저가 40%+ 투매 판정 (알림 없음) | `cap_alert_state.json`(`sbot`) |
| **16:05 / 16:40 / 18:30** | 리나 루프 | `signal_minute` / `low_pbr` / `market_flow` | 분봉 / 저PBR 추적 / 지수·투자자·금투협 | `intraday/low_pbr/leader_log` |
| **18:00~23:50 (10분)** | 리나 루프 | `scalp_regime_turn` | 국면 `≥35%` 회복 시 단타 등록 정리 알림 | **리나 채널** |
| **15:45** ★01-02 | 리나 | `ls_theme_cmp.compare` | 🔌 섹터 테마 키움 ↔ LS 대조 한 줄(상위 10·3 겹침, 키움 1위가 LS 상위 5 안) — 1-16 무렵 LS 이관 판정 | `intelligence/ls_theme.db` cmp_day |
| **18:00** ★01-02 | 리나 | `ls_flow.run_daily` + `compare` | 🔌 LS 통합 수급 병행(t1717 U, 약 1,300종목) · 직전 거래일 키움 대조 한 줄 — 20:10 이관 전 2주 | `intelligence/ls_flow.db` |
| **18:30** ★01-02 | 리나 | `ls_market_flow.run` + `compare` | 🔌 LS 시장 투자자 수급 K·N·U 병행 + 네이버(KRX만) 대조·NXT 몫 | `intelligence/ls_market_flow.db` |
| **21:05** ★01-02 | 리나 | `hold_overheat.run` | 🔥 보유 과열 경보 — 리나 등록 종목 그날 종가로 과열 🟠2·🔴3단계면 '분할 익절·트레일링 바짝 고려' 리나 채널(자동 매도 X) | `intelligence/hold_overheat.db` |
| **20:10 / 20:30** | 크론 | `collect_daily` / `backfill` | 전 종목 일봉 & 30일 외인·기관 수급 갱신 | `kr_theme_finance.db` |
| **20:25** ★12-31 | 리나 | `ls_minute.run` | ⏱️ 매수 타점 1분봉 — 터널(실제·👻그림자)·신호·당일 부각 종목 LS 1분봉(거래량 포함), 신호 날+2거래일, 휴장 건너뜀 | M.2 `/mnt/old/data/minute/ls_minute_1m.db` |
| **20:45** | 리나(`fair_value_loop`) | `buy_tunnel.fill_follow` | 🚇 매수 터널 판정 뒤 성적 채점(당일·D+1·D+5·D+10, 일봉 수집 뒤) — 12-28~ | `intelligence/buy_tunnel.db:follow` |
| **21:00** | 리나(`fair_value_loop`) | `theme_daily.save` | 📒 ★12-25 2차 ⑤-가 **테마 장부 v1** — 키움 테마 139개 × 일봉으로 하루 한 줄(대표 이름·등락·오른 수·대금·대장주·특징주·이유), 강 15·약 5 (16:00 저녁 성적표엔 키움 장중 상위 10줄) | `intelligence/theme_ledger.db:theme_daily` |
| **06~23시(30분) / 24h** | 리나 루프 | `event_hub` / `save_alerts` | 달력 이벤트 & `sector_engine` / D-Bus 세이브 역추적 | `events` / `save_alerts.db` |

### 6.2 `!리나등록` · `단타` 수동매매 추적 & 자동 익절 흐름도

```mermaid
flowchart TD
    CMD["대장 입력 / 자동등록 / 대시보드 /lina<br/>!리나등록 · 단타 · kiwoom_auto_register"] --> ACCT{"계좌 구분<br/>trade_accounts.py"}
    ACCT -->|"K (키움)"| KEY_K["키: '코드' (매수 없음, 보유 확인)"]
    ACCT -->|"D (데이봇) / S (스윙)"| CHK_BOT{"daybot 보유 중?"}
    CHK_BOT -->|"예 (D 계좌)"| BLK["등록/매수 차단 (이중매도 방지)"]
    CHK_BOT -->|"아니오"| BUY_OR_REG{"단타 신규 매수?"}
    BUY_OR_REG -->|"단타 미보유+금액/수량"| BUY["한투 시장가+1호가 매수<br/>(정규장 & 국면<35% 가드)<br/>→ 60초 체결확인"]
    BUY_OR_REG -->|"이미 보유 / !리나등록"| REG["manual_watch_state.json 저장<br/>+ manual_watch_log ('register')"]
    KEY_K --> REG
    BUY --> REG

    REG --> LOOP["manual_watch_trailing_loop (1분 주기, 08:00~19:50)"]
    LOOP -->|"매 3분(minute%3==1) 잔고 대조"| SYNC{"실제 잔고에 없나?"}
    SYNC -->|"2회 연속 미보유 (등록 5분↑)<br/>단, 키움 급감 시 응답오류 의심 스킵"| AUTO_DEL["자동 등록 해제 + log"]
    SYNC -->|"수량 다름 (12-22~)"| QSYNC["sync_to_holdings: 등록 수량=잔고<br/>더 사서 평단 바뀌면 고점·단계 지우고 새 평단 +3%부터(12-23 서연이화)"]
    SYNC -->|"보유 중 & 정규장(09:00~15:20)"| AUTO["manual_autosell.handle()"]
    SYNC -->|"보유 중 & 프리장(08:00~08:50, 12-22~)"| PRE["manual_autosell.handle_pre()<br/>NXT 가격으로 따로(pre_peak) · 평단 +1%↑만 익절(손절 X)<br/>+5% 30% → 고점 -3% · NXT 없는 종목 건너뜀<br/>K = NXT 지정가 실매도(12-23 LINA_PRE_KIWOOM=live) · 3초 뒤 체결 확인, 팔린 만큼만 반영 / D·S = NXT 지정가 -2호가<br/>09:00 pre_* 지우고 정규장 새로"]

    AUTO --> STOP["손절선 도달 (평단 -15%, 하루 1회 DM 알림만)"]
    AUTO --> NUL{"널(nul) 종목 & 익일 15:10?"}
    NUL -->|"예"| SELL_ALL["전량 시장가 매도 (live) / 알림"]
    NUL -->|"아니오"| TRAIL["일반 익절 규칙:<br/>+3%부터 추적 → 고점 -4% 전량<br/>+5% 도달 시 30% 익절 → 나머지 고점 -3%<br/>(첫 가격 이미 +5%↑면 즉시 30% 익절)"]
    TRAIL -->|"매도 수량 = min(등록qty, 가용qty)"| FCHK{"K: 팔기 직전 체결 확인(kt00007, 12-23~)<br/>추적 시작(track_since) 뒤 매수 체결?"}
    FCHK -->|"있음"| RESET["🛑 매도 안 함 → 잔고 수량·평단으로 새로(+3%부터)"]
    FCHK -->|"없음 / 조회 실패 / 한투"| EXEC{"K(키움) vs D/S(한투)"}
    EXEC -->|"K"| KW_SELL["융자분 kt10007 / 현금분 kt10001<br/>(KRX 실패 시 SOR 재시도)"]
    EXEC -->|"D / S"| KIS_SELL["KisAPI 시장가 매도 + account_ledger 기록"]
```

### 6.3 아침 후보(`morning_picks`) → 소비자 배분 흐름도

```mermaid
flowchart LR
    T6["06:00 사전 계산 (전일 종가·재무)"] --> RB["🏀 rubber_ball<br/>3개월 주도 & 1개월고점 -15%↓"]
    T6 --> SM["🔬 semi_pick<br/>반도체_ 6개월 -50%↓ & 이익↑"]
    T6 --> CT["⚖️ counter_pick<br/>비AI분야 6개월 -50%↓ & 이익↑"]
    T6 --> AN["⚓ us_pairs (anchor)<br/>미국 닻 ±4~5%↑ & 관련주"]

    T9["09:10 장 시작 10분 후"] --> SH["🛡️ shield (방패_)<br/>방패 평균 vs AI 분야 평균"]

    RB & SM & CT & AN & SH --> JSON[("morning_picks.json<br/>+ morning_picks_history.db")]

    JSON -->|"고무공·반도체·반작용"| DBOT["⚡ daybot<br/>09:01~10:00 + 해제 60분<br/>3슬롯 단기 스윙 매수"]
    JSON -->|"전체 요약 + 신규 💎"| SANYA["🕊️ 산야 채널"]
    JSON -->|"hold 포함 전체"| DASH["📱 대시보드 /picks (:5000)"]
    JSON -->|"strip_private()로 hold 제거"| GUEST["🤝 손님 화면 (:5100)"]
```

### 6.4 산야(`Sanya`) 배달 전체 목록표
| 발송 시각 / 주기 | 발신 주체 | 발송 경로 | 메시지 제목 / 조건 |
|---|---|---|---|
| **06:00** (매일) | `youtube_daily_digest.py` | `Notifier(route="scan")` | `[유튜브 일일리포트] 21일내 3회+ 언급 종목` |
| **07:00** (거래일) | `lina_bot.daily_news_report` | `_sanya(name="리나 아침뉴스")` | `📰 [대장! 07시 아침 뉴스야]` (뉴스+MTN+세이브 속보) |
| **07:20~10:00** (거래일) | `lina_bot.us_anchor_alert_loop` | `_sanya(name="리나 미국 닻")` | `⚓ 미국 닻 알림` (`alert=True` 닻 ±5%↑ 날만) |
| **~07:50 & ~08:20** (평일) | `mtn_morning_brief.py` (크론) | `_notify` (`route="scan"`) | `☀️ [융합 마스터 전략]` + `📺 [MTN 아침 정리]` + `🎯 오늘 이벤트 섹터` → `🎙️ [MTN 오늘 전문가 전략]` |
| **~08:20** (거래일) | `mtn_video_capture.py` | `mb._notify()` (`route="scan"`) | `📺 [MTN 화면 정리]` + 공급망 묶음 표 |
| **~08:55** (거래일) | `mk_cards.py daily` | `mb._notify()` (`route="scan"`) | `📺 매경 일발장전 추천 카드` (매수/목표/손절/출연자) |
| **08:58** (거래일) | `lina_bot.daily_strategy_report` | `_sanya(name="리나 장전시황")` | MBN 전략 + 키키 08:55 최종날씨(주식) + 오늘 일정 |
| **09:10+** (거래일) | `lina_bot.morning_picks_loop` | `_sanya(name="리나 오늘의 후보")` | `🎯 오늘의 후보` 요약 + `🆕 새로 💎 진입` |
| **09:00~12:00** (3분) | `lina_bot.three_month_leader_watch` | `SCAN_CHANNEL_ID` | `🧪 [3개월수급 당일주도주]` (신규 통과 시) |
| **09:00~15:20** (3분) | `lina_bot.sector_watch_loop` | `SCAN_CHANNEL_ID` | `09:10/10:00/11:00/13:00/14:30` `🗺️ 분야별 강도` + `🚩` +3% 돌파 |
| **07:00~20:00** (60분 청크) | `yeongam9-youtube-live` + `mk_cards` | `Notifier(route="scan")` / `mb._notify` | `[유튜브] 10일내 3회+`(⭐=교차확인·5회+), `📨 텔레그램방 부각 종목`, `📺 {채널} 추천 카드(장중)`, 하루 `$1.0` 상한 알림 |
| **상시 (5분 크론)** | `heartbeat.sh` → Healthchecks.io | 외부 Healthchecks 연동 | 4대 서비스(`sbot/daybot/kiki/lina`) 정지·무응답 경보 |

*(비활성/수동: `day_trade_scout.py` 크론 주석, `leader_scan_watch`·`danta_scan_watch` 12-05 중단, `youtube_stock_monitor.py` 수동 VOD 실행)*

### 6.5 전체 명령어 & 자연어 분기 총 정리 (`on_message`, `OWNER_DISCORD_ID` 전용)
| 분류 | 명령어 / 패턴 | 하는 일 |
|---|---|---|
| **수동등록 · 매수 · 관리** | `!리나등록` / `등록 <종목> [평단] [수량] K\|D\|S [널]` | K/D/S 계좌 수동매수 종목 등록 & 손절선(`-15%`) 설정 |
| | `단타 <종목> [수량\|금액\|평단] [K\|D\|S] [널]` | K(등록만) / D·S(국면 `<35%` 정규장 미보유 시 매수 후 등록) |
| | `!리나등록현황` / `등록현황` | 현재가 조회 & 왕복비용(`-0.224%`) 보정 실시간 수익률 출력 |
| | `손절 <종목> [가격\|-N%\|끔] [K\|D\|S]` | 종목별 손절 알림선 수정 또는 끄기 |
| | `!리나등록해제` / `해제` / `등록해제 <종목> [매도가] [K\|D\|S]` | 등록 해제 & `manual_watch_log` 기록 |
| **아침후보 · 전략 스캔** | `!고무공`, `!반도체`, `!반작용`, `!방패`, `!저PBR`, `!닻` / `!미국닻` | 6대 전략별 실시간/당일 후보 목록 및 설명 출력 |
| | `!널뛰기`, `!널뛰기 <종목> <금액\|수량>` | 널뛰기장 상태 조회 / `daybot` 우선 즉시 매수 후 `nul` 등록 |
| | `!고무공 <종목> <금액\|수량>` | `_engine_buy`를 통한 즉시 매수 후 `nul` 등록 |
| | `!투매`, `!국면`, `!쏠림` | 신저가 40%+ 계산 / 20일선 국면 10일 이력 / 시장 맥락 요약 |
| **검색식 · 섹터 · 테마** | `!섹터 [키워드]`, `!3개월수급`, `!주도주`, `!단타 [종목명]` | 관심그룹 섹터 랭킹(`!섹터재시작` 제외) / 3종 스캔 실행·설명 |
| | `!분류 [종목]`, `!미분류`, `!분류 종목 = 섹터 / 위치` | `sector_engine` 장부 조회·미분류 20종목 확인·직접 분류 입력 |
| | `!정리표` / `섹터분류*.xlsx` 첨부 | 최신 검토 엑셀 내려받기 / 수정 엑셀 업로드 시 장부 일괄 반영 |
| | `!테마 <종목>`, `!맵핑 [미티커] [한국종목] [사유]`, `!추천종목`, `!추세`, `!마스터`, `!모멘텀` | 주달 테마 / 미국-한국 맵핑 추가 / 융합·추세·마스터·AI모멘텀 조회 |
| **성과 · 일정 · 가계부 · 은퇴** | `!성적표`, `!전체성과` | 장마감 성적표(`evening_report`) / `master_trades` 봇별 합산 |
| | `!일정추가` (다중 줄), 가계부(`숫자원`+지출/샀어 등) | 구글 캘린더 등록 / `finance.db` 입출금 기록 |
| | `!상태`, `!성과` (은퇴 안내) & 일반 대화(DM/멘션/`"리나"`) | 키키·대시보드 안내 / `web_search_hybrid` + Claude Sonnet 5 응답 |

### 6.6 채널 라우팅 구조 & 안전장치 목록
- **채널 라우팅:** `.env`에 `LINA_SCAN_CHANNEL_ID`가 설정돼 있으면 `lina_bot.py`의 `SCAN_CHANNEL_ID`와 `_sanya()`/`Notifier(route="scan")`은 **동일한 산야 채널과 동일한 `DISCORD_BOT_TOKEN_N`**을 사용해요. 반면 리나 본체의 매수·등록·익절·손절·`isee5`·명령 응답은 **리나 메인 채널(`REPORT_CHANNEL_ID`)**로 가고, `on_message`는 **대장 ID(`OWNER_DISCORD_ID`)**만 허용해요.
- **핵심 안전장치:**
  1. `_is_trading_day()` 공휴일 API 실패(`None`) 시 날짜 캐시를 굳히지 않고 다음 호출에서 재시도.
  2. `daybot` 보유 종목은 `D` 등록·매수 차단(이중매도 방지); `live` 매도 시 등록 `qty`와 가용 `avail` 중 작은 값만 매도.
  3. 키움 잔고 조회 실패(`None`)·급감(2개↑→절반 미만) 시 자동해제 스킵, 2회 연속 부재(5분↑)일 때만 해제.
  4. `_state_lock` 병합 저장, `_scalp_buy` 60초 체결 추적 + 취소 2초 뒤 실잔고 재확인, 대시보드 `/lina` `_sell_lock` 중복 매도 차단.
  5. 키움 융자(`kt10007`)·현금(`kt10001`, KRX→SOR) 매도 분리, `Notifier` 1초 간격 제한 & 실패 백업(`notify_failed.log`).

### 6.7 핵심 숫자 설정값 표
| 항목 | 상수 / 위치 | 값 |
|---|---|---|
| 주 모델 / 카드·유튜브 모델 | `lina_bot.py:1051`, `mk_cards.py`, `youtube_live_monitor` | `claude-sonnet-5` / `claude-haiku-5-5` (+ GPU Whisper) |
| 일반 자동익절 · 트레일링 | `manual_autosell.py` | 추적 `+3.0%`, 1차 익절 `+5.0%`(`30%`), 트레일링 `-4.0%` → `-3.0%` |
| 프리장 익절(12-22~) | `manual_autosell.py` `handle_pre` | NXT 08:00~08:50, 같은 숫자 + 평단 `+1%`↑만(`PRE_MIN_PROFIT`) · 키움은 `LINA_PRE_KIWOOM=live` 전 알림만 · 고점 -4%(30% 전)는 +5% 밑 고점이면 늘 +1% 밑이라 사실상 +5% 30% → 고점 -3%만 작동 |
| 단타(`scalp`) · 손절선 · 수수료 보정 | `manual_autosell.py`, `lina_bot.py:145` | 단타 `+2%` `30%`→`-1.5%/-2%`(최소 `+1%`), 손절 `-15%`, 보정 `-0.224%` |
| 널뛰기장 조건 | `neolttwigi.py:30-34` | `REGIME_CUT=35.0%`, `DROP=-3.0%`, `MIN_HOLD=15분`, `BOUNCE/CLOSE_AT_LOW=0.3%` |
| 키움 자동등록 / 국면 기준 | `kiwoom_auto_register`, `market_regime.py` | 평단 `-10%` 이내(`08/10/12/14시`), 강세 `STRONG_PCT=50.0%`, 단타 `35%` |
| 아침 후보 계산 & 방패 | `morning_picks.py`, `rubber_ball`, `semi_pick` | 사전 `06:00` / 방패 `09:10`, 고무공 `-15%↓`, 반도체·반작용 `-50%↓` |
| 매경·유튜브 카드 & 산야 분할 | `mk_cards.py:40-50`, `youtube_stock_monitor:149`, `notifier.py` | `WIN_PRE=45초`/`POST=75초`, `DAILY_BUDGET=$1.0`, `EXPIRE_DAYS=25일`, `1,800자` 분할 / `1,900자` 상한 |
| 자동해제 & 체결 확인 | `lina_bot.py:283-310, 1746-1800` | 잔고 대조 `3분마다`, `2회` 부재(`5분↑`) 해제, 매수 추적 `60초` |

---

## 7. 아라가 전수 조사 중 발견한 연결점 메모 (누리 전달용)

> 아라가 리나와 산야 코드를 전수 대조하며 찾은 **실제 경로 오류·도달 불가 로직·전송/문서 불일치**들이에요. (추정이 포함된 부분은 "추정"이라고 표시했어요.)

1. ✅ **(12-09 고침 — 루트 master_trades.db로)** **`!전체성과`가 잘못된 DB 경로를 조회 중 (`lina_bot/lina_bot.py:4418`)**
   - `master_db = os.path.join(base_dir, 'master_trades.db')`로 `lina_bot/master_trades.db`를 찾는데, 실제 DB는 프로젝트 루트 `stock_bot/master_trades.db`(`core/master_db.py:34`)에 있어요.

2. ✅ **(12-09 고침 — intelligence/sector_monitor.db로)** **`dashboard.py`의 `SECTOR_DB`가 옛 루트 경로를 가리킴 (`interface/dashboard.py:47`)**
   - `SECTOR_DB = os.path.join(_BASE, "sector_monitor.db")`로 루트를 가리키고 있어 실제 `intelligence/sector_monitor.db`와 어긋나요(대시보드 `/api/top_sectors` 등 빈 리스트 가능성 — 추정).

3. ℹ️ **(의도대로 — 11-18 대장 "sbot/dbot 모두 단타·리나등록 전부 일반 규칙으로", 단타 규칙 코드는 되돌리기 쉽게 남겨 둔 것)** **단타(`scalp`) 자동익절 모드가 사실상 도달 불가 (`lina_bot.py:482-485, 4323` & `manual_autosell.py:77-91`)**
   - `_register_manual_watch`가 `daybot`/`swing` 계좌에 대해 `mode = None`으로 덮어쓰고 `단타 ... K`는 `mode`를 안 넘겨서, 단타 익절(`+2% 30%`)과 `scalp_regime_turn_loop`가 JSON 수동 편집 없이는 실행되지 않아요.

4. ℹ️ **(12-05 대정리로 함께 꺼진 상태 — 대장 '국면 35% 넘으면 켜기' 조건, 다시 켤 때 분리 필요)** **`090930타점`이 꺼진 루프에 묶여 함께 정지됨 (`lina_bot.py:2250, 2269-2299, 3639-3642`)**
   - `_scan0909_after_danta()`가 `danta_scan_watch`의 `finally:`에서만 호출돼 12-05 중단 시 함께 꺼졌어요. 또 `!단타 종목명` `explain()`(`4065줄`)은 기동 시 `None`인 `_DANTA_STATE["scanner"]`가 채워져 있어야만 작동해요.

5. ✅ **(12-09 고침 — 평단 0은 '평단 없음'으로, `!널뛰기 종목`은 사용법 안내)** **`단타` 명령 엣지 케이스 & `!널뛰기 <종목>` 2토큰 낙하 (`lina_bot.py:3950-3962, 4348-4358`)**
   - 한투 미보유 상태에서 `단타 종목 0 10주 D`처럼 평단(`0`)을 같이 넣으면 `4357줄`에서 `TypeError`가 날 수 있고, `!널뛰기 삼성전자`(2토큰)는 1토큰/3토큰 분기를 모두 빠져 채팅 분기로 떨어져요.

6. ℹ️ **(누리 확인: 실서버 crontab엔 두 줄 다 없음 — 사본 deploy/crontab.txt만 옛것. 모멘텀 스캐너는 옛 쏠림 데이터로 폴백, 정리 후보)** **`market_concentration` & `mbngold_crawler` 중단 표기 vs 크론·모멘텀 스캐너 불일치**
   - `CHANGELOG_KO.md:92`와 `data_check.py:57`은 중단/삭제 상태인데 저장소 `deploy/crontab.txt:32, 44`엔 아직 활성 줄이 남아 있고, `lina_bot.py:1265, 1567, 1581` 모멘텀 스캐너는 여전히 `market_concentration`을 조회해요(실서버 크론에서 지워졌다면 Phase는 `'B'` 폴백 추정).

7. ✅ **(12-09 — 이 지도 게시·리나 옛 기능 목록 지움·리뷰 팩 갱신(cbot 뺌, 방송 카드·후보·자동등록·notifier 추가). 산야는 변경이력 대상이 아니라 리나에 포함, bot.sh 잔재·워치독은 남음)** **대시보드 `/bots` 소개(`bot_overview.py:24-25, 88-120`) · `make_review_packs.py` · 워치독 동기화 필요**
   - `bot_overview.py` `TARGETS`에 **`산야` 항목이 없고**, 리나 소개에 이미 꺼지거나 키키로 옮긴 항목이 남아 있으며 스윙(`@s`) 계좌는 빠져 있어요.
   - `make_review_packs.py:41-43` `AREAS["lina"]`는 `subprocess` 스크립트(`mtn_video_capture.py`, `mk_cards.py`)와 `anchor_check.py`를 놓치고 폐기된 `"cbot"`(`32줄`)이 남아 있어요.
   - `yeongam9-lina`는 전용 systemd 워치독이 없고 `bot.sh:27, 158-186, 200`에 `sbo2`/`cbot` 잔재가 남아 있어요.

8. **기타 리나 본체 정리 후보 (`lina_bot/lina_bot.py`)**
   - `125-135줄` 미사용 상수, `112줄` 미사용 `DB_PATH_CONCENTRATION`, `2598-2607줄` 무동작 `0850` 투매 분기, `daily_strategy_report`(`08:58` vs 로그 `"08:50"`), 미사용 `fetch_channel`(`1994·2017·3162·3272줄`), `!리나등록`/`!단타` 안내 문구의 `K/S` 표기 누락, `send_safe_message` 미경유(`3766·4474·4524줄`).

9. **산야(`Sanya`) 배달 경로 특이점 4건 (`notifier.py`, `lina_bot.py`, `youtube_*.py`, `mk_cards.py`)**
   - **폴백 채널 불일치:** `.env`에서 `LINA_SCAN_CHANNEL_ID`가 비어 있으면 `lina_bot.py:106`(`SCAN_CHANNEL_ID`)은 **리나 채널(`REPORT_CHANNEL_ID`)**로 떨어지고, `notifier.py:47-50`(`_sanya()`, 크론, 유튜브)은 **키키 채널(`DISCORD_CHANNEL_ID`)**로 떨어져 서로 다른 곳으로 가요.
   - ✅ **(12-09 고침 — notifier가 길면 줄 단위로 나눠 여러 번 보냄)** **1,900자 잘림 위험:** `_sanya()`와 `mtn_morning_brief._notify()`는 1,800자 분할(`split_msg`)을 하지만, `youtube_stock_monitor.notify_report`(`:858`), `youtube_live_monitor._handle_telegram_buzz`(`:348`), `youtube_daily_digest`(`:73`), `day_trade_scout`(`:179`)는 분할 없이 `Notifier.send()`를 불러 1,900자가 넘으면 `... (잘림)` 처리될 수 있어요.
   - ✅ **(12-10 고침 — 카드 알림은 `mk_cards.notify`(이름 '유튜브카드')로)** **로그 출처명 차용:** `mk_cards.py:366`과 `youtube_live_monitor.py:397`이 전송 편의상 `mtn_morning_brief._notify`를 호출해 콘솔/실패 로그의 `Notifier.name`이 `[MTN아침]`으로 찍혀요.
   - **`07:30` 융합 폴백 경로:** `lina_bot.py:3137`에서 `fusion_morning.json` 저장 실패 시 `_sanya()`가 아닌 리나 본 채널로 직접 발송돼요.

- ✅ 12-17 `_call_llm` 한도 바닥 `LLM_MIN_TOKENS=4000` + `stop_reason == max_tokens`면 로그·글 끝 잘림 표시 · 07시 아침 뉴스 8,000(그날 세이브 속보 6번에서 잘렸음).

- ✅ 12-17 MTN 아침 요약 `kr_facts()` — 전 거래일 국장 사실표(three_month_leader_log.db market_index·market_investor, KRX 18:30)를 지시문에 넣어 숫자는 사실표 우선 · `name_fix.TYPOS`(대안항공→대한항공)·영어 약칭 KNOWN.

- ✅ 12-17 키움 자동 등록 5분 주기(`kiwoom_auto_register.due` — 08:00~20:00, `EVERY_MIN=5`), '없음' 로그는 KAR_TIMES(08·10·12·14시)에만 · 대장 '해제 종목' 명령으로 뺀 종목은 그날 제외(`_kar_skip_add`) · 해제는 기존 리나등록 추적(잔고 2번 연속 없음).

- ✅ 12-17 오후 `kiwoom_auto_register.PCT_IN = None` — 키움 보유 전부 자동 등록(대장 '리나 목록 = 잔고'), 깊은 종목은 `stop_line` 지금가 -10% 알림선만.

- ✅ 12-17 손절선 알림 끔(`STOP_ALERT_ON=False`, 대장 — 보유 전부 등록이라 알림 폭탄 방지). 등록 메시지엔 '손절선 알림 꺼짐'.

- ✅ 12-17 🧲 키움 통합 수급: `fair_value_loop` 20:10에 `kiwoom_flow.run_daily(kiwoom_flow.universe_wide())`(★12-25 관심 대상 + 시총 1,000억↑ 약 1,300종목, ~11분)(ka10045 최근 10일 덮어쓰기 → `intelligence/kiwoom_flow.db:flow`) · 평가서(`stock_report.build`) 정보 줄 🧲(외국인·기관 연속·20일·60일 저점 뒤 누적·돌아선 날).

- ✅ 12-17 📒 `kiwoom_ledger_loop`(1분 루프, 거래일 15:45·20:05) → `intelligence/kiwoom_ledger.run` — 키움 ka10074·ka10170 → manual_daily.db(daily_total·kiwoom_daily), 산야로 성적·신용 상환 권고.

- ✅ 12-17 ⚡단타 -8% 손절: `manual_autosell.DANTA_CUT_PCT=8`·`DANTA_CONFIRM_MIN=2`(12-17 대장 1분→2분), `w['danta_cut']`(대시보드 `/lina` 체크, `lina_watch_view.act danta_on/off` PIN) → 정규장 선 아래 1분 → `final` 전량 매도 · `lina_bot._save_manual_watch_updates`는 `USER_FIELDS`를 파일 최신 값으로 유지.

- ✅ 12-17 🧭 성향 판정: `_register_manual_watch`(키움) 끝에 `_style_note` 백그라운드 → `style_check.classify`(💎 `fair_value.many`/즉석 계산·`broker_view.summary`·`kiwoom_flow`(관심 밖이면 즉석 100일)·특징주 4일 '급등·상한가'·네이버 등락률) → 리나 채널 알림 + 등록 항목 `style`·`style_why`(USER_FIELDS로 보호).
- ✅ 12-18 `kiwoom_auto_register_loop`(5분): 키움 보유에서 빠진 종목(2번 연속, `kiwoom_auto_register.sold_reviews`)은 `holdings_review.done()` — KIWOOM CARE 평가 칸 자동 정리(대장 "해제와 동시에 정리").
- ✅ 12-22 `manual_watch_trailing_loop` 3분 잔고 확인 때 등록 qty(·더 샀으면 entry_price) 잔고에 맞춤 · `_sold_ts`(판 뒤 5분 건너뜀).
