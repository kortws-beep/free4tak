"""
buy_tunnel.py — 매수 터널: 봇이 '사려는 순간' 한 번 더 거르는 관문 (2026-12-25, 대장 설계 · 누리 초안 · 아라 검토, 12-28 실전)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장 12-23 회의실 "매수 터널" — ①아침 날씨 → ②슬롯 → ③엔진이 종목 캐치 → [터널 입구: 고려 1~7] → 즉시 매수 / 당일 대기 / skip.
"넓게 시작해 실전에서 조여 가자" → 확실히 나쁜 것만 막고(skip), 애매한 건 기다리거나 기록만. 모든 판정은 buy_tunnel.db에 남겨
1달 뒤(01-28쯤) 숫자로 조인다. 설계서: 다운로드/아라/2026-12-23_누리_매수터널_설계초안.md (v0.3)

  관문(skip — 그날 다시 안 봄)
    · 정규장(09:00~15:20)만 — 프리·애프터는 익절만(대장)
    · 아침 날씨 쉼: 자사주 칸(데이봇) 말고는 '공격' 분야 종목 1칸만(대장 "계속 쉬면 검증 못 해")
    · 칸 수: 데이봇 5칸(자사주 1칸 포함)·sbot 6칸(저PBR 1칸 포함) + 잉여 현금 50만↑·날씨 보통·공격이면 +1칸
    · 고가주: 1주가 종목당 금액보다 비싸면 2주 값이 시드 20% 이하일 때만 1주
    · 7-c 손실·본절로 판 지 30일 안 · 7-b 그날·다음 거래일 물량 일정(추가상장·보호예수 해제·CB 전환·감자)
    · 7-a 두 봇 합쳐 같은 분야 2종목(관심그룹 '대분류_소분류'의 대분류 — 반도체 전·후공정·소재는 한 분야)
    · 4-a 과열: 사려는 값이 전일 종가 +5% 이상(아라 B3 — 누리·아라 교차 검증 5~12월 -417만 → -217만)
    · ★ 01-01 4-b 과열(전날 종가): 20일선 이격 +15%↑ · 5일 +20%↑ · 전날 회전율 10%↑ (아라 #53 VBT 8년 + sbot 108건 — 자사주 예외) · 5일 +15~20%는 꼬리표만
  대기(조건 풀리면 그때 현재가로 — 가격 지정가 아님: 아라 '역선택 함정') · 15:20 지나면 skip
    · 09:00~09:10 · 장중 날씨 쉼(자사주 예외) · 코스피200·코스닥150·나스닥 선물 10분 등락 셋 다 -
    · 잔량비(매도÷매수 잔량) < 1.0 — 30분 기다려도 그대로면 통과하고 hoga_timeout 기록(아라)
    · 그날 누적 거래량 10만 주 미만
  점수(기록만 — 1달 뒤 어느 걸 관문으로 올릴지): 위치(5·20·60일선·20일 고점 대비·5일 등락·전일 급등) · 분야 날씨 ·
    시장(코스피/코스닥) · 위험 예산 비중(ATR) · 키움 5일 외인·기관 · 화면 카드 추천 · 잔량비 값 · 전일 거래량
안전: 자료를 못 읽으면 막지 않고 통과 + 기록(fail-open, 아라) · 스위치 .env BUY_TUNNEL=on(기본)/log(판정만 기록, 매수는 옛 방식)/off
"""
import datetime
import json
import os
import re
import sqlite3
import time

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(_BASE, "intelligence", "buy_tunnel.db")
GROUPS = os.path.join(_BASE, "intelligence", "kr_heatmap_groups.json")
MW_DB = os.path.join(_BASE, "intelligence", "money_weather.db")
TICKS_DB = os.path.join(_BASE, "intelligence", "us_intraday.db")
TRADES_DB = os.path.join(_BASE, "master_trades.db")
DAILY_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
FLOW_DB = os.path.join(_BASE, "intelligence", "kiwoom_flow.db")
CARDS_DB = os.path.join(_BASE, "intelligence", "mk_cards.db")

# ── 숫자는 여기 한 곳(아라가 1달 뒤 조일 곳) ─────────────────────────
SLOTS = {"daybot": {"slots": 5, "unit": 50_000, "reserved": {"buyback": 1}},     # 칸 수·단위는 seed_ladder.RULES와 같게
         "sbot": {"slots": 6, "unit": 100_000, "reserved": {"lowpbr": 1}}}
EXTRA_MIN_CASH = 500_000          # 잉여 칸: 다 쓰고도 이만큼 현금이 남으면 +1칸(보통·공격만)
HIGH_PRICE_SEED_PCT = 20.0        # 고가주: 2주 값이 시드의 이 % 이하일 때만 1주
REBUY_DAYS = 30                   # 7-c
BREAKEVEN_PCT = 0.3               # 7-c '본절' = 수익률 이 % 이하
SECTOR_MAX = 2                    # 7-a
OVERHEAT_PCT = 5.0                # 4-a
# ★ 2027-01-01 4-b 과열(전날 종가 기준) — 대장 "과열 종목 들어가면 안 됨, sbot이 가끔 산다" · 아라 #53 VBT 8년·3년 + sbot 실제 108건:
#   20일선 이격 +15%↑ 17건 평균 -11.0%(나머지 -0.4%) · 5일 +20%↑ 6건 -7.1% · 전날 회전율 10%↑ 2건 -18.1% → 그날 skip(자사주 예외)
OVERHEAT_MA20_PCT = 15.0
OVERHEAT_RET5_PCT = 20.0
OVERHEAT_TURNOVER_PCT = 10.0
OVERHEAT_WATCH_RET5 = 15.0        # 5일 +15~20% = 막지 않고 '과열 주의' 꼬리표만(1-28 눌림 대기 vs skip 비교)
MCAP_DB = os.path.join(_BASE, "intelligence", "low_pbr_watch.db")
RUBBER_GAP_PCT = 2.0              # ★ 12-25 2차 ⑤-나②(대장 OK): 고무공은 전일 대비 +2%↑면 눌림 대기(아라 2년 검증 — 갭상승 +2~5% 날 +0.48% vs 갭하락 +1.98%)
OPEN_WAIT_END = "0910"            # 고려1
TRI_MIN = 10                      # 고려3 몇 분 등락
TRI_STALE_MIN = 25                # 고려3 이보다 오래된 값이면 '없음'(fail-open) — 야후 나스닥 선물은 약 10분 늦음
HOGA_MIN = 1.0                    # 고려6
HOGA_WAIT_MIN = 30
MIN_VOL = 100_000                 # 7-d
WAIT_END = "1520"
SESSION = ("0900", "1520")
VOL_WORDS = ("추가상장", "보호예수", "의무보유", "CB전환", "변경상장", "감자", "BW")
NOT_SECTOR = {"new", "isee5", "SUB", "sub"}


def mode() -> str:
    m = os.getenv("BUY_TUNNEL", "on").strip().lower()
    return m if m in ("on", "log", "off") else "on"


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)


# ══ ② 슬롯·금액 ═══════════════════════════════════════════════════
def slot_amount(bot: str, seed: float) -> int:
    """종목당 금액 = 시드 ÷ 칸 수, 데이봇 5만·sbot 10만 단위 내림 — 올라갈 때도 내려갈 때도 바로(대장 12-24, 아라 안).
    계산은 seed_ladder.slot_amount 한 곳(시드를 모르면 기본 80만·100만)."""
    import seed_ladder
    return seed_ladder.slot_amount(bot, int(seed or 0))


def slot_check(bot: str, engine: str, positions: dict, weather: str, psbl_cash: float, active_reserved=None) -> tuple:
    """→ (통과?, 이유, 칸 정보). positions = {code: {"engine": ...}} (대기 중 주문 포함해서 넘김).
    예약 칸(데이봇 자사주·sbot 저PBR)은 그 엔진만, 나머지 엔진은 '칸 수 - 켜진 예약 칸' 안에서 경쟁.
    잉여 칸은 기본 칸이 다 찼고 현금 50만↑·날씨 보통·공격(또는 날씨 없음)일 때 +1."""
    r = SLOTS[bot]
    active = set(r["reserved"]) if active_reserved is None else set(active_reserved)
    reserved = {k: v for k, v in r["reserved"].items() if k in active}
    total = len(positions)
    by_engine = {}
    for p in positions.values():
        e = (p or {}).get("engine") or ""
        by_engine[e] = by_engine.get(e, 0) + 1
    extra = 1 if (total >= r["slots"] and psbl_cash >= EXTRA_MIN_CASH and weather in ("보통", "공격", "")) else 0
    info = {"slots": r["slots"], "extra": extra, "held": total}
    if total >= r["slots"] + extra:
        return False, f"칸 다 참({total}/{r['slots'] + extra})", info
    if engine in reserved:
        if by_engine.get(engine, 0) >= reserved[engine]:
            return False, f"{engine} 전용 칸 참", info
        return True, "", info
    general_cap = r["slots"] - sum(reserved.values()) + extra
    general = total - sum(by_engine.get(k, 0) for k in reserved)
    info["general"] = f"{general}/{general_cap}"
    if general >= general_cap:
        return False, f"일반 칸 참({general}/{general_cap})", info
    return True, "", info


def high_price_check(price: float, amount: int, seed: float) -> tuple:
    """→ (살 금액 또는 0, 이유). 1주가 종목당 금액보다 비싸면: 2주 값 ≤ 시드 20%이면 1주 값, 아니면 skip."""
    if price <= 0 or amount <= 0:
        return amount, ""
    if price <= amount:
        return amount, ""
    if seed and price * 2 <= seed * HIGH_PRICE_SEED_PCT / 100:
        return int(price * 1.01) + 1, "고가주 1주"
    return 0, f"고가주(2주 {price * 2 / 10000:,.0f}만 > 시드 {HIGH_PRICE_SEED_PCT:g}%)"


# ══ 분야(7-a) ══════════════════════════════════════════════════════
_GROUP_CACHE = {"t": 0, "map": {}}


def sector_map(path: str = None) -> dict:
    """{code: {"major": 대분류, "groups": [관심그룹들]}} — '반도체_HBM패키징' → 반도체, '방패_식음료' → 식음료(방패는 서로 다른 업종)."""
    path = path or GROUPS
    if path == GROUPS and time.time() - _GROUP_CACHE["t"] < 600 and _GROUP_CACHE["map"]:
        return _GROUP_CACHE["map"]
    out = {}
    try:
        g = json.load(open(path, encoding="utf-8")).get("groups") or {}
        for name, items in g.items():
            if name in NOT_SECTOR:
                continue
            parts = name.split("_")
            major = parts[1] if parts[0] == "방패" and len(parts) > 1 else parts[0]
            for it in items:
                code = it[0] if isinstance(it, (list, tuple)) else it
                o = out.setdefault(str(code), {"major": major, "groups": []})
                o["groups"].append(name)
    except Exception:
        return {}
    if path == GROUPS:
        _GROUP_CACHE.update(t=time.time(), map=out)
    return out


def sector_of(code: str, smap: dict = None) -> str:
    return ((smap if smap is not None else sector_map()).get(code) or {}).get("major", "")


def sector_count(code: str, held_codes, smap: dict = None) -> tuple:
    smap = smap if smap is not None else sector_map()
    major = sector_of(code, smap)
    if not major:
        return "", 0
    return major, sum(1 for c in held_codes if c != code and sector_of(c, smap) == major)


def attack_groups(day: str, db: str = None) -> dict:
    """그날 아침 분야 날씨 {관심그룹: (점수, 태세)} — money_weather.db sector_board."""
    try:
        c = _ro(db or MW_DB)
        rows = c.execute("SELECT grp, score, state FROM sector_board WHERE date=?", (day,)).fetchall()
        c.close()
        return {g: (s, st) for g, s, st in rows}
    except Exception:
        return {}


# ══ 7-c 재매수 · 7-b 물량 ══════════════════════════════════════════
def recent_bad_sell(code: str, today: str, db: str = None):
    """30일 안 손실·본절 매도(두 봇) → (날짜, 수익률) 또는 None."""
    try:
        c = _ro(db or TRADES_DB)
        since = (datetime.date.fromisoformat(today) - datetime.timedelta(days=REBUY_DAYS)).isoformat()
        r = c.execute("SELECT sell_time, profit_rate FROM master_trades WHERE code=? AND sell_time>=? AND sell_time IS NOT NULL "
                      "AND profit_rate<=? AND bot_type IN ('sbot','daybot') ORDER BY sell_time DESC LIMIT 1",
                      (code, since, BREAKEVEN_PCT)).fetchone()
        c.close()
        return (r[0][:10], float(r[1])) if r else None
    except Exception:
        return None


def volume_events(name: str, days: list, db: str = None) -> tuple:
    """그날·다음 거래일 물량 일정 → ([제목들], 수집됨?) — 인포스탁 스케줄이 그날 안 올라왔으면 '미수집'(아라)."""
    try:
        c = _ro(db or MW_DB)
        qs = ",".join("?" * len(days))
        rows = c.execute(f"SELECT date, title, origin FROM events WHERE date IN ({qs})", tuple(days)).fetchall()
        c.close()
    except Exception:
        return [], False
    collected = any(o == "인포스탁 스케줄" for _d, _t, o in rows)
    # ★ 아라 #30④: '삼현'이 '삼현철강 추가상장'에 걸리던 오탐 → 이름 바로 뒤가 띄어쓰기·괄호·물량 낱말이어야
    pat = re.compile(r"^" + re.escape((name or "").strip()) + r"(\s|\(|" + "|".join(VOL_WORDS) + ")") if name else None
    hits = [f"{d} {t}" for d, t, _o in rows if pat and pat.match((t or "").strip())
            and any(w in t.replace(" ", "") for w in VOL_WORDS)]
    return hits, collected


def next_trading_day(day: str) -> str:
    d = datetime.date.fromisoformat(day) + datetime.timedelta(days=1)
    while d.weekday() >= 5:                      # 주말만 건너뜀(공휴일은 그냥 다음 날로 — 넓게)
        d += datetime.timedelta(days=1)
    return d.isoformat()


# ══ 고려3 셋 다 하락 ═══════════════════════════════════════════════
def tri_returns(now: datetime.datetime, db: str = None) -> dict:
    """{'069500': %, '229200': %, 'NQ=F': %} 최근 TRI_MIN분 등락 — 값이 오래됐으면 None(fail-open)."""
    out = {}
    try:
        c = _ro(db or TICKS_DB)
        day = now.strftime("%Y-%m-%d")
        for sym in ("069500", "229200", "NQ=F"):
            rows = c.execute("SELECT ts, price, quote_ts FROM ticks WHERE sym=? AND ts LIKE ? AND price>0 ORDER BY ts",
                             (sym, day + "%")).fetchall()
            pts = []
            for ts, p, qt in rows:
                t = (qt if sym == "NQ=F" and qt else ts) or ts
                try:
                    pts.append((datetime.datetime.strptime(t[:16], "%Y-%m-%d %H:%M"), p))
                except ValueError:
                    continue
            pts.sort()
            if not pts or (now - pts[-1][0]).total_seconds() / 60 > TRI_STALE_MIN:
                out[sym] = None
                continue
            last_t, last_p = pts[-1]
            old = [p for t, p in pts if t <= last_t - datetime.timedelta(minutes=TRI_MIN)]
            out[sym] = (last_p / old[-1] - 1) * 100 if old else None
        c.close()
    except Exception:
        return {"069500": None, "229200": None, "NQ=F": None}
    return out


# ══ 점수(기록만) ═══════════════════════════════════════════════════
def position_factors(name: str, price: float, db: str = None) -> dict:
    try:
        c = _ro(db or DAILY_DB)
        rows = c.execute("SELECT date, close_price, high_price FROM kr_stock_daily_data WHERE stock_name=? AND close_price>0 "
                         "ORDER BY date DESC LIMIT 61", (name,)).fetchall()
        c.close()
    except Exception:
        return {}
    if len(rows) < 6:
        return {}
    closes = [r[1] for r in rows]
    f = {}
    for n in (5, 20, 60):
        if len(closes) >= n:
            ma = sum(closes[:n]) / n
            f[f"ma{n}_gap"] = round((price / ma - 1) * 100, 2)
    f["high20_gap"] = round((price / max(r[2] or r[1] for r in rows[:20]) - 1) * 100, 2)
    f["ret5"] = round((closes[0] / closes[5] - 1) * 100, 2) if len(closes) > 5 else None
    f["prev_day_chg"] = round((closes[0] / closes[1] - 1) * 100, 2) if len(closes) > 1 else None
    f["feat_spike_prev"] = bool(f["prev_day_chg"] is not None and f["prev_day_chg"] >= 15)
    return f


def overheat_factors(code: str, name: str, day: str, db: str = None, mcap_db: str = None) -> dict:
    """★ 2027-01-01 4-b — 전날까지 종가로: 20일선 이격(%) · 5일 상승(%) · 전날 회전율(거래대금÷주간 시총, %). 못 읽으면 {}."""
    try:
        c = _ro(db or DAILY_DB)
        rows = c.execute("SELECT date, close_price, trade_value FROM kr_stock_daily_data WHERE stock_name=? AND close_price>0 AND date<? "
                         "ORDER BY date DESC LIMIT 20", (name, day)).fetchall()
        c.close()
    except Exception:
        return {}
    if not rows:
        return {}
    # ★ 01-01 아라 사후 검토: 일봉 20개 미만이면 통째로 빠져 상장 6~19일차 신규주(과열 잦음)가 5일·회전율 검사를 건너뜀
    #   → 지표마다 필요한 만큼만(5일 = 6개 · 회전율 = 1개 · 20일선 = 20개) · 마지막 일봉이 10일↑ 묵었으면(거래정지·수집 누락) 값 안 믿고 통과
    try:
        if (datetime.date.fromisoformat(day) - datetime.date.fromisoformat(rows[0][0])).days > 10:
            return {}
    except ValueError:
        return {}
    closes = [r[1] for r in rows]
    out = {"prev_day": rows[0][0]}
    if len(closes) >= 20:
        out["prev_ma20_disp"] = round((closes[0] / (sum(closes) / 20) - 1) * 100, 2)
    if len(closes) >= 6:
        out["prev_ret5"] = round((closes[0] / closes[5] - 1) * 100, 2)
    try:
        m = _ro(mcap_db or MCAP_DB)
        r = m.execute("SELECT mcap_eok FROM mcap WHERE code=? AND week<=? ORDER BY week DESC LIMIT 1", (code, day)).fetchone()
        m.close()
        if r and r[0] and rows[0][2]:
            out["prev_turnover"] = round(float(rows[0][2]) / (float(r[0]) * 1e8) * 100, 2)
    except Exception:
        pass
    return out


def flow_factors(code: str, db: str = None) -> dict:
    try:
        c = _ro(db or FLOW_DB)
        rows = c.execute("SELECT inst, frgn FROM flow WHERE code=? ORDER BY date DESC LIMIT 5", (code,)).fetchall()
        c.close()
    except Exception:
        return {}
    if not rows:
        return {}
    return {"inst5": sum(r[0] or 0 for r in rows), "frgn5": sum(r[1] or 0 for r in rows)}


def card_today(code: str, day: str, db: str = None) -> str:
    try:
        c = _ro(db or CARDS_DB)
        r = c.execute("SELECT expert, channel FROM cards WHERE code=? AND date=? AND kind='추천' LIMIT 1", (code, day)).fetchone()
        c.close()
        return f"{r[1]} {r[0]}" if r else ""
    except Exception:
        return ""


# ══ 판정 ═══════════════════════════════════════════════════════════
def judge(bot: str, code: str, name: str, price: float, engine: str, *, now: datetime.datetime = None,
          positions: dict = None, other_codes=(), state: dict = None, psbl_cash: float = 0, seed: float = 0,
          quote: dict = None, rest_buys_today: int = 0, active_reserved=None, waited_min: float = 0,
          restricted: str = "", paths: dict = None, sub: str = "", shadow: bool = False) -> dict:
    """→ {"action": "buy"|"wait"|"skip", "why": [...], "factors": {...}, "amount": 원}
    positions = 이 봇 보유(대기 주문 포함) {code: {"engine": ...}}, other_codes = 다른 봇 보유 종목(7-a 분야 셈).
    quote = 한투 복수시세 한 종목 {"prev_close","volume","ask_rsqn","bid_rsqn","open"}(없으면 그 관문은 통과·기록).
    sub = 엔진 안 세부 출처(데이봇 스윙: rubber·semi·counter) — 고무공 갭 대기에 씀.
    shadow = ★ 12-31 그림자 판정(칸이 없어 못 사는 후보) — 칸 부족은 skip 대신 f["shadow_slot"]에 적고 나머지 관문을 끝까지 봄."""
    now = now or datetime.datetime.now()
    paths = paths or {}
    hm = now.strftime("%H%M")
    day = now.strftime("%Y-%m-%d")
    positions = positions or {}
    f = {"engine": engine, "price": price, "hhmm": hm}
    if sub:
        f["sub"] = sub
    why = []

    def out(action, reason=""):
        if reason:
            why.append(reason)
        return {"action": action, "why": why, "factors": f, "amount": f.get("amount", 0)}

    if not (SESSION[0] <= hm < SESSION[1]):
        return out("skip", "정규장만(프리·애프터는 익절만)")
    # ① 날씨
    try:
        import weather_control
        word = weather_control.today_weather(state or {}, day)
    except Exception:
        word = ""
    w = (state or {}).get("weather") or {}
    intra = (w.get("intraday") or {}) if w.get("date") == day else {}
    f["weather"], f["intraday"] = word, intra.get("level", "")
    smap = sector_map(paths.get("groups"))
    groups = (smap.get(code) or {}).get("groups", [])
    f["sector"], f["groups"] = sector_of(code, smap), groups
    board = attack_groups(day, paths.get("mw"))
    f["sector_state"] = {g: board[g][1] for g in groups if g in board}
    is_bb = engine == "buyback"
    morning_rest = word == "쉼" and intra.get("level") != "쉼"
    # ★ 대장 12-23 "하락장 1칸 = 공격 분야 하나만"(계속 쉬면 검증 못 함) — 아침 쉼, 그리고 봇이 '하락장 1칸'으로 운영 중일 때(restricted)
    if (morning_rest or restricted) and not is_bb:
        tag = "아침 쉼" if morning_rest else restricted
        attack = [g for g in groups if "공격" in (board.get(g, (0, ""))[1] or "")]
        if not attack:
            return out("skip", f"{tag} — 공격 분야 종목만")
        if morning_rest and rest_buys_today >= 1:
            return out("skip", "아침 쉼 — 공격 분야 1칸 이미 씀")
        f["rest_slot"] = attack[0]
    # ② 칸·금액
    ok, reason, info = slot_check(bot, engine, positions, word, psbl_cash, active_reserved)
    f["slot"] = info
    if not ok:
        if not shadow:
            return out("skip", reason)
        f["shadow_slot"] = reason                  # 그림자: 칸이 있었다면 어땠을지 — 나머지 관문 계속
    if not seed or seed <= 0:                      # ★ 아라 #30②: 08:30 전·조회 실패면 시드 0 → 고가주 전부 막혔음 → 기본 시드
        try:
            import seed_ladder
            seed = seed_ladder.RULES[bot]["base_level"]
            f["seed_fallback"] = True
        except Exception:
            pass
    amt = slot_amount(bot, seed)
    amt2, hp = high_price_check(price, amt, seed)
    f["amount"], f["slot_amount"] = amt2, amt
    if hp:
        f["high_price"] = hp
    if amt2 <= 0:
        return out("skip", hp)
    # 관문 7-c · 7-b · 7-a · 4-a
    bad = recent_bad_sell(code, day, paths.get("trades"))
    if bad:
        f["prev_loss_rate"] = bad[1]
        return out("skip", f"30일 안 손실·본절 매도({bad[0]} {bad[1]:+.1f}%)")
    vols, collected = volume_events(name, [day, next_trading_day(day)], paths.get("mw"))
    f["volume_event"] = vols if vols else ("없음" if collected else "미수집")
    if vols:
        return out("skip", f"물량 일정({vols[0]})")
    major, n_same = sector_count(code, list(positions) + list(other_codes), smap)
    f["sector_same"] = n_same
    if major and n_same >= SECTOR_MAX:
        return out("skip", f"같은 분야({major}) {n_same}종목")
    q = quote or {}
    prev = float(q.get("prev_close") or 0)
    if prev > 0:
        f["chg_vs_prev"] = round((price / prev - 1) * 100, 2)
        # ★ 12-25 자사주 엔진은 예외 — 공시 날 갭상승에 사는 게 원래 진입(6전 6승). 12-17~24 실제 매수 재생에서
        #   한샘(+14%, 실제 +8.1%)·메가스터디교육(+7.9%)을 막았음. B3 근거는 sbot 일반 매수 기준
        if f["chg_vs_prev"] >= OVERHEAT_PCT and not is_bb:
            return out("skip", f"과열 전일 대비 {f['chg_vs_prev']:+.1f}%")
    else:
        f["chg_vs_prev"] = None
    # ★ 2027-01-01 4-b 과열(전날 종가 기준) — 자사주 예외 · 자료 없으면 통과(fail-open, 기록)
    oh = overheat_factors(code, name, day, paths.get("daily"), paths.get("mcap"))
    f["overheat"] = oh or "미수집"
    if oh and not is_bb:
        why_oh = []
        if oh.get("prev_ma20_disp") is not None and oh["prev_ma20_disp"] >= OVERHEAT_MA20_PCT:
            why_oh.append(f"20일선 +{oh['prev_ma20_disp']:.1f}%")
        if oh.get("prev_ret5") is not None and oh["prev_ret5"] >= OVERHEAT_RET5_PCT:
            why_oh.append(f"5일 +{oh['prev_ret5']:.1f}%")
        if oh.get("prev_turnover") is not None and oh["prev_turnover"] >= OVERHEAT_TURNOVER_PCT:
            why_oh.append(f"회전율 {oh['prev_turnover']:.1f}%")
        if why_oh:
            return out("skip", "과열(전날) " + " · ".join(why_oh))
        if oh.get("prev_ret5") is not None and oh["prev_ret5"] >= OVERHEAT_WATCH_RET5:
            f["overheat_watch"] = True                 # 5일 +15~20% — 막지 않고 꼬리표만
    # 점수(기록만) — 실패해도 판정엔 영향 없음
    for fn in (lambda: position_factors(name, price, paths.get("daily")), lambda: flow_factors(code, paths.get("flow"))):
        try:
            f.update(fn() or {})
        except Exception:
            pass
    f["card_today"] = card_today(code, day, paths.get("cards"))
    f["market"] = q.get("market", "")
    # 대기 조건
    if hm < OPEN_WAIT_END:
        return out("wait", "장 시작 10분")
    if intra.get("level") == "쉼" and not is_bb:
        return out("wait", "장중 날씨 쉼")
    if sub == "rubber" and f.get("chg_vs_prev") is not None and f["chg_vs_prev"] >= RUBBER_GAP_PCT:
        return out("wait", f"고무공 전일 대비 {f['chg_vs_prev']:+.1f}% — +{RUBBER_GAP_PCT:g}% 아래 눌림 대기")
    tri = tri_returns(now, paths.get("ticks"))
    f["tri"] = {k: (round(v, 2) if v is not None else None) for k, v in tri.items()}
    if all(v is not None and v < 0 for v in tri.values()):
        return out("wait", "코스피200·코스닥150·나스닥 선물 셋 다 10분 하락")
    ask, bid = float(q.get("ask_rsqn") or 0), float(q.get("bid_rsqn") or 0)
    f["hoga_ratio"] = round(ask / bid, 2) if bid > 0 else None
    if f["hoga_ratio"] is not None and f["hoga_ratio"] < HOGA_MIN:
        if waited_min < HOGA_WAIT_MIN:
            return out("wait", f"잔량비 {f['hoga_ratio']:.2f} < {HOGA_MIN:g}")
        f["hoga_timeout"] = True
    vol = q.get("volume")
    f["volume"] = vol
    if vol is not None and float(vol) < MIN_VOL:
        return out("wait", f"거래량 {float(vol):,.0f}주 < {MIN_VOL // 10000}만")
    return out("buy")


def rest_mode(state: dict, today: str = None) -> bool:
    """봇 상태가 '날씨판이 건 아침 쉼' 멈춤인가 — 그러면 터널 켜진 날은 공격 분야 1칸(자사주는 별도)을 연다.
    대장이 건 멈춤·손실 한도 멈춤(다른 pause_reason)·장중 날씨 쉼은 아님."""
    if mode() != "on":
        return False
    today = today or datetime.date.today().isoformat()
    w = (state or {}).get("weather") or {}
    return bool(state.get("paused") and state.get("pause_reason") == "weather_rest" and w.get("date") == today
                and w.get("state") == "쉼" and (w.get("intraday") or {}).get("level") != "쉼")


def held_codes(bot: str, db: str = None) -> list:
    """다른 봇 보유 종목(7-a 분야 셈) — master_trades.db master_positions."""
    try:
        c = _ro(db or TRADES_DB)
        rows = [r[0] for r in c.execute("SELECT code FROM master_positions WHERE bot_type=?", (bot,))]
        c.close()
        return rows
    except Exception:
        return []


def quote_of(api, code: str) -> dict:
    """한투 복수시세 한 종목(통합 KRX+NXT) + 시장(코스피/코스닥) — 실패하면 {}(그 관문은 통과·기록)."""
    try:
        q = dict((api.get_multi_price([code], market="UN") or {}).get(code) or {})
    except Exception:
        q = {}
    try:
        c = _ro(DAILY_DB)
        r = c.execute("SELECT market FROM kr_stock_master WHERE code=?", (code,)).fetchone()
        c.close()
        q["market"] = r[0] if r else ""
    except Exception:
        pass
    return q


# ══ 기록 ═══════════════════════════════════════════════════════════
def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS tunnel_log (ts TEXT, day TEXT, bot TEXT, engine TEXT, code TEXT, name TEXT, price REAL, "
              "action TEXT, why TEXT, factors TEXT, amount INTEGER, mode TEXT, bought_qty INTEGER, bought_price REAL)")
    c.execute("CREATE TABLE IF NOT EXISTS wait_list (day TEXT, bot TEXT, code TEXT, name TEXT, engine TEXT, first_ts TEXT, "
              "last_ts TEXT, why TEXT, args TEXT, PRIMARY KEY(day, bot, code))")
    c.execute("CREATE TABLE IF NOT EXISTS follow (day TEXT, bot TEXT, code TEXT, action TEXT, price REAL, close0 REAL, "
              "d1 REAL, d5 REAL, d10 REAL, PRIMARY KEY(day, bot, code, action))")
    return c


def log(bot: str, res: dict, code: str, name: str, price: float, now: datetime.datetime = None, db: str = None,
        args: dict = None) -> None:
    """판정 기록 + 대기 목록 관리(wait → 넣기/고치기, buy·skip → 빼기). 같은 종목 같은 판정이 1분 안에 반복되면 로그는 한 번만."""
    now = now or datetime.datetime.now()
    day, ts = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d %H:%M:%S")
    try:
        c = _conn(db)
        last = c.execute("SELECT ts, action, why FROM tunnel_log WHERE day=? AND bot=? AND code=? ORDER BY ts DESC LIMIT 1",
                         (day, bot, code)).fetchone()
        why = " · ".join(res.get("why") or [])
        if not (last and last[1] == res["action"] and last[2] == why and ts[:16] <= (last[0] or "")[:16]):
            c.execute("INSERT INTO tunnel_log VALUES (?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL)",
                      (ts, day, bot, res["factors"].get("engine", ""), code, name, price, res["action"], why,
                       json.dumps(res["factors"], ensure_ascii=False, default=str), int(res.get("amount") or 0), mode()))
        if res["action"] == "wait":
            row = c.execute("SELECT first_ts FROM wait_list WHERE day=? AND bot=? AND code=?", (day, bot, code)).fetchone()
            c.execute("INSERT OR REPLACE INTO wait_list VALUES (?,?,?,?,?,?,?,?,?)",
                      (day, bot, code, name, res["factors"].get("engine", ""), row[0] if row else ts, ts, why,
                       json.dumps(args or {}, ensure_ascii=False, default=str)))
        else:
            c.execute("DELETE FROM wait_list WHERE day=? AND bot=? AND code=?", (day, bot, code))
        c.commit()
        c.close()
    except Exception as e:
        print(f"⚠️ [매수 터널] 기록 오류(매수엔 영향 없음): {e}")


SHADOW_SUFFIX = "_shadow"
SHADOW_REJUDGE_MIN = 10


def _shadow_state(bot: str, code: str, now: datetime.datetime, db: str = None) -> tuple:
    """→ (지금 그림자 판정할 차례?, 첫 판정 뒤 흐른 분). 정규장 밖 · 오늘 이미 판정(대기 아님) · 대기 10분 안 = 차례 아님."""
    if not (SESSION[0] <= now.strftime("%H%M") < WAIT_END):
        return False, 0.0
    try:
        c = _conn(db)
        rows = c.execute("SELECT ts, action FROM tunnel_log WHERE day=? AND bot=? AND code=? ORDER BY ts",
                         (now.strftime("%Y-%m-%d"), bot + SHADOW_SUFFIX, code)).fetchall()
        c.close()
    except Exception:
        return False, 0.0
    if rows:
        last_ts, last_act = rows[-1]
        if last_act != "wait" or (now - datetime.datetime.fromisoformat(last_ts)).total_seconds() < SHADOW_REJUDGE_MIN * 60:
            return False, 0.0
    return True, ((now - datetime.datetime.fromisoformat(rows[0][0])).total_seconds() / 60 if rows else 0.0)


def shadow_due(bot: str, code: str, now: datetime.datetime = None, db: str = None) -> bool:
    """봇이 시세·호가를 받기 전에 묻는 가벼운 확인(DB만) — 한투 호출 아끼기."""
    return _shadow_state(bot, code, now or datetime.datetime.now(), db)[0]



def shadow(bot: str, code: str, name: str, price: float, engine: str, now: datetime.datetime = None, db: str = None,
           **judge_kw):
    """★ 12-31 대장 "매수 터널이 쉬고 있어 곤란" — 칸이 없어 못 사는 후보도 판정만 기록(주문 0).
    · 봇 이름을 '<봇>_shadow'로 적음 → 대기 목록(wait_list)·대기 시간·재시도(pending)·하루 매수 수·매수 표시와 절대 안 섞임
      (wait_list에 들어가면 재시도 루프가 실제로 사니까 — 여기선 wait_list를 아예 안 씀)
    · 종목당 하루 한 번 · 다만 '대기'였던 종목은 10분 뒤 다시(실제 터널도 대기는 다시 봄, 잔량비 30분 넘김 반영)
    · 정규장 밖은 안 함 · 오류는 조용히 None(매매엔 영향 없음) → 판정 dict 또는 None"""
    now = now or datetime.datetime.now()
    key, day, ts = bot + SHADOW_SUFFIX, now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d %H:%M:%S")
    try:
        due, waited = _shadow_state(bot, code, now, db)
        if not due:
            return None
        c = _conn(db)
        judge_kw.pop("waited_min", None)
        res = judge(bot, code, name, price, engine, now=now, waited_min=waited, shadow=True, **judge_kw)
        c.execute("INSERT INTO tunnel_log VALUES (?,?,?,?,?,?,?,?,?,?,?,?,NULL,NULL)",
                  (ts, day, key, res["factors"].get("engine", ""), code, name, price, res["action"], " · ".join(res.get("why") or []),
                   json.dumps(res["factors"], ensure_ascii=False, default=str), int(res.get("amount") or 0), "shadow"))
        c.commit()
        c.close()
        return res
    except Exception as e:
        print(f"⚠️ [매수 터널] 그림자 판정 오류(매매엔 영향 없음): {e}")
        return None


def mark_bought(bot: str, code: str, qty: int, price: float, now: datetime.datetime = None, db: str = None) -> None:
    now = now or datetime.datetime.now()
    try:
        c = _conn(db)
        c.execute("UPDATE tunnel_log SET bought_qty=?, bought_price=? WHERE rowid=(SELECT rowid FROM tunnel_log WHERE day=? AND bot=? "
                  "AND code=? AND action='buy' ORDER BY ts DESC LIMIT 1)", (qty, price, now.strftime("%Y-%m-%d"), bot, code))
        c.commit()
        c.close()
    except Exception:
        pass


def waited_minutes(bot: str, code: str, now: datetime.datetime = None, db: str = None) -> float:
    now = now or datetime.datetime.now()
    try:
        c = _conn(db)
        r = c.execute("SELECT first_ts FROM wait_list WHERE day=? AND bot=? AND code=?", (now.strftime("%Y-%m-%d"), bot, code)).fetchone()
        c.close()
        return (now - datetime.datetime.fromisoformat(r[0])).total_seconds() / 60 if r else 0.0
    except Exception:
        return 0.0


def pending(bot: str, now: datetime.datetime = None, db: str = None) -> list:
    """오늘 대기 중 [{code, name, engine, args, first_ts}] — 15:20 지나면 전부 skip으로 닫고 []."""
    now = now or datetime.datetime.now()
    day = now.strftime("%Y-%m-%d")
    try:
        c = _conn(db)
        rows = c.execute("SELECT code, name, engine, args, first_ts, why FROM wait_list WHERE day=? AND bot=?", (day, bot)).fetchall()
        if now.strftime("%H%M") >= WAIT_END and rows:
            ts = now.strftime("%Y-%m-%d %H:%M:%S")
            for code, name, engine, _a, _f, why in rows:
                c.execute("INSERT INTO tunnel_log VALUES (?,?,?,?,?,?,NULL,'skip',?,'{}',0,?,NULL,NULL)",
                          (ts, day, bot, engine, code, name, f"대기 끝(15:20) — {why}", mode()))
            c.execute("DELETE FROM wait_list WHERE day=? AND bot=?", (day, bot))
            c.commit()
            rows = []
        c.close()
        return [{"code": r[0], "name": r[1], "engine": r[2], "args": json.loads(r[3] or "{}"), "first_ts": r[4]} for r in rows]
    except Exception:
        return []


def rest_buys_today(bot: str, now: datetime.datetime = None, db: str = None) -> int:
    """아침 쉼 '공격 분야 1칸'을 오늘 이미 썼나(터널로 실제 산 것 중 rest_slot 표시)."""
    now = now or datetime.datetime.now()
    try:
        c = _conn(db)
        n = c.execute("SELECT COUNT(*) FROM tunnel_log WHERE day=? AND bot=? AND action='buy' AND bought_qty>0 "
                      "AND factors LIKE '%rest_slot%'", (now.strftime("%Y-%m-%d"), bot)).fetchone()[0]
        c.close()
        return int(n)
    except Exception:
        return 0


def fill_follow(today: str = None, db: str = None, daily_db: str = None, days_back: int = 25) -> int:
    """★ 12-25 터널 판정 뒤 성적 채점(대장 '1달 뒤 평가' — 만들기는 누리 담당) → 채운 줄 수.
    그날 종목별 마지막 판정(buy·wait·skip — 15:20에 닫힌 대기는 skip)마다: 사려던 값 대비 당일 종가·D+1·D+5·D+10 종가 수익(%).
    매일 저녁(리나 20:45, 일봉 20:10 수집 뒤) 최근 days_back일 판정 중 빈 칸만 채움. 읽기는 일봉 DB(종목명)."""
    today = today or datetime.date.today().isoformat()
    since = (datetime.date.fromisoformat(today) - datetime.timedelta(days=days_back * 2)).isoformat()
    try:
        c = _conn(db)
        d = _ro(daily_db or DAILY_DB)
    except Exception:
        return 0
    n = 0
    try:
        rows = c.execute("SELECT day, bot, code, name, action, price, ts FROM tunnel_log WHERE day>=? AND day<=? ORDER BY ts",
                         (since, today)).fetchall()
        last = {}
        for day, bot, code, name, action, price, ts in rows:
            if price or action == "skip":
                k = (day, bot, code)
                prev = last.get(k)
                last[k] = (name, action, price if price else (prev[2] if prev else None))
        for (day, bot, code), (name, action, price) in last.items():
            done = c.execute("SELECT d10 FROM follow WHERE day=? AND bot=? AND code=? AND action=?", (day, bot, code, action)).fetchone()
            if done and done[0] is not None:
                continue
            closes = d.execute("SELECT date, close_price FROM kr_stock_daily_data WHERE stock_name=? AND date>=? AND close_price>0 "
                               "ORDER BY date LIMIT 11", (name, day)).fetchall()
            if not closes or closes[0][0] != day:
                continue
            base = float(price) if price else closes[0][1]

            def ret(i):
                return round((closes[i][1] / base - 1) * 100, 2) if len(closes) > i and base else None
            c.execute("INSERT OR REPLACE INTO follow VALUES (?,?,?,?,?,?,?,?,?)",
                      (day, bot, code, action, base, ret(0), ret(1), ret(5), ret(10)))
            n += 1
        c.commit()
    finally:
        c.close()
        d.close()
    return n


def summary(day: str = None, db: str = None) -> str:
    """15:40 산야 요약 — 봇별 즉시·대기→매수·skip 건수, skip·대기 이유 상위, 거래량 미달·김태성표(저PBR) 통과 수."""
    day = day or datetime.date.today().isoformat()
    try:
        c = _conn(db)
        rows = c.execute("SELECT bot, code, action, why, factors, bought_qty FROM tunnel_log WHERE day=? ORDER BY ts",   # ★ 12-31 아라: '마지막 판정'이 시각 순이게
                         (day,)).fetchall()
        c.close()
    except Exception:
        return ""
    if not rows:
        return ""
    lines = [f"🚇 **매수 터널 {day[5:]}**"]
    for bot in ("sbot", "daybot"):
        r = [x for x in rows if x[0] == bot]
        sh = [x for x in rows if x[0] == bot + SHADOW_SUFFIX]
        if sh:                                     # ★ 12-31 그림자(칸 없어 못 산 후보 — 판정만)
            fin = {}
            for _b, code, act, why, _f, _q in sh:
                fin[code] = (act, why)
            nb = sum(1 for a, _w in fin.values() if a == "buy")
            ns = sum(1 for a, _w in fin.values() if a == "skip")
            lines.append(f"· {bot} 👻 그림자(칸 없어 판정만): {len(fin)}종목 — 통과 {nb} · 대기로 끝 {len(fin) - nb - ns} · skip {ns}")
        if not r:
            continue
        final = {}
        for b, code, act, why, fac, q in r:
            final[code] = (act, why, q)
        bought = sum(1 for a, _w, q in final.values() if a == "buy" and q)
        waited = {x[1] for x in r if x[2] == "wait"}
        skips = {}
        for a, w_, _q in final.values():
            if a == "skip":
                k = re.sub(r"[\d,.+%()-]+", "", (w_ or "").split(" · ")[0]).strip()[:18]
                skips[k] = skips.get(k, 0) + 1
        lowvol = sum(1 for x in r if x[2] == "wait" and "거래량" in (x[3] or ""))
        lines.append(f"· {bot}: 산 것 {bought} · 기다렸던 종목 {len(waited)} · skip {sum(skips.values())}"
                     + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(skips.items(), key=lambda kv: -kv[1])[:4]) + ")" if skips else "")
                     + (f" · 거래량 10만 미만 대기 {lowvol}" if lowvol else ""))
    return "\n".join(lines)
