"""
hold_overheat.py — 🔥 보유 종목 과열 경보 (2027-01-02, 아이디어 #31 · 아라 #53 과열 3단계 기준 · 대장 "D 시작하자")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
매수 터널 4-b는 '살 때' 과열을 막는다. 이건 반대로 **이미 가진 종목**(리나 등록 = 대장 보유)이 과열에 들어가면 알려 주는 것.
매도는 자동으로 안 함 — "분할 익절·트레일링 바짝 고려" 알림만(결정은 대장).
  · 언제: 리나 20:40(20:10 일봉 수집 뒤 — 그날 종가까지 들어온 값) · 거래일만
  · 단계(아라 #53 8년 검증 '진짜 과열' — 6날씨·100점 5구간 전부 마이너스):
      🔴 3단계(클라이맥스): 당일 +20%↑ · 5일 +50%↑ · (20일 +30%↑ × 회전율 20%↑) · (20일선 이격 +20%↑ × 거래량 3배↑ × 음봉/윗꼬리 50%↑)
      🟠 2단계: (20일선 이격 +20%↑ 또는 20일 +30%↑) × (회전율 10%↑ 또는 거래량 5배↑) · (5일 +30%↑ × 회전율 10%↑)
      🟡 1단계(주의, 알림 X·기록만): 회전율 5%↑ · 20일선 이격 +15%↑ · 5일 +20%↑
    회전율 = 그날 거래대금 ÷ 주간 시총(low_pbr_watch mcap) · 거래량 배수 = 그날 ÷ 앞 20일 평균
  · 기록: hold_overheat.db alerts(날짜·종목·단계·이유·값) — 나중에 '경보 뒤 실제로 꺾였나' 채점
  · 알림: 🟠·🔴만, 새로 들어온 종목은 크게, 어제도 과열이던 종목은 한 줄
읽기 전용(주문 0) · AI 0.
"""
import datetime
import json
import os
import sqlite3

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
DB = os.path.join(_HERE, "hold_overheat.db")
DAILY_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
MCAP_DB = os.path.join(_HERE, "low_pbr_watch.db")
ICON = {3: "🔴", 2: "🟠", 1: "🟡", 0: ""}


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS alerts (date TEXT, code TEXT, name TEXT, stage INT, why TEXT, vals TEXT, created_at TEXT, "
              "PRIMARY KEY(date, code))")
    return c


def stage(code: str, name: str, day: str, daily_db: str = None, mcap_db: str = None) -> dict:
    """그날(day, 장 마감 뒤) 종가까지로 과열 단계 → {stage 0~3, why:[...], vals:{...}} · 자료 모자라면 stage 0."""
    try:
        c = sqlite3.connect(f"file:{daily_db or DAILY_DB}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT date, open_price, high_price, low_price, close_price, volume, trade_value FROM kr_stock_daily_data "
                         "WHERE stock_name=? AND close_price>0 AND date<=? ORDER BY date DESC LIMIT 21", (name, day)).fetchall()
        c.close()
    except sqlite3.Error:
        return {"stage": 0, "why": [], "vals": {}}
    if len(rows) < 6 or rows[0][0] != day:
        return {"stage": 0, "why": [], "vals": {"note": "그날 일봉 없음"}}
    d0, o, h, lo, cl, vol, tv = rows[0]
    closes = [r[4] for r in rows]
    v = {"chg": round((cl / closes[1] - 1) * 100, 2), "ret5": round((cl / closes[5] - 1) * 100, 2)}
    if len(closes) >= 21:
        v["ret20"] = round((cl / closes[20] - 1) * 100, 2)
    if len(closes) >= 20:
        v["disp20"] = round((cl / (sum(closes[:20]) / 20) - 1) * 100, 2)
    vols = [r[5] or 0 for r in rows[1:21]]
    if vols and sum(vols) > 0 and vol:
        v["vol_x"] = round(vol / (sum(vols) / len(vols)), 2)
    try:
        m = sqlite3.connect(f"file:{mcap_db or MCAP_DB}?mode=ro", uri=True, timeout=5)
        r = m.execute("SELECT mcap_eok FROM mcap WHERE code=? AND week<=? ORDER BY week DESC LIMIT 1", (code, day)).fetchone()
        m.close()
        if r and r[0] and tv:
            v["turnover"] = round(float(tv) / (float(r[0]) * 1e8) * 100, 2)
    except sqlite3.Error:
        pass
    rng = (h or 0) - (lo or 0)
    weak = bool(o and cl < o) or bool(rng > 0 and (h - max(o or cl, cl)) / rng >= 0.5)     # 음봉 또는 윗꼬리 50%↑
    g = lambda k: v.get(k)
    ge = lambda k, x: g(k) is not None and g(k) >= x
    why3 = [w for ok, w in (
        (ge("chg", 20), f"당일 +{g('chg')}%"), (ge("ret5", 50), f"5일 +{g('ret5')}%"),
        (ge("ret20", 30) and ge("turnover", 20), f"20일 +{g('ret20')}% × 회전율 {g('turnover')}%"),
        (ge("disp20", 20) and ge("vol_x", 3) and weak, f"20일선 +{g('disp20')}% × 거래량 {g('vol_x')}배 × 음봉/윗꼬리")) if ok]
    if why3:
        return {"stage": 3, "why": why3, "vals": v}
    why2 = [w for ok, w in (
        ((ge("disp20", 20) or ge("ret20", 30)) and (ge("turnover", 10) or ge("vol_x", 5)),
         f"20일선 +{g('disp20')}%·20일 +{g('ret20')}% × 회전율 {g('turnover')}%·거래량 {g('vol_x')}배"),
        (ge("ret5", 30) and ge("turnover", 10), f"5일 +{g('ret5')}% × 회전율 {g('turnover')}%")) if ok]
    if why2:
        return {"stage": 2, "why": why2, "vals": v}
    why1 = [w for ok, w in ((ge("turnover", 5), f"회전율 {g('turnover')}%"), (ge("disp20", 15), f"20일선 +{g('disp20')}%"),
                            (ge("ret5", 20), f"5일 +{g('ret5')}%")) if ok]
    return {"stage": 1 if why1 else 0, "why": why1, "vals": v}


def run(holdings: list, day: str = None, db: str = None, daily_db: str = None, mcap_db: str = None) -> dict:
    """holdings = [(code, name, rate%)] → 단계 기록 + 알림 문구(🟠·🔴 있을 때만, 없으면 '')."""
    day = day or datetime.date.today().isoformat()
    c = _conn(db)
    prev_day = c.execute("SELECT MAX(date) FROM alerts WHERE date<?", (day,)).fetchone()[0]
    prev = {r[0]: r[1] for r in c.execute("SELECT code, stage FROM alerts WHERE date=?", (prev_day,))} if prev_day else {}
    now = datetime.datetime.now().isoformat(timespec="seconds")
    hits = []
    for code, name, rate in holdings:
        s = stage(code, name, day, daily_db, mcap_db)
        if s["stage"] >= 1:
            c.execute("INSERT OR REPLACE INTO alerts VALUES (?,?,?,?,?,?,?)",
                      (day, code, name, s["stage"], " · ".join(s["why"]), json.dumps(s["vals"], ensure_ascii=False), now))
        if s["stage"] >= 2:
            hits.append((s["stage"], code, name, rate, s, prev.get(code, 0) >= 2))
    c.commit()
    c.close()
    if not hits:
        return {"n": 0, "msg": ""}
    hits.sort(key=lambda x: (-x[0], x[5]))
    new = [h for h in hits if not h[5]]
    old = [h for h in hits if h[5]]
    lines = [f"🔥 **[보유 과열 {day[5:]}]** 과열 2·3단계 {len(hits)}종목 — **분할 익절·트레일링 바짝 고려**(자동 매도 X, 판단은 대장)"]
    for st, code, name, rate, s, _ in new:
        r = f" · 평가 {rate:+.1f}%" if rate is not None else ""
        lines.append(f"{ICON[st]} **{name}**({code}) {st}단계{r} — {' · '.join(s['why'])}")
    if old:
        lines.append("· 어제도 과열: " + " · ".join(f"{ICON[h[0]]}{h[2]}" for h in old))
    lines.append("_기준: 아라 #53 8년 검증(🟠 2단계 그 뒤 D+20 시장 대비 -3.7%p · 🔴 3단계 -4.6%p) · 20:10 종가 기준_")
    return {"n": len(hits), "msg": "\n".join(lines)}


def latest(db: str = None) -> dict:
    """CARE 카드용 — 가장 최근 날짜의 종목별 {code: (stage, why, date)}."""
    try:
        c = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
        d = c.execute("SELECT MAX(date) FROM alerts").fetchone()[0]
        out = {r[0]: (r[1], r[2], d) for r in c.execute("SELECT code, stage, why FROM alerts WHERE date=?", (d,))} if d else {}
        c.close()
        return out
    except sqlite3.Error:
        return {}
