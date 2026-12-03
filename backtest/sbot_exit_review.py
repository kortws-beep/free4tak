"""
sbot_exit_review.py — sbot 실제 매수 종목으로 '익절선 좁히기' 검증 (2026-12-03, 대장)
================================================================
[비개발자용 설명]
대장(12-03): "SBOT 요즘 면밀히 관찰해 본 결과 우리 익절선까지는 가지도 못하고 되돌림이더라 — 익절선을 좁히는 게 어떨까."
지금 규칙(core/sbot_strategy.py): 손절 = max(매수가-ATR×2, -10%) · +8%(또는 ATR×3 목표, 상한 +20%) 닿으면 30% 익절 →
나머지 고점 -5% 트레일링 · 보유 기한 없음.
  ① 실제 매수(2026-09~)마다 산 뒤 최고가(MFE)·최저가(MAE) — +3/+5/+8% 닿은 비율, 닿고도 결국 손해로 끝난 비율
  ② 같은 매수를 일봉으로 규칙만 바꿔 다시 돌림(매수가는 실제, 일봉 순서는 보수적: 저가 먼저):
     현재 규칙 / 1차 +5%·트레일 -5% / 1차 +5%·리나식(+3% 추적 -4% → +5% 30% → -3%) / 1차 +4% / 1차 +6%
     손절은 모두 현재 방식(ATR×2, 최대 -10%), 아직 보유 중이면 마지막 종가로 평가
일봉: lina_bot/kr_theme_finance.db. 실행: venv/bin/python backtest/sbot_exit_review.py
"""
import os
import sqlite3
import statistics as st

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TR = os.path.join(BASE, "sbot_trade_history.db")
DAILY = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")


def bars_after(c, name, d0):
    return [(d, float(o or cl), float(h or cl), float(l or cl), float(cl)) for d, o, h, l, cl in c.execute(
        "SELECT date, open_price, high_price, low_price, close_price FROM kr_stock_daily_data WHERE stock_name=? AND date>=? "
        "AND close_price>0 ORDER BY date", (name, d0))]


def sim(bars, entry, stop, tp, ratio=0.30, trail=0.05, lina=False, start=3.0, trail1=4.0, trail2=3.0):
    """→ 수익률 %. 첫날은 매수가 이후 저가·고가만(시가 X)."""
    peak, stage, sold, pnl = None, 0, 0.0, 0.0
    for k, (d, o, h, l, cl) in enumerate(bars):
        for p in ([o] if k else []) + [l, h]:
            rate = (p / entry - 1) * 100
            if stage == 0 and peak is None and p <= stop:
                return pnl + (1 - sold) * ((stop if p == l else p) / entry - 1) * 100
            if lina:
                if peak is None:
                    if rate >= start:
                        peak = p
                    else:
                        continue
                peak = max(peak, p)
                if stage == 0:
                    if rate >= tp:
                        pnl += ratio * tp
                        sold += ratio
                        stage = 1
                    elif p <= peak * (1 - trail1 / 100):
                        return pnl + (1 - sold) * (peak * (1 - trail1 / 100) / entry - 1) * 100
                elif p <= peak * (1 - trail2 / 100):
                    return pnl + (1 - sold) * (peak * (1 - trail2 / 100) / entry - 1) * 100
            else:
                if stage == 0:
                    if rate >= tp:
                        pnl += ratio * tp
                        sold += ratio
                        stage, peak = 1, p
                else:
                    peak = max(peak, p)
                    if p <= peak * (1 - trail):
                        return pnl + (1 - sold) * (peak * (1 - trail) / entry - 1) * 100
    return pnl + (1 - sold) * (bars[-1][4] / entry - 1) * 100 if bars else None


def main():
    t = sqlite3.connect(TR)
    c = sqlite3.connect(f"file:{DAILY}?mode=ro", uri=True)
    rows = t.execute("SELECT stock_name, buy_price, buy_time, sell_price, profit_rate, atr_val_at_entry FROM trades "
                     "WHERE buy_time >= '2026-09-01' AND buy_price > 0").fetchall()
    mfe, res = [], {}
    rules = {"현재(+8%·트레일-5%)": dict(tp=8.0), "1차 +6%": dict(tp=6.0), "1차 +5%": dict(tp=5.0), "1차 +4%": dict(tp=4.0),
             "1차 +5%·트레일-3%": dict(tp=5.0, trail=0.03), "리나식(+3추적·+5%30%·-4/-3)": dict(tp=5.0, lina=True)}
    for name, bp, bt, sp, pr, atr in rows:
        d0 = bt[:10]
        bars = bars_after(c, name, d0)
        if len(bars) < 2:
            continue
        stop = max(bp - (atr or bp * 0.05) * 2, bp * 0.90)
        hi = max(b[2] for b in bars[:40]) if sp is None else max(b[2] for b in bars if b[0] <= (t.execute(
            "SELECT substr(sell_time,1,10) FROM trades WHERE stock_name=? AND buy_time=?", (name, bt)).fetchone()[0] or bars[-1][0]))
        mfe.append(((hi / bp - 1) * 100, pr if pr is not None else (bars[-1][4] / bp - 1) * 100))
        for k, kw in rules.items():
            r = sim(bars[:60], bp, stop, **kw)
            if r is not None:
                res.setdefault(k, []).append(r)
    n = len(mfe)
    print(f"sbot 실제 매수 {n}건(2026-09~) · 실제 결과 평균 {st.mean(x[1] for x in mfe):+.2f}%")
    for th in (3, 5, 8):
        hit = [x for x in mfe if x[0] >= th]
        print(f"   산 뒤(팔 때까지) +{th}% 닿은 비율 {len(hit) / n * 100:.0f}% · 그중 결국 손해로 끝난 비율 "
              f"{(sum(x[1] < 0 for x in hit) / len(hit) * 100) if hit else 0:.0f}%")
    print("\n규칙만 바꿔 같은 매수 다시(일봉, 최대 60거래일, 손절은 현재 방식):")
    for k, v in res.items():
        print(f"   {k:28s} 평균 {st.mean(v):+.2f}% · 승률 {sum(x > 0 for x in v) / len(v) * 100:.0f}% · 합 {sum(v):+.0f}%p ({len(v)}건)")


if __name__ == "__main__":
    main()
