"""
ls_api.py — LS증권 OpenAPI **읽기 전용** 연결 (2026-12-29, 대장 "LS는 실 운영 안 하니 마음껏 — 자료 창구")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
한투·키움이 붐벼서(키움 앱 키 아이디당 1개 → 새 토큰 = 앞 토큰 무효 8005) 자료 수집을 LS로 옮기려는 창구.
  · **주문·계좌 기능은 아예 없음**(LS 계좌엔 유지용 삼전 1주뿐 — 아라 1안 5원칙 ⑤)
  · 토큰: LS는 다시 받아도 **같은 토큰**(12-29 누리 시험), 유효 = 다음 날 07시 → 프로세스끼리 **파일 하나로 공유**
          `/dev/shm/yeongam9_ls_token.json`(600, flock) — 운영·VBT가 동시에 발급을 두드려 초당 1건 제한에 걸리지 않게(5원칙 ②)
  · 호출 간격: 프로세스끼리 같은 잠금 파일 `/dev/shm/yeongam9_ls_rate.ts`로 최소 GAP초(5원칙 ③) · 한도 초과 응답이면 1초 뒤 한 번 더
  · 키는 .env `LS_APPKEY`·`LS_APPSECRET`(대장이 넣음, 값은 출력 안 함)
쓰는 법:  ls = LSApi();  ls.tr("/stock/high-item", "t1441", {...})  → (응답 dict, 다음 장 키)
지도: docs/apimaps/ls.md (TR별 경로·칸·실측)
"""
import fcntl
import json
import os
import time

import requests

BASE = "https://openapi.ls-sec.co.kr:8080"
TOKEN_FILE = "/dev/shm/yeongam9_ls_token.json"
RATE_FILE = "/dev/shm/yeongam9_ls_rate.ts"
GAP = 0.25                 # 프로세스 사이 최소 간격(초) — VBT는 더 크게(0.3↑) 넘겨 씀
_FORBIDDEN = ("/stock/order", "/stock/accno", "/futureoption/order")   # 주문·계좌 경로는 부르지 않음


def _next_7am() -> float:
    """★ 12-30 실측: LS 토큰은 '다음 날 07시'에 끝남(expires_in만 믿고 22시간으로 잡았다가 07시 뒤 IGW00121 무효) → 다음 07:00 KST 5분 전."""
    import datetime as _d
    now = _d.datetime.now()
    t = now.replace(hour=7, minute=0, second=0, microsecond=0)
    if now >= t:
        t += _d.timedelta(days=1)
    return t.timestamp() - 300


def _locked(path: str, mode: str = "a+"):
    f = open(path, mode)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    fcntl.flock(f, fcntl.LOCK_EX)
    return f


class LSApi:
    def __init__(self, gap: float = GAP, appkey: str = None, secret: str = None):
        self.appkey = appkey or os.getenv("LS_APPKEY", "")
        self.secret = secret or os.getenv("LS_APPSECRET", "")
        self.gap = gap
        self.enabled = bool(self.appkey and self.secret)
        self._tok, self._exp = "", 0.0

    # ---------------- 토큰 (파일 공유) ----------------
    def token(self) -> str:
        if self._tok and time.time() < self._exp - 300:
            return self._tok
        f = _locked(TOKEN_FILE)
        try:
            f.seek(0)
            try:
                d = json.loads(f.read() or "{}")
            except ValueError:
                d = {}
            if d.get("token") and time.time() < float(d.get("exp", 0)) - 300:
                self._tok, self._exp = d["token"], float(d["exp"])
                return self._tok
            r = requests.post(BASE + "/oauth2/token", timeout=10,
                              headers={"content-type": "application/x-www-form-urlencoded"},
                              data={"grant_type": "client_credentials", "appkey": self.appkey,
                                    "appsecretkey": self.secret, "scope": "oob"})
            j = r.json()
            tok = j.get("access_token", "")
            if not tok:
                raise RuntimeError(f"LS 토큰 발급 실패: {r.status_code} {j.get('error_description') or j.get('rsp_msg') or ''}")
            self._tok, self._exp = tok, min(time.time() + float(j.get("expires_in", 3600)), _next_7am())
            f.seek(0)
            f.truncate()
            f.write(json.dumps({"token": self._tok, "exp": self._exp}))
            f.flush()
            return self._tok
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
            f.close()

    # ---------------- 호출 간격 (프로세스 공유) ----------------
    def _wait(self):
        f = _locked(RATE_FILE)
        try:
            f.seek(0)
            try:
                last = float(f.read() or 0)
            except ValueError:
                last = 0.0
            dt = time.time() - last
            if dt < self.gap:
                time.sleep(self.gap - dt)
            f.seek(0)
            f.truncate()
            f.write(str(time.time()))
            f.flush()
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
            f.close()

    # ---------------- TR 호출 ----------------
    def tr(self, path: str, tr_cd: str, body: dict, cont_key: str = "", cont: bool = False) -> tuple:
        """→ (응답 dict, 다음 장 키 '' 이면 끝). 읽기 전용 경로만.
        ★ 12-29 실측: 다음 장은 헤더 tr_cont=Y + 본문 idx(t1441 등) — idx만 바꾸면 같은 첫 장이 되풀이됨."""
        if any(path.startswith(p) for p in _FORBIDDEN):
            raise PermissionError(f"LS 주문·계좌 경로는 안 씀: {path}")
        for i in range(2):
            self._wait()
            r = requests.post(BASE + path, json=body, timeout=10,
                              headers={"content-type": "application/json; charset=utf-8",
                                       "authorization": "Bearer " + self.token(), "tr_cd": tr_cd,
                                       "tr_cont": "Y" if (cont or cont_key) else "N", "tr_cont_key": cont_key or ""})
            try:
                j = r.json()
            except ValueError:
                j = {"rsp_cd": str(r.status_code), "rsp_msg": r.text[:200]}
            msg = str(j.get("rsp_msg", ""))
            if i == 0 and (r.status_code == 429 or "초과" in msg or "건수" in msg):
                time.sleep(1.0)
                continue
            if i == 0 and (r.status_code == 401 or str(j.get("rsp_cd")) == "IGW00121" or "token" in msg.lower()):   # 토큰 무효 — 파일 캐시 비우고 다시
                self._tok, self._exp = "", 0.0
                try:
                    os.remove(TOKEN_FILE)
                except OSError:
                    pass
                continue
            nk = r.headers.get("tr_cont_key", "") if r.headers.get("tr_cont") == "Y" else ""
            return j, nk
        return j, ""

    # ---------------- 자주 쓰는 것 ----------------
    def price(self, code: str) -> dict:
        return (self.tr("/stock/market-data", "t1102", {"t1102InBlock": {"shcode": code}})[0] or {}).get("t1102OutBlock") or {}

    def hoga(self, code: str) -> dict:
        return (self.tr("/stock/market-data", "t1101", {"t1101InBlock": {"shcode": code}})[0] or {}).get("t1101OutBlock") or {}

    def rise_top(self, exch: str = "U", pages: int = 12) -> list:
        """t1441 등락률 상위(50개씩, idx로 다음 장) — exch U 통합 · K KRX · N NXT."""
        out, idx, key = [], 0, ""
        for p in range(pages):
            j, key = self.tr("/stock/high-item", "t1441", {"t1441InBlock": {
                "gubun1": "0", "gubun2": "0", "gubun3": "0", "jc_num": 0, "sprice": 0, "eprice": 0, "volume": 0,
                "idx": idx, "jc_num2": 0, "exchgubun": exch}}, cont_key=key, cont=p > 0)
            rows = (j or {}).get("t1441OutBlock1") or []
            out += rows
            idx = ((j or {}).get("t1441OutBlock") or {}).get("idx", 0)
            if not rows or not idx:
                break
        return out


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
    ls = LSApi()
    p = ls.price(sys.argv[1] if len(sys.argv) > 1 else "005930")
    print({k: p.get(k) for k in ("hname", "price", "diff", "volume", "high", "low")})
