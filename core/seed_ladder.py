"""
seed_ladder.py — 시드에 맞춘 종목당 금액 (2026-12-05 처음 · ★ 2026-12-25 매수 터널 규칙으로 바꿈, 대장 12-23·24)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
★ 12-24 대장(매수 터널 슬롯): 데이봇 5칸(자사주 1칸 포함)·sbot 6칸(저PBR 1칸 포함) — 종목당 금액 = 시드 ÷ 칸 수를
  데이봇 5만·sbot 10만 단위로 내림, **올라갈 때도 내려갈 때도 바로**(아라 안 — 예전 '100만 터치하면 올리고 안 내림'은 없앰).
  예: 데이봇 400만 → 80만 · 425만 → 85만 · 395만 → 75만 / sbot 600만 → 100만 · 660만 → 110만.
  내림 자투리는 잉여 현금 → 잉여 50만↑·날씨 보통·공격이면 칸 +1(core/buy_tunnel.slot_check).
  · 매 거래일 한 번(08:30~) 계좌 총액(주식 평가 + 주문가능 현금) 계산
  · 총액이 목표(500만·1200만)를 넘으면 하루 한 번 "넘은 만큼 출금" 알림(출금은 대장이) — 그대로
"""
import datetime

UNIT = 50_000
RULES = {   # ★ 12-25 슬롯 수·단위는 core/buy_tunnel.SLOTS와 같게(한 곳에서 바꾸면 둘 다)
    "daybot": dict(base_level=4_000_000, cap_level=5_000_000, slots=5, unit=50_000, base_amt=800_000),
    "sbot":   dict(base_level=6_000_000, cap_level=12_000_000, slots=6, unit=100_000, base_amt=1_000_000),
}
CHECK_FROM = "0830"


def _floor(x, unit):
    return int(x) // unit * unit


def next_level(bot: str, total: float, prev_level: int = 0) -> int:
    """★ 12-25 '계단' = 그날 총액 그대로(올라가기만 하던 터치 없앰). 총액을 모르면 지난 값."""
    if total and total > 0:
        return int(total)
    return int(prev_level or RULES[bot]["base_level"])


def slot_amount(bot: str, level: int) -> int:
    """종목당 금액 = 총액 ÷ 칸 수, 단위 내림(양방향). 총액을 모르면 기본 금액."""
    r = RULES[bot]
    if not level or level <= 0:
        return r["base_amt"]
    return int(level // r["slots"]) // r["unit"] * r["unit"]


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
    a_new, a_old = slot_amount(bot, lv), slot_amount(bot, prev)
    return {"total": total, "level": lv, "amount": a_new,
            "raised": bool(prev) and a_new > a_old, "lowered": bool(prev) and a_new < a_old,
            "over": max(0, int(total - cap)),
            "updates": {"seed_checked": today, "seed_level": lv, "seed_total": int(total)}}


def status_line(bot: str, state: dict) -> str:
    """저녁 성적표용 한 줄."""
    total, lv = state.get("seed_total"), state.get("seed_level") or RULES[bot]["base_level"]
    cap = RULES[bot]["cap_level"]
    if not total:
        return ""
    gap = cap - total
    tail = f"목표 {cap // 10000:,}만까지 {gap // 10000:+,}만" if gap > 0 else f"🎯 목표 넘음 — 출금 {(-gap) // 10000:,}만"
    return (f"{bot} 총액 {total // 10000:,}만 · 종목당 {slot_amount(bot, lv) // 10000:,}만({RULES[bot]['slots']}칸) · {tail}"
            .replace("+", ""))
