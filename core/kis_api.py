"""
kis_api.py — 한국투자증권 OpenAPI 래퍼
"""
import os
import tempfile
import time
import json
import threading
import requests
import datetime
from typing import Optional


TOKEN_TTL = 86400

# ============================================================
# 전역 호출 스로틀 (★ 2026-07-03 추가)
# ============================================================
# 기존엔 API 호출부(18곳)마다 각자 requests.get/post를 직접 호출해서
# 공용 제어 지점이 없었음. 특정 루프(예: 신규 후보 20개+ 한꺼번에 분석)
# 에서 짧은 시간에 호출이 몰리면 KIS의 "초당 거래건수 초과"에 걸리고,
# 바로 다음 루프의 잔고조회까지 실패해 watchdog이 봇을 재시작시키는
# 사고가 반복됐음(2026-07-02/03). 개별 호출부마다 딜레이를 넣는 대신,
# 이 클래스를 쓰는 모든 요청이 최소 간격을 두고 나가도록 공용 스로틀을
# 추가 — 어느 코드 경로에서 호출하든 자동으로 폭주가 완화된다.
# 프로세스별 전역이라 sbot/sbo2는 각자 별도 프로세스이므로 서로
# 영향을 주지 않고 각자 자기 호출만 스스로 페이싱한다.
_throttle_lock = threading.Lock()
_last_call_ts  = [0.0]
MIN_CALL_INTERVAL = 0.08   # 최소 호출 간격(초) — 초당 최대 약 12건


def _throttle():
    with _throttle_lock:
        now  = time.monotonic()
        wait = MIN_CALL_INTERVAL - (now - _last_call_ts[0])
        if wait > 0:
            time.sleep(wait)
        _last_call_ts[0] = time.monotonic()


# ★ 2026-12-09 키별 '공유 순번표' — 위 스로틀은 프로세스 안에서만이라, 같은 앱키·같은 계좌를 쓰는 다른 프로그램
#   (daybot 키 = daybot·리나·키키·유튜브 감시·계좌 장부… / 2번 키 = sbot·리나 스윙계좌·sbot_exit_watch)끼리 같은 초에 부딪혀
#   "원장에서 허용 가능한 초당 거래건수를 초과" 잔고조회 실패가 하루 10~30건(12-04 시세 전용 키 뒤에도 안 줄음, 13:30:00·01·02 연달아).
#   → 앱키마다·계좌 원장 조회(GET /trading/)마다 /dev/shm 작은 파일에 '마지막 호출 시각'을 두고, 파일 잠금으로 줄 세움.
#   실패해도(파일 문제 등) 조용히 그냥 보냄 — 매매가 막히는 일은 없게.
_SHARED_DIR = "/dev/shm" if os.path.isdir("/dev/shm") else tempfile.gettempdir()
KEY_MIN_INTERVAL = float(os.getenv("KIS_KEY_MIN_INTERVAL", "0.07"))    # 같은 앱키 — 초당 약 14건(한투 한도 20)
# ★ 12-12 0.35→1.0: 12-09 순번표 뒤에도 잔고조회 '초당 거래건수 초과'가 그대로(daybot 12·14 / sbot 25·31건, 1초 뒤 재시도도 거절)
#   → 한투 원장 한도가 생각보다 빡빡하다고 보고 같은 계좌 원장 조회를 1초 간격으로(대장 OK). 다음 주 건수 보고 다시 판단.
LEDGER_MIN_INTERVAL = float(os.getenv("KIS_LEDGER_MIN_INTERVAL", "1.0"))  # 같은 계좌 원장 조회(잔고·주문가능·체결) — 초당 1건


def _shared_wait(tag: str, interval: float) -> float:
    """같은 tag를 쓰는 모든 프로세스가 interval 간격을 지키게 기다림. → 기다린 초."""
    waited = 0.0
    try:
        import fcntl
        fd = os.open(os.path.join(_SHARED_DIR, f"yeongam9_kis_{tag}.ts"), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            raw = os.pread(fd, 32, 0).decode(errors="ignore").strip()
            last = float(raw) if raw else 0.0
            wait = interval - (time.time() - last)
            if 0 < wait <= interval:
                time.sleep(wait)
                waited = wait
            os.pwrite(fd, f"{time.time():.6f}".ljust(32).encode(), 0)
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)
    except Exception:
        pass
    return waited


def _tag(s) -> str:
    import hashlib
    return hashlib.sha1(str(s).encode()).hexdigest()[:10]


def _shared_throttle(url: str, kwargs: dict, method: str) -> None:
    h = kwargs.get("headers") or {}
    key = h.get("appkey") or h.get("appKey")
    if key:
        _shared_wait("k" + _tag(key), KEY_MIN_INTERVAL)
    cano = (kwargs.get("params") or {}).get("CANO")
    if method == "GET" and cano and "/trading/" in str(url):
        _shared_wait("a" + _tag(cano), LEDGER_MIN_INTERVAL)


def _get(*args, **kwargs):
    _throttle()
    _shared_throttle(args[0] if args else kwargs.get("url", ""), kwargs, "GET")
    return requests.get(*args, **kwargs)


def _post(*args, **kwargs):
    _throttle()
    _shared_throttle(args[0] if args else kwargs.get("url", ""), kwargs, "POST")
    return requests.post(*args, **kwargs)



def round_qty(amount: float, unit: float, qty: int, psbl: float, over: float) -> int:
    """★ 12-08 목표 금액에 가장 가까운 주 수(반올림) — 목표보다 over(비율)까지만 넘고 주문가능 현금 안에서. 아니면 qty 그대로."""
    near = int(amount / unit + 0.5)
    if near > qty and near * unit <= amount * (1 + over) and near * unit <= psbl:
        return near
    return qty

class KisAPI:

    def __init__(self, appkey=None, secret=None, cano=None, acnt=None, token_tag=None):
        self.appkey   = appkey   or os.getenv("KIS_APPKEY")
        self.secret   = secret   or os.getenv("KIS_SECRET")
        self.cano     = cano     or os.getenv("KIS_CANO")
        self.acnt     = acnt     or os.getenv("KIS_ACNT_PRDT_CD")
        self.base_url = "https://openapi.koreainvestment.com:9443"
        self._token_tag = token_tag      # ★ 12-04 시세 전용 키는 토큰 캐시 파일을 따로(같은 계좌 파일을 서로 덮어쓰며 재발급 핑퐁 방지)

        self.token_expires_at = None
        self.token           = self._issue_token()
        self.token_issued_at = time.time()
        self._mkt_cache      = {}

    # ============================================================
    # 토큰
    # ============================================================
    def _token_dat_path(self) -> str:
        """계좌별 토큰 캐시 파일 경로"""
        _base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(_base, f"token_{self._token_tag}.dat" if getattr(self, "_token_tag", None)
                            else f"token_{self.cano}.dat")

    @classmethod
    def for_quotes(cls):
        """★ 2026-12-04 대장 — 시세 전용 한투 앱키(.env KIS_QUOTE_APPKEY/KIS_QUOTE_SECRET)로 만든 API.
        daybot 계좌 키(1번)를 20곳 넘게 같이 써서 daybot 잔고조회가 '초당 거래건수 초과'로 자주 실패 →
        시세만 보는 분석·스캔 프로그램은 이걸로. 키가 없으면 예전처럼 1번 키(KisAPI()). 주문·잔고엔 쓰지 말 것."""
        ak, sk = os.getenv("KIS_QUOTE_APPKEY"), os.getenv("KIS_QUOTE_SECRET")
        if ak and sk:
            return cls(appkey=ak, secret=sk, token_tag="quote")
        return cls()

    def _issue_token(self) -> str:
        # 1) 계좌별 token.dat 캐시 확인
        try:
            import pickle as _pk
            _tdat = self._token_dat_path()
            if os.path.exists(_tdat):
                _d = _pk.load(open(_tdat, "rb"))
                _ok = (
                    _d.get("api_key", "") == self.appkey
                    and "access_token_token_expired" in _d
                    and datetime.datetime.now() <
                        datetime.datetime.strptime(
                            _d["access_token_token_expired"], "%Y-%m-%d %H:%M:%S")
                        - datetime.timedelta(hours=1)
                )
                if _ok and _d.get("access_token"):
                    print(f"✅ 토큰 캐시 사용 [{self.cano}] (만료:{_d['access_token_token_expired']})")
                    # ★ 2026-09-07: 캐시 재사용 시에도 "진짜" 만료시각을
                    #   기억해둬야 함 — 안 그러면 refresh_token_if_needed()가
                    #   프로세스 시작시각 기준으로 23시간을 다시 세서, 이미
                    #   반나절 넘게 산 캐시토큰을 "아직 23시간 남음"으로
                    #   착각함(자정 무렵 재부팅 후 실제로 발생 — sbot/sbo2가
                    #   00시부터 chk-holiday 등 모든 API가 조용히 실패했는데
                    #   refresh 타이머는 프로세스 시작 기준이라 정오 넘어서야
                    #   돌았던 사고).
                    self.token_expires_at = datetime.datetime.strptime(
                        _d["access_token_token_expired"], "%Y-%m-%d %H:%M:%S")
                    return _d["access_token"]
                else:
                    os.remove(_tdat)
                    print(f"⚠️ 토큰 캐시 만료/불일치 [{self.cano}] - 재발급")
        except Exception:
            pass

        # 2) 신규 발급
        url  = f"{self.base_url}/oauth2/tokenP"
        body = {"grant_type": "client_credentials",
                "appkey": self.appkey, "appsecret": self.secret}
        try:
            res = _post(url, json=body, timeout=10).json()
            if "error_code" in res:
                print(f"❌ 토큰 발급 오류 [{self.cano}]: {res.get('error_description', res['error_code'])}")
                return ""
            token = res.get("access_token", "")
            exp   = res.get("access_token_token_expired", "")
            if token and exp:
                try:
                    self.token_expires_at = datetime.datetime.strptime(
                        exp, "%Y-%m-%d %H:%M:%S")
                except Exception:
                    pass
            if token:
                try:
                    import pickle as _pk2
                    _tp = self._token_dat_path()          # ★ 12-10 아라 기타 지도 3: 임시 파일에 쓰고 바꿔치기(쓰다 끊겨도 반쪽 파일 안 남게)
                    with open(_tp + ".tmp", "wb") as _f:
                        _pk2.dump({"access_token": token,
                                   "access_token_token_expired": exp,
                                   "api_key": self.appkey,
                                   "timestamp": int(time.time())}, _f)
                    os.replace(_tp + ".tmp", _tp)
                except Exception as e:
                    print(f"⚠️ 토큰 캐시 저장 실패(다음 시작 때 재발급됨): {e}")   # ★ 11-13 (리뷰 6번)
                print(f"✅ 한투 토큰 발급 완료 [{self.cano}]")
            return token
        except Exception as e:
            print(f"❌ 토큰 발급 실패: {e}"); return ""

    def refresh_token_if_needed(self):
        """
        ★ 2026-09-07: 판단 기준을 "프로세스 시작 후 경과시간"에서
          "토큰의 실제 만료시각(token_expires_at)"으로 교체.
          기존엔 __init__ 시점(=프로세스 시작시각)부터 23시간을 셌는데,
          캐시된(이미 몇시간 써버린) 토큰을 재사용한 경우 실제 만료가
          훨씬 먼저 옴 — 재부팅 후 이 프로세스가 그런 토큰을 물려받으면
          진짜 만료 이후에도 한참(최대 11시간) 갱신을 안 해서, 그동안
          모든 API 호출이 조용히 실패함(2026-09-07 새벽 실사례).
        """
        _need_refresh = (
            self.token_expires_at is None
            or datetime.datetime.now() >= self.token_expires_at - datetime.timedelta(hours=1)
        )
        if _need_refresh:
            print("🔄 토큰 갱신 중...")
            try:
                _tdat = self._token_dat_path()
                if os.path.exists(_tdat): os.remove(_tdat)
            except Exception: pass
            self.token           = self._issue_token()
            self.token_issued_at = time.time()

    def get_hashkey(self, data: dict) -> str:
        url = f"{self.base_url}/uapi/hashkey"
        headers = {"Content-Type": "application/json",
                   "appkey": self.appkey, "appsecret": self.secret}
        try:
            return _post(url, headers=headers,
                                 data=json.dumps(data), timeout=10).json().get("HASH", "")
        except Exception as e:
            print(f"⚠️ 해시키 발급 실패: {e}"); return ""

    # ============================================================
    # 계좌 조회
    # ============================================================
    def get_buyable_cash(self) -> int:
        url = f"{self.base_url}/uapi/domestic-stock/v1/trading/inquire-balance"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "TTTC8434R"}
        params  = {
            "CANO": self.cano, "ACNT_PRDT_CD": self.acnt,
            "AFHR_FLPR_YN": "N", "OFL_YN": "",
            "INQR_DVSN": "01", "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N", "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00", "CTX_AREA_FK100": "", "CTX_AREA_NK100": "",
        }
        try:
            res     = _get(url, headers=headers, params=params, timeout=10).json()
            output2 = res.get("output2", [{}])[0] if res.get("output2") else {}
            cash    = (output2.get("dnca_tot_amt") or
                       output2.get("prvs_rcdl_excc_amt") or
                       output2.get("tot_evlu_amt") or 0)
            return int(float(cash))
        except Exception as e:
            print(f"❌ 예수금 조회 오류: {e}"); return 0

    def get_psbl_order_cash(self, code: str, price: float = 0) -> int:
        url = f"{self.base_url}/uapi/domestic-stock/v1/trading/inquire-psbl-order"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "TTTC8908R"}
        params  = {"CANO": self.cano, "ACNT_PRDT_CD": self.acnt,
                   "PDNO": code, "ORD_UNPR": str(int(price)),
                   "ORD_DVSN": "01", "CMA_EVLU_AMT_ICLD_YN": "N",
                   "OVRS_ICLD_YN": "N"}
        try:
            res    = _get(url, headers=headers, params=params, timeout=10).json()
            output = res.get("output", {})
            cash   = (output.get("nrcvb_buy_amt") or
                      output.get("max_buy_amt") or
                      output.get("ord_psbl_cash") or 0)
            result = int(float(cash))
            print(f"   💰 주문가능 {code}: {result:,}원")
            return result
        except Exception as e:
            print(f"❌ 주문가능금액 조회 오류: {e}"); return 0

    @staticmethod
    def _balance_pages(url: str, headers: dict, params: dict, max_pages: int = 10):
        """★ 2026-11-13 (제미나이 리뷰 2번) — 한투 inquire-balance는 한 번에 최대 50종목만 줌. 응답 헤더 tr_cont가
        F/M이면 ctx_area_fk100/nk100으로 다음 페이지를 이어 받음(요청 헤더 tr_cont=N). 안 그러면 50종목 넘는
        계좌에서 뒷순위 종목이 '수동매도'로 오판됨. → (마지막 응답 json, output1 전체 목록). 어느 페이지든 실패면
        그 실패 응답을 그대로 돌려줘 호출부의 기존 재시도·캐시 유지 처리를 탐."""
        hdr, prm, rows, res = dict(headers), dict(params), [], {}
        for _ in range(max_pages):
            r = _get(url, headers=hdr, params=prm, timeout=10)
            res = r.json()
            if res.get("rt_cd", "") != "0":
                return res, []
            rows += res.get("output1", []) or []
            nk = (res.get("ctx_area_nk100") or "").strip()
            if r.headers.get("tr_cont", "") in ("F", "M") and nk:
                prm["CTX_AREA_FK100"] = res.get("ctx_area_fk100", "")
                prm["CTX_AREA_NK100"] = res.get("ctx_area_nk100", "")
                hdr["tr_cont"] = "N"
                continue
            break
        return res, rows

    def get_current_positions(self, force: bool = False) -> dict:
        # ★ 30초 캐시 (API 호출 횟수 제한 대응)
        # ★ 2026-10-06: force=True면 캐시 무시 — 주문 직후 체결여부를
        #   실계좌로 대조해야 하는 경로(daybot 미체결취소/매도검증)용.
        _now = time.time()
        if (not force and hasattr(self, '_pos_cache') and self._pos_cache
                and _now - self._pos_cache_ts < 60):
            return self._pos_cache
        url = f"{self.base_url}/uapi/domestic-stock/v1/trading/inquire-balance"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "TTTC8434R"}
        params  = {
            "CANO": self.cano, "ACNT_PRDT_CD": self.acnt,
            "AFHR_FLPR_YN": "N", "OFL_YN": "",
            "INQR_DVSN": "01", "UNPR_DVSN": "01",
            "FUND_STTL_ICLD_YN": "N", "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00", "CTX_AREA_FK100": "", "CTX_AREA_NK100": "",
        }
        _etf_skip = ["KODEX","TIGER","KBSTAR","ARIRANG","HANARO",
                     "KOSEF","TREX","SOL","ACE","PLUS","RISE"]
        for _retry in range(3):
            try:
                res, rows = self._balance_pages(url, headers, params)
                # ★ API 응답 자체의 성공/실패 여부를 rt_cd로 먼저 판별
                #   (rt_cd!="0" = 진짜 API 실패 → 재시도/캐시유지, 호출측엔 None 반환
                #    rt_cd=="0"인데 output1이 비어있음 = 정상적으로 보유종목 0개 → {} 반환)
                rt_cd = res.get("rt_cd", "")
                if rt_cd != "0":
                    # ★ 11-13 시각·계좌 끝자리 — 같은 계좌를 동시에 조회하는 다른 프로그램과 시간 대조용
                    print(f"⚠️ 잔고조회 API 실패(rt_cd={rt_cd}) [{datetime.datetime.now():%H:%M:%S} ·{str(self.cano)[-2:]}]: {res.get('msg1','')}")
                    if _retry < 2:
                        print(f"⚠️ 잔고 빈값 — 재시도 {_retry+1}/3")
                        time.sleep(1)
                        continue
                    else:
                        if hasattr(self, '_pos_cache') and self._pos_cache:
                            print(f"⚠️ 잔고조회 API 실패 — 이전 캐시 유지 ({len(self._pos_cache)}종목)")
                            return self._pos_cache
                        return None   # ★ 진짜 실패 — 호출측이 캐시 유지 판단할 수 있게 None

                pos = {}
                for item in rows:
                    qty = int(item.get("hldg_qty", 0))
                    if qty <= 0: continue
                    code = item.get("pdno")
                    name = item.get("prdt_name", "")
                    # ETF 필터 (코드 6자리 영숫자 아니면 제외)
                    # ★ 2026-10-06: isdigit() → 6자리 영숫자 — KRX 신규상장
                    #   종목은 0035S0처럼 영문이 섞인 코드를 쓰는데, 숫자만
                    #   허용하던 기존 필터가 이걸 잔고에서 빼버려서 daybot이
                    #   방금 산 종목을 "수동매도"로 오판해 감시를 끊고 있었음.
                    if not (len(code) == 6 and code.isalnum()) or any(s in name for s in _etf_skip):
                        print(f'⚠️ 포지션 제외 (ETF/기타): {code} {name}')
                        continue
                    avg  = float(item.get("pchs_avg_pric", 0))
                    # ★ 2026-09-09: prdt_name(한투가 실시간으로 주는 정확한
                    #   종목명)을 ETF필터링에만 쓰고 버리고 있었음 — sbo2가
                    #   신규/수동매수 포지션 입양 시 이 이름을 못 받아서
                    #   로컬 DB(kr_theme_finance.db) 폴백만 타는데, 거기
                    #   없는 종목(448900 실사례)은 코드 그대로 표시되는
                    #   문제로 발견(대장 지적 — 상태로그에 이름 대신 코드만
                    #   찍힘). 한투 API가 이미 정확한 이름을 주고 있으니
                    #   그대로 반환값에 포함.
                    pos[code] = {"entry_price": avg, "qty": qty, "name": name}

                # ★ rt_cd=="0"(API 정상응답) → pos가 비어도 "진짜 0종목"으로 확정, 캐시 갱신
                self._pos_cache = pos
                self._pos_cache_ts = time.time()
                return pos
            except Exception as e:
                print(f"❌ 보유종목 조회 오류({_retry+1}/3): {e}")
                if _retry < 2:
                    time.sleep(1)
                else:
                    if hasattr(self, '_pos_cache') and self._pos_cache:
                        print(f"⚠️ 잔고조회 예외 — 이전 캐시 유지 ({len(self._pos_cache)}종목)")
                        return self._pos_cache
                    return None  # ★ 캐시도 없으면 None — {} 반환 시 positions.clear()로
                                 #   모든 보유종목이 사라지는 치명적 버그 방지
        return None  # ★ for루프 정상종료 없이 빠져나온 경우도 None으로 안전하게

    # ============================================================
    # 시세 조회
    # ============================================================
    def get_market_data(self, code: str) -> dict:
        if code in self._mkt_cache:
            data, ts = self._mkt_cache[code]
            if time.time() - ts < 30:
                return data
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-price"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHKST01010100"}
        # ★ 2026-07-16: FID_COND_MRKT_DIV_CODE를 "J"(KRX 전용)→"UN"(통합,
        #   KRX+NXT)로 변경. 넥스트레이드(NXT) 대체거래소가 08:00~09:00/
        #   18:00~20:00 시간대에 실거래를 제공하는데, "J"로 조회하면 이
        #   시간대엔 KRX 쪽에 거래가 없어 전일종가로 완전히 고정된 값을
        #   반환함 — sbo2 매도체크(SELL_START_TIME=0800)가 이 시간대에
        #   실제 NXT 가격 급등/급락을 못 보고 있었음(사용자 지적, 실측
        #   확인: J=82000/0.00%, UN=86900/+5.98% 동시조회 시).
        params  = {"FID_COND_MRKT_DIV_CODE": "UN", "FID_INPUT_ISCD": code}
        try:
            result = _get(url, headers=headers, params=params, timeout=10).json().get("output")
            if result:
                self._mkt_cache[code] = (result, time.time())
            return result
        except Exception as e:
            print(f"⚠️ 시세 조회 오류 {code}: {e}"); return None

    def get_execution_strength(self, code: str) -> Optional[float]:
        """당일 체결강도(%) — 주식현재가 체결(FHKST01010300)의 tday_rltv.
        ★ 2026-10-06 신규(3개월수급 당일주도주 A조건용). 실패 시 None."""
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-ccnl"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHKST01010300"}
        params  = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}
        try:
            out = _get(url, headers=headers, params=params, timeout=10).json().get("output") or []
            val = out[0].get("tday_rltv") if out else None
            return float(val) if val not in (None, "") else None
        except Exception as e:
            print(f"⚠️ 체결강도 조회 오류 {code}: {e}"); return None

    def get_multi_price(self, codes: list, pause: float = 0.0, market: str = "J") -> dict:
        """관심종목 복수시세(FHKST11300006) — 한 번에 최대 30종목.
        ★ 2026-10-06 신규(주도주검색식3 파이썬판: 수백 종목 거래대금 순위를
          적은 호출로 계산). 반환: {code: {"price","chg","high","prev_close",
          "value","volume","name"}} — 실패한 묶음은 빠진다.
        ★ 2026-10-26 market: "J"=KRX(기본) · "NX"=NXT만(프리장 08:00~08:50 시세, NXT 안 되는 종목은 가격 0) · "UN"=통합."""
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/intstock-multprice"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHKST11300006", "custtype": "P"}

        def num(v):
            try:
                return float(v or 0)
            except (TypeError, ValueError):
                return 0.0
        out = {}
        for i in range(0, len(codes), 30):
            if i and pause:
                time.sleep(pause)   # 전 종목 조회 시 다른 봇과 초당 호출 한도 나눠 쓰기
            chunk  = codes[i:i + 30]
            params = {}
            for k, c in enumerate(chunk, 1):
                params[f"FID_COND_MRKT_DIV_CODE_{k}"] = market
                params[f"FID_INPUT_ISCD_{k}"] = c
            try:
                res = _get(url, headers=headers, params=params, timeout=10).json()
                for it in res.get("output") or []:
                    code = (it.get("inter_shrn_iscd") or "").strip()
                    if not code:
                        continue
                    price = num(it.get("inter2_prpr"))
                    out[code] = {
                        "name":       (it.get("inter_kor_isnm") or "").strip(),
                        "price":      price,
                        "chg":        num(it.get("prdy_ctrt")),
                        "high":       num(it.get("inter2_hgpr")),
                        # ★ 2026-10-14 리나 투매 알림(20일 신저가·오후반등) — 저가·시가 추가
                        "low":        num(it.get("inter2_lwpr")),
                        "open":       num(it.get("inter2_oprc")),
                        "prev_close": num(it.get("inter2_prdy_clpr")),
                        "value":      num(it.get("acml_tr_pbmn")),
                        "volume":     num(it.get("acml_vol")),
                        "ask_rsqn":   num(it.get("total_askp_rsqn")),   # 매도호가 총잔량
                        "bid_rsqn":   num(it.get("total_bidp_rsqn")),   # 매수호가 총잔량
                    }
            except Exception as e:
                print(f"⚠️ 복수시세 조회 오류({len(chunk)}종목): {e}")
        return out

    def get_minute_bars(self, code: str, hhmmss: str = None) -> list:
        """당일 1분봉(FHKST03010200) — hhmmss 이전 최대 30개, 최신→과거.
        ★ 2026-10-06 신규. 반환: [{"time": "HHMMSS", "price", "volume",
          "acml_value"}] (acml_value = 그 시점 누적 거래대금, 없으면 0)."""
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHKST03010200", "custtype": "P"}
        hhmmss = hhmmss or datetime.datetime.now().strftime("%H%M%S")
        params = {"FID_ETC_CLS_CODE": "", "FID_COND_MRKT_DIV_CODE": "J",
                  "FID_INPUT_ISCD": code, "FID_INPUT_HOUR_1": hhmmss,
                  "FID_PW_DATA_INCU_YN": "N"}
        try:
            res = _get(url, headers=headers, params=params, timeout=10).json()
            bars = []
            for b in res.get("output2") or []:
                t = str(b.get("stck_cntg_hour") or "")
                if len(t) != 6:
                    continue
                bars.append(self._minute_bar(b, t))
            return bars
        except Exception as e:
            print(f"⚠️ 분봉 조회 오류 {code}: {e}")
            return []

    @staticmethod
    def _minute_bar(b: dict, t: str) -> dict:
        price = float(b.get("stck_prpr") or 0)
        return {"date": str(b.get("stck_bsop_date") or ""), "time": t, "price": price,
                "high": float(b.get("stck_hgpr") or price), "low": float(b.get("stck_lwpr") or price),
                "volume": float(b.get("cntg_vol") or 0),
                "acml_value": float(b.get("acml_tr_pbmn") or 0)}

    def get_minute_bars_by_date(self, code: str, date: str, hhmmss: str) -> list:
        """일별 1분봉(FHKST03010230) — date(YYYYMMDD) hhmmss 이전 최대 120개, 최신→과거.
        과거 날짜 분봉까지 이어 받을 수 있음(단타000 5분봉 CCI(100)용, 2026-10-06 신규)."""
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-time-dailychartprice"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHKST03010230", "custtype": "P"}
        params = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
                  "FID_INPUT_HOUR_1": hhmmss, "FID_INPUT_DATE_1": date,
                  "FID_PW_DATA_INCU_YN": "Y", "FID_FAKE_TICK_INCU_YN": ""}
        try:
            res = _get(url, headers=headers, params=params, timeout=10).json()
            return [self._minute_bar(b, str(b.get("stck_cntg_hour") or ""))
                    for b in res.get("output2") or [] if len(str(b.get("stck_cntg_hour") or "")) == 6]
        except Exception as e:
            print(f"⚠️ 일별분봉 조회 오류 {code}: {e}")
            return []

    def get_time_ticks(self, code: str, hhmmss: str) -> list:
        """당일 시간대별 체결(FHPST01060000) — hhmmss 이전 체결 내역(최신→과거).
        ★ 2026-10-06 신규(단타000 "최근 1분 체결건수"를 30건 넘게 세려고).
        반환: [{"time": "HHMMSS", "acml_vol": float}] — acml_vol(누적거래량)은
        체결마다 달라서 페이지를 이어 받을 때 중복 제거 키로 쓴다."""
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-time-itemconclusion"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHPST01060000", "custtype": "P"}
        params = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code,
                  "FID_INPUT_HOUR_1": hhmmss}
        try:
            res = _get(url, headers=headers, params=params, timeout=10).json()
            return [{"time": str(o.get("stck_cntg_hour") or ""),
                     "acml_vol": float(o.get("acml_vol") or 0)}
                    for o in res.get("output2") or [] if len(str(o.get("stck_cntg_hour") or "")) == 6]
        except Exception as e:
            print(f"⚠️ 시간대별체결 조회 오류 {code}: {e}")
            return []

    def get_ccnl(self, code: str) -> dict:
        """체결(FHKST01010300) — 당일 체결강도 + 최근 체결 30건 시각.
        ★ 2026-10-06 신규(단타000). 반환: {"strength": float|None, "ticks": ["HHMMSS", ...]}"""
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-ccnl"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHKST01010300"}
        params  = {"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code}
        try:
            out = _get(url, headers=headers, params=params, timeout=10).json().get("output") or []
            val = out[0].get("tday_rltv") if out else None
            return {"strength": float(val) if val not in (None, "") else None,
                    "ticks": [str(o.get("stck_cntg_hour") or "") for o in out]}
        except Exception as e:
            print(f"⚠️ 체결 조회 오류 {code}: {e}")
            return {"strength": None, "ticks": []}

    def get_value_rank(self, blng: str = "3", market: str = "0000") -> list:
        """거래량순위 API(FHPST01710000) — 최대 30건. blng: 0 평균거래량,
        1 거래증가율, 3 거래금액순. market: 0000 전체, 0001 코스피, 1001 코스닥.
        ★ 2026-10-06 신규. 반환: [(code, name)]"""
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/volume-rank"
        headers = {"Content-Type": "application/json",
                   "authorization": f"Bearer {self.token}",
                   "appKey": self.appkey, "appSecret": self.secret,
                   "tr_id": "FHPST01710000", "custtype": "P"}
        params  = {"FID_COND_MRKT_DIV_CODE": "J", "FID_COND_SCR_DIV_CODE": "20171",
                   "FID_INPUT_ISCD": market, "FID_DIV_CLS_CODE": "0",
                   "FID_BLNG_CLS_CODE": blng, "FID_TRGT_CLS_CODE": "111111111",
                   "FID_TRGT_EXLS_CLS_CODE": "000000",
                   "FID_INPUT_PRICE_1": "0", "FID_INPUT_PRICE_2": "0",
                   "FID_VOL_CNT": "0", "FID_INPUT_DATE_1": "0"}
        try:
            res = _get(url, headers=headers, params=params, timeout=10).json()
            return [((i.get("mksc_shrn_iscd") or "").strip(), (i.get("hts_kor_isnm") or "").strip())
                    for i in res.get("output") or [] if i.get("mksc_shrn_iscd")]
        except Exception as e:
            print(f"⚠️ 거래순위 조회 오류: {e}")
            return []

    def get_rise_rank(self, market: str = "0000") -> list:
        """등락률(상승률) 순위 API(FHPST01700000) — 최대 30건.
        ★ 2026-10-06 신규(주도주3 후보 풀 보완). 반환: [(code, name)]"""
        url = f"{self.base_url}/uapi/domestic-stock/v1/ranking/fluctuation"
        headers = {"Content-Type": "application/json",
                   "authorization": f"Bearer {self.token}",
                   "appKey": self.appkey, "appSecret": self.secret,
                   "tr_id": "FHPST01700000", "custtype": "P"}
        params  = {"fid_cond_mrkt_div_code": "J", "fid_cond_scr_div_code": "20170",
                   "fid_input_iscd": market, "fid_rank_sort_cls_code": "0",
                   "fid_input_cnt_1": "0", "fid_prc_cls_code": "0",
                   "fid_input_price_1": "", "fid_input_price_2": "", "fid_vol_cnt": "",
                   "fid_trgt_cls_code": "0", "fid_trgt_exls_cls_code": "0",
                   "fid_div_cls_code": "0", "fid_rsfl_rate1": "", "fid_rsfl_rate2": ""}
        try:
            res = _get(url, headers=headers, params=params, timeout=10).json()
            return [((i.get("stck_shrn_iscd") or "").strip(), (i.get("hts_kor_isnm") or "").strip())
                    for i in res.get("output") or [] if i.get("stck_shrn_iscd")]
        except Exception as e:
            print(f"⚠️ 등락률순위 조회 오류: {e}")
            return []

    def get_hoga(self, code: str) -> dict:
        """
        주식현재가 호가/예상체결 조회 (FHKST01010200)
        반환: {
            "total_ask_rsqn": 총 매도호가 잔량,
            "total_bid_rsqn": 총 매수호가 잔량,
            "ask_bid_ratio":  매도/매수 비율 (3이상 = 눌린 스프링),
            "ntby_rsqn":      순매수 잔량
        }
        """
        # 30초 캐시
        cache_key = f"hoga_{code}"
        if cache_key in self._mkt_cache:
            data, ts = self._mkt_cache[cache_key]
            if time.time() - ts < 30:
                return data

        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-asking-price-exp-ccn"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHKST01010200"}
        # ★ 2026-07-16: get_market_data()와 동일 사유로 "J"→"UN" 변경 (NXT 반영)
        params  = {"FID_COND_MRKT_DIV_CODE": "UN", "FID_INPUT_ISCD": code}
        try:
            res = _get(url, headers=headers,
                               params=params, timeout=5).json()
            out = res.get("output1", {})
            if not out:
                return {}
            def safe_int(v):
                try: return int(str(v).replace(",", "") or 0)
                except: return 0

            total_ask = safe_int(out.get("total_askp_rsqn", 0))
            total_bid = safe_int(out.get("total_bidp_rsqn", 0))
            ntby      = safe_int(out.get("ntby_aspr_rsqn", 0))
            ratio     = round(total_ask / total_bid, 2) if total_bid > 0 else 0.0

            result = {
                "total_ask_rsqn": total_ask,
                "total_bid_rsqn": total_bid,
                "ask_bid_ratio":  ratio,
                "ntby_rsqn":      ntby,
            }
            self._mkt_cache[cache_key] = (result, time.time())
            return result
        except Exception as e:
            print(f"⚠️ 호가 조회 오류 {code}: {e}")
            return {}

    def is_market_open(self) -> Optional[bool]:
        """오늘 장 개설 여부 체크 (공휴일/휴장일 포함).
        ★ 2026-08-17: 실패 시 반환값을 True(개장)에서 None(판단불가)으로
          변경 — 기존엔 API 오류/빈응답 시 "장 열림"으로 fail-open 처리
          했는데, sbot이 3일째(08-14부터) 재시작 없이 돌던 중 08-17 광복절
          대체공휴일 아침에 이 호출이 일시적으로 실패해 "휴장 아님"으로
          잘못 캐시되고, sbot.py가 하루 1회만 재확인하는 구조라 그날 내내
          (08:50 넘도록 매수시도 직전까지) 휴장일을 정상 개장일로 착각한
          채 계속 돌았던 사고가 있었음(사용자 발견). 호출부(sbot.py/
          sbo2.py)가 None이면 그날 캐시하지 않고 다음 루프(30초 후)에
          바로 재시도하도록 수정 — 실패해도 노출 구간이 하루가 아니라
          최대 한 루프로 줄어듦.
        """
        try:
            url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/chk-holiday"
            headers = {"authorization": f"Bearer {self.token}",
                       "appkey": self.appkey, "appsecret": self.secret,
                       "tr_id": "CTCA0903R"}
            today  = datetime.datetime.now().strftime("%Y%m%d")
            params = {"BASS_DT": today, "CTX_AREA_NK": "", "CTX_AREA_FK": ""}
            res    = _get(url, headers=headers, params=params, timeout=5).json()
            output = res.get("output", [])
            if not output:
                # ★ 2026-10-05 — 토큰 만료 등 인증 오류도 output이 없는
                #   형태로 오는 경우가 있어(sector_monitor.py 토큰 미갱신
                #   사고로 발견), rt_cd/msg1을 같이 찍어 원인 구분이
                #   되게 함.
                print(f"⚠️ 휴장일 체크 응답 없음 — 판단불가(다음 루프 재시도) "
                      f"[rt_cd={res.get('rt_cd')}, msg1={res.get('msg1')}]")
                return None
            # ★ 12-31 누리 발견: 'bzdy_yn'은 은행 영업일이라 12-31(연말 휴장)도 'Y' → 봇·리나·섹터 수집이 휴장일을 장날로 착각.
            #   주식시장 개장 여부는 'opnd_yn'(개장일 여부) — 12-30 Y · 12-31 N · 1-1 N · 1-4 Y(한투 실측). 칸이 없으면 예전 칸으로.
            o0 = output[0]
            is_open = (o0.get("opnd_yn") or o0.get("bzdy_yn", "Y")) == "Y"
            if not is_open:
                print(f"🎌 오늘은 휴장일입니다")
            return is_open
        except Exception as e:
            print(f"⚠️ 휴장일 체크 오류: {e} — 판단불가(다음 루프 재시도)")
            return None

    def get_market_index(self) -> dict:
        """
        코스피/코스닥 등락률 조회.
        ★ 네이버 금융 API 사용 (한투 지수 API 인증 문제로 대체)
        """
        result = {"kospi": 0.0, "kosdaq": 0.0}
        headers = {"User-Agent": "Mozilla/5.0"}
        for symbol, key in [("KOSPI", "kospi"), ("KOSDAQ", "kosdaq")]:
            try:
                res  = _get(
                    f"https://m.stock.naver.com/api/index/{symbol}/basic",
                    headers=headers, timeout=5,
                ).json()
                rate = float(res.get("fluctuationsRatio", 0) or 0)
                result[key] = rate
            except Exception as e:
                print(f"⚠️ 지수 조회 오류 {key}: {e}")
        return result

    def get_sector_change_rates(self, sector_code_map: dict) -> dict:
        result  = {}
        url     = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-index-price"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "FHPUP03500100"}
        for code in sector_code_map.keys():
            params = {"FID_COND_MRKT_DIV_CODE": "U", "FID_INPUT_ISCD": code}
            try:
                res  = _get(url, headers=headers, params=params, timeout=3).json()
                rate = float(res.get("output", {}).get("bstp_nmix_prdy_ctrt", 0) or 0)
                result[code] = rate
                time.sleep(0.05)
            except Exception:
                pass
        return result

    def get_technical_indicators(self, code: str, cache: dict) -> dict:
        """
        ★ v2 — MACD / 볼린저밴드 / 스토캐스틱 추가
        기존 일봉 데이터 재사용 (추가 API 호출 없음)
        """
        if code in cache:
            cached_data, cached_time = cache[code]
            if time.time() - cached_time < 300:
                return cached_data

        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice"
        headers = {"Content-Type": "application/json",
                   "authorization": f"Bearer {self.token}",
                   "appKey": self.appkey, "appSecret": self.secret,
                   "tr_id": "FHKST03010100"}
        end_date   = datetime.datetime.now().strftime("%Y%m%d")
        start_date = (datetime.datetime.now() - datetime.timedelta(days=290)).strftime("%Y%m%d")  # ★ 200 MA 확보위해 290일 (영업일 ~200일)
        params = {"fid_cond_mrkt_div_code": "J", "fid_input_iscd": code,
                  "fid_input_date_1": start_date, "fid_input_date_2": end_date,
                  "fid_period_div_code": "D", "fid_org_adj_prc": "0"}
        try:
            res     = _get(url, headers=headers, params=params, timeout=10).json()
            candles = res.get("output2", [])
            if len(candles) < 26: return {}

            closes = [int(x["stck_clpr"]) for x in candles if x.get("stck_clpr")]
            highs  = [int(x["stck_hgpr"]) for x in candles if x.get("stck_hgpr")]
            lows   = [int(x["stck_lwpr"]) for x in candles if x.get("stck_lwpr")]
            opens  = [int(x["stck_oprc"]) for x in candles if x.get("stck_oprc")]

            if len(closes) < 26: return {}

            # ── 기본 MA ─────────────────────────────────────
            def ma(n):
                return sum(closes[:n]) / n if len(closes) >= n else 0

            # ── RSI ─────────────────────────────────────────
            def rsi(period=14):
                if len(closes) < period + 1: return 50
                gains  = [closes[i]-closes[i+1] for i in range(period) if closes[i]>closes[i+1]]
                losses = [abs(closes[i]-closes[i+1]) for i in range(period) if closes[i]<=closes[i+1]]
                avg_g  = sum(gains)/period if gains else 0
                avg_l  = sum(losses)/period if losses else 1e-9
                return 100-(100/(1 + avg_g/avg_l))

            # ── MACD ─────────────────────────────────────────
            def ema(prices, period):
                k = 2 / (period + 1)
                e = prices[-1]
                for p in reversed(prices[:-1]):
                    e = p * k + e * (1 - k)
                return e

            # ★ 12-06 아라 검토(3-1): closes는 최신→과거인데 closes[::-1][:26]이 '가장 오래된 26일'을 잘라 MACD가
            #   약 100일 전 값이었고, 시그널도 9~25일 전 구간을 거꾸로 넣고 있었음 → 최근 60일로, ema()는 최신→과거 순을 받음.
            _n = min(len(closes), 60)

            def _macd_at(i):
                seg = closes[i:i + _n]
                return ema(seg, 12) - ema(seg, 26) if len(seg) >= 26 else None
            macd = _macd_at(0)
            macd_vals = [v for v in (_macd_at(i) for i in range(9)) if v is not None]   # 최근 9일 MACD(최신→과거)
            macd_signal = ema(macd_vals, 9) if macd_vals else 0
            macd_hist   = macd - macd_signal  # 양수=상승 모멘텀, 음수=하락

            # ── 볼린저밴드 (20일) ─────────────────────────────
            bb_mid = ma(20)
            if bb_mid > 0 and len(closes) >= 20:
                variance  = sum((c - bb_mid)**2 for c in closes[:20]) / 20
                bb_std    = variance ** 0.5
                bb_upper  = bb_mid + 2 * bb_std
                bb_lower  = bb_mid - 2 * bb_std
                bb_width  = (bb_upper - bb_lower) / bb_mid if bb_mid > 0 else 0
                bb_pct    = ((closes[0] - bb_lower) / (bb_upper - bb_lower)
                             if bb_upper > bb_lower else 0.5)
            else:
                bb_upper = bb_lower = bb_mid
                bb_width = bb_pct = 0

            # ── 스토캐스틱 (14,3) ────────────────────────────
            stoch_k = 50.0
            if len(highs) >= 14 and len(lows) >= 14:
                h14 = max(highs[:14])
                l14 = min(lows[:14])
                stoch_k = ((closes[0] - l14) / (h14 - l14) * 100
                           if h14 > l14 else 50)

            # ── 캔들 패턴 ────────────────────────────────────
            # 망치형: 아래꼬리 길고 몸통 작음 (반등 신호)
            candle_pattern = 0
            if opens and highs and lows and closes:
                body   = abs(closes[0] - opens[0])
                lower  = min(opens[0], closes[0]) - lows[0]
                upper  = highs[0] - max(opens[0], closes[0])
                total  = highs[0] - lows[0]
                if total > 0:
                    if lower > body * 2 and upper < body * 0.5:
                        candle_pattern = 1   # 망치형 (매수 신호)
                    elif upper > body * 2 and lower < body * 0.5:
                        candle_pattern = -1  # 역망치형 (매도 신호)

            result = {
                "ma5":           ma(5),
                "ma10":          ma(10),
                "ma20":          ma(20),
                "ma40":          ma(40),    # ★ sbo2 MA이탈 매도 기준 (백테스트 검증: MA20보다 우수)
                "ma60":          ma(60),
                "ma120":         ma(120),   # ★ 추가
                "ma200":         ma(200),   # ★ sbot2 추세추종 핵심
                "rsi":           round(rsi(), 1),
                # ★ 신규
                "macd":          round(macd, 2),
                "macd_signal":   round(macd_signal, 2),
                "macd_hist":     round(macd_hist, 2),
                "bb_upper":      round(bb_upper, 2),
                "bb_lower":      round(bb_lower, 2),
                "bb_pct":        round(bb_pct, 3),   # 0=하단, 1=상단
                "bb_width":      round(bb_width, 4),  # 좁을수록 폭발 임박
                "stoch_k":       round(stoch_k, 1),
                "candle_pattern": candle_pattern,
            }
            cache[code] = (result, time.time())
            return result
        except Exception as e:
            print(f"⚠️ 기술지표 오류 {code}: {e}"); return {}

    def get_investor_trend(self, code: str, cache: dict) -> dict:
        """
        ★ v2 — 당일 실시간 + 5일 누적 수급 분석
        
        [당일 실시간]
        - foreign_today:  외국인 당일 순매수금액 (백만원)
        - orgn_today:     기관 당일 순매수금액
        - prsn_today:     개인 당일 순매수금액 (역지표)
        - foreign_ratio:  외국인 매수비율 (매수/전체거래)
        - orgn_ratio:     기관 매수비율

        [5일 누적]
        - foreign_5d:     외국인 5일 누적 순매수
        - institution_5d: 기관 5일 누적 순매수

        [강도 지수]
        - buy_pressure:   매수 압력 (외국인+기관 순매수 / 전체거래대금)
        """
        if code in cache:
            cached_data, cached_time = cache[code]
            if time.time() - cached_time < 300:  # ★ 5분 캐시 (당일 실시간)
                return cached_data

        def safe_int(v):
            try: return int(str(v).replace(",",""))
            except: return 0

        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-investor"
        headers = {"Content-Type": "application/json",
                   "authorization": f"Bearer {self.token}",
                   "appKey": self.appkey, "appSecret": self.secret,
                   "tr_id": "FHKST01010900"}
        params  = {"fid_cond_mrkt_div_code": "J", "fid_input_iscd": code}
        try:
            # ★ 2026-06-30: timeout 추가 — 누락되어 있어 응답 지연 시
            #   무한 대기하다 연결이 강제로 끊기는(RemoteDisconnected)
            #   사고로 이어질 수 있었음. 다른 API 호출들과 동일하게 10초로 통일.
            res   = _get(url, headers=headers, params=params, timeout=10).json()
            items = res.get("output", [])
            if not items: return {}

            # ── 당일 (items[0]) ──────────────────────────────
            # ★ KIS API 한계: 장중 당일 수급 미제공 → 전일 마감 기준 사용
            # 전일 마감 데이터가 오늘 매수 판단에 참고 지표로 활용됨
            d_today = items[0]  # 당일 (비어있음)
            d_prev  = items[1] if len(items) > 1 else {}  # 전일 (실제 데이터)

            # 전일 마감 기준 수급 (수량 우선, 없으면 금액)
            # ★ 12-06 아라 검토(3-2): 수량이 빈칸이면 금액으로 대신해 단위(주·원)가 섞였음 → 수량만(없으면 0)
            foreign_today = safe_int(d_prev.get("frgn_ntby_qty") or 0)
            orgn_today    = safe_int(d_prev.get("orgn_ntby_qty") or 0)
            prsn_today    = safe_int(d_prev.get("prsn_ntby_qty") or 0)

            # 외국인 매수비율 (매수량 / (매수+매도))
            frgn_buy  = safe_int(d_prev.get("frgn_shnu_vol", 0))
            frgn_sell = safe_int(d_prev.get("frgn_seln_vol", 0))
            frgn_total = frgn_buy + frgn_sell
            foreign_ratio = round(frgn_buy / frgn_total * 100, 1) if frgn_total > 0 else 50.0

            # 기관 매수비율
            orgn_buy  = safe_int(d_prev.get("orgn_shnu_vol", 0))
            orgn_sell = safe_int(d_prev.get("orgn_seln_vol", 0))
            orgn_total = orgn_buy + orgn_sell
            orgn_ratio = round(orgn_buy / orgn_total * 100, 1) if orgn_total > 0 else 50.0

            # 매수 압력 지수 (외국인+기관 순매수 합 / 전체 거래대금)
            frgn_pbmn = safe_int(d_prev.get("frgn_shnu_tr_pbmn", 0)) + safe_int(d_prev.get("frgn_seln_tr_pbmn", 0))
            orgn_pbmn = safe_int(d_prev.get("orgn_shnu_tr_pbmn", 0)) + safe_int(d_prev.get("orgn_seln_tr_pbmn", 0))
            total_pbmn = frgn_pbmn + orgn_pbmn
            # ★ 12-06 아라 검토(3-2): 순매수 '수량(주)'을 거래 '금액(원)'으로 나눠 거의 0이었음 → 순매수 금액 ÷ 거래 금액
            net_buy_amt = (safe_int(d_prev.get("frgn_ntby_tr_pbmn", 0)) + safe_int(d_prev.get("orgn_ntby_tr_pbmn", 0)))
            buy_pressure = round(net_buy_amt / total_pbmn * 100, 1) if total_pbmn > 0 else 0.0

            # ── 5일 누적 ─────────────────────────────────────
            # ★ 12-06 아라 검토(3-2): 장중엔 items[0](오늘)이 비어 items[:5]가 실제 4일이었음 → 값 있는 날만 5일, 수량만
            _days = [x for x in items if str(x.get("frgn_ntby_qty") or "").strip() not in ("",)][:5]
            frgn_5d = sum(safe_int(x.get("frgn_ntby_qty") or 0) for x in _days)
            orgn_5d = sum(safe_int(x.get("orgn_ntby_qty") or 0) for x in _days)

            result = {
                # 당일 실시간
                "foreign_today":  foreign_today,
                "orgn_today":     orgn_today,
                "prsn_today":     prsn_today,
                "foreign_ratio":  foreign_ratio,   # 외국인 매수비율 %
                "orgn_ratio":     orgn_ratio,       # 기관 매수비율 %
                "buy_pressure":   buy_pressure,     # 매수압력 지수

                # 5일 누적 (기존 호환)
                "foreign_5d":     frgn_5d,
                "institution_5d": orgn_5d,
            }
            cache[code] = (result, time.time())
            return result
        except Exception as e:
            import traceback; traceback.print_exc()
            print(f"⚠️ 수급 조회 오류 {code}: {e}"); return {}

    # ============================================================
    # 주문
    # ============================================================
    # ★ 2026-10-03 대장 지정 — 애프터마켓(15:30~20:00) 주문코드.
    #   01(시장가)/03(최유리지정가) 전부 "애프터 지정가/최유리/최우선
    #   주문만 가능합니다"로 거부됨(2026-10-01 daybot EOD청산 실거래
    #   2회 확인). 기존엔 06(장후시간외, 구 배치방식 코드)으로 우회
    #   했는데, NXT 주문코드표엔 05/06/41~47이 아예 없음(NXT는 00/03/
    #   04만 사용) — 06이 KRX 전용일 가능성이 있어 통합계좌 라우팅
    #   호환을 위해 00(지정가)을 먼저 쓰고 화요일 애프터장 실거래로
    #   검증한다. 00이 거부되면 이 상수만 "41"(KRX애프터마켓지정가)로
    #   바꿔서 재시도.
    AFTERHOURS_ORD_DVSN = "00"

    @staticmethod
    def _hoga_tick(price: float) -> int:
        """가격대별 호가단위 — ★ 12-06 아라 검토(1-6): 2023년 개정 전 표(1천·1만·10만 경계)를 쓰고 있었음
        → 현행 KRX 표(2천·2만·20만 경계, common_utils.get_hoga_unit)로 통일."""
        from common_utils import get_hoga_unit
        return get_hoga_unit(price)

    @staticmethod
    def shift_ticks(price: float, n: int) -> int:
        """호가 칸 단위로 n칸 올리거나(+) 내림(-) — 경계(2천·5천·2만·5만·20만·50만)를 넘을 때마다 그 구간 단위로.
        먼저 아래 칸에 맞춘 뒤 이동(예: 19,990 +2칸 = 20,050 / 20,000 -1칸 = 19,990)."""
        from common_utils import get_hoga_unit
        p = int(price)
        u = get_hoga_unit(p)
        p = (p // u) * u
        for _ in range(abs(int(n))):
            p = p + get_hoga_unit(p) if n > 0 else p - get_hoga_unit(max(1, p - 1))
        return max(get_hoga_unit(max(p, 1)), p)

    def _fake_market_price(self, code: str, side: str, extra_ticks: int = 3) -> int:
        """
        ★ 2026-10-03 대장 지정 — 애프터마켓은 00/41 같은 지정가 코드만
        허용되고 01(시장가)은 거부되는데, 지정가는 반드시 가격이 있어야
        한다. 호출부가 가격 없이("시장가처럼") 사고/팔고 싶을 때 현재가를
        조회해 반대편 호가를 확실히 먹도록 매도는 -extra_ticks호가,
        매수는 +extra_ticks호가를 얹은 "가짜 시장가"를 합성한다.
        시세조회 실패시 0 반환(호출부가 주문 보류 처리).
        """
        try:
            mdata = self.get_market_data(code) or {}
            cur = float(mdata.get("stck_prpr", 0) or 0)
        except Exception:
            cur = 0
        if cur <= 0:
            return 0
        return self.shift_ticks(cur, -extra_ticks if side == "sell" else extra_ticks)   # ★ 12-06 경계 넘어도 맞는 호가

    # ★ 2026-11-04 대장 — 프리장·애프터장 매매. 한투 주문 신TR(매수 TTTC0012U·매도 TTTC0011U·정정취소 TTTC0013U)
    #   + 거래소 칸(EXCG_ID_DVSN_CD). 구TR(0802U/0801U/0803U)은 이 칸을 무시해 프리장 NXT 주문이 안 됐고
    #   (11-04 08:00 HMM 보유기한청산 '주문구분코드 오류' 20회+), 한투 공지상 사전고지 없이 막힐 수 있음.
    #   실주문 검증(11-04 08:25): HMM 1주 TTTC0011U·NXT·00 지정가 23,250원 체결, TTTC0013U·NXT 취소 OK.
    #   프리장 08:00~08:50 = NXT 지정가만(시장가 없음, NXT 종목만) · 08:50~09:00 주문 안 받음
    #   애프터장 15:30~20:00 = 프리장과 같이 NXT 지정가(대장 11-04) · 정규장 = KRX(신TR 거부 시 구TR로 한 번 더).
    PRE_START, PRE_END = "0800", "0850"
    AFTER_START, AFTER_END = "1530", "2000"
    KRX_AFTER_ORD_DVSN = "41"  # KRX 애프터마켓 지정가(11-27 실거래 체결 확인, 00은 거부)
    KRX_AFTER_START = "1600"   # ★ 11-27 NXT 없는 종목 매도만 KRX 애프터장(16~20시)으로 — 15:40~16:00 장후 종가매매는 안 씀
    NEW_TR = {"buy": "TTTC0012U", "sell": "TTTC0011U", "cancel": "TTTC0013U"}
    OLD_TR = {"buy": "TTTC0802U", "sell": "TTTC0801U", "cancel": "TTTC0803U"}

    @staticmethod
    def _now_hhmm() -> str:
        return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%H%M")

    @classmethod
    def order_exchange(cls, now_t: str = None) -> str:
        """지금 주문 낼 거래소: 'NXT'(프리장·애프터장) · 'KRX'(정규장) · ''(08:50~09:00·장 밖 — 주문 불가).
        ★ 11-04 대장 "애프터장도 동일 적용" — 15:30~20:00도 NXT 지정가(-2호가)로. KRX 애프터 코드(06/00)는
          10월에 거부·불안정했음."""
        now_t = now_t or cls._now_hhmm()
        if cls.PRE_START <= now_t < cls.PRE_END or cls.AFTER_START <= now_t < cls.AFTER_END:
            return "NXT"
        if "0900" <= now_t < cls.AFTER_START:
            return "KRX"
        return ""

    def _nxt_price(self, code: str) -> float:
        """NXT 현재가(NXT 미상장·거래 없으면 0)."""
        try:
            return float((self.get_multi_price([code], pause=0, market="NX").get(code) or {}).get("price") or 0)
        except Exception:
            return 0.0

    def _order_post(self, kind: str, path: str, data: dict, excg: str) -> dict:
        """신TR(거래소 칸 포함)로 보내고, KRX 주문이 거부되면 구TR(거래소 칸 없이)로 한 번 더."""
        url = f"{self.base_url}{path}"

        def _send(tr, body):
            headers = {"authorization": f"Bearer {self.token}", "appkey": self.appkey, "appsecret": self.secret,
                       "tr_id": tr, "custtype": "P", "hashkey": self.get_hashkey(body)}
            return _post(url, headers=headers, data=json.dumps(body), timeout=10).json()

        res = _send(self.NEW_TR[kind], dict(data, EXCG_ID_DVSN_CD=excg))
        if res.get("rt_cd") != "0" and excg == "KRX":
            print(f"⚠️ 신TR {kind} 거부({res.get('msg1', '')}) — 구TR로 재시도")
            res = _send(self.OLD_TR[kind], {k: v for k, v in data.items() if k not in ("SLL_TYPE", "CNDT_PRIC")})
        return res

    def buy(self, code: str, price: float, amount: int,
            code_name_map: dict = None, psbl_cash: int = None,
            extra_ticks: int = 0, min_cash: int = 0, round_over: float = 0.0) -> bool:
        # extra_ticks: 기본 +1호가에 추가로 더 얹을 호가 수 (기본 0 =
        #   기존과 동일한 +1호가). ★ 2026-08-10: sbo2에서 지정가가 너무
        #   타이트해 일부만 체결되고 나머지가 취소되는 사고가 있어(사용자
        #   지적 — 1주만 매수되고 끝나는 경우), sbo2 호출부에서만
        #   extra_ticks=1(총 +2호가)로 넘겨 체결 확률을 높인다. sbot은
        #   기존 그대로(+1호가) 유지 — 정상 동작 중이라 안 건드림.
        # ★ 반환값은 항상 (성공여부, orgno, odno, qty) 4-튜플로 통일.
        #   (2026-06-29 추가: qty) — 기존엔 실제 주문에 사용한 수량을
        #   호출부에 알려주지 않아서, sbot.py의 _do_buy()가 amount/price로
        #   따로 "추정"한 qty를 self.positions에 기록했음. 이 함수 내부의
        #   실제 계산(limit_price 호가단위 보정 + 수수료 0.00015 반영)과
        #   추정치가 약 2% 확률로 어긋나, 실제 보유수량보다 많은 qty가
        #   기록되어 매도 시 "주문가능수량 초과" 에러가 날 수 있었음.
        #   이제 실제 주문 qty를 그대로 반환해 호출부가 정확한 값을 쓰게 함.
        #   (과거: 실패 시 2-튜플만 반환 → ValueError로 그 회차 매수 루프
        #    전체가 죽는 버그가 있었음 → 전부 통일된 튜플로 수정, 2026-06-28)
        psbl = psbl_cash if psbl_cash is not None else self.get_psbl_order_cash(code)
        if psbl <= 0:
            print(f"⚠️ 주문가능금액 없음: {code}"); return False, "", "", 0
        # ★ 11-17 — 루프 시작 때 본 현금(대장 수동매수 전)을 믿고 82만 원 계획이 실제 잔액 1.8만 원으로 몇 주만 사져
        #   하락장 1슬롯을 차지했음(DB 012030). 호출부가 최소 금액을 주면 실제 주문가능이 그보다 적을 땐 안 삼.
        if min_cash and psbl < min_cash:
            print(f"⚠️ 주문가능 {psbl:,}원 < 최소 {min_cash:,}원 — 안 삼: {code}"); return False, "", "", 0

        order_cash = min(psbl, amount)

        if price <= 0:
            # ★ 2026-10-03 — 가격 없이 "시장가 매수"를 요청한 경우(현재
            #   호출부는 전부 현재가를 넘겨주지만, 애프터장 자동매매 등
            #   향후 호출 패턴에 대비) 현재가 조회로 체결 보장 가격을 합성.
            price = self._fake_market_price(code, "buy")
            if price <= 0:
                print(f"⚠️ 매수가 산정 실패(시세조회 불가): {code}"); return False, "", "", 0

        limit_price = self.shift_ticks(price, 1 + extra_ticks)        # ★ 12-06 현행 호가표·경계 처리

        qty = int(order_cash / (limit_price * 1.00015))
        # ★ 12-08 대장 "SK스퀘어는 2주를 샀어야" — 고가주는 내림이면 목표 금액보다 한참 적게 사짐(120만 ÷ 75.6만 = 1.59 → 1주).
        #   round_over>0이면 목표 금액에 가장 가까운 주 수(반올림)로, 단 목표보다 round_over(30%)까지만 넘고 주문가능 현금 안에서
        if round_over > 0:
            near = round_qty(amount, limit_price * 1.00015, qty, psbl, round_over)
            if near > qty:
                print(f"🔼 반올림 매수 {code}: {qty}→{near}주 (목표 {amount:,}원 ≈ {amount / (limit_price * 1.00015):.2f}주)")
                qty = near
                order_cash = int(near * limit_price * 1.00015)
        if qty <= 0:
            # ★ 1주라도 살 수 있는지 확인 (지정가로 최소 1주 시도)
            if order_cash >= limit_price * 1.00015:   # ★ 11-13 (제미나이 키키 리뷰 1번) 수수료까지 되어야 1주
                qty = 1
                print(f"⚠️ 예산 부족 → 최소 1주 매수 시도: {code} ({limit_price:,}원)")
            else:
                print(f"⚠️ 수량 부족: {code} | 주문가능:{order_cash:,} < 주가:{limit_price:,}")
                return False, "", "", 0

        name = (code_name_map or {}).get(code, code)
        print(f"💡 매수계산 {code}({name}) | {order_cash:,}원 | {qty}주 | 지정가:{limit_price:,}")

        # ★ 2026-09-19: KRX가 09-14부터 애프터마켓(16~20시) 제도를 개편 —
        #   기존 "시간외단일가"(10분 단위 일괄체결)가 폐지되고 정규장과
        #   동일한 실시간 매칭으로 바뀜(대장 확인+뉴스 검증). 프리장
        #   (08:00~09:00)은 이번 개편 대상이 아닌 것으로 보여 기존
        #   "62"(시간외단일가) 유지.
        # ★ 2026-10-03: 09:00~15:30 정규장과 15:30~20:00 애프터마켓을
        #   명시적으로 분리 — buy()는 원래도 "01"(시장가)을 쓴 적이
        #   없어(항상 지정가+가격) 이 부분 자체는 동작엔 영향 없지만,
        #   AFTERHOURS_ORD_DVSN(00→필요시 41)을 sell()과 동일하게 적용해
        #   두 함수가 같은 상수로 같이 움직이게 통일.
        now_t = self._now_hhmm()
        excg = self.order_exchange(now_t)
        if not excg:
            print(f"⏸️ 매수 보류 {code}: 주문 받는 시간 아님({now_t})"); return False, "", "", 0
        if excg == "NXT":
            if self._nxt_price(code) <= 0:
                print(f"⏸️ 매수 보류 {code}: NXT 거래 안 되는 종목 — 정규장에서"); return False, "", "", 0
            ord_dvsn = "00"      # NXT(프리장·애프터장)는 지정가만
        elif now_t < "1530":
            ord_dvsn = "00"
        else:
            ord_dvsn = self.AFTERHOURS_ORD_DVSN

        data = {"CANO": self.cano, "ACNT_PRDT_CD": self.acnt,
                "PDNO": code, "ORD_QTY": str(qty),
                "ORD_UNPR": str(limit_price), "ORD_DVSN": ord_dvsn}
        try:
            res = self._order_post("buy", "/uapi/domestic-stock/v1/trading/order-cash", data, excg)
            if res.get("rt_cd") == "0":
                out = res.get("output", {})
                orgno = out.get("KRX_FWDG_ORD_ORGNO", "")
                odno  = out.get("ODNO", "")
                return True, orgno, odno, qty
            else:
                print(f"❌ 매수 실패 {code}: {res.get('msg1', '알 수 없는 오류')}"); return False, "", "", 0
        except Exception as e:
            print(f"❌ 매수 요청 예외 {code}: {e}"); return False, "", "", 0


    def cancel_order(self, orgno: str, odno: str, code: str, qty: int, excg: str = None) -> bool:
        """
        미체결 주문 취소 (신TR TTTC0013U, 거부 시 구TR TTTC0803U)
        ★ 반환값은 항상 bool 단일값으로 통일 (호출부가
          `ok = api.cancel_order(...)`로 단일 변수에 받음).
          과거 (False, "")/(True, "") 튜플을 반환하던 버그가 있었는데,
          빈 문자열이 있어도 튜플 자체는 항상 truthy라서 취소가 실제로
          실패해도 "취소 성공" 알림이 나가는 문제가 있었음 (2026-06-28 수정)
        """
        if not odno:
            return False
        data = {
            "CANO": self.cano, "ACNT_PRDT_CD": self.acnt,
            "KRX_FWDG_ORD_ORGNO": orgno,
            "ORGN_ODNO": odno,
            "ORD_DVSN": "00", "RVSE_CNCL_DVSN_CD": "02",
            "ORD_QTY": str(qty), "ORD_UNPR": "0",
            "QTY_ALL_ORD_YN": "Y", "PDNO": code,
        }
        # 거래소는 원주문 거래소 — 호출부가 모르면 지금 시간대 기준(프리장 주문은 프리장 안에 취소된다는 가정)
        # ★ 11-13 (제미나이 유튜브 리뷰 2번) 15:2x 정규장 주문을 15:30 넘어 취소하면 NXT로 잘못 보낼 수 있어,
        #   추정한 거래소가 거부하면 다른 거래소로 한 번 더(이미 체결된 주문이면 둘 다 거부 → False 그대로)
        guessed = not excg
        excg = excg or self.order_exchange() or "KRX"
        try:
            res = self._order_post("cancel", "/uapi/domestic-stock/v1/trading/order-rvsecncl", data, excg)
            if res.get("rt_cd") != "0" and guessed:
                other = "KRX" if excg == "NXT" else "NXT"
                print(f"↪️ 취소 거부({excg}: {res.get('msg1', '')}) — {other}로 재시도 {code}")
                res = self._order_post("cancel", "/uapi/domestic-stock/v1/trading/order-rvsecncl", data, other)
            if res.get("rt_cd") == "0":
                print(f"✅ 주문취소: {code} (odno:{odno})")
                return True
            else:
                print(f"❌ 취소실패 {code}: {res.get('msg1', '')}")
                return False
        except Exception as e:
            print(f"❌ 취소예외 {code}: {e}")
            return False

    def sell(self, code: str, qty: int, price: int = 0) -> bool:
        """
        시간대별 매도 (실제 장 시간 기준):
        - 08:00~08:50 프리장    : NXT 지정가(00, NXT 현재가 -2호가) — ★ 11-04, 62는 폐지 코드였음
        - 09:00~15:30 정규장    : ORD_DVSN=01 (시장가)
        - 15:30~20:00 애프터마켓: ORD_DVSN=AFTERHOURS_ORD_DVSN(기본 00)
          ★ 2026-10-01: 01(시장가)/03(최유리지정가) 전부 "애프터 지정가/
            최유리/최우선 주문만 가능합니다"로 거부됨(daybot EOD강제청산
            19:50 실거래 2회 확인). 당시엔 06(장후시간외, 구 배치방식
            코드)으로 우회해 성공시켰었음.
          ★ 2026-10-03 대장 지정 — 대장이 받아온 KRX/NXT 주문종류
            코드표를 보니 NXT 쪽엔 05/06/41~47이 아예 없음(NXT는 00/03/
            04만 사용) — 06이 KRX 전용 코드일 가능성이 있어, 통합계좌
            라우팅 호환을 위해 00(지정가)을 먼저 시도하고 화요일
            (2026-10-06) 애프터장 실거래로 검증한다. 00도 거부되면
            AFTERHOURS_ORD_DVSN만 "41"(KRX애프터마켓지정가)로 바꿔서
            재시도. 00/41은 반드시 가격이 있어야 하므로, 호출부가
            price=0(시장가 요청)이면 _fake_market_price()로 현재가
            기준 체결 보장 가격(-extra_ticks호가)을 합성해서 쓴다.
            정규장(09:00~15:30)은 기존 시장가 그대로 유지(안 건드림).
        """
        now_t = self._now_hhmm()
        excg = self.order_exchange(now_t)
        if not excg:
            print(f"⏸️ 매도 보류 {code}: 주문 받는 시간 아님({now_t})"); return False
        if excg == "NXT":
            # ★ 11-04 프리장·애프터장 = NXT 지정가만(시장가 없음). 호가가 얇아 현재가 지정가는 안 잡힐 수 있어(실측)
            #   NXT 현재가 -2호가로 냄. NXT에 없는 종목은 다음 정규장까지 보류.
            nx = self._nxt_price(code)
            if nx <= 0 and now_t >= self.KRX_AFTER_START:
                # ★ 11-27 대장 "지정가로 내면 돼"(케이엔제이 — NXT 없는 종목을 대장이 HTS 애프터장 지정가로 팖):
                #   16:00~20:00 KRX 애프터장(09-14 개편, 실시간 매칭)으로 지정가(현재가 -3호가).
                #   실거래 검증 11-27 18:17 케이엔제이 1주: 00은 "애프터 지정가만 가능" 거부 → 41 체결.
                excg = "KRX"
                ord_dvsn = self.KRX_AFTER_ORD_DVSN
                order_price = price if price > 0 else self._fake_market_price(code, "sell")
                if order_price <= 0:
                    print(f"⚠️ KRX 애프터장 매도가 산정 실패(시세조회 불가): {code}"); return False
                ord_unpr = str(int(order_price))
                print(f"↪️ {code} NXT 없는 종목 — KRX 애프터장 지정가 {int(order_price):,}원으로")
            elif nx <= 0:
                print(f"⏸️ 매도 보류 {code}: NXT 거래 안 되는 종목 — 정규장에서(KRX 애프터장은 16:00부터)"); return False
            else:
                ord_dvsn = "00"
                ord_unpr = str(self.shift_ticks(nx, -2))                  # ★ 12-06 현행 호가표·경계 처리
        elif now_t < "1530":
            ord_dvsn = "01"   # 정규장 시장가 (09:00~15:30)
            ord_unpr = "0"
        else:
            ord_dvsn = self.AFTERHOURS_ORD_DVSN   # 애프터마켓(15:30~20:00) — 01/03 거부됨, 반드시 가격 필요
            order_price = price if price > 0 else self._fake_market_price(code, "sell")
            if order_price <= 0:
                print(f"⚠️ 애프터마켓 매도가 산정 실패(시세조회 불가): {code}")
                return False
            ord_unpr = str(int(order_price))
        data = {"CANO": self.cano, "ACNT_PRDT_CD": self.acnt,
                "PDNO": code, "ORD_QTY": str(qty),
                "ORD_UNPR": ord_unpr, "ORD_DVSN": ord_dvsn,
                "SLL_TYPE": "01", "CNDT_PRIC": ""}
        try:
            res = self._order_post("sell", "/uapi/domestic-stock/v1/trading/order-cash", data, excg)
            if res.get("rt_cd") == "0":
                print(f"✅ 매도 성공 {code} | {excg} {ord_dvsn} | {qty}주")
                # ★ 12-06 아라 검토(1-1): 매도도 원주문번호를 남김(반환은 그대로 bool — 호출부 호환) → 미체결 매도 취소용
                _o = res.get("output") or {}
                self.last_sell_order = {"code": code, "orgno": _o.get("KRX_FWDG_ORD_ORGNO", ""), "odno": _o.get("ODNO", ""),
                                        "qty": int(qty), "excg": excg, "ord_dvsn": ord_dvsn, "price": ord_unpr}
                return True
            else:
                print(f"❌ 매도 실패 {code}: {res.get('msg1', '알 수 없는 오류')}"); return False
        except Exception as e:
            print(f"❌ 매도 요청 예외 {code}: {e}"); return False

    # ============================================================
    # 한투 관심그룹 (watchlist)
    # ============================================================
    def get_watchlist_groups(self, hts_id: str) -> dict:
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/intstock-grouplist"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "HHKCM113004C7", "custtype": "P"}
        params  = {"TYPE": "1", "FID_ETC_CLS_CODE": "00", "USER_ID": hts_id}
        try:
            res = _get(url, headers=headers, params=params, timeout=5).json()
            if res.get("rt_cd") != "0":
                print(f"  ⚠️ 한투 관심그룹 오류: {res.get('msg1')}"); return {}
            groups = {}
            for item in res.get("output2", []):
                grp_code = item.get("inter_grp_code", "").strip()
                grp_name = item.get("inter_grp_name", "").strip()
                if grp_code and grp_name:
                    groups[grp_code] = grp_name
            return groups
        except Exception as e:
            print(f"  ⚠️ 한투 관심그룹 예외: {e}"); return {}

    def get_watchlist_stocks(self, grp_code: str, hts_id: str,
                             code_name_map: dict = None) -> list:
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/intstock-stocklist-by-group"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "HHKCM113004C6", "custtype": "P"}
        params  = {"TYPE": "1", "USER_ID": hts_id, "DATA_RANK": "",
                   "INTER_GRP_CODE": grp_code, "INTER_GRP_NAME": "",
                   "HTS_KOR_ISNM": "", "CNTG_CLS_CODE": "",
                   "FID_ETC_CLS_CODE": "4"}
        try:
            res  = _get(url, headers=headers, params=params, timeout=5).json()
            if res.get("rt_cd") != "0":
                print(f"  ⚠️ [{grp_code}] 그룹종목 오류: {res.get('msg1')}"); return []
            result = []
            for item in res.get("output2", []):
                code = item.get("jong_code", "").strip()
                name = item.get("hts_kor_isnm", "").strip()
                if code and code.isdigit():
                    result.append((code, name))
                    if code_name_map is not None:
                        code_name_map[code] = name
            return result
        except Exception as e:
            print(f"  ⚠️ [{grp_code}] 그룹종목 예외: {e}"); return []

    # ============================================================
    # 일봉 OHLC (ATR 계산용)
    # ============================================================
    def get_daily_ohlc(self, code: str, days: int = 20, end_date: str = None) -> list:
        """
        일봉 OHLC 데이터 조회 (ATR 변동성 계산용).

        반환: [{"high": int, "low": int, "close": int, "open": int, "volume": int,
                "date": "YYYY-MM-DD", "trade_value": int(원)}, ...]
        - 최신 → 과거 순서 (index 0이 가장 최근 일봉)
        - ★ 2026-10-06: date(실제 거래일)/trade_value(누적 거래대금, 원) 추가 —
          기존 키는 그대로라 다른 호출부엔 영향 없음.
        - risk_manager.calc_atr_rate()에 그대로 전달 가능
        """
        url = f"{self.base_url}/uapi/domestic-stock/v1/quotations/inquire-daily-itemchartprice"
        headers = {"Content-Type": "application/json",
                   "authorization": f"Bearer {self.token}",
                   "appKey": self.appkey, "appSecret": self.secret,
                   "tr_id": "FHKST03010100"}
        # ★ 2026-10-06: end_date("YYYYMMDD")를 주면 그 날짜까지의 과거 구간 조회
        #   (API가 한 번에 최대 100봉이라 그 이전 구간 추가수집용). 기본은 오늘.
        _end_dt    = (datetime.datetime.strptime(end_date, "%Y%m%d") if end_date
                      else datetime.datetime.now())
        end_date   = _end_dt.strftime("%Y%m%d")
        # ATR period=14 + 여유분 → 30일 정도 가져옴
        fetch_days = max(days + 15, 30)
        start_date = (_end_dt
                      - datetime.timedelta(days=fetch_days * 2)).strftime("%Y%m%d")
        params = {"fid_cond_mrkt_div_code": "J", "fid_input_iscd": code,
                  "fid_input_date_1": start_date, "fid_input_date_2": end_date,
                  "fid_period_div_code": "D", "fid_org_adj_prc": "0"}
        try:
            res     = _get(url, headers=headers, params=params, timeout=5).json()
            candles = res.get("output2", [])
            ohlc    = []
            for c in candles[:days]:
                try:
                    ohlc.append({
                        "high":   int(c.get("stck_hgpr",  0) or 0),
                        "low":    int(c.get("stck_lwpr",  0) or 0),
                        "close":  int(c.get("stck_clpr",  0) or 0),
                        "open":   int(c.get("stck_oprc",  0) or 0),
                        "volume": int(c.get("acml_vol",   0) or 0),
                        "date":   (lambda d: f"{d[:4]}-{d[4:6]}-{d[6:]}" if len(d) == 8 else "")(
                                      str(c.get("stck_bsop_date", "") or "")),
                        "trade_value": int(c.get("acml_tr_pbmn", 0) or 0),
                    })
                except Exception:
                    continue
            return ohlc
        except Exception as e:
            print(f"⚠️ 일봉 조회 오류 {code}: {e}"); return []

    # ============================================================
    # 기간별 실현손익 (수동매매 포함 실계좌 기준 조회)
    # ============================================================
    def get_period_trade_profit(self, start_date: str, end_date: str) -> dict:
        """
        기간별매매손익현황조회 (TTTC8715R). 봇 자체 거래기록 DB가 아니라
        실계좌 자체를 조회하므로 수동매매(HTS/MTS)까지 전부 포함된
        진짜 실현손익을 얻을 수 있다. start_date/end_date는 "YYYYMMDD".
        반환: {"total_profit": int, "trades": [{"code","name","profit","date"}...]}
        """
        url = f"{self.base_url}/uapi/domestic-stock/v1/trading/inquire-period-trade-profit"
        headers = {"authorization": f"Bearer {self.token}",
                   "appkey": self.appkey, "appsecret": self.secret,
                   "tr_id": "TTTC8715R"}
        params = {
            "CANO": self.cano, "ACNT_PRDT_CD": self.acnt,
            "SORT_DVSN": "00", "PDNO": "",
            "INQR_STRT_DT": start_date, "INQR_END_DT": end_date,
            "CBLC_DVSN": "00",
            "CTX_AREA_FK100": "", "CTX_AREA_NK100": "",
        }
        try:
            res = _get(url, headers=headers, params=params, timeout=10).json()
            if res.get("rt_cd") != "0":
                print(f"⚠️ 기간별손익 조회 실패: {res.get('msg1', '')}")
                return {"total_profit": 0, "trades": [], "raw": res}
            trades = res.get("output1", [])
            summary = res.get("output2", [{}])
            if isinstance(summary, list):
                summary = summary[0] if summary else {}
            return {"total_profit": int(float(summary.get("tot_rlzt_pfls", 0) or 0)),
                    "trades": trades, "summary": summary}
        except Exception as e:
            print(f"⚠️ 기간별손익 조회 예외: {e}")
            return {"total_profit": 0, "trades": []}

    # ============================================================
    # 거래량 순위 (폴백)
    # ============================================================
    def get_volume_rank_codes(self, seen: set, code_name_map: dict = None) -> list:
        url  = f"{self.base_url}/uapi/domestic-stock/v1/quotations/volume-rank"
        skip = ["KODEX","TIGER","KBSTAR","ARIRANG","HANARO",
                "KOSEF","TREX","SOL","ACE","PLUS","인버스","레버리지","ETN","선물"]
        headers = {"Content-Type": "application/json",
                   "authorization": f"Bearer {self.token}",
                   "appKey": self.appkey, "appSecret": self.secret,
                   "tr_id": "FHPST01710000"}
        params  = {"FID_COND_MRKT_DIV_CODE": "J", "FID_COND_SCR_DIV_CODE": "20171",
                   "FID_INPUT_ISCD": "0000", "FID_DIV_CLS_CODE": "0",
                   "FID_BLNG_CLS_CODE": "0", "FID_TRGT_CLS_CODE": "111111111",
                   "FID_TRGT_EXLS_CLS_CODE": "000000",
                   "FID_INPUT_PRICE_1": "0", "FID_INPUT_PRICE_2": "0",
                   "FID_VOL_CNT": "0", "FID_INPUT_DATE_1": "0"}
        codes = []
        try:
            res = _get(url, headers=headers, params=params, timeout=10).json()
            if res.get("rt_cd") == "0":
                for item in res.get("output", []):
                    code = item.get("mksc_shrn_iscd", "").strip()
                    name = item.get("hts_kor_isnm",   "").strip()
                    if not code or code in seen or not code.isdigit(): continue
                    if any(kw in name for kw in skip): continue
                    seen.add(code); codes.append(code)
                    if code_name_map is not None:
                        code_name_map[code] = name
            print(f"  📊 거래량 순위 보완: +{len(codes)}개")
        except Exception as e:
            print(f"❌ 거래량 순위 API 예외: {e}")
        return codes
