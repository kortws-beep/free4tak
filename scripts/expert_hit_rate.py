"""
expert_hit_rate.py — 방송 전문가별 추천 적중률 (2026-12-23, 대장 "양 방송(토마토 빼고) 패널이 거의 고정 — 전문가별 적중률을 분리하면 선명")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
매경TV·MTN 전문가 추천(① 유튜브 받아쓰기 장부 youtube_picks — 전문가 이름 있는 줄, ② 방송 화면 카드 mk_cards '추천')을
전문가별로 모아 "추천한 날 종가에 샀다면 5·10거래일 뒤 어땠나"를 셈. 같은 날·같은 전문가·같은 종목은 한 번만.
  · 수익: 추천일(휴장이면 다음 거래일) 종가 → 5·10거래일 뒤 종가 · 시장 대비 = 같은 기간 코스피(코스닥 종목은 코스닥) 빼기
  · 적중 = 5일 수익 > 0 · 시장 이김 = 5일 초과수익 > 0
  · 토마토 빼고(대장) · 이름 받아쓰기 보정은 core/youtube_count.fix_expert
읽기 전용 · AI 0 · 매매와 무관. 표본이 적은 전문가(기본 5건 미만)는 따로 묶음.
실행: venv/bin/python3 scripts/expert_hit_rate.py [--min 5] [--since 2026-11-01]
"""
import collections
import os
import sqlite3
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE, "core"))
PICKS = os.path.join(BASE, "intelligence", "youtube_picks.db")
CARDS = os.path.join(BASE, "intelligence", "mk_cards.db")
DAILY = os.path.join(BASE, "lina_bot", "kr_theme_finance.db")
IDX = os.path.join(BASE, "lina_bot", "three_month_leader_log.db")


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def _name_fix():
    try:
        import youtube_count
        return lambda n: youtube_count.fix_expert((n or "").strip()).replace(" ", "")
    except Exception:
        return lambda n: (n or "").strip().replace(" ", "")


def load_picks(since: str) -> list:
    fx = _name_fix()
    d = _ro(DAILY)
    master = {}
    for code, name, mkt in d.execute("SELECT code, name, market FROM kr_stock_master"):
        master[name] = (code, mkt)
    rows = []
    for t in ("youtube_picks_archive", "youtube_picks"):
        for day, nm, ch, ex in _ro(PICKS).execute(
                f"SELECT pick_date, stock_name, channel, expert FROM {t} WHERE pick_date>=? AND channel NOT LIKE '%토마토%' "
                "AND expert IS NOT NULL AND expert!=''", (since,)):
            if nm in master:
                rows.append({"date": day, "name": nm, "code": master[nm][0], "mkt": master[nm][1],
                             "expert": fx(ex), "ch": "매경" if "매일" in ch else "MTN", "src": "받아쓰기"})
    inv = {v[0]: (k, v[1]) for k, v in master.items()}
    for day, ch, stock, code, ex in _ro(CARDS).execute(
            "SELECT date, channel, stock, code, expert FROM cards WHERE kind='추천' AND date>=? AND expert IS NOT NULL "
            "AND expert!=''", (since,)):
        if code in inv:
            rows.append({"date": day, "name": inv[code][0], "code": code, "mkt": inv[code][1],
                         "expert": fx(ex), "ch": ch, "src": "화면카드"})
    canon = canonical_names(rows)
    for r in rows:
        r["raw_expert"] = r["expert"]
        r["expert"] = canon.get((r["expert"], r["ch"]), r["expert"])
    seen, out = set(), []
    for r in rows:
        k = (r["date"], r["expert"], r["code"])
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out


# ★ 12-23 대장이 찾아 준 매경 고정 패널(MBN골드·매경 기사·방송) — 이름은 이걸 정답으로(두 글자 차이까지 합침) + 코너 묶음
PANEL = {
    "매경": {"실전·수급·테마": ["조기준", "박병주", "최원범", "노광민", "이가람"],
             "종목 상담": ["성하준", "강시완", "김용환", "이효근", "백인엽", "최창림", "조선일", "한규수", "김흥태"]},
    # ★ 12-23 대장이 찾아 준 MTN 라인업(MTNW 홈피·유튜브)
    "MTN": {"단기·수급·주도주": ["김동우", "황태규", "아이린", "김프로", "임광빈"],
            "시황·테마": ["김성준", "최명장", "최태훈", "김도형"],
            "기술적 분석": ["박소운", "박태준", "최관국", "나종식"]},
}


def panel_group(name: str, ch: str) -> str:
    for g, names in PANEL.get(ch, {}).items():
        if name in names:
            return g
    return ""


def canonical_names(rows: list) -> dict:
    """★ 12-23 패널 명단(방송 홈피에 없음, 대장 확인) — 화면 카드 이름(자막 그대로 = 정확)을 기준으로, 같은 채널에서
    자모 한 글자만 다른 이름(받아쓰기 갈림: 백인연→백인엽·강시원→강시완·김도영→김도형)을 합침. 두 글자 이상 차이는 안 합침(대장 확인).
    → {(이름, 채널): 기준 이름}"""
    try:
        sys.path.insert(0, os.path.join(BASE, "intelligence"))
        import name_fix as N
    except Exception:
        return {}
    cnt = collections.Counter((r["expert"], r["ch"]) for r in rows if r["src"] == "화면카드")
    base = {k for k, v in cnt.items() if v >= 2}
    out = {}
    roster = {(n, ch) for ch, gs in PANEL.items() for ns in gs.values() for n in ns}
    for (n, ch) in {(r["expert"], r["ch"]) for r in rows}:       # 공식 명단이 먼저(두 글자 차이까지)
        if (n, ch) in roster:
            continue
        near = sorted((N.lev(N.jamo(n), N.jamo(b)), b) for (b, c) in roster if c == ch)
        if near and near[0][0] <= 2 and (len(near) < 2 or near[1][0] > near[0][0]):
            out[(n, ch)] = near[0][1]
    for (n, ch) in {(r["expert"], r["ch"]) for r in rows}:
        if (n, ch) in out or (n, ch) in roster:
            continue
        if (n, ch) in base and not any(
                N.lev(N.jamo(n), N.jamo(b)) == 1 and cnt[(b, c)] > cnt[(n, ch)] for (b, c) in base if c == ch and b != n):
            continue
        cands = [(cnt[(b, c)], b) for (b, c) in base if c == ch and b != n and N.lev(N.jamo(n), N.jamo(b)) == 1]
        if cands:
            out[(n, ch)] = max(cands)[1]
    return out


class Prices:
    def __init__(self):
        self.d = _ro(DAILY)
        self.cache = {}
        self.idx = collections.defaultdict(dict)
        try:
            for day, idx, close in _ro(IDX).execute("SELECT date, idx, close FROM market_index"):
                self.idx[idx][day] = close
        except Exception:
            pass

    def series(self, name):
        if name not in self.cache:
            self.cache[name] = self.d.execute("SELECT date, close_price FROM kr_stock_daily_data WHERE stock_name=? "
                                              "AND close_price>0 ORDER BY date", (name,)).fetchall()
        return self.cache[name]

    def fwd(self, name, day, n):
        s = self.series(name)
        i = next((k for k, (d, _c) in enumerate(s) if d >= day), None)
        if i is None or i + n >= len(s):
            return None
        return s[i][0], s[i + n][0], s[i + n][1] / s[i][1] - 1

    def idx_ret(self, mkt, d0, d1):
        key = "KOSDAQ" if "KOSDAQ" in (mkt or "").upper() or "코스닥" in (mkt or "") else "KOSPI"
        a, b = self.idx[key].get(d0), self.idx[key].get(d1)
        return (b / a - 1) if a and b else None


def main(min_n: int = 5, since: str = "2026-10-01"):
    rows = load_picks(since)
    px = Prices()
    per = collections.defaultdict(list)
    for r in rows:
        f5, f10 = px.fwd(r["name"], r["date"], 5), px.fwd(r["name"], r["date"], 10)
        if not f5:
            continue
        ex5 = px.idx_ret(r["mkt"], f5[0], f5[1])
        r.update(r5=f5[2], x5=(f5[2] - ex5) if ex5 is not None else None, r10=f10[2] if f10 else None)
        per[(r["expert"], r["ch"])].append(r)
    allr = [r for v in per.values() for r in v]
    print(f"# 방송 전문가별 추천 적중률 (매경·MTN, 토마토 뺌 · {since}~ · 5거래일 지난 추천 {len(allr)}건 / 전문가 {len(per)}명)\n")
    print("추천일 종가에 샀다면 → 5거래일 뒤(적중 = 플러스) · 시장 대비(같은 기간 코스피/코스닥 빼기) · 10거래일은 지난 것만\n")

    def line(label, v):
        n = len(v)
        hit = sum(1 for r in v if r["r5"] > 0) / n * 100
        xs = [r["x5"] for r in v if r["x5"] is not None]
        beat = sum(1 for x in xs if x > 0) / len(xs) * 100 if xs else 0
        r10 = [r["r10"] for r in v if r["r10"] is not None]
        best = max(v, key=lambda r: r["r5"])
        return (f"| {label} | {n} | {hit:.0f}% | {sum(r['r5'] for r in v) / n * 100:+.2f}% | "
                f"{(sum(xs) / len(xs) * 100) if xs else 0:+.2f}%p | {beat:.0f}% | "
                f"{(sum(r10) / len(r10) * 100) if r10 else 0:+.2f}% ({len(r10)}) | {best['name']} {best['r5'] * 100:+.0f}% |")
    head = ("| 전문가(채널) | 건수 | 5일 적중 | 5일 평균 | 시장 대비 | 시장 이김 | 10일 평균(건) | 제일 잘 맞힌 |\n"
            "|---|---|---|---|---|---|---|---|")
    print(head)
    print(line("**전체**", allr))
    big = sorted([(k, v) for k, v in per.items() if len(v) >= min_n],
                 key=lambda kv: -sum(r["x5"] or 0 for r in kv[1]) / len(kv[1]))
    for (ex, ch), v in big:
        g = panel_group(ex, ch)
        print(line(f"{ex}({ch}{' · ' + g if g else ''})", v))
    small = [r for k, v in per.items() if len(v) < min_n for r in v]
    if small:
        print(line(f"그 밖 {sum(1 for v in per.values() if len(v) < min_n)}명({min_n}건 미만 묶음)", small))
    for ch, gs in PANEL.items():
        for g in gs:
            v = [r for r in allr if r["ch"] == ch and panel_group(r["expert"], ch) == g]
            if v:
                print(line(f"{ch} {g} 패널 묶음", v))
    v = [r for r in allr if not panel_group(r["expert"], r["ch"])]
    print(line("명단 밖(객원·이름 미확인)", v))
    for ch in ("매경", "MTN"):
        v = [r for r in allr if r["ch"] == ch]
        if v:
            print(line(f"채널 전체 {ch}", v))
    print("\n※ 표본이 아직 작음(전문가 이름이 붙은 장부는 11-30~, 화면 카드는 12-07~) — 순위는 참고, 1~2달 쌓인 뒤 다시."
          " 이름은 화면 카드(자막) 기준으로 자모 한 글자 차이만 자동으로 합침(백인연→백인엽 등) — 두 글자 이상(김두영↔김도형 등)은 대장 확인 뒤.")


if __name__ == "__main__":
    a = sys.argv[1:]
    mn = int(a[a.index("--min") + 1]) if "--min" in a else 5
    sc = a[a.index("--since") + 1] if "--since" in a else "2026-10-01"
    main(mn, sc)
