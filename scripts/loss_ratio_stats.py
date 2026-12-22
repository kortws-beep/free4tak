"""손실 1번 = 이익 몇 번? — 봇·키움 포지션 단위 손익 비대칭 표 (12-23 대장 "손절 한 번이 며칠치 이익을 날린다", 2차 안건)
읽기 전용 · AI 0. 부분 익절(30%) 줄은 같은 포지션(종목+매수 시각)으로 합침.
실행: venv/bin/python3 scripts/loss_ratio_stats.py [시작일 YYYY-MM-DD]"""
import collections
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bot_positions(bot: str, since: str, db: str = None) -> list:
    c = sqlite3.connect(f"file:{db or os.path.join(BASE, 'master_trades.db')}?mode=ro", uri=True)
    pos = collections.defaultdict(lambda: [0.0, 0.0, "", ""])
    for code, name, bt, pk, bp, q, rs in c.execute(
            "SELECT code, stock_name, buy_time, profit_krw, buy_price, qty, sell_reason FROM master_trades "
            "WHERE bot_type=? AND sell_time>=?", (bot, since)):
        k = (code, (bt or "")[:16])
        pos[k][0] += pk or 0
        pos[k][1] += (bp or 0) * (q or 0)
        pos[k][2], pos[k][3] = rs or "", name or code
    return [{"pnl": p[0], "rate": p[0] / p[1] * 100 if p[1] else 0, "reason": p[2], "name": p[3]} for p in pos.values()]


def kiwoom_rows(since: str, db: str = None) -> list:
    c = sqlite3.connect(f"file:{db or os.path.join(BASE, 'intelligence', 'manual_daily.db')}?mode=ro", uri=True)
    return [{"pnl": p, "rate": r or 0, "reason": "", "name": n} for n, p, r in
            c.execute("SELECT name, pnl, pnl_rate FROM kiwoom_daily WHERE date>=? AND pnl IS NOT NULL", (since,))]


def summary(rows: list) -> dict:
    w = [r for r in rows if r["pnl"] > 0]
    l = [r for r in rows if r["pnl"] <= 0]
    aw = sum(r["pnl"] for r in w) / len(w) if w else 0
    al = sum(r["pnl"] for r in l) / len(l) if l else 0
    return {"n": len(rows), "win": len(w) / len(rows) * 100 if rows else 0, "avg_win": aw, "avg_loss": al,
            "avg_win_pct": sum(r["rate"] for r in w) / len(w) if w else 0,
            "avg_loss_pct": sum(r["rate"] for r in l) / len(l) if l else 0,
            "ratio": -al / aw if aw else 0, "total": sum(r["pnl"] for r in rows),
            "breakeven_win": (-al / (aw - al) * 100) if (aw - al) else 0,
            "worst": sorted(l, key=lambda r: r["pnl"])[:5]}


def main(since: str = "2026-12-01"):
    print(f"# 손실 1번 = 이익 몇 번? ({since}~)\n")
    print("| | 건수 | 승률 | 평균 이익 | 평균 손실 | 손실1번=이익 | 본전 승률 | 합계 |\n|---|---|---|---|---|---|---|---|")
    for label, rows in (("sbot", bot_positions("sbot", since)), ("daybot", bot_positions("daybot", since)),
                        ("키움(대장)", kiwoom_rows(since))):
        s = summary(rows)
        if not s["n"]:
            continue
        print(f"| {label} | {s['n']} | {s['win']:.0f}% | {s['avg_win']:+,.0f}({s['avg_win_pct']:+.1f}%) | "
              f"{s['avg_loss']:+,.0f}({s['avg_loss_pct']:+.1f}%) | {s['ratio']:.1f}번 | {s['breakeven_win']:.0f}% | {s['total']:+,.0f} |")
        print("|  큰 손실 | " + " · ".join(f"{r['name']} {r['pnl']:+,.0f}({r['rate']:+.1f}%)" for r in s["worst"]) + " |||||||")
    print("\n※ 키움 장부는 같은 날 같은 종목 두 번 매도면 한 줄만 남는 버그(12-23 발견) — 종목별 합은 실제와 다를 수 있음(일 합계는 정확)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-12-01")
