"""
seed_ladder.py — 시드 계단: 총액이 100만 단위로 '터치'하면 종목당 금액을 키움 (2026-12-05, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-05): "디봇은 500만까지 시드 늘리고 넘으면 넘은 만큼 빼고, 에스봇은 6종목 200만씩 1200만 넘으면 빼는 걸로.
100만 단위로 터치하면 늘리자 — 언제 늘어날지는 알 수 없지만."
  · 매 거래일 한 번 계좌 총액(주식 평가 + 주문가능 현금) 계산
  · 총액이 지금 계단보다 위의 100만 단위에 닿으면 계단 한 칸 이상 올림(내려가진 않음 = '터치' 기준)
  · 종목당 금액 = (계단 - 따로 떼는 몫) ÷ 슬롯 수, 5만 단위 내림, 지금 금액보다 작아지지 않게, 목표 계단에서 멈춤
      daybot: 계단 400만~500만, 자사주 엔진 50만 떼고 스윙 3슬롯 → 115만 … 150만
      sbot  : 계단 600만~1200만, 6슬롯 → 120만(대장 11-24 지정, 그 밑으론 안 내림) … 200만
  · 총액이 목표(500만·1200만)를 넘으면 하루 한 번 "넘은 만큼 출금" 알림(출금은 대장이)
"""
import datetime

STEP = 1_000_000
UNIT = 50_000
RULES = {
    "daybot": dict(base_level=4_000_000, cap_level=5_000_000, reserve=500_000, slots=3, base_amt=1_150_000),   # ★ 12-19 자사주 100만으로 올렸지만 계단 몫(reserve)은 50만 그대로 — 바꾸면 앞으로 스윙 금액이 줄어 대장 확인 뒤
    "sbot":   dict(base_level=6_000_000, cap_level=12_000_000, reserve=0, slots=6, base_amt=1_200_000),
}
CHECK_FROM = "0830"


def _floor(x, unit):
    return int(x) // unit * unit


def next_level(bot: str, total: float, prev_level: int = 0) -> int:
    r = RULES[bot]
    touched = min(r["cap_level"], _floor(total, STEP))
    return max(prev_level or r["base_level"], r["base_level"], touched)


def slot_amount(bot: str, level: int) -> int:
    r = RULES[bot]
    lv = min(max(level, r["base_level"]), r["cap_level"])
    return max(r["base_amt"], _floor((lv - r["reserve"]) / r["slots"], UNIT))


def account_total(api) -> float:
    """주식 평가(현재가 × 수량) + 주문가능 현금(정산 대기 포함). 하나라도 못 구하면 None(이번엔 안 바꿈)."""
    try:
        pos = api.get_current_positions(force=True)
        if pos is None:
            return None
        ev = 0.0
        for code, p in pos.items():
            px = float((api.get_market_data(code) or {}).get("stck_prpr") or 0)
            if px <= 0:
                return None
            ev += px * float(p.get("qty") or 0)
        cash = api.get_psbl_order_cash("005930")
        if cash is None or cash < 0:
            return None
        return ev + cash
    except Exception:
        return None


def daily_check(bot: str, api, state: dict, today: str = None, now_hhmm: str = None) -> dict:
    """하루 한 번(08:30 이후). → {"total", "level", "amount", "raised": bool, "over": 출금할 금액(0=없음), "updates": 상태에 쓸 값}
    이미 오늘 했거나 아직 이르면 None."""
    today = today or datetime.date.today().isoformat()
    now_hhmm = now_hhmm or datetime.datetime.now().strftime("%H%M")
    if state.get("seed_checked") == today or now_hhmm < CHECK_FROM:
        return None
    prev = int(state.get("seed_level") or 0)
    total = account_total(api)
    if total is None:
        return {"total": None, "level": prev or RULES[bot]["base_level"], "amount": slot_amount(bot, prev),
                "raised": False, "over": 0, "updates": {}}          # 오늘은 다시 시도(checked 안 씀)
    lv = next_level(bot, total, prev)
    cap = RULES[bot]["cap_level"]
    return {"total": total, "level": lv, "amount": slot_amount(bot, lv),
            "raised": bool(prev) and lv > prev, "over": max(0, int(total - cap)),
            "updates": {"seed_checked": today, "seed_level": lv, "seed_total": int(total)}}


def status_line(bot: str, state: dict) -> str:
    """저녁 성적표용 한 줄."""
    total, lv = state.get("seed_total"), state.get("seed_level") or RULES[bot]["base_level"]
    cap = RULES[bot]["cap_level"]
    if not total:
        return ""
    gap = cap - total
    tail = f"목표 {cap // 10000:,}만까지 {gap // 10000:+,}만" if gap > 0 else f"🎯 목표 넘음 — 출금 {(-gap) // 10000:,}만"
    return (f"{bot} 총액 {total // 10000:,}만 · 계단 {lv // 10000:,}만(종목당 {slot_amount(bot, lv) // 10000:,}만) · {tail}"
            .replace("+", ""))
