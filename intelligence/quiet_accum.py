"""
quiet_accum.py — 🧲 조용한 매집 카드 (2026-12-29, 대장 "키다리 봐봐 — 뭐가 있어 보이지 않니?")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
키다리스튜디오: 기관이 12-01~12-28 **19거래일 하루도 안 빠지고** 순매수(누적 66.7만 주 ≈ 30억 = 시총 1,546억의 약 2%),
외국인은 던지다 최근 이틀 매수 → 12-29 거래 붙으며 +8%대 돌파(대장 1차 테스트 매수 자리).
대장 "이런 건 종목을 찍어 봐야 알 수 있으니 만들면 아주 좋지" → 대장 키움 수동용 화면 카드(봇 X).
  재료: 키움 통합(KRX+NXT) 일별 기관·외국인 순매수 `kiwoom_flow.db` flow(ka10045, 매일 20:10, 시총 1,000억↑ 약 1,300종목)
  고르기: 기관 또는 외국인 **10거래일↑ 연속 순매수** (또는 둘 다 5일↑ = 🤝 쌍끌이)
        · 연속 기간 누적 순매수 금액 ≥ 시총의 0.5% · 그 기간 주가 +20% 이하(아직 덜 오름 — 매집 중)
  순서: 연속 일수 긴 순 → 시총 대비 누적 큰 순 · 읽기 전용 · AI 0
★ 12-29 누리 확인: 키다리 '기관 19일'은 **회사 자사주 신탁(11-17 체결)** 매수가 기관(금융투자)으로 잡힌 것 —
  증권사 신탁으로 사는 자사주는 기관 순매수로 보임 → 공시(kind_disclosure)로 '🏦 자사주 신탁' 꼬리표 + 진짜 기관 매집을 앞에.
★ 키움 그날 외국인 값이 수집 시각(20:10)엔 아직 0으로 오는 날이 있음(12-28: 1,268종목 중 1,250개 0 — 다음 날 밤 10일치 다시 받을 때 채워짐)
  → 그날 외국인 0이 80%↑면 그날은 '아직 없음'으로 보고 외국인 연속은 전날부터 셈.
"""
import os
import sqlite3

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOW_DB = os.path.join(_BASE, "intelligence", "kiwoom_flow.db")
DISC_DB = os.path.join(_BASE, "intelligence", "kind_disclosure.db")
MCAP_DB = os.path.join(_BASE, "intelligence", "low_pbr_watch.db")
MIN_STREAK = 10
MIN_BOTH = 5
MIN_PCT = 0.5        # 연속 기간 누적 순매수 금액 ÷ 시총 (%)
MAX_RUN = 20.0       # 그 기간 주가 상승 상한 (%)
_CACHE = {"key": None, "data": None}


def _streak(vals: list) -> int:
    n = 0
    for v in vals:
        if v and v > 0:
            n += 1
        else:
            break
    return n


def _names(db: str = None) -> tuple:
    try:
        c = sqlite3.connect(f"file:{db or MCAP_DB}?mode=ro", uri=True, timeout=5)
        w = c.execute("SELECT MAX(week) FROM mcap").fetchone()[0]
        rows = c.execute("SELECT code, name, mcap_eok FROM mcap WHERE week=?", (w,)).fetchall() if w else []
        c.close()
        return {r[0]: r[1] for r in rows}, {r[0]: float(r[2] or 0) for r in rows}
    except sqlite3.Error:
        return {}, {}


def buyback_trust(codes, day: str, db: str = None) -> dict:
    """{코드: 꼬리표} — 최근 180일 안 자사주 취득(신탁 체결·취득 상황·취득 결정) 공시가 있으면 '기관 매수 = 회사 자사주일 수 있음'.
    뒤에 해지·처분 공시가 있으면 같이 적음(삼목에스폼: 12-09 신탁 취득 보고 → 12-28 처분 결정)."""
    got, end = {}, {}
    try:
        c = sqlite3.connect(f"file:{db or DISC_DB}?mode=ro", uri=True, timeout=5)
        for code, d, title in c.execute(
                "SELECT code, date, title FROM disc WHERE date>=date(?, '-180 day') AND date<=? AND "
                "(title LIKE '%자기주식%' OR title LIKE '%신탁계약%') ORDER BY date, time", (day, day)):
            if code not in codes:
                continue
            t = title.replace(" ", "")
            if "해지" in t or "처분" in t:
                end[code] = (d, "해지" if "해지" in t else "처분")
            elif "취득" in t or "신탁계약체결" in t:
                got[code] = d
        c.close()
    except sqlite3.Error:
        pass
    out = {}
    for code, d in got.items():
        e = end.get(code)
        out[code] = f"{d[5:]} 자사주 취득" + (f" → {e[0][5:]} {e[1]}" if e and e[0] > d else "")
    return out


def compute(flow_db: str = None, mcap_db: str = None, top: int = 15, disc_db: str = None) -> dict:
    try:
        c = sqlite3.connect(f"file:{flow_db or FLOW_DB}?mode=ro", uri=True, timeout=10)
    except sqlite3.Error as e:
        return {"err": str(e), "rows": []}
    try:
        day = c.execute("SELECT MAX(date) FROM flow").fetchone()[0]
        if not day:
            return {"date": None, "rows": []}
        n, z = c.execute("SELECT COUNT(*), SUM(frgn=0) FROM flow WHERE date=?", (day,)).fetchone()
        frgn_missing = bool(n) and (z or 0) / n >= 0.8
        dates = [r[0] for r in c.execute("SELECT DISTINCT date FROM flow WHERE date<=? ORDER BY date DESC LIMIT 40", (day,))]
        since = dates[-1]
        hist = {}
        for code, d, cl, inst, frgn in c.execute(
                "SELECT code, date, close, inst, frgn FROM flow WHERE date>=? ORDER BY code, date DESC", (since,)):
            hist.setdefault(code, []).append((d, cl or 0, inst or 0, frgn or 0))
    finally:
        c.close()
    names, mcap = _names(mcap_db)
    out = []
    for code, h in hist.items():
        if not h or h[0][0] != day or code not in mcap or mcap[code] <= 0:
            continue
        inst = [x[2] for x in h]
        fr = [x[3] for x in h][1:] if frgn_missing else [x[3] for x in h]
        fh = h[1:] if frgn_missing else h
        si, sf = _streak(inst), _streak(fr)
        both = si >= MIN_BOTH and sf >= MIN_BOTH
        if max(si, sf) < MIN_STREAK and not both:
            continue
        # 주인공(더 긴 쪽) 기준 누적·기간 주가
        if si >= sf:
            who, k, cum_q = "기관", si, sum(x[2] for x in h[:si])
            seg = h[:si]
        else:
            who, k, cum_q = "외국인", sf, sum(x[3] for x in fh[:sf])
            seg = fh[:sf]
        close = h[0][1]
        amt = cum_q * close / 1e8
        pct = amt / mcap[code] * 100
        start_close = h[min(len(seg), len(h) - 1)][1] if len(h) > len(seg) else seg[-1][1]
        run = (close / start_close - 1) * 100 if start_close else 0
        if pct < MIN_PCT or run > MAX_RUN:
            continue
        out.append({"code": code, "name": names.get(code, code), "who": who, "days": k, "both": both,
                    "inst_days": si, "frgn_days": sf, "cum_q": cum_q, "amt_eok": round(amt, 1), "pct": round(pct, 2),
                    "run": round(run, 1), "close": close, "start": seg[-1][0], "mcap": round(mcap[code])})
    bb = buyback_trust({r["code"] for r in out}, day, disc_db)
    for r in out:
        r["trust"] = bb.get(r["code"])          # 기관 매수 = 회사 자사주일 수 있음
    key = lambda r: (-(r["days"] + (3 if r["both"] else 0)), -r["pct"])
    real = sorted([r for r in out if not (r["trust"] and r["who"] == "기관")], key=key)
    trust = sorted([r for r in out if r["trust"] and r["who"] == "기관"], key=key)
    return {"date": day, "frgn_missing": frgn_missing, "rows": real[:top], "trust": trust[:10], "total": len(out)}


def load(flow_db: str = None) -> dict:
    """화면용 — 수급 DB 최신 날짜·줄 수가 같으면 캐시."""
    try:
        c = sqlite3.connect(f"file:{flow_db or FLOW_DB}?mode=ro", uri=True, timeout=5)
        key = c.execute("SELECT MAX(date), MAX(updated_at) FROM flow").fetchone()
        c.close()
    except sqlite3.Error as e:
        return {"err": str(e), "rows": []}
    if _CACHE["key"] != key or _CACHE["data"] is None:
        _CACHE.update(key=key, data=compute(flow_db))
    return _CACHE["data"]


if __name__ == "__main__":
    d = compute()
    print(d.get("date"), "외국인 그날 없음" if d.get("frgn_missing") else "", f"{d.get('total')}종목")
    for r in d["rows"] + [dict(x, name="🏦" + x["name"]) for x in d.get("trust", [])]:
        print(f"  {r['name']:12s} {r['who']} {r['days']}일{' 🤝' if r['both'] else ''}{' 🏦'+r['trust'] if r['trust'] else ''} · 누적 {r['amt_eok']}억(시총 {r['pct']}%) · 기간 {r['run']:+.1f}% · {r['start']}~")
