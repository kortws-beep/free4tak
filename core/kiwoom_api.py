"""
kiwoom_api.py — 키움 OpenAPI 래퍼 (조건검색 / 테마 / 관심그룹)
"""
import os
import threading
import time
import json
import asyncio
import requests


KIWOOM_WS_URL = "wss://api.kiwoom.com:10000/api/dostk/websocket"


_LAST_BAL = {"t": 0.0}
_BAL_LOCK = __import__("threading").Lock()


def _throttle(gap: float = 1.1):
    """잔고 조회(kt00018) 초당 1번 한도 — 같은 프로그램 안에서 직전 조회와 1.1초 띄움."""
    with _BAL_LOCK:
        wait = _LAST_BAL["t"] + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        _LAST_BAL["t"] = time.time()


def _token_err(res: dict) -> bool:
    """키움 응답이 토큰 무효·만료(8005 등)인지."""
    m = f"{res.get('return_code')} {res.get('return_msg') or ''}"
    return "8005" in m or "Token" in m or "토큰" in m


_SHARED_TOKEN = {}   # {appkey: (토큰, 발급 시각)} — 같은 프로세스 안 KiwoomAPI끼리 공유(12-07)
_TOKEN_LOCK = threading.RLock()   # ★ 12-22 리나 재시작 직후 두 스레드가 같은 초에 토큰을 두 번 받아(키움은 새로 받으면 앞 토큰 무효) 8005

class KiwoomAPI:

    def __init__(self):
        self.appkey    = os.getenv("KIWOOM_APPKEY", "")
        self.secretkey = os.getenv("KIWOOM_SECRETKEY", "")
        self.token     = ""
        self.token_at  = 0
        self.enabled   = bool(self.appkey and self.secretkey)

    # ============================================================
    # 토큰
    # ============================================================
    def get_token(self) -> str:
        if self.token and time.time() - self.token_at < 82800:
            return self.token
        with _TOKEN_LOCK:
            return self._get_token_locked()

    def _get_token_locked(self) -> str:
        # ★ 12-07 아라 리나 리뷰 6: 리나가 매분 KiwoomAPI()를 새로 만들어 매분 새 토큰을 발급받았음 → 프로세스 안에서 공유
        sh = _SHARED_TOKEN.get(self.appkey)
        if sh and time.time() - sh[1] < 82800:
            self.token, self.token_at = sh
            return self.token
        # ★ 재시도 3회 + exponential backoff
        import time as _t
        for _retry in range(3):
            try:
                res = requests.post(
                    "https://api.kiwoom.com/oauth2/token",
                    json={"grant_type": "client_credentials",
                          "appkey": self.appkey, "secretkey": self.secretkey},
                    timeout=10,
                ).json()
                self.token    = res.get("token", "")
                self.token_at = time.time()
                if self.token:
                    _SHARED_TOKEN[self.appkey] = (self.token, self.token_at)
                print("✅ 키움 토큰 발급 완료")
                return self.token
            except Exception as e:
                wait = 5 * (2 ** _retry)
                print(f"⚠️ 키움 토큰 발급 실패({_retry+1}/3): {e} — {wait}초 후 재시도")
                _t.sleep(wait)
        print("❌ 키움 토큰 발급 3회 실패")
        self.enabled = False  # ★ 실패 시 비활성화 → 한투 폴백
        return ""

    def renew_after_error(self, bad_tok: str) -> str:
        """★ 12-29 아라 #42 🔴: 8005(토큰 무효) 뒤 새 토큰 — **공유본이 '방금 실패한 그 토큰'일 때만** 지우고 새로 받음.
        다른 인스턴스·스레드가 이미 새로 받아 공유본을 바꿔 뒀으면 그걸 씀(예전엔 self.token 비교라 인스턴스가 다르면
        방금 받은 새 토큰까지 지우고 또 발급 → 키움은 새로 받으면 앞 것이 무효 → 리나·섹터 수집 8005 핑퐁)."""
        with _TOKEN_LOCK:
            sh = _SHARED_TOKEN.get(self.appkey)
            if sh and sh[0] and sh[0] != bad_tok and time.time() - sh[1] < 82800:
                self.token, self.token_at = sh
                return self.token
            if sh and sh[0] == bad_tok:
                _SHARED_TOKEN.pop(self.appkey, None)
            self.token, self.token_at = "", 0
            self.enabled = bool(self.appkey and self.secretkey)
            print("🔄 키움 토큰 무효 — 새로 받음")
            return self._get_token_locked()

    def reset_token(self):
        """토큰 강제 초기화 — API 오류 시 재발급 유도
        ★ 12-10 지도 정비: 12-07 프로세스 공유(_SHARED_TOKEN)를 넣은 뒤로 여기서 자기 토큰만 비워서, 다음 get_token()이
          공유해 둔 '같은 무효 토큰'을 다시 집어 왔음 → 공유본도 그 토큰이면 같이 지움."""
        sh = _SHARED_TOKEN.get(self.appkey)
        if sh and (not self.token or sh[0] == self.token):
            _SHARED_TOKEN.pop(self.appkey, None)
        self.token    = ""
        self.token_at = 0
        self.enabled  = bool(self.appkey and self.secretkey)
        print("🔄 키움 토큰 초기화 — 다음 호출 시 재발급")

    # ============================================================
    # 조건검색 (WebSocket)
    # ============================================================
    async def get_condition_codes(self, use_keywords: list = None,
                                   code_name_map: dict = None,
                                   skip_keywords: list = None,
                                   code_tag_map: dict = None,
                                   code_multi_tag_map: dict = None,
                                   cond_ok: set = None,
                                   max_retry: int = None) -> list:
        """
        키움 조건검색식으로 종목 조회.
        use_keywords:  이 키워드 포함된 검색식만 사용 (None이면 전체)
        skip_keywords: 이 키워드 포함된 검색식 제외 (단타봇 조건식 제외 등)
        code_tag_map:  {code: cond_name} — 종목별 검색식명 저장 (buy_tag 추적용,
                       종목이 여러 검색식에 걸려도 처음 매칭된 것 하나만 기록)
        code_multi_tag_map: {code: [cond_name, ...]} — code_tag_map과 달리
                       한 종목이 여러 검색식에 걸리면 전부 기록 (★ 2026-07-25
                       추가, 키움풀 히스토리 추적용 — 검색식별로 소스를
                       구분해 누적 저장하려면 첫 매칭만으론 부족함)
        cond_ok: 조회에 성공한 검색식명을 담아 줌(★ 2026-10-07 — 타임아웃 난
                       검색식을 '0개'와 구분하려고. 0개라도 성공이면 들어감)
        max_retry: 실패 시 재시도 횟수(기본 2 — 재시도마다 65초 쉼). 데이봇이 파이썬판으로
                       메울 수 있을 땐 0(★ 2026-10-08 — 타임아웃 재시도로 스캔 1회가 5분+
                       밀려 매수 시점이 늦어지던 문제, 대장 로그로 확인)

        ★ 2026-07-17: 기존엔 한 WebSocket 세션에서 여러 조건검색을 연달아
        (CNSRREQ) 요청했는데, 두 번째 조건부터 응답이 오류/빈값으로
        씹히는 버그 발견(사용자가 sbo2용으로 새로 만든 "VCP" 검색식이
        "눌림목" 다음 순서라 항상 0건으로 나오다가, 격리해서 단독조회하면
        정상 4건 나옴을 확인). 조건검색은 실시간 구독 성격이라 세션
        재사용이 안전하지 않은 것으로 보여 조건마다 새 연결로 분리.
        """
        import websockets as _ws
        token = self.get_token()
        if not token: return []

        codes = []
        seen  = set()

        cond_list = []
        try:
            async with _ws.connect(KIWOOM_WS_URL) as ws:
                await ws.send(json.dumps({"trnm": "LOGIN", "token": token}))
                res = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                if res.get("return_code") != 0:
                    print(f"⚠️ 키움 로그인 실패: {res.get('return_msg')}")
                    # ★ 2026-10-01: 토큰이 24시간 캐시 유효기간 안인데도 서버가
                    #   거부하는 경우(CODE=8005 "Token이 유효하지 않습니다" —
                    #   레이트리밋 연쇄로 인한 서버측 세션/토큰 강제종료 추정)
                    #   캐시된 토큰을 그대로 들고 있으면 다음 호출도 똑같이
                    #   계속 실패함 — 즉시 초기화해서 다음 호출이 재발급받게 함.
                    self.renew_after_error(token)   # ★ 12-29 아라 #42: 공유본 기준(이중 발급 막기)
                    return []

                await ws.send(json.dumps({"trnm": "CNSRLST"}))
                while True:
                    try:
                        res = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                        if res.get("trnm") == "PING":
                            await ws.send(json.dumps(res)); continue
                        if res.get("trnm") == "CNSRLST":
                            cond_list = res.get("data", []); break
                    except asyncio.TimeoutError: break
        except Exception as e:
            print(f"⚠️ 키움 WebSocket 오류(검색식 목록): {e}")
            return []

        print(f"  🔍 키움 조건검색식: {len(cond_list)}개")

        targets = []
        for cond in cond_list:
            seq  = cond[0] if isinstance(cond, list) else cond.get("seq", "")
            name = cond[1] if isinstance(cond, list) else cond.get("name", "")
            if use_keywords and not any(kw in name for kw in use_keywords):
                print(f"  ⏭️ 제외: [{seq}]{name}")
                continue
            if skip_keywords and any(kw in name for kw in skip_keywords):
                print(f"  ⏭️ 스킵: [{seq}]{name}")
                continue
            targets.append((seq, name))

        # ★ 2026-07-22: 타임아웃/오류가 조회 시점(특히 장초반 서버혼잡 추정)에
        #   따라 간헐적으로 발생함을 확인(사용자 지적 - "눌림목/VCP에서
        #   종목이 나오는데 못 가져온다") - 세션분리 수정(07-17) 이후에도
        #   완전히 해소되진 않아, 실패 시 조건당 최대 2회 재시도 추가.
        # ★ 2026-09-04: 재진단 — 키움 조건검색은 "조건별 1분당 1회" 제한이
        #   있는데(공식 문서), 재시도 대기가 3초뿐이라 같은 조건을 쿨다운
        #   위반하며 재요청하고 있었음. 최근 7일 로그 실측: 총 120회 조건
        #   조회 중 32회(27%) 완전실패(3회 재시도 소진, +0개), 그중 15건은
        #   서버가 능동적으로 웹소켓을 끊는 패턴(received 1000 Bye)으로
        #   레이트리밋 거부에 가까워 보임 — 단순 서버혼잡보다 우리 쪽
        #   재시도 타이밍이 근본원인일 가능성이 큼. 사용자 지적대로 이건
        #   단타가 아니라 스윙 후보수집이라 속도가 급하지 않으므로, 재시도
        #   대기를 65초(1분 쿨다운+여유)로 늘려 제대로 쉬었다가 재요청.
        MAX_RETRY = 2 if max_retry is None else max_retry
        RETRY_WAIT_SEC = 65
        for i, (seq, name) in enumerate(targets):
            if i > 0:
                await asyncio.sleep(5)   # ★ 연속 조회 간 최소 간격 (세션 간섭/레이트리밋 방지)

            fetched = 0
            for attempt in range(1, MAX_RETRY + 2):
                fetched = 0
                success = False
                try:
                    async with _ws.connect(KIWOOM_WS_URL) as ws:
                        await ws.send(json.dumps({"trnm": "LOGIN", "token": token}))
                        res = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                        if res.get("return_code") != 0:
                            print(f"  ⚠️ [{name}] 로그인 실패({attempt}회차): {res.get('return_msg')}")
                            # ★ 2026-10-01: 토큰이 중간에 무효화되면(CODE=8005)
                            #   매 재시도가 같은 stale token으로 계속 실패하고
                            #   있었음 — 즉시 재발급해서 다음 재시도부터는
                            #   새 토큰 사용.
                            token = self.renew_after_error(token)   # ★ 12-29 아라 #42: 공유본 기준(이중 발급 막기)
                        else:
                            await ws.send(json.dumps({
                                "trnm": "CNSRREQ", "seq": seq,
                                "search_type": "0", "stex_tp": "K",
                            }))
                            while True:
                                try:
                                    res = json.loads(await asyncio.wait_for(ws.recv(), timeout=8))
                                    if res.get("trnm") == "PING":
                                        await ws.send(json.dumps(res)); continue
                                    if res.get("return_code") != 0:
                                        print(f"  ⚠️ [{name}] 조회 오류({attempt}회차): {res.get('return_msg')}"); break
                                    success = True
                                    for item in (res.get("data") or []):
                                        raw   = item.get("9001", "") if isinstance(item, dict) else (item[0] if item else "")
                                        code  = raw.lstrip("A") if raw.startswith("A") else raw
                                        iname = item.get("302", "") if isinstance(item, dict) else (item[1] if len(item) > 1 else "")
                                        if not code:
                                            continue
                                        if code_multi_tag_map is not None:
                                            code_multi_tag_map.setdefault(code, []).append(name)
                                        if code not in seen:
                                            seen.add(code); codes.append(code)
                                            if code_name_map is not None:
                                                code_name_map[code] = iname
                                            if code_tag_map is not None and code not in code_tag_map:
                                                code_tag_map[code] = name
                                            fetched += 1
                                    if res.get("cont_yn") != "Y": break
                                except asyncio.TimeoutError:
                                    print(f"  ⚠️ [{name}] 응답 타임아웃({attempt}회차)"); break
                except Exception as e:
                    print(f"  ⚠️ 키움 WebSocket 오류 [{name}]({attempt}회차): {e}")

                if success:
                    if cond_ok is not None:
                        cond_ok.add(name)
                    break
                if attempt <= MAX_RETRY:
                    await asyncio.sleep(RETRY_WAIT_SEC)   # 조건별 1분 쿨다운 존중

            print(f"  📊 조건검색 [{seq}]{name}: +{fetched}개")

        return codes

    # ============================================================
    # 테마 API (ka90001 / ka90002)
    # ============================================================
    def get_theme_top(self, top_n: int = 5) -> list:
        token = self.get_token()
        if not token: return []
        headers = {
            "Content-Type":  "application/json;charset=UTF-8",
            "authorization": f"Bearer {token}",
            "cont-yn": "N", "next-key": "",
            "api-id":  "ka90001",
        }
        body = {"qry_tp": "0", "date_tp": "1",
                "flu_pl_amt_tp": "3", "stex_tp": "1"}
        try:
            res = requests.post(
                "https://api.kiwoom.com/api/dostk/thme",
                headers=headers, json=body, timeout=10
            ).json()
            if res.get("return_code") != 0:
                print(f"  ⚠️ ka90001 오류: {res.get('return_msg')}")
                if _token_err(res) and not getattr(self, "_theme_retry", False):   # ★ 12-10 아라 기타 지도 1: 토큰 만료면 다시 받아 한 번 더
                    self.renew_after_error(token)   # ★ 12-29 아라 #42: 잠금 + 공유본 비교(두 스레드 동시 8005 → 이중 발급 막기)
                    self._theme_retry = True
                    try:
                        return self.get_theme_top(top_n)
                    finally:
                        self._theme_retry = False
                return []
            items = res.get("thema_grp", res.get("output", res.get("data", [])))
            if not items: return []
            result = items[:top_n]
            for item in result:
                nm = item.get("thema_nm", item.get("thema_grp_nm", ""))
                cd = item.get("thema_grp_cd", item.get("thma_grp_cd", ""))
                rt = item.get("flu_rt", item.get("prdy_ctrt", ""))
                print(f"  🎯 테마: [{cd}]{nm} ({rt}%)")
            return result
        except Exception as e:
            print(f"  ⚠️ ka90001 예외: {e}"); return []

    def get_theme_stocks(self, thema_grp_cd: str,
                         code_name_map: dict = None) -> list:
        token = self.get_token()
        if not token: return []
        headers = {
            "Content-Type":  "application/json;charset=UTF-8",
            "authorization": f"Bearer {token}",
            "cont-yn": "N", "next-key": "",
            "api-id":  "ka90002",
        }
        body = {"thema_grp_cd": thema_grp_cd, "stex_tp": "1", "date_tp": "1"}
        try:
            res = requests.post(
                "https://api.kiwoom.com/api/dostk/thme",
                headers=headers, json=body, timeout=10
            ).json()
            if res.get("return_code") != 0:
                print(f"  ⚠️ ka90002 오류: {res.get('return_msg')}")
                if _token_err(res) and not getattr(self, "_theme_retry", False):
                    self.renew_after_error(token)   # ★ 12-29 아라 #42: 잠금 + 공유본 비교(두 스레드 동시 8005 → 이중 발급 막기)
                    self._theme_retry = True
                    try:
                        return self.get_theme_stocks(thema_grp_cd, code_name_map)
                    finally:
                        self._theme_retry = False
                return []
            items = res.get("thema_comp_stk", res.get("stk_list", res.get("output", res.get("data", []))))
            if not items: return []
            result = []
            for item in items:
                raw  = item.get("stk_cd", item.get("shtn_iscd", item.get("9001", "")))
                name = item.get("stk_nm", item.get("hts_kor_isnm", item.get("302", "")))
                code = raw.lstrip("A") if raw.startswith("A") else raw
                if code and code.isdigit():
                    result.append((code, name.strip()))
                    if code_name_map is not None:
                        code_name_map[code] = name.strip()
            return result
        except Exception as e:
            print(f"  ⚠️ ka90002 예외: {e}"); return []

    # ============================================================
    # 관심그룹 (WebSocket — kiki용)
    # ============================================================
    def get_investor_trend(self, code: str) -> dict:
        """
        ka10009 — 기관외국인연속매매현황
        반환: {foreign_today, orgn_today, foreign_5d, institution_5d}
        """
        try:
            token = self.get_token()
            headers = {
                "authorization": f"Bearer {token}",
                "api-id": "ka10008",
                "Content-Type": "application/json;charset=UTF-8",
            }
            body = {"stk_cd": code}
            res = requests.post(
                "https://api.kiwoom.com/api/dostk/frgnistt",
                headers=headers, json=body, timeout=10
            ).json()

            def safe_int(v):
                try: return int(str(v).replace(",", "").replace("+", "").strip() or 0)
                except: return 0

            items = res.get("stk_frgnr", [])
            if not items:
                return {}

            # 당일(items[0])은 장중 0 → 전일(items[1]) 사용
            # chg_qty = 외국인 변동수량 (순매수)
            d_prev = items[1] if len(items) > 1 else items[0]
            foreign_today = safe_int(d_prev.get("chg_qty", 0))

            # 5일 누적 (전일 기준 5일)
            foreign_5d = sum(
                safe_int(x.get("chg_qty", 0))
                for x in items[1:6]  # items[0]=당일(0), items[1~5]=전일~5일전
            )

            return {
                "foreign_today": foreign_today,
                "foreign_5d":    foreign_5d,
            }
        except Exception as e:
            print(f"⚠️ kiwoom investor_trend 오류: {e}")
            return {}

    # ============================================================
    # 계좌 잔고·매도 (2026-10-14 — 리나등록 자동 익절, lina_bot/manual_autosell.py)
    # ============================================================
    def _post(self, path: str, api_id: str, body: dict, next_key: str = None, with_next: bool = False):
        """★ 12-22 토큰 무효(8005)면 새로 받아 한 번 더 — 12-22 08:00~08:37 리나 키움 잔고가 매번 8005로 실패했음
        (밤새 무효가 된 공유 토큰을 23시간 안이라고 계속 씀 → 재시작 전까지 안 풀림). 잔고·주문 모두 이 길."""
        tok = self.get_token()
        res = self._post_once(path, api_id, body, next_key, with_next, tok)
        if _token_err(res[0] if with_next else res):
            print(f"🔄 키움 {api_id} 토큰 무효 — 새로 받아 한 번 더")
            tok = self.renew_after_error(tok)   # ★ 12-29 아라 #42: 공유본 기준 비교(다른 인스턴스가 이미 새로 받았으면 그걸 씀)
            res = self._post_once(path, api_id, body, next_key, with_next, tok)
        return res

    def _post_once(self, path: str, api_id: str, body: dict, next_key: str = None, with_next: bool = False,
                   tok: str = ""):
        headers = {"authorization": f"Bearer {tok or self.get_token()}", "api-id": api_id,
                   "Content-Type": "application/json;charset=UTF-8"}
        acnt = os.getenv("KIWOOM_CANO", "")
        if acnt:
            headers["acnt_no"] = acnt          # 루트 kiwoom.py 잔고 조회와 같은 방식
        if next_key:                           # ★ 12-07 다음 장(연속 조회)
            headers.update({"cont-yn": "Y", "next-key": next_key})
        r = requests.post(f"https://api.kiwoom.com/api/dostk/{path}", headers=headers, json=body, timeout=10)
        if with_next:
            hd = getattr(r, "headers", None) or {}
            nk = hd.get("next-key", "") if hd.get("cont-yn") == "Y" else ""
            return r.json(), nk
        return r.json()

    def holdings(self) -> dict:
        """{종목코드: {"qty": 보유, "avail": 매도가능, "name", "credit": 그중 신용(융자) 매도가능}} — kt00018. 실패하면 {}.
        ★ 11-12 같은 종목이 현금·융자 두 줄로 나올 수 있어 합산하고, 융자분은 credit에 따로(신용 매도 kt10007용)."""
        try:
            body = {"qry_tp": "2", "dmst_stex_tp": "KRX"}
            if os.getenv("KIWOOM_CANO"):
                body["acnt_no"] = os.getenv("KIWOOM_CANO")
            # ★ 12-07 대장 "온코닉 안 팔았어" — 잔고가 한 번에 30줄까지만 오고 나머지는 '다음 장'(cont-yn·next-key)인데
            #   첫 장만 읽어서 31번째 종목(온코닉테라퓨틱스)을 '팔린 걸로' 오해해 리나 등록 자동 해제 → 다음 장까지 다 읽음
            rows, nk = [], None
            for _ in range(10):
                # ★ 12-08 kt00018은 초당 1번(유량=1) — 2장째를 바로 부르거나 리나 3분 확인과 겹치면 '허용된 요청 개수 초과'로
                #   잔고 전체가 실패해 등록 수량이 빈칸이 됐음(서진·온코닉·제주은행·오리온홀딩스) → 간격 두기 + 한도면 잠깐 뒤 다시
                for _try in range(4):
                    _throttle()
                    res, nk2 = self._post("acnt", "kt00018", body, next_key=nk, with_next=True)
                    if "1700" in str(res.get("return_msg", "")) or "초과" in str(res.get("return_msg", "")):
                        time.sleep(1.2)
                        continue
                    break
                nk = nk2
                if str(res.get("return_code", "0")) not in ("0", ""):
                    raise RuntimeError(str(res.get("return_msg", res))[:200])
                rows += res.get("acnt_evlt_remn_indv_tot", []) or []
                if not nk:
                    break
            else:
                raise RuntimeError("잔고 다음 장이 10장 넘게 이어짐 — 판단 보류")
            out = {}
            for s in rows:
                code = str(s.get("stk_cd", "")).replace("A", "").strip()
                def n(k):
                    try:
                        return int(str(s.get(k, "0")).replace(",", "").strip() or 0)
                    except ValueError:
                        return 0
                qty = n("rmnd_qty")
                avail = n("trde_able_qty") if s.get("trde_able_qty") not in (None, "") else qty
                if code:
                    o = out.setdefault(code, {"qty": 0, "avail": 0, "name": s.get("stk_nm", ""), "credit": 0, "cost": 0})
                    o["qty"] += qty
                    o["avail"] += avail
                    o["cost"] += n("pur_pric") * qty          # ★ 11-20 매입가(현금·융자 줄 가중 평균용) — 리나 `등록 종목 K` 평단 자동
                    o["avg"] = o["cost"] / o["qty"] if o["qty"] else 0
                    if "융자" in str(s.get("crd_tp_nm", "")) or str(s.get("crd_tp", "00")).strip() not in ("", "00"):
                        o["credit"] += avail
            return out
        except Exception as e:
            print(f"⚠️ 키움 잔고 조회 오류: {e}")
            return None       # ★ 12-07 아라 리나 리뷰 5: 실패=None, 진짜 0종목={} 구분(호출측은 `or {}`로 그대로 씀)

    def _credit_sell(self, code: str, qty: int) -> tuple:
        """kt10007 신용 매도주문(시장가, 융자합 99 — 대출일 몰라도 됨) → (성공, 메시지). 키움 공식 명세(crdordr) 그대로."""
        try:
            res = self._post("crdordr", "kt10007", {"dmst_stex_tp": "KRX", "stk_cd": code, "ord_qty": str(int(qty)),
                                                    "ord_uv": "", "trde_tp": "3", "crd_deal_tp": "99",
                                                    "crd_loan_dt": "", "cond_uv": ""})
        except Exception as e:
            return False, f"신용매도 예외: {e}"
        if str(res.get("return_code", "")) == "0":
            return True, f"신용 주문번호 {res.get('ord_no', '')}"
        return False, "신용매도: " + str(res.get("return_msg", res))[:200]

    def sell_market(self, code: str, qty: int, credit: int = None) -> tuple:
        """시장가 매도 → (성공, 메시지). credit=그중 신용(융자) 수량(holdings()["credit"]) — 융자분은 kt10007 신용 매도,
        나머지는 kt10001 현금 매도. ★ 11-12 대장 키움 보유가 대부분 융자라 현금 매도가
        "[571445] 유가증권 잔고가 존재하지 않습니다"로 거절됐음(리나 심텍) → 신용 매도 추가.
        credit을 모르는데(None) 현금 매도가 '잔고 없음'으로 거절되면 신용 매도로 한 번 더."""
        qty = int(qty)
        c = min(qty, int(credit or 0))
        msgs, ok_all = [], True
        if c > 0:
            ok, m = self._credit_sell(code, c)
            msgs.append(m); ok_all &= ok
        if qty - c > 0:
            ok, m = self._cash_sell(code, qty - c)
            if not ok and credit is None and "잔고" in m:
                ok, m = self._credit_sell(code, qty - c)
            msgs.append(m); ok_all &= ok
        return ok_all, " / ".join(msgs)

    def _cash_sell(self, code: str, qty: int) -> tuple:
        """kt10001 주식 매도주문(시장가). KRX가 잔고 없음으로 거절하면 SOR로 한 번 더(11-12, 무해해서 유지)."""
        msg = ""
        for stex in ("KRX", "SOR"):
            try:
                res = self._post("ordr", "kt10001", {"dmst_stex_tp": stex, "stk_cd": code, "ord_qty": str(int(qty)),
                                                     "ord_uv": "", "trde_tp": "3", "cond_uv": ""})
            except Exception as e:
                return False, f"예외: {e}"
            if str(res.get("return_code", "")) == "0":
                return True, f"주문번호 {res.get('ord_no', '')}" + ("" if stex == "KRX" else " (SOR)")
            msg = str(res.get("return_msg", res))[:200]
            if "잔고" not in msg:            # 잔고 문제가 아니면 다른 거래소로 다시 낼 이유 없음
                break
        return False, msg

    def fills_today(self, code: str, day: str = None) -> list:
        """★ 12-23 그날 이 종목 체결 내역(kt00007, HTS [0350] 체결확인과 같은 것) → [{"tm","side","qty","price"}], 실패 None.
        대장 "체결 확인을 한 번 거치면" — 서연이화: 09:04 대장 전량 정리 → 16초 뒤 재매수를 3분 잔고 확인이 못 봐서
        새 300주에 옛 트레일링이 걸렸음. 리나가 팔기 직전에만 부름(매분 X). 매수 = 이름에 '매수'(융자매수·현금매수)."""
        try:
            import datetime as _dt
            day = day or _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9))).strftime("%Y%m%d")
            res = self._post("acnt", "kt00007", {"ord_dt": day.replace("-", ""), "qry_tp": "4", "stk_bond_tp": "1",
                                                 "sell_tp": "0", "stk_cd": code, "fr_ord_no": "", "dmst_stex_tp": "%"})
            if str(res.get("return_code", "")) not in ("0", ""):
                raise RuntimeError(str(res.get("return_msg", res))[:120])
            out = []
            for r in res.get("acnt_ord_cntr_prps_dtl") or []:
                q = int(str(r.get("cntr_qty") or "0").strip() or 0)
                if q <= 0 or str(r.get("stk_cd", "")).replace("A", "").strip() not in ("", code):
                    continue
                nm = str(r.get("io_tp_nm") or "")
                out.append({"tm": str(r.get("ord_tm") or ""), "side": "buy" if "매수" in nm else "sell", "qty": q,
                            "price": int(str(r.get("cntr_uv") or "0").strip() or 0)})
            return out
        except Exception as e:
            print(f"⚠️ 키움 체결 내역 조회 오류({code}): {e}")
            return None

    def sell_pre(self, code: str, qty: int, credit: int = None, nx_price: float = 0) -> tuple:
        """★ 12-22 프리장(NXT 08:00~08:50) 지정가 매도 → (성공, 메시지). 프리장은 시장가가 없어 NXT 현재가 -2호가
        지정가(한투 11-04 실측: 호가가 얇아 현재가 지정가는 안 잡힐 수 있음). 융자분은 kt10007, 나머지 kt10001,
        둘 다 dmst_stex_tp=NXT · trde_tp=0(보통=지정가). ⚠️ 키움 NXT 주문은 아직 실거래 확인 전 —
        리나는 LINA_PRE_KIWOOM=live일 때만 이걸 부름(그 전엔 알림만)."""
        from kis_api import KisAPI
        if not nx_price or nx_price <= 0:
            return False, "NXT 가격 없음(NXT 안 되는 종목)"
        px = str(KisAPI.shift_ticks(nx_price, -2))
        qty = int(qty)
        c = min(qty, int(credit or 0))
        msgs, ok_all = [], True
        for n, (path, api_id, extra) in ((c, ("crdordr", "kt10007", {"crd_deal_tp": "99", "crd_loan_dt": ""})),
                                         (qty - c, ("ordr", "kt10001", {}))):
            if n <= 0:
                continue
            try:
                res = self._post(path, api_id, dict({"dmst_stex_tp": "NXT", "stk_cd": code, "ord_qty": str(int(n)),
                                                     "ord_uv": px, "trde_tp": "0", "cond_uv": ""}, **extra))
            except Exception as e:
                msgs.append(f"NXT 예외: {e}"); ok_all = False; continue
            if str(res.get("return_code", "")) == "0":
                msgs.append(f"{'신용 ' if extra else ''}NXT 주문번호 {res.get('ord_no', '')} @{int(px):,}")
            else:
                msgs.append("NXT: " + str(res.get("return_msg", res))[:200]); ok_all = False
        return ok_all, " / ".join(msgs)

    async def get_watchlist_groups_ws(self) -> list:
        """
        키움 WebSocket으로 관심그룹 읽기.
        반환: [(종목코드, 종목명, source), ...]
        source: hts_sector / hts_theme / hts_new
        """
        import websockets as _ws
        token = self.get_token()
        if not token: return []

        codes = []
        seen  = set()
        try:
            async with _ws.connect(KIWOOM_WS_URL, ping_interval=None) as ws:
                await ws.send(json.dumps({"trnm": "LOGIN", "token": token}))
                res = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                if res.get("return_code") != 0:
                    print(f"⚠️ 키움 로그인 실패"); return []
                print("✅ 키움 WebSocket 로그인 (관심그룹)")

                await ws.send(json.dumps({"trnm": "INTSLST"}))
                grp_list = []
                while True:
                    try:
                        res = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                        if res.get("trnm") == "PING":
                            await ws.send(json.dumps(res)); continue
                        if res.get("trnm") == "INTSLST":
                            grp_list = res.get("data", []); break
                    except asyncio.TimeoutError: break

                print(f"  📂 키움 관심그룹 전체: {len(grp_list)}개")

                for grp in grp_list:
                    if isinstance(grp, dict):
                        grp_no   = str(grp.get("grp_no", grp.get("intstock_grp_no", "")))
                        grp_name = grp.get("grp_name", grp.get("intstock_grp_name", ""))
                    elif isinstance(grp, list):
                        grp_no   = str(grp[0]) if len(grp) > 0 else ""
                        grp_name = grp[1]      if len(grp) > 1 else ""
                    else:
                        continue

                    is_sector = grp_name.startswith("업종")
                    is_theme  = grp_name == "테마" or grp_name.startswith("테마")
                    is_new    = grp_name.lower() in ("new", "신규추천", "신규")

                    if not (is_sector or is_theme or is_new):
                        print(f"  ⏭️ [{grp_no}]{grp_name} 제외")
                        continue

                    source = ("hts_sector" if is_sector
                              else "hts_theme" if is_theme
                              else "hts_new")

                    await ws.send(json.dumps({
                        "trnm": "INTSTKL", "intstock_grp_no": grp_no,
                    }))
                    fetched = 0
                    while True:
                        try:
                            res = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                            if res.get("trnm") == "PING":
                                await ws.send(json.dumps(res)); continue
                            if res.get("return_code") != 0: break
                            for item in (res.get("data") or []):
                                if isinstance(item, dict):
                                    raw  = item.get("stk_code", item.get("9001", ""))
                                    name = item.get("stk_name", item.get("302", ""))
                                elif isinstance(item, list):
                                    raw  = item[0] if item else ""
                                    name = item[1] if len(item) > 1 else ""
                                else: continue
                                code = raw.lstrip("A") if raw.startswith("A") else raw
                                if code and code.isdigit() and code not in seen:
                                    seen.add(code)
                                    codes.append((code, name.strip(), source))
                                    fetched += 1
                            if res.get("cont_yn") != "Y": break
                        except asyncio.TimeoutError: break

                    label = "🏭업종" if is_sector else ("🎯테마" if is_theme else "🆕new")
                    print(f"  {label} [{grp_no}]{grp_name}: +{fetched}개")

        except Exception as e:
            print(f"⚠️ 키움 WebSocket 관심그룹 오류: {e}")

        s = sum(1 for _, _, src in codes if src == "hts_sector")
        t = sum(1 for _, _, src in codes if src == "hts_theme")
        n = sum(1 for _, _, src in codes if src == "hts_new")
        print(f"✅ 키움 관심그룹 총 {len(codes)}개 (업종:{s} 테마:{t} new:{n})")
        return codes
