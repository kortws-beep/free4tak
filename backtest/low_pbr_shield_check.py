"""
low_pbr_shield_check.py — 저PBR(특히 지주사)이 '반도체·주력 섹터 쉬는 날' 방패가 되나 (2026-12-03, 대장)
================================================================
[비개발자용 설명]
대장(12-03): '주가 누르기 방지법'(PBR 0.8배 미만 상속·증여 평가) 통과 → "반도체가 쉴 때나 주력 섹터가 쉴 때 방패용으로도
괜찮은 듯 — 물론 데이터로 검증". 그래서:
  · 대상: 한투 관심그룹 종목 + 섹터 엔진 '지주사' 종목. PBR은 네이버 현재값(지난 1년 내내 비슷했다고 가정 — 한계).
  · 묶음: 저PBR(<0.8) / 저PBR 지주사 / 기존 방패_ 분야 / 전체 평균(시장 대용)
  · 날: 지난 약 1년 중 '반도체 약한 날'(관심그룹 반도체_ 분야 평균 ≤ -1.5%)·'반도체 강한 날'(≥ +1.5%)
  · 비교: 그날 각 묶음 평균 등락 − 전체 평균(초과수익), 이긴 날 비율
일봉: lina_bot/kr_theme_finance.db(이름 키, 미수정 → 하루 ±35% 넘는 건 분할 등으로 보고 뺌)
실행: venv/bin/python backtest/low_pbr_shield_check.py
"""
import datetime
import json
import os
import sqlite3
import statistics as st
import sys
import time
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("core", "intelligence"):
    sys.path.insert(0, os.path.join(BASE, d))
DAILY = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")
CACHE = os.path.join(BASE, "backtest", "data", "pbr_cache.json")
MIXED = {"new", "isee5", "SUB"}
WEAK, STRONG = -1.5, 1.5


def pbr(code: str):
    u = f"https://m.stock.naver.com/api/stock/{code}/integration"
    d = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=8))
    v = next((x.get("value") for x in d.get("totalInfos", []) if x.get("code") == "pbr"), None)
    try:
        return float(str(v).replace("배", "").replace(",", ""))
    except (TypeError, ValueError):
        return None


def universe():
    import kr_heatmap
    groups = {g: v for g, v in kr_heatmap.load_groups().items() if g not in MIXED}
    uni = {}
    for g, v in groups.items():
        for c, n in v:
            uni.setdefault(c, {"name": n, "groups": set()})["groups"].add(g)
    c = sqlite3.connect(os.path.join(BASE, "intelligence", "sector_engine.db"))
    hold = set()
    for code, name in c.execute("SELECT code, name FROM placement WHERE sector LIKE '%지주%'"):
        uni.setdefault(code, {"name": name, "groups": set()})
        hold.add(code)
    return groups, uni, hold


def main():
    groups, uni, hold = universe()
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    try:
        cache = json.load(open(CACHE))
    except (OSError, ValueError):
        cache = {}
    if cache.get("date") != datetime.date.today().isoformat():
        cache = {"date": datetime.date.today().isoformat(), "pbr": {}}
    for code in uni:
        if code not in cache["pbr"]:
            try:
                cache["pbr"][code] = pbr(code)
            except Exception:
                cache["pbr"][code] = None
            time.sleep(0.08)
    json.dump(cache, open(CACHE, "w"))
    P = cache["pbr"]
    low = {c for c in uni if P.get(c) is not None and 0 < P[c] < 0.8}
    low_hold = low & hold
    shield = {c for c, u in uni.items() if any(g.startswith("방패_") for g in u["groups"])}
    semi = {c for c, u in uni.items() if any(g.startswith("반도체_") for g in u["groups"])}
    print(f"대상 {len(uni)} · PBR<0.8 {len(low)} · 그중 지주사 {len(low_hold)} · 방패_ {len(shield)} · 반도체 {len(semi)}")
    print("저PBR 지주사:", ", ".join(f"{uni[c]['name']}({P[c]:.2f})" for c in sorted(low_hold, key=lambda c: P[c])))
    print("저PBR(지주 외) 예:", ", ".join(f"{uni[c]['name']}({P[c]:.2f})" for c in sorted(low - hold, key=lambda c: P[c])[:15]))

    names = {uni[c]["name"]: c for c in uni}
    con = sqlite3.connect(f"file:{DAILY}?mode=ro", uri=True)
    start = (datetime.date.today() - datetime.timedelta(days=370)).isoformat()
    q = ",".join("?" * len(names))
    px = {}
    for d, n, p in con.execute(f"SELECT date, stock_name, close_price FROM kr_stock_daily_data WHERE date >= ? AND stock_name IN ({q})",
                               [start] + list(names)):
        if p:
            px.setdefault(names[n], {})[d] = float(p)
    dates = sorted({d for v in px.values() for d in v})

    def ret(c, d0, d1):
        a, b = px.get(c, {}).get(d0), px.get(c, {}).get(d1)
        if a and b:
            r = (b / a - 1) * 100
            return r if abs(r) < 35 else None
        return None

    def avg(codes, d0, d1):
        rs = [r for r in (ret(c, d0, d1) for c in codes) if r is not None]
        return st.mean(rs) if len(rs) >= 3 else None

    sets = {"저PBR 전체": low, "저PBR 지주사": low_hold, "방패_ 분야": shield}
    res = {"weak": {k: [] for k in sets}, "strong": {k: [] for k in sets}, "all": {k: [] for k in sets}}
    nday = {"weak": 0, "strong": 0, "all": 0}
    for i in range(1, len(dates)):
        d0, d1 = dates[i - 1], dates[i]
        s, m = avg(semi, d0, d1), avg(set(uni), d0, d1)
        if s is None or m is None:
            continue
        kinds = ["all"] + (["weak"] if s <= WEAK else []) + (["strong"] if s >= STRONG else [])
        for kd in kinds:
            nday[kd] += 1
            for k, cs in sets.items():
                a = avg(cs, d0, d1)
                if a is not None:
                    res[kd][k].append(a - m)
    label = {"weak": f"반도체 약한 날(분야 평균 ≤{WEAK}%)", "strong": f"반도체 강한 날(≥+{STRONG}%)", "all": "모든 날"}
    print(f"\n기간 {dates[0]}~{dates[-1]} · 초과수익 = 묶음 평균 − 전체 평균(%p), 이긴 날 = 초과수익>0 비율")
    for kd in ("weak", "strong", "all"):
        print(f"\n■ {label[kd]} — {nday[kd]}일")
        for k, v in res[kd].items():
            if v:
                print(f"   {k:10s} 평균 {st.mean(v):+.2f}%p · 이긴 날 {sum(x > 0 for x in v) / len(v) * 100:.0f}% ({len(v)}일)")


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE, ".env"))
    main()
