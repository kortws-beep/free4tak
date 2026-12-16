# 🔌 한투(KIS) API 지도

- **작성:** 아라 초안(`2026-12-16 21:55`) → **누리 검토(`2026-12-16 22:30`, 코드 줄 대조)** → 게시. 검토 결과는 맨 아래 8절.
- **한 줄 요약:** 한투 Open API 중 **우리 봇·리나·대시보드가 현재 쓰는 모든 TR(`✅`)**과 **키움에 없는 한투만의 강점(미국 주간거래·증권사 의견·추정실적·뉴스 제목)**을 한눈에 정리한 지도예요.
- **표기 원칙:**
  - `받는 칸 (실측)`에는 우리 코드에서 실제 파싱·검증된 값과 `2026-12-16` 누리 실측 결과를 적었고, 추가 필드 확인이 필요한 항목은 누리 확인용으로 표시했어요.
  - 실제 앱키·시크릿·토큰·계좌번호는 절대 적지 않아요.

---

## 0. ★ 한투가 키움보다 나은 것 / 키움에 없는 것 (분업 지도)

> 대장 원칙: **"양쪽의 강점을 골라 얹어가기"** — 억지로 하나로 합치지 않고, 각자 제일 잘하는 일만 맡겨요.

| 영역 | 한투(KIS)가 맡는 이유 | 핵심 TR | 키움 비교 |
|---|---|---|---|
| **🇺🇸 미국 주간거래 시세 (`BAQ`)** | 낮(KST)에 미국 `QQQ`·`SMH` 주간거래 시세를 바로 받아 **장중 날씨 판정**에 사용 | `HHDFS00000300` (`EXCD=BAQ`) | 키움 국내 REST에 없음 |
| **📊 증권사 투자의견 · 목표가** | 증권사별 리포트 목표가·투자의견·작성일을 100건씩 조회 | `FHKST663300C0` | 키움에 없음 |
| **📈 종목 추정실적 (컨센서스)** | 올해·내년 증권사 추정 영업이익·매출·EPS 조회 | `HHKST668300C0` | 키움에 없음 |
| **📰 종합 시황 · 뉴스 제목 피드** | 장중 최신 시황·종목 뉴스 제목 최대 2,000건 수집 | `FHKST01011800` | 키움에 없음 *(단, 본문은 둘 다 없음)* |
| **🤖 봇 실주문 · NXT/장후 분기** | `daybot`·`sbot`·`리나` 실주문 + 프리(`08:00~08:50`)·애프터(`15:30~20:00`) `NXT` 지정가 + 비NXT `KRX 41` 매도 자동 분기 | `TTTC0012U`/`0011U`/`0013U` | 키움은 대장 수동계좌 익절·손절 청산만 담당 |
| **⚡ 빠른 호출 한도 · 시세 전용 키** | 일반 시세 `0.07~0.08초` 간격 + 시세 전용 키(`KisAPI.for_quotes()`)로 주문 계좌와 한도 분리 | `/dev/shm` 프로세스 간 락 | 키움은 잔고 `1초/1회`, 조건검색 `1분/1회` 제약 큼 |

> **반대로 키움이 압도적으로 나은 것:** KRX+NXT **통합 수급(`ka10045`)**, **거래원/창구(`ka10002`·`ka10038`·`ka10052`)**, **HTS 조건검색식(`CNSRREQ`)**, **대장 키움 계좌 일별 실현손익 자동 장부(`ka10074`)**, **공매도·대차·신용·호가잔량 상위 레이더**.

---

## 1. 공통 규격 · 호출 한도 · 프로세스 간 락 구조

| 항목 | 내용 |
|---|---|
| **운영 서버** | `https://openapi.koreainvestment.com:9443` |
| **호출 방식** | 조회는 HTTP `GET` (쿼리 파라미터), 주문·토큰·해시키는 HTTP `POST` (JSON 바디) · 헤더 `tr_id`로 기능 구분 |
| **공통 헤더** | `authorization: Bearer {token}`, `appkey`, `appsecret`, `tr_id`, `custtype: P` (주문 POST 시 `hashkey` 추가) |
| **연속 조회** | 응답 헤더 `tr_cont`가 `F` 또는 `M`이면 다음 호출 헤더에 `tr_cont: N` + `CTX_AREA_FK100`/`NK100` 전달 |
| **거래소 코드** | 시세 `FID_COND_MRKT_DIV_CODE`: `"J"`(KRX) · `"NX"`(NXT) · `"UN"`(통합) · `"U"`(업종) / 주문 `EXCG_ID_DVSN_CD`: `"KRX"` · `"NXT"` |
| **스로틀 · 락 (`core/kis_api.py`)** | ① 프로세스 내 최소 `0.08초`(`:30`) ② `/dev/shm` 파일 락으로 **같은 앱키 프로세스 간 `0.07초`**(`:48`) ③ **같은 계좌 원장(`GET /trading/`) `1.0초`**(`:51`) ④ 시세 전용 키 `KisAPI.for_quotes()`(`:137`)로 봇 주문과 시세 수집 분리 |
| **토큰 캐시** | `token_{cano}.dat` / `token_quote.dat` 24시간 파일 캐시, 만료 1시간 전 자동 갱신 |

---

## 2. 인증 · 계좌 · 잔고 · 실현손익

| ID (`tr_id`) | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| *(토큰)* | **접근토큰 발급** (24h) | `POST /oauth2/tokenP` | `grant_type="client_credentials"`, `appkey`, `appsecret` | `access_token`, `access_token_token_expired` | 동작 중 (`token_*.dat` 캐시) | — | 공통 | 1분 1회 제한 주의 | `core/kis_api.py:181` (`_get_token`) | ✅ 사용중 | 만료 1시간 전 갱신. 파일 캐시 덕에 재시작 시 중복 발급 방지 |
| *(해시키)* | **주문 POST 해시키 발급** | `POST /uapi/hashkey` | 주문 JSON 바디 | `HASH` | 동작 중 | — | 공통 | 높음 | `core/kis_api.py:237` (`get_hashkey`) | ✅ 사용중 | 주문 위변조 방지용 |
| `TTTC8434R` | **주식 잔고·예수금 조회** | `GET /uapi/domestic-stock/v1/trading/inquire-balance` | `CANO`, `ACNT_PRDT_CD`, `AFHR_FLPR_YN="N"`, `INQR_DVSN="02"`, `UNPR_DVSN="01"` | `output1`(보유종목), `output2`(예수금·총평가) | 동작 중 (`output1` 50종목씩 `tr_cont` 연속조회, 60초 캐시) | `[0800]` | 통합 (계좌 원장) | **계좌당 1.0초** | `core/kis_api.py:254, 326` (`get_balance`, `get_holdings`) | ✅ 사용중 | `/dev/shm` 계좌 원장 락(`1.0초`) 적용 대상 |
| `TTTC8908R` | **매수가능금액 조회** | `GET /uapi/domestic-stock/v1/trading/inquire-psbl-order` | `CANO`, `ACNT_PRDT_CD`, `PDNO`, `ORD_UNPR`, `ORD_DVSN="01"`, `CMA_EVLU_AMT_ICLD_YN="Y"`, `OVRS_ICLD_YN="N"` | `output.nrcvb_buy_amt`(미수없는 매수가능금) | 동작 중 (`nrcvb_buy_amt`) | `[0800]` | 통합 | 계좌당 1.0초 | `core/kis_api.py:276` (`get_orderable_cash`) | ✅ 사용중 | 실제 주문 가능 현금 확인용 |
| `TTTC8715R` | **기간별 매매손익현황** | `GET /uapi/domestic-stock/v1/trading/inquire-period-trade-profit` | `CANO`, `ACNT_PRDT_CD`, `INQR_STRT_DT`, `INQR_END_DT`, `SORT_DVSN="00"` | `output1`(종목별), `output2.tot_rlzt_pfls`(총실현손익) | 동작 중 (`tot_rlzt_pfls` — 수동매매 포함 실계좌 손익) | `[0831]` | 통합 (계좌 원장) | 계좌당 1.0초 | `core/kis_api.py:1400` (`get_period_trade_profit`) | ✅ 사용중 | 한투 실계좌 마감 정산에 사용 |

---

## 3. 주문 (현금 매수 · 매도 · 정정/취소 · NXT/장후 분기)

| ID (`tr_id`) | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `TTTC0012U` *(구 `TTTC0802U`)* | **현금 매수 주문** | `POST /uapi/domestic-stock/v1/trading/order-cash` | `CANO`, `ACNT_PRDT_CD`, `PDNO`, `ORD_DVSN`, `ORD_QTY`, `ORD_UNPR`, `EXCG_ID_DVSN_CD` | `output.ODNO`(주문번호), `rt_cd`, `msg1` | 동작 중 (신TR 실패 시 구TR `TTTC0802U` 자동 폴백) | `[0800]` | 프리/애프터=`NXT`(`00`), 정규=`KRX`(`00`) | 초당 10~20회 | `core/kis_api.py:1032, 1058, 1160` (`buy_market`, `buy_limit`) | ✅ 사용중 | `NXT` 시간대(`08:00~08:50`, `15:30~20:00`)는 지정가(`00`)만 가능! |
| `TTTC0011U` *(구 `TTTC0801U`)* | **현금 매도 주문** | `POST /uapi/domestic-stock/v1/trading/order-cash` | `CANO`, `ACNT_PRDT_CD`, `PDNO`, `ORD_DVSN`, `ORD_QTY`, `ORD_UNPR`, `EXCG_ID_DVSN_CD` | `output.ODNO`, `rt_cd`, `msg1` | 동작 중 (신TR 실패 시 구TR `TTTC0801U` 자동 폴백) | `[0800]` | 프리/애프터=`NXT`(`00`), 정규=`KRX`(`01`), 비NXT 장후(`16:00~20:00`)=`KRX`(`41`) | 초당 10~20회 | `core/kis_api.py:1033, 1197` (`sell_market`, `sell_limit`) | ✅ 사용중 | 비NXT 종목 장후 매도는 `KRX` + `ORD_DVSN="41"` 지정가로 자동 전환 |
| `TTTC0013U` *(구 `TTTC0803U`)* | **주문 정정 · 취소** | `POST /uapi/domestic-stock/v1/trading/order-rvsecncl` | `CANO`, `ACNT_PRDT_CD`, `ORGN_ODNO`, `RVSE_CNCL_DVSN_CD` (`01`=정정, `02`=취소), `QTY_ALL_ORD_YN` | `output.ODNO`, `rt_cd` | 동작 중 (구TR `TTTC0803U` 폴백) | `[0800]` | 원주문 거래소 | 초당 10~20회 | `core/kis_api.py:1272` (`cancel_order`) | ✅ 사용중 | 미체결 지정가 취소·정정용 |

---

## 4. 국내 시세 · 호가 · 체결 · 복수시세 · 차트

| ID (`tr_id`) | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `FHKST01010100` | **주식 현재가 시세** | `GET /uapi/domestic-stock/v1/quotations/inquire-price` | `FID_COND_MRKT_DIV_CODE="UN"`, `FID_INPUT_ISCD` | `stck_prpr`, `prdy_ctrt`, `acml_vol`, `acml_tr_pbmn`, `hts_avls`, `stck_oprc/hgpr/lwpr` | 동작 중 (30초 캐시, 통합 시세 정상) | `[0101]` | **`UN` (통합)** | 초당 ~15회 | `core/kis_api.py:408` (`get_current_price`) | ✅ 사용중 | 현재가·등락률·거래대금·시총 기본 조회 |
| `FHKST01010200` | **호가 · 예상체결** | `GET /uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn` | `FID_COND_MRKT_DIV_CODE="UN"`, `FID_INPUT_ISCD` | `output1`: 1~10호가, `total_askp_rsqn`, `total_bidp_rsqn` / `output2`: 예상체결 | 동작 중 (`total_askp_rsqn / total_bidp_rsqn` 잔량비 계산) | `[0101]` 호가 | `UN` (통합) | 초당 ~15회 | `core/kis_api.py:643` (`get_orderbook`) | ✅ 사용중 | daybot·대시보드 잔량비 핵심 소스 |
| `FHKST01010300` | **주식 현재가 체결 · 체결강도** | `GET /uapi/domestic-stock/v1/quotations/inquire-ccnl` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_INPUT_ISCD` | `output[]`: `stck_cntg_hour`, `stck_prpr`, `tday_rltv`(당일 체결강도) | 동작 중 (`tday_rltv`) | `[0101]` 체결 | `J` (KRX) | 초당 ~15회 | `core/kis_api.py:431, 567` (`get_conclusions`, `get_volume_power`) | ✅ 사용중 | 당일 체결강도 스냅샷 |
| `FHKST11300006` | **관심종목 복수시세** (최대 30종목) | `GET /uapi/domestic-stock/v1/quotations/intstock-multprice` | `FID_COND_MRKT_DIV_CODE_1..30` (`J`/`NX`/`UN`), `FID_INPUT_ISCD_1..30` | `output[]`: `inter_shrn_iscd`, `inter2_prpr`, `prdy_ctrt`, `acml_vol` | **⚠️ 실측 함정:** `NX`로 부르면 **비NXT 종목은 가격 `0` 반환** → 대시보드 `multi_price()`가 KRX로 보충 | — | `J`/`NX`/`UN` | 초당 ~15회 | `core/kis_api.py:449` (`get_multi_price`) | ✅ 사용중 | 대시보드·리나 다종목 시세 일괄 갱신 핵심 |
| `FHKST03010100` | **일봉 차트** (최대 100봉) | `GET /uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_INPUT_ISCD`, `FID_INPUT_DATE_1/2`, `FID_PERIOD_DIV_CODE="D"`, `FID_ORG_ADJ_PRC="0"` | `output2[]`: `stck_bsop_date`, OHLCV | 동작 중 (기술지표·ATR·20일선 계산) | `[0600]` | `J` (KRX) | 초당 ~15회 | `core/kis_api.py:761, 1352` (`get_daily_candles`) | ✅ 사용중 | 수정주가(`0`) 기준 |
| `FHKST03010200` | **당일 1분봉 차트** (최대 30개) | `GET /uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_INPUT_ISCD`, `FID_INPUT_HOUR_1` | `output2[]`: `stck_cntg_hour`, OHLCV | 동작 중 | `[0600]` 분봉 | `J` (KRX) | 초당 ~15회 | `core/kis_api.py:497` (`get_minute_candles`) | ✅ 사용중 | 당일 장중 1분봉 |
| `FHKST03010230` | **일별 1분봉 차트** (과거 날짜, 최대 120개) | `GET /uapi/domestic-stock/v1/quotations/inquire-time-dailychartprice` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_INPUT_ISCD`, `FID_INPUT_DATE_1`, `FID_INPUT_HOUR_1` | `output2[]`: 과거 특정일 분봉 OHLCV | 동작 중 (sbot·daybot 백테스트 분봉 수집 완료) | `[0600]` 분봉 | `J` (KRX) | 초당 ~15회 | `core/kis_api.py:529` (`get_daily_minute_candles`) | ✅ 사용중 | 12-13에 sbot 944종목×일 분봉 채우기에 대활약 |
| `FHPST01060000` | **당일 시간대별 체결** | `GET /uapi/domestic-stock/v1/quotations/inquire-time-itemconclusion` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_INPUT_ISCD`, `FID_INPUT_HOUR_1` | `output2[]`: 시간대별 체결가·체결량 | 동작 중 | `[0101]` | `J` (KRX) | 초당 ~15회 | `core/kis_api.py:549` (`get_time_conclusions`) | ✅ 사용중 | — |

---

## 5. 수급 · 순위 · 업종 · 휴장일 · 관심그룹

| ID (`tr_id`) | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `FHKST01010900` | **종목별 투자자 수급** | `GET /uapi/domestic-stock/v1/quotations/inquire-investor` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_INPUT_ISCD` | `output[]`: `stck_bsop_date`, `frgn_ntby_qty`, `orgn_ntby_qty`, `prsn_ntby_qty` | **⚠️ 12-16 실측 함정:** `UN` 넣어도 `J`(KRX)와 동일, `NX`는 작년 12월 옛 값 → **통합 수급 불가!** 또한 장중 `items[0]`(당일)이 비어 `items[1]`(전일) 사용 | `[0796]` | **⚠️ KRX만 (`UN` 불가)** | 초당 ~15회 | `core/kis_api.py:904` (`get_investor_trend`) | ✅ 사용중 | **통합 수급이 필요하면 키움 `ka10045`로 보완/대체 권장!** |
| `FHPTJ04040000` | **시장별 투자자 매매동향 (일별)** | `GET /uapi/domestic-stock/v1/quotations/inquire-investor-daily-by-market` *(문서 기준)* | `FID_COND_MRKT_DIV_CODE="U"`, `FID_INPUT_ISCD` (`0001`=코스피, `1001`=코스닥), `FID_INPUT_DATE_1` | 시장 전체 개인·외인·기관 순매수 금액 *(문서 기준)* | 동작 중 (네이버 시장 수급의 빠진 날만 `INSERT OR IGNORE`) | `[0790]` | KRX | 초당 ~15회 | `intelligence/market_flow.py:205` (`fill_investor_gaps`) | ✅ 사용중 | 누리 요청서 언급 항목 — 빈칸 메우기용 |
| `FHPST01710000` | **거래량 / 거래대금 순위** (최대 30건) | `GET /uapi/domestic-stock/v1/quotations/volume-rank` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_BLNG_CLS_CODE` (`0`=거래량, `3`=거래대금) | `output[]`: 종목코드·현재가·등락률·거래량·거래대금 | 동작 중 (최대 30건) | `[0161]` | `J` (KRX) | 초당 ~15회 | `core/kis_api.py:586, 1433` (`get_volume_rank`) | ✅ 사용중 | 장중 거래대금 상위 스캔 |
| `FHPST01700000` | **등락률 순위** (최대 30건) | `GET /uapi/domestic-stock/v1/ranking/fluctuation` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_RANK_SORT_CLS_CODE` (`0`=상승, `1`=하락) | `output[]`: 종목코드·현재가·등락률 | 동작 중 (최대 30건) | `[0162]` | `J` (KRX) | 초당 ~15회 | `core/kis_api.py:608` (`get_fluctuation_rank`) | ✅ 사용중 | 급등·급락 종목 스캔 |
| `FHPUP03500100` | **업종 현재지수** | `GET /uapi/domestic-stock/v1/quotations/inquire-index-price` | `FID_COND_MRKT_DIV_CODE="U"`, `FID_INPUT_ISCD` (`0001`=코스피, `1001`=코스닥 등) | `bstp_nmix_prpr`, `bstp_nmix_prdy_ctrt` | 동작 중 (코스피·코스닥 등락률) | `[0200]` | KRX 지수 | 초당 ~15회 | `core/kis_api.py:735` (`get_index_price`) | ✅ 사용중 | 장중 지수 모니터링·날씨판정 참고 |
| `CTCA0903R` | **국내 휴장일 조회** | `GET /uapi/domestic-stock/v1/quotations/chk-holiday` | `BASS_DT` (`YYYYMMDD`), `CTX_AREA_NK`, `CTX_AREA_FK` | `output[]`: `bass_dt`, `bzdy_yn`(영업일 여부), `opnd_yn`(개장일 여부) | 동작 중 (`bzdy_yn == "Y"`) | — | 공통 | 낮음 | `core/kis_api.py:690` (`is_market_open_day`) | ✅ 사용중 | 공휴일·임시휴장 자동 감지 |
| `HHKCM113004C7` | **한투 HTS 관심그룹 목록** | `GET /uapi/domestic-stock/v1/quotations/intstock-grouplist` | `TYPE="1"`, `FID_ETC_CLS_CODE="00"`, `USER_ID` | `output2[]`: `inter_grp_code`, `inter_grp_name` | 동작 중 | `[0130]` | 공통 | 낮음 | `core/kis_api.py:1292` (`get_interest_groups`) | ✅ 사용중 | 한투 HTS 관심그룹 연동 |
| `HHKCM113004C6` | **한투 HTS 관심그룹 종목** | `GET /uapi/domestic-stock/v1/quotations/intstock-stocklist-by-group` | `TYPE="1"`, `USER_ID`, `INTER_GRP_CODE`, `FID_ETC_CLS_CODE="4"` | `output2[]`: `jong_code`, `hts_kor_isnm` | 동작 중 | `[0130]` | 공통 | 낮음 | `core/kis_api.py:1313` (`get_interest_stocks`) | ✅ 사용중 | `HHKCM113004C7`과 짝 |

---

## 6. ★ 한투 전용 인텔리전스 TR (미국 주간 · 증권사 · 추정실적 · 뉴스)

> 키움 REST API에 없는 **한투만의 보물 창고**예요. `core/kis_api.py` 밖의 `intelligence/` 모듈에서 직접 호출하고 있어요.

| ID (`tr_id`) | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `HHDFS00000300` | **🇺🇸 해외주식 현재체결가** (미국 주간거래 `BAQ`!) | `GET /uapi/overseas-price/v1/quotations/price` | `AUTH=""`, **`EXCD="BAQ"`** (나스닥 주간거래), `SYMB` (`QQQ`, `SMH`) | `output`: `last`(현재가), `base`(전일종가), `rate`(등락률), `tvol`(거래량) | 동작 중 (`QQQ`·`SMH` 장중 등락률 수집) | `[6100]` | 미국 주간(`BAQ`) | 초당 ~15회 | `intelligence/us_intraday_watch.py:83·91` (`KIS_US`, 10:05 뒤에만 대신 씀) | **A-5** (`✅` 사용중) | **장중 날씨 판정 핵심!** 주간거래 시간 외에는 거래량·시세 주의 |
| `FHKST663300C0` | **증권사별 투자의견 · 목표가** | `GET /uapi/domestic-stock/v1/quotations/invest-opinion` | `FID_COND_MRKT_DIV_CODE="J"`, `FID_COND_SCR_DIV_CODE="16633"`, `FID_INPUT_ISCD`, `FID_INPUT_DATE_1/2` | `output[]`: `stck_bsop_date`, `invt_opnn`, `hts_goal_prc`, `mbcr_name`(증권사명), `stck_prdy_clpr` | 동작 중 (100건씩 기간 조회, 3눈금 적정주가 참고) | `[0663]` | 공통 | 초당 ~15회 | `intelligence/broker_view.py:55` | **A-5** (`✅` 사용중) | 중소형주는 리포트가 비어 있을 수 있음 |
| `HHKST668300C0` | **종목 추정실적 (컨센서스)** | `GET /uapi/domestic-stock/v1/quotations/estimate-perform` | `SHT_CD` (종목코드) | `output1`~`output4`: 올해·내년 추정 매출·영업이익·순이익·EPS·PER | 동작 중 | `[0668]` | 공통 | 초당 ~15회 | `intelligence/broker_view.py:60` | **A-5** (`✅` 사용중) | 3눈금 적정주가·이익 급증/감익 판단 보조 |
| `FHKST01011800` | **종합 시황 · 뉴스 제목 피드** | `GET /uapi/domestic-stock/v1/quotations/news-title` | `FID_NEWS_OFER_ENTP_CODE=""`, `FID_COND_MRKT_CLS_CODE=""`, `FID_INPUT_ISCD=""`, `FID_TITL_CNTT=""`, `FID_INPUT_DATE_1`, `FID_INPUT_HOUR_1` | `output[]`: `cntt_usiq_srno`, `data_dt`, `data_tm`, `hts_pbnt_titl_cntt`(제목), `dorg`(언론사), `iscd1..5` | 동작 중 (최근 ~2,000건 제목 적재) | `[0700]` 제목 | 공통 | 초당 ~15회 | `intelligence/news_ledger.py:28` | **A-5** (`✅` 사용중) | **제목만 제공**(본문 없음). 인포스탁 본문은 기존 `/paste` 유지 |

---

## 7. 아라 메모 (누리 전달 포인트)

1. **수급은 역할 분담 확정:** 한투 `FHKST01010900`은 `UN`을 넣어도 KRX만 나오고 당일 칸이 비어 있으니, **종목 통합 수급은 키움 `ka10045`**로 넘기고, 한투는 **미국 주간거래(`BAQ`)·증권사 리포트·추정실적·뉴스 제목·실주문·분봉/일봉**에 집중시키는 그림이 제일 깔끔해요.
2. **복수시세(`FHKST11300006`) `NX` 함정 기록 완료:** 비NXT 종목 가격 `0` 반환 이슈와 `multi_price()` KRX 보충 로직을 표에 명시해 두었으니, 나중에 새 모듈에서 복수시세 부를 때도 같은 실수를 피할 수 있어요.
3. **미니 리나(친척 소액 계좌) 확장 시 참고:** 향후 친척분 한투 계좌가 추가되면, 위 `/dev/shm` 계좌 원장 락(`1.0초`)과 토큰 파일명(`token_{cano}.dat`)이 계좌번호별로 이미 분리 설계되어 있어 충돌 없이 확장하기 좋아요.

---

## 8. 누리 검토 (`2026-12-16 22:30`)

- `tr_id`·줄 번호를 코드에서 다시 뽑아 대조 — 거의 맞음. 고친 곳: 해시키 함수 이름(`get_hashkey` :237), `FHPTJ04040000`은 이미 사용 중(`market_flow.py:205`), 미국 주간거래는 `us_intraday_watch.py:83·91`.
- **실측으로 확인된 한투 함정 두 개**: ① `FHKST01010900` 종목 수급은 `UN`도 KRX(통합 불가 → 키움 `ka10045`) ② `FHKST11300006` 복수 시세 `NX`는 NXT 없는 종목 가격 0(대시보드 `multi_price()`가 KRX로 채움).
- 시장 전체 투자자(`market_investor`)는 **네이버 모바일 18:30**이 주 출처(KRX 기준), 한투 `FHPTJ04040000`은 빈 날 메우기.
- 분업 결론(대장 모토 '얹혀가기'): **한투** = 봇 주문·장중 대량 시세·미국 주간거래·증권사 의견·추정실적·뉴스 제목 / **키움** = 통합 수급·거래원·공매도·대차·신용·키움 손익 장부 — 키움은 장 마감 뒤(20시 이후) 하루 한 번 깊이 있는 자료 비축.
