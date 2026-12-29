# 영암9 마스터 지도 #6: 기타 시스템 통합 해부 (섹터 · 유튜브 · 코어 · 크론 · 백업 · 은퇴잔재)

> **기준일:** 2026-12-09 (코드·서비스·크론·백업 스크립트 전수 확인 기준)  
> **작성:** 아라 (읽기 전용 분석가) · **검수:** 누리 12-09 (코드 대조 — 큰 틀린 곳 없음, 메모 2·4 일부 고침, crontab 사본을 실서버로 갱신)  
> **대상:** 1~5번 지도(`daybot`, `sbot`, `키키`, `리나+산야`, `대시보드`)를 뒤에서 떠받치는 **2개 상시 사이드카 서비스(`yeongam9-sector`, `yeongam9-youtube-live`)**, **`core/` 공용 뼈대**, **크론·백테스트·유지보수 스크립트**, **워치독·3중 백업·재해복구 체계**, 그리고 **은퇴 잔재**  
> **한 줄 비유:** 1~5번 지도가 전선에 선 매매 봇과 지휘소·전광판이라면, 이 문서는 **발전소·송전망(`core/`), 방송·테마 첩보국(`youtube-live`, `sector`), 야간 보급·청소부대(`crontab`, `scripts`), 그리고 3중 방공호(`backup/offsite/usb/restore`)**를 영역별 소제목으로 묶어 놓은 후방 기지 지도예요.

---

## 전체 연결 조감도 (End-to-End Map)

```mermaid
flowchart TB
    subgraph SIDE["📡 상시 사이드카 서비스 (2종)"]
        SEC["yeongam9-sector.service<br/>intelligence/sector_monitor.py<br/>테마 거래대금(1분) · 종목 모멘텀"]
        YTL["yeongam9-youtube-live.service<br/>youtube_live_monitor.py (07~20시)<br/>MTN·매경 Whisper + 텔레그램 + 장중카드"]
    end

    subgraph CORE["🧱 공용 코어 인프라 (core/)"]
        KIS["kis_api.py (/dev/shm 0.07s·1.0s 락)<br/>kis_websocket.py (H0STCNI0/H0STCNT0)"]
        KW["kiwoom_api.py (토큰공유·WS·kt00018/10007)"]
        UTIL["common_utils.py (FileLock·os.replace·extract_claude)<br/>ai_usage.py (ai_usage.db)"]
        RULES["market_hours.py (수능·특별장) · seed_ladder.py<br/>trade_accounts.py (K/D/S) · consensus.py<br/>master_db.py · account_ledger.py · whisper_loader.py"]
    end

    subgraph OPS["🛠️ 크론 · 워치독 · 유지보수 · 백테스트"]
        CRON["deploy/crontab.txt<br/>아침·장중·야간 수집 + heartbeat.sh"]
        WD["워치독 (30초 타이머, 300초 무응답)<br/>watchdog_sbot.sh · watchdog_daybot.sh"]
        MAINT["유지보수 & 검증<br/>data_check.py · rotate_logs.py<br/>make_review_packs.py · backtest/*"]
    end

    subgraph DR["🛡️ 3중 백업 & 재해복구 (deploy/)"]
        B1["1차 로컬: backup.sh (토 03:17)<br/>sqlite3 .backup() + tar.gz + sha256 (5개)"]
        B2["2차 클라우드: offsite_upload.sh<br/>rclone gcrypt 암호화 (4개)"]
        B3["3차 외장SSD: usb_copy.sh<br/>SSD0/bk_bot + sha256 검증 (6개)"]
        REST["복구: restore.sh + RESTORE.md<br/>패키지·DB·venv·systemd·sudoers"]
    end

    SEC -->|"sector_monitor.db"| CONSUMERS["소비처: sbot · daybot · swing_master · dashboard(/api/themes)"]
    YTL -->|"youtube_picks.db · mk_cards.db"| CONSUMERS2["소비처: sbot · 산야(Notifier scan) · /picks"]
    CORE -->|"전체 봇/인프라 공통 호출"| SEC & YTL & CONSUMERS & CONSUMERS2
    CRON -->|"데이터 적재 & 생존핑"| CONSUMERS & CONSUMERS2
    WD -->|"무응답 재시작"| CONSUMERS
    B1 --> B2 & B3
    B1 & B2 & B3 -.->|"재해 시"| REST
```

---

## 소제목 A. 장중 섹터 모니터 (`yeongam9-sector.service`)

> ★ **12-29 ⚡ 당일 부각 스레드**(`intelligence/hot_pick.py`, 대장 ①~④ + 아라 ⑤⑥ · **대장 키움 단타용, 봇 연결 X**): 이 서비스 안에서 별도 스레드로 08:00~15:20 — 새 프로그램이면 키움 토큰이 새로 발급돼 리나 토큰이 무효될 수 있어 **같은 프로세스 토큰 공유**. **12-29 저녁부터 순위·테마·잔량 = LS**(`core/ls_api.py`: t1441 800개·t1533+t1537·t8407, 실패한 분만 키움 ka10027) · 키움은 10분마다 ka10065(외인 9000·기관 9999) + 09:30·11:00·14:00 대조 · 스레드 예외는 찍고 계속(섹터 수집 그대로) → `hot_pick.db` → 대시보드 `/picks` 맨 위·손님 화면 `/api/hot_picks`.

### A-1. 역할 및 동작 방식
- **서비스:** [yeongam9-sector.service](file:///home/free4tak/k-bot/stock_bot/deploy/systemd/yeongam9-sector.service) (`Restart=always`, `RestartSec=30s`, `logs/sector_monitor.log` 기록, `kiki_system` 로그 감시 대상).
- **프로그램:** [sector_monitor.py](file:///home/free4tak/k-bot/stock_bot/intelligence/sector_monitor.py) (520줄).
- **실행 흐름 (`main()` `:444-502`):**
  1. `KisAPI.for_quotes()`(시세 전용 키)와 `KiwoomAPI()` 사용, 매 루프 `refresh_token_if_needed()` 선행.
  2. 주말(`time.sleep(300)`), 공휴일(`is_market_open()` 실패 시 캐시 안 함, `time.sleep(300)`), 장외(`09:00~15:30` 외 `time.sleep(60)`) 스킵.
  3. **수집 동작:**
     - 키움 `ka90001`로 당일 상위 `TOP_THEMES=10` 테마 조회 → `ka90002`로 구성 종목 조회(시간당 메모리 캐시 `theme_cache`, 빈 응답 미캐시).
     - `KisAPI.get_multi_price()`(`FHKST11300006`, 30종목 단위)로 당일 거래대금(`acml_tr_pbmn`) 순 정렬해 테마당 **상위 5종목(`TOP_STOCKS=5`)** 선별.
     - 각 종목 `get_market_data()`(30초 캐시)로 등락률·거래대금(억원)·회전율을 수집해 `sector_flow`, `stock_momentum`에 기록하고 `detect_baton_touch()` 실행.

### A-2. DB 스키마 & 소비처
- **`intelligence/sector_monitor.db`** (WAL 모드, 보관/삭제 로직 없음):
  - `sector_flow`: `id, ts, theme_cd, theme_nm, flu_rt, rising_num, total_num, trde_amt, flow_rate`
  - `stock_momentum`: `id, ts, code, theme_cd, theme_nm, change_rate, vol_ratio, trde_amt, cntg_str, accel, rank_in_theme`
- **소비처:**
  - `bots/sbot.py`: `get_swing_theme_bonus()`(최근 7일 중 3일+ 강세·군집도 +5/+10 가산점)
  - `bots/daybot.py`: `detect_baton_touch` & `DB_PATH`
  - `interface/dashboard.py`: `/api/themes` (최근 10분 `flu_rt` TOP 5)
  - `lina_bot/swing_master.py`: 금일 `flu_rt >= 7.0` 상위 5테마 촉매 결합
  - `intelligence/market_concentration.py`, `day_trade_scout.py` (`>30%` 급가속 감지)

---

## 소제목 B. 유튜브 라이브 & 미디어 파이프라인 (`yeongam9-youtube-live.service`)

### B-1. 연결 모듈 일람
| 파일명 | 역할 | 핵심 설명 |
|---|---|---|
| [youtube_live_monitor.py](file:///home/free4tak/k-bot/stock_bot/intelligence/youtube_live_monitor.py) | **실시간 60분 청크 감시 본체** | `yeongam9-youtube-live.service`(`Restart=on-failure`, `30s`)로 상시 대기, **거래일 `07:00~19:59`** 활성화. 채널(`mtn`, `MKeconomy_TV`)별 스레드로 라이브 감지 → `yt-dlp`+`ffmpeg` 오디오(`-f 233`, 2MB+ 부분구출) & 영상 병렬 녹화 → GPU Whisper 전사 → 종목 추출 + 텔레그램방 부각 추출 + `mk_cards.live_job()` 호출. |
| [youtube_stock_monitor.py](file:///home/free4tak/k-bot/stock_bot/intelligence/youtube_stock_monitor.py) | **추출기 · DB · 산야 리포터** | `claude-haiku-5-5`(`effort="low"`)로 종목·목표가/손절가·출연자 추출(`ai_usage` 기록). `kr_stock_master`+자모 편집거리 1로 종목 검증. **10일내 2회+ & +20% 미만** 시 `Notifier(route="scan")`로 산야 발송(⭐=촉매/MBN뉴스/3회+). |
| [youtube_daily_digest.py](file:///home/free4tak/k-bot/stock_bot/intelligence/youtube_daily_digest.py) | **매일 `06:00` 일일리포트 & 정리 (크론)** | `cleanup_old_picks()`로 **25일** 경과 픽을 `youtube_picks_archive`로 이관한 뒤, 최근 24시간 내 신규 저장 중 **21일내 2회+** 종목을 산야 발송. |
| [live_record.py](file:///home/free4tak/k-bot/stock_bot/intelligence/live_record.py) | **공용 끊김복구 영상·음성 녹화기** | `yt-dlp` + `ffmpeg`로 최대 8회 재시도하며 남은 시간만큼 이어 녹화 후 `_concat`(`-f mpegts`) 병합. `youtube_live_monitor`, `yt_av_test`, `mtn_video_capture` 공용. |
| [yt_av_test.py](file:///home/free4tak/k-bot/stock_bot/intelligence/yt_av_test.py) | **방송 화면 하단 카드 해독기** | `720p` 영상 5초 간격 캡처 → 하단 45%(`0.55*h`)만 잘라 4스레드 Haiku 5.5로 매수가·목표가·손절가·출연자 추출(`mk_cards`에서 호출). |
| [whisper_loader.py](file:///home/free4tak/k-bot/stock_bot/core/whisper_loader.py) | **GPU/CPU 안전 로더** | `nvidia/cublas`/`cudnn` `.so`를 `RTLD_GLOBAL` 사전 로드 후 1초 무음 추론 통과 시 GPU(`small float16`) 사용, 실패 시 CPU `int8`(`8`스레드 제한 — 72코어 과부하 방지). |
| [name_fix.py](file:///home/free4tak/k-bot/stock_bot/intelligence/name_fix.py) | **음성 오인식 종목명 보정기** (대장 확인분 `KNOWN`은 AI 없이 바로 · ★12-16 `KEEP`: 네이버처럼 한글로 부르는 게 자연스러운 이름은 꼬리표만 뗌) | 자모 분해 + 레벤슈타인 거리 `<= 2` + 테마(`kr_theme_finance.db`) 맥락으로 Haiku가 실제 상장종목 복원(`mtn_morning_brief` 사용). |

### B-2. DB & 디스크 보관
- **`intelligence/youtube_picks.db`** (`WAL`): `youtube_picks`(`UNIQUE(video_id, stock_name)`), `youtube_picks_archive`(25일 경과 이관), `telegram_buzz`. (소비처: `sbot` `candidate_pool`, 산야)
- **관련 화면 카드 DB:** `intelligence/mk_cards.db`, `intelligence/mtn_screen.db` (상세는 리나+산야 / 대시보드 지도 참조)
- **카드 판독 시간대(★12-12 대장 결정):** `mk_cards.SLOTS` 매경 07:00~15:00 · MTN 08:30~15:00(앞뒤 5분 여유) — "3시 이후는 종가·애프터장용, 장중 출연자가 각 방송 주력". 매경 아침 통째 읽기(07:58~08:52, 리나)는 별개. 하루 상한 $1 그대로.
- **디스크 보관:** `logs/youtube_live/` 전사본 **60일** 보관, `logs/yt_av_test/` 매경 파일 **3일** 보관(`mk_cards.cleanup()`), `/tmp/youtube_live_monitor` 처리 후 즉시 삭제.

---

## 소제목 C. 공용 코어 인프라 (`core/` 백본 뼈대)

| 모듈 | 역할 & 핵심 규칙 (기준일: 2026-12-09) | 주요 호출자 |
|---|---|---|
| [kis_api.py](file:///home/free4tak/k-bot/stock_bot/core/kis_api.py) | **한투 REST 통신 & `/dev/shm` 프로세스 공유 순번표**<br>- 프로세스 내 `0.08s` 락 + **(12-09 신설)** `/dev/shm/yeongam9_kis_*.ts` `fcntl.flock` 기반 **앱키별 `0.07s`** / **계좌 원장(`GET /trading/`) `1.0s`** 프로세스 간 공유 락(★12-12 0.35→1.0: 순번표 뒤에도 잔고조회 초과 그대로라).<br>- `KisAPI.for_quotes()`(`KIS_QUOTE_APPKEY`, `token_quote.dat`)로 계좌 토큰 파일(`token_{cano}.dat`) 덮어쓰기 방지.<br>- `get_current_positions()` 3회 재시도 + 60초 캐시 폴백, KRX 신/구 TR 및 `cancel_order` KRX↔NXT 1회 재시도. | 전체 봇 · 대시보드 · 키키 · 리나 · 섹터모니터 |
| [kis_websocket.py](file:///home/free4tak/k-bot/stock_bot/core/kis_websocket.py) | **한투 실시간 체결통보 · 시세 WS**<br>- `ws://ops.koreainvestment.com:21000`(`:31000` 모의), `POST /oauth2/Approval`.<br>- `H0STCNI0`/`H0STCNI9` 체결통보 + opt-in `H0STCNT0` 실시간가. `ping_interval=30`, 끊김 시 `5초` 재연결, `is_healthy()` `300초` 타임아웃. | `sbot`, `daybot` |
| [kiwoom_api.py](file:///home/free4tak/k-bot/stock_bot/core/kiwoom_api.py) | **키움 REST · WS 통합 창구**<br>- `_SHARED_TOKEN` 프로세스 공유(12-07), WS 조건검색(`CNSRLST`/`CNSRREQ`) & 관심그룹(`INTSLST`/`INTSTKL`).<br>- `kt00018` 잔고(최대 10장 연속조회, `1.1s` 스로틀), `kt10001` 현금(KRX→SOR) / `kt10007` 융자 시장가 매도, `ka90001/90002` 테마, `ka10008` 투자자. | `daybot`, `lina_bot`, `manual_autosell`, `sector_monitor`, `infostock_themes`, `intraday_flow` *(키키는 미사용)* |
| [master_db.py](file:///home/free4tak/k-bot/stock_bot/core/master_db.py) | **통합 거래 · 포지션 · 리스크 DB (`master_trades.db`)**<br>- `master_trades`, `master_positions`, `master_risk`, `risk_resume` 테이블 관리. | `sbot`, `daybot`, `kiki`, `dashboard`, `unified_risk`, `evening_report` |
| [account_ledger.py](file:///home/free4tak/k-bot/stock_bot/core/account_ledger.py) | **실체결 계좌 원장 (`account_ledger.db`)**<br>- `fills` (`TTTC0081R` 동기화) + `orders` (`log_order` 주문 시 기록) — 대시보드·봇과 실계좌 대조용. | `sbot`, `daybot`, `lina_bot`, `manual_autosell`, `evening_report` |
| [common_utils.py](file:///home/free4tak/k-bot/stock_bot/core/common_utils.py) | **원자적 파일 저장 & Claude 텍스트 추출 훅**<br>- `update_state()`만 `FileLock(.lock, timeout=10)` + `.tmp` `os.replace` 원자적 갱신(데드락 방지).<br>- `extract_claude_text()`가 `ThinkingBlock` 제거 + **`ai_usage.record(response, depth=2)` 자동 호출**. | 전체 모듈 |
| [ai_usage.py](file:///home/free4tak/k-bot/stock_bot/core/ai_usage.py) | **LLM API 토큰·비용 장부 (`intelligence/ai_usage.db`)**<br>- `calls(ts, feature, model, tin, tout)`.<br>- 단가표(100만 토큰당 `$` 입력/출력): `haiku-5-5`(0.10/0.50), `haiku-4-5`(1.00/5.00), `sonnet-5`(2.00/10.00), `sonnet-4`(3.00/15.00), `opus-5-5`(5.00/25.00). | `common_utils` + 직접 `record()` 호출처 |
| [market_hours.py](file:///home/free4tak/k-bot/stock_bot/core/market_hours.py) | **특별 거래일 시각 시프트 (`SPECIAL_DAYS`)**<br>- 수능일(`+60/+60분`)·신년 첫 거래일(`+60/0분`) 등 `shifted(hhmm)`로 개장·마감 기준 시각 자동 밀기. | `daybot`, `sbot`, `lina_bot`, `manual_autosell`, `morning_picks` |
| [seed_ladder.py](file:///home/free4tak/k-bot/stock_bot/core/seed_ladder.py) | **종목당 금액(12-25 매수 터널)** 08:30 일 1회 총액 ÷ 칸 수 내림 양방향 — `daybot` 5칸·5만 단위(400만 80만) · `sbot` 6칸·10만 단위(600만 100만). 목표(500만·1200만) 초과 시 출금 알림. | `daybot`, `sbot`, `evening_report` |
| [lowpbr_pick.py](file:///home/free4tak/k-bot/stock_bot/core/lowpbr_pick.py) | **💎 sbot 저PBR 칸 김태성표 후보(12-28~)** 이익 증가·5일 수급·20일선 위 → 6개월 고점 대비 순 | `sbot` |
| [buy_tunnel.py](file:///home/free4tak/k-bot/stock_bot/core/buy_tunnel.py) | **🚇 매수 터널(12-28~)** 두 봇 엔진 매수 앞 관문·대기·점수 기록 → `intelligence/buy_tunnel.db` · 16:00 성적표에 하루 요약 · 설계 `다운로드/아라/2026-12-23_누리_매수터널_설계초안.md` | `sbot`, `daybot`, `evening_report` |
| [trade_accounts.py](file:///home/free4tak/k-bot/stock_bot/core/trade_accounts.py) | **수동매매 3계좌 정의 (12-07 통합)**<br>- `kiwoom`(`K`), `daybot`(`D`, `@d`), `swing`(`S`, `@s`) 및 `kis_for()` 중앙 정의. | `lina_bot`, `manual_autosell`, `lina_watch_view` |
| [consensus.py](file:///home/free4tak/k-bot/stock_bot/core/consensus.py) | **한경컨센서스(`consensus.hankyung.com`) 7일 가점**<br>- 최근 7일 리포트 `1/3/5건+`(`+3/+7/+10`), BUY `≥80%`(`+5`), 목표가 `+20%↑`(`+5`). | `sbot_analyzer`, `candidate_pool` |

---

## 소제목 D. 크론 · 유지보수 · 백테스트 검증 도구

### D-1. `deploy/crontab.txt` (저장소 11-06 스냅샷 기준 19개 활성 / 3개 주석)

> ✅ **누리 검수(12-09):** `deploy/crontab.txt`를 실서버 `crontab -l`로 다시 떴어요 — 아래 표의 *사본 잔존* 줄(`mbngold`·`쏠림`·코인 2종)은 이제 사본에도 없고, `heartbeat.sh`(5분)는 들어가 있어요.
| 시각 / 주기 | 실행 스크립트 | 역할 & 현행 상태 |
|---|---|---|
| **05:54** 평일 | `intelligence/mtn_morning_brief.py` | MTN 오디오 받아쓰기·요약 → 산야 & `mtn_morning.db` |
| **06:00** 매일 | `intelligence/youtube_daily_digest.py` | 25일 픽 정리 + 21일내 3회+(12-16~, 전 2회) 리포트 → 산야 |
| **07:50** 월 | `lina_bot/update_stock_master.py && collect_daily_data.py new` | 코스피/코스닥 전 종목 마스터 갱신 & 신규 종목 일봉 |
| **07:50** 평일 | `intelligence/news_crawler.py` | 키워드별 네이버 뉴스 감성 수집 (`news_sentiment.db`) |
| **08:30/45/55 & 09:15/30/45** 평일 | `intelligence/theme_open_obs.py` | 프리장·장초반 주도 테마 기록 (`theme_open_obs`, `theme_pre_top`) |
| **09:03~15:18** 3분(평일) | `intelligence/sbot_exit_watch.py` | 10-19 물린 종목 반등 시 탈출 알림 전용(`sbot_exit_watch.json`) |
| **16:30** 평일 | `backtest/build_sector_db.py` | 당일 거래대금 상위주 기반 주도 섹터 DB(`backtest_data.db`, Haiku 5.5) |
| **20:10** 평일 | `lina_bot/collect_daily_data.py` | 전 종목 일봉 OHLCV·수급 수집 (`kr_theme_finance.db`) |
| **20:30** 평일 | `lina_bot/backfill_investor.py` | 30영업일 외인·기관 순매수 보강 (`FHKST01010900`) |
| **20:40** 평일 | `backtest/fetch_history_fdr.py` | KOSPI 50 OHLCV 수집 (`backtest_data.db:daily_ohlcv`) |
| **토 03:17** | `deploy/backup.sh /mnt/old/home/free4tak/bk_bot` | 주간 3중 백업(로컬 → Google `gcrypt` → 외장 `SSD0`) |
| **매월 1일 04:17** | `scripts/rotate_logs.py` | 50MB+ / 30일 경과 로그 압축 (`logs/archive/`, 6개 보관) |
| **`@reboot`** | `tmux new -d -s claude "... claude remote-control"` | 재부팅 시 Claude 원격제어 세션 자동 시작 |
| *(실서버 추가)* **5분마다** | `deploy/heartbeat.sh` | 4대 서비스(`sbot daybot kiki lina`) 생존 핑 (`HC_PING_URL`) — *11-06 사본엔 미수록* |
| *(사본 잔존/실서버 삭제·중단)* | `mbngold_crawler.py`(14:30), `market_concentration.py`(30분), `update_coin_data.py`(09:05), `coin_global.py`(09:10) | 12-05·12-06 이후 실서버 중단/은퇴(주석 3종: `09:19 market_safety_stop`, `day_trade_scout`) |

### D-2. 유지보수 스크립트 & 백테스트 (`scripts/`, `backtest/`)
- **[ara_find.py](file:///home/free4tak/k-bot/stock_bot/scripts/ara_find.py) ★12-16:** 아라(제미나이) 전용 읽기 도구 — `find 낱말`(코드·문서만, .env·토큰·venv·백업·archive 원천 제외, 키 모양 가림, 최대 200줄) · `tail logs/파일 N`(logs/ 안만, 최대 500줄) · `now`(KST). 아라 앱 권한에 이 명령만 허용(셸 `rg`는 뺌). 고치기는 누리만.
- **[data_check.py](file:///home/free4tak/k-bot/stock_bot/scripts/data_check.py) (130줄):** `CATALOG`의 60여 개 DB 테이블 최신 날짜와 허용 경과일(`allow`) 점검 (`✅ 정상 / ⚠️ 지연 / ❌ 없음 / ⏸️ 의도적 중단`).
- **[rotate_logs.py](file:///home/free4tak/k-bot/stock_bot/scripts/rotate_logs.py) (68줄):** `logs/*.log` 중 **50MB 이상** 또는 **30일 경과 & 1MB 이상** 파일을 `logs/archive/<이름>_YYYYMMDD.log.gz`로 copytruncate 압축(로그명별 최근 **6개** 보관).
- **[make_review_packs.py](file:///home/free4tak/k-bot/stock_bot/scripts/make_review_packs.py) (180줄):** 6개 분야(`dbot, sbot, youtube, sector, lina, kiki`)별 `MAX_DEPTH=2` import 추적 + `.env` 값 및 토큰 정규식(`[가림]`) 마스킹 검증 후 `~/k-bot/review_packs/<날짜>/` 생성.
- **주요 `backtest/` 검증 스크립트:**
  - `anchor_check.py` (미국 닻 70+종목 1년 검증 & `--extras` → `anchor_pairs.json`), `us_pairs_validate.py` (2년 짝꿍 검증), `neolttwigi_validate.py` (널뛰기장 급락 반등 검증), `build_sector_db.py` (크론 섹터 DB), `fetch_history_fdr.py` (크론 OHLCV), `daybot_swing_sim.py`·`daybot_swing_sources.py`, `sbot_exit_review.py`, `objective_score.py`, `youtube_pick_review.py`·`telegram_buzz_review.py`, `low_pbr_full_check.py`·`low_pbr_shield_check.py`, `event_trail_check.py`.

---

## 소제목 E. 서버 운영 · 워치독 · 3중 백업 & 재해복구

### E-1. 운영 · 로그 · 워치독 · 생존 핑
- **[bot.sh](file:///home/free4tak/k-bot/stock_bot/bot.sh) (206줄):** `BOTS="sbot daybot kiki sector dashboard lina youtube-live"` (`KNOWN="$BOTS sbo2"`). `start`(좀비 `pkill` 후 시작)·`stop`·`restart`·`status`·`log`·`today`·`enable`·`disable`·`git|push`·`watchdog {start|stop|status}` 제공.
- **[open_bot_logs.sh](file:///home/free4tak/k-bot/stock_bot/open_bot_logs.sh) (33줄) & [open-bot-logs.desktop](file:///home/free4tak/k-bot/stock_bot/deploy/open-bot-logs.desktop):** GUI 로그인 8초 후 `ptyxis` 새 창으로 `sbot`, `daybot`, `kiki`, `lina(journalctl)`, `sector`, `youtube-live` 로그 + `docker logs -f mawari-node` 실행(`dashboard` 창 없음).
- **systemd 워치독 (`deploy/systemd/`):**
  - [watchdog_sbot.sh](file:///home/free4tak/k-bot/stock_bot/watchdog_sbot.sh) & `yeongam9-watchdog-sbot.{service,timer}` (`30초` 주기)
  - [watchdog_daybot.sh](file:///home/free4tak/k-bot/stock_bot/watchdog_daybot.sh) & `yeongam9-watchdog-daybot.{service,timer}` (`30초` 주기)
  - `/tmp/hb_sbot`·`/tmp/hb_daybot` 하트비트 파일이 **`MAX_AGE=300`초** 초과 시에만 재시작(파일 없거나 `systemctl is-active`가 아니면 수동 정지로 존중해 건드리지 않음).
  - *참고: `kiki`, `lina`, `dashboard`, `youtube-live`에는 전용 systemd 워치독 타이머가 없고, `kiki_system.py`가 `sbot/daybot/sector` 로그 오류 감시, [heartbeat.sh](file:///home/free4tak/k-bot/stock_bot/deploy/heartbeat.sh)가 `sbot/daybot/kiki/lina` 4대 서비스 생존 여부를 Healthchecks.io로 보고.*
- **[sudoers-yeongam9](file:///home/free4tak/k-bot/stock_bot/deploy/sudoers-yeongam9):** `daybot, sbot, cbot, lina, kiki, youtube-live` 무비번 `restart/stop/start`, `sector, dashboard` 무비번 `restart`.

### E-2. 3중 백업 & 재해복구 (`deploy/`)
| 단계 | 스크립트 | 대상 & 방식 | 보관 한도 & 검증 |
|---|---|---|---|
| **1차 로컬** | [backup.sh](file:///home/free4tak/k-bot/stock_bot/deploy/backup.sh) | 토 `03:17` `/mnt/old/home/free4tak/bk_bot`에 시스템 스냅샷(`crontab/systemd/pip/apt`) + `sqlite3 .backup()` 일관 DB 스냅샷 + `~/k-bot` 전체(`venv`/`logs` 제외) `.tar.gz` (`chmod 600`) | 최근 **5개** + `.sha256` 생성 후 2·3차 연쇄 호출 |
| **2차 클라우드** | [offsite_upload.sh](file:///home/free4tak/k-bot/stock_bot/deploy/offsite_upload.sh) | `rclone` 암호화 원격 `gcrypt:yeongam9` (`gdrive:yeongam9_crypt`) 업로드 | 최근 **4개** + 로컬/원격 바이트 크기 대조 |
| **3차 외장 SSD** | [usb_copy.sh](file:///home/free4tak/k-bot/stock_bot/deploy/usb_copy.sh) | 라벨 `SSD0` 마운트 `<MNT>/bk_bot`에 `.part` 원자적 복사 | 최근 **6개** + `sync` 후 `sha256sum -c` 검증 |
| **재해 복구** | [restore.sh](file:///home/free4tak/k-bot/stock_bot/deploy/restore.sh) & [RESTORE.md](file:///home/free4tak/k-bot/stock_bot/deploy/RESTORE.md) | apt 필수 패키지 → sha256 검증·tar 해제·DB 덮어쓰기 → `venv`+`requirements` → `systemd` enable & watchdog → `crontab`/`sudoers`/GNOME/mawari 복구 → `tests/run_all.py` | 수동 9항목(업비트·키움 IP, `Asia/Seoul`, `rclone gcrypt` 비밀번호 2종 오프라인 보관 등) |

---

## 소제목 F. 은퇴 · 보관 잔재 총 정리

- **보관 폴더 (`~/k-bot/` 상위, 저장소 바깥):**
  - `archive_20261205` (12-05 대정리): 옛 루트 `sector_monitor.db`(44MB), `sbot2` 이력, 텔레그램 DB 3개, 생쇼·전문가픽 등.
  - `archive_retired_bots_20261206` (12-06 은퇴 보관): `bots/cbot.py`, `lina_bot/sbo2.py`, 코인 전용 `core` 2개, 업비트 점검 감시, 전용 백테스트 17개·테스트 15개, `cbot`/`sbo2` systemd 유닛 등.
- **현재 저장소 내 남은 대표 은퇴 흔적:**
  - **코인(`cbot`):** `deploy/crontab.txt:60-61`(`update_coin_data.py`, `coin_global.py`), `deploy/sudoers-yeongam9`, `bot.sh`, `data_check.py:82-83`(`coin_backtest.db`/`coin_global.db`), `weather_board.py:130-149`.
  - **과거 봇(`sbo2`, `nbot`):** `bot.sh` (`KNOWN`, `watchdog`), `yeongam9-kiki.service` (`After=yeongam9-nbot.service`), `lina_bot/sbo2_trades.db`.
  - **텔레그램 모니터 (10-03 폐기):** 키키의 안내 전용 분기만 잔존.
  - **중단 크롤러/루프:** `intelligence/mbngold_crawler.py`, `intelligence/market_concentration.py`, `intelligence/day_trade_scout.py`, `lina_bot` 12-05 중단 루프 5종.

---

## 아라가 전수 조사 중 발견한 연결점 메모 (누리 전달용)

> 소제목 A~F 파일을 전수 대조하며 찾은 **실제 버그·리소스 누수·저장소 불일치**들이에요. (추정은 "추정"이라고 표시했어요.)

1. ✅ **(12-10 — 키움 테마 API 토큰 만료 시 다시 받아 1회 재시도 + 토큰 초기화가 공유본까지 지우게(12-07부터 '초기화해도 같은 무효 토큰 재사용' 버그였음). 체결강도·주기는 아래대로 12-19)** ⏳ **(누리 확인: 맞음 — sbot 테마 가산점 재료라 12-19 sbot 점수 묶음(안건 12)과 같이 손볼 것)** **섹터 모니터 체결강도 미수집 & 30초 주기 미작동 & 키움 오류 무복구 (`intelligence/sector_monitor.py:60, 147-148, 245, 490, 502` & `core/kiwoom_api.py:245-307`)**
   - `cntg_str` 컬럼에 실제 체결강도(`core/kis_api.py:421` `get_execution_strength`) 대신 거래량회전율 `vol_tnrt`가 들어가고 있어 `vol_ratio`와 값이 같아요.
   - `MOMENTUM_INTERVAL = 30` 상수가 미사용이고, `FLOW_INTERVAL = 60` 블록 + 끝 `sleep(30)` 구조 때문에 실제 수집 주기는 60~90초로 돌며, 장중 `theme_cache`도 비우지 않고 계속 쌓여요.
   - 또 `sector_monitor.db`에 삭제/정리 로직이 없고, `kiwoom_api.ka90001/ka90002`는 토큰 만료(`CODE=8005`) 시 `reset_token()` 없이 빈 리스트만 반환해요.

2. ✅ **(12-09 고침 — 추정 아니고 사실이었음: MTN·매경 라이브 영상 ID가 11-16부터 그대로라 다른 날 재추천이 전부 버려지고 있었음 → `UNIQUE(pick_date, video_id, stock_name)`로 표 다시 만듦(499건 그대로). `logs/mtn_video` 사흘 지난 영상·사진 자동 정리(5.0→3.6GB). GPU 동시 로드·mpegts 확장자는 그대로)** **유튜브 라이브 24시간 동일 방송 재추천 누락 & `cleanup_old_picks()` 미호출 & GPU 동시 로드 (`intelligence/youtube_*.py`, `mtn_video_capture.py`)**
   - `youtube_picks`의 `UNIQUE(video_id, stock_name)` 때문에, 24시간 스트리밍의 같은 `video_id`가 이틀 이상 이어지면 같은 종목이 다시 추천돼도 `INSERT OR IGNORE`로 빠질 수 있어요(추정).
   - `youtube_stock_monitor.cleanup_old_picks()`는 `youtube_daily_digest.py` 크론에서만 불리고, `logs/mtn_video/` 폴더엔 정리 로직이 없어 `.mp4`·프레임이 계속 쌓여요.
   - `live_record._concat()`은 출력이 항상 `-f mpegts`라 `.mp4` 확장자와 실제 컨테이너가 다르고, `07:00~08:20` 사이 `mtn_morning_brief`와 `youtube_live_monitor`가 각각 GPU Whisper `small float16`을 동시에 올릴 수 있어요(프로세스 간 GPU 락 없음).
   - `youtube_live_monitor.py:24-29` docstring("Whisper는 CPU")도 실제(`whisper_loader` GPU 우선)와 달라요.

3. ✅ **(12-10 — ai_usage WAL, 카드 판독 단가는 ai_usage 한 곳으로, 한투 토큰 파일 임시 파일→바꿔치기, 웹소켓 주석 ws:// 정정. 컨센서스 캐시는 sbot 점수 묶음(12-19)과 같이)** ⏳ **(작은 정비 — 나중에)** **`core/ai_usage.py` WAL 미설정 & 단가 하드코딩 잔재, `core/kis_api.py` 토큰 저장 & `consensus.py` 캐시 부재**
   - `ai_usage.db`는 `WAL` 모드가 없고 정리 로직이 없으며, `yt_av_test.py:205`, `mk_cards.py:238`, `mtn_video_capture.py:324`에 Haiku 5.5 단가(`0.10/0.50`)가 별도로 하드코딩돼 있어요.
   - `kis_api.py:202` `_tdat` 토큰 파일 저장은 `os.replace` 원자적 쓰기가 아닌 직접 `open("wb")`이고, `core/consensus.py`는 HTTP 캐시가 없어 종목 재조회마다 `timeout=8` 외부 호출을 해요.
   - `core/kis_websocket.py:21` 주석은 `wss://`라 적혀 있으나 실제 URL은 `ws://ops.koreainvestment.com:21000`이고, 재연결 시 `_approval_key` 재발급은 없어요.

4. ✅ **(12-09 — crontab 사본 갱신, data_check 코인 2줄 '의도적 중단'으로, 리뷰 팩 설명 6개 분야로. 12-12 은퇴 2단계 — `bot.sh watchdog`·RESTORE.md·sudoers·키키 서비스 사본·open-bot-logs 정리, /etc 유닛 삭제는 대장 sudo, 기록은 `docs/RETIRED.md`)** **운영·복구 스크립트 vs 12-06~12-09 현행 상태 불일치 6건 (`deploy/`, `bot.sh`, `scripts/`)**
   - **`deploy/crontab.txt`:** `11-06` 스냅샷이라 실서버의 `deploy/heartbeat.sh` (5분 주기)가 빠져 있고, 삭제/중단된 `mbngold_crawler.py`, `market_concentration.py`, 코인 크론 2종(`update_coin_data.py`, `coin_global.py`)은 아직 활성 줄로 남아 있어요.
   - **`bot.sh:162-186` & `restore.sh:72`:** `bot.sh watchdog`이 이미 지워진 `yeongam9-watchdog-sbo2.timer`, `yeongam9-watchdog-cbot.timer`를 호출해 복구 실행 시 없는 유닛 에러가 날 수 있어요.
   - **`deploy/RESTORE.md`:** `11-09` 기준이며 이미 지워진 `install_systemd.sh`·`yeongam9.target`과 은퇴한 `cbot` 업비트 IP 안내가 남아 있어요.
   - **`yeongam9-kiki.service` / `sudoers-yeongam9` / `open-bot-logs.desktop`:** 은퇴한 `nbot`, `cbot` 참조가 남아 있어요.
   - **`scripts/data_check.py:82-83`:** `backtestc/coin_backtest.db`, `coin_global.db`가 `allow=3`으로 남아 있어 코인 크론이 꺼지면 경고(`⚠️`)가 떠요.
   - **`scripts/make_review_packs.py:6`:** 실제 딕셔너리엔 6개 분야만 남았는데 상단 설명엔 아직 "7개 분야(cbot 포함)"로 적혀 있어요.
