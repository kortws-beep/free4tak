"""
entry_timing_scenarios.py — 그날 '언제 사나' 시나리오 비교 (2026-12-23, 2차 ⑥ 매수 시점 · 대장 낚시 4단계의 ③)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "정형적인 시점도 중요하지만 장중 날씨 변화도 반영하잖아 — 그리고 양 지수와 나스닥 선물 흐름이 일치할 때 들어가는 시점 등
몇 가지 시나리오를 준비해야." → **같은 종목·같은 날**에 사는 시각만 바꿔 보고(종목 효과를 빼고 시점 효과만), 그 뒤는 현행 sbot
출구(-10% / +5% 30% → 고점 -3%)로 똑같이 팖(backtest/exit_model_replay.simulate).
  · 후보: sbot·daybot 후보·매수 종목(backtest/data/minute_cache.db signal_targets)의 신호일 — 그날 분봉이 있는 것만
  · 장중 지수·나스닥 선물: intelligence/us_intraday.db ticks(장중 날씨 감시가 1분마다 쌓는 것, 12-07~) — KODEX200·코스닥150·NQ=F
  · 시나리오
      A0905·A0930·A1030·A1430 = 정해진 시각
      B 날씨 좋을 때 = 09:30부터, 두 지수 모두 장중 고점 대비 -1.0%보다 덜 빠졌을 때 처음
      C 브레이크 뒤 반등 = 09:05부터, 한 지수라도 장중 고점 대비 -1.6% 이상 빠진 뒤 그 저점에서 +0.5% 되돌린 첫 분
      D 셋 다 오를 때 = 09:10부터, KODEX200·코스닥150·나스닥 선물 10분 등락이 모두 +일 때 처음
      E 셋 다 내릴 땐 피함 = 09:30에 사되 셋 다 10분 등락 -이면 그날 안 삼
  · 결과: 산 건수 · 그날 종가까지 · 다음 날 종가까지 · 현행 출구로 끝까지 · 같은 종목이 A0905에도 있었을 때 짝 비교
읽기 전용 · AI 0. 실행: venv/bin/python3 backtest/entry_timing_scenarios.py [시작일]
⚠️ 12-07~ 지수 분봉뿐(대부분 하락·횡보장) — 1~2달 쌓인 뒤 다시.
"""
import bisect
import collections
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "backtest"))
import exit_model_replay as R  # noqa: E402

MINUTE = os.path.join(BASE, "backtest", "data", "minute_cache.db")
TICKS = os.path.join(BASE, "intelligence", "us_intraday.db")
SCEN = ["A0905", "A0930", "A1030", "A1430", "B", "C", "D", "E"]
LABEL = {"A0905": "A 09:05", "A0930": "A 09:30", "A1030": "A 10:30", "A1430": "A 14:30", "B": "B 날씨 좋을 때(-1% 안)",
         "C": "C 브레이크(-1.6%) 뒤 +0.5% 반등", "D": "D 셋 다 오를 때(10분)", "E": "E 09:30·셋 다 내리면 피함"}


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def index_day(day: str, t=None) -> dict:
    """{sym: [(HHMM, 가격)]} — 나스닥 선물은 실제 시세 시각(quote_ts) 기준(야후 약 10분 늦음)."""
    t = t or _ro(TICKS)
    out = collections.defaultdict(dict)
    for ts, sym, p, qt in t.execute("SELECT ts, sym, price, quote_ts FROM ticks WHERE ts LIKE ? AND sym IN "
                                    "('069500','229200','NQ=F') AND price>0", (day + "%",)):
        key = ((qt if sym == "NQ=F" and qt else ts) or "")[11:16].replace(":", "")
        if key:
            out[sym][key] = p
    return {s: sorted(v.items()) for s, v in out.items()}


def _at(series, hhmm):
    """그 시각까지 마지막 값."""
    ks = [k for k, _ in series]
    i = bisect.bisect_right(ks, hhmm) - 1
    return series[i][1] if i >= 0 else None


def entry_time(scen: str, bars: list, idx: dict):
    """bars = [(HHMMSS, 가격)] → (HHMMSS, 가격) 또는 None."""
    def first_at(t0):
        return next(((t, p) for t, p in bars if t >= t0), None)
    if scen.startswith("A"):
        return first_at(scen[1:] + "00")
    k2, kq, nq = idx.get("069500"), idx.get("229200"), idx.get("NQ=F")
    if not (k2 and kq):
        return None

    def dd(series, hhmm):
        vals = [p for k, p in series if k <= hhmm]
        return (vals[-1] / max(vals) - 1) * 100 if vals else 0

    def r10(series, hhmm):
        now = _at(series, hhmm)
        h, m = int(hhmm[:2]), int(hhmm[2:])
        mm = h * 60 + m - 10
        old = _at(series, f"{mm // 60:02d}{mm % 60:02d}")
        return (now / old - 1) * 100 if now and old else None
    if scen == "B":
        for t, p in bars:
            if t >= "093000" and dd(k2, t[:4]) > -1.0 and dd(kq, t[:4]) > -1.0:
                return t, p
        return None
    if scen == "C":
        lows = {}
        for t, p in bars:
            if t < "090500":
                continue
            hm = t[:4]
            for s in (k2, kq):
                vals = [x for k, x in s if k <= hm]
                if vals and (vals[-1] / max(vals) - 1) * 100 <= -1.6:
                    lows[id(s)] = min(lows.get(id(s), vals[-1]), vals[-1])
            for s in (k2, kq):
                lo = lows.get(id(s))
                now = _at(s, hm)
                if lo and now and now >= lo * 1.005:
                    return t, p
        return None
    if scen == "D":
        if not nq:
            return None
        for t, p in bars:
            if t >= "091000":
                rs = [r10(s, t[:4]) for s in (k2, kq, nq)]
                if all(x is not None and x > 0 for x in rs):
                    return t, p
        return None
    if scen == "E":
        e = first_at("093000")
        if not e or not nq:
            return e
        rs = [r10(s, e[0][:4]) for s in (k2, kq, nq)]
        return None if all(x is not None and x < 0 for x in rs) else e
    return None


def candidates(since: str) -> list:
    m = _ro(MINUTE)
    seen, out = set(), []
    for code, src, day in m.execute("SELECT code, source, signal_date FROM signal_targets WHERE signal_date>=? "
                                    "AND (source LIKE 'sbot%' OR source LIKE 'daybot%') ORDER BY signal_date", (since,)):
        if (code, day) in seen:
            continue
        seen.add((code, day))
        out.append({"code": code, "day": day, "src": src.split(":")[0]})
    return out


def main(since: str = "2026-12-07"):
    m = _ro(MINUTE)
    t = _ro(TICKS)
    path = R.Path()
    idx_cache = {}
    res = collections.defaultdict(list)
    n_cand = 0
    for c in candidates(since):
        bars = [(tm, p) for tm, p in m.execute("SELECT time, price FROM bars WHERE code=? AND date=? ORDER BY time",
                                               (c["code"], c["day"])).fetchall() if "090000" <= tm <= "152000"]
        if len(bars) < 100:
            continue
        name = path.name_of(c["code"])
        if not name:
            continue
        if c["day"] not in idx_cache:
            idx_cache[c["day"]] = index_day(c["day"], t)
        idx = idx_cache[c["day"]]
        n_cand += 1
        close = bars[-1][1]
        got = {}
        for sc in SCEN:
            e = entry_time(sc, bars, idx)
            if not e:
                continue
            p = {"code": c["code"], "name": name, "price": float(e[1]), "qty": 1,
                 "bt": f"{c['day']} {e[0][:2]}:{e[0][2:4]}:{e[0][4:6]}"}
            hist, days, _n = path.days_from(p)
            if not days:
                continue
            s = R.simulate(p, hist, days, "FULL", "E0")
            nxt = days[1][2] if len(days) > 1 else None
            got[sc] = {"ret": s["ret"], "day": close / e[1] - 1, "d1": (nxt / e[1] - 1) if nxt else None, "t": e[0]}
        for sc, v in got.items():
            v["pair"] = (v["ret"] - got["A0905"]["ret"]) if "A0905" in got else None
            res[sc].append(v)
    print(f"# 그날 '언제 사나' 시나리오 ({since}~, 후보 {n_cand}개 종목·날 · 출구 = 현행 sbot · 비용 왕복 0.22%)\n")
    print("| 시나리오 | 산 건수 | 그날 종가까지 | 다음 날 종가까지 | 현행 출구 끝까지(승률) | A 09:05와 짝 비교 | 평균 산 시각 |\n"
          "|---|---|---|---|---|---|---|")
    for sc in SCEN:
        v = res.get(sc) or []
        if not v:
            continue
        n = len(v)
        d1 = [x["d1"] for x in v if x["d1"] is not None]
        pr = [x["pair"] for x in v if x["pair"] is not None]
        ts = sorted(x["t"] for x in v)
        print(f"| {LABEL[sc]} | {n} ({n / n_cand * 100:.0f}%) | {sum(x['day'] for x in v) / n * 100:+.2f}% | "
              f"{(sum(d1) / len(d1) * 100) if d1 else 0:+.2f}% | {sum(x['ret'] for x in v) / n * 100:+.2f}% "
              f"({sum(1 for x in v if x['ret'] > 0) / n * 100:.0f}%) | {(sum(pr) / len(pr) * 100) if pr else 0:+.2f}%p ({len(pr)}) | "
              f"{ts[len(ts) // 2][:2]}:{ts[len(ts) // 2][2:4]} |")
    print("\n※ 짝 비교 = 같은 종목·같은 날 A 09:05에 산 것 대비(+면 그 시나리오가 나음). 12-07~ 13거래일(하락·횡보장 위주)이라 1~2달 뒤 다시.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-12-07")
