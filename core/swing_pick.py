"""
swing_pick.py — 새 daybot '단기 스윙 엔진': 고무공·반도체·반작용 후보 → 리나 일반 규칙으로 최대 7거래일 (2026-12-03, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-03 밤): "봇으로 당일 단타는 순간 종합 판단이 어려워 — daybot은 단기 스윙 기준으로 가면서 !고무공·!반도체·!반작용을
적극 활용. 보유 기간은 백테스터로, 수익이든 손절이든 리나 등록 종목과 같이. 너무 난립하면 문제. 반작용은 대칭점이라
1개 슬롯은 확보. 오늘 마무리하고 지금 들고 있는 슬롯이 비면 채워지게."
  · 후보: 리나가 06:00에 만든 오늘의 후보(intelligence/morning_picks.json, 전날 종가 기준)
      - 반작용 전용 1슬롯: counter.good 순서대로
      - 나머지 슬롯: 국면 50%↑면 고무공 먼저 → 반도체, 그 밑이면 반도체 먼저 → 고무공(backtest/daybot_swing_sources.py:
        고무공은 국면 50%↑ +2.0%, 반도체는 35~50% +2.7%)
  · 매수: 09:01~10:00(백테스트는 다음 날 시가 매수 — 늦게 사면 검증과 달라져서 오전만), 하루 처음 정한 후보만
  · 매도 = 리나 일반 규칙(lina_bot/manual_autosell과 같은 숫자): +3% 닿으면 추적 시작 → 그 전 고점 -4%면 전량 /
      +5%에 30% 익절 → 나머지 고점 -3% · 손절 -15%(봇은 실제 매도) · 산 날 포함 7거래일째 15:10 넘으면 정리
  · 백테스트(2025-06~): 최대 7일 · 비용 0.25% 뺀 평균 반도체 +1.36% · 고무공 +1.11% · 반작용 +0.04%(국면 50%↑ +1.30%)
"""
import json
import os

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PICKS = os.path.join(_BASE, "intelligence", "morning_picks.json")
TAG = "swing"
SRC_LABEL = {"rubber": "고무공", "semi": "반도체", "counter": "반작용"}
SLOTS = 3                 # 스윙 슬롯(자사주 엔진 1슬롯은 따로) — 그중 반작용 1 고정
COUNTER_SLOTS = 1
DOWN_MAIN_SLOTS = 1       # ★ 12-05 대장: 하락장은 고무공·반도체 1 + 반작용 1 = 2종목만(금액은 날씨로)
BUY_FROM, BUY_UNTIL = "0901", "1000"
START_PCT, TRAIL1_PCT, TP1_PCT, TP1_RATIO, TRAIL2_PCT = 3.0, 4.0, 5.0, 0.30, 3.0
STOP_PCT = 15.0
BEAR_TURN_STOP_PCT = 10.0   # ★ 12-19 안건 9(대장 전체 OK): 하락장(<35%) 전환일에만 손절 -15 → -10(07-28·10-12 하락장 진입 뒤 버티기 대형 손절)
HOLD_DAYS = 7
CLOSE_AT = "1510"
STRONG_REGIME = 50.0
RUBBER_DEEP_CUT = -40.0   # ★ 12-25 2차 ⑤-나①(대장 OK): 1개월 고점 대비 -40%↓ 고무공은 안 삼(아라 2년 검증 — 손절 22%·평균 +0.14%, -15~-25%는 손절 8%·+0.78%)


def load_picks(today: str, path: str = PICKS) -> dict:
    """오늘 06:00 후보 — 오늘 것 아니면 {}."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return {}
    return d if d.get("date") == today else {}


def candidates(picks: dict, regime) -> tuple:
    """→ (주 슬롯 후보, 반작용 후보) 각각 [(code, name, src)] 순서대로."""
    def lst(key):
        if key == "rubber":
            rows = [r for r in (picks.get("rubber") or []) if r.get("dd1m") is None or r["dd1m"] > RUBBER_DEEP_CUT]
        else:
            rows = (picks.get(key) or {}).get("good") or []
        return [(r.get("code"), r.get("name"), key) for r in rows if r.get("code")]
    order = ("rubber", "semi") if (regime is not None and regime >= STRONG_REGIME) else ("semi", "rubber")
    main, seen = [], set()
    for k in order:
        for c in lst(k):
            if c[0] not in seen:
                seen.add(c[0])
                main.append(c)
    return main, lst("counter")


def free_slots(positions: dict, other_tags: set) -> tuple:
    """(주 슬롯 빈자리, 반작용 빈자리) — 자사주 엔진 등 전용 슬롯 종목(other_tags)은 빼고, 옛 엔진 종목은 스윙 슬롯을 차지한 걸로 셈
    (대장 "지금 들고 있는 슬롯이 비면 채워지게")."""
    held = [p for p in positions.values() if p.get("buy_tag") not in other_tags]
    counter = sum(1 for p in held if p.get("buy_tag") == TAG and p.get("swing_src") == "counter")
    free = max(0, SLOTS - len(held))
    c_free = max(0, COUNTER_SLOTS - counter)
    c_take = min(c_free, free)
    return free - c_take if c_free else free, c_take


def exit_action(pos: dict, rate: float, current: float, hhmm: str, stop_pct: float = None) -> dict:
    """한 번 가격 반영 → {"type": none|start|partial|sell, "reason"} — 리나 일반 규칙 + 손절 + 기한. pos의 peak_price를 갱신.
    stop_pct: ★ 12-19 하락장 전환일엔 BEAR_TURN_STOP_PCT(-10%)로 좁혀 부름."""
    stop = STOP_PCT if stop_pct is None else stop_pct
    if rate <= -stop:
        return {"type": "sell", "reason": f"스윙손절({rate:.2f}%" + (", 하락장 전환일 -10%" if stop < STOP_PCT else "") + ")"}
    if pos.get("held_trading_days", 0) >= HOLD_DAYS - 1 and hhmm >= CLOSE_AT:
        return {"type": "sell", "reason": f"스윙기한정리({HOLD_DAYS}거래일, {rate:+.2f}%)"}
    if pos.get("peak_price") is None:
        if rate >= START_PCT:
            pos["peak_price"] = current
            if rate >= TP1_PCT and not pos.get("partial_done"):
                return {"type": "partial", "reason": f"스윙익절30%({rate:+.2f}%)"}
            return {"type": "start", "reason": f"+{rate:.2f}% — 추적 시작"}
        return {"type": "none"}
    if current > pos["peak_price"]:
        pos["peak_price"] = current
    peak = pos["peak_price"]
    if not pos.get("partial_done"):
        if rate >= TP1_PCT:
            return {"type": "partial", "reason": f"스윙익절30%({rate:+.2f}%)"}
        if current <= peak * (1 - TRAIL1_PCT / 100):
            return {"type": "sell", "reason": f"스윙트레일링(고점 {peak:,.0f} -{TRAIL1_PCT:g}%, {rate:+.2f}%)"}
    elif current <= peak * (1 - TRAIL2_PCT / 100):
        return {"type": "sell", "reason": f"스윙최종익절(고점 {peak:,.0f} -{TRAIL2_PCT:g}%, {rate:+.2f}%)"}
    return {"type": "none"}
