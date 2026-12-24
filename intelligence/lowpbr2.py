"""
lowpbr2.py — 💰 저PBR2: 중소형 저PBR × 실적 점프(영업이익 70%↑) (2026-12-25, 대장 "저pbr2도 저pbr 밑에" · 아라 #32 기준)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
기존 저PBR 카드(low_pbr_watch)는 '시총 3,000억↑ · 3년 흑자' 큰 회사 위주. 아라 #32(12-25)가 시총 1,000~5,000억 저PBR 중
매출·이익이 70%↑ 뛴 종목을 전수로 찾았더니 11-17→12-24에 정지·주의 포함 18개 중 15승, 평균 +13.1%(코스닥150 +10.7%).
→ 같은 기준을 **매주 자동으로** 다시 골라 대시보드 🎯 후보 '저PBR' 칸 밑에 띄운다(대장 키움 실 테스트용, 봇 연결 X).
  · 바구니: 상장 보통주(스팩·리츠·우선주·ETN·인프라 제외) 중 시총 1,000~5,000억 & 0 < PBR < 1.0 (네이버)
  · 실적 점프(하나라도): 영업이익 ① 연간 확정(작년/재작년) ② 최근 분기 전년 같은 분기 대비 ③ 올해 증권사 추정/작년 — **+70%↑**
      (직전 영업이익 30억 미만 = 저기저라 배수 과장 → 안 셈, 아라 필터)
  · 함정 거름(아라 #32): 증권사(채권·파생 평가로 매출 튐) · 부채비율 200%↑ · 최근 분기 영업적자 · 거래정지(일봉 마지막 날·거래량)
  · 순서: 점프 개수(연간·분기·추정 중 몇 개) 많은 순 → PBR 낮은 순, 10개
  · 저장: intelligence/low_pbr_watch.db picks2(주별) — 리나 월요일 16:40(저PBR 목록과 같이), 목록 없으면 먼저 한 번
  · 주의: 실적 시즌(분기보고서 마감 3/31·5/15·8/14·11/14) 뒤 4~6주가 제일 신선. 분할·연결 편입으로 튄 숫자는 공시 확인(아라 메모)
매매 신호 아님. 확인: venv/bin/python3 intelligence/lowpbr2.py [rebuild]
"""
import concurrent.futures as cf
import datetime
import json
import os
import re
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import low_pbr_watch as lpw  # noqa: E402

MCAP_MIN, MCAP_MAX, PBR_MAX = 1000, 5000, 1.0
JUMP_PCT, BASE_MIN_EOK, DEBT_MAX = 70.0, 30.0, 200.0
LIMIT = 10
FIN_URL = "https://m.stock.naver.com/api/stock/{}/finance/{}"
DAILY_DB = lpw.MASTER_DB


def _rows(d: dict) -> tuple:
    """네이버 재무 → ([(키, 추정?)], {항목: {키: 값}})."""
    info = (d or {}).get("financeInfo") or {}
    keys = [(t["key"], t.get("isConsensus") == "Y") for t in info.get("trTitleList") or []]
    vals = {r.get("title"): {k: lpw._num(((r.get("columns") or {}).get(k) or {}).get("value")) for k, _ in keys}
            for r in info.get("rowList") or []}
    return keys, vals


def _g(now, prev):
    return (now / prev - 1) * 100 if now is not None and prev is not None and prev >= BASE_MIN_EOK else None


def growth(annual: dict, quarter: dict) -> dict:
    """→ {op_y·op_q·op_e(%), rev_y·rev_q·rev_e, op_last, q_op, q_label, debt, y_label} — 없으면 None."""
    out = {}
    ak, av = _rows(annual)
    op, rev = av.get("영업이익") or {}, av.get("매출액") or {}
    act = [k for k, c in ak if not c and op.get(k) is not None]
    con = [k for k, c in ak if c and op.get(k) is not None]
    if len(act) >= 2:
        a1, a0 = act[-1], act[-2]
        out.update(op_last=op[a1], y_label=f"{a1[2:4]}/{a0[2:4]}", op_y=_g(op[a1], op[a0]), rev_y=_g(rev.get(a1), rev.get(a0)))
    if act and con:
        out.update(op_e=_g(op[con[0]], op[act[-1]]), rev_e=_g(rev.get(con[0]), rev.get(act[-1])), y_e=con[0][2:4])
    debt = av.get("부채비율") or {}
    dk = [k for k, c in ak if not c and debt.get(k) is not None]
    out["debt"] = debt[dk[-1]] if dk else None
    qk, qv = _rows(quarter)
    qop, qrev = qv.get("영업이익") or {}, qv.get("매출액") or {}
    qa = [k for k, c in qk if not c and qop.get(k) is not None]
    if qa:
        q = qa[-1]
        prev = f"{int(q[:4]) - 1}{q[4:]}"
        out.update(q_op=qop[q], q_label=f"{q[2:4]}.{q[4:]}", op_q=_g(qop[q], qop.get(prev)), rev_q=_g(qrev.get(q), qrev.get(prev)))
    return out


def jumps(g: dict) -> list:
    """영업이익 +70%↑ 항목 이름들."""
    return [n for k, n in (("op_y", "연간"), ("op_q", "분기"), ("op_e", "추정")) if g.get(k) is not None and g[k] >= JUMP_PCT]


def passes(name: str, p: dict, g: dict) -> bool:
    return bool(p.get("pbr") is not None and 0 < p["pbr"] < PBR_MAX and MCAP_MIN <= (p.get("mcap") or 0) <= MCAP_MAX
                and "증권" not in name and jumps(g) and (g.get("q_op") or 0) > 0
                and (g.get("debt") is None or g["debt"] <= DEBT_MAX))


def _halted(names: list, db: str = None) -> set:
    """일봉 마지막 날에 없거나 거래량 0이면 거래정지로 봄."""
    try:
        c = sqlite3.connect(f"file:{db or DAILY_DB}?mode=ro", uri=True, timeout=5)
        last = c.execute("SELECT MAX(date) FROM kr_stock_daily_data").fetchone()[0]
        ok = {n for n, v in c.execute("SELECT stock_name, volume FROM kr_stock_daily_data WHERE date=?", (last,)) if v}
        c.close()
        return {n for n in names if n not in ok}
    except sqlite3.Error:
        return set()


def _fin(code: str) -> dict:
    return growth(lpw._get(FIN_URL.format(code, "annual")), lpw._get(FIN_URL.format(code, "quarter")))


def rebuild(today: str = None, profile=None, fin=None, db: str = None, daily_db: str = None) -> int:
    """전 상장사 훑어 이번 주 저PBR2 저장 → 종목 수. (네이버 — 시총·PBR 전수 + 바구니 종목만 재무, 약 3~5분)"""
    today = today or datetime.date.today().isoformat()
    profile = profile or (lambda c: lpw.profile(c))
    fin = fin or _fin
    con = sqlite3.connect(f"file:{daily_db or DAILY_DB}?mode=ro", uri=True)
    master = {c: n for c, n in con.execute("SELECT code, name FROM kr_stock_master") if c and not lpw.SKIP.search(n or "")}
    con.close()

    def one(c):
        try:
            p = profile(c)
            if not (p and p.get("pbr") is not None and 0 < p["pbr"] < PBR_MAX and MCAP_MIN <= (p.get("mcap") or 0) <= MCAP_MAX):
                return None
            return c, p, fin(c)
        except Exception:
            return None
    hits = []
    with cf.ThreadPoolExecutor(8) as ex:
        for r in ex.map(one, list(master)):
            if r and passes(master[r[0]], r[1], r[2]):
                hits.append(r)
    halted = _halted([master[c] for c, _, _ in hits], daily_db)
    rows = []
    for c, p, g in hits:
        if master[c] in halted:
            continue
        rows.append((today, c, master[c], p["pbr"], p["mcap"], len(jumps(g)), json.dumps(g, ensure_ascii=False)))
    rows.sort(key=lambda r: (-r[5], r[3]))
    k = sqlite3.connect(db or lpw.DB, timeout=10)
    try:
        k.execute("CREATE TABLE IF NOT EXISTS picks2 (week TEXT, code TEXT, name TEXT, pbr REAL, mcap_eok REAL, n_jump INTEGER, "
                  "g TEXT, PRIMARY KEY(week, code))")
        k.execute("DELETE FROM picks2 WHERE week=?", (today,))
        k.executemany("INSERT INTO picks2 VALUES (?,?,?,?,?,?,?)", rows)
        k.commit()
    finally:
        k.close()
    return len(rows)


def current(db: str = None, limit: int = LIMIT) -> dict:
    """최근 주 목록 → {"week", "n", "good": [{name, code, pbr, mcap, jumps:[...], g...}]} (점프 많은 순 → PBR 낮은 순)."""
    try:
        k = sqlite3.connect(f"file:{db or lpw.DB}?mode=ro", uri=True, timeout=5)
        wk = k.execute("SELECT MAX(week) FROM picks2").fetchone()[0]
        rows = k.execute("SELECT code, name, pbr, mcap_eok, g FROM picks2 WHERE week=? ORDER BY n_jump DESC, pbr",
                         (wk,)).fetchall() if wk else []
        k.close()
    except sqlite3.Error:
        return {"week": None, "n": 0, "good": []}
    good = []
    for code, name, pbr, mcap, g in rows[:limit]:
        g = json.loads(g or "{}")
        good.append({"code": code, "name": name, "pbr": pbr, "mcap": mcap, "jumps": jumps(g),
                     **{x: g.get(x) for x in ("op_y", "op_q", "op_e", "rev_q", "q_op", "q_label", "y_label", "y_e", "debt")}})
    return {"week": wk, "n": len(rows), "good": good}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rebuild":
        print(f"저PBR2 {rebuild()}종목")
    c = current()
    print(c["week"], c["n"])
    for r in c["good"]:
        print(r["name"], r["pbr"], r["mcap"], r["jumps"], {k: round(r[k]) for k in ("op_y", "op_q", "op_e") if r.get(k) is not None})
