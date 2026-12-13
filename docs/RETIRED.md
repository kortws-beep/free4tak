# 🗄️ RETIRED — 은퇴한 봇·엔진 한 장

> **왜 있나:** 대장 12-10 "은퇴 봇·엔진은 지우지 말고 한 장으로 — 되살리는 법 포함". 누리 기억(목차)에서 빼는 대신 여기 남김.
> **누가 고치나:** 누리 — 봇·엔진을 접거나 되살릴 때마다 갱신 (마지막: 2026-12-12 은퇴 2단계)
> **숫자 출처:** 각 봇 자체 장부(DB) 기준. 통합 장부(`~/k-bot/master_trades.db`)와 건수가 조금 다를 수 있음(수동 매도·정산 지연 기록 차이).

---

## 1. 은퇴한 매매 봇

| 봇 | 무엇이었나 | 운영 기간 | 성적(자체 장부) | 왜 접었나 | 코드·자료 위치 |
|---|---|---|---|---|---|
| **sbo2** (스윙봇2) | 한투 두 번째 스윙 계좌. VCP·키움 주도주 풀·유튜브·모멘텀 등 6슬롯 | 2026-06 ~ 09-22 | 223건 · **-170.8만** · 승률 25.6% (`~/k-bot/archive_retired_bots_20261206/data/sbo2_trades.db`) | 09-29 sbot×sbo2 통합(대장 결정) — 계좌는 daybot이 이어받음. 80점 미만 전손실 패턴(09-12 백테스트) | 코드 `~/k-bot/archive_retired_bots_20261206/`(lina_bot/sbo2.py 등) · git `a8154af` 직전 커밋에 원본 · 상태 `~/k-bot/archive_retired_bots_20261206/data/sbo2_state.json`(옛 보유 6종목 기록 — 실계좌 아님) |
| **cbot** (코인봇) | 업비트 코인 스윙 — 급락 감지(ATR 10분 창)·정체 교체·눌림목 sleeve·공포탐욕 야간 규칙 | 2026-05-11 ~ 12-05 | 311건 · **-10.8만** · 승률 55% (`~/k-bot/archive_retired_bots_20261206/data/cbot_trade_history.db`) — 대장 12-05 판단 때 기준 '7개월 -27만'(수수료·수동 포함) | 12-05 대장 "접고 주식 집중" — 하락장 구조적 손실, 펀딩비·급락반등 대체안도 6년 검증서 기각(11-12) | 코드 `~/k-bot/archive_retired_bots_20261206/`(bots/cbot.py · core/coin_dip_sleeve.py · coin_market_context.py · kiki_upbit_watch.py · 백테스트 10개) · git `a8154af` 직전 · 틱 `~/k-bot/archive_retired_bots_20261206/data/coin_price_ticks.db`(605MB) |
| **nbot** | 초기 단타·스윙 봇(키움+AI 점수) | 2026-05 ~ 06-11 | 294건 · **-118.1만** · 승률 48.3% (통합 장부) | 06-11 프로젝트 정리 때 폐기 — sbot·sbo2로 대체 | git `e002b8d`(프로젝트 정리 — nbot 폐기) 직전 · `~/k-bot/stock_bot/archive/` |
| **ebot** | (초기 실험 봇 — 자세한 기록 없음) | ~2026-05 | `archive/ebot_trade_history.db` | nbot과 같이 정리 | `archive/` |

### 되살리는 법 (sbo2·cbot 공통)
1. 코드: `~/k-bot/archive_retired_bots_20261206/`에서 원래 자리로 복사(또는 `git checkout a8154af~1 -- <경로>`).
2. 서비스: 보관 폴더의 systemd 유닛 사본 → `/etc/systemd/system/`에 복사 → `sudo systemctl daemon-reload` → `enable --now`(대장 sudo).
3. 연결: `bot.sh` BOTS·KNOWN · 키키 `kiki_data.get_active_bots()`·`!전체재시작` 목록 · 워치독 타이머 · sudoers 줄 · `open_bot_logs.sh` 다시 넣기.
4. **cbot만:** 업비트 Open API 허용 IP에 서버 공인 IP 등록(`deploy/RESTORE.md` 옛 1번) · 키키 업비트 감시 되살리기.
5. **sbo2만:** 계좌를 지금 daybot이 쓰고 있음 → 같은 계좌로 못 살림(새 계좌 또는 daybot 정리 먼저).
6. 테스트: 보관 폴더 tests 15개를 `tests/`로 → `tests/run_all.py` 전부 통과 확인.

---

## 2. 은퇴·중단한 엔진·기능

| 엔진·기능 | 무엇 | 언제·왜 | 지금 상태 / 코드 | 되살리는 법 |
|---|---|---|---|---|
| **090930 타점** | 09:00~09:40 키움 조건검색식 파이썬판(3/3 포착) | 10-26 파이썬판 대조 후, daybot 소스·알림 **꺼 둠** — 대장 "국면 35% 넘으면 켜기" | `intelligence/scan0909.py` 남아 있음(대장은 키움 레이더로 계속 씀) | 국면 35%↑ 때 daybot 소스·알림 다시 켜기(다시 켤 때 소스 분리 — NOW '그대로 둠') |
| **VCP 신호** | 변동성 수축 패턴 매수 신호 | 08-15 sbo2 매매에서 빼고 09-12 07:20 리포트·!스윙·lina_backtest에서도 제거 — 성과 없음 | 모멘텀 스캐너 관문으로만 남음 | — |
| **텔레그램 수집기** | 텔레그램 채널 종목 언급 수집·생쇼 교차 | 10-03 개인 계정 탈취 시도 → 의존 코드 전면 삭제(`35d0e85`) | 코드 없음 · 세션 파일 `~/k-bot/archive_20261205/` | 새 계정·별도 API 앱으로만(보안 먼저) |
| **시장폭 자동 정지** | 09:19 시장폭 <50%면 sbot 서비스 정지(cron) | 10-20 대장 결정으로 cron 끔 — 날씨판·장중 감지가 대체 | `intelligence/market_safety_stop.py` 남아 있음 | crontab 줄 다시(대장) |
| **대형주 쏠림 지수** | 대형주 쏠림 관찰(09:30 리나 브리핑) | 12-05 수집 중단 — 날씨판이 대신 | `intelligence/market_concentration.py`·`.db` | 리나 09:30 루프 다시 |
| **투매 매수 알림·바닥 재시험** | 리나 15:40 투매 계산 → 매수 알림 | 11-20 폐기 — 고무공·널뛰기 규칙으로 진화 | `intelligence/capitulation_alert.py` — 15:40 계산은 sbot 안전장치용으로만 남음 | — |
| **cbot 눌림목 sleeve** | 코인 급락 눌림 매수 | 11-12 `NEW_BUY=False` → 12-05 cbot과 같이 은퇴 | 보관 폴더 `core/coin_dip_sleeve.py` | cbot과 같이 |
| **MBN골드 생쇼 추천 크롤러** | 14:30 이후 MBN골드 생쇼 전문가 추천 종목 파싱 | 크론에서 빠져 있음(12-12 확인 — 생쇼 픽은 sbo2 교차 소스였음) | `intelligence/mbngold_crawler.py` 파일만 남음(크론 없음). 리나 07시 뉴스의 MBN골드 폴백(`fetch_mbngold_async`)은 별개로 살아 있음 | 크론 줄 다시(대장) |

---

## 3. 은퇴 2단계 정리 기록 (12-12)

- 저장소: `bot.sh` 워치독·KNOWN에서 sbo2·cbot 뺌 · `deploy/RESTORE.md` 업비트 IP·cbot 줄 정리 · `deploy/sudoers-yeongam9` cbot 줄 뺌 · 키키 서비스 사본 `After=` nbot → sbot·daybot · 키키 `!h`·관심 HTS 동기화가 sbo2를 안 건드림 · 도움말 sbo2·코인 줄 정리.
- ✅ 대장 sudo(12-12 완료·확인): /etc의 sbo2·cbot 서비스·워치독 타이머·`yeongam9.target` 삭제 · sudoers(cbot 줄 없음)·키키 서비스 사본 설치 · `watchdog_sbo2.sh`·`watchdog_cbot.sh` → `~/k-bot/archive_retired_bots_20261206/root_scripts/`.
- ✅ **12-13 2단계 완료:** DB·상태 파일 7개(cbot_trade_history·cbot_ai_cache·coin_price_ticks·cbot_state·sbo2_trades·sbo2_trade_history·sbo2_state) → `~/k-bot/archive_retired_bots_20261206/data/` · 지난 성적(`!c성과`·`!전체성과`·성과표·엔진 대항전·buy_feature_analysis 백테스트)은 `core/retired.hist()`로 보관 폴더를 읽음 · 살아 있는 화면(키키 상태·AI 대화 맥락·모닝 브리핑 '스윙봇2' 줄·코인 손익 변동 감시·통합 장부 동기화·본절 매도 스크립트·수동매매 고치기·저녁 성적표 눌림목 함수·점검표)은 은퇴 봇을 안 읽음 · 날씨판 코인 층 공포탐욕은 `alternative.me` 직접(전엔 cbot 상태 파일 값 9에 멈춰 있었음).
- 일부러 남긴 것: `weather_board` 1층의 비트코인 5일 지표(판정 점수가 바뀌어 평가 주말에 결정 — 아라 12-12 지적) · sbot `pending_cmd` `"buy"` 처리(키키 라우터 없음, 3호 봇 때 재사용 검토) · 키키 `cmd_cbot_*` 함수 본문(라우터는 안내만, 되살릴 때 씀).
- **되살릴 때 2단계 되돌리기:** 보관 폴더 `data/` 파일을 원래 자리(루트·`lina_bot/`)로 옮기고, 키키 `BOT_STATE_FILES`·`master_db` 동기화 표·`sell_at_breakeven.STATE`에 cbot·sbo2를 다시 넣기(`git show` 이 커밋으로 원래 줄 확인).
