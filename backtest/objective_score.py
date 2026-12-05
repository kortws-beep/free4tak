"""
objective_score.py — sbot 통합 객관 점수 1차 검증 (2026-12-05, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-05): "각 소스 점수를 0베이스에서 객관화해서 6개 슬롯에 점수 순으로 — 문제는 내부 점수가 상승장·보통장에
맞춰져 있고 시총 작은 종목이 불리하다는 것. 후보 모두와 텔레그램까지 무한 경쟁."
  · 잣대(출처 무관, 전부 '비율'이라 시총과 무관):
      rs5·rs20  최근 5·20일 시장(중앙값) 대비 수익        vsurge  오늘 거래대금 ÷ 직전 20일 평균
      flow5     5일 외국인+기관 순매수 금액 ÷ 거래대금      pos60   60일 최고가 대비 위치
      atr       20일 평균 하루 변동폭(%)                    ma20    20일선 대비 거리
  · 시총 → 체급 나눔: 20일 평균 거래대금으로 그날 대·중·소 3체급, 각 잣대는 '같은 체급 안 백분위'
  · 국면 → 따로 배움: 그날 20일선 위 종목 비율(core/market_regime와 같은 정의) <35 / 35~50 / 50↑
  · 정답: 다음 날 시가 매수 → 5거래일째 종가, 같은 기간 시장 중앙값 대비 초과수익(비용 0.25%는 결과표에서 뺌)
  · 배우기: 국면별로 잣대마다 10칸(백분위 구간) 평균 초과수익을 앞 기간에서 배워 더함 → 그날 순위 0~100 = 점수
  · 시험: 앞 기간(~2025-12)으로 배우고 뒤 기간(2026-01~)에 매긴 점수가 실제로 맞았나(상위 10%·하위 10%)
실행: venv/bin/python backtest/objective_score.py            (캐시: backtest/data/objective_features.pkl)
"""
import os
import sqlite3
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KR_DB = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")
CACHE = os.path.join(BASE, "backtest", "data", "objective_features.pkl")
FEATS = ["rs5", "rs20", "vsurge", "flow5", "pos60", "atr", "ma20"]
BINS = 10
MIN_TV20 = 5e8           # 20일 평균 거래대금 5억 미만은 못 사는 종목으로 봄
TRAIN_END = "2025-12-31"
HOLD = 5
COST = 0.25


def regime_band(b):
    return "하락(<35)" if b < 35 else ("보통(35~50)" if b < 50 else "상승(50↑)")


def load():
    if os.path.exists(CACHE):
        return pd.read_pickle(CACHE)
    c = sqlite3.connect(f"file:{KR_DB}?mode=ro", uri=True)
    df = pd.read_sql("SELECT stock_name n, date d, open_price o, close_price c, high_price h, low_price l, "
                     "trade_value tv, foreign_net_buy f, institution_net_buy i FROM kr_stock_daily_data "
                     "WHERE close_price > 0", c)
    df = df.sort_values(["n", "d"]).reset_index(drop=True)
    for k in ("o", "h", "l"):
        df[k] = df[k].where(df[k] > 0, df["c"])
    df["tv"] = df["tv"].fillna(0).astype(float)
    g = df.groupby("n", sort=False)
    df["r1"] = g["c"].pct_change()
    df.loc[df["r1"].abs() > 0.35, "r1"] = np.nan          # 액면분할·병합 같은 비정상 점프
    # 시장 중앙값 하루 수익 → 누적(초과수익 기준선)
    mkt = df.groupby("d")["r1"].median().fillna(0)
    midx = (1 + mkt).cumprod()
    df["m"] = df["d"].map(midx)
    df["ret5"] = g["c"].pct_change(5)
    df["ret20"] = g["c"].pct_change(20)
    df["mret5"] = g["m"].pct_change(5)
    df["mret20"] = g["m"].pct_change(20)
    df["rs5"] = df["ret5"] - df["mret5"]
    df["rs20"] = df["ret20"] - df["mret20"]
    tv20 = g["tv"].transform(lambda s: s.shift(1).rolling(20, min_periods=15).mean())
    df["tv20"] = g["tv"].transform(lambda s: s.rolling(20, min_periods=15).mean())
    df["vsurge"] = df["tv"] / tv20
    # 수급 기록이 없는 날(외인·기관 둘 다 0/빈칸 — 2025-04 전·수집 누락)은 빈칸으로(0으로 세면 '중립'으로 몰림)
    nofl = (df["f"].fillna(0) == 0) & (df["i"].fillna(0) == 0)
    money = ((df["f"].fillna(0) + df["i"].fillna(0)) * df["c"]).where(~nofl)
    df["flow5"] = money.groupby(df["n"]).transform(lambda s: s.rolling(5).sum()) / \
        df["tv"].groupby(df["n"]).transform(lambda s: s.rolling(5).sum()).replace(0, np.nan)
    hi60 = g["h"].transform(lambda s: s.rolling(60, min_periods=40).max())
    df["pos60"] = df["c"] / hi60 - 1
    rng = (df["h"] - df["l"]) / df["c"]
    df["atr"] = rng.groupby(df["n"]).transform(lambda s: s.rolling(20, min_periods=15).mean())
    ma20 = g["c"].transform(lambda s: s.rolling(20, min_periods=20).mean())
    df["ma20"] = df["c"] / ma20 - 1
    # 국면: 20일선(직전 20일 평균) 위 비율
    prev_ma = g["c"].transform(lambda s: s.shift(1).rolling(20, min_periods=20).mean())
    above = (df["c"] > prev_ma).where(prev_ma.notna())
    br = above.groupby(df["d"]).mean() * 100
    df["breadth"] = df["d"].map(br)
    # 정답: 다음 날 시가 → HOLD거래일째 종가, 시장 대비
    nxt_o = g["o"].shift(-1)
    fut_c = g["c"].shift(-HOLD)
    fut_m = g["m"].shift(-HOLD)
    df["y"] = (fut_c / nxt_o - 1) - (fut_m / df["m"] - 1)
    df.loc[df["y"].abs() > 1.0, "y"] = np.nan       # 정리매매·분할 같은 비정상
    df["y_raw"] = fut_c / nxt_o - 1
    df = df[df["tv20"] >= MIN_TV20].copy()
    df["tier"] = df.groupby("d")["tv20"].transform(lambda s: pd.qcut(s.rank(method="first"), 3, labels=False))
    for f in FEATS:
        df[f + "_p"] = df.groupby(["d", "tier"])[f].rank(pct=True)
    df["band"] = df["breadth"].map(regime_band)
    keep = ["n", "d", "c", "tier", "band", "breadth", "y", "y_raw"] + FEATS + [f + "_p" for f in FEATS]
    df = df[keep].dropna(subset=["breadth"])
    # 기준선 = 그날 살 수 있는 종목 전체 평균(중앙값 기준은 평균보다 낮아 모든 칸이 +로 보였음)
    df["y"] = df["y"] - df.groupby("d")["y"].transform("mean")
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    df.to_pickle(CACHE)
    return df


def fit(train):
    """국면별·잣대별 10칸 평균 초과수익(%) 표."""
    tbl = {}
    for band, t in train.groupby("band"):
        t = t.dropna(subset=["y"])
        mu = t["y"].mean()
        for f in FEATS:
            b = np.minimum((t[f + "_p"] * BINS).fillna(-1).astype(int), BINS - 1)
            m = t.groupby(b)["y"].mean() - mu
            tbl[(band, f)] = {k: v * 100 for k, v in m.items() if k >= 0}
    return tbl


def score(df, tbl):
    s = np.zeros(len(df))
    for f in FEATS:
        b = np.minimum((df[f + "_p"] * BINS).fillna(-1).astype(int), BINS - 1).to_numpy()
        bands = df["band"].to_numpy()
        s += np.array([tbl.get((bd, f), {}).get(k, 0.0) for bd, k in zip(bands, b)])
    out = df.copy()
    out["raw"] = s
    out["score"] = out.groupby("d")["raw"].rank(pct=True) * 100
    return out


def report(test, title):
    t = test.dropna(subset=["y"])
    print(f"\n=== {title} — {t['d'].min()}~{t['d'].max()} · {len(t):,}건 (5일 보유, 그날 전체 평균 대비 %p — 비용 전) ===")
    print(f"{'국면':12s} {'일수':>4s} | {'하위10%':>8s} {'중간':>8s} {'상위10%':>8s} {'상위2%':>8s} | 상위10% 평균보다 나은 비율 | 상위10% 실수익(비용 뺌)")
    for band in ["상승(50↑)", "보통(35~50)", "하락(<35)", "전체"]:
        x = t if band == "전체" else t[t["band"] == band]
        if x.empty:
            continue
        lo = x[x["score"] <= 10]["y"].mean() * 100
        mid = x[(x["score"] > 45) & (x["score"] <= 55)]["y"].mean() * 100
        top = x[x["score"] > 90]
        t2 = x[x["score"] > 98]["y"].mean() * 100
        print(f"{band:12s} {x['d'].nunique():4d} | {lo:+7.2f} {mid:+8.2f} {top['y'].mean() * 100:+8.2f} {t2:+8.2f} | "
              f"{(top['y'] > 0).mean() * 100:6.0f}% | {top['y_raw'].mean() * 100 - COST:+6.2f}%")


def show_table(tbl):
    print("\n=== 국면별 잣대 효과 (배운 기간, 하위 10칸 → 상위 10칸 평균 초과수익 %p, 5일) ===")
    names = {"rs5": "5일 힘", "rs20": "20일 힘", "vsurge": "거래대금 급증", "flow5": "외인+기관 수급",
             "pos60": "60일 고점 위치", "atr": "변동폭", "ma20": "20일선 거리"}
    for band in ["상승(50↑)", "보통(35~50)", "하락(<35)"]:
        print(f"[{band}]")
        for f in FEATS:
            m = tbl.get((band, f))
            if m:
                lo, hi = m.get(0, 0), m.get(BINS - 1, 0)
                arrow = "↑높을수록 좋음" if hi - lo > 0.3 else ("↓낮을수록 좋음" if lo - hi > 0.3 else "· 별 차이 없음")
                cells = " ".join(f"{m.get(k, 0):+.1f}" for k in range(BINS))
                print(f"   {names[f]:10s} {arrow:12s} [{cells}]")


def main():
    df = load()
    print(f"데이터 {len(df):,}행 · {df['d'].min()}~{df['d'].max()} · 종목 {df['n'].nunique():,}")
    train = df[df["d"] <= TRAIN_END]
    test = df[df["d"] > TRAIN_END]
    tbl = fit(train)
    show_table(tbl)
    report(score(test, tbl), "시험(뒤 기간, 앞 기간으로 배운 점수)")
    tbl2 = fit(test)
    report(score(train, tbl2), "거꾸로 시험(뒤로 배워 앞에 매김 — 안정성 확인)")
    return df, tbl




def candidate_check(df=None):
    """sbot 실제 후보(candidate_log 11-16~)·텔레그램·유튜브에 새 점수 → 기존 점수와 맞붙이기.
    배우기는 2026-10-31까지(후보 기간과 안 겹치게), 후보 날짜 종가 기준 점수(그날 장중 후보라 하루 늦은 정보 아님 — 전날 종가로 매김)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import sbot_candidate_review as scr
    import youtube_pick_review as Y
    import telegram_buzz_review as TB
    df = load() if df is None else df
    tbl = fit(df[df["d"] <= "2026-10-31"])
    sc = score(df[df["d"] >= "2026-11-01"], tbl)
    days = sorted(sc["d"].unique())
    prev = {d: days[i - 1] for i, d in enumerate(days) if i}
    key = sc.set_index(["n", "d"])["score"].to_dict()
    cs = scr.candidates()
    dd = scr.daily({c["name"] for c in cs if c["name"]})
    rows = []
    for c in cs:
        r = dd.get(c["name"])
        f = scr.fwd(r, c["date"], c["price"]) if r else None
        pd_ = prev.get(c["date"])
        if not f or not pd_:
            continue
        f.update(c)
        f["new"] = key.get((c["name"], pd_))
        f["src"] = c["grade"] if c["mode"] != "scored" else "관심그룹"
        rows.append(f)
    rows = [r for r in rows if r["new"] is not None]
    print(f"\n=== sbot 실제 후보에 새 점수(전날 종가 기준) — {len(rows)}건 · 11-16~ ===")
    scr.table("새 점수대별 (후보 전체)", [(n, [x for x in rows if lo <= x["new"] < hi]) for n, lo, hi in
                                     [("~20", 0, 20), ("20~40", 20, 40), ("40~60", 40, 60), ("60~80", 60, 80), ("80~", 80, 101)]])
    # 하루 6자리: 새 점수 상위 6 vs 기존 점수 상위 6 vs 무작위(전체 평균)
    by = {}
    for x in rows:
        by.setdefault(x["date"], {})
        cur = by[x["date"]].get(x["name"])
        if cur is None or x["score"] > cur["score"]:
            by[x["date"]][x["name"]] = x
    top_new, top_old, allx = [], [], []
    for d, m in by.items():
        xs = list(m.values())
        allx += xs
        top_new += sorted(xs, key=lambda x: -x["new"])[:6]
        top_old += sorted(xs, key=lambda x: -x["score"])[:6]
    scr.table("하루 6자리 — 어떻게 고르나 (같은 날 같은 종목은 한 번)", [
        ("새 점수 상위 6", top_new), ("기존 점수 상위 6", top_old), ("후보 전체 평균", allx)])
    srcs = sorted({x["src"] for x in rows})
    print("\n소스별 새 점수 평균: " + " · ".join(
        f"{s} {np.mean([x['new'] for x in rows if x['src'] == s]):.0f}점(n{sum(1 for x in rows if x['src'] == s)})" for s in srcs))
    # 텔레그램·유튜브(MTN·매경)도 같은 잣대로
    for label, ps in (("텔레그램 부각", TB.buzz()),
                      ("유튜브 MTN·매경", [p for p in Y.picks() if p["date"] >= "2026-11-01" and p["ch"] != "토마토TV 증권통"])):
        vals = [key.get((p["name"], prev.get(p["date"]))) for p in ps]
        vals = [v for v in vals if v is not None]
        if vals:
            print(f"{label}: 새 점수 평균 {np.mean(vals):.0f}점 · 80점↑ {sum(v >= 80 for v in vals)}/{len(vals)}")
    print("기간 국면: " + ", ".join(f"{b} {n}일" for b, n in
                                sc[sc['d'] >= '2026-11-16'].groupby('band')['d'].nunique().items()))


if __name__ == "__main__":
    if "--cand" in sys.argv:
        candidate_check()
    else:
        main()
