"""
low_pbr_watch.py — '주가 누르기 방지법' 대상 중 질 좋은 저PBR 추적 (2026-12-03, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-03): "다 추적하지는 말고 꾸준히 어느 정도 이익을 내고 규모가 일정 이상인 기업만 추적하다가 어느 정도 검증이 되면
그때 방패 한 자리 주자." + "2028-01-01 시행이지만 기업들이 그때까지 올려서 0.8 이상을 맞춰야 한다는 점도 감안".
  · 고르는 기준(매주 월요일 다시): PBR 0.8 미만 · 최근 3년(실적) 영업이익 모두 흑자 · 시가총액 3,000억 이상 — 숫자는 위 상수
  · 매일(거래일 16:40): 목록 종목 종가·PBR 기록 + 주주환원 공시(자사주 취득·소각·배당·기업가치 제고) 찾아 기록(kind_disclosure.db)
  · 리나 `!저PBR`: 목록·구간(0.5↓/0.5~0.8)·0.8 넘은 종목·최근 환원 공시·추적 시작 뒤 성적(시장 대비)
  · 매매·방패 연결 안 함(검증용). 검증 근거: backtest/low_pbr_full_check.py(2024 밸류업 선례·방패 효과)
저장: intelligence/low_pbr_watch.db (picks 주별 목록 · daily 매일 값 · returns 환원 공시)
"""
import concurrent.futures as cf
import datetime
import json
import os
import re
import sqlite3
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
DB = os.path.join(_HERE, "low_pbr_watch.db")
MASTER_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
KIND_DB = os.path.join(_HERE, "kind_disclosure.db")
UA = {"User-Agent": "Mozilla/5.0"}
PBR_MAX, MCAP_MIN_EOK, PROFIT_YEARS = 0.8, 3000, 3
SKIP = re.compile(r"스팩|리츠|우$|우B$|우C$|\d우|ETN|인프라")
NOT_RETURN = re.compile(r"코넥스|해지|처분|자회사의")   # 신탁 해지·자사주 처분은 환원 아님, 자회사 공시는 본인 아님
RETURN_PAT = re.compile(r"자기주식\s*(취득|소각)|주식\s*소각|자사주|현금ㆍ현물\s*배당|현금.?배당|분기배당|기업가치\s*제고|주주환원")


def _conn(db=None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS picks (week TEXT, code TEXT, name TEXT, pbr REAL, mcap_eok REAL, op TEXT, "
              "PRIMARY KEY(week, code))")
    c.execute("CREATE TABLE IF NOT EXISTS daily (date TEXT, code TEXT, close REAL, pbr REAL, PRIMARY KEY(date, code))")
    c.execute("CREATE TABLE IF NOT EXISTS returns (acptno TEXT PRIMARY KEY, date TEXT, code TEXT, company TEXT, title TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS mcap (week TEXT, code TEXT, name TEXT, mcap_eok REAL, PRIMARY KEY(week, code))")
    return c


def _num(v):
    try:
        s = str(v).replace(",", "").replace("배", "").replace("원", "").strip()
        return float(s)
    except (TypeError, ValueError):
        return None


def _mcap_eok(s: str):
    """'1조 8,845억' → 18845."""
    if not s:
        return None
    s = s.replace(",", "").replace(" ", "")
    jo = re.search(r"([\d.]+)조", s)
    eok = re.search(r"([\d.]+)억", s)
    v = (float(jo.group(1)) * 10000 if jo else 0) + (float(eok.group(1)) if eok else 0)
    return v or None


def _get(u):
    return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=10).read())


def profile(code: str) -> dict:
    """네이버: PBR·시총·BPS(지금) + 연간 영업이익(실적 연도만)."""
    d = _get(f"https://m.stock.naver.com/api/stock/{code}/integration")
    t = {x.get("code"): x.get("value") for x in d.get("totalInfos", [])}
    out = {"pbr": _num(t.get("pbr")), "bps": _num(t.get("bps")), "mcap": _mcap_eok(t.get("marketValue"))}
    fi = (_get(f"https://m.stock.naver.com/api/stock/{code}/finance/annual").get("financeInfo") or {})
    act = [x["key"] for x in fi.get("trTitleList") or [] if x.get("isConsensus") != "Y"]
    row = next((r for r in fi.get("rowList") or [] if r.get("title") == "영업이익"), {})
    out["op"] = {k[:4]: _num((row.get("columns") or {}).get(k, {}).get("value")) for k in act}
    return out


def qualifies(p: dict) -> bool:
    ops = [v for _, v in sorted((p.get("op") or {}).items())][-PROFIT_YEARS:]
    return (p.get("pbr") is not None and 0 < p["pbr"] < PBR_MAX and (p.get("mcap") or 0) >= MCAP_MIN_EOK
            and len(ops) == PROFIT_YEARS and all(v is not None and v > 0 for v in ops))


def rebuild(today: str = None, fetch=profile, db=None) -> int:
    """전체 상장사 다시 훑어 이번 주 목록 저장 → 종목 수."""
    today = today or datetime.date.today().isoformat()
    con = sqlite3.connect(f"file:{MASTER_DB}?mode=ro", uri=True)
    master = {c: n for c, n in con.execute("SELECT code, name FROM kr_stock_master") if not SKIP.search(n)}
    con.close()

    def one(c):
        try:
            return c, fetch(c)
        except Exception:
            return c, None
    rows, caps = [], []
    with cf.ThreadPoolExecutor(8) as ex:
        for c, p in ex.map(one, list(master)):
            if p and p.get("mcap"):
                caps.append((c, master[c], p["mcap"]))
            if p and qualifies(p):
                rows.append((today, c, master[c], p["pbr"], p["mcap"], json.dumps(p["op"])))
    c = _conn(db)
    c.executemany("INSERT OR REPLACE INTO picks VALUES (?,?,?,?,?,?)", rows)
    c.commit()
    c.close()
    save_mcaps(caps, today, db)       # ★ 12-25 전 종목 시총도 같이(키움 통합 수급 대상 = 시총 1,000억↑, 대장)
    return len(rows)


def save_mcaps(rows: list, week: str = None, db=None) -> int:
    """전 종목 시가총액 [(code, name, 억)] 이번 주 저장 → 줄 수."""
    if not rows:
        return 0
    week = week or datetime.date.today().isoformat()
    c = _conn(db)
    c.executemany("INSERT OR REPLACE INTO mcap VALUES (?,?,?,?)", [(week, cd, nm, v) for cd, nm, v in rows])
    c.commit()
    c.close()
    return len(rows)


def mcap_codes(min_eok: float = 1000, db=None) -> list:
    """최근 주 시총 min_eok억↑ 종목 코드(큰 순)."""
    try:
        c = _conn(db)
        w = c.execute("SELECT MAX(week) FROM mcap").fetchone()[0]
        out = [r[0] for r in c.execute("SELECT code FROM mcap WHERE week=? AND mcap_eok>=? ORDER BY mcap_eok DESC",
                                       (w, min_eok))] if w else []
        c.close()
        return out
    except sqlite3.Error:
        return []


def current(db=None) -> list:
    c = _conn(db)
    w = c.execute("SELECT MAX(week) FROM picks").fetchone()[0]
    rows = c.execute("SELECT code, name, pbr, mcap_eok FROM picks WHERE week=?", (w,)).fetchall() if w else []
    c.close()
    return rows


def last_close(db=None) -> dict:
    """{code: 가장 최근 기록 종가} — 대시보드 저PBR 카드가 NXT 없는 종목을 프리장·애프터에 전 거래일 종가로 쓸 때(12-08)."""
    c = _conn(db)
    rows = c.execute("SELECT code, close FROM daily d WHERE date=(SELECT MAX(date) FROM daily d2 WHERE d2.code=d.code)").fetchall()
    c.close()
    return {code: cl for code, cl in rows if cl}


def daily(today: str = None, fetch=profile, db=None) -> int:
    """목록 종목 오늘 종가·PBR + 주주환원 공시 기록."""
    today = today or datetime.date.today().isoformat()
    picks = current(db)
    if not picks:
        return 0
    from urllib.request import urlopen

    def one(code):
        try:
            d = json.loads(urlopen(urllib.request.Request(
                f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code}", headers=UA), timeout=8).read())["datas"][0]
            return code, _num(d.get("closePrice"))
        except Exception:
            return code, None
    pbr0 = {c: p for c, _, p, _ in picks}
    c = _conn(db)
    # ★ 12-08 아라 3-3: 기준 종가를 '맨 처음 기록한 날'로 잡아, 월요일에 PBR을 새로 받은 뒤에도 그 전 상승분이 한 번 더 곱해졌음
    #   → 이번 주 목록을 만든 날(week) 이후 첫 기록 종가를 기준으로
    week = c.execute("SELECT MAX(week) FROM picks").fetchone()[0] or ""
    first = {code: cl for code, cl in c.execute(
        "SELECT code, close FROM daily d WHERE date=(SELECT MIN(date) FROM daily d2 WHERE d2.code=d.code AND d2.date>=?)", (week,))}
    with cf.ThreadPoolExecutor(8) as ex:
        got = list(ex.map(one, [p[0] for p in picks]))
    n = 0
    for code, cl in got:
        if not cl:
            continue
        # PBR 근사: 목록 만들 때 PBR × (오늘 종가 / 처음 기록 종가) — BPS는 분기마다만 바뀜
        base = first.get(code)
        pb = pbr0[code] * (cl / base) if base else pbr0[code]
        c.execute("INSERT OR REPLACE INTO daily VALUES (?,?,?,?)", (today, code, cl, round(pb, 3)))
        n += 1
    try:
        k = sqlite3.connect(f"file:{KIND_DB}?mode=ro", uri=True)
        codes = [p[0] for p in picks]
        q = ",".join("?" * len(codes))
        for acptno, date, code, comp, title in k.execute(
                f"SELECT acptno, date, code, company, title FROM disc WHERE code IN ({q}) AND date >= ?", codes + ["2026-12-01"]):
            if RETURN_PAT.search(title or "") and not NOT_RETURN.search(title or ""):
                c.execute("INSERT OR IGNORE INTO returns VALUES (?,?,?,?,?)", (acptno, date, code, comp, title))
        k.close()
    except Exception as e:
        print(f"⚠️ [저PBR] 공시 확인 실패: {e}")
    c.commit()
    c.close()
    return n


def report(db=None) -> str:
    picks = current(db)
    if not picks:
        return "📉 저PBR 추적 목록 아직 없음 — 월요일 16:40에 처음 만들어요(또는 누리가 수동으로)"
    c = _conn(db)
    names = {p[0]: p[1] for p in picks}
    d0 = c.execute("SELECT MIN(date) FROM daily").fetchone()[0]
    d1 = c.execute("SELECT MAX(date) FROM daily").fetchone()[0]
    perf, crossed = [], []
    if d0 and d1:
        a = dict(c.execute("SELECT code, close FROM daily WHERE date=?", (d0,)).fetchall())
        b = dict(c.execute("SELECT code, pbr FROM daily WHERE date=?", (d1,)).fetchall())
        bc = dict(c.execute("SELECT code, close FROM daily WHERE date=?", (d1,)).fetchall())
        perf = [(bc[k] / a[k] - 1) * 100 for k in a if k in bc and a[k]]
        crossed = [names.get(k, k) for k, v in b.items() if v and v >= PBR_MAX]
    ret = c.execute("SELECT date, company, title FROM returns ORDER BY date DESC LIMIT 8").fetchall()
    c.close()
    low5 = sum(1 for p in picks if p[2] < 0.5)
    L = [f"📉 **저PBR 추적** (PBR<{PBR_MAX} · 3년 연속 영업흑자 · 시총 {MCAP_MIN_EOK:,}억↑) — {len(picks)}종목 "
         f"(0.5↓ {low5} · 0.5~0.8 {len(picks) - low5})"]
    top = sorted(picks, key=lambda p: -p[3])[:10]
    L.append("   큰 순: " + ", ".join(f"{n}({p:.2f})" for _, n, p, _ in top))
    if perf:
        L.append(f"   추적 {d0}~{d1}: 평균 {sum(perf) / len(perf):+.1f}% ({len(perf)}종목)")
    if crossed:
        L.append(f"   ✅ PBR 0.8 넘은 종목: {', '.join(crossed[:10])}")
    if ret:
        L.append("   💰 주주환원 공시: " + " · ".join(f"{d[5:]} {co}({t[:14]})" for d, co, t in ret))
    L.append("   (검증 중 — 방패 연결은 대장이 정할 때. 선례: 2024 밸류업은 PBR<0.5 효과, 이번 법은 2028 마감이라 0.6~0.8이 움직이기 쉬움)")
    return "\n".join(L)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "rebuild":
        print(rebuild(), "종목")
    print(daily(), "종목 기록")
    print(report())
