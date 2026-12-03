"""
daybot_swing_sources.py — 새 daybot(2~N일 단기 스윙) 소스 검증: 고무공·반도체·반작용 × 리나 일반 규칙 (2026-12-03, 대장)
================================================================
[비개발자용 설명]
대장(12-03): "봇으로 당일 단타는 순간 종합 판단이 어려움 → daybot은 단기 스윙(3번) 기준 + !고무공·!반도체·!반작용 적극 활용.
보유 기간도 백테스터로 정하고, 수익이든 손절이든 리나 등록 종목과 같이 가자. 너무 난립하면 또 문제."
  · 신호(전날 종가로 계산 = 06:00 후보와 같음) → 다음 날 시가 매수
      고무공: 3개월(63거래일) 전보다 높음 & 21거래일 고가 대비 -15%↓ (관심그룹 분야+new·SUB)
      반도체: 관심그룹 반도체_ 분야(대형 S7 제외) 126거래일 최고 종가 대비 -50%↓ & 올해 영업이익 증가(네이버 컨센서스 — 지금 값, 한계)
      반작용: AI 안 묻은 분야에 반도체와 같은 기준
  · 청산 = 리나 일반 규칙(manual_autosell): +3% 닿으면 추적 → 그 전 고점 -4%면 전량 / +5% 30% 익절 → 나머지 고점 -3%
      + 손절 -15%(리나는 알림이지만 봇은 실제 매도로 가정) + 최대 보유 N거래일(그날 종가 정리)
  · 일봉만 있어 하루 안 순서는 보수적으로: 시가 갭 → 저가(손절·트레일링, 전날까지 고점 기준) → 고가(고점·익절)
  · 하루 소스별 최대 3종목(고무공은 낙폭 큰 순, 반도체·반작용은 이익 증가폭 순), 같은 종목 보유 중이면 건너뜀
일봉: lina_bot/kr_theme_finance.db(미수정 — 하루 ±35% 넘는 종목은 그 구간 빼고). 실행: venv/bin/python backtest/daybot_swing_sources.py
"""
import os
import sqlite3
import statistics as st
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("core", "intelligence", "lina_bot"):
    sys.path.insert(0, os.path.join(BASE, d))
DAILY = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")
HOLDS = [2, 3, 5, 7, 10, 20]
TOP = 3
STOP = -15.0
START, TRAIL1, TP1, RATIO, TRAIL2 = 3.0, 4.0, 5.0, 0.30, 3.0


def load_series(names):
    c = sqlite3.connect(f"file:{DAILY}?mode=ro", uri=True)
    q = ",".join("?" * len(names))
    s = {}
    for n, d, o, h, l, cl in c.execute(f"SELECT stock_name, date, open_price, high_price, low_price, close_price FROM kr_stock_daily_data "
                                       f"WHERE stock_name IN ({q}) AND close_price > 0 ORDER BY date", list(names)):
        o = o or cl
        s.setdefault(n, []).append((d, float(o), float(h or cl), float(l or cl), float(cl)))
    return s


def broken(bars, i, j):
    """i~j 사이에 하루 ±35% 넘는 이동(분할·병합 의심)이 있으면 True."""
    for k in range(max(1, i), min(j + 1, len(bars))):
        if abs(bars[k][4] / bars[k - 1][4] - 1) > 0.35:
            return True
    return False


def simulate(bars, i, hold):
    """bars[i] 시가에 매수 → (수익률 %, 보유일). 리나 일반 규칙 + 손절 + 최대 보유."""
    entry = bars[i][1]
    if entry <= 0:
        return None
    peak, stage, sold, pnl = None, 0, 0.0, 0.0       # sold = 판 비율, pnl = 비율×수익률 누적
    last = min(i + hold - 1, len(bars) - 1)
    for k in range(i, last + 1):
        d, o, h, l, cl = bars[k]
        # 1) 시가(첫날은 매수가라 건너뜀)
        prices = ([o] if k > i else []) + [l, h]
        for p in prices:
            rate = (p / entry - 1) * 100
            if rate <= STOP:
                return pnl + (1 - sold) * STOP if p == l else pnl + (1 - sold) * rate, k - i + 1
            if peak is None:
                if rate >= START:
                    peak, stage = p, 1
                else:
                    continue
            if p > peak:
                peak = p
            if stage == 1:
                if rate >= TP1:
                    pnl += RATIO * TP1
                    sold += RATIO
                    stage = 2
                elif p <= peak * (1 - TRAIL1 / 100):
                    return pnl + (1 - sold) * ((peak * (1 - TRAIL1 / 100)) / entry - 1) * 100, k - i + 1
            elif stage == 2 and p <= peak * (1 - TRAIL2 / 100):
                return pnl + (1 - sold) * ((peak * (1 - TRAIL2 / 100)) / entry - 1) * 100, k - i + 1
    return pnl + (1 - sold) * (bars[last][4] / entry - 1) * 100, last - i + 1


def main():
    import kr_heatmap
    import semi_pick
    import counter_pick
    groups = kr_heatmap.load_groups()
    rb_names = {n for g, v in groups.items() if g.strip().lower() not in {"isee5", "끼", "v알림"} for _, n in v}
    semi_uni = semi_pick.universe(groups)
    ctr_uni = counter_pick.universe(groups)
    code_of = {n: c for g, v in groups.items() for c, n in v}
    fin = semi_pick.financials(sorted({c for c, _ in list(semi_uni) + list(ctr_uni)}))
    grow = {n: (fin.get(c) or {}) for (c, n) in list(semi_uni) + list(ctr_uni)}
    series = load_series(rb_names | {n for _, n in semi_uni} | {n for _, n in ctr_uni})
    idx = {n: {b[0]: i for i, b in enumerate(bars)} for n, bars in series.items()}
    dates = sorted({b[0] for bars in series.values() for b in bars})
    src_names = {"고무공": rb_names, "반도체": {n for _, n in semi_uni}, "반작용": {n for _, n in ctr_uni}}
    res = {s: {h: [] for h in HOLDS} for s in src_names}
    market = {h: [] for h in HOLDS}
    for di in range(130, len(dates) - 1):
        sig_day, buy_day = dates[di], dates[di + 1]
        for src, names in src_names.items():
            cands = []
            for n in names:
                bars = series.get(n)
                if not bars or sig_day not in idx[n] or buy_day not in idx[n]:
                    continue
                i = idx[n][sig_day]
                if src == "고무공":
                    if i < 63 or broken(bars, i - 63, i):
                        continue
                    cl = bars[i][4]
                    hi21 = max(b[2] for b in bars[i - 20:i + 1])
                    dd = (cl / hi21 - 1) * 100
                    if cl > bars[i - 63][4] and dd <= -15:
                        cands.append((dd, n))
                else:
                    if i < 126 or broken(bars, i - 126, i):
                        continue
                    cl = bars[i][4]
                    hi = max(b[4] for b in bars[i - 125:i + 1])
                    f = grow.get(n) or {}
                    if (cl / hi - 1) * 100 <= -50 and semi_pick.grow_ok(f):
                        cands.append((-(f.get("op_diff") or 0), n))
            cands.sort()
            for _, n in cands[:TOP]:
                bars, bi = series[n], idx[n][buy_day]
                for h in HOLDS:
                    if broken(bars, bi, min(bi + h, len(bars) - 1)):
                        continue
                    r = simulate(bars, bi, h)
                    if r:
                        res[src][h].append((r[0], r[1], buy_day, n))
    print(f"기간 {dates[130]}~{dates[-1]} · 다음 날 시가 매수 · 리나 일반 규칙(+3% 추적·+5% 30%·고점 -4/-3%) · 손절 {STOP}% · 소스별 하루 최대 {TOP}")
    for src in src_names:
        print(f"\n■ {src}")
        for h in HOLDS:
            v = res[src][h]
            if not v:
                print(f"   최대 {h:2d}일: 신호 없음")
                continue
            rs = [x[0] for x in v]
            print(f"   최대 {h:2d}일: {len(v):4d}건 · 평균 {st.mean(rs):+.2f}% · 중앙 {st.median(rs):+.2f}% · 승률 {sum(r > 0 for r in rs) / len(rs) * 100:.0f}% · "
                  f"손절 {sum(r <= STOP + 0.01 for r in rs)} · 평균보유 {st.mean(x[1] for x in v):.1f}일")
    return res


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE, ".env"))
    main()
