"""
telegram_buzz_review.py — 매경 '텔레그램 부각' 코너 종목 평가 (2026-12-05, 대장 "유튜브 텔레그램 자료 분석 마저")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
intelligence/youtube_picks.db telegram_buzz(매경 라이브 14시쯤 '텔레그램에서 부각된 종목' 코너, 11-12~)를 일봉으로 따라감.
대장(11-11): "sbot에 어울려 보인다 — 나중에 비교" → 같은 기간 유튜브 목표가 추천(MTN·매경)과 나란히.
  · 매수 두 가지: 당일 종가(코너가 14시쯤이라 장중에 살 수 있음) / 다음 날 시가
  · 1·3·5·10거래일 뒤 수익, 시장(동일 가중) 대비, 10일 안 +5%·+10%, 리나 일반 규칙으로 팔면
  · 이유(reason) 글자로 나눔: 이미 급등(강세·급등·상한가) vs 재료(수혜·기대·임상·공시·탑픽)
실행: venv/bin/python backtest/telegram_buzz_review.py
"""
import os
import re
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sbot_candidate_review as scr  # noqa: E402
import youtube_pick_review as Y  # noqa: E402

HOT = re.compile(r"강세|급등|상한가|신고가|랠리|% ?대?\s*상승|오름|뛰")


def buzz():
    c = scr.ro(Y.YT_DB)
    seen, out = set(), []
    for d, n, ch, reason, ca in c.execute("SELECT pick_date, stock_name, channel, reason, created_at FROM telegram_buzz"):
        n = (n or "").strip()
        if n and (d, n) not in seen:
            seen.add((d, n))
            out.append(dict(date=d, name=n, ch=ch, reason=reason or "", hot=bool(HOT.search(reason or ""))))
    return out


def ev(p, rows, mkt, same_day):
    ds = [r[0] for r in rows]
    if same_day:
        if p["date"] not in ds:
            return None
        i = ds.index(p["date"])
        entry, start = rows[i][2], i + 1           # 종가 매수 → 다음 날부터 셈
    else:
        nx = [k for k, d in enumerate(ds) if d > p["date"]]
        if not nx:
            return None
        i = start = nx[0]
        entry = rows[i][1]
    if entry <= 0:
        return None
    r = dict(p)
    base_d = ds[i] if same_day else (ds[i - 1] if i > 0 else None)
    for k in (1, 3, 5, 10):
        j = (i + k) if same_day else (i + k - 1)
        if j < len(rows):
            r[f"d{k}"] = (rows[j][2] / entry - 1) * 100
            if base_d in mkt and ds[j] in mkt:
                r[f"x{k}"] = r[f"d{k}"] - (mkt[ds[j]] / mkt[base_d] - 1) * 100
    win = rows[start:start + 10]
    if not win:
        return None
    r["hit5"] = max(x[3] for x in win) >= entry * 1.05
    r["hit10"] = max(x[3] for x in win) >= entry * 1.10
    r["dd"] = (min(x[4] for x in win) / entry - 1) * 100
    if len(rows) - start >= 10:
        r["rule"] = Y.sim_exit(rows[start:], entry)
    return r


def table(title, groups):
    print(f"\n=== {title} ===")
    print(f"{'구분':22s} {'건수':>4s} | {'1일':^20s} | {'3일':^20s} | {'5일':^20s} | {'10일':^20s} | 시장대비5일 | 시장대비10일 | +5%찍음 | +10%찍음 | 리나규칙(10일지난것)")
    for name, xs in groups:
        if not xs:
            continue
        f = lambda v: f"{st.mean(v):+6.2f}%p" if v else "    -   "
        x5 = [x["x5"] for x in xs if x.get("x5") is not None]
        x10 = [x["x10"] for x in xs if x.get("x10") is not None]
        ru = [x["rule"] for x in xs if x.get("rule") is not None]
        rule = f"{st.mean(ru):+.2f}% 이김{sum(a > 0 for a in ru) / len(ru) * 100:.0f}% n{len(ru)}" if ru else "-"
        print(f"{name:22s} {len(xs):4d} | {Y.summ(xs, 'd1')} | {Y.summ(xs, 'd3')} | {Y.summ(xs, 'd5')} | {Y.summ(xs, 'd10')} | "
              f"{f(x5):>10s} | {f(x10):>11s} | {sum(x['hit5'] for x in xs) / len(xs) * 100:6.0f}% | "
              f"{sum(x['hit10'] for x in xs) / len(xs) * 100:7.0f}% | {rule}")


def main():
    bz = buzz()
    first = min(p["date"] for p in bz)
    yt = [p for p in Y.picks() if p["date"] >= first and p["ch"] != "토마토TV 증권통"]
    names = {p["name"] for p in bz} | {p["name"] for p in yt}
    dd = Y.all_daily(names)
    mkt = Y.market_curve()
    tm, tt = scr.theme_members(), scr.top_themes(10)
    res = {}
    for key, same in (("종가", True), ("시가", False)):
        rb = [r for p in bz if dd.get(p["name"]) for r in [ev(p, dd[p["name"]], mkt, same)] if r]
        ry = [r for p in yt if dd.get(p["name"]) for r in [ev(p, dd[p["name"]], mkt, same)] if r]
        res[key] = (rb, ry)
    print(f"텔레그램 부각 {len(bz)}건(같은 날 중복 제거, {first}~) · 같은 기간 유튜브 목표가 추천(MTN·매경) {len(yt)}건")
    rb, ry = res["종가"]
    table("① 당일 종가 매수", [("텔레그램 부각", rb), ("유튜브 목표가(MTN·매경)", ry)])
    rb2, ry2 = res["시가"]
    table("② 다음 날 시가 매수", [("텔레그램 부각", rb2), ("유튜브 목표가(MTN·매경)", ry2)])
    table("③ 텔레그램 — 이유 글자로 (당일 종가)", [("이미 급등·강세", [r for r in rb if r["hot"]]),
                                            ("재료·기대", [r for r in rb if not r["hot"]])])
    for r in rb:
        lead = scr.lead_at(tt, r["date"], "1415")
        th = tm.get(r["name"], set())
        r["lead"] = None if lead is None or not th else bool(th & lead)
    table("④ 텔레그램 — 주도 테마(상위10, 14:15 기준) 안/밖", [("안", [r for r in rb if r["lead"] is True]),
                                                       ("밖", [r for r in rb if r["lead"] is False])])
    ytn = {(p["date"], p["name"]) for p in yt}
    ytnames = defaultdict(list)
    for p in yt:
        ytnames[p["name"]].append(p["date"])
    print(f"\n같은 날 유튜브 목표가 추천에도 나온 종목: {sum(1 for r in rb if (r['date'], r['name']) in ytn)}건")
    print("\n=== ⑤ 텔레그램 부각 종목별 (당일 종가 → 5일) ===")
    for r in sorted(rb, key=lambda r: (r["date"], r["name"])):
        print(f"  {r['date']} {r['name']:12s} 5일 {r.get('d5', float('nan')):+6.2f}% · 10일 {r.get('d10', float('nan')):+6.2f}% "
              f"· {'🔥' if r['hot'] else '  '} {r['reason'][:40]}")


if __name__ == "__main__":
    main()
