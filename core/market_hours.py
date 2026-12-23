"""
market_hours.py — 개장·마감 시각이 평소와 다른 날(수능일 등) 달력 (2026-11-19, 대장 "수능이라 4시30분까지인데 리나는 3시20분까지로 생각")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
한국 증시는 보통 09:00~15:30인데, 수능일엔 1시간 늦게(10:00~16:30), 새해 첫 거래일엔 10:00에 열리는 등 시각이 바뀌는 날이 있음.
봇·리나 곳곳에 "0900"·"1520" 같은 시각이 박혀 있어서 그런 날엔 장이 열려 있는데 매수를 거절하거나, 장 열리기 전에 움직였음.
→ 그런 날만 여기 적어 두고, 시각을 쓰는 곳은 shifted("0900") 처럼 감싸서 그날 맞게 밀어 씀.
날짜는 거래소(KRX) 공지가 나오면 추가(수능일은 보통 11월 셋째 목요일 근처, 해마다 교육부 발표).
"""
import datetime

# 날짜: (개장 지연 분, 마감 지연 분, 이유)
SPECIAL_DAYS = {
    "2026-11-19": (60, 60, "수능일 10:00~16:30"),
    "2027-01-04": (60, 0, "새해 첫 거래일 10:00 개장"),
}


def shift_for(day: str = None) -> tuple:
    """(개장 지연 분, 마감 지연 분, 이유) — 평소엔 (0, 0, "")."""
    day = day or datetime.date.today().isoformat()
    return SPECIAL_DAYS.get(day, (0, 0, ""))


def _add(hhmm: str, minutes: int) -> str:
    h, m = int(hhmm[:2]), int(hhmm[2:4])
    t = h * 60 + m + minutes
    return f"{t // 60:02d}{t % 60:02d}"


def shifted(hhmm: str, day: str = None, edge: str = "auto") -> str:
    """평소 기준 시각 'HHMM'을 그날에 맞게 민 값. edge='open'이면 개장 지연만, 'close'면 마감 지연만,
    'auto'면 12시 전 시각은 개장 쪽, 12시 이후는 마감 쪽 지연을 적용(장중 시각 대부분은 이걸로 맞음)."""
    o, c, _ = shift_for(day)
    if edge == "open" or (edge == "auto" and hhmm < "1200"):
        return _add(hhmm, o) if o else hhmm
    return _add(hhmm, c) if c else hhmm


def note(day: str = None) -> str:
    o, c, why = shift_for(day)
    return why


def offhours_loss_block(hhmm: str, entry: float, price: float, reason: str = "") -> bool:
    """★ 12-23 대장 "프리장과 애프터장은 익절만 하는 걸로 하자"(로보티즈 12-22 19:44 sbot 애프터장 -10% 손절 계기) —
    장외(08:00~09:00 프리장 · 15:30~ 애프터장)에 평단 아래 가격으로 파는 자동 매도면 True(=막음). 손절은 정규장에서만.
    대장이 직접 낸 즉시매도('즉시매도' 사유)는 막지 않음. 평단·가격을 모르면 막지 않음."""
    if "즉시매도" in (reason or ""):
        return False
    # ★ 12-23 아라 #24②: 수능일처럼 개장·마감이 밀리는 날은 그만큼(shifted)
    if not ("0800" <= hhmm < shifted("0900") or hhmm >= shifted("1530")):
        return False
    # ★ 12-23 아라 #24①: 평단과 딱 같은 값이면 장외 지정가(-2·-3호가)로 미세 손실 체결 → 평단 +0.5% 위에서만 판다
    return bool(entry and price and float(price) < float(entry) * (1 + OFFHOURS_MIN_PROFIT / 100))


OFFHOURS_MIN_PROFIT = 0.5
