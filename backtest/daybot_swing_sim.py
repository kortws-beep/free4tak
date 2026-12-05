"""
daybot_swing_sim.py — 새 daybot 단기 스윙 '실제 운용' 시뮬레이션: 월별 손익(원) (2026-12-06, 대장 숙제)
================================================================
[비개발자용 설명]
backtest/daybot_swing_sources.py는 "신호 하나하나의 평균 수익"을 봤음 → 여기선 지금 실제 규칙대로 슬롯·금액을 지키며
돌렸을 때 한 달에 얼마 버는지(목표 월 +30만 대비)를 봄.
  · 신호·청산은 daybot_swing_sources와 같음(전날 종가 신호 → 다음 날 시가 매수, 리나 일반 규칙 + 손절 -15% + 최대 7거래일)
  · 슬롯(core/swing_pick + bots/daybot 12-05 규칙):
      보통·상승장(국면 35%↑): 반작용 1 + 주력 2 (국면 50%↑면 고무공 먼저, 그 밑이면 반도체 먼저)
      하락장(국면 35% 미만): 반작용 1 + 주력 1 (날씨 기록이 짧아 금액은 늘 한 슬롯 다 — 방어 날 절반은 못 넣음, 손익이 그만큼 큼)
  · 종목당 115만(시드 400만 계단), 비용 0.25%(사고팔 때 합), 같은 종목 보유 중이면 건너뜀, 빈 슬롯은 그날 신호 순서대로 채움
  · 국면 = 그날(신호일) 20일선 위 종목 비율(core/market_regime와 같은 정의, backtest/objective_score 캐시에서)
실행: venv/bin/python backtest/daybot_swing_sim.py   (먼저 objective_score.py를 한 번 돌려 캐시가 있어야 함)
"""
import os
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import daybot_swing_sources as D  # noqa: E402

AMT = 1_150_000
COST = 0.25
HOLD = 7
DOWN, STRONG = 35.0, 50.0


def breadth_by_date():
    import pandas as pd
    import objective_score as O
    df = pd.read_pickle(O.CACHE) if os.path.exists(O.CACHE) else O.load()
    return df.groupby("d")["breadth"].first().to_dict()


def main():
    import kr_heatmap
    import semi_pick
    import counter_pick
    groups = kr_heatmap.load_groups()
    rb_names = {n for g, v in groups.items() if g.strip().lower() not in {"isee5", "끼", "v알림"} for _, n in v}
    semi_uni, ctr_uni = semi_pick.universe(groups), counter_pick.universe(groups)
    fin = semi_pick.financials(sorted({c for c, _ in list(semi_uni) + list(ctr_uni)}))
    grow = {n: (fin.get(c) or {}) for (c, n) in list(semi_uni) + list(ctr_uni)}
    series = D.load_series(rb_names | {n for _, n in semi_uni} | {n for _, n in ctr_uni})
    idx = {n: {b[0]: i for i, b in enumerate(bars)} for n, bars in series.items()}
    dates = sorted({b[0] for bars in series.values() for b in bars})
    br = breadth_by_date()
    srcs = {"rubber": rb_names, "semi": {n for _, n in semi_uni}, "counter": {n for _, n in ctr_uni}}

    def signals(src, sig_day, buy_day):
        out = []
        for n in srcs[src]:
            bars = series.get(n)
            if not bars or sig_day not in idx[n] or buy_day not in idx[n]:
                continue
            i = idx[n][sig_day]
            if src == "rubber":
                if i < 63 or D.broken(bars, i - 63, i):
                    continue
                cl, hi21 = bars[i][4], max(b[2] for b in bars[i - 20:i + 1])
                dd = (cl / hi21 - 1) * 100
                if cl > bars[i - 63][4] and dd <= -15:
                    out.append((dd, n))
            else:
                if i < 126 or D.broken(bars, i - 126, i):
                    continue
                cl, hi = bars[i][4], max(b[4] for b in bars[i - 125:i + 1])
                f = grow.get(n) or {}
                if (cl / hi - 1) * 100 <= -50 and semi_pick.grow_ok(f):
                    out.append((-(f.get("op_diff") or 0), n))
        return [n for _, n in sorted(out)]

    held = []          # dict(name, src, buy_i, end_day, pnl_krw)
    closed = []
    for di in range(130, len(dates) - 1):
        sig_day, buy_day = dates[di], dates[di + 1]
        b = br.get(sig_day)
        held = [h for h in held if h["end"] >= buy_day]           # 오늘 전에 끝난 건 슬롯 비움
        down = b is not None and b < DOWN
        main_cap = 1 if down else 2
        hold_names = {h["name"] for h in held}
        n_ctr = sum(1 for h in held if h["src"] == "counter")
        n_main = len(held) - n_ctr
        order = ("rubber", "semi") if (b is not None and b >= STRONG) else ("semi", "rubber")
        plan = [("counter", max(0, 1 - n_ctr))]
        main_free = max(0, main_cap - n_main)
        for src in order:
            plan.append((src, main_free))
        used_main = 0
        for src, free in plan:
            if src != "counter":
                free = main_free - used_main
            got = 0
            for n in signals(src, sig_day, buy_day):
                if got >= free:
                    break
                if n in hold_names:
                    continue
                bars, bi = series[n], idx[n][buy_day]
                if D.broken(bars, bi, min(bi + HOLD, len(bars) - 1)):
                    continue
                r = D.simulate(bars, bi, HOLD)
                if not r:
                    continue
                rate, days = r
                end = bars[min(bi + days - 1, len(bars) - 1)][0]
                krw = AMT * (rate - COST) / 100
                rec = dict(name=n, src=src, buy=buy_day, end=end, rate=rate - COST, krw=krw, regime=b)
                held.append(rec)
                closed.append(rec)
                hold_names.add(n)
                got += 1
                if src != "counter":
                    used_main += 1
    by_m = defaultdict(list)
    for r in closed:
        by_m[r["end"][:7]].append(r)
    print(f"기간 {dates[131]}~{dates[-1]} · 종목당 {AMT // 10000}만 · 최대 {HOLD}거래일 · 비용 {COST}% 뺌 · 보통장 반작용1+주력2 / 하락장 반작용1+주력1")
    print(f"{'월':8s} {'건수':>4s} {'승률':>5s} {'손익(원)':>12s}   소스별")
    tot = []
    for m in sorted(by_m):
        xs = by_m[m]
        k = sum(x["krw"] for x in xs)
        tot.append(k)
        s = " · ".join(f"{lab} {sum(x['krw'] for x in xs if x['src'] == key) / 10000:+.0f}만"
                       for key, lab in (("rubber", "고무공"), ("semi", "반도체"), ("counter", "반작용")))
        print(f"{m:8s} {len(xs):4d} {sum(x['rate'] > 0 for x in xs) / len(xs) * 100:4.0f}% {k:+12,.0f}   {s}")
    print(f"\n월 평균 {st.mean(tot):+,.0f}원 · 중앙 {st.median(tot):+,.0f}원 · 플러스 달 {sum(t > 0 for t in tot)}/{len(tot)} · "
          f"월 +30만 넘은 달 {sum(t >= 300_000 for t in tot)} · 최악 {min(tot):+,.0f}원 · 합계 {sum(tot):+,.0f}원")
    for lab, f in (("하락장(<35)", lambda r: r["regime"] is not None and r["regime"] < DOWN),
                   ("보통(35~50)", lambda r: r["regime"] is not None and DOWN <= r["regime"] < STRONG),
                   ("상승(50↑)", lambda r: r["regime"] is not None and r["regime"] >= STRONG)):
        xs = [r for r in closed if f(r)]
        if xs:
            print(f"   {lab}: {len(xs)}건 · 평균 {st.mean(x['rate'] for x in xs):+.2f}% · 합 {sum(x['krw'] for x in xs):+,.0f}원")
    return closed


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(D.BASE, ".env"))
    main()
