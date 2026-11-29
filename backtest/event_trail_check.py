"""
event_trail_check.py — 이벤트 창을 '종가로 들고 있기' vs '리나 일반 규칙대로 추적'으로 비교 (2026-11-29, 대장)
================================================================
대장: "종가 기준이 아닌 최고가 기준으로 해야 좀 더 정확 — 리나에 등록하거나 봇이 운영하면 추적을 하게 되니까."
최고가 그대로 쓰면 꼭대기에서 판다고 치는 거라 부풀려짐 → 리나 일반 규칙을 일봉 고가·저가로 따라감:
  +3% 찍으면 추적 시작(고점 -4% 선) → +5%에서 30% 익절 → 나머지 고점 -3% 선. 손절 없음(리나 일반 규칙). 창 끝날 때 남은 건 종가.
  같은 날 고가·저가 순서는 모름 → 보수적으로 '그날 저가가 먼저(전날까지 고점 기준 선)' 처리 후 고가로 고점 갱신.
일봉 고가·저가: 네이버 siseJson(10년). 대상: 검증 통과·후보 창(CES 반도체·IT, 광군제 화장품 창 등).
실행: venv/bin/python backtest/event_trail_check.py
"""
import ast
import bisect
import datetime
import os
import sqlite3
import statistics as st
import sys
import time

import requests

_H = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_H, os.path.join(os.path.dirname(_H), "intelligence")]
import event_calendar as E   # noqa: E402

CACHE = os.path.join(_H, "data", "etf_daily.db")
START, TRAIL1, TP1, TP1_RATIO, TRAIL2 = 3.0, 4.0, 5.0, 0.30, 3.0
# (이벤트, 이름, 코드, 매수: 이벤트 첫 거래일 기준 오프셋(음수=전), 매도 오프셋)
CASES = [("CES", "KODEX 반도체", "091160", -20, -3), ("CES", "TIGER 200 IT", "139260", -10, -1),
         ("광군절", "아모레퍼시픽", "090430", -6, -1), ("광군절", "실리콘투", "257720", -6, -1),
         ("광군절", "TIGER 화장품(재매수)", "228790", 1, 4), ("광군절", "아모레퍼시픽(재매수)", "090430", 1, 4),
         ("지스타", "TIGER K게임", "300610", -10, -1), ("JPM헬스케어", "TIGER 헬스케어", "143860", -20, -3)]


def ohlc(code: str) -> list:
    c = sqlite3.connect(CACHE)
    c.execute("CREATE TABLE IF NOT EXISTS ohlc (code TEXT, date TEXT, high REAL, low REAL, close REAL, PRIMARY KEY(code, date))")
    rows = c.execute("SELECT date, high, low, close FROM ohlc WHERE code=? ORDER BY date", (code,)).fetchall()
    if not rows or rows[-1][0] < (datetime.date.today() - datetime.timedelta(days=5)).isoformat():
        url = (f"https://api.finance.naver.com/siseJson.naver?symbol={code}&requestType=1&startTime=20150101"
               f"&endTime={datetime.date.today():%Y%m%d}&timeframe=day")
        txt = requests.get(url, timeout=15, headers={"User-Agent": "Mozilla/5.0"}).text.strip()
        raw = ast.literal_eval(txt.replace("\n", "").replace("\t", ""))[1:]
        rows = [(r[0][:4] + "-" + r[0][4:6] + "-" + r[0][6:], float(r[2]), float(r[3]), float(r[4])) for r in raw if r[4]]
        c.executemany("INSERT OR REPLACE INTO ohlc VALUES (?,?,?,?,?)", [(code,) + r for r in rows])
        c.commit()
        time.sleep(0.2)
    c.close()
    return rows


def follow(bars: list, entry: float) -> float:
    """리나 일반 규칙 수익률(%) — bars = 매수 다음 날부터 매도일까지 [(high, low, close)]."""
    peak, sold, got = entry, 0.0, 0.0
    for i, (hi, lo, cl) in enumerate(bars):
        up = (peak / entry - 1) * 100
        if up >= START:
            line = peak * (1 - (TRAIL2 if sold else TRAIL1) / 100)
            if lo <= line:
                return got + (1 - sold) * (line / entry - 1) * 100
        peak = max(peak, hi)
        if not sold and (peak / entry - 1) * 100 >= TP1:
            sold, got = TP1_RATIO, TP1_RATIO * TP1
    return got + (1 - sold) * (bars[-1][2] / entry - 1) * 100


def main():
    today = datetime.date.today()
    evs = E.events(2015, today.year)
    print(f"{'이벤트':8s} {'종목':20s} {'n':>2s} | {'종가로 들고 있기':>16s} | {'리나 규칙 추적':>16s} | 추적이 나은 해")
    for ev, nm, code, b, s in CASES:
        rows = ohlc(code)
        ds = [r[0] for r in rows]
        hold, trail = [], []
        for d in [x for x in evs[ev] if x < today - datetime.timedelta(days=10)]:
            i = bisect.bisect_left(ds, d.isoformat())
            if i >= len(ds) or i + b < 0 or i + s >= len(ds) or abs((datetime.date.fromisoformat(ds[i]) - d).days) > 4:
                continue
            ia, iz = i + b, i + s
            entry = rows[ia][3]
            hold.append((rows[iz][3] / entry - 1) * 100)
            trail.append(follow([(r[1], r[2], r[3]) for r in rows[ia + 1:iz + 1]], entry))
        if len(hold) < 4:
            continue
        f = lambda v: f"{st.mean(v):+6.2f}% (+{sum(x > 0 for x in v)}/{len(v)})"
        print(f"{ev:8s} {nm:20s} {len(hold):2d} | {f(hold):>16s} | {f(trail):>16s} | {sum(t > h for t, h in zip(trail, hold))}/{len(hold)}")


if __name__ == "__main__":
    main()
