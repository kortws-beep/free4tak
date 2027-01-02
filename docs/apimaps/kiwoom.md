# 🔌 키움 API 지도

- **작성:** 아라 초안(`2026-12-16 21:50`) → **누리 실측·검토(`2026-12-16 22:30`, 조회만)** → 게시. ★ **실측 결과는 맨 아래 9절이 우선**(표 안 '미실측' 칸 중 9절에 있는 건 확인 끝).
- **한 줄 요약:** 키움 REST·WebSocket API 중 **우리 시스템이 이미 쓰는 것(`✅`)**과 **통합 수급·자동 장부·거래원·레이더로 끌어올 후보(`⭐`)**를 한눈에 보는 지도예요.
- **표기 원칙:**
  - `받는 칸 (실측)`이 채워진 항목은 누리가 `2026-12-16` 실계좌 호출로 직접 확인한 값이에요.
  - 아직 호출해 보지 않은 항목은 `문서 기준(미실측)`으로 표시하고, 실측 칸을 비워 두었어요(누리가 실측하면서 채워 넣는 구조).
  - 실제 앱키·토큰·계좌번호는 절대 적지 않아요.

---

## 0. 공통 규격 · 호출 한도 · 거래소 구분

| 항목 | 내용 |
|---|---|
| **운영 서버** | `https://api.kiwoom.com` (모의: `https://mockapi.kiwoom.com`) |
| **WebSocket** | `wss://api.kiwoom.com:10000/api/dostk/websocket` |
| **호출 방식** | 전부 HTTP `POST` · 같은 주소 안에서 헤더 `api-id` 값으로 기능 분기 |
| **공통 헤더** | `Content-Type: application/json;charset=UTF-8`, `authorization: Bearer {token}`, `api-id: {TR코드}` |
| **연속 조회** | 응답 헤더 `cont-yn == "Y"`이면 다음 호출 헤더에 `cont-yn: Y`, `next-key: {응답키}` 전달 |
| **거래소 구분 (주의!)** | 조회 TR의 `stex_tp`는 문서상 `"0"=통합 / "1"=KRX / "2"=NXT`이지만, **TR마다 실제 동작이 다름!** (`12-16` 실측: `ka10059`는 `stex_tp`를 바꿔도 KRX 값만 주고, **`ka10045`가 진짜 KRX+NXT 통합 수급**!) · 🔴 **2027-01-02 누리 재측정: 5종목(삼성전자·020150·086520·003670·089030) 12-29 — 키움 ka10045 기관 = 한투 UN = LS KRX(`K`) 값, NXT분 빠짐 · 외국인은 LS K·U·한투 어느 쪽과도 다름 → 'ka10045 = 통합'은 NXT 거래 적은 종목으로 본 결론이었을 것. 진짜 통합은 LS t1717 `U`(K+N 일치)** |
| **주문·잔고 거래소** | `dmst_stex_tp`: `"KRX"` · `"NXT"` · `"SOR"`(최적집행) · `"%"`(전체) |
| **알려진 호출 한도** | 일반 조회: 초당 `3~5회` 수준(추정) · 잔고 `kt00018`: **초당 1회**(`1.1초` 간격) · 조건검색 `CNSRREQ`: **조건별 1분 1회**(`65초` 쿨다운) |
| **공식 미제공** | 언론사 뉴스 본문 조회 TR 없음 (인포스탁 특징주 본문은 기존 `/paste` 유지) |

---

## 1. 누리 실측 우선순위 체크리스트 (A → B → C)

> **우선순위 뜻:** **A** = 지금 당장 실측·연결 가치가 큰 1순위 · **B** = 3호 봇·검증용 2순위 · **C** = 참고·보조용

| 순위 | 묶음 | 대상 TR | 확인 포인트 | 실측 상태 (`12-16`) |
|---|---|---|---|---|
| **A-1** | **통합 수급 · 자동 장부** | `ka10045`, `ka10008`, `ka10059`, `ka10074`, `ka10077` | KRX+NXT 통합 여부, `manual_daily.db` 자동 적재 일치 여부 | **✅ 12-16 실측 완료** |
| **A-2** | **거래원 (창구 · 아이엠증권)** | `ka10002`, `ka10038`, `ka10052` | 종목별 매수·매도 상위 창구, 순간 대량 체결 필드명·통합 여부 | **✅ 12-16 실측**(9절) — ka10002·ka10038 됨 · ka10052는 회원사 코드 필수 |
| **A-3** | **공매도 · 대차 · 신용 · 프로그램** | `ka10014`, `ka10068`, `ka10013`, `ka90003` | 고점·과열 거름망 필드명, 일자별 반환 개수·연속조회 | **✅ 12-16 실측**(9절) — ka10014·ka10068·ka10013 됨 · ka90003은 종목별이 아니라 '프로그램 순매수 상위' |
| **A-4** | **호가잔량 · 3호 봇 레이더** | `ka10004`, `ka10020`, `ka10023`, `ka10060` | 매도/매수 잔량비 `2.5~3배` 추출 가능 여부, 거래소 구분(`stex_tp`) | **✅ 12-16 실측**(9절) — 네 개 모두 됨, 순위 둘은 종목코드가 `_AL`(통합) |
| **B** | **세부 기관 · 창구 상위 · 차트** | `ka10009`, `ka10039`, `ka10032`, `ka10085`, `ka10080`, `ka10081` | 한투 백업·보조 데이터용 실측 | ⏳ 여유 시 |
| **C** | **기타 조회 · 주문 참고** | `ka10001`, `ka10099`, `kt00001`~`kt00009`, `kt10000`, `kt10006` | 당장 쓰지 않지만 지도 완성을 위해 기록 | — |

---

## 2. 인증 · WebSocket (조건검색 · 관심그룹 · 실시간)

| ID | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `au10001` | **접근토큰 발급** (24시간 유효) | `POST /oauth2/token` | `grant_type="client_credentials"`, `appkey`, `secretkey` | `token`, `expires_dt`, `return_code` | `token` (프로세스 공유 캐시 동작 중) | — | 공통 | 1일 1회 권장 | `core/kiwoom_api.py:47` (`get_token`, 발급 호출 :59) | ✅ 사용중 | `_SHARED_TOKEN`으로 프로세스 내 공유. 실제 키·토큰 절대 노출 금지 |
| `au10002` | 접근토큰 폐기 | `POST /oauth2/revoke` | `appkey`, `secretkey`, `token` | `return_code` | *(미실측)* | — | 공통 | — | 미사용 | C | 필요 시 수동 폐기용 |
| `CNSRLST` | **조건검색식 목록** (WebSocket) | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `LOGIN` 후 `{"trnm":"CNSRLST"}` | `data`: `[[seq, name], ...]` | `data` `[[seq, name], ...]` 동작 중 | `[0156]` | 공통 | 낮음 | `core/kiwoom_api.py:146` (`get_condition_list`) | ✅ 사용중 | WebSocket 연결 후 `LOGIN` → `PING` 에코 필수 |
| `CNSRREQ` | **조건검색식 종목 조회** (WebSocket) | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `trnm="CNSRREQ"`, `seq`, `search_type="0"`, `stex_tp="K"` | `data`: `[{jmcode, ...}]` | `jmcode`(앞 `A` 제거) 동작 중 | `[0156]` | `K`=KRX (코드 기준) | **조건별 1분 1회** | `core/kiwoom_api.py:210` (`search_condition`) | ✅ 사용중 | 1분 제한 걸리면 `RETRY_WAIT_SEC=65` 대기. 같은 WS 재사용 시 오류 많아 조건마다 새 연결(`:204`) |
| `INTSLST` | **HTS 관심그룹 목록** (WebSocket) | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `LOGIN` 후 `{"trnm":"INTSLST"}` | `data`: `[[grp_no, grp_nm], ...]` | `[[grp_no, grp_nm], ...]` 동작 중 | `[0130]` | 공통 | 낮음 | `core/kiwoom_api.py:518` (`get_watchlist_groups_ws`) | ✅ 사용중 | 키키 HTS 관심그룹(`업종`/`테마`/`new`) 동기화에 사용 |
| `INTSTKL` | **HTS 관심그룹 구성종목** (WebSocket) | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `trnm="INTSTKL"`, `grp_no` | `data`: `[{stk_cd, stk_nm}, ...]` | `stk_cd`(앞 `A` 제거), `stk_nm` 동작 중 | `[0130]` | 공통 | 낮음 | `core/kiwoom_api.py:554` (`get_watchlist_stocks`) | ✅ 사용중 | `INTSLST`와 같은 세션으로 연속 조회 |
| `0B` (`REG`) | **실시간 주식 체결** (WebSocket) | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `trnm="REG"`, `type="0B"`, `item=[stk_cd]` | 현재가·체결량·체결강도·누적거래대금 *(문서 기준)* | *(미실측)* | `[0101]` | 문서 기준(미실측) | 구독 종목 수 제한 | 미사용 | B | 3호 봇 실시간 감시 필요 시 검토 |
| `0D` (`REG`) | **실시간 주식 호가잔량** (WebSocket) | `wss://api.kiwoom.com:10000/api/dostk/websocket` | `trnm="REG"`, `type="0D"`, `item=[stk_cd]` | 10호가·총매도잔량·총매수잔량 *(문서 기준)* | *(미실측)* | `[0101]` | 문서 기준(미실측) | 구독 종목 수 제한 | 미사용 | B | 잔량비 `2.5~3배` 실시간 포착 후보 |

---

## 3. 수급 (외국인 · 기관 · 프로그램) — ★ 통합 수급 핵심 구역

| ID | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ka10045` | **종목별 기관매매추이** (★ 통합 수급 정답!) | `POST /api/dostk/mrkcond` | `stk_cd`, `strt_dt`, `end_dt`, `orgn_prsm_unp_tp="1"`, `for_prsm_unp_tp="1"` | 일자별 기관·외국인 순매수·추정평균가 *(문서 기준)* | **`stk_orgn_trde_trnsn[]`**: `orgn_daly_nettrde_qty`(기관), `for_daly_nettrde_qty`(외국인) · `12-15` 엠케이전자 `-52,505 / -30,668` = `[0258]` 일치 · 종가도 통합 종가(`12-14` `10,390` vs KRX `10,430`) | **`[0258]`** | **✅ 통합 (KRX+NXT) 실측 확인!** | 초당 3~5회(추정) | ✅ 사용 중 `intelligence/kiwoom_flow.py`(12-17 — 1년치 채움, 리나 20:10 매일) | **A-1** | **한투 `FHKST01010900` 통합 불가 문제를 해결하는 핵심 TR!** 종가까지 통합 종가로 나옴 · 한 번에 최근 100일(이어받기 없음) → 끝 날짜를 앞으로 옮기며 과거 채움 · `limit_exh_rt`(외국인 한도소진율)도 옴 |
| `ka10008` | **주식 외국인 종목별 매매동향** | `POST /api/dostk/frgnistt` | `stk_cd` | `stk_frgnr[]`: `dt`, `chg_qty`, 보유비중 등 | **`stk_frgnr[].chg_qty` 통합** (`12-15` `-30,668`, `_AL`/`_NX` 붙여도 동일) | `[0258]` 외국인 | **✅ 통합 (KRX+NXT) 실측 확인!** | 초당 3~5회(추정) | `core/kiwoom_api.py:347` (`get_foreign_trend`) | ✅ 사용중 | **코드 주석 함정:** `:340` docstring에 `ka10009`로 오기돼 있으나 실제 호출은 `ka10008`! |
| `ka10059` | **종목별 투자자·기관별 합계** | `POST /api/dostk/stkinfo` | `dt`, `stk_cd`, `amt_qty_tp`, `trde_tp`, `unit_tp`, `stex_tp` | 투자자별(개인·외인·기관 세부) 순매수 *(문서 기준)* | `ind_invsr`, `frgnr_invsr`, `orgn`, `fnnc_invt`(금투), `insrnc`, `invtrt`(투신), `etc_fnnc`, `bank`, `penfnd_etc`(연기금) · `12-15` 외인 `+33,365` (**KRX 쪽**) | `[0796]` | **⚠️ KRX만 (`stex_tp` 0·1·2·3 전부 동일!)** | 초당 3~5회(추정) | 미사용 | **A-1** | **실측 함정!** 문서상 `stex_tp="0"`이 통합 같지만 실측은 KRX 값만 나옴. 대신 금투·투신·연기금 세부 쪼개기엔 유용 |
| `ka10009` | **주식 기관 요청** (세부 기관 동향) | `POST /api/dostk/frgnistt` | `stk_cd` *(문서 기준)* | 금투·보험·투신·은행·연기금·사모펀드 *(문서 기준)* | *(미실측)* | `[0796]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | B | `ka10059`와 차이(통합 여부 포함) 실측 필요 |
| `ka10060` | **종목별 투자자기관별 차트 / 연속매매** | `POST /api/dostk/frgnistt` (또는 `/chart`) | `dt`, `stk_cd`, `amt_qty_tp`, `trde_tp`, `unit_tp` *(문서 기준)* | 기관·외인 연속 순매수 추이 *(문서 기준)* | *(미실측)* | `[0796]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | **A-4** | 얹혀가기 ⑤축·3호 봇 레이더 후보. 정확한 URL 경로 실측 확인 필요 |
| `ka90003` | **종목별 프로그램 매매 현황** | `POST /api/dostk/mrkcond` (또는 `/pgrm`) | `stk_cd`, `dt` *(문서 기준)* | 차익·비차익 프로그램 매수·매도·순매수 *(문서 기준)* | *(미실측)* | `[0735]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | **A-3** | 장중 프로그램 매수 유입 확인용. 정확한 URL 경로 실측 확인 필요 |

---

## 4. 거래원 (창구 · '아이엠증권 양쪽' 신호 핵심)

| ID | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ka10002` | **주식 거래원 요청** | `POST /api/dostk/stkinfo` | `stk_cd` *(문서 기준)* | 당일 매도상위 1~5 창구명·수량, 매수상위 1~5 창구명·수량 *(문서 기준)* | *(미실측)* | `[0101]` 거래원 | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | **A-2** | **대장 핵심 시그널:** 아이엠증권 등이 매수·매도 양쪽에 동시 출현하는지 확인 |
| `ka10038` | **종목별 증권사 순위** | `POST /api/dostk/rkinfo` | `stk_cd`, `strt_dt`, `end_dt`, `qry_tp`, `dt` *(문서 기준)* | 회원사별 누적 매수·매도·순매수 순위 *(문서 기준)* | *(미실측)* | `[0254]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | **A-2** | 기간 누적 창구(외국계·특정 증권사) 추적용 |
| `ka10052` | **거래원 순간 거래량** | `POST /api/dostk/rkinfo` | `mmcm_cd`(회원사코드), `stk_cd`, `mrkt_tp`, `qty_tp`, `pric_tp`, `stex_tp` *(문서 기준)* | 특정 창구에서 순간 대량 체결된 종목·수량·시각 *(문서 기준)* | *(미실측)* | **`[0127]`** | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | **A-2** | 세력·외국계 창구 순간 체결 포착용 |
| `ka10039` | **증권사별 매매 상위** | `POST /api/dostk/rkinfo` | `mmcm_cd`, `trde_qty_tp`, `trde_tp`, `dt`, `stex_tp` *(문서 기준)* | 특정 증권사(예: 아이엠증권) 기준 매매 상위 종목 *(문서 기준)* | *(미실측)* | `[0255]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | B | 역방향 스캔("아이엠증권이 오늘 어디에 몰렸나") |

---

## 5. 호가 · 순위 레이더 · 공매도 · 대차 · 신용

| ID | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ka10004` | **주식 호가 (10호가·총잔량)** | `POST /api/dostk/mrkcond` | `stk_cd` *(문서 기준)* | 매도·매수 1~10호가, 총매도잔량, 총매수잔량 *(문서 기준)* | *(미실측)* | `[0101]` 호가 | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 (현재 한투 `FHKST01010200` 사용) | **A-4** | 잔량비 `2.5~3배` 확인. 한투 호가와 통합 여부 비교 필요 |
| `ka10020` | **호가잔량 상위** | `POST /api/dostk/rkinfo` | `mrkt_tp`, `sort_tp`, `trde_qty_cnd`, `stk_cnd`, `crd_cnd`, `stex_tp` *(문서 기준)* | 매도/매수 잔량비 상위 종목 리스트 *(문서 기준)* | *(미실측)* | `[0168]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | **A-4** | **3호 봇 1차 레이더 핵심!** 잔량비 `2.5~3배` 후보 자동 압축 |
| `ka10023` | **거래량 급증 상위** | `POST /api/dostk/rkinfo` | `mrkt_tp`, `sort_tp`, `tm_tp`, `trde_qty_tp`, `tm`, `stk_cnd`, `pric_tp`, `stex_tp` *(문서 기준)* | 직전 대비 거래량 급증 종목·급증률 *(문서 기준)* | *(미실측)* | `[0166]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | **A-4** | 단타·스윙 수급 폭발 1차 레이더 |
| `ka10014` | **공매도 추이** | `POST /api/dostk/shsa` | `stk_cd`, `tm_tp`, `strt_dt`, `end_dt` *(문서 기준)* | 일자별 공매도량·공매도비중·공매도금액 *(문서 기준)* | *(미실측)* | `[0136]` | KRX(추정) | 초당 3~5회(추정) | 미사용 | **A-3** | 공매도 급증 종목 회피 거름망 |
| `ka10068` | **대차거래 추이** | `POST /api/dostk/slb` | `strt_dt`, `end_dt`, `all_tp`, `stk_cd` *(문서 기준)* | 일자별 대차 체결·상환·잔고 주수·금액 *(문서 기준)* | *(미실측)* | `[0137]` | KRX(추정) | 초당 3~5회(추정) | 미사용 | **A-3** | 공매도 선행 지표(대차 잔고 급증 경고) |
| `ka10013` | **신용매매동향** | `POST /api/dostk/stkinfo` | `stk_cd`, `dt`, `qry_tp` *(문서 기준)* | 일자별 신용 신규·상환·잔고·신용비율 *(문서 기준)* | *(미실측)* | `[0141]` | KRX(추정) | 초당 3~5회(추정) | 미사용 | **A-3** | 신용비율 과열·반대매매 위험 거름망 |
| `ka10032` | **신용비율 상위** | `POST /api/dostk/rkinfo` | `mrkt_tp`, `trde_qty_tp`, `stk_cnd`, `updown_incls`, `crd_cnd`, `stex_tp` *(문서 기준)* | 신용비율 상위 종목 리스트 *(문서 기준)* | *(미실측)* | `[0142]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | B | 전체 시장 신용 과열 종목 한눈에 보기 |

---

## 6. 테마 · 종목 기본 · 차트

| ID | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `ka90001` | **테마 그룹별 등락 상위** | `POST /api/dostk/thme` | `qry_tp="0"`, `date_tp="1"`, `flu_pl_amt_tp="3"`, `stex_tp="1"` | `thema_grp[]`: `thema_grp_cd`, `thema_nm`, `flu_rt`, `rising_stk_num`, `fall_stk_num`, `dt_prft_rt`, `main_stk` | 동작 중 (일일 테마 랭킹 수집) | `[0659]` | `stex_tp="1"` (KRX) | 초당 3~5회(추정) | `core/kiwoom_api.py:263` (`get_theme_top`) | ✅ 사용중 | `stex_tp="0"`으로 바꾸면 통합 등락률인지 여유 시 확인 가능 |
| `ka90002` | **테마 구성종목 조회** | `POST /api/dostk/thme` | `thema_grp_cd`, `stex_tp="1"`, `date_tp="1"` | `thema_comp_stk[]`: `stk_cd`, `stk_nm`, `cur_prc`, `flu_rt`, `acc_trde_qty` | 동작 중 (테마별 종목 매핑) | `[0659]` | `stex_tp="1"` (KRX) | 초당 3~5회(추정) | `core/kiwoom_api.py:302` (`get_theme_stocks`) | ✅ 사용중 | — |
| `ka10001` | 주식 기본정보 | `POST /api/dostk/stkinfo` | `stk_cd` *(문서 기준)* | 현재가·시총·PER·EPS·PBR·상장주식수 *(문서 기준)* | *(미실측)* | `[0101]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 | C | 현재 네이버·한투로 충분 |
| `ka10099` | 종목정보 리스트 (마스터) | `POST /api/dostk/stkinfo` | `mrkt_tp` (`0`=코스피, `10`=코스닥) *(문서 기준)* | 전체 종목 코드·종목명·상장일·상태 *(문서 기준)* | *(미실측)* | — | 공통 | 낮음 | 미사용 | C | 종목 마스터 보강 참고용 |
| `ka10080` | 주식 분봉 차트 | `POST /api/dostk/chart` | `stk_cd`, `tic_scope`, `upd_stkpc_tp` *(문서 기준)* | 분봉 OHLCV *(문서 기준)* | *(미실측)* | `[0600]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 (한투 분봉 사용 중) | B | 한투 분봉 장애 시 백업 후보 |
| `ka10081` | 주식 일봉 차트 | `POST /api/dostk/chart` | `stk_cd`, `base_dt`, `upd_stkpc_tp` *(문서 기준)* | 일봉 OHLCV *(문서 기준)* | *(미실측)* | `[0600]` | 문서 기준(미실측) | 초당 3~5회(추정) | 미사용 (한투 일봉 사용 중) | B | 정규장 전용은 `ka11081` 계열 |

---

## 7. 계좌 · 잔고 · 실현손익 (자동 장부) · 주문

| ID | 이름 · 하는 일 | 주소 | 꼭 넣을 값 | 받는 칸 (문서 기준) | 받는 칸 (실측) | HTS 화면 | KRX/NXT/통합 | 한도 | 우리 사용처 (파일:줄) | 우선순위 | 함정·메모 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `kt00018` | **계좌평가잔고내역** (현금·신용 보유) | `POST /api/dostk/acnt` | `qry_tp="2"`, `dmst_stex_tp="KRX"` | `acnt_evlt_remn_indv_tot[]`: `stk_cd`, `stk_nm`, `rmnd_qty`, `pur_pric`, `cur_prc`, `evltv_prft`, `prft_rt`, `crd_tp` | 동작 중 (`crd_tp`로 현금/신용 구분, 연속조회 최대 10장) | `[0365]` | `KRX` (코드 기준) | **초당 1회** | `core/kiwoom_api.py:416` (`get_account_balance`) | ✅ 사용중 | **`_throttle(1.1)` + 4회 재시도 필수!** 한도 초과 시 `HTTP 429` |
| `ka10074` | **일자별 실현손익** (★ 자동 장부 정답!) | `POST /api/dostk/acnt` | `strt_dt`, `end_dt` (`YYYYMMDD`) | `dt_rlzt_pl[]`: 매수·매도금액, 실현손익, 수수료, 세금 | **`dt_rlzt_pl[]`**: `buy_amt`, `sell_amt`, **`tdy_sel_pl`(실현손익)**, `tdy_trde_cmsn`, `tdy_trde_tax` · `12-16` `615,014` · `12-14` `317,328` 일치 · **`12-15` `324,825` (기존 장부 `314,825` 오기 발견!)** | `[0356]` | 통합 (계좌 원장) | 초당 1~3회(추정) | 미사용 (장부 자동화 1순위) | **A-1** | **캡처 없이 `manual_daily.db:daily_total` 자동 적재 가능!** 수수료·세금 반영 실손익 일치 확인 |
| `ka10077` | **당일 실현손익 상세** (종목별) | `POST /api/dostk/acnt` | **`stk_cd` (필수!)** | 종목별 당일 매도 실현손익·수수료·세금 *(문서 기준)* | **`stk_cd` 비우면 오류 `1511` 발생!** → 종목별로 호출 필요 | `[0356]` 상세 | 통합 (계좌 원장) | 초당 1~3회(추정) | 미사용 (장부 자동화 1순위) | **A-1** | **실측 함정!** 전체 종목 한 번에 못 뽑음. 당일 체결(`ka10076`)이나 보유 목록에서 `stk_cd`를 뽑아 반복 호출하거나 `ka10074`와 조합 필요 |
| `ka10085` | 계좌수익률 조회 | `POST /api/dostk/acnt` | `stex_tp` *(문서 기준)* | 보유 종목별 매입가·현재가·수익률 *(문서 기준)* | *(미실측)* | `[0365]` | 문서 기준(미실측) | 초당 1~3회(추정) | 미사용 | B | `kt00018` 보조 |
| `ka10075` / `ka10076` | 미체결 / 체결 내역 | `POST /api/dostk/acnt` | `all_stk_tp`, `trde_tp`, `stk_cd`, `stex_tp` *(문서 기준)* | 당일 미체결·체결 종목 리스트 *(문서 기준)* | *(미실측)* | `[0341]` | 문서 기준(미실측) | 초당 1~3회(추정) | 미사용 | B | `ka10077`에 넣을 "오늘 판 종목 목록" 뽑는 용도로 유용 |
| `kt10001` | **현금 매도주문** | `POST /api/dostk/ordr` | `dmst_stex_tp="KRX"`, `stk_cd`, `ord_qty`, `ord_uv=""`, `trde_tp="3"`(시장가) | `ord_no`, `return_code`, `return_msg` | 동작 중 (`KRX` 거부 시 `SOR` 자동 재시도) | `[0300]` | `KRX` → `SOR` | 주문 한도 | `core/kiwoom_api.py:487` (`sell_cash_market`) | ✅ 사용중 | 리나 키움 보유 익절·트레일링·손절 청산에 사용 |
| `kt10007` | **신용 매도주문** | `POST /api/dostk/crdordr` | `dmst_stex_tp="KRX"`, `stk_cd`, `ord_qty`, `trde_tp="3"`, `crd_deal_tp="99"`(융자합) | `ord_no`, `return_code`, `return_msg` | 동작 중 (융자합 시장가 매도) | `[0300]` 신용 | `KRX` | 주문 한도 | `core/kiwoom_api.py:455` (`sell_credit_market`) | ✅ 사용중 | 신용 매도는 일반 주문(`kt10001`)이 아니라 `/crdordr` 전용! |
| `kt10000` / `kt10006` | 현금 매수 / 신용 매수주문 | `POST /api/dostk/ordr` · `/crdordr` | `dmst_stex_tp`, `stk_cd`, `ord_qty`, `ord_uv`, `trde_tp` *(문서 기준)* | `ord_no` *(문서 기준)* | *(미실측)* | `[0300]` | `KRX`/`NXT`/`SOR` | 주문 한도 | 미사용 | C | 향후 3호 봇 자동매수 시 참고 (지금은 대장 수동매수 원칙) |

---

## 8. 아라 메모 (누리 전달 포인트)

1. **`core/kiwoom_api.py:340` 주석 수정 제안:** docstring에 `ka10009`라고 적혀 있는데 실제 코드는 `ka10008`을 불러요. 나중에 코드 만질 때 맞춰 두면 헷갈리지 않아요.
2. **통합 수급은 `ka10045`로 확정:** `ka10059`는 `stex_tp`를 바꿔도 KRX만 나오므로, `[0258]`과 같은 통합 수급이 필요하면 `ka10045`를 쓰는 게 맞아요.
3. **자동 장부(`ka10074` + `ka10077`) 설계 힌트:** `ka10077`이 `stk_cd` 필수(`1511` 오류)이므로, 일별 총합은 `ka10074` 1번으로 끝내고, 종목별 상세는 `ka10076`(당일 체결)으로 오늘 매도한 `stk_cd` 목록을 먼저 뽑은 뒤 `ka10077`을 도는 2단 구조가 깔끔해 보여요!

---

## 9. ★ 누리 실측·검토 (`2026-12-16 22:30`, 엠케이전자 033160, 조회만)

| ID | 주소(실측) | 꼭 넣을 값(실측) | 받는 칸(실측) | 결과·함정 |
|---|---|---|---|---|
| `ka10002` 거래원 | `/api/dostk/stkinfo` | `stk_cd` | 단일 칸 37개: `sel_trde_ori_nm_1~5`(매도 창구명)·`sel_trde_ori_1~5`(회원사 코드)·`sel_trde_qty_1~5`, `buy_…` 같은 모양 | ✅ 12-16 매수 1위 NH투자증권(012) +61,870 · 매도 1위 키움(050) -60,457 · **회원사 코드가 같이 나옴 → ka10052 `mmcm_cd`로 씀** |
| `ka10038` 종목별 증권사 순위 | **`/api/dostk/rkinfo`** (stkinfo로 부르면 1504) | `stk_cd`·`strt_dt`·`end_dt`·`qry_tp`·`dt` | `stk_sec_rank[]`: `rank`·`mmcm_nm`·`buy_qty`·`sell_qty`·`acc_netprps_qty` | ✅ 12-01~16 1위 한국투자증권 순매수 +22,271 |
| `ka10052` 거래원 순간 거래량 | **`/api/dostk/stkinfo`** (초안의 rkinfo 아님) | **`mmcm_cd` 필수**(빈 값 1511)·`stk_cd`·`mrkt_tp`·`qty_tp`·`pric_tp`·`stex_tp` | (엠케이전자엔 결과 없음) | ⚠️ 회원사 코드 먼저(ka10002) — 아이엠증권 코드는 그 종목 상위 창구에 뜰 때 얻음 |
| `ka10014` 공매도 추이 | `/api/dostk/shsa` | `stk_cd`·`tm_tp`·`strt_dt`·`end_dt` | `shrts_trnsn[]`: `shrts_qty`·`ovr_shrts_qty`(누적)·`trde_wght`(비중)·`shrts_trde_prica`·`shrts_avg_pric` | ✅ 12-16 공매도 23,826주 |
| `ka10068` 대차거래 추이 | `/api/dostk/slb` | `strt_dt`·`end_dt`·`all_tp`·`stk_cd` | `dbrt_trde_trnsn[]`: `dbrt_trde_cntrcnt`(체결)·`dbrt_trde_rpy`(상환)·`dbrt_trde_irds`(증감)·`rmnd`(잔고 주)·`remn_amt` | ✅ (엠케이전자는 대차 0) |
| `ka10013` 신용매매동향 | `/api/dostk/stkinfo` | `stk_cd`·`dt`·`qry_tp` | `crd_trde_trend[100]`: `new`(신규)·`rpya`(상환)·`remn`(잔고)·`amt`·`pre`·`shr_rt`·`remn_rt`(잔고율) | ✅ 12-15 신규 54,108·상환 40,456·잔고 996,411 — 하루에 100일치 |
| `ka90003` 프로그램 | `/api/dostk/stkinfo` | **`trde_upper_tp`·`amt_qty_tp`·`mrkt_tp`(예 `P00101`)·`stex_tp`** | `prm_netprps_upper_50[]`: `prm_sell_amt`·`prm_buy_amt`·`prm_netprps_amt` | ⚠️ **종목별이 아니라 '프로그램 순매수 상위 50'**(12-16 1위 삼성전자) — 종목별 프로그램은 다른 TR 찾기 |
| `ka10004` 호가 | `/api/dostk/mrkcond` | `stk_cd` | 단일 칸 69개: `sel_1st~10th_pre_bid/req`… · **`tot_sel_req`·`tot_buy_req`**(총잔량) | ✅ 장후 3,715 / 8,612 — 잔량비 계산 가능(한투 호가와 통합 여부 비교는 장중에) |
| `ka10020` 호가잔량 상위 | `/api/dostk/rkinfo` | `mrkt_tp`·`sort_tp`·`trde_qty_tp`·`stk_cnd`·`crd_cnd`·`stex_tp` | `bid_req_upper[200]`: `tot_sel_req`·`tot_buy_req`·`netprps_req`·`buy_rt` | ✅ **종목코드가 `252670_AL`처럼 `_AL`(통합)** — 3호 봇 레이더 후보 |
| `ka10023` 거래량 급증 | `/api/dostk/rkinfo` | `mrkt_tp`·`sort_tp`·`tm_tp`·`trde_qty_tp`·`tm`·`stk_cnd`·`pric_tp`·`stex_tp` | `trde_qty_sdnin[200]`: `prev_trde_qty`·`now_trde_qty`·`sdnin_qty`·`sdnin_rt` | ✅ 코드 `_AL` |
| `ka10060` 투자자기관별 차트 | **`/api/dostk/chart`** | `dt`·`stk_cd`·`amt_qty_tp`·`trde_tp`·`unit_tp` | `stk_invsr_orgn_chart[100]`: ka10059 칸 + **`samo_fund`(사모)·`natn`(국가)·`etc_corp`(기타법인)·`natfor`(내외국인)** | ✅ 외국인 12-16 8,253 = ka10059와 같은 **KRX 쪽** — 기관 세부 100일치용 |

**정리(누리):**
- **통합 수급 = `ka10045`**(기관·외국인), 기관 세부(사모·연기금 등) = `ka10060`/`ka10059`(KRX 쪽).
- 바로 쓸 것: `ka10045`(12-17 수집기) · `ka10074`(키움 손익 자동 장부) · `ka10013`(신용 100일) · `ka10014`(공매도) · `ka10002`·`ka10038`(거래원).
- 코드 주석: `core/kiwoom_api.py:340` docstring `ka10009` → 실제 `ka10008`(아라 지적, 다음에 그 파일 만질 때 고침).

| `ka10170` 당일매매일지 | `/api/dostk/acnt` | `base_dt`·**`ottks_tp="2"`**(1이면 손익 칸 0)·`ch_crd_tp` | `tdy_trde_diary[]`: `stk_nm`(* = 신용)·`buy_avg_pric`·`buy_qty`·`sel_avg_pric`·`sell_qty`·`cmsn_alm_tax`·`pl_amt`·`prft_rt`·`stk_cd` | ✅ 12-17 실측 — 엠케이전자 +199,959(+3.11%) · `intelligence/kiwoom_ledger.py`에서 사용 |
| `ka10074` (추가) | | | | ✅ 12-17부터 `intelligence/kiwoom_ledger.py`(리나 15:45·20:05)에서 사용 — 하루 합계 공식값 |
