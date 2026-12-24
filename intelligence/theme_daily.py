"""
theme_daily.py — 📒 테마 장부 v1: 날마다 '테마 한 줄' 저장 (2026-12-25 2차 ⑤-가, 대장 OK)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
테마 자료는 곳마다 이름이 달라(키움 '반도체_전공정장비' · 인포스탁 '반도체 장비' · 우리 관심그룹 …) 한데 못 묶였다.
아라가 12-22에 '소속 종목 겹침'으로 짝을 맞춘 테마 이름 사전(scripts/theme_dict.py)을 만들었고,
이 파일은 그 사전으로 **장 마감 뒤 테마마다 한 줄**을 만들어 장부(DB)에 쌓는다.
  · 한 줄 = 대표 이름 · 등락 · 오른 종목/전체 · 거래대금 · 대장주(그 테마에서 그날 제일 오른 종목) · 특징주 수 · 그날 이유
  · 장부(저장) = 키움 테마 139개 전부(sector_engine.db kiwoom_theme_member 구성 종목) × 그날 전 종목 일봉(kr_stock_daily_data,
          20:10 수집) — 테마 등락 = 구성 종목 등락 단순 평균. 일봉이라 지난 날도 소급(backfill) 가능
          + 테마 이유 장부(news_ledger theme_issue, 대장 붙여넣기 12-01~) + 특징주(news_ledger manual_feature)
          + 이름 사전(키움↔인포스탁, 큰 테마 우연 짝은 자카드 0.10으로 거름)
  · 저장: intelligence/theme_ledger.db theme_daily(date, side 강/약, rank …) — 강한 15·약한 5, 같은 날 다시 돌리면 덮어씀
  · 언제: 리나 21:00(일봉 수집 뒤) 저장 · 16:00 저녁 성적표엔 키움 장중 흐름 상위 10줄(sector_flow는 매분 상위 10 테마만 저장)
  · 쓰임: 1월 말 분야 재분류의 뼈대, 2월 종목 터널 재료. 매매엔 아직 안 씀(관찰·장부).
읽기 전용(주문 X) · AI 0. 확인: venv/bin/python3 intelligence/theme_daily.py [날짜] · ledger 날짜 · backfill 시작날짜
"""
import datetime
import os
import sqlite3
import sys

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in ("scripts", "intelligence"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))
LEDGER_DB = os.path.join(_BASE, "intelligence", "theme_ledger.db")
SM_DB = os.path.join(_BASE, "intelligence", "sector_monitor.db")
MASTER_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
TOP_N, BOTTOM_N = 15, 5          # 저장: 강한 15 · 약한 5
SHOW_TOP, SHOW_BOTTOM = 10, 3    # 저녁 보고: 강한 10 · 약한 3
MAX_ABS_RT = 30.5                # 하루 등락이 이보다 크면 미수정 주가(액면분할·권리락) — 테마 평균에서 뺌


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)


def _conn(db: str = None):
    c = sqlite3.connect(db or LEDGER_DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS theme_daily (date TEXT, side TEXT, rank INTEGER, canon TEXT, kiwoom TEXT, "
              "flu_rt REAL, rising INTEGER, total INTEGER, amt_eok REAL, leader TEXT, leader_rt REAL, feat_cnt INTEGER, "
              "reason TEXT, saved_at TEXT, PRIMARY KEY(date, side, rank))")
    return c


def _leaders(day: str, sm_db: str = None, master_db: str = None) -> dict:
    """{키움 테마 이름: (대장주 이름, 등락)} — 그날 마지막 기록 시각(15:35까지)의 테마 안 1등."""
    out = {}
    try:
        c = _ro(sm_db or SM_DB)
        ts = c.execute("SELECT MAX(ts) FROM stock_momentum WHERE ts >= ? AND ts <= ?",
                       (day, f"{day} 15:35:59")).fetchone()[0]
        rows = c.execute("SELECT theme_nm, code, change_rate FROM stock_momentum WHERE ts=?", (ts,)).fetchall() if ts else []
        c.close()
    except sqlite3.Error:
        return out
    names = {}
    try:
        m = _ro(master_db or MASTER_DB)
        names = {str(cd): nm for cd, nm in m.execute("SELECT code, name FROM kr_stock_master")}
        m.close()
    except sqlite3.Error:
        pass
    for th, code, rt in rows:
        if th not in out or (rt or 0) > out[th][1]:
            out[th] = (names.get(str(code), str(code)), float(rt or 0))
    return out


def _reasons(day: str, d: dict, base: str) -> dict:
    """{대표 이름: '[상승] 이유'} — 테마 이유 장부(theme_issue) 조각을 인포스탁 이름 → 대표 이름으로."""
    import theme_dict
    out = {}
    try:
        nl = _ro(os.path.join(base, "intelligence", "news_ledger.db"))
        rows = nl.execute("SELECT theme, direction, head FROM theme_issue WHERE date=?", (day,)).fetchall()
        nl.close()
    except sqlite3.Error:
        return out
    for theme_raw, direction, head in rows:
        for fr in theme_dict._split_outside_parens(str(theme_raw or "")):
            m, _ = theme_dict.match_issue_fragment(fr, d["infostock_names"])
            if m:
                out.setdefault(d["info_to_canon"].get(m, m), f"[{direction}] {str(head or '')[:46]}")
    return out


def _feat_codes(day: str, base: str) -> set:
    try:
        nl = _ro(os.path.join(base, "intelligence", "news_ledger.db"))
        s = {str(r[0]).zfill(6) for r in nl.execute("SELECT code FROM manual_feature WHERE date=?", (day,)) if r[0]}
        nl.close()
        return s
    except sqlite3.Error:
        return set()


def ledger(day: str, base: str = None, d: dict = None) -> list:
    """키움 테마 전부의 그날 한 줄(등락 높은 순) — 일봉 기준. 일봉 없으면 []."""
    import theme_dict
    base = base or _BASE
    d = d or theme_dict.build_dictionary(base)
    kw = theme_dict.load_kiwoom_themes(base)[0]
    canon = {e["kiwoom"]: e["canon"] for e in d["entries"]}
    try:
        m = _ro(os.path.join(base, "lina_bot", "kr_theme_finance.db"))
        names = {str(cd).zfill(6): nm for cd, nm in m.execute("SELECT code, name FROM kr_stock_master") if cd}
        prev = m.execute("SELECT MAX(date) FROM kr_stock_daily_data WHERE date < ?", (day,)).fetchone()[0]
        px = {}
        for nm, dt, cl, tv in m.execute("SELECT stock_name, date, close_price, trade_value FROM kr_stock_daily_data "
                                        "WHERE date IN (?, ?) AND close_price > 0", (day, prev)):
            px.setdefault(nm, {})[dt] = (cl, tv or 0)
        m.close()
    except sqlite3.Error:
        return []
    if not any(day in v for v in px.values()):
        return []
    feat, why = _feat_codes(day, base), _reasons(day, d, base)
    rows = []
    for knm, codes in kw.items():
        rts, amt, lead = [], 0.0, ("", None)
        for cd in codes:
            p = px.get(names.get(cd, ""), {})
            if day in p and prev in p and p[prev][0]:
                rt = (p[day][0] / p[prev][0] - 1) * 100
                if abs(rt) > MAX_ABS_RT:                   # ★ 아라 #34②: 가격제한 ±30% 밖 = 분할·권리락 등 미수정 주가 → 평균에서 뺌
                    continue
                rts.append(rt)
                amt += p[day][1]
                if lead[1] is None or rt > lead[1]:
                    lead = (names[cd], rt)
        if len(rts) < 2:
            continue
        cn = canon.get(knm, knm)
        rows.append({"canon": cn, "kiwoom": knm, "flu_rt": round(sum(rts) / len(rts), 2),
                     "rising": f"{sum(1 for x in rts if x > 0)}/{len(rts)}", "amt_b": round(amt / 1e8),
                     "leader": lead[0], "leader_rt": round(lead[1], 2) if lead[1] is not None else None,
                     "feat_cnt": len(codes & feat), "reason": why.get(cn, "")})
    rows.sort(key=lambda r: -r["flu_rt"])
    return rows


def _dedupe(rows: list) -> list:
    """같은 대표 이름(키움 두 테마가 한 인포스탁 테마에 짝)은 첫 줄만."""
    seen, out = set(), []
    for r in rows:
        if r["canon"] not in seen:
            seen.add(r["canon"])
            out.append(r)
    return out


def quick(day: str = None, base: str = None) -> dict:
    """16:00 저녁 보고용 — 키움 장중 흐름(sector_flow 마감 상위 10) → {"date","total_feat","top","bottom":[]}."""
    import theme_dict
    base = base or _BASE
    d = theme_dict.build_dictionary(base)
    dg = theme_dict.daily_theme_digest(base, day=day, d=d, limit=9999)
    rows = dg["rows"]
    day = dg["date"]
    lead = _leaders(day, os.path.join(base, "intelligence", "sector_monitor.db"),
                    os.path.join(base, "lina_bot", "kr_theme_finance.db"))
    for r in rows:
        r["leader"], r["leader_rt"] = lead.get(r["kiwoom"], ("", None))
    return {"date": day, "total_feat": dg["total_feat"], "top": _dedupe(rows), "bottom": []}


def save(day: str = None, base: str = None, db: str = None, d: dict = None) -> int:
    """그날 테마 한 줄(일봉 기준 강 15·약 5)을 장부에 저장(같은 날은 덮어씀) → 저장한 줄 수. 일봉 없으면 0."""
    day = day or datetime.date.today().isoformat()
    raw = ledger(day, base, d)
    if not raw:
        return 0
    top = _dedupe(raw)[:TOP_N]
    tops = {r["canon"] for r in top}
    bottom = [r for r in _dedupe(list(reversed(raw))) if r["canon"] not in tops and r["flu_rt"] < 0][:BOTTOM_N]   # ★ 아라 #34②
    b = {"date": day, "top": top, "bottom": bottom}
    now = datetime.datetime.now().isoformat(timespec="seconds")
    c = _conn(db)
    try:
        c.execute("DELETE FROM theme_daily WHERE date=?", (b["date"],))
        for side, lst in (("강", b["top"]), ("약", b["bottom"])):
            for i, r in enumerate(lst, 1):
                up, tot = (str(r["rising"]).split("/") + ["0"])[:2]
                c.execute("INSERT INTO theme_daily VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          (b["date"], side, i, r["canon"], r["kiwoom"], r["flu_rt"], int(up or 0), int(tot or 0),
                           r["amt_b"], r.get("leader") or "", r.get("leader_rt"), r["feat_cnt"], r["reason"], now))
        c.commit()
    finally:
        c.close()
    return len(b["top"]) + len(b["bottom"])


def _fmt(r) -> str:
    lead = f" · 대장 {r['leader']} {r['leader_rt']:+.1f}%" if r.get("leader") and r.get("leader_rt") is not None else ""
    feat = f" · 특징주 {r['feat_cnt']}" if r.get("feat_cnt") else ""
    why = f"\n     └ {r['reason']}" if r.get("reason") else ""
    return (f"**{r['canon']}** {r['flu_rt']:+.1f}% ({r['rising']} 오름 · {r['amt_b']:,.0f}억){lead}{feat}{why}")


def report(day: str = None, base: str = None) -> str:
    """16:00 저녁 보고용 — 키움 장중 흐름 상위 10줄(저장 X, 장부는 21:00 save). 자료 없으면 빈 문자열."""
    try:
        b = quick(day, base)
    except Exception as e:
        return f"📒 테마 한 줄: 만들기 실패({e})"
    if not b["top"]:
        return ""
    L = [f"📒 **오늘 테마 한 줄** {b['date']} (키움 장중 마감 상위 · 특징주 {b['total_feat']}종목 · 이유=인포스탁 테마동향 · 전체 장부는 21:00)"]
    L += [f"{i}. {_fmt(r)}" for i, r in enumerate(b["top"][:SHOW_TOP], 1)]
    return "\n".join(L)


def backfill(start: str, end: str = None, base: str = None, db: str = None) -> int:
    """지난 날 장부 채우기(일봉 있는 날마다 save) → 채운 날 수."""
    import theme_dict
    base = base or _BASE
    d = theme_dict.build_dictionary(base)
    m = _ro(os.path.join(base, "lina_bot", "kr_theme_finance.db"))
    days = [r[0] for r in m.execute("SELECT DISTINCT date FROM kr_stock_daily_data WHERE date >= ? AND date <= ? ORDER BY date",
                                    (start, end or "9999"))]
    m.close()
    return sum(1 for dy in days if save(dy, base, db, d))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "backfill":
        print(f"채운 날: {backfill(sys.argv[2])}")
    elif len(sys.argv) > 2 and sys.argv[1] == "ledger":
        for r in _dedupe(ledger(sys.argv[2]))[:15]:
            print(_fmt(r))
    else:
        print(report(sys.argv[1] if len(sys.argv) > 1 else None))
