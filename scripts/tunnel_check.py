"""
tunnel_check.py — 🚇 매수 터널 점검표 자동 만들기 (2027-01-02, 1차 점검 01-16·2차 01-30용 — 대장 12-25 점검 일정)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
점검 주말에 누리가 손으로 세던 것을 한 번에 표 한 장(마크다운)으로:
  ① 한눈에: 기간·거래일·판정 수(실제 / 👻 그림자)
  ② 판정별 성적: 통과·대기로 끝·skip 각각 D+1·D+5 — **같은 날 시장(KODEX 200·코스닥150 평균) 대비 %p**도 같이
  ③ 관문별: skip 이유마다 '막은 종목이 그 뒤 어땠나' vs 통과 종목 → 신호등(✅ 제 역할 / ⚠️ 좋은 종목 막는 중 / ➖ 차이 작음 / ⚪ 표본 적음)
  ④ 🔥 4-b 과열 관문(01-04~) 따로 + 5일 +15~20% 꼬리표(overheat_watch) 붙은 통과 종목 성적
  ⑤ 🌦️ 장중 날씨 자동 해제 관찰(us_intraday.db release_obs): '여기서 풀었다면' 그 뒤 15:20까지 지수가 올랐나
  ⑥ 🏀 고무공 '바로 산 것 vs 터널 대기 뒤 산 것'(daybot candidate_log swing_rubber / swing_rubber_wait × trades)
  ⑦ 점검 때 결정할 것(체크 목록)
읽기 전용(운영 DB는 mode=ro) · 주문 0 · AI 0. 저장은 git 밖(다운로드/아라/tunnel_check/) — 종목 이름이 들어감.
  사용: venv/bin/python3 scripts/tunnel_check.py [--until 2027-01-15] [--out 파일] [--print]
"""
import argparse
import datetime
import json
import os
import sqlite3
import sys

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_BASE, "interface"))
import tunnel_board  # noqa: E402

TUNNEL_DB = os.path.join(_BASE, "intelligence", "buy_tunnel.db")
US_DB = os.path.join(_BASE, "intelligence", "us_intraday.db")
DAYBOT_DB = os.path.join(_BASE, "daybot_trade_history.db")
OUT_DIR = "/home/free4tak/다운로드/아라/tunnel_check"
BENCH = ("069500", "229200")             # KODEX 200 · KODEX 코스닥150 (장중 기록 15:20 마지막 값 = 그날 종가 대용)
MIN_N = 8                                # 관문 신호등 최소 표본(D+5 채점된 것)
GAP_PP = 1.0                             # 통과 종목과 이만큼(%p) 차이 나야 신호


def _ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def _f(v, pp=False):
    if v is None:
        return "-"
    return f"{v:+.2f}%p" if pp else f"{v:+.2f}%"


def bench_closes(us_db: str = None) -> dict:
    """{날짜: 두 ETF 평균 기준값} — 각 ETF 그날 마지막 값(15:20 무렵). 둘 다 있는 날만."""
    try:
        c = _ro(us_db or US_DB)
        rows = c.execute("SELECT substr(ts,1,10) d, sym, price FROM ticks WHERE sym IN (?,?) AND substr(ts,12,5)<='15:30' "
                         "ORDER BY ts", BENCH).fetchall()
        c.close()
    except sqlite3.Error:
        return {}
    last = {}
    for d, s, p in rows:
        if p:
            last.setdefault(d, {})[s] = float(p)
    return {d: v for d, v in last.items() if len(v) == 2}


def bench_ret(day: str, k: int, closes: dict):
    """day 종가 → k거래일 뒤 종가, 두 ETF 평균 수익(%)."""
    days = sorted(closes)
    if day not in closes:
        return None
    i = days.index(day)
    if i + k >= len(days):
        return None
    a, b = closes[day], closes[days[i + k]]
    return round(sum((b[s] / a[s] - 1) * 100 for s in BENCH) / 2, 2)


def _excess(items, key, k, closes):
    """항목들의 (수익 − 같은 날 시장) 평균 %p."""
    ex = []
    for x in items:
        v, b = x.get(key), bench_ret(x["day"], k, closes)
        if v is not None and b is not None:
            ex.append(v - b)
    return round(sum(ex) / len(ex), 2) if ex else None


def _light(n5, skip_d5, pass_d5):
    if n5 < MIN_N or skip_d5 is None or pass_d5 is None:
        return "⚪ 표본 적음"
    if skip_d5 >= pass_d5 + GAP_PP:
        return "⚠️ 좋은 종목 막는 중(완화 검토)"
    if skip_d5 <= pass_d5 - GAP_PP:
        return "✅ 제 역할(막은 게 더 나빴음)"
    return "➖ 차이 작음"


def release_section(since: str, until: str, us_db: str = None) -> list:
    """장중 날씨 해제 관찰: '풀었을 것' 시각 코스피200 ETF 값 → 그날 15:20 무렵 마지막 값."""
    out = ["## ⑤ 🌦️ 장중 날씨 자동 해제 관찰 (기록만 — 01-16 실전 여부 결정)", ""]
    try:
        c = _ro(us_db or US_DB)
        obs = c.execute("SELECT date, at, from_lv, to_lv, kospi_px FROM release_obs WHERE date>=? AND date<=? ORDER BY date, at",
                        (since, until)).fetchall()
        rows = []
        for d, at, fl, tl, px in obs:
            r = c.execute("SELECT price FROM ticks WHERE sym=? AND ts>=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                          (BENCH[0], f"{d} {at}", f"{d} 15:30")).fetchone()
            r0 = c.execute("SELECT price FROM ticks WHERE sym=? AND ts>=? ORDER BY ts LIMIT 1", (BENCH[0], f"{d} {at}")).fetchone()
            base = px or (r0[0] if r0 else None)
            after = round((r[0] / base - 1) * 100, 2) if (r and base) else None
            rows.append((d, at, fl, tl, after))
        c.close()
    except sqlite3.Error as e:
        return out + [f"- 읽기 실패: {str(e)[:80]}", ""]
    if not rows:
        return out + ["- 기간 안 '풀었을 것' 기록 없음", ""]
    out += ["| 날짜 | 시각 | 태세 | 풀었다면 → | 그 뒤 코스피200(15:20까지) |", "|---|---|---|---|---|"]
    out += [f"| {d} | {at} | {fl} | {tl} | {_f(a)} |" for d, at, fl, tl, a in rows]
    vals = [a for *_r, a in rows if a is not None]
    if vals:
        up = sum(1 for v in vals if v > 0)
        out += ["", f"- {len(vals)}번 중 **{up}번 올랐음** · 평균 {_f(round(sum(vals) / len(vals), 2))} "
                    f"→ {'풀어도 됐던 쪽' if up / len(vals) >= 0.6 else ('브레이크 유지가 맞았던 쪽' if up / len(vals) <= 0.4 else '반반 — 더 지켜보기')}"]
    return out + [""]


def rubber_section(since: str, until: str, daybot_db: str = None) -> list:
    out = ["## ⑥ 🏀 고무공 '바로 vs 터널 대기 뒤' (12-25 2차 평가 — 전일 +2%↑면 대기)", ""]
    try:
        c = _ro(daybot_db or DAYBOT_DB)
        cands = c.execute("SELECT substr(ts,1,10), code, stock_name, source_tier FROM candidate_log WHERE bought=1 AND "
                          "source_tier IN ('swing_rubber','swing_rubber_wait') AND substr(ts,1,10)>=? AND substr(ts,1,10)<=?",
                          (since, until)).fetchall()
        res = {"swing_rubber": [], "swing_rubber_wait": []}
        for d, code, name, tier in cands:
            t = c.execute("SELECT profit_rate, sell_time FROM trades WHERE code=? AND substr(buy_time,1,10)=? ORDER BY buy_time LIMIT 1",
                          (code, d)).fetchone()
            res[tier].append((d, name, t[0] if t and t[1] else None))
        c.close()
    except sqlite3.Error as e:
        return out + [f"- 읽기 실패: {str(e)[:80]}", ""]
    out += ["| 갈래 | 산 건수 | 판 건수 | 평균 수익 | 플러스 |", "|---|---:|---:|---:|---:|"]
    for k, lab in (("swing_rubber", "바로 삼"), ("swing_rubber_wait", "대기 뒤 삼")):
        g = res[k]
        done = [r for *_x, r in g if r is not None]
        out.append(f"| {lab} | {len(g)} | {len(done)} | {_f(round(sum(done) / len(done), 2)) if done else '-'} | "
                   f"{sum(1 for r in done if r > 0)}/{len(done)} |")
    return out + ["", "- 표본이 적으면(각 5건 미만) 결론 내지 말고 2차(01-30)로 넘김", ""]


def build(until: str = None, db: str = None, us_db: str = None, daybot_db: str = None) -> str:
    until = until or datetime.date.today().isoformat()
    since = tunnel_board.START
    b = tunnel_board.board("all", datetime.date.fromisoformat(until), db=db or TUNNEL_DB)
    items = b.get("items") or []
    closes = bench_closes(us_db)
    L = [f"# 🚇 매수 터널 점검표 — {since} ~ {until} (자동, {datetime.datetime.now():%m-%d %H:%M})", "",
         "> 읽는 법: **D+5 = 판정 값 대비 5거래일 뒤 종가** · **%p = 같은 날 시장(KODEX 200·코스닥150 평균) 빼고 남은 것** · "
         f"신호등은 D+5 채점 {MIN_N}건↑일 때만 · 👻 그림자 = 칸이 없어 판정만 한 것(01-04~)", ""]
    cnt = b.get("counts") or {}
    L += ["## ① 한눈에", "", f"- 판정 종목·일: 실제 **{cnt.get('real', 0)}** · 👻 그림자 **{cnt.get('shadow', 0)}** · 판정 있던 날 {cnt.get('days', 0)}일",
          f"- D+5 채점 끝난 것: {sum(1 for x in items if x.get('d5') is not None)}건 (마지막 5거래일 판정은 아직 채점 전)", ""]

    L += ["## ② 판정별 성적", "", "| 구분 | 판정 | 종목·일 | 실제 매수 | D+1 | D+5 | D+5 시장 대비 | D+5 플러스 |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    pass_d5 = {}
    for g in b.get("grade") or []:
        sub = [x for x in items if x["shadow"] == g["shadow"] and x["action"] == g["action"]]
        ex5 = _excess(sub, "d5", 5, closes)
        if g["action"] == "buy":
            pass_d5[g["shadow"]] = ex5 if ex5 is not None else g["d5"]
        L.append(f"| {'👻 그림자' if g['shadow'] else '실제'} | {g['label']} | {g['n']} | {g['bought']} | {_f(g['d1'])} | {_f(g['d5'])} | "
                 f"{_f(ex5, True)} | {g['up5'] if g['up5'] is not None else '-'}{'%' if g['up5'] is not None else ''} (n{g['n5']}) |")
    if not b.get("grade"):
        L.append("| - | 판정 없음 | 0 | 0 | - | - | - | - |")
    L.append("")

    L += ["## ③ 관문별 — '막은 종목이 그 뒤 어땠나'", "", "| 구분 | 관문(skip 이유) | 막은 수 | D+1 | D+5 | D+5 시장 대비 | 신호등(통과 종목과 비교) |",
          "|---|---|---:|---:|---:|---:|---|"]
    for g in b.get("gates") or []:
        sub = [x for x in items if x["shadow"] == g["shadow"] and x["action"] == "skip" and tunnel_board._cat(x["why"]) == g["gate"]]
        ex5 = _excess(sub, "d5", 5, closes)
        cmp_skip = ex5 if ex5 is not None else g["d5"]
        L.append(f"| {'👻' if g['shadow'] else '실제'} | {g['gate']} | {g['n']} | {_f(g['d1'])} | {_f(g['d5'])} | {_f(ex5, True)} | "
                 f"{_light(g['n5'], cmp_skip, pass_d5.get(g['shadow']))} |")
    if not b.get("gates"):
        L.append("| - | skip 없음 | 0 | - | - | - | - |")
    L.append("")

    oh_skip = [x for x in items if x["action"] == "skip" and "과열" in (x.get("why") or "")]
    watch = []
    try:
        c = _ro(db or TUNNEL_DB)
        for day, bot, code, fac in c.execute("SELECT day, bot, code, factors FROM tunnel_log WHERE day>=? AND day<=?", (since, until)):
            try:
                if json.loads(fac or "{}").get("overheat_watch"):
                    watch.append((day, bot, code))
            except ValueError:
                pass
        c.close()
    except sqlite3.Error:
        pass
    wset = set(watch)
    wit = [x for x in items if (x["day"], x["bot"] + ("_shadow" if x["shadow"] else ""), x["code"]) in wset and x["action"] == "buy"]
    d5s = [x["d5"] for x in oh_skip if x.get("d5") is not None]
    L += ["## ④ 🔥 4-b 과열 관문 (01-04~ · 전날 종가 기준 20일선 +15%↑ · 5일 +20%↑ · 회전율 10%↑)", "",
          f"- 과열로 막은 것: **{len(oh_skip)}건**(실제 {sum(1 for x in oh_skip if not x['shadow'])} · 👻 {sum(1 for x in oh_skip if x['shadow'])}) · "
          f"D+5 평균 {_f(round(sum(d5s) / len(d5s), 2)) if d5s else '-'} · 시장 대비 {_f(_excess(oh_skip, 'd5', 5, closes), True)}",
          f"- 5일 +15~20% 꼬리표(막지 않고 통과)한 것: {len(wit)}건 · D+5 시장 대비 {_f(_excess(wit, 'd5', 5, closes), True)} "
          "— 이게 나쁘면 2차 때 5일 기준을 +15%로 조일지 검토", "",
          "> 기준(아라 #53 8년): 막은 게 시장보다 약하면 관문 유지 · 강하면 너무 빡빡한 것", ""]

    L += release_section(since, until, us_db)
    L += rubber_section(since, until, daybot_db)
    L += ["## ⑦ 점검 때 결정할 것", "",
          "- [ ] ③에서 ⚠️ 관문 → 완화 검토(대장 OK 뒤) · ✅ 관문 → 유지 · ⚪는 2차(01-30)로",
          "- [ ] ④ 과열 관문 유지 / 5일 기준 조이기",
          "- [ ] ⑤ 장중 날씨 자동 해제: 실전으로 켤까(풀어도 됐던 쪽이 60%↑일 때만)",
          "- [ ] ⑥ 고무공 대기 규칙(전일 +2%↑) 유지 / 폐지",
          "- [ ] 👻 그림자 vs 실제 성적이 비슷한가 → 그림자로 '칸이 있었다면' 추정 믿을 만한가",
          "- [ ] VBT 쌍둥이(`qual_mom_tunnel`)와 방향 같은가 — :5200 가상 리그에서 따로 보기(운영은 VBT를 안 읽음)", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description="매수 터널 점검표(읽기 전용)")
    ap.add_argument("--until", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--print", action="store_true")
    a = ap.parse_args()
    md = build(a.until)
    if a.print:
        print(md)
        return
    out = a.out or os.path.join(OUT_DIR, f"{a.until or datetime.date.today().isoformat()}_터널점검.md")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    print("저장:", out)


if __name__ == "__main__":
    main()
