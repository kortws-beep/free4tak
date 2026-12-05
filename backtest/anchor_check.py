"""
anchor_check.py — 미국 닻(종목 단위) 검증 + 새 닻 발굴 (2026-12-06, 대장 "검증하고 닻을 늘릴 수 있는 확실한 종목 더 발굴")
================================================================
[비개발자용 설명]
대장 가설(12-02): "미국이 선도하며 주가를 올리면 우리 쪽 연결된 놈들이 따라간다" — 블룸에너지(BE) 닻 + 한국 6종목.
  · 미국 하루 등락(정규장 종가끼리, 야후 일봉) → 그다음 한국 거래일의 한국 종목 '시장 대비' 시가 갭·종가
      시장 = 그날 한국 전 종목 중앙값(리나 일봉 DB)
  · 사건일 = 미국 종목이 ±5% 이상 움직인 날. 같은 방향으로 시장보다 더 움직였으면 '맞음'
  · ① 지금 닻(BE 6종목) 최근 1년  ② 발굴: 미국 AI·전력·원전·반도체·우주 등 대표주 × 한국 거래대금 있는 종목 전부
      '확실' 기준: 사건 10번 이상 · 맞은 비율 65%↑ · 1년을 앞뒤 반으로 나눠 두 기간 모두 평균 같은 방향 +1%p↑(종가 기준)
  · 한계: 일봉이라 미국 시간외·한국 프리장(NXT)은 안 봄, 상관은 원인이 아닐 수 있음(대장 분류·공급망 확인 필요)
실행: venv/bin/python backtest/anchor_check.py [발굴 생략: --no-scan]
"""
import os
import sqlite3
import sys
import time

import numpy as np
import pandas as pd
import requests

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "intelligence"))
KR_DB = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")
CACHE = os.path.join(BASE, "backtest", "data", "us_daily.pkl")
EVENT = 5.0
START = "2025-12-01"          # 최근 1년
US = ["BE", "NVDA", "AMD", "AVGO", "MU", "TSM", "SMCI", "DELL", "VRT", "ETN", "GEV", "CEG", "VST", "OKLO", "SMR",
      "TSLA", "PLTR", "ANET", "COHR", "LITE", "CRWV", "ORCL", "INTC", "AMAT", "LRCX", "KLAC", "TER", "AMKR", "FLNC",
      "ENPH", "FSLR", "RKLB", "ASTS", "LLY", "NVO", "HII", "LMT", "ALB", "QS", "SYM", "GLW", "CRDO", "ALAB", "MRVL",
      "ARM", "IONQ", "RGTI", "QBTS", "NNE", "LEU", "CCJ", "PWR", "HUBB", "NBIS", "IREN", "MSTR", "COIN", "SNDK", "WDC",
      "STX", "APH", "CIEN", "FN", "TTMI", "AAOI", "SOUN", "SERV", "UBER", "AMZN", "GOOGL", "META", "MSFT", "AAPL"]
BENCH = ["QQQ", "SMH"]       # ★ 시장 전체(나스닥)·반도체 전체가 움직인 몫은 빼고 '그 종목 혼자 움직인 날'만 사건으로
IDIO_EVENT = 4.0


def us_daily(tickers):
    old = pd.read_pickle(CACHE) if os.path.exists(CACHE) else {}
    if old and (time.time() - os.path.getmtime(CACHE)) < 6 * 3600 and all(t in old for t in tickers):
        return old
    out = dict(old)
    for t in tickers:
        try:
            j = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{t}?interval=1d&range=2y",
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()
            r = j["chart"]["result"][0]
            ts, cl = r["timestamp"], r["indicators"]["quote"][0]["close"]
            s = pd.Series(cl, index=pd.to_datetime(ts, unit="s", utc=True).tz_convert("America/New_York").strftime("%Y-%m-%d"))
            out[t] = s.dropna().pct_change() * 100
        except Exception as e:
            print(f"  ⚠️ {t} 못 받음: {e}")
        time.sleep(0.4)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    pd.to_pickle(out, CACHE)
    return out


def kr_daily():
    c = sqlite3.connect(f"file:{KR_DB}?mode=ro", uri=True)
    df = pd.read_sql("SELECT stock_name n, date d, open_price o, close_price c, trade_value tv FROM kr_stock_daily_data "
                     "WHERE date >= '2024-11-01' AND close_price > 0", c)
    df = df.sort_values(["n", "d"])
    df["pc"] = df.groupby("n")["c"].shift(1)
    df["o"] = df["o"].where(df["o"] > 0, df["c"])
    df["gap"] = (df["o"] / df["pc"] - 1) * 100
    df["ret"] = (df["c"] / df["pc"] - 1) * 100
    df = df[(df["gap"].abs() < 30) & (df["ret"].abs() < 30)].dropna(subset=["pc"])
    for k in ("gap", "ret"):
        df["x" + k] = df[k] - df.groupby("d")[k].transform("median")
    df["tv20"] = df.groupby("n")["tv"].transform(lambda s: s.rolling(20, min_periods=10).mean())
    return df


def next_kr(us_dates, kr_dates):
    """미국 날짜 D → D 다음 한국 거래일(한국 아침엔 미국 D 종가가 나와 있음)."""
    kr = np.array(sorted(kr_dates))
    m = {}
    for d in us_dates:
        i = np.searchsorted(kr, d, side="right")
        if i < len(kr):
            m[d] = kr[i]
    return m


def pair_stats(us_ret: pd.Series, kr_one: pd.DataFrame, nk: dict, start=START, event=None):
    """→ dict(n, hit, avg_gap, avg_close, h1, h2, corr) 사건일(±EVENT) 기준, 방향 맞춘 평균(%p)."""
    x = kr_one.set_index("d")
    rows = []
    for d, r in us_ret.items():
        if d < start or d not in nk or nk[d] not in x.index:
            continue
        k = x.loc[nk[d]]
        rows.append((d, r, k["xgap"], k["xret"]))
    if len(rows) < 20:
        return None
    a = pd.DataFrame(rows, columns=["d", "us", "g", "c"])
    corr = a["us"].corr(a["c"])
    ev = a[a["us"].abs() >= (event or EVENT)].copy()
    if ev.empty:
        return dict(n=0, corr=corr)
    sgn = np.sign(ev["us"])
    ev["sg"], ev["sc"] = ev["g"] * sgn, ev["c"] * sgn
    mid = a["d"].iloc[len(a) // 2]
    h1, h2 = ev[ev["d"] < mid]["sc"].mean(), ev[ev["d"] >= mid]["sc"].mean()
    return dict(n=len(ev), hit=(ev["sc"] > 0).mean() * 100, avg_gap=ev["sg"].mean(), avg_close=ev["sc"].mean(),
                h1=h1, h2=h2, corr=corr, up=int((ev["us"] > 0).sum()), down=int((ev["us"] < 0).sum()))


def main():
    import us_pairs
    print("미국 일봉 받는 중…")
    us = us_daily(US + BENCH)
    bench = pd.concat([us["QQQ"], us["SMH"]], axis=1).mean(axis=1)
    idio = {t: (v - bench.reindex(v.index)).dropna() for t, v in us.items() if t not in BENCH}
    kr = kr_daily()
    nk = next_kr(sorted({d for s in us.values() for d in s.index}), kr["d"].unique())
    by_name = {n: g for n, g in kr.groupby("n")}

    print(f"\n=== ① 지금 닻: 블룸에너지(BE) → 한국 6종목 · {START}~ · 미국 ±{EVENT:g}% 날 다음 한국 거래일, 시장 대비(방향 맞춤) ===")
    for t, a in us_pairs.STOCK_ANCHORS.items():
        for code, name in a["kr"]:
            s = pair_stats(us[t], by_name.get(name, pd.DataFrame(columns=kr.columns)), nk) if name in by_name else None
            if not s or not s.get("n"):
                print(f"  {name:12s} 데이터 부족")
                continue
            print(f"  {name:12s} 사건 {s['n']:2d}번(↑{s['up']}↓{s['down']}) · 맞음 {s['hit']:3.0f}% · 시가갭 {s['avg_gap']:+.2f}%p · "
                  f"종가 {s['avg_close']:+.2f}%p (앞반 {s['h1']:+.2f} / 뒷반 {s['h2']:+.2f}) · 매일 상관 {s['corr']:+.2f}")
            si = pair_stats(idio[t], by_name[name], nk, event=IDIO_EVENT)
            if si and si.get("n"):
                print(f"  {'':12s} └ BE 혼자 ±{IDIO_EVENT:g}%(나스닥·반도체 뺀) 날 {si['n']:2d}번 · 맞음 {si['hit']:3.0f}% · "
                      f"종가 {si['avg_close']:+.2f}%p (앞 {si['h1']:+.2f}/뒤 {si['h2']:+.2f})")

    if "--no-scan" in sys.argv:
        return
    print(f"\n=== ② 새 닻 발굴: 미국 {len(us)}종목 × 한국(20일 평균 거래대금 30억↑) — '확실' = 그 종목 혼자 ±4%(나스닥·반도체 뺀) 날 10번↑·맞음 65%↑·앞뒤 반 모두 +1%p↑ ===")
    liquid = kr[kr["d"] >= START].groupby("n")["tv20"].median()
    names = [n for n, v in liquid.items() if v and v >= 3e9]
    k = kr[(kr["d"] >= START) & kr["n"].isin(names)]
    XC = k.pivot_table(index="d", columns="n", values="xret")
    XG = k.pivot_table(index="d", columns="n", values="xgap")
    found = []
    cur = {(t, n) for t, a in us_pairs.STOCK_ANCHORS.items() for _, n in a["kr"]}
    for t, s_us in idio.items():
        ev = s_us[(s_us.index >= START) & (s_us.abs() >= IDIO_EVENT)]
        ev = ev[[d in nk and nk[d] in XC.index for d in ev.index]]
        if len(ev) < 10:
            continue
        sgn = np.sign(ev.values)[:, None]
        kd = [nk[d] for d in ev.index]
        C = XC.loc[kd].values * sgn
        G = XG.loc[kd].values * sgn
        n_ok = np.sum(~np.isnan(C), axis=0)
        hit = np.nansum(C > 0, axis=0) / np.maximum(n_ok, 1) * 100
        mid = len(ev) // 2
        with np.errstate(all="ignore"):
            h1, h2 = np.nanmean(C[:mid], axis=0), np.nanmean(C[mid:], axis=0)
            avg_c, avg_g = np.nanmean(C, axis=0), np.nanmean(G, axis=0)
        for jj, n in enumerate(XC.columns):
            if n_ok[jj] >= 10 and hit[jj] >= 65 and h1[jj] >= 1 and h2[jj] >= 1:
                found.append((t, n, dict(n=int(n_ok[jj]), hit=hit[jj], avg_gap=avg_g[jj], avg_close=avg_c[jj], h1=h1[jj],
                                          h2=h2[jj], up=int((ev > 0).sum()), down=int((ev < 0).sum()))))
    found.sort(key=lambda x: -(x[2]["avg_close"] * x[2]["hit"] / 100))
    for t, n, s in found[:70]:
        mark = " ⚓(이미 닻)" if (t, n) in cur else ""
        print(f"  {t:5s} → {n:14s} 사건 {s['n']:2d}(↑{s['up']}↓{s['down']}) · 맞음 {s['hit']:3.0f}% · 갭 {s['avg_gap']:+.2f} · "
              f"종가 {s['avg_close']:+.2f}%p (앞 {s['h1']:+.2f}/뒤 {s['h2']:+.2f}){mark}")
    print(f"  → '확실' 짝 {len(found)}개 (미국 종목별: " + ", ".join(
        f"{t} {sum(1 for x in found if x[0] == t)}" for t in sorted({x[0] for x in found})) + ")")
    return found




EXTRA_OUT = os.path.join(BASE, "intelligence", "anchor_pairs.json")


def discover_extras(top: int = 8, out: str = EXTRA_OUT) -> dict:
    """★ 12-06 대장 "정보는 많을수록 유리" — 닻마다 대장 분류 묶음 말고 '1년 데이터상 같이 움직인 종목'(통계 동반)을 저장.
    기준은 발굴과 같음(사건 10↑·맞음 65%↑·앞뒤 반 모두 +1%p↑), 닻 정의(혼자 기준 여부·기준 %)는 us_pairs.STOCK_ANCHORS를 따름.
    → intelligence/anchor_pairs.json {"date", "pairs": {닻: [{code, name, hit, close, n}]}} — 대시보드 ⚓ 카드가 읽음."""
    import json
    import datetime
    import us_pairs
    tick = sorted({t for k, a in us_pairs.STOCK_ANCHORS.items() for t in a.get("tickers", [k])})
    us = us_daily(sorted(set(US) | set(tick)) + BENCH)
    bench = pd.concat([us["QQQ"], us["SMH"]], axis=1).mean(axis=1)
    kr = kr_daily()
    nk = next_kr(sorted({d for s in us.values() for d in s.index}), kr["d"].unique())
    liquid = kr[kr["d"] >= START].groupby("n")["tv20"].median()
    names = [n for n, v in liquid.items() if v and v >= 3e9]
    k = kr[(kr["d"] >= START) & kr["n"].isin(names)]
    XC = k.pivot_table(index="d", columns="n", values="xret")
    c = sqlite3.connect(f"file:{KR_DB}?mode=ro", uri=True)
    code_of = {n: cd for cd, n in c.execute("SELECT code, name FROM kr_stock_master")}
    res = {}
    for key, a in us_pairs.STOCK_ANCHORS.items():
        ss = [us[t] for t in a.get("tickers", [key]) if t in us]
        if not ss:
            continue
        s = pd.concat(ss, axis=1).mean(axis=1)
        if a.get("idio"):
            s = (s - bench.reindex(s.index)).dropna()
        ev = s[(s.index >= START) & (s.abs() >= a.get("th", EVENT))]
        ev = ev[[d in nk and nk[d] in XC.index for d in ev.index]]
        if len(ev) < 10:
            continue
        C = XC.loc[[nk[d] for d in ev.index]].values * np.sign(ev.values)[:, None]
        n_ok = np.sum(~np.isnan(C), axis=0)
        mid = len(ev) // 2
        with np.errstate(all="ignore"):
            hit = np.nansum(C > 0, axis=0) / np.maximum(n_ok, 1) * 100
            avg, h1, h2 = np.nanmean(C, axis=0), np.nanmean(C[:mid], axis=0), np.nanmean(C[mid:], axis=0)
        cur = {n for _, n in a["kr"]}
        rows = [dict(code=code_of.get(n, ""), name=n, hit=int(round(hit[j])), close=round(float(avg[j]), 1), n=int(n_ok[j]))
                for j, n in enumerate(XC.columns)
                if n not in cur and n_ok[j] >= 10 and hit[j] >= 65 and h1[j] >= 1 and h2[j] >= 1]
        rows.sort(key=lambda r: -(r["close"] * r["hit"]))
        res[key] = rows[:top]
    data = {"date": datetime.date.today().isoformat(), "pairs": res}
    with open(out, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return data


if __name__ == "__main__" and "--extras" in sys.argv:
    d = discover_extras()
    for k, v in d["pairs"].items():
        print(k, "→", ", ".join(f"{r['name']}({r['hit']}%·{r['close']:+.1f})" for r in v))
elif __name__ == "__main__":
    main()
