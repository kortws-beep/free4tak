"""
youtube_pick_review.py — 유튜브(경제방송 라이브) 추천 종목 평가 (2026-12-05, 대장 "일요일 작업 땡겨서 유튜브 평가")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
intelligence/youtube_picks.db(지금 표 + archive)에 쌓인 방송 추천 종목을 일봉으로 다시 따라가 봄.
  · 매수 가정: 추천 다음 거래일 '시가'(방송은 장중·저녁에도 나와서 당일 종가는 미리 본 값이 됨)
  · 1/3/5/10거래일 뒤 종가 수익률, 10일 안에 +5%/+10% 찍었나, 같은 기간 시장 전체(동일 가중) 대비 초과
  · 방송이 말한 목표가·손절가(evaluation 글자)를 숫자로 읽어 10일 안에 어느 쪽이 먼저 닿았나
  · 채널별 · 같은 종목 여러 번 추천 · 첫 추천만 · 주도 테마(theme_open_obs 상위 10) 안/밖
실행: venv/bin/python backtest/youtube_pick_review.py
"""
import os
import re
import statistics as st
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sbot_candidate_review as scr  # noqa: E402

BASE = scr.BASE
YT_DB = os.path.join(BASE, "intelligence", "youtube_picks.db")
HOLD = (1, 3, 5, 10)


def picks():
    c = scr.ro(YT_DB)
    rows = []
    for tbl in ("youtube_picks_archive", "youtube_picks"):
        rows += c.execute(f"SELECT pick_date, stock_name, channel, created_at, evaluation FROM {tbl}").fetchall()
    seen, out = set(), []
    for d, n, ch, ca, ev in rows:
        n = (n or "").strip()
        if not n or (d, n, ch) in seen:
            continue
        seen.add((d, n, ch))
        out.append(dict(date=d, name=n, ch=ch, ev=ev or "", hhmm=(ca or "")[11:16].replace(":", "")))
    return out


def won(s):
    """'4만 4천원' '336000원' '11,000원' '1.2만원' → 원. 못 읽으면 None('억' 들어간 건 시총이라 버림)."""
    s = s.replace(",", "").replace(" ", "")
    if "억" in s:
        return None
    m = re.match(r"(\d+(?:\.\d+)?)(만)?(?:(\d+)천)?(\d+)?", s)
    if not m:
        return None
    v = float(m.group(1))
    if m.group(2):
        v *= 10000
        if m.group(3):
            v += int(m.group(3)) * 1000
        if m.group(4):
            v += int(m.group(4))
    elif s[len(m.group(1)):].startswith("천"):
        v *= 1000
    return v if v > 0 else None


def levels(ev):
    t = re.search(r"목표가\s*[:：]\s*([^/]+)", ev)
    s = re.search(r"손절가\s*[:：]\s*([^/]+)", ev)
    return (won(t.group(1)) if t else None), (won(s.group(1)) if s else None)


def all_daily(names):
    c = scr.ro(scr.KR_DB)
    out = defaultdict(list)
    q = ",".join("?" * len(names))
    for n, d, op, cl, hi, lo in c.execute(
            f"SELECT stock_name, date, open_price, close_price, high_price, low_price FROM kr_stock_daily_data "
            f"WHERE stock_name IN ({q}) AND date >= '2026-10-01' ORDER BY date", list(names)):
        if cl:
            out[n].append((d, float(op or cl), float(cl), float(hi or cl), float(lo or cl)))
    return out


def market_curve():
    """날짜별 시장 전체 동일 가중 일간 수익 → 누적 지수(전일 종가 대비 평균, ±30% 넘는 건 이상치로 뺌)."""
    c = scr.ro(scr.KR_DB)
    prev, day_ret = {}, defaultdict(list)
    for n, d, cl in c.execute("SELECT stock_name, date, close_price FROM kr_stock_daily_data "
                              "WHERE date >= '2026-09-25' AND close_price > 0 ORDER BY date"):
        if n in prev:
            r = cl / prev[n] - 1
            if abs(r) < 0.3:
                day_ret[d].append(r)
        prev[n] = cl
    idx, v = {}, 1.0
    for d in sorted(day_ret):
        v *= 1 + st.mean(day_ret[d])
        idx[d] = v
    return idx


def evaluate(p, rows, mkt):
    ds = [r[0] for r in rows]
    nxt = [i for i, d in enumerate(ds) if d > p["date"]]
    if not nxt:
        return None
    i = nxt[0]
    entry = rows[i][1]
    if entry <= 0:
        return None
    res = dict(p, entry_date=ds[i], entry=entry)
    prev_d = ds[i - 1] if i > 0 else None
    for k in HOLD:
        j = i + k - 1          # k거래일째 종가(매수일 = 1일째)
        if j < len(rows):
            res[f"d{k}"] = (rows[j][2] / entry - 1) * 100
            if prev_d in mkt and ds[j] in mkt:
                # 시장은 매수 전날 종가→같은 날 종가(시가 근사)
                res[f"x{k}"] = res[f"d{k}"] - (mkt[ds[j]] / mkt[prev_d] - 1) * 100
    win = rows[i:i + 10]
    res["days"] = len(win)
    hi = max(r[3] for r in win)
    res["hit5"] = hi >= entry * 1.05
    res["hit10"] = hi >= entry * 1.10
    res["dd"] = (min(r[4] for r in win) / entry - 1) * 100
    tg, sl = levels(p["ev"])
    # 이상한 값(목표가가 매수가 밑, 손절가가 매수가 위 — 받아쓰기 오류) 은 뺌
    tg = tg if tg and entry < tg < entry * 3 else None
    sl = sl if sl and entry * 0.5 < sl < entry else None
    res["tg"], res["sl"] = tg, sl
    first = None
    for r in win:
        hit_sl = sl and r[4] <= sl
        hit_tg = tg and r[3] >= tg
        if hit_sl and hit_tg:
            first = "둘다(같은날)"
            break
        if hit_tg:
            first = "목표"
            break
        if hit_sl:
            first = "손절"
            break
    res["first"] = first
    return res


def summ(xs, k):
    v = [x[k] for x in xs if x.get(k) is not None]
    if not v:
        return "        -       "
    return f"{st.mean(v):+6.2f}%({sum(a > 0 for a in v) / len(v) * 100:3.0f}%↑ n{len(v):3d})"


def table(title, groups):
    print(f"\n=== {title} ===")
    print(f"{'구분':20s} {'건수':>4s} | {'1일':^20s} | {'3일':^20s} | {'5일':^20s} | {'10일':^20s} | 시장대비5일 | 시장대비10일 | +5%찍음 | +10%찍음 | 최대낙폭")
    for name, xs in groups:
        if not xs:
            continue
        h5 = sum(x["hit5"] for x in xs) / len(xs) * 100
        h10 = sum(x["hit10"] for x in xs) / len(xs) * 100
        x5 = [x["x5"] for x in xs if x.get("x5") is not None]
        x10 = [x["x10"] for x in xs if x.get("x10") is not None]
        f = lambda v: f"{st.mean(v):+6.2f}%p" if v else "    -   "
        print(f"{name:20s} {len(xs):4d} | {summ(xs, 'd1')} | {summ(xs, 'd3')} | {summ(xs, 'd5')} | {summ(xs, 'd10')} | "
              f"{f(x5):>10s} | {f(x10):>11s} | {h5:6.0f}% | {h10:7.0f}% | {st.mean(x['dd'] for x in xs):+6.2f}%")


def main():
    ps = picks()
    dd = all_daily({p["name"] for p in ps})
    mkt = market_curve()
    tm, tt = scr.theme_members(), scr.top_themes(10)
    res, miss = [], 0
    for p in ps:
        rows = dd.get(p["name"])
        r = evaluate(p, rows, mkt) if rows else None
        if not r:
            miss += 1
            continue
        lead = scr.lead_at(tt, p["date"], p["hhmm"] or "1530")
        th = tm.get(p["name"], set())
        r["lead"] = None if lead is None or not th else bool(th & lead)
        res.append(r)
    print(f"추천 {len(ps)}건(중복 제거) · 평가 {len(res)}건 · 일봉 못 찾음/아직 매수일 없음 {miss}건 · 기간 "
          f"{min(p['date'] for p in ps)}~{max(p['date'] for p in ps)}")

    chans = sorted({r["ch"] for r in res})
    table("① 전체 · 채널별 (다음 날 시가 매수)", [("전체", res)] + [(c, [r for r in res if r["ch"] == c]) for c in chans])

    # 같은 종목 반복 추천
    cnt = defaultdict(int)
    for r in sorted(res, key=lambda r: r["date"]):
        cnt[(r["ch"], r["name"])] += 1
        r["nth"] = cnt[(r["ch"], r["name"])]
    allcnt = defaultdict(set)
    for r in res:
        allcnt[r["name"]].add(r["ch"])
    table("② 첫 추천 vs 반복 추천 (같은 채널 기준)", [
        ("첫 추천", [r for r in res if r["nth"] == 1]),
        ("2~3번째", [r for r in res if 2 <= r["nth"] <= 3]),
        ("4번째 이상", [r for r in res if r["nth"] >= 4])])
    day_multi = defaultdict(set)
    for r in res:
        day_multi[(r["date"], r["name"])].add(r["ch"])
    table("③ 같은 날 두 채널 이상이 같은 종목", [
        ("한 채널만", [r for r in res if len(day_multi[(r['date'], r['name'])]) == 1]),
        ("두 채널 이상", [r for r in res if len(day_multi[(r['date'], r['name'])]) >= 2])])

    table("④ 주도 테마(상위10) 안/밖 — 추천 시각 기준", [
        ("주도 테마 안", [r for r in res if r["lead"] is True]),
        ("주도 테마 밖", [r for r in res if r["lead"] is False]),
        ("테마 정보 없음", [r for r in res if r["lead"] is None])])
    for c in chans:
        table(f"   └ {c}", [("안", [r for r in res if r["ch"] == c and r["lead"] is True]),
                            ("밖", [r for r in res if r["ch"] == c and r["lead"] is False])])

    months = sorted({r["date"][:7] for r in res})
    table("⑤ 월별", [(m, [r for r in res if r["date"][:7] == m]) for m in months])

    hours = [("장전(~08:59)", lambda h: h and h < "0900"), ("장중(09~15:29)", lambda h: h and "0900" <= h < "1530"),
             ("장후(15:30~)", lambda h: h and h >= "1530"), ("시각 없음(~11-09)", lambda h: not h)]
    table("⑥ 방송 시각", [(n, [r for r in res if f(r["hhmm"])]) for n, f in hours])

    print("\n=== ⑦ 방송이 말한 목표가·손절가 (10거래일 안 어느 쪽 먼저) ===")
    for c in ["전체"] + chans:
        xs = [r for r in res if c == "전체" or r["ch"] == c]
        has = [r for r in xs if r["tg"] or r["sl"]]
        both = [r for r in xs if r["tg"] and r["sl"]]
        fc = defaultdict(int)
        for r in both:
            fc[r["first"] or "아직 둘다 안 닿음"] += 1
        up = [(r["tg"] / r["entry"] - 1) * 100 for r in both]
        dn = [(r["sl"] / r["entry"] - 1) * 100 for r in both]
        print(f"{c:20s} 숫자 있음 {len(has)}/{len(xs)} · 목표·손절 둘다 {len(both)} → "
              + " · ".join(f"{k} {v}" for k, v in sorted(fc.items(), key=lambda kv: -kv[1]))
              + (f" | 평균 목표 {st.mean(up):+.1f}% / 손절 {st.mean(dn):+.1f}%" if both else ""))

    print("\n=== ⑧ 많이 나온 종목 (전체 채널 합, 5회↑) ===")
    by = defaultdict(list)
    for r in res:
        by[r["name"]].append(r)
    for n, xs in sorted(by.items(), key=lambda kv: -len(kv[1]))[:15]:
        if len(xs) < 5:
            break
        d5 = [x["d5"] for x in xs if x.get("d5") is not None]
        print(f"  {n:12s} {len(xs):2d}회 ({', '.join(sorted({x['ch'][:4] for x in xs}))}) 5일 평균 "
              f"{(st.mean(d5) if d5 else float('nan')):+.2f}% · +5%찍음 {sum(x['hit5'] for x in xs)}/{len(xs)}")




def sim_exit(rows_from, entry, stop=15.0, max_days=10, start=3.0, trail1=4.0, tp=5.0, ratio=0.3, trail2=3.0):
    """리나 일반 규칙을 일봉으로 근사(보수적: 그날 저가로 먼저 손절·트레일 확인 → 그다음 고가로 고점 갱신).
    → 비용 0.25% 뺀 수익률(%)."""
    peak, part, got = None, False, 0.0
    for k, (_, op, cl, hi, lo) in enumerate(rows_from[:max_days]):
        if lo <= entry * (1 - stop / 100):
            px = min(op, entry * (1 - stop / 100))
            return got + (1 - (ratio if part else 0)) * (px / entry - 1) * 100 - 0.25
        if peak is not None:
            tr = trail2 if part else trail1
            line = peak * (1 - tr / 100)
            if lo <= line:
                px = min(op, line)
                return got + (1 - (ratio if part else 0)) * (px / entry - 1) * 100 - 0.25
        if hi >= entry * (1 + start / 100):
            peak = max(peak or 0, hi)
        if not part and hi >= entry * (1 + tp / 100):
            part, got = True, ratio * tp
        if peak is not None:
            tr = trail2 if part else trail1
            if cl <= peak * (1 - tr / 100):
                return got + (1 - (ratio if part else 0)) * (cl / entry - 1) * 100 - 0.25
    last = rows_from[min(max_days, len(rows_from)) - 1][2]
    return got + (1 - (ratio if part else 0)) * (last / entry - 1) * 100 - 0.25


def exit_report():
    ps = picks()
    dd = all_daily({p["name"] for p in ps})
    out = []
    cnt = defaultdict(int)
    for p in sorted(ps, key=lambda p: p["date"]):
        cnt[(p["ch"], p["name"])] += 1
        rows = dd.get(p["name"]) or []
        idx = [i for i, r in enumerate(rows) if r[0] > p["date"]]
        if not idx or len(rows) - idx[0] < 10:
            continue
        i = idx[0]
        out.append(dict(ch=p["ch"], nth=cnt[(p["ch"], p["name"])], m=p["date"][:7],
                        r=sim_exit(rows[i:], rows[i][1]), hold=(rows[i + 9][2] / rows[i][1] - 1) * 100 - 0.25))
    print("\n=== ⑨ 리나 일반 규칙으로 팔면 (+3% 추적·+5% 30%·고점 -4/-3%·손절 -15%·최대 10거래일, 비용 0.25%) — 10일 지난 것만 ===")
    def line(n, xs):
        if xs:
            v = [x["r"] for x in xs]
            print(f"  {n:22s} {len(xs):4d}건 · 규칙 평균 {st.mean(v):+.2f}% (이긴 {sum(a > 0 for a in v) / len(v) * 100:.0f}%) "
                  f"· 그냥 10일 보유 {st.mean(x['hold'] for x in xs):+.2f}%")
    line("전체", out)
    for c in sorted({x["ch"] for x in out}):
        line(c, [x for x in out if x["ch"] == c])
    line("첫 추천", [x for x in out if x["nth"] == 1])
    line("같은 채널 2번째 이상", [x for x in out if x["nth"] >= 2])
    for m in sorted({x["m"] for x in out}):
        line(m, [x for x in out if x["m"] == m])
        line(m + " 2번째↑", [x for x in out if x["m"] == m and x["nth"] >= 2])


if __name__ == "__main__":
    main()
    exit_report()
