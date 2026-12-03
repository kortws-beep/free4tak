"""
low_pbr_full_check.py — 저PBR 전체 시장 검증: 그 당시 PBR로 (2026-12-03, 대장)
================================================================
[비개발자용 설명]
대장(12-03): "전체를 대상으로 해야 해, 지주사에 한정하지 말고. 과거를 검증하는 거지. 이 법('주가 누르기 방지법',
PBR 0.8배 미만 상속·증여 평가)의 영향을 생각해서 검증해야 해."
  · 대상: 상장 종목 전체(kr_stock_master, 스팩·우선주·리츠 빼고)
  · PBR은 '그 당시 공개돼 있던' 연간 BPS로 다시 계산: 결산 3개월 뒤(4월 1일)부터 그 해 BPS 사용
      (2024-04-01~ 2023년 BPS · 2025-04-01~ 2024년 · 2026-04-01~ 2025년). 2024년 초(밸류업 직전)엔 2023년 말 BPS(발표 전이라
      약간 앞서 본 셈 — 한계로 표시)
  · A. 선례(법 영향 닮은 사건): 2024 '기업 밸류업 프로그램' — 1/17 금융위 업무보고 'PBR 저평가 해소' → 2/26 발표(실망) → 5/2 확정
      PBR 구간별(0.5↓·0.5~0.8·0.8~1·1↑) 구간 수익의 전체 평균 대비 차이
  · B. 방패: 2024-11~ 반도체(관심그룹 반도체_ 분야 평균) 약한 날·강한 날, 그날 저PBR(<0.8, 그 당시) 평균 − 전체 평균
시세: A는 네이버 siseJson(수정주가), B는 일봉 DB(미수정, 하루 ±35% 넘으면 뺌). 실행: venv/bin/python backtest/low_pbr_full_check.py
"""
import concurrent.futures as cf
import datetime
import json
import os
import re
import sqlite3
import statistics as st
import sys
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("core", "intelligence"):
    sys.path.insert(0, os.path.join(BASE, d))
DAILY = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")
CACHE = os.path.join(BASE, "backtest", "data", "pbr_full_cache.json")
UA = {"User-Agent": "Mozilla/5.0"}
SKIP = re.compile(r"스팩|리츠|우$|우B$|우C$|\d우|ETN|인프라")


def _get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=10).read()


def bps_hist(code):
    d = json.loads(_get(f"https://m.stock.naver.com/api/stock/{code}/finance/annual"))
    fi = d.get("financeInfo") or {}
    act = {t["key"] for t in fi.get("trTitleList") or [] if t.get("isConsensus") != "Y"}
    row = next((r for r in fi.get("rowList") or [] if r.get("title") == "BPS"), None)
    out = {}
    for k, v in ((row or {}).get("columns") or {}).items():
        try:
            if k in act:
                out[k[:4]] = float(str(v.get("value")).replace(",", ""))
        except (TypeError, ValueError):
            pass
    return out


def sise(code, start="20231201", end="20241231"):
    t = _get(f"https://api.finance.naver.com/siseJson.naver?symbol={code}&requestType=1&startTime={start}&endTime={end}&timeframe=day").decode("utf-8", "ignore")
    return {f"{d[:4]}-{d[4:6]}-{d[6:]}": float(c) for d, c in re.findall(r'\["(\d{8})",\s*[\d.]+,\s*[\d.]+,\s*[\d.]+,\s*([\d.]+)', t)}


def collect(codes):
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    try:
        cache = json.load(open(CACHE))
    except (OSError, ValueError):
        cache = {"bps": {}, "sise": {}}
    todo = [c for c in codes if c not in cache["bps"] or c not in cache["sise"]]

    def one(c):
        try:
            b = bps_hist(c)
        except Exception:
            b = {}
        try:
            s = sise(c)
        except Exception:
            s = {}
        return c, b, s
    with cf.ThreadPoolExecutor(8) as ex:
        for i, (c, b, s) in enumerate(ex.map(one, todo), 1):
            cache["bps"][c], cache["sise"][c] = b, s
            if i % 300 == 0:
                print(f"  수집 {i}/{len(todo)}", flush=True)
                json.dump(cache, open(CACHE, "w"))
    json.dump(cache, open(CACHE, "w"))
    return cache


def bps_at(b: dict, day: str):
    """그 날 공개돼 있던 연간 BPS — 결산 다음 해 4월 1일부터 사용. 2024-04-01 전은 2023년(한계: 발표 전)."""
    y = int(day[:4]) - (1 if day[5:] >= "04-01" else 2)
    for yy in (y, y - 1):
        if str(yy) in b and b[str(yy)] > 0:
            return b[str(yy)]
    if day < "2024-04-01" and b.get("2023", 0) > 0:
        return b["2023"]
    return None


def bucket(p):
    return "0.5↓" if p < 0.5 else "0.5~0.8" if p < 0.8 else "0.8~1" if p < 1.0 else "1↑"


def event_study(master, cache):
    base = "2024-01-16"
    wins = [("① 기대 랠리 1/16→2/23", "2024-01-16", "2024-02-23"), ("② 발표 실망 2/23→2/27", "2024-02-23", "2024-02-27"),
            ("③ 확정까지 2/27→5/2", "2024-02-27", "2024-05-02"), ("④ 그 뒤 5/2→12/30", "2024-05-02", "2024-12-30"),
            ("⑤ 1년 1/16→12/30", "2024-01-16", "2024-12-30")]

    def px(c, d):
        s = cache["sise"].get(c) or {}
        ds = [x for x in s if x <= d]
        return s[max(ds)] if ds else None
    grp = {}
    for c in master:
        p0, b = px(c, base), bps_at(cache["bps"].get(c) or {}, base)
        if p0 and b and p0 >= 500:
            grp.setdefault(bucket(p0 / b), []).append(c)
    print(f"\n■ A. 선례: 2024 기업 밸류업 — PBR 구간(1/16 그 당시) 종목 수: " + ", ".join(f"{k} {len(v)}" for k, v in sorted(grp.items())))
    print("   (구간 평균 수익 − 전체 평균, %p · 괄호는 구간 자체 평균)")
    for lab, d0, d1 in wins:
        allr = {}
        for k, cs in grp.items():
            rs = []
            for c in cs:
                a, b2 = px(c, d0), px(c, d1)
                if a and b2:
                    rs.append((b2 / a - 1) * 100)
            allr[k] = rs
        everyone = [r for v in allr.values() for r in v]
        m = st.mean(everyone)
        print(f"   {lab}: 전체 {m:+.1f}% | " + " · ".join(f"{k} {st.mean(v) - m:+.1f}%p({st.mean(v):+.1f})" for k, v in sorted(allr.items()) if v))


def shield(master, cache):
    import kr_heatmap
    groups = kr_heatmap.load_groups()
    semi_names = {n for g, v in groups.items() if g.startswith("반도체_") for _, n in v}
    shield_names = {n for g, v in groups.items() if g.startswith("방패_") for _, n in v}
    name2code = {v: k for k, v in master.items()}
    con = sqlite3.connect(f"file:{DAILY}?mode=ro", uri=True)
    px = {}
    for d, n, p in con.execute("SELECT date, stock_name, close_price FROM kr_stock_daily_data WHERE close_price > 0"):
        if n in name2code:
            px.setdefault(n, {})[d] = float(p)
    dates = sorted({d for v in px.values() for d in v})
    res = {"weak": {"저PBR<0.8": [], "저PBR<0.5": [], "방패_": []}, "strong": {"저PBR<0.8": [], "저PBR<0.5": [], "방패_": []},
           "all": {"저PBR<0.8": [], "저PBR<0.5": [], "방패_": []}}
    nd = {"weak": 0, "strong": 0, "all": 0}
    for i in range(1, len(dates)):
        d0, d1 = dates[i - 1], dates[i]
        rets, low8, low5 = {}, [], []
        for n, s in px.items():
            a, b = s.get(d0), s.get(d1)
            if not (a and b) or a < 500:
                continue
            r = (b / a - 1) * 100
            if abs(r) >= 35:
                continue
            rets[n] = r
            bp = bps_at(cache["bps"].get(name2code[n]) or {}, d0)
            if bp:
                p = a / bp
                if p < 0.8:
                    low8.append(r)
                if p < 0.5:
                    low5.append(r)
        if len(rets) < 500:
            continue
        m = st.mean(rets.values())
        sm = [rets[n] for n in semi_names if n in rets]
        if len(sm) < 10:
            continue
        s = st.mean(sm)
        sh = [rets[n] for n in shield_names if n in rets]
        kinds = ["all"] + (["weak"] if s <= -1.5 else []) + (["strong"] if s >= 1.5 else [])
        for kd in kinds:
            nd[kd] += 1
            for k, v in (("저PBR<0.8", low8), ("저PBR<0.5", low5), ("방패_", sh)):
                if len(v) >= 3:
                    res[kd][k].append(st.mean(v) - m)
    lab = {"weak": "반도체 약한 날(≤-1.5%)", "strong": "반도체 강한 날(≥+1.5%)", "all": "모든 날"}
    print(f"\n■ B. 방패: {dates[0]}~{dates[-1]} · 전체 시장(동일 가중) 대비 초과수익 · PBR은 그 당시 공개 BPS")
    for kd in ("weak", "strong", "all"):
        print(f"   {lab[kd]} {nd[kd]}일: " + " · ".join(
            f"{k} {st.mean(v):+.2f}%p(이긴 날 {sum(x > 0 for x in v) / len(v) * 100:.0f}%)" for k, v in res[kd].items() if v))


def main():
    con = sqlite3.connect(f"file:{DAILY}?mode=ro", uri=True)
    master = {c: n for c, n in con.execute("SELECT code, name FROM kr_stock_master") if not SKIP.search(n)}
    print(f"대상 {len(master)}종목 — 재무·시세 수집(캐시)")
    cache = collect(list(master))
    print(f"BPS 있는 종목 {sum(1 for c in master if cache['bps'].get(c))}")
    event_study(master, cache)
    shield(master, cache)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE, ".env"))
    main()
