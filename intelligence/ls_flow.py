"""
ls_flow.py — 20:10 통합 수급을 LS로 옮기기 전 '병행 수집 + 키움 대조' (2027-01-02, 대장 01-01 3사 역할 분담 확정 ②)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
지금 20:10 키움(ka10045)으로 받는 종목별 기관·외국인 수급을 1월 중순 LS로 옮기기로 함(docs/DATA_ROLES_3SA.md).
옮기기 전 2주 동안 같은 종목을 LS로도 받아 나란히 쌓고, 매일 키움과 숫자가 얼마나 같은지 한 줄씩 남긴다.
  · 자료: LS t1717(종목별 외인·기관 상세, 통합 exchgubun=U, gubun=0 = 그날 순매수 — 01-02 실측: 키다리 12-28 기관 19,504·등록외국인 11,142·외인계 11,253)
          기간 지정이라 한 종목 최근 며칠 = 0.14초(t1702는 750일이 한 번에 와 1.5초)
  · 칸: 외인계(tjj0016 — 대장 01-01 대표 칸) · 등록외국인(tjj0009) · 기관계(tjj0018) · 금융투자·투신·연기금·개인·사모·기타법인
  · 종목: 키움 20:10과 같은 목록(kiwoom_flow.universe_wide — 관심그룹·후보·S7 + 시총 1,000억↑, 약 1,300)
  · 언제: 리나 18:00(그날 외국인은 LS에 15:37이면 있음 · 당일 부각·테마 수집 끝난 뒤라 LS 호출 안 겹침) · 약 5~8분
  · 대조(cmp): 직전 거래일(키움도 07:00 보강이 끝난 값)을 종목별로 맞춰 '완전히 같은 비율' — 기관 / 외국인(키움 ↔ LS 등록 · LS 외인계)
  · ★ 01-02 **KRX만(K)도 나란히** → 표 flow_k(칸 같음): 아라 #56 — 신호는 K가 D+20 조금 더 좋음(NXT 애프터 소량 매도가 정규장 기관 매수를
    끊음) · 지금 키움 값도 KRX만이라 연속성 같음 → 이관 뒤 신호는 당분간 K, U는 나란히(#59 flow-k 2차로 확정) · 호출 2배(약 +5분)
읽기 전용 TR만(주문 0) · 운영 매매엔 아직 안 씀(이관은 2주 대조 뒤, 대장 OK).
"""
import datetime
import os
import sqlite3
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_BASE, "core"))
DB = os.path.join(_HERE, "ls_flow.db")
KW_DB = os.path.join(_HERE, "kiwoom_flow.db")
COLS = ("inst", "frgn_total", "frgn_reg", "fin_inv", "trust", "pension", "retail", "samo", "etc_corp")
TJJ = {"inst": "tjj0018_vol", "frgn_total": "tjj0016_vol", "frgn_reg": "tjj0009_vol", "fin_inv": "tjj0001_vol", "trust": "tjj0003_vol",
       "pension": "tjj0006_vol", "retail": "tjj0008_vol", "samo": "tjj0000_vol", "etc_corp": "tjj0007_vol"}


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS flow (date TEXT, code TEXT, close REAL, volume REAL, " + ", ".join(f"{k} REAL" for k in COLS)
              + ", updated_at TEXT, PRIMARY KEY(date, code))")
    c.execute("CREATE TABLE IF NOT EXISTS flow_k (date TEXT, code TEXT, close REAL, volume REAL, " + ", ".join(f"{k} REAL" for k in COLS)
              + ", updated_at TEXT, PRIMARY KEY(date, code))")             # ★ 01-02 KRX만(exchgubun=K)
    c.execute("CREATE TABLE IF NOT EXISTS cmp (date TEXT PRIMARY KEY, n INT, inst_same REAL, frgn_reg_same REAL, frgn_total_same REAL, "
              "kw_frgn_zero REAL, created_at TEXT)")
    return c


def _f(v) -> float:
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def fetch(ls, code: str, fromdt: str, todt: str, exch: str = "U") -> list:
    """LS t1717 → [{date 'YYYY-MM-DD', close, volume, inst, frgn_total, ...}] (그날 순매수, 수량). exch U=통합 · K=KRX만."""
    j, _ = ls.tr("/stock/frgr-itt", "t1717", {"t1717InBlock": {"shcode": code, "gubun": "0", "fromdt": fromdt, "todt": todt,
                                                                "exchgubun": exch}})
    out = []
    for r in (j or {}).get("t1717OutBlock") or []:
        d = str(r.get("date") or "")
        if len(d) != 8:
            continue
        row = {"date": f"{d[:4]}-{d[4:6]}-{d[6:]}", "close": _f(r.get("close")), "volume": _f(r.get("volume"))}
        row.update({k: _f(r.get(v)) for k, v in TJJ.items()})
        out.append(row)
    return out


def run_daily(codes: list, day: str = None, back_days: int = 10, ls=None, db: str = None) -> dict:
    """최근 back_days(달력) 안 날짜를 종목마다 받아 덮어씀(그날 잠정값이 다음 날 바뀌어도 최신으로)."""
    day = day or datetime.date.today().isoformat()
    d = datetime.date.fromisoformat(day)
    fromdt, todt = (d - datetime.timedelta(days=back_days)).strftime("%Y%m%d"), d.strftime("%Y%m%d")
    if ls is None:
        from ls_api import LSApi
        ls = LSApi(gap=0.25)
    c = _conn(db)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n_rows, n_k, fail, t0 = 0, 0, 0, time.time()
    for code in codes:
        for exch, table in (("U", "flow"), ("K", "flow_k")):
            try:
                rows = fetch(ls, code, fromdt, todt, exch)
            except Exception:
                fail += 1
                continue
            c.executemany(f"INSERT OR REPLACE INTO {table} VALUES (?,?,?,?," + ",".join("?" * len(COLS)) + ",?)",
                          [(r["date"], code, r["close"], r["volume"], *[r[k] for k in COLS], now) for r in rows])
            if exch == "U":
                n_rows += len(rows)
            else:
                n_k += len(rows)
    c.commit()
    c.close()
    return {"codes": len(codes), "rows": n_rows, "rows_k": n_k, "fail": fail, "sec": round(time.time() - t0, 1)}


def compare(day: str, db: str = None, kw_db: str = None) -> dict:
    """그날 키움 ↔ LS 종목별 '완전히 같은' 비율(%) — 기관 / 외국인(키움 vs LS 등록외국인 · LS 외인계). cmp 표에 한 줄."""
    c = _conn(db)
    try:
        c.execute("ATTACH DATABASE ? AS kw", (f"file:{kw_db or KW_DB}?mode=ro",))
    except sqlite3.Error:
        c.close()
        return {}
    rows = c.execute("SELECT l.inst, k.inst, l.frgn_reg, l.frgn_total, k.frgn FROM flow l JOIN kw.flow k ON k.code=l.code AND k.date=l.date "
                     "WHERE l.date=?", (day,)).fetchall()
    if not rows:
        c.close()
        return {}
    n = len(rows)
    pct = lambda k: round(k / n * 100, 1)
    res = {"date": day, "n": n, "inst_same": pct(sum(1 for r in rows if r[0] == r[1])),
           "frgn_reg_same": pct(sum(1 for r in rows if r[2] == r[4])), "frgn_total_same": pct(sum(1 for r in rows if r[3] == r[4])),
           "kw_frgn_zero": pct(sum(1 for r in rows if not r[4]))}
    c.execute("INSERT OR REPLACE INTO cmp VALUES (?,?,?,?,?,?,?)", (day, n, res["inst_same"], res["frgn_reg_same"], res["frgn_total_same"],
                                                                res["kw_frgn_zero"], datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()
    return res


def prev_trading_day(day: str, db: str = None):
    """LS 수급에 있는 날짜 중 day 앞 마지막 날(휴장 자동 반영)."""
    try:
        c = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
        r = c.execute("SELECT MAX(date) FROM flow WHERE date<?", (day,)).fetchone()
        c.close()
        return r[0] if r else None
    except sqlite3.Error:
        return None


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    import kiwoom_flow
    print(run_daily(kiwoom_flow.universe_wide()))
