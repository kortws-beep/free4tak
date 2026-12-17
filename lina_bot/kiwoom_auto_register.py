"""
kiwoom_auto_register.py — 매일 아침 08:00 키움 잔고 중 평단 -10% 안으로 들어온 미등록 종목을 리나에 자동 등록 (2026-12-01, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-01): "매일 아침 08시에 키움 체크해서 -10% 이내로 들어오는 종목은 리나에 자동등록 할 수 있니?"
(10-28 예약 SCENARIOS 7-5 착수 · 계기: 비나텍이 리나 미등록이라 +16%에 손으로 팔았는데 더 감 — 11-30·12-01 '리나에 맡기기' 교훈)
  · 키움 계좌만(한투는 봇들 몫) · 수량은 전량 · 평단은 키움 잔고 매입가 · 해제는 팔 때 자동(지금처럼)
  · 깊은 이무기(-10%보다 아래)는 등록 안 함 — 대장 "올라오면 속 아파"
  · 이미 등록된 종목·제외 목록(EXCLUDE)·ETF는 건너뜀
  · 등록은 리나 `등록 종목 K`와 같은 함수(일반 규칙 +3% 추적·+5% 30% 익절·트레일링, -15% 손절선 알림)
가격 기준: 08:00엔 장 전이라 전날 종가(NXT 프리장 값 있으면 그 값).
"""
import json
import re
import urllib.request

PCT_IN = None     # ★ 12-17 대장 "가지고 있는 종목 전체를 등록하고 빠지면 빼라"(저녁 키움 이력도 자동으로 가져갈 거라 목록을 잔고와 똑같이)
                  #   — 예전 -10.0(12-01 '깊은 이무기는 올라오면 속 아파')은 풂. 깊은 종목은 리나가 지금가 -10%에 알림선(알림만, manual_autosell.stop_line)
# ★ 12-17 대장 "리나가 5분에 1번씩 키움을 둘러보고 빠진 거 등록, 없어진 거 해제" — 등록도 5분마다(08:00~20:00, NXT 애프터까지)
#   (해제는 원래 리나등록 추적이 3분마다 잔고에서 2번 연속 없으면 함)
EVERY_MIN = 5
WINDOW = ("0800", "2000")


def due(hhmm: str, last: str, now_min: int, last_min: int) -> bool:
    """5분 주기 판단 — 창(08:00~20:00) 안이고 지난번보다 EVERY_MIN분 이상 지났으면 True. last='' 이면 처음."""
    if not (WINDOW[0] <= hhmm < WINDOW[1]):
        return False
    return not last or now_min - last_min >= EVERY_MIN
# 대장이 빼라는 종목 코드 — 리나 규칙(+5% 30% 익절) 대신 대장이 직접 관리하는 종목
EXCLUDE = {
    "456010",   # 아이씨티케이 — 12-04 대장 "양자는 계속 관심, 50%만 들어감 → 더 빠지면 50% 추가, 수익 크면 팔고 다음"
}
FUND = re.compile(r"^(KODEX|TIGER|RISE|ACE|SOL|PLUS|KBSTAR|HANARO|KOSEF|ARIRANG)\b|레버리지|인버스|ETN")


def price_now(code: str) -> float:
    """프리장 NXT 값 있으면 그걸, 없으면 마지막 체결가(장 전이면 전날 종가). 실패 0."""
    try:
        d = json.load(urllib.request.urlopen(f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code}", timeout=5))["datas"][0]
        o = d.get("overMarketPriceInfo") or {}
        p = o.get("overPrice") if o.get("tradingSessionType") == "PRE_MARKET" else None
        return float(str(p or d["closePrice"]).replace(",", ""))
    except Exception:
        return 0.0


def pick(holdings: dict, registered: set, price=price_now, exclude: set = None) -> list:
    """[(code, name, avg, qty, px, pct)] — 미등록 키움 보유 종목(★ 12-17부터 깊이 상관없이 전부, PCT_IN=None). ETF·제외 목록·0주는 뺌."""
    exclude = EXCLUDE if exclude is None else exclude
    out = []
    for code, h in holdings.items():
        qty, avg, name = int(h.get("qty") or 0), float(h.get("avg") or 0), (h.get("name") or "").lstrip("*").strip()
        if not qty or avg <= 0 or code in registered or code in exclude or FUND.search(name):
            continue
        px = price(code)
        if px <= 0:
            continue
        pct = (px / avg - 1) * 100
        if PCT_IN is None or pct >= PCT_IN:
            out.append((code, name, round(avg), qty, px, pct))
    return sorted(out, key=lambda x: -x[5])


# ★ 12-18 대장 "리나 해제와 동시에 보유 점검(평가) 정리도 — 안 그럼 계속 쌓이기만 해"
#   어디서 팔든(HTS·리나 자동 익절/손절·대시보드) 키움 보유에서 빠진 종목은 평가 목록(holdings_review)에서 자동 [정리].
#   잔고 조회가 한 번 덜 오는 경우를 막으려고 2번 연속(5분 간격) 없을 때만 — 리나 해제(3분×2번)와 같은 방식.
MISS_TO_DONE = 2


def sold_reviews(open_codes: set, holdings: dict, misses: dict) -> list:
    """평가 목록에 있는데 키움 보유(수량>0)에 없는 종목 → misses 누적, MISS_TO_DONE번 이어지면 정리 대상 코드 목록.
    misses는 호출하는 쪽이 들고 있는 {code: 연속 횟수} — 다시 보이면 지움."""
    held = {c for c, h in (holdings or {}).items() if int((h or {}).get("qty") or 0) > 0}
    out = []
    for c in list(misses):
        if c in held or c not in open_codes:
            misses.pop(c, None)
    for c in open_codes:
        if c in held:
            continue
        misses[c] = misses.get(c, 0) + 1
        if misses[c] >= MISS_TO_DONE:
            out.append(c)
            misses.pop(c, None)
    return sorted(out)
