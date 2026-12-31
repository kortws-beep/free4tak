"""
ls_minute.py — 매수 타점 분석용 1분봉 매일 쌓기 (2026-12-31, 대장 "매수는 일봉과 분봉을 같이 봐야 시점이 나와")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
매수 터널이 '산다/기다린다/건너뛴다'를 판정한 순간이 좋은 타점이었는지 보려면 그날 1분봉(가격·거래량)이 필요하다.
LS·한투 1분봉은 약 1년만 남아(12-31 누리 실측: LS는 2026-01-06쯤부터) 그날그날 받아 두지 않으면 사라진다.
  · 대상(그날): 🚇 매수 터널 판정 종목(실제 + 👻 그림자) + 신호 종목(리나 16:05 signal_targets — 검색식·봇 후보·매수)
               + ⚡ 당일 부각 카드 종목(cards) — 그리고 앞 2거래일 대상도 계속 따라감(신호 날 포함 3거래일)
  · 자료: LS t8412 1분봉(시·고·저·종·거래량·거래대금) **09:01~20:00(정규장+애프터, 프리장은 LS 차트에 없음 — 12-31 실측)** — 대장 원칙 "세 곳 다 있으면 LS"
  · 저장: M.2(빠른 NVMe) /mnt/old/data/minute/ls_minute_1m.db — ★ M.2가 안 붙어 있으면(부팅 nofail) 아무것도 안 쓰고 알림만
  · 언제: 리나 20:25(애프터장 20:00 끝난 뒤) · 하루 200종목 안팎 ≈ 8분 · 읽기 전용 TR만(주문 0)
"""
import datetime
import json
import os
import sqlite3
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_BASE, "core"))

MOUNT = "/mnt/old"
DATA_DIR = os.path.join(MOUNT, "data", "minute")
DB = os.path.join(DATA_DIR, "ls_minute_1m.db")
TUNNEL_DB = os.path.join(_HERE, "buy_tunnel.db")
SIGNAL_DB = os.path.join(_BASE, "backtest", "data", "minute_cache.db")
HOT_DB = os.path.join(_HERE, "hot_pick.db")
FOLLOW_DAYS = 2                          # 신호 날 뒤 2거래일 더(신호 날 포함 3거래일)
MAX_CODES = 400                          # 혹시 대상이 폭주해도 하루 상한


def storage_ok(mount: str = MOUNT, data_dir: str = DATA_DIR) -> bool:
    """M.2가 실제로 붙어 있고 폴더가 있을 때만 True — 안 붙은 날 빈 /mnt/old(메인 SSD)에 쓰지 않게."""
    return os.path.ismount(mount) and os.path.isdir(os.path.dirname(data_dir))


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS bars (code TEXT, date TEXT, time TEXT, open REAL, high REAL, low REAL, close REAL, "
              "vol REAL, value REAL, PRIMARY KEY(code, date, time))")
    c.execute("CREATE TABLE IF NOT EXISTS targets (day TEXT, code TEXT, why TEXT, PRIMARY KEY(day, code, why))")
    c.execute("CREATE TABLE IF NOT EXISTS done (code TEXT, date TEXT, rows INT, at TEXT, PRIMARY KEY(code, date))")
    return c


def targets_for(day: str, tunnel_db: str = None, signal_db: str = None, hot_db: str = None) -> dict:
    """그날 새 대상 {code: set(이유)} — 어느 자료를 못 읽어도 나머지로 계속."""
    out = {}

    def add(code, why):
        code = str(code or "").strip()
        if len(code) == 6:
            out.setdefault(code, set()).add(why)
    try:
        c = _ro(tunnel_db or TUNNEL_DB)
        for code, bot in c.execute("SELECT DISTINCT code, bot FROM tunnel_log WHERE day=?", (day,)):
            add(code, "터널그림자" if str(bot).endswith("_shadow") else "터널")
        c.close()
    except sqlite3.Error:
        pass
    try:
        c = _ro(signal_db or SIGNAL_DB)
        for code, src in c.execute("SELECT DISTINCT code, source FROM signal_targets WHERE signal_date=?", (day,)):
            add(code, "신호:" + str(src).split(":")[0][:20])
        c.close()
    except sqlite3.Error:
        pass
    try:
        c = _ro(hot_db or HOT_DB)
        for kind, payload in c.execute("SELECT kind, payload FROM cards WHERE date=?", (day,)):
            try:
                for r in (json.loads(payload or "{}").get("rows") or []):
                    add(r.get("code"), "부각:" + str(kind).replace("_now", ""))
            except ValueError:
                continue
        c.close()
    except sqlite3.Error:
        pass
    return out


def fetch_day(ls, code: str, day: str, pages: int = 4) -> list:
    """LS t8412 그날 1분봉(08:00~20:00) — 끝 날짜를 그날로 두고 500줄씩 그날이 끝날 때까지."""
    ymd = day.replace("-", "")
    rows, cd, ct, key = [], "", "", ""
    for p in range(pages):
        j, key = ls.tr("/stock/chart", "t8412", {"t8412InBlock": {
            "shcode": code, "ncnt": 1, "qrycnt": 500, "nday": "0", "sdate": "", "stime": "", "edate": ymd, "etime": "",
            "cts_date": cd, "cts_time": ct, "comp_yn": "N"}}, cont_key=key, cont=p > 0)
        got = (j or {}).get("t8412OutBlock1") or []
        rows += [r for r in got if r.get("date") == ymd]
        ob = (j or {}).get("t8412OutBlock") or {}
        cd, ct = ob.get("cts_date", ""), ob.get("cts_time", "")
        if not got or not cd or min(r.get("date", ymd) for r in got) < ymd:
            break
    return rows


def run(day: str = None, ls=None, db: str = None, tunnel_db: str = None, signal_db: str = None, hot_db: str = None,
        check_storage: bool = True) -> dict:
    day = day or datetime.date.today().isoformat()
    if check_storage and not storage_ok():
        return {"ok": False, "msg": f"M.2({MOUNT})가 안 붙어 있어 쓰지 않음", "codes": 0, "rows": 0}
    if db is None:
        os.makedirs(DATA_DIR, exist_ok=True)
    c = _conn(db)
    new = targets_for(day, tunnel_db, signal_db, hot_db)
    if not new:                                    # 휴장일·자료 없는 날 — 앞날 대상도 안 부름(그날 분봉이 없으니)
        c.close()
        return {"ok": True, "day": day, "skip": "오늘 새 대상 없음(휴장?)", "codes": 0, "rows": 0}
    c.executemany("INSERT OR IGNORE INTO targets VALUES (?,?,?)", [(day, k, w) for k, ws in new.items() for w in ws])
    c.commit()
    prev = [r[0] for r in c.execute("SELECT DISTINCT day FROM targets WHERE day<? ORDER BY day DESC LIMIT ?", (day, FOLLOW_DAYS))]
    codes = set(new)
    if prev:
        q = "SELECT DISTINCT code FROM targets WHERE day IN (%s)" % ",".join("?" * len(prev))
        codes |= {r[0] for r in c.execute(q, prev)}
    done = {r[0] for r in c.execute("SELECT code FROM done WHERE date=?", (day,))}
    todo = sorted(codes - done)[:MAX_CODES]
    if ls is None:
        from ls_api import LSApi
        ls = LSApi(gap=0.3)
    n_rows, fail, t0 = 0, 0, time.time()
    for code in todo:
        try:
            rows = fetch_day(ls, code, day)
        except Exception:
            fail += 1
            continue
        c.executemany("INSERT OR REPLACE INTO bars VALUES (?,?,?,?,?,?,?,?,?)",
                      [(code, day, r["time"][:4], float(r.get("open") or 0), float(r.get("high") or 0), float(r.get("low") or 0),
                        float(r.get("close") or 0), float(r.get("jdiff_vol") or 0), float(r.get("value") or 0)) for r in rows])
        c.execute("INSERT OR REPLACE INTO done VALUES (?,?,?,?)", (code, day, len(rows), datetime.datetime.now().isoformat(timespec="seconds")))
        c.commit()
        n_rows += len(rows)
    c.close()
    return {"ok": True, "day": day, "new_targets": len(new), "follow_days": prev, "codes": len(todo), "rows": n_rows, "fail": fail,
            "sec": round(time.time() - t0, 1)}


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    print(run(sys.argv[1] if len(sys.argv) > 1 else None))
