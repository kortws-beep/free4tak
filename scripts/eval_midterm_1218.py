"""12-18 평가 중간 숫자 — 안건13(행사 창) · ④특징주 · ⑤수급 · 안건6(저PBR). 읽기 전용."""
import sqlite3, json, re, hashlib
import pandas as pd
import numpy as np
B = '/home/free4tak/k-bot/stock_bot/'
ro = lambda p: sqlite3.connect(f'file:{B}{p}?mode=ro', uri=True)
m = pd.read_sql("select code, name, market from kr_stock_master", ro('lina_bot/kr_theme_finance.db'))
name = dict(zip(m.code, m.name)); mkt = dict(zip(m.code, m.market)); n2c = dict(zip(m.name, m.code))
d = pd.read_sql("select date, stock_name n, open_price o, close_price c from kr_stock_daily_data", ro('lina_bot/kr_theme_finance.db'))
d = d[(d.c > 0)].sort_values(['n', 'date'])
px = {n: g.reset_index(drop=True) for n, g in d.groupby('n')}
idx = pd.read_sql("select date, idx, close from market_index", ro('lina_bot/three_month_leader_log.db'))
IX = {k: dict(zip(g.date, g.close)) for k, g in idx.groupby('idx')}
IXK = 'KOSDAQ' if 'KOSDAQ' in IX else list(IX)[0]
CAL = sorted(set(d.date))
out = []
P = lambda *a: out.append(" ".join(str(x) for x in a))


def ixret(mk, a, b):
    k = 'KOSPI' if str(mk).upper().startswith('KOSPI') or mk in ('J', '코스피') else IXK
    s = IX.get(k) or IX.get(IXK)
    if a in s and b in s and s[a]:
        return (s[b] / s[a] - 1) * 100
    return np.nan


def fwd(n, T, hs=(5, 20), entry='next_open'):
    """T(장부 날짜) 다음 날 시가 진입 → h거래일 뒤 종가. [(ret, exc)]"""
    p = px.get(n)
    if p is None:
        return None
    ds = list(p.date)
    if T not in ds:
        return None
    i = ds.index(T)
    e = i + 1
    if e >= len(p) or not p.o[e]:
        return None
    r = {}
    for h in hs:
        j = e + h - 1
        if j >= len(p):
            r[h] = (np.nan, np.nan); continue
        rr = (p.c[j] / p.o[e] - 1) * 100
        r[h] = (rr, rr - ixret(mkt.get(n2c.get(n, ''), ''), ds[e - 1], ds[j]))
    return r


def summ(rows, label):
    df = pd.DataFrame(rows)
    if df.empty:
        P(f"| {label} | 0 | | | | |"); return
    P(f"| {label} | {len(df)} | {df.r5.mean():+.2f}% | {df.x5.mean():+.2f}% | {df.r20.mean():+.2f}% | {df.x20.mean():+.2f}% | {(df.r5 > 0).mean()*100:.0f}% |")


# ───────── 안건 13
P("## 안건 13 — 행사 창(아라 시트 10개) × 분야 관심그룹")
G = json.load(open(B + 'intelligence/kr_heatmap_groups.json', encoding='utf-8'))['groups']
bio = [n for c, n in G['바이오_신약'] + G['바이오_대형비만']]
robo = [n for c, n in G['로봇_휴머노이드'] + G['로봇_피지컬AI자동화']]
CDMO = {'삼성바이오로직스', '에스티팜'}
EV = [('CES25', '2025-01-07', robo), ('CES26', '2026-01-06', robo), ('JPM25', '2025-01-13', bio), ('JPM26', '2026-01-12', bio),
      ('AACR25', '2025-04-25', bio), ('AACR26', '2026-04-17', bio), ('ASCO25', '2025-05-30', bio), ('ASCO26', '2026-05-29', bio),
      ('ESMO25', '2025-10-17', bio), ('ESMO26', '2026-10-23', bio)]
rows = []
for ev, day, grp in EV:
    k = next((i for i, x in enumerate(CAL) if x >= day), None)
    if k is None or k < 21:
        continue
    for n in grp:
        p = px.get(n)
        if p is None:
            continue
        ds = list(p.date)
        def at(off):
            t = CAL[k + off] if 0 <= k + off < len(CAL) else None
            return ds.index(t) if t in ds else None
        i20, i10, im2, im1, ip1, ip5, ib = at(-20), at(-10), at(-2), at(-1), at(1), at(5), at(-21)
        if None in (i20, im2, im1, ib) or not p.o[i20]:
            continue
        hi = p.c[max(0, ib - 125):ib + 1].max()
        dd = (p.c[ib] / hi - 1) * 100
        e20, e10 = p.o[i20], (p.o[i10] if i10 is not None else np.nan)
        rr = {'ev': ev, 'n': n, 'dd': dd, 'deep': dd <= -30, 'cdmo': n in CDMO}
        for nm, ix in (('m2', im2), ('m1', im1), ('p1', ip1), ('p5', ip5)):
            rr['a' + nm] = (p.c[ix] / e20 - 1) * 100 if ix is not None else np.nan
            rr['b' + nm] = (p.c[ix] / e10 - 1) * 100 if ix is not None and e10 == e10 else np.nan
        rr['ix'] = (IX[IXK].get(CAL[k - 2], np.nan) / IX[IXK].get(CAL[k - 20], np.nan) - 1) * 100 if CAL[k - 20] in IX[IXK] else np.nan
        rows.append(rr)
E = pd.DataFrame(rows)
E['xm2'] = E.am2 - E.ix
P("진입 D-20 시가 기준 · 평균 수익(%) · 초과 = D-20→D-2 코스닥 대비")
P("| 묶음 | n | →D-2 | →D-1 | →D+1 | →D+5 | 초과(D-2) | D-2 승률 | D-2 중앙값 |")
P("|---|---|---|---|---|---|---|---|---|")
def line(df, lab):
    if df.empty: return
    P(f"| {lab} | {len(df)} | {df.am2.mean():+.2f} | {df.am1.mean():+.2f} | {df.ap1.mean():+.2f} | {df.ap5.mean():+.2f} | {df.xm2.mean():+.2f} | {(df.am2>0).mean()*100:.0f}% | {df.am2.median():+.2f} |")
line(E, '전체 10창')
line(E[E.deep], '낙폭 -30%↓(고무공)')
line(E[~E.deep], '덜 빠짐')
for ev in E.ev.unique():
    line(E[E.ev == ev], ev)
j = E[E.ev.str.startswith('JPM') & ~E.cdmo]
line(j, 'JPM 신약만(CDMO 뺌)')
for ev in E.ev.unique():
    a_, b_ = E[(E.ev == ev) & E.deep], E[(E.ev == ev) & ~E.deep]
    if len(a_) and len(b_):
        P(f"   같은 창 {ev}: 고무공 {len(a_)}개 {a_.am2.mean():+.1f}% vs 덜 빠짐 {len(b_)}개 {b_.am2.mean():+.1f}%")
P(f"\nD-10 진입 비교: →D-2 {E.bm2.mean():+.2f}% · →D+1 {E.bp1.mean():+.2f}% · 낙폭↓ →D-2 {E[E.deep].bm2.mean():+.2f}%")
P(f"셀온(D-2 청산 vs D+1 보유) 차이: 전체 {(E.am2-E.ap1).mean():+.2f}%p · 고무공 {(E[E.deep].am2-E[E.deep].ap1).mean():+.2f}%p")
P("※ 생물보안법(12-14~18) 구간은 이 10창에 안 들어감 — 2027-01 JPM 때 따로.")

# ───────── ④ 특징주
P("\n## ④ 특징주 — 재료 종류별(대장 수기 장부 manual_feature, 2024-11-21~) · 장부 다음 날 시가 진입")
f = pd.read_sql("select date, name, code, pct, reason from manual_feature where date >= '2024-11-21'", ro('intelligence/news_ledger.db'))
KIND = [('실적', r'실적|영업이익|흑자|매출'), ('수주·계약', r'수주|계약|공급'), ('임상·허가', r'임상|FDA|허가|승인|기술이전|L/O|라이선스'),
        ('정책·정부', r'정부|정책|법안|규제|국회|대통령|예산|지원'), ('M&A·지분', r'인수|합병|M&A|지분|최대주주|매각'),
        ('신규상장', r'상장|공모|IPO'), ('주주환원', r'자사주|배당|소각'), ('테마·관련주', r'관련주|테마|수혜|기대감'),
        ('신기술·채택', r'개발|출시|양산|특허|납품|검증|채택|선정'), ('투자·제휴', r'투자|증설|공장|합작|MOU|협력|제휴'),
        ('리포트·목표가', r'목표가|리포트|증권|투자의견|저평가')]   # ★ 아라 검토: '기타' 흡수용 3종
def kind(s):
    s = str(s or '')
    for k, rx in KIND:
        if re.search(rx, s):
            return k
    return '기타'
f['k'] = f.reason.map(kind)
rows = []
for r in f.itertuples():
    nm = r.name if r.name in px else name.get(r.code)
    x = fwd(nm, r.date) if nm else None
    if not x:
        continue
    p0 = px[nm]; ds0 = list(p0.date); i0 = ds0.index(r.date)
    day_pct = (p0.c[i0] / p0.c[i0 - 1] - 1) * 100 if i0 > 0 and p0.c[i0 - 1] else 0   # ★ 아라 검토: 장부 pct 대신 일봉 등락률
    rows.append({'k': r.k, 'hot': day_pct >= 15, 'r5': x[5][0], 'x5': x[5][1], 'r20': x[20][0], 'x20': x[20][1]})
F = pd.DataFrame(rows)
P("| 재료 | n | 5일 | 초과 5일 | 20일 | 초과 20일 | 5일 승률 |")
P("|---|---|---|---|---|---|---|")
summ(F.to_dict('records'), '전체')
for k in [a for a, _ in KIND] + ['기타']:
    summ(F[F.k == k].to_dict('records'), k)
summ(F[F.hot].to_dict('records'), '(그날 +15%↑ 급등)')
summ(F[~F.hot].to_dict('records'), '(그날 +15% 미만)')

# ───────── ⑤ 수급
P("\n## ⑤ 수급 — 키움 통합(KRX+NXT) 외국인·기관 연속 순매수 · 연속 N일째 된 다음 날 시가 진입")
fl = pd.read_sql("select date, code, frgn, inst from flow", ro('intelligence/kiwoom_flow.db')).sort_values(['code', 'date'])
rows = []
base = []
for code, g in fl.groupby('code'):
    nm = name.get(code)
    if nm not in px:
        continue
    fs = is_ = 0
    for t in g.itertuples():
        fs = fs + 1 if (t.frgn or 0) > 0 else 0
        is_ = is_ + 1 if (t.inst or 0) > 0 else 0
        tags = [tg for tg, ok in (('둘 다 3일', fs == 3 and is_ >= 3), ('외국인 3일', fs == 3), ('기관 3일', is_ == 3), ('외국인 5일', fs == 5)) if ok]
        pick = int(hashlib.md5(f"{code}{t.date}".encode()).hexdigest(), 16) % 20 == 0   # ★ 아라 검토: 재현 가능한 기준선(신호 날 포함 전체에서 5%)
        if tags or pick:
            x = fwd(nm, t.date)
            if not x:
                continue
            rec = {'r5': x[5][0], 'x5': x[5][1], 'r20': x[20][0], 'x20': x[20][1]}
            for tg in tags:                                                    # ★ 아라 검토: elif 대신 신호마다 따로
                rows.append({**rec, 'tag': tg})
            if pick:
                base.append(rec)
Q = pd.DataFrame(rows)
P("| 신호 | n | 5일 | 초과 5일 | 20일 | 초과 20일 | 5일 승률 |")
P("|---|---|---|---|---|---|---|")
summ(base, '기준선(무작위 5% 날)')
for tg in ['외국인 3일', '외국인 5일', '기관 3일', '둘 다 3일']:
    summ(Q[Q.tag == tg].to_dict('records'), tg)
P("※ 거래원(아이엠) 칸은 장부가 아직 없어 이번엔 못 함.")

# ───────── 안건 6
P("\n## 안건 6 — 저PBR 후보(low_pbr_watch picks) 주차별 → 다음 거래일 시가 진입")
pk = pd.read_sql("select week, code, name, pbr from picks", ro('intelligence/low_pbr_watch.db'))
rows = []
for r in pk.itertuples():
    nm = r.name if r.name in px else name.get(r.code)
    t = next((x for x in CAL if x >= str(r.week)[:10]), None)
    t = CAL[CAL.index(t) - 1] if t and CAL.index(t) > 0 else None
    x = fwd(nm, t) if nm and t else None
    if x:
        rows.append({'r5': x[5][0], 'x5': x[5][1], 'r20': x[20][0], 'x20': x[20][1], 'w': r.week})
L = pd.DataFrame(rows)
P(f"주차 {pk.week.nunique()}개 · 후보 {len(pk)}건 · 계산된 {len(L)}건")
P("| 묶음 | n | 5일 | 초과 5일 | 20일 | 초과 20일 | 5일 승률 |")
P("|---|---|---|---|---|---|---|")
summ(rows, '전체')
print("\n".join(out))
