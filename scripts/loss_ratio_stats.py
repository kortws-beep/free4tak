"""손실 1번 = 이익 몇 번? — 봇·키움 포지션 단위 손익 비대칭 표 (12-23 대장 "손절 한 번이 며칠치 이익을 날린다", 2차 안건)
읽기 전용 · AI 0. 부분 익절(30%) 줄은 같은 포지션(종목+매수 시각)으로 합침.
실행: venv/bin/python3 scripts/loss_ratio_stats.py [시작일 YYYY-MM-DD] [--clean]"""
import collections
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bot_positions(bot: str, since: str, db: str = None, clean: bool = False) -> list:
    """clean=True(★ 12-23 아라 제안): 매수 시각 빈 줄·수동매도·아직 안 끝난 포지션(부분 익절만 있는 것)을 뺌 — 봇이 끝까지 낸 것만."""
    c = sqlite3.connect(f"file:{db or os.path.join(BASE, 'master_trades.db')}?mode=ro", uri=True)
    pos = collections.defaultdict(lambda: [0.0, 0.0, "", "", True])
    for code, name, bt, pk, bp, q, rs, part in c.execute(
            "SELECT code, stock_name, buy_time, profit_krw, buy_price, qty, sell_reason, COALESCE(is_partial,0) "
            "FROM master_trades WHERE bot_type=? AND sell_time>=? ORDER BY id", (bot, since)):
        if clean and (not bt or "수동" in (rs or "")):
            continue
        k = (code, (bt or "")[:16])
        pos[k][4] = bool(part)                     # 마지막 줄이 부분 익절이면 아직 안 끝난 포지션
        pos[k][0] += pk or 0
        pos[k][1] += (bp or 0) * (q or 0)
        pos[k][2], pos[k][3] = rs or "", name or code
    return [{"pnl": p[0], "rate": p[0] / p[1] * 100 if p[1] else 0, "reason": p[2], "name": p[3]} for p in pos.values()
            if not (clean and p[4])]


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


def main(since: str = "2026-12-01", clean: bool = False):
    print(f"# 손실 1번 = 이익 몇 번? ({since}~{', 봇 완결만(--clean)' if clean else ''})\n")
    print("| | 건수 | 승률 | 평균 이익 | 평균 손실 | 손실1번=이익 | 본전 승률 | 합계 |\n|---|---|---|---|---|---|---|---|")
    for label, rows in (("sbot", bot_positions("sbot", since, clean=clean)), ("daybot", bot_positions("daybot", since, clean=clean)),
                        ("키움(대장)", kiwoom_rows(since))):
        s = summary(rows)
        if not s["n"]:
            continue
        print(f"| {label} | {s['n']} | {s['win']:.0f}% | {s['avg_win']:+,.0f}({s['avg_win_pct']:+.1f}%) | "
              f"{s['avg_loss']:+,.0f}({s['avg_loss_pct']:+.1f}%) | {s['ratio']:.1f}번 | {s['breakeven_win']:.0f}% | {s['total']:+,.0f} |")
        print("|  큰 손실 | " + " · ".join(f"{r['name']} {r['pnl']:+,.0f}({r['rate']:+.1f}%)" for r in s["worst"]) + " |||||||")
    print("\n※ 키움 장부 같은 종목 두 줄 덮어쓰기는 12-23 고침(12-17~ 복구) — 그 전 손 입력 날은 종목 줄 합이 하루 합계와 조금 다를 수 있음")


if __name__ == "__main__":
    _a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(_a[0] if _a else "2026-12-01", clean="--clean" in sys.argv)
