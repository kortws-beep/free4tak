"""
kis_websocket.py — 한국투자증권 웹소켓 실시간 잔고/체결 수신
================================================================
[하는 일]
- 웹소켓 접속키 발급 (24시간 유효, 세션 유지 시 재발급 불필요)
- 실시간 체결 통보 (H0STCNI0) → 포지션 자동 업데이트
- 실시간 잔고 조회로 REST API 호출 횟수 제한 문제 해결

[사용법]
    from kis_websocket import KisWebSocket

    ws = KisWebSocket(appkey=..., secret=..., cano=..., acnt=...)
    ws.start()  # 백그라운드 스레드로 실행

    # 실시간 포지션 참조
    positions = ws.positions  # {"종목코드": {"entry_price": ..., "qty": ...}}
    cash      = ws.cash       # 예수금

[한투 웹소켓 API]
- 접속키 발급: POST /oauth2/Approval
- 웹소켓 URL:  ws://ops.koreainvestment.com:21000 (★ 12-10 정정: 실제 코드는 암호화 없는 ws://, 모의 :31000)
- 체결 통보:   H0STCNI0 (실전) / H0STCNI9 (모의)
================================================================
"""
import os
import json
import time
import threading
import datetime
import requests

# ★ 2026-07-06: 접속키 발급 호출이 core/kis_api.py의 전역 스로틀을 안 거치고
#   있었음 — 같은 계좌(appkey/cano)에 대한 REST 호출인데 이것만 무제한으로
#   나가면 KIS "초당 거래건수 초과"에 기여할 수 있어 동일 스로틀 재사용.
try:
    from kis_api import _post as _throttled_post
except Exception:
    _throttled_post = requests.post

try:
    import websocket
    WS_AVAILABLE = True
except ImportError:
    WS_AVAILABLE = False
    print("⚠️ websocket-client 미설치 → pip install websocket-client")


# ── 상수 ───────────────────────────────────────────────────
WS_URL      = "ws://ops.koreainvestment.com:21000"
WS_URL_VTS  = "ws://ops.koreainvestment.com:31000"   # 모의
REST_URL    = "https://openapi.koreainvestment.com:9443"

# 체결 통보 TR ID
TR_체결통보  = "H0STCNI0"   # 실전
TR_체결통보모의 = "H0STCNI9"  # 모의

# ★ 2026-09-29: 단타봇용 실시간 체결가(시세) TR — 체결통보(H0STCNI0)와는
#   별개로, 보유종목의 실시간 가격 틱을 받기 위한 구독. 이 코드베이스에
#   기존 사용 선례가 없어 필드 레이아웃(STCK_PRPR=index 2 가정)은 미검증 —
#   실사용 전 실제 구독 테스트로 반드시 확인할 것(잘못되면 손절/익절
#   판단에 실계좌 손실 직결).
TR_체결가 = "H0STCNT0"


class KisWebSocket:
    """
    한투 웹소켓 실시간 잔고/체결 수신.

    nbot/sbot에서:
        self.ws = KisWebSocket(appkey=..., secret=..., cano=..., acnt=...)
        self.ws.start()
        # 이후 self.ws.positions, self.ws.cash 참조
    """

    def __init__(self,
                 appkey: str = None,
                 secret: str  = None,
                 cano: str    = None,
                 acnt: str    = None,
                 mock: bool   = False):

        self.appkey  = appkey or os.getenv("KIS_APPKEY")
        self.secret  = secret or os.getenv("KIS_SECRET")
        self.cano    = cano   or os.getenv("KIS_CANO")
        self.acnt    = acnt   or os.getenv("KIS_ACNT_PRDT_CD")
        self.hts_id  = os.getenv("KIS_HTS_ID") or os.getenv("KIS_USER_ID", "")
        self.mock    = mock

        self.ws_url  = WS_URL_VTS if mock else WS_URL
        self.tr_체결  = TR_체결통보모의 if mock else TR_체결통보

        # ── 실시간 데이터 ──────────────────────────────────
        self.positions: dict = {}   # {"코드": {"entry_price": ..., "qty": ...}}
        self.cash: int       = 0
        self.connected: bool = False
        self.last_update: float = 0.0

        # ★ 2026-09-29: 단타봇용 실시간 체결가(H0STCNT0) — 기존 체결통보
        #   (H0STCNI0) 경로와 완전히 분리된 opt-in 기능. 아무도 subscribe_
        #   price()를 안 부르면 기존 sbot/sbo2 동작에 전혀 영향 없음.
        self.live_prices: dict = {}   # {"코드": {"price": float, "ts": float}}
        self._price_sub_codes: set = set()

        # ── 내부 ──────────────────────────────────────────
        self._approval_key: str = ""
        self._ws = None
        self._thread: threading.Thread = None
        self._stop_event = threading.Event()
        self._reconnect_delay = 5   # 재연결 대기 (초)

    # ============================================================
    # 웹소켓 접속키 발급
    # ============================================================
    def _get_approval_key(self) -> str:
        """웹소켓 접속키 발급 (24시간 유효)"""
        url  = f"{REST_URL}/oauth2/Approval"
        body = {
            "grant_type": "client_credentials",
            "appkey":     self.appkey,
            "secretkey":  self.secret,
        }
        try:
            res = _throttled_post(url, json=body, timeout=10).json()
            key = res.get("approval_key", "")
            if key:
                print(f"✅ [WS] 웹소켓 접속키 발급 완료 [{self.cano}]")
                return key
            else:
                print(f"❌ [WS] 접속키 발급 실패: {res}")
                return ""
        except Exception as e:
            print(f"❌ [WS] 접속키 발급 오류: {e}")
            return ""

    # ============================================================
    # 구독 메시지 생성
    # ============================================================
    def _build_subscribe(self, tr_id: str, tr_key: str) -> str:
        """웹소켓 구독 요청 메시지"""
        return json.dumps({
            "header": {
                "approval_key": self._approval_key,
                "custtype":     "P",
                "tr_type":      "1",   # 1=등록, 2=해제
                "content-type": "utf-8",
            },
            "body": {
                "input": {
                    "tr_id":  tr_id,
                    "tr_key": tr_key,
                }
            }
        })

    # ============================================================
    # 메시지 파싱
    # ============================================================
    def _parse_message(self, msg: str):
        """수신 메시지 파싱 → positions/cash 업데이트"""
        try:
            # PINGPONG 처리
            if msg == "PINGPONG":
                if self._ws:
                    self._ws.send("PINGPONG")
                return

            # JSON 형태 (구독 응답 등)
            if msg.startswith("{"):
                data = json.loads(msg)
                rt_cd = data.get("header", {}).get("tr_id", "")
                body  = data.get("body", {})
                if body.get("rt_cd") == "0":
                    print(f"✅ [WS] 구독 완료: {rt_cd}")
                elif body.get("rt_cd"):
                    print(f"⚠️ [WS] 구독 응답: {body.get('msg1', '')}")
                return

            # 실시간 데이터 (|로 구분)
            # ★ 2026-09-30: 실제 수신 포맷 실측(daybot H0STCNT0 검증 중 발견) —
            #   "0|H0STCNT0|010|005930^..." 형태로, 기존 주석/코드가 가정한
            #   "TR_ID|암호화여부|..." 순서가 거꾸로였음. 실제는
            #   "암호화여부|TR_ID|데이터수|필드1^필드2^..." — 이 버그 때문에
            #   tr_id가 항상 "0"/"1"(암호화여부 값)로 잘못 읽혀 아래
            #   TR_체결통보/TR_체결가 매칭이 한 번도 성립한 적이 없었음.
            #   즉 H0STCNI0(체결통보) 기반 self.positions/self.cash 실시간
            #   갱신이 sbot/sbo2 포함 지금까지 전혀 동작하지 않고 있었음
            #   (실거래 자체는 각 봇이 buy()/sell() 반환값으로 별도 추적해서
            #   영향 없었지만, WS발 cash/포지션 값은 항상 최초 REST 로드값에
            #   고정돼 있었던 것 — is_healthy()가 "체결통보 무수신=정상"으로
            #   오판하게 설계돼 있어 이 문제가 지금까지 드러나지 않았음).
            parts = msg.split("|")
            if len(parts) < 4:
                return

            enc_yn   = parts[0]
            tr_id    = parts[1]
            data_cnt = int(parts[2]) if parts[2].isdigit() else 1
            data     = parts[3]

            if tr_id in (TR_체결통보, TR_체결통보모의):
                self._parse_체결통보(data)
            elif tr_id == TR_체결가:
                self._parse_체결가(data)

        except Exception as e:
            print(f"⚠️ [WS] 메시지 파싱 오류: {e}")

    def _parse_체결통보(self, data: str):
        """
        체결 통보 파싱 → positions 업데이트
        H0STCNI0 필드 순서 (주요):
        0:  계좌번호
        1:  주문번호
        2:  원주문번호
        3:  매도매수구분 (01=매도, 02=매수)
        7:  종목코드
        8:  종목명
        9:  체결수량
        10: 체결단가
        11: 체결금액
        13: 주문수량
        14: 주문단가
        19: 체결구분 (0=정상, 1=정정, 2=취소)
        20: 매수평균가
        23: 예수금
        24: 주문가능금액
        """
        try:
            fields = data.split("^")
            if len(fields) < 25:
                return

            acct     = fields[0]
            if acct != self.cano:
                return  # 다른 계좌 무시

            side     = fields[3]   # 01=매도, 02=매수
            code     = fields[7]
            name     = fields[8]
            qty      = int(fields[9])   if fields[9].isdigit()  else 0
            price    = float(fields[10]) if fields[10] else 0
            avg_price = float(fields[20]) if fields[20] else 0
            cash_str = fields[23] if len(fields) > 23 else "0"
            cash_val = int(cash_str.replace(",", "")) if cash_str.replace(",","").isdigit() else 0

            if cash_val > 0:
                self.cash = cash_val

            if qty <= 0:
                return

            if side == "02":  # 매수 체결
                if code in self.positions:
                    # 추가 매수 → 평단 재계산
                    old = self.positions[code]
                    total_qty  = old["qty"] + qty
                    total_cost = old["entry_price"] * old["qty"] + price * qty
                    self.positions[code] = {
                        "entry_price": total_cost / total_qty,
                        "qty":         total_qty,
                        "name":        name,
                    }
                else:
                    self.positions[code] = {
                        "entry_price": avg_price or price,
                        "qty":         qty,
                        "name":        name,
                    }
                print(f"✅ [WS] 매수 체결: {code}({name}) {qty}주 @{price:,.0f}원")

            elif side == "01":  # 매도 체결
                if code in self.positions:
                    remaining = self.positions[code]["qty"] - qty
                    if remaining <= 0:
                        del self.positions[code]
                        print(f"✅ [WS] 전량 매도: {code}({name})")
                    else:
                        self.positions[code]["qty"] = remaining
                        print(f"✅ [WS] 일부 매도: {code}({name}) 잔여 {remaining}주")

            self.last_update = time.time()

        except Exception as e:
            print(f"⚠️ [WS] 체결통보 파싱 오류: {e} | {data[:100]}")

    def _parse_체결가(self, data: str):
        """
        ★ 2026-09-29 단타봇 신규 — 실시간 체결가(H0STCNT0) 파싱.
        기존 H0STCNI0(체결통보)와 무관한 opt-in 경로.
        ⚠️ 필드 레이아웃 미검증 — KIS 공식 문서 기준 index 2가
        STCK_PRPR(현재가)로 추정되나, 이 코드베이스엔 선례가 없어
        실제 구독 테스트로 반드시 재확인할 것.
        """
        try:
            fields = data.split("^")
            if len(fields) < 3:
                return
            code  = fields[0]
            price = float(fields[2]) if fields[2] else 0
            if price <= 0:
                return
            self.live_prices[code] = {"price": price, "ts": time.time()}
        except Exception as e:
            print(f"⚠️ [WS] 체결가 파싱 오류: {e} | {data[:100]}")

    # ============================================================
    # 실시간 체결가 구독 (단타봇용, opt-in)
    # ============================================================
    def subscribe_price(self, code: str):
        """보유종목의 실시간 체결가(H0STCNT0) 구독 등록.
        재연결 시 _on_open()이 self._price_sub_codes를 보고 자동 재구독."""
        self._price_sub_codes.add(code)
        if self._ws and self.connected:
            try:
                self._ws.send(self._build_subscribe(TR_체결가, code))
            except Exception as e:
                print(f"⚠️ [WS] 체결가 구독 오류 {code}: {e}")

    def unsubscribe_price(self, code: str):
        """실시간 체결가 구독 해제."""
        self._price_sub_codes.discard(code)
        self.live_prices.pop(code, None)
        if self._ws and self.connected:
            try:
                msg = json.loads(self._build_subscribe(TR_체결가, code))
                msg["header"]["tr_type"] = "2"   # 1=등록, 2=해제
                self._ws.send(json.dumps(msg))
            except Exception as e:
                print(f"⚠️ [WS] 체결가 구독해제 오류 {code}: {e}")

    # ============================================================
    # 웹소켓 이벤트 핸들러
    # ============================================================
    def _on_open(self, ws):
        print(f"✅ [WS] 웹소켓 연결됨 [{self.cano}]")
        self.connected = True

        # 체결 통보 구독 (HTS ID로 구독)
        ws.send(self._build_subscribe(self.tr_체결, self.hts_id))

        # ★ 2026-09-29: 재연결 시 실시간 체결가 구독도 그대로 복원
        #   (단타봇이 subscribe_price()로 등록해둔 종목들)
        for code in list(self._price_sub_codes):
            try:
                ws.send(self._build_subscribe(TR_체결가, code))
            except Exception as e:
                print(f"⚠️ [WS] 체결가 재구독 오류 {code}: {e}")

    def _on_message(self, ws, message):
        self._parse_message(message)

    def _on_error(self, ws, error):
        print(f"⚠️ [WS] 오류: {error}")
        self.connected = False

    def _on_close(self, ws, close_status_code, close_msg):
        print(f"🔌 [WS] 연결 종료 [{self.cano}] code={close_status_code}")
        self.connected = False

    # ============================================================
    # 초기 잔고 로드 (REST API로 시작 시 1회)
    # ============================================================
    def _load_initial_positions(self):
        """시작 시 REST API로 현재 잔고 로드 (웹소켓 연결 전 초기값)"""
        try:
            from kis_api import KisAPI
            api = KisAPI(
                appkey=self.appkey, secret=self.secret,
                cano=self.cano,     acnt=self.acnt
            )
            pos  = api.get_current_positions()
            cash = api.get_buyable_cash()
            if pos:
                self.positions = pos
                print(f"✅ [WS] 초기 잔고 로드: {len(pos)}종목")
            if cash:
                self.cash = cash
                # ★ 2026-09-29: 대장 지적 — "예수금"(정산완료 잔액)만 찍히면
                #   당일 매도대금이 아직 반영 안 된 것처럼 보여 헷갈림
                #   (실측: daybot 계좌 예수금 103,819원인데 실제 주문가능
                #   금액은 3,878,882원). self.cash 값 자체(sbot이 실거래에
                #   쓰는 값)는 그대로 두고, 로그에 참고용 매수가능금액만
                #   추가로 표시 — 특정 종목가 기준이 필요한 API라 대표종목
                #   (삼성전자)으로 조회.
                try:
                    psbl = api.get_psbl_order_cash("005930")
                    print(f"✅ [WS] 초기 예수금 로드: {cash:,}원 "
                          f"(참고: 매수가능금액 {psbl:,}원)")
                except Exception:
                    print(f"✅ [WS] 초기 예수금 로드: {cash:,}원")
            else:
                print(f"⚠️ [WS] 초기 예수금 로드 실패 (0 또는 None 반환)")
        except Exception as e:
            print(f"⚠️ [WS] 초기 잔고 로드 오류: {e}")

    # ============================================================
    # 연결 실행
    # ============================================================
    def _run(self):
        """웹소켓 연결 루프 (재연결 포함)"""
        if not WS_AVAILABLE:
            print("❌ [WS] websocket-client 미설치")
            return

        # 초기 잔고 로드
        self._load_initial_positions()

        # 접속키 발급
        self._approval_key = self._get_approval_key()
        if not self._approval_key:
            print("❌ [WS] 접속키 발급 실패 — 웹소켓 연결 불가")
            return

        while not self._stop_event.is_set():
            try:
                print(f"🔌 [WS] 연결 시도... [{self.cano}]")
                self._ws = websocket.WebSocketApp(
                    self.ws_url,
                    on_open    = self._on_open,
                    on_message = self._on_message,
                    on_error   = self._on_error,
                    on_close   = self._on_close,
                )
                self._ws.run_forever(
                    ping_interval=30,
                    ping_timeout=10,
                )
            except Exception as e:
                print(f"⚠️ [WS] 연결 오류: {e}")

            if self._stop_event.is_set():
                break

            print(f"🔄 [WS] {self._reconnect_delay}초 후 재연결...")
            time.sleep(self._reconnect_delay)

    def start(self):
        """백그라운드 스레드로 웹소켓 시작"""
        if not WS_AVAILABLE:
            print("❌ websocket-client 없음 → pip install websocket-client")
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        print(f"🚀 [WS] 웹소켓 시작 [{self.cano}]")

        # ★ 2026-06-30: 연결 대기 — 기존엔 connected(소켓 연결)만 보고
        #   끝났는데, _load_initial_positions()(REST로 cash 로드)가
        #   웹소켓 연결보다 먼저 실행되긴 하지만 별도 스레드라 완료
        #   시점이 보장되지 않음. cash가 채워졌는지(혹은 충분히 기다렸는지)
        #   도 같이 확인해 호출부(sbot.py)가 cash=0인 상태로 시작하지
        #   않도록 보강.
        for _ in range(20):
            if self.connected and self.cash > 0:
                break
            time.sleep(0.5)

    def stop(self):
        """웹소켓 종료"""
        self._stop_event.set()
        if self._ws:
            self._ws.close()
        print(f"🛑 [WS] 웹소켓 종료 [{self.cano}]")

    def is_healthy(self) -> bool:
        """
        웹소켓 연결 상태 확인.
        ★ 2026-06-30 수정: last_update는 체결통보(_parse_체결통보)가 와야만
        갱신되는데, 연결 직후엔 아직 체결이 한 번도 없는 게 정상임에도
        last_update=0(초기값) 상태라 "time.time()-0 < 300"이 항상 False가
        되어 — 매매가 없는 동안은 영원히 is_healthy()=False가 되던 버그.
        last_update가 아직 0(체결통보 무수신)이면 connected 여부만으로
        판단하고, 한 번이라도 체결통보를 받은 뒤부터 300초 기준을 적용.
        """
        if not self.connected:
            return False
        if self.last_update == 0:
            return True  # 아직 체결통보 없음 — 연결만 살아있으면 정상
        return time.time() - self.last_update < 300


# ============================================================
# 테스트
# ============================================================
if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()

    ws = KisWebSocket()
    ws.start()

    print("웹소켓 실행 중... (Ctrl+C로 종료)")
    try:
        while True:
            time.sleep(5)
            print(f"[{datetime.datetime.now().strftime('%H:%M:%S')}] "
                  f"연결:{ws.connected} | 포지션:{len(ws.positions)}종목 | 예수금:{ws.cash:,}원")
            for code, pos in ws.positions.items():
                print(f"  {code} {pos['qty']}주 @{pos['entry_price']:,.0f}원")
    except KeyboardInterrupt:
        ws.stop()
