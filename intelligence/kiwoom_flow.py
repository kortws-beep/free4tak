"""
kiwoom_flow.py — 키움 통합(KRX+NXT) 종목 수급 장부 + 🧲 수급 연속성 (2026-12-17, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장 12-16: "정규장(KRX)만 보면 오차가 커 — 프리장·애프터장에도 외국인·기관이 꽤 움직여", "자료는 되도록 키움에서".
  → 우리 일봉 수급(kr_stock_daily_data, 한투 KRX)은 엠케이전자 12-15 외국인 +34,113인데 대장 키움 [0258] 통합은 -30,668(방향 반대).
  → 키움 ka10045(종목별기관매매추이, /api/dostk/mrkcond)는 [0258]과 한 주도 안 틀림 → 이걸로 매일 쌓음.
  · 표 flow: 날짜·종목·통합 종가·기관 순매수(주)·외국인 순매수(주)·외국인 한도소진율(%) — 관심 종목(💎와 같은 약 370)
  · 매일 20:10 뒤(NXT 애프터 끝) 리나가 최근 10일치를 다시 받아 덮어씀(정정 반영) · 처음 한 번 1년치 채움(100일씩 끝 날짜 옮기며)
대장 12-17: "3축에 이어 수급의 연속성도" + 같은 날 김태성 "이익 증가 OR 기관·외국인 수급 연속성"
  → stats()/line(): 외국인·기관 연속 순매수(매도) 일수, 20일 누적, 60일 저점 이후 누적, 최근 돌아선 날 → 평가서 🧲 줄(정보로만 —
    ✅/⚠️ 판정은 안건 19 ⑤ 수급 검증 뒤).
"""
import datetime
import os
import sqlite3
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(_HERE, "kiwoom_flow.db")
URL = "https://api.kiwoom.com/api/dostk/mrkcond"
GAP = 0.35          # 초 — 키움 일반 조회 초당 3~5회 한도 안쪽


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("""CREATE TABLE IF NOT EXISTS flow (date TEXT, code TEXT, close REAL, inst INTEGER, frgn INTEGER,
                 frgn_limit_rt REAL, updated_at TEXT, PRIMARY KEY(date, code))""")
    return c


def _num(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("+", "").strip() or 0)
    except ValueError:
        return 0.0


def parse(rows: list) -> list:
    """ka10045 stk_orgn_trde_trnsn → [(date 'YYYY-MM-DD', close, inst, frgn, limit_rt)]"""
    out = []
    for r in rows or []:
        d = str(r.get("dt") or "")
        if len(d) != 8:
            continue
        out.append((f"{d[:4]}-{d[4:6]}-{d[6:]}", abs(_num(r.get("close_pric"))), int(_num(r.get("orgn_daly_nettrde_qty"))),
                    int(_num(r.get("for_daly_nettrde_qty"))), _num(r.get("limit_exh_rt"))))
    return out


def fetch(code: str, start: str, end: str, token: str, post=None) -> list:
    """한 번 = 최근 쪽 최대 100일. start·end 'YYYYMMDD'."""
    import requests
    post = post or (lambda body: requests.post(URL, headers={"authorization": f"Bearer {token}", "api-id": "ka10045",
                                                             "Content-Type": "application/json;charset=UTF-8"},
                                               json=body, timeout=10).json())
    j = post({"stk_cd": code, "strt_dt": start, "end_dt": end, "orgn_prsm_unp_tp": "1", "for_prsm_unp_tp": "1"})
    if str(j.get("return_code", "0")) not in ("0", ""):
        raise RuntimeError(str(j.get("return_msg", ""))[:120])
    return parse(j.get("stk_orgn_trde_trnsn"))


def save(code: str, rows: list, db: str = None) -> int:
    if not rows:
        return 0
    c = _conn(db)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    c.executemany("INSERT OR REPLACE INTO flow VALUES (?,?,?,?,?,?,?)", [(d, code, cl, i, f, lr, now) for d, cl, i, f, lr in rows])
    c.commit()
    c.close()
    return len(rows)


WIDE_MCAP_EOK = 1000   # ★ 12-25 대장 "시총 1,000억 이상을 대상으로 데이터 축적" — 관심그룹 쪽(broker_view.universe)에 더함(약 1,280종목, 매일 ~11분)


def universe_wide(min_eok: float = WIDE_MCAP_EOK) -> list:
    """키움 통합 수급 매일 대상 = 관심그룹·후보·S7(broker_view.universe) + 시총 min_eok억↑(low_pbr_watch.mcap, 월요일 갱신)."""
    base = []
    try:
        import broker_view
        base = broker_view.universe()
    except Exception as e:
        print(f"⚠️ [키움 수급] 관심 대상 못 읽음: {e}")
    try:
        import low_pbr_watch
        wide = low_pbr_watch.mcap_codes(min_eok)
    except Exception as e:
        wide = []
        print(f"⚠️ [키움 수급] 시총 목록 못 읽음: {e}")
    return list(dict.fromkeys(base + wide))


def _token():
    from kiwoom_api import KiwoomAPI
    return KiwoomAPI().get_token()


def run_daily(codes: list, days: int = 10, db: str = None, token: str = None, fetch_fn=None, sleep=time.sleep) -> dict:
    """매일 20:10 뒤 — 종목마다 최근 days 거래일(달력 days*2일)을 다시 받아 덮어씀."""
    token = token or _token()
    fetch_fn = fetch_fn or fetch
    end = datetime.date.today()
    start = end - datetime.timedelta(days=days * 2)
    n, fail = 0, 0
    for code in codes:
        try:
            n += save(code, fetch_fn(code, f"{start:%Y%m%d}", f"{end:%Y%m%d}", token), db)
        except Exception as e:
            fail += 1
            if fail <= 3:
                print(f"⚠️ [키움 수급] {code} 실패: {e}")
        sleep(GAP)
    return {"codes": len(codes), "rows": n, "fail": fail}


def zero_frgn_ratio(db: str = None) -> str:
    """★ 12-29 최근 거래일(오늘 제외) 외국인 0인 종목 비율 '날짜 a/b' — 아침 보강으로 채워졌는지 확인용."""
    c = _conn(db)
    try:
        d = c.execute("SELECT MAX(date) FROM flow WHERE date < ?", (datetime.date.today().isoformat(),)).fetchone()[0]
        n, z = c.execute("SELECT COUNT(*), SUM(frgn=0) FROM flow WHERE date=?", (d,)).fetchone() if d else (0, 0)
        return f"{d} {z or 0}/{n}"
    finally:
        c.close()


def backfill(codes: list, since: str = "2025-12-17", db: str = None, token: str = None, fetch_fn=None, sleep=time.sleep) -> int:
    """처음 한 번 — 100일씩 끝 날짜를 앞으로 옮기며 since까지(이미 있는 가장 옛날 날짜 앞부터)."""
    token = token or _token()
    fetch_fn = fetch_fn or fetch
    n = 0
    for code in codes:
        c = _conn(db)
        oldest = c.execute("SELECT MIN(date) FROM flow WHERE code=?", (code,)).fetchone()[0]
        c.close()
        end = (datetime.date.fromisoformat(oldest) - datetime.timedelta(days=1)) if oldest else datetime.date.today()
        for _ in range(4):
            if end.isoformat() < since:
                break
            try:
                rows = fetch_fn(code, since.replace("-", ""), f"{end:%Y%m%d}", token)
            except Exception as e:
                print(f"⚠️ [키움 수급 과거] {code} {end}: {e}")
                break
            sleep(GAP)
            if not rows:
                break
            n += save(code, rows, db)
            end = datetime.date.fromisoformat(min(r[0] for r in rows)) - datetime.timedelta(days=1)
            if len(rows) < 100:
                break
    return n


# ── 🧲 수급 연속성 (읽기) ─────────────────────────────────
def _streak(vals: list) -> int:
    """최근부터 같은 부호 연속 일수(+면 매수, -면 매도, 0이면 0). vals = 최근이 앞."""
    if not vals or vals[0] == 0:
        return 0
    sign = 1 if vals[0] > 0 else -1
    k = 0
    for v in vals:
        if v * sign > 0:
            k += 1
        else:
            break
    return k * sign


def stats(code: str, day: str = None, db: str = None, shares: float = None) -> dict:
    """{'n','frgn_streak','inst_streak','frgn20','inst20','frgn_since_low','low_date','turn','limit_rt','shares'}"""
    try:
        c = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
        q = "SELECT date, close, inst, frgn, frgn_limit_rt FROM flow WHERE code=?" + (" AND date<=?" if day else "") + " ORDER BY date DESC LIMIT 60"
        rows = c.execute(q, (code, day) if day else (code,)).fetchall()
        c.close()
    except Exception:
        return {"n": 0}
    if not rows:
        return {"n": 0}
    fr, ins = [r[3] for r in rows], [r[2] for r in rows]
    low_i = min(range(len(rows)), key=lambda i: rows[i][1] or 9e18)
    out = {"n": len(rows), "date": rows[0][0], "frgn_streak": _streak(fr), "inst_streak": _streak(ins),
           "frgn_today": fr[0], "inst_today": ins[0], "frgn20": sum(fr[:20]), "inst20": sum(ins[:20]),
           "low_date": rows[low_i][0], "frgn_since_low": sum(fr[:low_i + 1]), "limit_rt": rows[0][4], "shares": shares}
    # 돌아선 날: 오늘 부호가 어제까지 이어진 반대 흐름과 다르면(예: 7일 매수 뒤 첫 매도)
    if len(fr) > 1 and fr[0] and _streak(fr[1:]) and (fr[0] > 0) != (_streak(fr[1:]) > 0):
        out["turn"] = {"days": abs(_streak(fr[1:])), "was": "매수" if _streak(fr[1:]) > 0 else "매도", "qty": fr[0],
                       "built": sum(fr[1:1 + abs(_streak(fr[1:]))])}
    return out


def _q(n: float) -> str:
    a = abs(n)
    s = f"{a / 10000:.1f}만" if a >= 10000 else f"{a:,.0f}"
    return ("+" if n > 0 else "-" if n < 0 else "") + s + "주"


def _days(k: int) -> str:
    return "오늘" if abs(k) == 1 else f"{abs(k)}일 연속"


def line(s: dict) -> str:
    """🧲 한 줄(정보). 데이터 없으면 ''."""
    if not s or not s.get("n"):
        return ""
    parts = []
    fs, is_ = s.get("frgn_streak", 0), s.get("inst_streak", 0)
    t = s.get("turn")
    if t:
        part = f"외국인 {t['days']}일 연속 {t['was']} 뒤 {s['date'][5:]} 처음 {'매도' if t['qty'] < 0 else '매수'}({_q(t['qty'])})"
        if t["was"] == "매수" and t["built"] > 0:
            part += f" — 쌓은 {_q(t['built'])} 중 {abs(t['qty']) / t['built'] * 100:.0f}%"
        parts.append(part)
    elif fs:
        parts.append(f"외국인 {_days(fs)} {'순매수' if fs > 0 else '순매도'}")
    if is_:
        parts.append(f"기관 {_days(is_)} {'순매수' if is_ > 0 else '순매도'}")
    parts.append(f"20일 외국인 {_q(s.get('frgn20', 0))}·기관 {_q(s.get('inst20', 0))}")
    if s.get("low_date") and s["low_date"] != s["date"]:
        parts.append(f"60일 저점({s['low_date'][5:]}) 뒤 외국인 {_q(s.get('frgn_since_low', 0))}")
    if s.get("shares") and s.get("frgn20"):
        parts.append(f"(20일 외국인 = 상장주식의 {s['frgn20'] / s['shares'] * 100:+.2f}%)")
    return "🧲 " + " · ".join(parts) + " — 키움 통합(KRX+NXT)"


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "core"))
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(_HERE), ".env"))
    codes = universe_wide()
    if len(sys.argv) > 1 and sys.argv[1] == "backfill":
        print("과거 채움", backfill(codes), "줄")
    elif len(sys.argv) > 1 and sys.argv[1] == "line":
        print(line(stats(sys.argv[2])))
    else:
        print(run_daily(codes))
