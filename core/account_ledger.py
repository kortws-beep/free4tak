"""
account_ledger.py — 계좌 체결 장부: 봇 계좌의 모든 매수·매도를 '누가 했는지'까지 (2026-12-06, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-06): "지금은 내가 등록을 하더라도 손절만 안 할 뿐이지 디봇/에스봇의 이익 실현 로직은 같잖아. 그래서 양 봇 다
매입/매도 모두 기록하고 그 주체를 정확히 표현해서 통계에 대응하자."
  · 기준은 증권사 원본: 한투 '주식일별주문체결조회'(TTTC0081R, 최근 3개월)로 daybot·sbot 계좌의 체결을 전부 받아 저장
    → 봇이 산 것·대장이 HTS/MTS로 산 것·리나가 판 것이 빠짐없이 들어옴(봇 장부에 안 남던 거래 포함)
  · 주체(actor) 판정 — 체결마다:
      bot    : 그 봇의 거래 DB(daybot/sbot_trade_history.db)에 같은 종목·같은 방향 기록이 체결 시각 앞뒤로 있음
               (봇 장부의 '수동매도'·'수동' 입양 줄은 봇이 한 게 아니라서 뺌)
      lina   : 리나 주문 기록(이 DB의 orders 표 — 리나가 주문 낼 때 남김) 또는 예전 리나 해제·등록 이력과 시각이 맞음
      manual : 나머지 = 대장 직접
  · 실현 손익: 체결을 시간순으로 놓고 먼저 산 것부터 판 것으로 짝지음(선입선출) → (산 주체 → 판 주체)별 손익
      3개월 전부터 들고 있던 물량을 판 건 산 주체 '이전'으로 표시
  · 손익은 수수료·세금 전(대략 매도금액의 0.2% 안팎 더 빠짐)
실행: venv/bin/python core/account_ledger.py sync [일수=7]   |  report [YYYY-MM]   |  backfill(90일)
"""
import datetime
import os
import sqlite3
import sys
import time
from collections import defaultdict, deque

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(_BASE, "account_ledger.db")
ACCOUNTS = {
    "daybot": ("", os.path.join(_BASE, "daybot_trade_history.db")),
    "sbot":   ("2", os.path.join(_BASE, "sbot_trade_history.db")),
}
LINA_LOG_DB = os.path.join(_BASE, "lina_bot", "three_month_leader_log.db")
BOT_WIN = (-15 * 60, 5 * 60)        # 봇 장부 시각이 체결 시각보다 15분 앞 ~ 5분 뒤 안(지정가는 주문 뒤 체결)
LINA_WIN = (-10 * 60, 10 * 60)
LABEL = {"bot": "봇", "lina": "리나", "manual": "대장", "before": "이전"}


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("""CREATE TABLE IF NOT EXISTS fills (
        account TEXT, ord_dt TEXT, ord_tmd TEXT, odno TEXT, side TEXT, code TEXT, name TEXT,
        qty INTEGER, price REAL, amount REAL, actor TEXT, why TEXT, synced_at TEXT,
        PRIMARY KEY (account, ord_dt, odno))""")
    c.execute("""CREATE TABLE IF NOT EXISTS orders (
        ts TEXT, account TEXT, who TEXT, side TEXT, code TEXT, qty INTEGER, note TEXT)""")
    return c


def log_order(account: str, who: str, side: str, code: str, qty: int, note: str = "", db: str = None):
    """리나 등 봇 밖에서 내는 주문을 남김(주체 판정용). 실패해도 주문엔 영향 없음."""
    try:
        c = _conn(db)
        c.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?)",
                  (datetime.datetime.now().isoformat(timespec="seconds"), account, who, side, code, int(qty or 0), note))
        c.commit()
        c.close()
    except Exception as e:
        print(f"⚠️ [장부] 주문 기록 실패: {e}")


def account_of_cano(cano: str) -> str:
    for acct, (suf, _) in ACCOUNTS.items():
        if cano and os.getenv("KIS_CANO" + suf) == cano:
            return acct
    return ""


def api_for(acct: str):
    from kis_api import KisAPI
    suf = ACCOUNTS[acct][0]
    return KisAPI(appkey=os.getenv("KIS_APPKEY" + suf), secret=os.getenv("KIS_SECRET" + suf),
                  cano=os.getenv("KIS_CANO" + suf), acnt=os.getenv("KIS_ACNT_PRDT_CD" + suf))


def fetch_fills(api, start: str, end: str, max_pages: int = 30) -> list:
    """한투 주식일별주문체결조회(체결분만) → [{ord_dt, ord_tmd, odno, side, code, name, qty, price, amount}]. start/end=YYYYMMDD."""
    import kis_api
    url = f"{api.base_url}/uapi/domestic-stock/v1/trading/inquire-daily-ccld"
    p = {"CANO": api.cano, "ACNT_PRDT_CD": api.acnt, "INQR_STRT_DT": start, "INQR_END_DT": end,
         "SLL_BUY_DVSN_CD": "00", "INQR_DVSN": "00", "PDNO": "", "CCLD_DVSN": "01", "ORD_GNO_BRNO": "",
         "ODNO": "", "INQR_DVSN_3": "00", "INQR_DVSN_1": "", "EXCG_ID_DVSN_CD": "ALL",
         "CTX_AREA_FK100": "", "CTX_AREA_NK100": ""}
    out, cont = [], ""
    for _ in range(max_pages):
        h = {"authorization": f"Bearer {api.token}", "appkey": api.appkey, "appsecret": api.secret,
             "tr_id": "TTTC0081R", "custtype": "P", "tr_cont": cont}
        r = kis_api._get(url, headers=h, params=p, timeout=10)
        j = r.json()
        if j.get("rt_cd") != "0":
            raise RuntimeError(f"체결조회 실패: {j.get('msg1')}")
        for o in j.get("output1") or []:
            q = int(float(o.get("tot_ccld_qty") or 0))
            if q <= 0:
                continue
            out.append(dict(ord_dt=o["ord_dt"], ord_tmd=o.get("ord_tmd", "000000"), odno=o["odno"],
                            side="sell" if o.get("sll_buy_dvsn_cd") == "01" else "buy",
                            code=o["pdno"], name=(o.get("prdt_name") or "").strip(), qty=q,
                            price=float(o.get("avg_prvs") or 0), amount=float(o.get("tot_ccld_amt") or 0)))
        if r.headers.get("tr_cont") in ("F", "M"):
            p["CTX_AREA_FK100"], p["CTX_AREA_NK100"] = j.get("ctx_area_fk100", ""), j.get("ctx_area_nk100", "")
            cont = "N"
            time.sleep(0.3)
            continue
        break
    return out


def _ts(f) -> datetime.datetime:
    return datetime.datetime.strptime(f["ord_dt"] + f["ord_tmd"][:6].ljust(6, "0"), "%Y%m%d%H%M%S")


def _bot_events(bot_db: str, start: datetime.datetime):
    """봇 장부에서 봇이 직접 한 매수·매도 시각 [(side, code, datetime, 꼬리표)]. '수동' 입양·수동매도·리나 이관은 뺌."""
    ev = []
    try:
        c = sqlite3.connect(f"file:{bot_db}?mode=ro", uri=True)
        for code, bt, st_, reason, tag in c.execute(
                "SELECT code, buy_time, sell_time, COALESCE(sell_reason,''), COALESCE(buy_tag,'') FROM trades "
                "WHERE buy_time >= ? OR sell_time >= ?", (start.isoformat(), start.isoformat())):
            if bt and tag not in ("수동", "manual") and not tag.startswith("수동"):
                ev.append(("buy", code, datetime.datetime.fromisoformat(bt[:19]), tag))
            if st_ and "수동" not in reason and "리나" not in reason and "이관" not in reason and "기록정리" not in reason:
                ev.append(("sell", code, datetime.datetime.fromisoformat(st_[:19]), reason[:20]))
        c.close()
    except Exception as e:
        print(f"⚠️ [장부] 봇 장부 읽기 실패({os.path.basename(bot_db)}): {e}")
    return ev


def _lina_events(acct: str, start: datetime.datetime, db: str = None):
    ev = []
    c = _conn(db)
    for ts, side, code, note in c.execute("SELECT ts, side, code, note FROM orders WHERE account=? AND who='lina' AND ts>=?",
                                          (acct, start.isoformat())):
        ev.append((side, code, datetime.datetime.fromisoformat(ts), note or "리나 주문"))
    c.close()
    try:                                                     # 리나 주문 기록 전(12-06 전) 이력: 해제(=리나 매도)·등록(단타 매수)
        c = sqlite3.connect(f"file:{LINA_LOG_DB}?mode=ro", uri=True)
        for ts, event, code in c.execute("SELECT ts, event, code FROM manual_watch_log WHERE ts >= ?", (start.isoformat(" "),)):
            t = datetime.datetime.fromisoformat(ts)
            if event == "deregister":
                ev.append(("sell", code, t, "리나 해제 이력"))
        c.close()
    except Exception:
        pass
    return ev


def attribute(f: dict, bot_ev: list, lina_ev: list, used: set = None) -> tuple:
    """★ 12-08: 봇 기록 하나가 체결 여러 건에 붙던 것(SK스퀘어 11:23 봇 1주 매수 뒤 11:33 대장 1주가 '봇'으로) →
    used(이미 짝지은 봇 기록 번호)를 넘기면 한 기록은 한 체결에만, 시각이 가장 가까운 것부터."""
    t = _ts(f)
    best = None
    for i, (side, code, et, note) in enumerate(bot_ev):
        if used is not None and i in used:
            continue
        if side == f["side"] and code == f["code"] and BOT_WIN[0] <= (et - t).total_seconds() <= BOT_WIN[1]:
            d = abs((et - t).total_seconds())
            if best is None or d < best[0]:
                best = (d, i, note)
    if best:
        if used is not None:
            used.add(best[1])
        return "bot", best[2]
    for side, code, et, note in lina_ev:
        if side == f["side"] and code == f["code"] and LINA_WIN[0] <= (et - t).total_seconds() <= LINA_WIN[1]:
            return "lina", note
    return "manual", ""


def sync(acct: str, days: int = 7, api=None, db: str = None, today: datetime.date = None) -> int:
    today = today or datetime.date.today()
    start = today - datetime.timedelta(days=days)
    api = api or api_for(acct)
    fills = fetch_fills(api, start.strftime("%Y%m%d"), today.strftime("%Y%m%d"))
    t0 = datetime.datetime.combine(start, datetime.time()) - datetime.timedelta(days=1)
    bot_ev = _bot_events(ACCOUNTS[acct][1], t0)
    lina_ev = _lina_events(acct, t0, db)
    c = _conn(db)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    used = set()
    for f in sorted(fills, key=lambda x: (x["ord_dt"], x["ord_tmd"])):
        actor, why = attribute(f, bot_ev, lina_ev, used)
        c.execute("INSERT OR REPLACE INTO fills VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (acct, f["ord_dt"], f["ord_tmd"], f["odno"], f["side"], f["code"], f["name"], f["qty"],
                   f["price"], f["amount"], actor, why, now))
    c.commit()
    c.close()
    return len(fills)


def realized(acct: str, db: str = None) -> list:
    """선입선출 짝짓기 → [{date, code, name, qty, buy_actor, sell_actor, pnl, cost}]."""
    c = _conn(db)
    rows = c.execute("SELECT ord_dt, ord_tmd, side, code, name, qty, price, actor FROM fills WHERE account=? "
                     "ORDER BY ord_dt, ord_tmd, odno", (acct,)).fetchall()
    c.close()
    lots = defaultdict(deque)
    out = []
    for dt, tmd, side, code, name, qty, price, actor in rows:
        if side == "buy":
            lots[code].append([qty, price, actor])
            continue
        left = qty
        while left > 0:
            if lots[code]:
                lot = lots[code][0]
                q = min(left, lot[0])
                out.append(dict(date=dt, code=code, name=name, qty=q, buy_actor=lot[2], sell_actor=actor,
                                pnl=q * (price - lot[1]), cost=q * lot[1]))
                lot[0] -= q
                left -= q
                if lot[0] == 0:
                    lots[code].popleft()
            else:
                out.append(dict(date=dt, code=code, name=name, qty=left, buy_actor="before", sell_actor=actor,
                                pnl=None, cost=None))
                left = 0
    return out


def report(acct: str, month: str = None, db: str = None) -> str:
    month = month or datetime.date.today().strftime("%Y-%m")
    ym = month.replace("-", "")
    rs = [r for r in realized(acct, db) if r["date"].startswith(ym)]
    if not rs:
        return f"{acct} {month}: 매도 체결 없음"
    g = defaultdict(lambda: [0, 0.0, 0.0, 0])
    for r in rs:
        k = (r["buy_actor"], r["sell_actor"])
        g[k][0] += 1
        if r["pnl"] is not None:
            g[k][1] += r["pnl"]
            g[k][2] += r["cost"]
            g[k][3] += r["pnl"] > 0
    lines = [f"{acct} {month} 실현(세금·수수료 전) — 산 주체→판 주체"]
    for (b, s), (n, pnl, cost, w) in sorted(g.items(), key=lambda kv: -kv[1][0]):
        tail = f"{pnl:+,.0f}원({pnl / cost * 100:+.2f}%)" if cost else "산 값 모름(3개월 전 보유분)"
        lines.append(f"  {LABEL[b]}→{LABEL[s]}: {n}건 · {tail}")
    tot = sum(v[1] for v in g.values())
    lines.append(f"  합계 {tot:+,.0f}원")
    return "\n".join(lines)


def month_by_actor(acct: str, month: str = None, db: str = None) -> dict:
    """저녁 성적표용: 판 주체 기준이 아니라 '산 주체' 기준 이달 실현 {봇/대장/리나: 원}."""
    month = (month or datetime.date.today().strftime("%Y-%m")).replace("-", "")
    out = defaultdict(float)
    for r in realized(acct, db):
        if r["date"].startswith(month) and r["pnl"] is not None:
            out[r["buy_actor"]] += r["pnl"]
    return dict(out)


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    what = sys.argv[1] if len(sys.argv) > 1 else "report"
    if what in ("sync", "backfill"):
        days = 90 if what == "backfill" else int(sys.argv[2]) if len(sys.argv) > 2 else 7
        for a in ACCOUNTS:
            print(f"{a}: 체결 {sync(a, days)}건 저장")
    else:
        m = sys.argv[2] if len(sys.argv) > 2 else None
        for a in ACCOUNTS:
            print(report(a, m))
