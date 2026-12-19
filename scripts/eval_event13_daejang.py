"""안건 13 대장 수정안(12-19): ① D-15/D-10 매수 → D-5 청산(셀온이 1주 전으로 당겨짐) ② 행사 당일 관련주 중 '대장'(당일 등락+거래대금) → D+1 시가 진입 5일."""
import sqlite3, json
import pandas as pd, numpy as np
B='/home/free4tak/k-bot/stock_bot/'
ro=lambda p: sqlite3.connect(f'file:{B}{p}?mode=ro', uri=True)
d=pd.read_sql("select date, stock_name n, open_price o, close_price c, trade_value v from kr_stock_daily_data", ro('lina_bot/kr_theme_finance.db'))
d=d[d.c>0].sort_values(['n','date']); px={n:g.reset_index(drop=True) for n,g in d.groupby('n')}; CAL=sorted(set(d.date))
G=json.load(open(B+'intelligence/kr_heatmap_groups.json',encoding='utf-8'))['groups']
bio=[n for c,n in G['바이오_신약']+G['바이오_대형비만']]; robo=[n for c,n in G['로봇_휴머노이드']+G['로봇_피지컬AI자동화']]
EV=[('CES25','2025-01-07',robo),('CES26','2026-01-06',robo),('JPM25','2025-01-13',bio),('JPM26','2026-01-12',bio),('AACR25','2025-04-25',bio),('AACR26','2026-04-17',bio),('ASCO25','2025-05-30',bio),('ASCO26','2026-05-29',bio),('ESMO25','2025-10-17',bio),('ESMO26','2026-10-23',bio)]
R=[];L=[]
for ev,day,grp in EV:
    k=next(i for i,x in enumerate(CAL) if x>=day)
    d0=[]
    for n in grp:
        p=px.get(n)
        if p is None: continue
        ds=list(p.date)
        at=lambda off:(ds.index(CAL[k+off]) if 0<=k+off<len(CAL) and CAL[k+off] in ds else None)
        i={o:at(o) for o in (-21,-15,-10,-5,-2,-1,0,1,5,6)}
        if None in (i[-15],i[-10],i[-5],i[-2],i[-21]): continue
        r={'ev':ev,'n':n,'peak':max(range(i[-15],i[0]+1 if i[0] else i[-1]+1),key=lambda j:p.c[j])}
        for e in (-15,-10):
            for x in (-5,-2):
                r[f'{e}_{x}']=(p.c[i[x]]/p.o[i[e]]-1)*100
        r['peak_day']=ds[r['peak']]
        R.append(r)
        if i[0] is not None and i[-1] is not None and i[1] is not None and i[6] is not None:
            d0.append((n,(p.c[i[0]]/p.c[i[-1]]-1)*100,p.v[i[0]] or 0,(p.c[i[6]]/p.o[i[1]]-1)*100))
    if d0:
        df=pd.DataFrame(d0,columns=['n','r0','v0','f5'])
        df['sc']=df.r0.rank()+df.v0.rank()
        top=df.sort_values('sc',ascending=False).iloc[0]
        L.append({'ev':ev,'leader':top.n,'r0':top.r0,'lead5':top.f5,'grp5':df.f5.mean(),'top3_5':df.sort_values('sc',ascending=False).head(3).f5.mean()})
E=pd.DataFrame(R)
print("① 사전 매수 → 청산 (평균 %, 승률)")
for c in ['-15_-5','-15_-2','-10_-5','-10_-2']:
    print(f"  D{c.split('_')[0]} → D{c.split('_')[1]}: {E[c].mean():+.2f}% (중앙 {E[c].median():+.2f}, 승률 {(E[c]>0).mean()*100:.0f}%)")
print("  해별: "+" · ".join(f"{y}: D-15→-5 {E[E.ev.str.endswith(y)]['-15_-5'].mean():+.1f} vs →-2 {E[E.ev.str.endswith(y)]['-15_-2'].mean():+.1f}" for y in ('25','26')))
E['pk_off']=E.apply(lambda r: CAL.index(r.peak_day)-CAL.index(next(x for x in CAL if x>=dict((a,b) for a,b,_ in EV)[r.ev])),axis=1)
print("  고점이 나온 날(행사 시작 기준 거래일): 중앙", E.pk_off.median(), "· 분포", E.pk_off.value_counts().sort_index().to_dict())
for y in ('25','26'):
    s=E[E.ev.str.endswith(y)].pk_off; print(f"   {'2025' if y=='25' else '2026'}년 고점일 중앙값 D{s.median():+.0f}")
Ld=pd.DataFrame(L)
print("\n② 행사 당일 대장(당일 등락+거래대금 순위 1위) → D+1 시가 진입 5일")
print(Ld.to_string(index=False,float_format=lambda x:f"{x:+.1f}"))
print(f"  평균: 대장 {Ld.lead5.mean():+.2f}% · 상위3 {Ld.top3_5.mean():+.2f}% · 그룹 평균 {Ld.grp5.mean():+.2f}% · 대장 승 {(Ld.lead5>0).sum()}/{len(Ld)}")
