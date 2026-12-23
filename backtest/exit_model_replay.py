"""
exit_model_replay.py — sbot 실제 매수에 매수·매도 모델을 다시 돌려 비교 (2026-12-23, 2차 안건 7 '손실 한 방 희석', 누리 주도)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "손절 한 번이 며칠치 이익을 날린다 — 균형" → 아라 일봉 가상검증(E2 반타작+10일선 · E1 계단+위험예산)을
누리가 **따로 짠 코드**로, 가능한 날은 **분봉**으로 다시 확인. 같은 결론이면 믿을 만함.
  · 표본: sbot이 실제로 산 포지션(sbot_trade_history.db, 매수 시각 있는 것 · 같은 포지션의 부분 매도 줄은 하나로).
    실제로 어떻게 팔렸는지는 안 씀 — 산 가격·시각에서 모델대로 처음부터 다시 팔아 봄.
  · 가격 길: 분봉(backtest/data/minute_cache.db)이 있는 날은 1분씩(그 분의 저가 먼저 = 손절 먼저, 보수적),
    없는 날은 일봉(시가 → 저가 → 고가 → 종가 순, 역시 손절 먼저). 10일선은 일봉 종가로, 그날 장 끝에만 판단.
  · 비용: 왕복 0.22%(수수료+세금). 자료 끝까지 안 팔린 건 마지막 가격으로 평가(열림 표시).
  · 돈 기준: 포지션마다 '원래 산 금액'(매수가×수량)을 예산으로 — 나눠 사기에서 안 채운 몫은 현금(수익 0).
매수 방식: FULL(한 번에) · DJ(⭐대장안: 50% → -2%에 30% → -3%에 20%)
매도 방식: E0 현행(-10% / +5% 30% → 고점 -3%) · E2 아라 1순위(-9% / +5% 50% → 본전+0.5% 바닥·고점 -8%·종가 10일선 이탈)
          · E1 아라 2순위(-9% / +5% 40% → +2% 바닥·고점 -4.5% / +10% 30% → +5% 바닥·고점 -6%)
          · E2c = E2인데 본전 바닥을 종가로만 판단(장중엔 고점 -8%만)
          · D ⭐대장안(-10% / +5% 30% → 고점 -3% + 본절 보호(평단 +0.3% 바닥))
읽기 전용 · AI 0 · 매매와 무관. 실행: venv/bin/python3 backtest/exit_model_replay.py [시작일] [--detail]
"""
import collections
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRADES = os.path.join(BASE, "sbot_trade_history.db")
DAILY = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")
MINUTE = os.path.join(BASE, "backtest", "data", "minute_cache.db")
COST = 0.0022


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def positions(since: str, db: str = TRADES) -> list:
    """sbot 실제 매수 포지션(같은 종목·같은 매수 시각 = 하나). 끝난 방식(수동·리나 이관 등)은 표시만."""
    out, seen = [], set()
    for code, name, bp, bt, qty, rs, tag, atr in _ro(db).execute(
            "SELECT code, stock_name, buy_price, buy_time, qty, sell_reason, buy_tag, atr_val_at_entry FROM trades "
            "WHERE buy_time>=? AND buy_price>0 ORDER BY id", (since,)):
        k = (code, (bt or "")[:16])
        if not bt or k in seen:
            if k in seen:                                    # 부분 매도로 떼어진 줄 — 수량 더함
                for p in out:
                    if (p["code"], p["bt"][:16]) == k:
                        p["qty"] += int(qty or 0)
                        # ★ 아라 #27: 부분 익절 뒤 수동 매도한 포지션도 '수동'으로(첫 줄만 봐서 빠졌음)
                        p["manual"] = p["manual"] or "수동" in (rs or "") or "리나" in (rs or "") or "즉시매도" in (rs or "")
            continue
        seen.add(k)
        out.append({"code": code, "name": name, "price": float(bp), "bt": bt.replace("T", " "), "qty": int(qty or 0),
                    "manual": "수동" in (rs or "") or "리나" in (rs or "") or "즉시매도" in (rs or ""), "tag": tag or "",
                    "atr_pct": (float(atr) / float(bp)) if atr else 0.0})
    return out


class Path:
    """한 종목의 매수 뒤 가격 길 — [(날짜, [(가격 점들)], 종가)]."""
    def __init__(self, daily_db=DAILY, minute_db=MINUTE):
        self.d, self.m = _ro(daily_db), _ro(minute_db)
        self.done = collections.defaultdict(set)
        for code, day in self.m.execute("SELECT code, date FROM done"):
            self.done[code].add(day)

    def daily(self, name: str):
        return self.d.execute("SELECT date, open_price, high_price, low_price, close_price FROM kr_stock_daily_data "
                              "WHERE stock_name=? AND close_price>0 ORDER BY date", (name,)).fetchall()

    def name_of(self, code: str) -> str:
        r = self.d.execute("SELECT name FROM kr_stock_master WHERE code=?", (code,)).fetchone()
        return r[0] if r else ""

    def days_from(self, p: dict, max_days: int = 60):
        if not p.get("name"):                     # ★ 장부에 종목명이 빈 줄(59개 중 대부분) — 코드로 이름 찾기
            p["name"] = self.name_of(p["code"])
        rows = self.daily(p["name"])
        d0, t0 = p["bt"][:10], p["bt"][11:16].replace(":", "") + "00"
        hist = [r[4] for r in rows if r[0] < d0]
        first = next((r for r in rows if r[0] >= d0), None)
        if first and not (0.8 <= first[4] / p["price"] <= 1.25):     # ★ 티엘비: 일봉이 수정주가(50,539) vs 실제 산 값 107,300
            return hist, [], -1
        out, n_min = [], 0
        for day, o, h, lo, c in rows:
            if day < d0:
                continue
            pts, i1430 = None, None
            if day in self.done[p["code"]]:
                bars = self.m.execute("SELECT time, price, high, low FROM bars WHERE code=? AND date=? ORDER BY time",
                                      (p["code"], day)).fetchall()
                if day == d0:
                    bars = [b for b in bars if b[0] > t0]
                if bars:
                    pts = []
                    for _t, pr, hi, low in bars:
                        if day == d0 and i1430 is None and _t >= "143000":
                            i1430 = len(pts) + 2                # 14:30 분의 종가 점(아라 B8 오후 확인)
                        pts += [low, hi, pr]                 # 저가 먼저(손절 먼저) → 고가 → 그 분 종가
                    n_min += 1
            if pts is None:
                # 일봉만 있는 날: 오른 날 = 시가→저가→고가→종가, 내린 날 = 시가→고가→저가→종가(흔한 근사)
                #   ★ 처음엔 늘 '저가 먼저'로 했다가 KCC 12-04(고가 403,000 → 389,000에 팔림)를 저가 371,000에 판 걸로 계산 → 고침
                seq = [o, lo, h, c] if c >= o else [o, h, lo, c]
                pts = seq[1:] if day == d0 else seq          # 산 날(분봉 없음)은 시가 빼고
            out.append((day, [x for x in pts if x and x > 0], c, i1430, o))
            if len(out) >= max_days:
                break
        return hist, out, n_min


def ma10(closes):
    return sum(closes[-10:]) / 10 if len(closes) >= 10 else None


def simulate(p: dict, hist: list, days: list, entry: str = "FULL", exit_: str = "E0") -> dict:
    """한 포지션 → {"ret": 예산 대비 수익률(비용 뺌), "end": 끝난 이유, "open": 자료 끝까지 보유, "used": 실제 쓴 비중}.
    선을 넘으면 그 선 가격에 체결(바로 앞 점이 선 위였을 때) — 시가 갭으로 건너뛰었으면 그 점 가격에."""
    P0 = p["price"]
    if entry in ("CUT5", "CUT4", "B8", "B8c5"):     # ★ 아라 B3: 사려는 값이 전일 종가 대비 +5%(+4%) 이상이면 그날 안 삼(현금)
        prevc = hist[-1] if hist else 0
        if prevc and P0 >= prevc * (1.04 if entry in ("CUT4", "B8") else 1.05):
            return {"ret": 0.0, "end": "과열 패스", "open": False, "used": 0.0, "skip": True}
        entry = "FULL" if entry.startswith("CUT") else "B8"
    if entry == "B8":                               # ★ 아라 B8: 50% 먼저 → 14:30 시가 위 & 1차 값 ±1.5% 안이면 나머지 50%
        plan = [(0.0, 0.5)]
    else:
        plan = [(0.0, 1.0)] if entry == "FULL" else [(0.0, 0.5), (-0.02, 0.3), (-0.03, 0.2)]
    st = {"sh": 0.0, "cost": 0.0, "cash": 0.0, "bought": 0.0, "end": ""}     # sh=남은 주식(P0원=1주 단위)
    filled = set()
    stage, peak, prev = 0, P0, P0
    closes = list(hist)
    stop = -0.10 if exit_ in ("E0", "D") else -0.09
    part1 = {"E0": 0.30, "D": 0.30, "E2": 0.50, "E2c": 0.50, "E1": 0.40}[exit_]

    def buy(i):
        lvl, w = plan[i]
        st["sh"] += w / (1 + lvl); st["bought"] += w / (1 + lvl); st["cost"] += w
        filled.add(i)

    def sell(frac, price, why=""):
        q = st["sh"] * frac
        st["sh"] -= q; st["cash"] += q * price / P0
        if why:
            st["end"] = why

    def hit_down(line, px):          # 아래로 선 넘음 → 체결가
        return line if prev > line else px

    buy(0)
    done = False
    for di, (day, pts, close, i1430, day_open) in enumerate(days):
        for pi, px in enumerate(pts):
            if entry == "B8" and di == 0 and pi == i1430 and stage == 0 and len(plan) == 1:
                if px > (day_open or 0) and P0 * 0.985 <= px <= P0 * 1.015:
                    plan.append((px / P0 - 1, 0.5))
                    buy(1)
            if stage == 0:
                for i, (lvl, _w) in enumerate(plan):      # 나눠 사기(30% 익절 전에만)
                    if i not in filled and px <= P0 * (1 + lvl):
                        buy(i)
            avgp = st["cost"] / st["bought"] * P0
            peak = max(peak, px)
            if stage == 0:
                if px <= avgp * (1 + stop):
                    sell(1.0, hit_down(avgp * (1 + stop), px), "손절"); done = True; break
                if px >= avgp * 1.05:
                    sell(part1, max(avgp * 1.05, prev) if prev < avgp * 1.05 else px)
                    stage, peak = 1, px
            elif exit_ in ("E0", "D"):
                line = peak * 0.97
                if exit_ == "D":
                    line = max(line, avgp * 1.003)                 # 본절 보호
                if px <= line:
                    sell(1.0, hit_down(line, px), "트레일링"); done = True; break
            elif exit_ == "E2":
                line = max(avgp * 1.005, peak * 0.92)
                if px <= line:
                    sell(1.0, hit_down(line, px), "본전바닥" if line == avgp * 1.005 else "고점-8%"); done = True; break
            elif exit_ == "E2c":                                  # E2 변형: 본전 바닥도 장중 X, 종가로만(장중엔 고점 -8%만)
                if px <= peak * 0.92:
                    sell(1.0, hit_down(peak * 0.92, px), "고점-8%"); done = True; break
            elif exit_ == "E1":
                if stage == 1 and px >= avgp * 1.10:
                    sell(0.5, avgp * 1.10 if prev < avgp * 1.10 else px)   # 원래의 30% = 남은 60%의 절반
                    stage, peak = 2, px
                else:
                    line = max(avgp * 1.02, peak * 0.955) if stage == 1 else max(avgp * 1.05, peak * 0.94)
                    if px <= line:
                        sell(1.0, hit_down(line, px), f"계단{stage}"); done = True; break
            prev = px
        if done:
            break
        closes.append(close)
        prev = close
        if exit_ in ("E2", "E2c") and stage >= 1:
            m = ma10(closes)
            avgp = st["cost"] / st["bought"] * P0
            if (m and close < m) or (exit_ == "E2c" and close <= avgp * 1.005):
                sell(1.0, close, "10일선 이탈" if (m and close < m) else "종가 본전"); done = True; break
    is_open = st["sh"] > 1e-9
    if is_open:
        st["cash"] += st["sh"] * (days[-1][2] if days else P0) / P0
        st["end"] = st["end"] or "열림"
    ret = (st["cash"] - st["cost"]) - (st["cost"] + st["cash"]) * COST / 2
    return {"ret": ret, "end": st["end"], "open": is_open, "used": st["cost"]}


def stats(rs: list) -> dict:
    w = [r for r in rs if r > 0]
    l = [r for r in rs if r <= 0]
    aw = sum(w) / len(w) if w else 0
    al = sum(l) / len(l) if l else 0
    return {"n": len(rs), "win": len(w) / len(rs) * 100 if rs else 0, "sum": sum(rs) * 100,
            "avg": sum(rs) / len(rs) * 100 if rs else 0, "aw": aw * 100, "al": al * 100,
            "ratio": -al / aw if aw else 0, "pf": sum(w) / -sum(l) if l and sum(l) else 0,
            "worst": min(rs) * 100 if rs else 0}


COMBOS = [("FULL", "E0"), ("FULL", "E2"), ("FULL", "E2c"), ("FULL", "E1"), ("FULL", "D"),
          ("DJ", "E0"), ("DJ", "E2"), ("DJ", "E2c"), ("DJ", "E1"),
          ("CUT5", "E0"), ("CUT5", "E2"), ("CUT5", "E1"), ("CUT4", "E0"), ("CUT4", "E1"),
          ("B8", "E0"), ("B8", "E1"), ("B8c5", "E0"), ("B8c5", "E1")]
LABEL = {"FULL": "한 번에", "DJ": "⭐대장 나눠사기", "CUT5": "아라 B3 과열+5% 패스", "CUT4": "과열+4% 패스", "B8": "아라 B8(+4% 패스·50%→14:30 50%)", "B8c5": "B8(+5% 패스)", "E0": "현행", "E2": "아라 E2", "E2c": "아라 E2(종가 본전)", "E1": "아라 E1", "D": "⭐대장 익절"}


def risk_weight(p: dict, R: float = 0.08) -> float:
    """★ 아라 E1 '위험 예산' — 비중 = R ÷ max(5.5%, 2×ATR%), 0.45~1.25배(ATR 모르면 1배). R=8%면 ATR 4% 종목이 1배.
    ★ 12-23 아라 #27: 처음 R=5%라 최대 0.91배(=0.05÷0.055)에 묶여 '1배'가 안 나왔음 → 아라와 같은 8%로."""
    a = p.get("atr_pct") or 0
    if a <= 0:
        return 1.0
    return min(1.25, max(0.45, R / max(0.055, 2 * a)))


def main(since: str = "2026-05-01", detail: bool = False):
    ps = positions(since)
    path = Path()
    res = collections.defaultdict(list)
    meta, skipped = [], []
    for p in ps:
        hist, days, n_min = path.days_from(p)
        if not days:
            skipped.append(str(p["name"] or p["code"]) + ("(수정주가 어긋남)" if n_min == -1 else "(일봉 없음)"))
            continue
        amt = p["price"] * p["qty"]
        row = {"p": p, "n_min": n_min, "n_day": len(days)}
        for e, x in COMBOS:
            s = simulate(p, hist, days, e, x)
            row[(e, x)] = s
            res[(e, x)].append((p, s, amt))
        meta.append(row)
    n_min = sum(1 for m in meta if m["n_min"])
    print(f"# sbot 매수·매도 모델 다시 돌리기 ({since}~, 포지션 {len(meta)}개 · 분봉 쓴 포지션 {n_min}개 · 비용 왕복 0.22%)")
    print(f"뺀 것 {len(skipped)}개: {', '.join(skipped[:12])}{' …' if len(skipped) > 12 else ''}\n")
    for title, flt in (("전체", lambda p: True), ("봇이 끝낸 것만(수동·리나 이관·즉시매도 뺌)", lambda p: not p["manual"]),
                       ("10~12월 매수", lambda p: p["bt"] >= "2026-10-01"), ("12월 매수", lambda p: p["bt"] >= "2026-12-01")):
        print(f"## {title}\n")
        print("| 매수 × 매도 | 건수 | 승률 | 평균 | 평균 이익 / 손실 | 손실1번=이익 | PF | 최악 | 합계(%p) | 합계(원, 실제 금액 기준) |\n"
              "|---|---|---|---|---|---|---|---|---|---|")
        for k in COMBOS:
            xs = [(s["ret"], amt) for p, s, amt in res[k] if flt(p) and not s.get("skip")]
            nskip = sum(1 for p, s, amt in res[k] if flt(p) and s.get("skip"))
            if not xs:
                continue
            st = stats([r for r, _ in xs])
            if nskip:
                st["n"] = f"{st['n']}(+패스 {nskip})"
            won = sum(r * a for r, a in xs)
            print(f"| {LABEL[k[0]]} × {LABEL[k[1]]} | {st['n']} | {st['win']:.0f}% | {st['avg']:+.2f}% | "
                  f"{st['aw']:+.1f}% / {st['al']:+.1f}% | {st['ratio']:.1f}번 | {st['pf']:.2f} | {st['worst']:+.1f}% | "
                  f"{st['sum']:+.1f} | {won:+,.0f} |")
        print()
    print("## 위험 예산(변동성 큰 종목 덜 사기) — 원 단위, 실제 산 금액 × 비중(0.45~1.25배)\n")
    print("| 매수 × 매도 | 전체 | 10~12월 | 12월 | 비중 평균 |\n|---|---|---|---|---|")
    for k in [("FULL", "E0"), ("FULL", "E1"), ("DJ", "E0"), ("DJ", "E1")]:
        cells = []
        for flt in (lambda p: True, lambda p: p["bt"] >= "2026-10-01", lambda p: p["bt"] >= "2026-12-01"):
            xs = [(s["ret"], amt) for p, s, amt in res[k] if flt(p)]
            base = sum(r * a for r, a in xs)
            rw = sum(r * a * risk_weight(p) for p, s, amt in res[k] if flt(p) for r, a in [(s["ret"], amt)])
            cells.append(f"{base:+,.0f} → **{rw:+,.0f}**")
        wavg = sum(risk_weight(p) for p, _s, _a in res[k]) / max(1, len(res[k]))
        print(f"| {LABEL[k[0]]} × {LABEL[k[1]]} | " + " | ".join(cells) + f" | {wavg:.2f}배 |")
    print()
    if detail:
        print("## 포지션별 (한 번에: 현행 / E2 / E1 / ⭐대장 익절 / ⭐대장 나눠사기×E2)\n")
        for m in meta:
            p = m["p"]
            print(f"- {p['bt'][:10]} {p['name']} {p['price']:,.0f} ({'분봉' if m['n_min'] else '일봉'} {m['n_day']}일"
                  f"{' · 수동/이관' if p['manual'] else ''}): "
                  + " / ".join(f"{m[k]['ret'] * 100:+.1f}%({m[k]['end'][:6]})" for k in
                               [("FULL", "E0"), ("FULL", "E2"), ("FULL", "E1"), ("FULL", "D"), ("DJ", "E2")]))


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    main(a[0] if a else "2026-05-01", detail="--detail" in sys.argv)
