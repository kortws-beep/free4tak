"""
ls_market_flow.py — 18:30 시장 투자자 수급(코스피·코스닥)을 LS로 옮기기 전 '병행 수집 + 네이버 대조' (2027-01-02, 대장 01-01 확정 ③ 3순위)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
지금 18:30 `market_flow.py`는 네이버에서 시장별 개인·외국인·기관 순매수(억 원)를 받는데, 01-02 실측으로 **네이버 = KRX만**이고
NXT(프리·애프터)가 통째로 빠짐 — 12-30 코스피 NXT만 개인 +4,531억·외국인 -2,425억·기관 -1,959억.
LS t1665(`/stock/chart`, 기간별 투자자 매매추이)는 거래소를 골라 받을 수 있어 **K(KRX)·N(NXT)·U(통합 = K+N, 1억까지 일치)** 세 갈래로 쌓는다.
  · 칸(억 원, sa_*): 개인 08 · 외국인 17 · 기관계 18 · 금융투자 01 · 투신 03 · 연기금 06 · 사모 00 · 은행 04 · 보험 02 · 기타법인 07
  · 언제: 리나 18:30 네이버 수집 바로 뒤 · 최근 5일 덮어쓰기(잠정값 바로잡힘) · 대조 = 그날 네이버 ↔ LS K 차이(억)
읽기 전용(주문 0) · 날씨판·봇엔 아직 안 씀(1~2주 병행 뒤 대장 OK로 이관).
"""
import datetime
import os
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_BASE, "core"))
DB = os.path.join(_HERE, "ls_market_flow.db")
NAVER_DB = os.path.join(_BASE, "lina_bot", "three_month_leader_log.db")
MARKETS = {"KOSPI": ("1", "001"), "KOSDAQ": ("2", "301")}
SA = {"personal": "sa_08", "foreign_": "sa_17", "institution": "sa_18", "fin_inv": "sa_01", "trust": "sa_03", "pension": "sa_06",
      "samo": "sa_00", "bank": "sa_04", "insur": "sa_02", "etc_corp": "sa_07"}


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS market_investor (date TEXT, market TEXT, exch TEXT, " + ", ".join(f"{k} REAL" for k in SA)
              + ", updated_at TEXT, PRIMARY KEY(date, market, exch))")
    c.execute("CREATE TABLE IF NOT EXISTS cmp (date TEXT, market TEXT, naver_personal REAL, ls_k_personal REAL, naver_foreign REAL, "
              "ls_k_foreign REAL, naver_inst REAL, ls_k_inst REAL, nxt_foreign REAL, nxt_inst REAL, created_at TEXT, PRIMARY KEY(date, market))")
    return c


def _f(v) -> float:
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def fetch(ls, market: str, exch: str, fromdt: str, todt: str) -> list:
    mk, up = MARKETS[market]
    j, _ = ls.tr("/stock/chart", "t1665", {"t1665InBlock": {"market": mk, "upcode": up, "gubun2": "1", "gubun3": "1",
                                                             "from_date": fromdt, "to_date": todt, "exchgubun": exch}})
    out = []
    for r in (j or {}).get("t1665OutBlock1") or []:
        d = str(r.get("date") or "")
        if len(d) == 8:
            out.append({"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", **{k: _f(r.get(v)) for k, v in SA.items()}})
    return out


def run(day: str = None, back_days: int = 7, ls=None, db: str = None) -> dict:
    day = day or datetime.date.today().isoformat()
    d = datetime.date.fromisoformat(day)
    fromdt, todt = (d - datetime.timedelta(days=back_days)).strftime("%Y%m%d"), d.strftime("%Y%m%d")
    if ls is None:
        from ls_api import LSApi
        ls = LSApi(gap=0.3)
    c = _conn(db)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    for m in MARKETS:
        for ex in ("K", "N", "U"):
            rows = fetch(ls, m, ex, fromdt, todt)
            c.executemany("INSERT OR REPLACE INTO market_investor VALUES (?,?,?," + ",".join("?" * len(SA)) + ",?)",
                          [(r["date"], m, ex, *[r[k] for k in SA], now) for r in rows])
            n += len(rows)
    c.commit()
    c.close()
    return {"rows": n}


def compare(day: str, db: str = None, naver_db: str = None) -> list:
    """그날 네이버(KRX) ↔ LS K 차이 + NXT 몫(외국인·기관) → cmp 표. [{market, ...}]"""
    c = _conn(db)
    out = []
    try:
        nv = sqlite3.connect(f"file:{naver_db or NAVER_DB}?mode=ro", uri=True, timeout=5)
        nrows = {m: (p, f, i) for m, p, f, i in nv.execute("SELECT market, personal, foreign_, institution FROM market_investor WHERE date=?",
                                                          (day,))}
        nv.close()
    except sqlite3.Error:
        nrows = {}
    now = datetime.datetime.now().isoformat(timespec="seconds")
    for m in MARKETS:
        k = c.execute("SELECT personal, foreign_, institution FROM market_investor WHERE date=? AND market=? AND exch='K'", (day, m)).fetchone()
        nx = c.execute("SELECT foreign_, institution FROM market_investor WHERE date=? AND market=? AND exch='N'", (day, m)).fetchone()
        n = nrows.get(m)
        if not k:
            continue
        row = (day, m, n[0] if n else None, k[0], n[1] if n else None, k[1], n[2] if n else None, k[2],
               nx[0] if nx else None, nx[1] if nx else None, now)
        c.execute("INSERT OR REPLACE INTO cmp VALUES (?,?,?,?,?,?,?,?,?,?,?)", row)
        out.append({"market": m, "naver_vs_lsK_foreign": (round(n[1] - k[1]) if n else None), "nxt_foreign": nx[0] if nx else None,
                    "nxt_inst": nx[1] if nx else None})
    c.commit()
    c.close()
    return out


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    print(run(sys.argv[1] if len(sys.argv) > 1 else None, back_days=14))
