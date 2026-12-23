"""
kiwoom_ledger.py — 대장 키움 매매 장부 자동 적재 + 신용 상환 권고 (2026-12-17, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장 12-17: "오늘 키움 성적 가져오는 거 해야지?" — 그동안 장 끝나고 대장이 키움 화면을 캡처해 주면 누리가 옮겨 적었음.
  → 키움 API로 직접:
  · 하루 합계: ka10074(일자별 실현손익, /api/dostk/acnt) — 대장 장부와 일치 확인(12-14 317,328 · 12-16 615,014, 12-15 오기 1만 원 찾음)
  · 종목별: ka10170(당일매매일지, ottks_tp="2" — "1"이면 손익 칸이 0으로 옴) — 매수·매도 평균가·수량·금액·수수료+세금·손익·수익률
  → intelligence/manual_daily.db daily_total·kiwoom_daily에 저장(대장이 적은 메모는 지우지 않음). 이름 앞 '*' = 신용.
  · 대장 12-16 원칙 "수익의 최소 1/3, 많으면 1/2을 신용 상환에" → 상환 권고 금액을 같이 계산.
리나가 15:45(정규장 끝) 한 번 산야로 알리고, 20:05(NXT 애프터 끝) 최종 숫자로 다시 저장(바뀌었으면 한 줄 더).
"""
import datetime
import os
import sqlite3
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(_HERE, "manual_daily.db")
URL = "https://api.kiwoom.com/api/dostk/acnt"
SOURCE = "키움 API 자동(ka10074·ka10170)"


def _n(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("+", "").strip() or 0)
    except ValueError:
        return 0.0


def _post_fn(token: str):
    import requests
    acnt = os.getenv("KIWOOM_CANO", "")

    def post(api_id: str, body: dict) -> dict:
        h = {"authorization": f"Bearer {token}", "api-id": api_id, "Content-Type": "application/json;charset=UTF-8"}
        if acnt:
            h["acnt_no"] = acnt
        j = requests.post(URL, headers=h, json=body, timeout=10).json()
        time.sleep(1.1)                       # 계좌 TR은 초당 1회 정도
        if str(j.get("return_code", "0")) not in ("0", ""):
            raise RuntimeError(str(j.get("return_msg", ""))[:120])
        return j
    return post


def fetch(day: str, post) -> dict:
    """→ {'total': {...}, 'rows': [...]}  day 'YYYY-MM-DD'"""
    d = day.replace("-", "")
    t = post("ka10074", {"strt_dt": d, "end_dt": d})
    tot = next((x for x in (t.get("dt_rlzt_pl") or []) if x.get("dt") == d), None)
    total = {"pnl": int(_n(tot.get("tdy_sel_pl"))), "buy_amt": int(_n(tot.get("buy_amt"))), "sell_amt": int(_n(tot.get("sell_amt"))),
             "fee": int(_n(tot.get("tdy_trde_cmsn"))), "tax": int(_n(tot.get("tdy_trde_tax")))} if tot else None
    di = post("ka10170", {"base_dt": d, "ottks_tp": "2", "ch_crd_tp": "0"})
    rows = []
    for x in di.get("tdy_trde_diary") or []:
        nm = str(x.get("stk_nm") or "").strip()
        rows.append({"name": nm.lstrip("*").strip(), "credit": 1 if nm.startswith("*") else 0, "code": x.get("stk_cd"),
                     "buy_avg": _n(x.get("buy_avg_pric")) or None, "buy_qty": int(_n(x.get("buy_qty"))) or None,
                     "buy_amt": int(_n(x.get("buy_amt"))) or None, "sell_avg": _n(x.get("sel_avg_pric")) or None,
                     "sell_qty": int(_n(x.get("sell_qty"))) or None, "sell_amt": int(_n(x.get("sell_amt"))) or None,
                     "fee_tax": int(_n(x.get("cmsn_alm_tax"))), "pnl": int(_n(x.get("pl_amt"))) if x.get("sell_qty") not in ("0", "", None) else None,
                     "pnl_rate": _n(x.get("prft_rt")) if x.get("sell_qty") not in ("0", "", None) else None})
    return {"total": total, "rows": rows}


COLS = ("date", "name", "credit", "buy_avg", "buy_qty", "buy_amt", "sell_avg", "sell_qty", "sell_amt", "fee_tax", "pnl",
        "pnl_rate", "source", "note", "created_at", "seq")


def ensure_schema(c):
    """★ 12-23 같은 날 같은 종목 두 줄(키움이 따로 주는 매매 묶음 — 12-22 서연이화 +247,458·-45,915, 더즌 +173,484·-39,638)이
    PRIMARY KEY(date, name)라 뒤 줄이 앞 줄을 덮어 한 줄만 남았음 → seq(그날 같은 종목 몇 번째 줄) 칸을 더해 (date, name, seq)로.
    옛 줄은 seq 0. 한 번만 바꿈."""
    cols = [r[1] for r in c.execute("PRAGMA table_info(kiwoom_daily)")]
    if not cols or "seq" in cols:
        return
    c.execute("ALTER TABLE kiwoom_daily RENAME TO kiwoom_daily_old")
    c.execute("""CREATE TABLE kiwoom_daily (date TEXT, name TEXT, credit INTEGER, buy_avg REAL, buy_qty INTEGER, buy_amt INTEGER,
                 sell_avg REAL, sell_qty INTEGER, sell_amt INTEGER, fee_tax INTEGER, pnl INTEGER, pnl_rate REAL, source TEXT, note TEXT,
                 created_at TEXT, seq INTEGER DEFAULT 0, PRIMARY KEY(date, name, seq))""")
    c.execute(f"INSERT INTO kiwoom_daily ({', '.join(COLS[:-1])}, seq) SELECT {', '.join(COLS[:-1])}, 0 FROM kiwoom_daily_old")
    c.execute("DROP TABLE kiwoom_daily_old")
    c.commit()


def save(day: str, got: dict, db: str = None, final: bool = False) -> dict:
    """daily_total·kiwoom_daily에 넣음 — 대장이 손으로 적은 메모(note)는 남김. → {'pnl', 'changed', 'prev'}
    ★ 12-23 그날 키움이 준 종목 줄은 통째로 바꿔 넣음(같은 종목 여러 줄 = seq 0,1,…) — 키움에 없는 손 입력 줄은 그대로."""
    c = sqlite3.connect(db or DB, timeout=10)
    ensure_schema(c)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    out = {"pnl": None, "changed": False, "prev": None}
    try:
        t = got.get("total")
        if t:
            old = c.execute("SELECT pnl, note FROM daily_total WHERE date=? AND broker='키움'", (day,)).fetchone()
            note = (old[1] if old and old[1] else "")
            tag = f"{SOURCE}{' 최종(20시 뒤)' if final else ''} · 매수 {t['buy_amt']:,} 매도 {t['sell_amt']:,} · 수수료 {t['fee']:,} 세금 {t['tax']:,}"
            if SOURCE not in note:
                note = (note + " · " if note else "") + tag
            else:
                note = note.split(SOURCE)[0] + tag
            c.execute("INSERT OR REPLACE INTO daily_total VALUES (?,?,?,?,?)", (day, "키움", t["pnl"], note, now))
            out.update(pnl=t["pnl"], prev=old[0] if old else None, changed=(not old or old[0] != t["pnl"]))
        rows = got.get("rows") or []
        if rows:
            notes = {(n, q): t for n, q, t in c.execute("SELECT name, seq, note FROM kiwoom_daily WHERE date=? AND note!=''", (day,))}
            names = {r["name"] for r in rows}
            c.executemany("DELETE FROM kiwoom_daily WHERE date=? AND name=?", [(day, n) for n in names])
            seqs = {}
            for r in rows:
                q = seqs.get(r["name"], 0)
                seqs[r["name"]] = q + 1
                c.execute(f"INSERT INTO kiwoom_daily ({', '.join(COLS)}) VALUES ({', '.join('?' * len(COLS))})",
                          (day, r["name"], r["credit"], r["buy_avg"], r["buy_qty"], r["buy_amt"], r["sell_avg"], r["sell_qty"],
                           r["sell_amt"], r["fee_tax"], r["pnl"], r["pnl_rate"], SOURCE, notes.get((r["name"], q), ""), now, q))
        c.commit()
    finally:
        c.close()
    return out


def month_total(day: str, db: str = None) -> int:
    c = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
    try:
        return int(c.execute("SELECT COALESCE(SUM(pnl),0) FROM daily_total WHERE broker='키움' AND date LIKE ?", (day[:7] + "%",)).fetchone()[0])
    finally:
        c.close()


def repay(pnl: int) -> tuple:
    """대장 12-16 '수익의 최소 1/3, 많으면 1/2' — 손실 날은 (0, 0)."""
    if not pnl or pnl <= 0:
        return 0, 0
    return int(round(pnl / 3, -3)), int(round(pnl / 2, -3))


def message(day: str, got: dict, month: int = None, final: bool = False) -> str:
    t = got.get("total") or {}
    pnl = t.get("pnl")
    if pnl is None:
        return ""
    sold = [r for r in got.get("rows") or [] if r.get("sell_qty")]
    bought = [r for r in got.get("rows") or [] if r.get("buy_qty")]
    lo, hi = repay(pnl)
    L = [f"📒 **[키움 {'최종' if final else '오늘'} 성적 {day[5:]}]** 실현 **{pnl:+,}원**"
         + (f" · 12월 누적 {month:,}원" if month is not None else "")]
    if sold:
        L.append("   매도 " + " · ".join(f"{r['name']}{'(신)' if r['credit'] else ''} {r['pnl']:+,}({r['pnl_rate']:+.2f}%)"
                                     for r in sorted(sold, key=lambda r: -(r.get('pnl') or 0)) if r.get("pnl") is not None))
    if bought:
        L.append("   매수 " + " · ".join(f"{r['name']} {r['buy_qty']}주" for r in bought))
    if hi:
        L.append(f"   💳 신용 상환 권고(대장 원칙 수익의 1/3~1/2): **{lo:,}~{hi:,}원**")
    L.append("   (키움 API 자동 — 캡처 안 줘도 장부에 들어가요)")
    return "\n".join(L)


def run(day: str = None, token: str = None, post=None, db: str = None, final: bool = False) -> dict:
    day = day or datetime.date.today().isoformat()
    if post is None:
        if token is None:
            from kiwoom_api import KiwoomAPI
            token = KiwoomAPI().get_token()
        post = _post_fn(token)
    got = fetch(day, post)
    s = save(day, got, db, final)
    s["msg"] = message(day, got, month_total(day, db), final)
    return s


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "core"))
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(_HERE), ".env"))
    print(run(sys.argv[1] if len(sys.argv) > 1 else None)["msg"])
