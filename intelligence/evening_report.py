"""
evening_report.py — 저녁 봇 성적표 (2026-10-12)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]

대장: "개입 없이 돌려도 되나" 점검 3번 — 매일 장 마감 뒤 세 봇 성적을 한 장으로.
스크립트를 안 돌려도 리나가 알아서 보낸다(16:00, 거래일). 수동: 리나에서 !성적표
  · 시장 국면(내일 매수가 절반인지)
  · 봇별 오늘 매도 건수·승패·손절 수·실현손익, 지금 보유 수, 이번 달 누적
    (master_trades.db — 세 봇이 매도할 때마다 기록, cbot은 오늘 0시부터)
  · 일손실 한도 대비 오늘 손익, 세 봇 합산 자동중단 상태, 이상 징후(멈춤 등)
실행:  python intelligence/evening_report.py [YYYY-MM-DD]
"""
import os
import sys
import sqlite3
import datetime

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in ("core", "intelligence"):
    _p = os.path.join(_BASE, _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

MASTER_DB = os.path.join(_BASE, "master_trades.db")
BOTS = (("daybot", "데이봇"), ("sbot", "sbot"))      # ★ 12-06 cbot 접음
# 봇별 일손실 한도(2026-10-12 대장 결정, 시드의 5%) — 각 봇 코드의 값과 같게
LIMITS = {"daybot": -200_000, "sbot": -500_000, "cbot": -150_000}   # ★ 12-05 daybot 시드 400만 → -20만
STOP_WORDS = ("손절", "급락")


def _find(name: str) -> str:
    for d in (_BASE, os.path.join(_BASE, "bots")):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return ""


def _q(db: str, sql: str, *a) -> list:
    if not db or not os.path.exists(db):
        return []
    try:
        conn = sqlite3.connect(db, timeout=5)
        try:
            return conn.execute(sql, a).fetchall()
        finally:
            conn.close()
    except sqlite3.OperationalError:
        return []


def bot_day(date: str, db: str = MASTER_DB) -> dict:
    """{bot: {n, win, loss, stops, krw, best, worst}} — 그날 매도분(분할매도 포함)."""
    out = {b: {"n": 0, "win": 0, "loss": 0, "stops": 0, "krw": 0.0, "best": None, "worst": None}
           for b, _ in BOTS}
    for bot, name, code, krw, rate, reason in _q(
            db, "SELECT bot_type, stock_name, code, profit_krw, profit_rate, sell_reason FROM master_trades "
                "WHERE date(sell_time)=?", date):
        if bot not in out:
            continue
        o = out[bot]
        krw = krw or 0.0
        o["n"] += 1
        o["krw"] += krw
        o["win" if krw > 0 else "loss"] += 1
        if krw < 0 and any(w in (reason or "") for w in STOP_WORDS):   # ★ 10-17: 이익 난 '손절'(올린 손절선)은 손절 아님
            o["stops"] += 1
        label = (name or code, rate or 0.0)
        if o["best"] is None or (rate or 0) > o["best"][1]:
            o["best"] = label
        if o["worst"] is None or (rate or 0) < o["worst"][1]:
            o["worst"] = label
    return out


def bot_month(date: str, db: str = MASTER_DB) -> dict:
    first = date[:8] + "01"
    rows = _q(db, "SELECT bot_type, SUM(profit_krw), COUNT(*) FROM master_trades "
                  "WHERE date(sell_time) BETWEEN ? AND ? GROUP BY bot_type", first, date)
    return {b: (s or 0.0, n) for b, s, n in rows}


STALE_DAYS = 2   # ★ 2026-10-13 — sbot에서 06월 매도분 4건이 master_positions에서 안 지워진 채
                 #   몇 달째 남아있던 걸 발견(보유 6인데 10으로 집계됨). 봇은 매루프 갱신하므로
                 #   실제 보유면 이렇게 오래 묵을 일이 없음 — 유령 행으로 보고 성적표에서 제외.


def open_positions(db: str = MASTER_DB) -> dict:
    cutoff = (datetime.datetime.now() - datetime.timedelta(days=STALE_DAYS)).strftime("%Y-%m-%d %H:%M:%S")
    out = {}
    for bot, updated in _q(db, "SELECT bot_type, updated_at FROM master_positions"):
        if (updated or "") < cutoff:
            continue
        out[bot] = out.get(bot, 0) + 1
    return out


# ★ 12-13 은퇴 2단계 — cbot 눌림목 주머니(dip_status·dip_month)·멈춤 한 줄(cbot_paused) 뺌: 12-06 cbot 접은 뒤 아무도 안 부름(git 기록에 있음)


def _won(x: float) -> str:
    return f"{x:+,.0f}원"


def _man(x: float) -> str:
    return f"{x / 10000:+.1f}만"


KIWOOM_GOAL_BASE = 5_000_000                 # 대장 키움 수동 월 목표(10-28)
KIWOOM_GOAL = {"2026-12": 8_000_000}         # ★ 12-16 대장 "12월은 200 정도 추가" → 약 800만


def kiwoom_line(date: str, bot_today: float, bot_month: float, ledger_db: str = None) -> list:
    """대장 키움 줄 2개 — 오늘·이달(목표 800만 대비) + 봇+키움 합계. 장부에 오늘 줄이 없으면 [] (15:45 전·휴장)."""
    import sqlite3 as _sq
    import kiwoom_ledger as _kl
    c = _sq.connect(f"file:{ledger_db or _kl.DB}?mode=ro", uri=True, timeout=5)
    try:
        r = c.execute("SELECT pnl FROM daily_total WHERE broker='키움' AND date=?", (date,)).fetchone()
    finally:
        c.close()
    if not r or r[0] is None:
        return []
    km = _kl.month_total(date, ledger_db)
    goal = KIWOOM_GOAL.get(date[:7], KIWOOM_GOAL_BASE)
    return [f"■ 키움(대장) 오늘 {_won(r[0])} · 이달 {_man(km)} ({int(date[5:7])}월 목표 {goal // 10000:,}만의 {km / goal * 100:.0f}%)",
            f"■ 봇+키움 오늘 {_won(bot_today + r[0])} · 이달 {_man(bot_month + km)}"]


def build(date: str = None, db: str = MASTER_DB) -> str:
    date = date or datetime.date.today().isoformat()
    dt = datetime.date.fromisoformat(date)
    wd = "월화수목금토일"[dt.weekday()]
    day, month, pos = bot_day(date, db), bot_month(date, db), open_positions(db)
    # ★ 12-06 cbot 접음 — 눌림목 주머니(cbot) 줄 뺌
    L = [f"🌙 **봇 성적표 — {dt:%m-%d}({wd})**"]
    try:
        import market_regime as mr
        cur = mr.latest()
        if cur:
            L.append(f"📏 국면 {cur[1]:.0f}% ({cur[0][5:]} 종가 기준) → "
                     + ("내일 정상 매수" if mr.is_strong(cur[1]) else "내일 데이봇·sbot 매수금 절반"))
    except Exception:
        pass
    total = 0.0
    for b, label in BOTS:
        d = day[b]
        total += d["krw"]
        mkrw, mn = month.get(b, (0.0, 0))
        line = (f"■ {label:<4} 매도 {d['n']}건 {d['win']}승{d['loss']}패 · 손절 {d['stops']} · "
                f"실현 {_won(d['krw'])} · 보유 {pos.get(b, 0)} · 이달 {_man(mkrw)}({mn}건)")
        L.append(line)
        if d["n"]:
            L.append(f"      최고 {d['best'][0]} {d['best'][1]:+.1f}% · 최저 {d['worst'][0]} {d['worst'][1]:+.1f}%")
    L.append(f"■ 합계 오늘 실현 {_won(total)} · 이달 {_man(sum(v[0] for b, v in month.items() if b in dict(BOTS)))}")
    # ★ 12-21 대장 "봇들 실적 줄 때 키움도 계산해서" — 대장 키움 수동매매(키움 장부 15:45 자동, 20:05 최종) + 봇+키움 합계
    try:
        if db != MASTER_DB:
            raise RuntimeError("test db")
        kl = kiwoom_line(date, total, sum(v[0] for b, v in month.items() if b in dict(BOTS)))
        if kl:
            L.extend(kl)
    except Exception:
        pass
    # ★ 12-06 대장 — 계좌 체결 장부: 이달 실현을 '산 주체'(봇·대장·리나)별로(core/account_ledger, 세금·수수료 전)
    try:
        if db != MASTER_DB:                       # 시험용 DB로 부를 땐 실제 계좌 장부·시드 계단은 안 붙임
            raise RuntimeError("test db")
        import account_ledger as _al
        for b, label in (("daybot", "데이봇"), ("sbot", "sbot")):
            m = _al.month_by_actor(b)
            if m:
                L.append(f"📒 {label} 계좌 이달 실현(산 주체별) " + " · ".join(
                    f"{_al.LABEL.get(k, k)} {_man(v)}" for k, v in sorted(m.items(), key=lambda kv: kv[0] != "bot")))
    except Exception:
        pass
    # ★ 12-05 대장 시드 목표 — daybot 500만·sbot 1200만(넘으면 출금), 100만 단위 터치하면 종목당 금액 올림(core/seed_ladder)
    try:
        import json as _json
        import seed_ladder
        for b in ("daybot", "sbot"):
            sp = _find(f"{b}_state.json")
            if sp:
                with open(sp, encoding="utf-8") as f:
                    line = seed_ladder.status_line(b, _json.load(f))
                if line:
                    L.append(f"🪜 {line}")
    except Exception:
        pass

    lim = " · ".join(f"{label} {_man(day[b]['krw'])}/{_man(LIMITS[b])}" for b, label in BOTS)
    L.append(f"🛡️ 일손실 한도 대비 {lim}")
    warn = []
    for b, label in BOTS:
        if day[b]["krw"] <= LIMITS[b]:
            warn.append(f"{label} 일손실 한도 도달(오늘 신규매수 멈춤)")
    try:
        import master_db
        rs = master_db.get_risk_state(db)
        if master_db.is_paused_all(db):
            warn.append("봇 합산 한도 → 전봇 매수 중단 중")
        elif rs.get("risk_level") == "warning" and rs.get("date") == date:
            warn.append(f"합산 손실 경고({rs.get('total_loss_krw', 0):,.0f}원)")
    except Exception:
        pass
    L.append("⚠️ " + " / ".join(warn) if warn else "✅ 이상 없음")
    try:                                     # ★ 12-25 매수 터널 하루 요약(대장 12-23 — 첫 주 매일 보고, 1달 뒤 조이기)
        import buy_tunnel
        t = buy_tunnel.summary(date)
        if t:
            L.append(t)
    except Exception:
        pass
    try:                                     # ★ 12-25 2차 ⑤-가 테마 장부 v1 — 오늘 테마 한 줄(키움 장중 상위 10, 전체 장부는 21:00)
        import theme_daily
        t = theme_daily.report(date)
        if t:
            L.append(t)
    except Exception:
        pass
    return "\n".join(L)


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else None))
