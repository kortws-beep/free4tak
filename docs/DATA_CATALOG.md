# 영암9 데이터 지도 (DATA_CATALOG)

> 2026-11-14 처음 작성(대장 요청: "생성되는 데이터 체크리스트 — 백테스터·서버 재설치·이어받는 사람용").
> **데이터를 새로 쌓거나 멈추면 이 문서와 `scripts/data_check.py`의 CATALOG를 같이 고칠 것.**
> 점검: `venv/bin/python scripts/data_check.py` → 표마다 마지막 기록 날짜 ✅/⚠️/❌.

---

## 0. 원칙 (대장 지정)

1. **들어오는 건 전부 저장한다.** 화면·디스코드로만 흘려보내지 않는다(11-14). 나중에 하락장·횡보장·상승장별 패턴을 보기 위해서다.
2. **출처는 줄마다 구분한다.** 어느 소스·기능·그룹에서 왔는지, 왜 수집했는지를 기록한다. 여러 소스를 한 목록으로 합치더라도 출처 칸은 지우지 않는다(11-14).
3. **같은 종목이 하루에 여러 번 뜨면 그날 최초 1번이 기준이다.** 백테스트는 종목·날짜별 첫 신호 시각과 가격으로 한다. 다음 날 다시 뜨면 그날의 최초 1번을 따로 센다.
4. **dbot 검증은 당일 승부 기준이고, 분봉으로 한다.** 일봉으로는 몇 시에 샀고 손절과 익절 중 무엇이 먼저 닿았는지 알 수 없다.
5. **매수 전날까지의 정보만 특성으로 쓴다.** 산 뒤의 정보가 섞이면 미래를 보고 고른 착시가 생긴다.
6. **테스트는 실제 DB에 쓰지 않는다.** 테스트 중 통합 거래 DB는 `YEONGAM9_MASTER_DB` 임시 경로를 쓴다(11-13 사고 뒤 정함).
7. **★ 12-29 자료 출처 우선순위(대장):** 한투·키움·LS **셋 다 있는 자료 → LS** · 키움·LS에 같이(비슷하게) 있는 자료 → **LS** · 그 증권사에만 있는 자료 → **그 증권사**(예: 키움 조건검색·통합 수급 ka10045, 한투 주문·계좌). 이유: 키움 앱 키는 아이디당 1개라 리나 매매·daybot 조건검색에 아껴 둠(새 토큰 = 앞 토큰 무효 8005), LS는 다시 받아도 같은 토큰(12-29 시험). **옮기기 전 1~2주 키움·LS 병행 대조**로 '같다/비슷하다'를 숫자로 확인한 것만 LS로.
8. **★ 12-29 밤 대장 — 기본 자료 = 3사(한투·키움·LS), 야후·네이버 등은 부족분만:** "VBT에 국한하지 말고 3개 증권사에서 쌓이는 데이터를 운영 봇·VBT·키움 쪽까지 기본으로, 부족분은 야후·네이버 등에서 — 자기 밥벌이가 달린 쪽이 더 정확하고 많다." → 국내 시세·지수·수급·수정주가·테마는 **증권사가 1순위**(첫 사례: 한국 지수 야후 12-24 멈춤 → LS `t1514`로, 12-29) · 야후는 해외 지표(미국 지수·금리·원자재·코인)처럼 증권사에 없는 것 · 네이버는 재무 요약·컨센서스처럼 없는 것 + 대조용. 새 수집기는 3사에 있는지부터 보고, 없을 때만 바깥.
9. **★ 2027-01-01 3사 역할 분담 확정(대장):** 표·이전 순서는 [`docs/DATA_ROLES_3SA.md`](DATA_ROLES_3SA.md) — 당일 부각 = LS · 섹터 테마 ~1-13 대조 뒤 LS · 20:10 통합 수급 1월 중순 2주 대조 뒤 LS · 포털 국내 자료 3~5순위 1월 중순~말 LS · **외국인 대표 칸 = 외인계(등록+기타)**, 등록외국인도 저장, 외국계 창구와 섞지 않음

**표에 쓰는 기호**

| 기호 | 뜻 |
|---|---|
| 🔒 | 다시 받을 수 없다(그 순간의 관찰 기록). 백업이 생명이다. |
| 🔁 | 나중에 외부에서 다시 받을 수 있다(일봉, 분봉은 약 1년치, 공시 등). |

---

## 1. 매매 기록 (봇이 쓰는 것)

| 파일 · 표 | 내용 | 쓰는 곳 | 출처 칸 | 보존 |
|---|---|---|---|---|
| `master_trades.db` · master_trades | 3봇 통합 매도 기록. 저녁 성적표·합산 손실 한도·대시보드가 이걸 본다. | 각 봇 매도 시 `core/master_db.py` | bot_type, buy_tag, is_partial(분할 매도 여부) | 🔒 |
| `master_trades.db` · master_positions / master_risk | 통합 보유 현황, 일일 손실 한도 상태 | 각 봇, `unified_risk` | bot_type | 🔒 |
| `sbot_trade_history.db` · trades | sbot 매매(5-18~) | `core/sbot_db.py` | buy_tag·grade(슬롯 출처), '수동' = 대장이 직접 산 걸 봇이 넘겨받은 것 | 🔒 |
| `sbot_trade_history.db` · candidate_log | **sbot 후보(11-14~)** | `sbot._run_analysis`·`_get_unified_candidates` | grade(출처 슬롯), mode = scored(풀 전체 점수) · buy(매수 판단) · observe(슬롯이 찼을 때 30분마다 관찰) | 🔒 |
| `daybot_trade_history.db` · trades / candidate_log | daybot 매매(9-30~), 후보(10-06~, 호가·시세 원본 포함) | `core/daybot_db.py` | buy_tag, source_tier, skip_reason | 🔒 |
| `account_ledger.db` · fills / orders | daybot·sbot 계좌 **모든 체결**(증권사 원본 TTTC0081R, 26-09-07~) + 주체(봇·리나·대장), 리나 주문 기록 | `core/account_ledger.py`(리나 20분 동기화) | actor, why, odno | 🔒 |
| `intelligence/anchor_pairs.json` | ⚓ 미국 닻별 1년 데이터상 같이 움직인 한국 종목(통계 동반, 🌀 고베타 표시용) | `backtest/anchor_check.py --extras`(리나 토 07:30) | date | 🔁 다시 계산 가능 |
| ~~`cbot_trade_history.db`~~ → `~/k-bot/archive_retired_bots_20261206/data/` (12-13 보관) · trades / dip_trades / candidate_log | 코인 매매, 눌림목 주머니, **후보(11-28~)** — 기술 조건 통과해 AI 점수 받은 코인 전부(가격·AI 원점수·최종·임계치·공포탐욕·BTC·펀딩·RSI·거래량·결정) | cbot | decision = buy·buy_fail·ai_low·avoid·no_cash | 🔒 |
| `lina_bot/three_month_leader_log.db` · manual_watch_log | 리나등록(대장 수동 종목) 익절·해제 이벤트 | lina_bot | event | 🔒 |
| 상태 파일 `*_state.json` | 봇의 현재 상태(보유·일시정지·명령 IPC) | 각 봇(`common_utils` 잠금) | — | 운영용, 기록 아님 |

---

## 2. 신호·관찰 (리나가 쌓는 것) — 대부분 🔒

모두 `lina_bot/three_month_leader_log.db` 안에 있다.

| 표 | 내용 | 주기 | 출처 칸 |
|---|---|---|---|
| leader_obs | 주도주검색식3 파이썬판. 통과와 탈락 모두, 탈락 사유(fails)까지 기록 | 장중 | path, passed, fails |
| danta_obs | 단타000 파이썬판 | 장중 | passed, fails |
| tml_obs | 3개월수급 당일주도주 | 09:00~12:00, 3분마다 | passed, others_ok |
| obs0909 | 090930 타점 | 09:00~09:40 | passed, fails |
| kiwoom_cond_log | 키움 조건검색 실제 결과 | 장중 | tag(검색식 이름) |
| sector_obs / sector_alerts | 섹터 순위(3분마다), 대장·2등 알림 | 장중 | grp, role |
| theme_open_obs / theme_pre_top | 본장 테마 순위, 프리장 테마 상위 종목 | 08:30~15:15 | rank |
| market_regime | 국면(20일선 위 종목 비율). 35% 미만이면 하락장 | 매일 | n(계산에 쓴 종목 수) |
| market_index / investor / program / futures / updown / raw | 지수·투자자별 수급·프로그램·선물·등락 종목 수 | 18:30 | idx, market |
| kofia_funds / kofia_credit | 예탁금·미수·반대매매·신용·대차 | 매일 | — |

**리나 보관함 `lina_bot/lina_archive.db` (11-14~)**

| 표 | 내용 | 출처 칸 |
|---|---|---|
| messages | 리나가 보낸 메시지 원문 전부: 브리핑, MBN 전략, 끼 알림, 검색식·섹터 알림, 명령 응답 | **source**(보낸 리나 기능 이름, 코드가 자동 기록), tag(첫 줄 [꼬리표]), channel |
| quotes_1m | 관심그룹 1분 시세(가격·등락률·고가·누적 거래대금·거래량). 장중 매분. | **grp**(한투 관심그룹 이름: isee5·끼·v알림), provider |

**신호 종목 분봉 `backtest/data/minute_cache.db` (11-14~)**

| 표 · 뷰 | 내용 |
|---|---|
| signal_targets | 리나 16:05 수집 대상 종목과 **"왜 받았나"**: 검색식 이름 또는 `daybot후보:<소스>`·`daybot매수:<소스>`·★12-13 `sbot후보:<소스>`·`sbot매수:<소스>`, 신호 날짜·시각. 출처마다 그날 첫 시각을 남긴다. 신호 날 포함 3거래일 동안 따라간다. |
| signal_first_of_day(뷰) | 출처와 상관없이 종목·날짜별 **최초 신호** 시각과 그 출처. 원칙 3에 따른 백테스트 기준이다. |

---

## 3. 뉴스·방송·공시

| 파일 · 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| `intelligence/kind_disclosure.db` · disc / detail | 거래소 KIND 공시(수주·실적·자사주·증자), 자사주 상세 | 리나 30분마다(08:00~18:30) | 🔁(KIND) |
| `intelligence/feature_news.db` · news | [특징주] 뉴스(시각 포함) | 리나 30분마다 | 🔒(검색 노출이 바뀜) |
| `intelligence/news_ledger.db` · kis_news | ★ 12-12 한투 '뉴스 제목'(키움 영웅문 뉴스 창과 같은 인포스탁 '증시요약(1~10)'·종목별 특징 기사·연합 등 언론 10여 곳·거래소/코스닥 공시) — 기사마다 관련 종목 코드(codes)·이름. 제목만(본문 X). `news_ledger.stock_history(코드)` = 종목별 이력 | 리나 매일 24시간 10분마다(한투가 최근 2,000건만 보여 줌) | 🔒(지나면 못 받음) |
| `intelligence/news_ledger.db` · weather_news | ★ 12-12 날씨판 뉴스 층(07:10·08:55·11:50 · ★01-02~ 휴일 20:00 3차 + 세이브 속보 재료)이 읽은 기사 전부 + AI에 들어갔나(used) — 예전엔 점수만 남기고 버림 | 키키 날씨판 | 🔒 |
| `~/다운로드/대장/생활/daejang_life.db` · todo / ledger(+to_account·fixed_id 12-27) / ledger_fixed·ledger_fixed_skip(고정 지출 12-27) / farm_plot / farm_log / farm_photo / glucose | ★ 12-22 **대장 개인**(봇·주식 무관): 할 일·일정 · 가계부(생활비 전부+주식 계좌 입출금) · 농사 일지·사진(`farm_photos/YYYY/MM/`) · ★ 12-25 🩸 혈당(date·slot 식전/밤·value mg/dL·memo, 같은 날 같은 때 덮어씀) ⚠️ 개인 정보(건강) | 대시보드 `/todo` `/money` `/farm` `/sugar`(PIN 매번) | 🔒 |
| `intelligence/news_ledger.db` · theme_trend / theme_issue | ★ 12-21 인포스탁 **오전장·오후장 테마동향**(한투 HTS HTML) — theme_trend: 날짜·장·강세/약세 테마 목록(JSON) · theme_issue: 특징 테마별 상승/하락·한 줄 이유·▷상세·관련 종목(JSON) — **"테마가 왜 올랐나/떨어졌나" 장부** | 대장 📥 붙여넣기 HTML 올리기(`paste_ingest.parse_theme_trend`·`save_theme_trend`) | 🔒 |
| `intelligence/news_ledger.db` · manual_theme | ★ 12-12 manual_feature '이유'에 하이쿠가 붙인 테마(theme·theme2) — 월별 단골 테마 비교용 | `feature_theme_tag.py` 한 번(이어서 돌리면 빈 줄만) | 🔒 |
| `backtest/data/feature_hist.db` · ohlcv | ★ 12-12 대장 수기 특징주 종목 2,042개 일봉(2019-07~2022-03, 2024-12~2025-04, FinanceDataReader) — 특징주 백테스트용 | 한 번 받음 | 🔁 |
| `intelligence/holdings_review.db` · review | ★ 12-17 대장 📋 보유 점검: 키움 보유 종목별 수량·평단·기준가·신용 · 누리 판정·한 줄 · 아라 판정·대응 플랜 · 근거(JSON) · 정리 시각·메모(정리해도 지우지 않음 — 이무기 교훈) ⚠️ 대장 보유 정보 | 누리(분석 `scripts/holdings_report.py` + 아라 플랜 합침) · 대시보드 [정리] | 🔒 PIN |
| `intelligence/kiwoom_flow.db` · flow | ★ 12-17 대장 "자료는 키움에서 — 프리·애프터 외국인·기관도": **키움 ka10045 통합(KRX+NXT)** · ★ 12-25 대상 = 관심그룹·후보·S7 **+ 시총 1,000억↑**(약 1,300종목, 매일 ~11분, 1년치 채움 — 대장 "시총 1,000억 이상 데이터 축적") 종목별 기관·외국인 순매수(주)·통합 종가·외국인 한도소진율 — 대장 키움 [0258]과 같은 숫자(한투 일봉 수급은 KRX만이라 다름). 관심 종목(💎와 같은 약 370), 1년치 채움(25-12-17~), 거래일 20:10 최근 10일 덮어쓰기 → 평가서 🧲 수급 연속성 | `kiwoom_flow.run_daily`(리나 `fair_value_loop` 20:10) · `backfill` | 🔒 |
| `intelligence/low_pbr_watch.db` · mcap | ★ 12-25 전 종목 시가총액(week·code·name·mcap_eok) — 저PBR 주간 갱신(월 16:40) 때 같이 저장 · 키움 통합 수급 대상(1,000억↑) 고르는 데 씀 | `low_pbr_watch.rebuild` → `mcap_codes(1000)` | 🔁 |
| `intelligence/broker_view.db` · opinion / estimate | ★ 12-15 대장 '얹혀가기': 한투 증권사별 투자의견(date·code·broker·opinion·prev_opinion·target·prev_close — 날짜별, 12-15에 1년치 과거 채움, 같은 줄 중복 안 쌓임) · 종목 추정실적 매일 찍기(연도 칸·output2/3 원본 JSON·올해/내년 추정 영업이익 op_this_e·op_next_e) — 목표가 상향·하향 뒤 주가, 🔻 피크아웃 검증 재료 | 리나 `fair_value_loop` 06:30(`broker_view.run_daily`), 과거 `broker_view.py backfill` | — | 🔒 |
| `intelligence/fair_value.db` · fair_value_daily / group_mult | ★ 12-15 💎 적정주가 3눈금(대장·아라 설계): 종목별 ① 영업이익 배수(기준 이익·배수·기준 그룹) ② 약식 S-RIM(BPS·ROE) ③ 증권사 목표가(작성일) · 괴리%·딱지·배지 · src(am 아침 원본 / late 장중 늦게 / eod 16:05 봇 매수 보충 / now 화면에서 처음) — 2단계(봇 고평가 거름망) 검증 재료, 네이버는 지금 값만이라 과거는 못 만듦 · group_mult = 날짜별 업종 배수 중앙값 · ★ gauge_bias = 날짜별 눈금 괴리 중앙값(딱지는 rel_* = 그 중앙값 대비, 대장 'S-RIM 괴리감') · ★ ③ 목표가 = 한투 증권사별 최신(6개월) 평균(cons_src '한투 n곳', 없으면 '네이버') | 리나 `fair_value_loop`(거래일 06:30·16:05), 대시보드 📰 종목 | — | 🔒 |
| `intelligence/news_ledger.db` · manual_feature | ★ 12-12 대장 수기 특징주 엑셀(2019-08~2025-02, 15,265건 · 코드 12,622건 매칭, 이름 바뀐·상폐 종목은 코드 없음) — 날짜·정규장/시간외/장마감공시·등락률·거래대금·이유. 원본 `intelligence/manual_archive/`(git 제외, 백업 포함) · ★12-15~ 대장이 키움 인포스탁 특징주를 대시보드 📥 붙여넣기(`/paste`)로 이어 붙임(출처 '대장 키움 인포스탁 … 붙여넣기', 등락률·거래대금 빈칸, 같은 날·코드 중복 막음) · ★12-16~ 한투 HTS HTML 파일 올리기(출처 '대장 한투 인포스탁 … HTML 파일 올리기') | `news_ledger.py manual <xlsm>` 한 번 + `paste_ingest.save_features` | 🔒 |
| `intelligence/hk_consensus.db` · reports | 한경 컨센서스 리포트(목표가·의견) | 리나 30분마다 | 🔁 |
| `intelligence/news_sentiment.db` + 루트 `news_YYYYMMDD.csv` | 키워드 뉴스·감성 분석 | cron 07:50 `news_crawler.py` | 🔒 |
| `~/다운로드` 세이브티커 장전 PDF·**마감 리포트 ODT**(11-29~) + `logs/saveticker_close/날짜.txt` | 대장이 새벽 5~6시 받아 둠 — 07:10 날씨판 1차 뉴스 층 재료(`intelligence/saveticker_files.py`), [경제지표]는 이벤트 허브로, 마감 리포트는 날짜별 텍스트 보관 | 대장 수동 다운로드 · news_weather·event_hub | 파일 이름 | 🔁 |
| `intelligence/low_pbr_watch.db` · picks / daily / returns | **저PBR 추적(12-03~)** — 주가 누르기 방지법(PBR 0.8 미만 상속·증여 평가, 2028~) 대상 중 3년 연속 영업흑자·시총 3,000억↑만(월요일 다시 고름, 첫 목록 176종목) · 매일 종가·PBR 근사 · 주주환원 공시(자사주 취득·소각·배당·기업가치 제고, kind_disclosure에서). 검증 뒤 방패 한 자리 후보(대장) | `intelligence/low_pbr_watch.py`(리나 16:40, `!저PBR`) | date | – |
| `intelligence/morning_picks_history.db` · picks | **오늘의 후보 날짜별 기록(12-02~)** — 고무공·반도체·반작용(06:00, 전일 종가)·방패(09:10) 통째(JSON) + 개수(💎·👀) = '회복 온도계'(💎가 줄면 업종 회복). 그 전엔 morning_picks.json 덮어써서 기록 없음 | `intelligence/morning_picks.py`(리나 06:00·09:10) | date | – |
| `intelligence/save_alerts.db` · alerts / sources | **세이브티커 알림(12-01~)** — 서버 크롬 데스크톱 알림(D-Bus)에서 세이브 알림만(30초 중복 제거, 카더라 표시·세이브 자체 리포트 구분) + 뉴스 알림은 원래 기사 역추적(네이버 뉴스 API 원문 주소·첫 원문 본문 3천 자 / 구글 뉴스 RSS 출처). 날씨·달력 반영은 아직 X(정확도·중요도 분석 뒤) | `intelligence/save_alerts.py`(리나 듣기 스레드 + 2분마다 역추적) — 서버 크롬이 켜져 있어야 함 | ts | 🔒 |
| `intelligence/sector_engine.db` · infostock_theme / infostock_member | **인포스탁 테마(11-30~)** 265개·구성 종목(약 2,370종목) — 키움 REST ka10106(테마 목록)·ka10107(테마 종목, 본문 {"code"}) POST /api/dostk/thme | `intelligence/infostock_themes.py`(섹터 엔진 daily, 월요일 주 1회 덮어씀) | updated_at | 🔁 |
| `intelligence/sector_engine.db` · kiwoom_theme_member | ★ 12-22 키움 테마(sector_monitor의 theme_cd) **전체 구성종목** — 139개·874줄(키움 ka90002) · 테마 이름 사전(`scripts/theme_dict.py`, 키움↔인포스탁↔관심그룹 짝)용 | 누리 한 번(12-22) — 2차 때 주기 갱신 정함 | updated_at | 🔁 |
| `intelligence/sector_engine.db` · placement / seen | **섹터 엔진 장부(11-29~)** — 종목 → 섹터·위치(공정·밸류체인·사업모델)·꼬리표(고객사)·설명·출처. 자동 출처(한투관심그룹·semi_map·robot_map·누리정리)는 매일 다시 읽음, 사람이 정한 건 그대로. seen = 들어온 종목(sbot·daybot 후보·리나 등록) → 자리 없으면 미분류 대기열 | `intelligence/sector_engine.py`(리나 16시 이후 하루 한 번), `!분류 종목`·`!미분류` | source | 🔁 |
| `intelligence/event_hub_state.json` | event_hub가 이미 읽은 세이브티커 PDF·MTN 날짜(중복 방지) | event_hub | — | 🔁 |
| `backtest/data/etf_daily.db` · daily | 섹터 ETF·방패 개별주·관심그룹 종목 10년 종가(네이버) — 이벤트 검증용 캐시 | `backtest/event_sector_validate.py`·`event_stock_check.py` | code | 🔁 |
| `intelligence/mtn_morning.db` + `logs/mtn_morning/*.txt` | MTN 아침 방송 받아쓰기(원문)와 요약, 이벤트 섹터 | cron 05:54 `mtn_morning_brief.py`(Whisper GPU) | 🔒 |
| `intelligence/mtn_screen.db` · screens / theme_lists + `logs/mtn_video/` | MTN 아침 **화면**(표·자막) 하이쿠 판독 전부 + 분야·공급망 묶음 표 종목(in_groups=우리 관심그룹에 있나) — 지도·분류 재정립 재료 | 리나 05:58 `mtn_video_capture.py daily`(녹화 06:00~08:11) | 🔒 |
| `intelligence/mk_cards.db` · cards + `logs/yt_av_test/` | 매경 아침 **'일발장전' 화면 추천 카드** — 날짜·종목·코드·kind(추천/성과=지난 추천 자랑 카드)·매수·목표·손절·출연자·카드 뜬 시각·원문(raw). 말 받아쓰기보다 정확(12-07~09 시험 진짜 추천 2개씩) · 대시보드 🎯 후보 📺 매경 카드 · 영상은 3일 뒤 지움 | 리나 07:50 `mk_cards.py daily`(녹화 07:58~08:52 영상만, 하이쿠 약 $0.11/일) + 종일 `youtube_live_monitor`(07~20시, 받아쓰기 '목표가·손절가' 시각 앞뒤만 카드 읽기, channel 매경/MTN, 약 $0.5/일) (12-09~, 12-07·08은 시험 결과 채움) | 🔒 |
| `intelligence/manual_daily.db` · kiwoom_daily / daily_total | **대장 키움 수동매매 당일 내역**(종목·신용 여부·매수/매도 평균·수량·금액·수수료세금·손익·수익률) + 날짜별 합계 — 대장이 키움 화면 캡처를 주면 누리가 옮겨 적음(분석용, 12-10~) · ★12-17~ **키움 API 자동**(ka10074 합계·ka10170 종목별, 리나 15:45·20:05, `kiwoom_ledger.py`) — 대장 메모는 보존 · ★12-23 `seq` 칸(같은 날 같은 종목 여러 줄, 키(date, name, seq)) — 예전엔 뒤 줄이 앞 줄을 덮었음, 12-17~23 다시 받아 복구(12-22 서연이화·더즌 2줄씩) · 종목 줄 합은 하루 합계와 몇만 원 다를 수 있음(수수료·세금 반영 차이, 하루 합계가 정답) | 누리(대장 캡처) | date | 📝 |
| `intelligence/manual_daily.db` · eval_picks | ★ 12-15 **실전 검증 장부** — 대장 "앞으로 되도록 한 종목씩 사서 실전 검증"(🧾 평가서·💎 3눈금 보고 산 종목): 날짜·종목·평단·수량·고른 이유·딱지·배지·한 방향 판정·✅/⚠️ 개수·산 때 평가서 전체(snapshot JSON) → 나중에 5일·20일 성적을 붙여 평가서 검증 첫 표본으로. 1호 = 12-15 엠케이전자 | 누리(대장 말) | date | 📝 |
| `intelligence/ai_usage.db` · calls | AI(클로드) 호출마다 날짜·기능(부른 파일:함수)·모델·입력/출력 토큰 — 어디서 돈이 나가나 · 보기 `venv/bin/python core/ai_usage.py 7` | common_utils.extract_claude_text 자동 + 직접 부르는 6곳 (12-08~) | 🔓 |
| `intelligence/us_intraday.db` · ticks / alerts | 우리 장중(09:00~15:20) 1분마다 미국 23시간 거래 QQQ·SMH·NQ 선물 + 닛케이·대만 + KODEX200·코스닥150, 장중 날씨 하향 관찰 알림 — 누가 먼저 움직였나 분석용 · ★ 12-25 release_obs: 걸린 뒤 두 지수 저점 +0.7%↑ & 나스닥 선물 10분 안 빠짐 = '여기서 풀었을 것'(기록만, 01-16 실전 결정) · ★ 12-15 09:00 첫 기록은 개장 전 값(국내 지수 전날 종가·한투 BAQ 지난 값)이라 기준·고점 계산에서 뺌 | 키키 `kiki_system.us_watch_once` (12-07~) | 🔓 |
| `intelligence/youtube_picks.db` · youtube_picks / telegram_buzz + `logs/youtube_live/` | 유튜브 라이브 종목 추출과 받아쓰기 원문(60일 보관), 방송 텔레그램 코너 — MTN·매경(토마토는 12-05 중단), 추천 전문가 expert(12-05~) | `youtube-live` 서비스 | 🔒. 출처 칸은 channel, video_id |
| `intelligence/ai_momentum_picks.db` | AI 모멘텀 스캐너 픽(08:55·오후)과 7·14일 판정 | lina | 🔒 |
| `intelligence/expert_picks.db` | mbngold 전문가 픽 | cron 14:30 | 🔒 |
| `intelligence/macro_calendar.db` | FOMC·금통위 일정(48건) | 수동 | 🔁 |

---

## 4. 시세·장중 흐름

| 파일 · 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| `lina_bot/kr_theme_finance.db` · kr_stock_daily_data | 전 종목 일봉과 외인·기관 순매수. **키가 종목 이름**이다. | cron 20:10 `collect_daily_data.py`, 20:30 `backfill_investor.py` | 🔁 |
| `lina_bot/kr_theme_finance.db` · kr_stock_master / kr_theme_stocks | 종목 코드↔이름, 테마 구성 | 매주 월 07:50 `update_stock_master.py` | 🔁 |
| `backtest/data/backtest_data.db` | 백테스트 일봉 200종목(2024~), 시장 메타, **주도 섹터(AI 판정)** | cron 20:40 `fetch_history_fdr.py`, 16:30 `build_sector_db.py` | 일봉 🔁, 섹터 판정은 재생성 가능 |
| `backtest/data/feature_ohlcv.db` | 특성 분석용 일봉 캐시(네이버) | `buy_feature_analysis.py`가 필요할 때 받음 | 🔁 |
| `backtest/data/minute_cache.db` · bars | 한투 1분봉(가격·고가·저가). 신호 종목은 16:05 자동, 나머지는 백테스트하면서 받음 | `daybot_replay.MinuteStore` | 🔁 약 1년치만 받을 수 있음. 오래된 건 🔒 |
| `backtest/data/minute_vol.db` | 1분봉에 거래량 포함 | 백테스트(`feature_stock`·`disclosure_stock`) 실행 때 | 🔁 |
| `backtest/data/nxt_premarket.db` | NXT 프리장 시세 | `premarket_nxt_collect.py`(수동 실행, 10-29까지) | 🔒 |
| `intelligence/intraday_flow.db` | 장중 잠정 수급(라운드별), 거래원(외국계 창구·상위 5 창구) 스냅샷 — 대상: 거래대금 100억↑ + ★12-14 리나 등록 대장 종목 전부 | 리나 15:45, 거래원 09:30~15:50 | 🔒 |
| `intelligence/sector_monitor.db` | 키움 테마 흐름, 테마 안 종목 모멘텀(분 단위) | `yeongam9-sector` 서비스 | 🔒 |
| `intelligence/ls_theme.db` | ★ 12-30 LS 이전 2단계 **병행 수집**(바꾸진 않음) — theme_flow(정규장 1분마다 LS `t1533` 테마 264개 평균 등락·상승 비율·거래 증가) · theme_member(10분마다 상위 10 테마 `t1537` 구성종목 시세·시총) → 섹터 수집기(키움 ka90001·ka90002)와 1~2주 대조 | `yeongam9-sector` 안 당일 부각 스레드 | 🔒  · ★ 01-02 **대조 표 추가**(`ls_theme_cmp.py`): `ls_members`(LS 테마 264개 구성 6,516줄 — 주말에 다시) · `theme_map`(키움 테마 ↔ LS 테마, 소속 종목 포함률 0.5↑·3종목↑, 98/142 짝) · `cmp_day`(리나 15:45 — 10분마다 키움 상위 10 vs LS 상위 10 겹침·상위 3·키움 1위가 LS 상위 5 안 비율) · ※ 12-30 21:20에 넣어 **1-4 개장부터 첫 자료**(12-31·1-1 휴장) → 판정은 10거래일 채운 1-16 무렵 |
| `intelligence/hot_pick.db` | ★ 12-29 ⚡ 당일 부각(대장 키움 단타용·봇 X) — snap(08:00~15:20 1분마다 **LS t1441 등락률 상위 800**·통합/프리장 NXT — 12-29 LS 이전, 실패한 분만 키움)·snap_kw(키움 ka10027 대조, 09:30·11:00·14:00)·surge(키움 10분 급증 — LS 이전 뒤엔 키움으로 받은 분만)·cards_extra(첫 ④ 계단 돌파 기록)·inv(09:20~14:20 10분마다 장중 외인·기관 순매수)·cards(①~⑥ 카드 JSON) | `yeongam9-sector` 안 스레드(`intelligence/hot_pick.py`) | 🔒 |
| `intelligence/market_concentration.db` | 대형주 쏠림 스냅샷, 시장 요약 | cron 09~15시 30분마다 | 🔒 |
| `intelligence/low_pbr_watch.db` · picks2 | ★ 12-25 **💰 저PBR2** — 시총 1,000~5,000억 & 0<PBR<1.0 중 영업이익 +70%↑(연간 확정·최근 분기 전년비·올해 추정 중 하나, 직전 30억 미만 안 셈) & 증권사·부채비율 200%↑·분기 적자·거래정지 뺌: week·code·name·pbr·mcap_eok·n_jump·g(성장률 JSON) — 아라 #32 기준, 12-25 첫 목록 71종목 | 리나 월요일 16:40 `lowpbr2.rebuild`(목록 없으면 먼저) → `morning_picks`가 읽어 `/picks` 칸 | 🔁 |
| `intelligence/prop_watch.db` · picks | ★ 12-25 **🏔️ 버팀목 vs 김태성표 나란히 쌓기**(아라 #33·대장) — 매일 06:00 버팀목(고점 -10% 이내·5일 수급·이익↑) 상위 8과 김태성(반도체·반작용 💎) 목록: date·side(버팀목/김태성)·rank·code·name·dd·src → 1월 말 D+5·D+20 비교(지금이 버티기장인지 반등장인지) | 리나 06:00 `morning_picks` → `prop_pick.record`(같은 날 덮어씀) | 🔁 |
| `intelligence/money_weather.db` · board_score100 | ★ 12-27 **날씨판 100점제(기록만)** — date·total·global_·kr·items(항목별 0~100점 JSON) · 예전 찬반 경계 = 25·75점 · 봇 태세엔 안 씀(2차 보정 때 구역) · 2021-11-16~ 소급 1,249일 | 키키 날씨판 07:10·08:55 `save_board` · 소급 `weather_board.py --backfill100` | 🔁 |
| `intelligence/theme_ledger.db` · theme_daily | ★ 12-25 2차 ⑤-가 **테마 장부 v1** — 키움 테마 139개(kiwoom_theme_member 구성) × 전 종목 일봉으로 하루 한 줄: 대표 이름(이름 사전 — 인포스탁 짝)·등락(구성 종목 단순 평균)·오른 종목/전체·거래대금·대장주·특징주 수·그날 이유(theme_issue) · 강 15 + 약 5 · 2026-01-02~ 소급(247일) — 1월 말 분야 재분류 뼈대 | 리나 21:00 `intelligence/theme_daily.py save`(같은 날 덮어씀) · 16:00 저녁 성적표엔 키움 장중 상위 10줄 | 🔁 |

**🔌 LS 통합 수급 병행 `intelligence/ls_flow.db` (2027-01-02~, 20:10 키움 수급 LS 이관 전 2주 대조 — 대장 01-01 확정 ②)**

| 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| flow | 종목·날짜별 그날 순매수(수량): 기관계 · **외인계(대표, 대장 01-01)** · 등록외국인 · 금융투자 · 투신 · 연기금 · 개인 · 사모 · 기타법인 — LS `t1717` **`U`(KRX+NXT 통합, 01-02 실측 K+N과 1주까지 같음)** `gubun=0` · 최근 10일 덮어쓰기 | 리나 18:00 `ls_flow.run_daily`(키움 20:10과 같은 약 1,300종목) | 🔒 |
| flow_k | ★01-02 같은 칸 · **`K`(KRX만)** — 지금 키움 20:10과 같은 기준, 이관 뒤 신호 판정 후보(아라 #56·#59) · 최근 10일 덮어쓰기 | 리나 18:00 `run_daily`(U와 같이) · VBT는 최근 10일을 날마다 읽기 전용 복사(잠정값 다음 날 바뀜) | 🔒 |
| cmp | 직전 거래일 키움(07:00 보강 뒤) ↔ LS 종목별 '완전히 같은' 비율 — 기관 / 외국인(LS 등록·LS 외인계) · 키움 외국인 0 비율 | 같음 | 🔒 |

- ★ 01-02 발견: **한투 UN·키움 ka10045 기관은 KRX만**(NXT분 빠짐), LS U만 진짜 통합 → 대조 비율이 낮은 게 정상(키움 쪽이 NXT를 빼서) — 이관 판정은 '일치율'보다 **LS U = K+N 자기 검증 + 빠짐 없음**으로

**🔌 LS 시장 투자자 수급 병행 `intelligence/ls_market_flow.db` (2027-01-02~, 18:30 네이버 → LS 이관 전 — 대장 01-01 확정 ③ 3순위)**

| 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| market_investor | 코스피·코스닥 × **K(KRX)·N(NXT)·U(통합 = K+N)** 그날 순매수(억 원): 개인·외국인·기관계·금투·투신·연기금·사모·은행·보험·기타법인 — LS `t1665` · 최근 7일 덮어쓰기 | 리나 18:30 `market_flow_loop`(네이버 수집 바로 뒤) | 🔒 |
| cmp | 그날 네이버 ↔ LS K 차이(개인·외국인·기관) + **NXT 몫**(외국인·기관) | 같음 | 🔒 |

- ★ 01-02 발견: 지금 18:30 네이버 시장 수급 = **KRX만**(LS K와 30억 안팎) — NXT(프리·애프터) 몫이 빠짐 · 12-30 코스피 NXT만 개인 +4,531억·외국인 -2,425억·기관 -1,959억

**🔥 보유 과열 `intelligence/hold_overheat.db` (2027-01-02~, 아이디어 #31 · 아라 #53 과열 3단계)**

| 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| alerts | 리나 등록(대장 보유) 종목의 그날 종가 기준 과열 단계(🟡1 주의·🟠2·🔴3)·이유·값(당일·5일·20일·20일선 이격·회전율·거래량 배수) — 1단계↑만 | 리나 21:05 `hold_overheat.run`(🟠·🔴면 리나 채널 알림) · CARE 카드 🔥 표시(최근 3일) | 🔒 나중에 '경보 뒤 꺾였나' 채점 · 대장 보유 정보(git 밖 DB) |

**📝 매수 메모 `intelligence/buy_notes.db` (2027-01-02~, 대장이 CARE에서 직접 적음)**

| 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| notes | 종목코드 + 리나 등록 시각(짝 키) · 왜 샀나 · 어디까지 보나 · 나갈 조건 · 적은/고친 시각 · sold_at(CARE에서 사라진 날) | CARE 카드 ✏️ 저장(`POST /api/care/note`) · `/api/care`에 붙여 보여 줌 | 🔒 영구(판 뒤에도) — 나중에 키움 장부(manual_daily)와 이어 '이유별 성적' · 대장 개인 메모(git 밖 DB, PIN 뒤) |

**⏱️ 매수 타점 1분봉 `/mnt/old/data/minute/ls_minute_1m.db` (12-31~, M.2 NVMe — 대장 "매수는 일봉과 분봉을 같이 봐야 시점이 나와")**

| 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| bars | LS `t8412` 1분봉 시·고·저·종·거래량·거래대금 — **09:01~20:00**(정규장+애프터, 프리장은 LS 차트에 없음) | 리나 20:25 `ls_minute.run`(새 대상 없는 날=휴장 건너뜀) | 🔒 **LS·한투 1분봉은 약 1년만 남음(LS 2026-01-06~ 실측) → 그날 안 받으면 사라짐** |
| targets | 그날 대상과 이유: 터널 · 터널그림자 · 신호:<출처>(signal_targets) · 부각:<카드> — 신호 날 포함 3거래일 따라감 | 같음 | 🔒 |
| done | 종목·날짜별 받은 줄 수(다시 안 부름) | 같음 | — |

- ★ M.2(`/mnt/old`, 부팅 nofail)가 안 붙은 날엔 아무것도 안 씀(`storage_ok`) · 하루 150~300종목 ≈ 5~10분 · 1일치 약 7MB
- 지난 1년 채우기(시총 1,000억↑ 5분봉 등)는 VBT 쪽(아라)

**🚇 매수 터널 `intelligence/buy_tunnel.db` (12-28~ 실전, 대장 12-23 설계 · `core/buy_tunnel.py`)**

| 표 | 내용 | 쓰는 곳 / 언제 | 보존 |
|---|---|---|---|
| tunnel_log | 봇이 사려던 순간마다 판정(buy·wait·skip) · 이유 · 고려 1~7 값(JSON: 날씨·칸·금액·분야·물량 일정 '미수집/없음'·전일 대비·잔량비·거래량·위치·수급·화면 카드…) · 실제 산 수량·가격 | sbot `_do_buy`·데이봇 `_do_buy_locked`(엔진 매수만) · ★ 12-31 **👻 그림자 판정**: `bot`=`sbot_shadow`·`daybot_shadow`, `mode`=`shadow` — 칸 없어 못 사는 후보(sbot 관찰 기록 30분마다 위 8개 · 데이봇 칸 없음/방어로 주 슬롯 0일 때 6개), 칸 부족은 `factors.shadow_slot`에 적고 나머지 관문 끝까지, 종목당 하루 1번(대기는 10분 뒤 다시) · **주문 0 · wait_list 안 씀** | 🔒 |
| wait_list | 오늘 대기 중 종목(첫 대기 시각·이유·다시 살 때 쓸 값) — 15:20에 skip으로 닫음 | 터널 · 데이봇 `_tunnel_retry`(1분) | 하루 |
| follow | 판정 뒤 성적 — 종목별 그날 마지막 판정(buy·wait·skip)마다 사려던 값 대비 당일 종가·D+1·D+5·D+10 수익(%) · 1달 평가용 | 리나 매일 20:45 `buy_tunnel.fill_follow`(일봉 수집 뒤, 빈 칸만 — 그림자 판정도 같이 채점, `bot`으로 구분) | 🔒 |

**자금시장 날씨판 `intelligence/money_weather.db` (11-17~, 대장 "자금시장 자체의 날씨판 — 키키가 관제탑")**

| 표 | 내용 | 쓰는 곳 / 언제 | 출처 칸 | 보존 |
|---|---|---|---|---|
| board_daily · override | ★ 12-12 대장 `!날씨해제` 기록(날짜·해제 뒤 태세·{시각, 대상 봇, 원래 태세}) — 해제한 날 vs 안 한 날 성적 비교용 | 키키 `weather_control.apply` | — | 🔒 |
| intraday_weather | ★ 12-15 장중 날씨 판정 '걸렸을 것' 기록(관찰 모드): date·at·trigger_type(A 국내 지수 고점 대비 꺾임 / B 미국 급락 / C 동조)·prev_state(그때 봇 태세)·new_state(방어·쉼)·코스피200·코스닥150 고점 대비·QQQ·선물 %·mode(관찰) — 12-19·20 평가에서 발동 뒤 지수 흐름과 비교해 실전 여부 결정 | 키키 `us_intraday_watch.Watch._brake`(09:15~15:10, 하루 레벨별 1번) | — | 🔒 |
| morning_snap | ★ 12-12 07:10·08:55 판정 때 나스닥·S&P 선물·원달러 값과 당일 06:00(미국 마감) 대비 변화 — 아침 구간 기록(장중 감시는 09:00부터, 외부 5분봉은 60일 뒤 사라짐). 기록만 | 키키 날씨판 | provider | 🔒 |
| global_daily | 해외 지표 일봉 14종: 나스닥·S&P·SOX·VIX·미국 10년/3개월 금리·달러 인덱스·원달러·금·WTI·구리·비트코인·닛케이·대만. 2021-11부터 백필 | 키키 매일 07:10(최근 10일 덮어써 임시값 확정), `money_weather.py --backfill` | provider | 🔁 |
| events | 시장 흔드는 일정(실적·IPO·FOMC·금통위·전쟁…) — **출처 없으면 저장 안 됨**. ★ 11-28 칸 추가: recurrence(yearly·quarterly·monthly·weekly·oneoff=돌발)·sectors·origin(규칙·세이브티커·MTN·매크로 일정·**인포스탁 스케줄**(12-23~, 대장 한투 HTML '내일의 이슈&테마 스케줄' → 대시보드 📥 붙여넣기, 종류 물량(상장·보호예수) 새로))·detail(실제/예상/이전 등) → 대시보드 📅 달력 | `money_weather.add_event`(사람·누리), `intelligence/event_hub.py`(리나 30분마다: 세이브티커 ~/다운로드 PDF [경제지표]·MTN 받아쓰기 AI 추출·event_calendar 규칙), FOMC·금통위는 macro_calendar | source | 🔁 |

---

## 5. 코인

| 파일 | 내용 | 언제 | 보존 |
|---|---|---|---|
| `coin_price_ticks.db` → `~/k-bot/archive_retired_bots_20261206/data/` (12-13 보관, 605MB) | 업비트 시세 틱(8-18~12-05). 급락 감지 백테스트용 | 수집 끝(cbot 12-06 접음) | 🔒 |
| `backtestc/coin_backtest.db`, `coin_daily.db` | 코인 봉 | cron 09:05 `update_coin_data.py` | 🔁 |
| `backtestc/coin_global.db` | 펀딩비·미결제약정·롱숏·김프 | cron 09:10 `coin_global.py` | 펀딩비 🔁, 나머지 🔒 |
| `intelligence/coin_telegram_events.db` | 코인 텔레그램(중단됨) | — | ⏸️ |

---

## 6. 멈춘 자료와 정리 대상 (지우지 말고 참고만)

**⏸️ 의도적으로 멈춘 자료**

| 파일 | 마지막 기록 | 멈춘 이유 |
|---|---|---|
| `intelligence/telegram_events.db` | 10-03 | 텔레그램 계정 탈취 뒤 코드를 제거함 |
| `lina_bot/sbo2_trades.db` → `~/k-bot/archive_retired_bots_20261206/data/` (12-13 보관) | 09-28 | sbot에 통합됨. 스윙 후보 검증(buy_feature_analysis)은 `core/retired.hist()`로 계속 읽음. |
| `lina_bot/kiwoom_pool_history.db` | 10-08 | 키움 풀 추적 종료 |
| `backtest/data/backtest_data.db` · daily_flow | 06-12 | 종목 수급은 kr_stock_daily_data가 대신함 |
| 루트 `sector_monitor.db` | 5월 | 옛 경로. 지금은 intelligence/ 아래 파일을 쓴다. |
| 루트 `backtest_data.db` | 5월 | 옛 경로. 지금은 backtest/data/ 아래 파일을 쓴다. |
| `trade_history.db` | 4~6월 | nbot 시절 기록 |

**빈 파일·옛 경로 찌꺼기**(내용 없음): `ai_cache.db`, `trades.db`, `finance.db`, `kr_theme_finance.db`(루트), `sbot2_trade_history.db`, `sbo2_trade_history.db`, `data/*.db`, `bots/sbot_trade_history.db`(6-17 테스트 4줄), `lina_bot/C:*telegram_events.db`(윈도우 시절 경로), `lina_bot/backtest/`, `lina_bot/telegram_events.db`, `intelligence/coin_price_ticks.db`. 언젠가 정리하되, 지우기 전에 대장 확인을 받는다.

---

## 7. 서버 재설치·이어받을 때

1. 복구는 `deploy/RESTORE.md` 순서대로 한다. 백업은 `deploy/backup.sh`로 매주 토 03:17에 `/mnt/old/home/free4tak/bk_bot`에 쌓인다. 모든 .db(봇이 돌고 있어도 안전한 스냅샷)와 `logs/` 하위 원문(txt)이 들어 있다. `*.log`는 `--with-logs`를 줄 때만 포함된다.
2. 복구한 뒤 `scripts/data_check.py`를 실행한다. ⚠️가 뜬 표는 그 표를 쓰는 cron(`deploy/crontab.txt`)이나 서비스가 살아 있는지 확인한다.
3. 🔒 자료는 다시 받을 수 없다. 백업 날짜와 복구 날짜 사이는 구멍으로 남는다. 11-09 서버 이전 때 수급 하루가 비었고, `market_flow.fill_investor_gaps`로 메웠다.
4. 비밀 정보(.env의 키·계좌·토큰)는 이 문서에 쓰지 않는다. 외부 AI 리뷰 묶음(`scripts/make_review_packs.py`)에도 들어가지 않는다.
