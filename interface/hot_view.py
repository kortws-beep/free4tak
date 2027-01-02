"""
hot_view.py — ⚡ 당일 부각 카드 화면 조각 (2026-12-29, 대장 ①~④ + 아라 ⑤⑥)
================================================================
picks_view.py(대장 🎯 후보 맨 위)·guest_view.py(손님 화면)가 같이 씀. 데이터는 /api/hot_picks
(intelligence/hot_pick.load_cards — 섹터 수집기 안 스레드가 1분마다 키움 순위로 계산해 hot_pick.db에 남김).
card(guest) → 카드 HTML · JS → 그리는 스크립트(1분마다 새로). 손님 화면은 '대장·보유·리나·봇 이름' 안 씀.
"""


def card(guest: bool = False) -> str:
    why = ("장이 열린 뒤 오늘 유난히 힘이 붙는 종목을 6가지 기준으로 5개씩 골라요 — 며칠 들고 가는 후보가 아니라 <b>그날 단타용</b>"
           if guest else
           "스윙 후보(아래 카드들)와 성향이 다른 <b>당일 단타용 — 대장 키움 실전용, 봇 연결 X</b> · 시총 1,000억↑·관리·스팩·+25%↑ 뺌 · "
           "카드마다 TOP5 · ⭐ = 여러 카드에 겹침(②+③ = 재료+돈) · 잔량 = 매도잔량÷매수잔량(대장 기준 2.5배↑)")
    how = ("" if not guest else
           '<details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>'
           "① <b>계단식</b>: 아침(08시 프리장)부터 9시 반까지 크게 되밀리지 않고 계단처럼 꾸준히 오른 회사<br>"
           "② <b>오늘의 분야</b>: 오늘 많이 오르는 분야(테마)·아침 방송 주제·일정·뉴스와 같이 움직이는 회사<br>"
           "③ <b>거래 폭발</b>: 회사 크기에 비해 거래가 아주 많고, 방금 10분 동안 거래가 더 붙은 회사<br>"
           "④ <b>눌림 돌파</b>: 아침(9시 반 전)에 5% 넘게 올랐다가 한 번 밀린 뒤, 거래가 붙으며 그 아침 고점을 다시 넘은 회사(11시·13시·14시)<br>"
           "⑤ <b>외국인·기관</b>: 장중에 외국인과 기관이 둘 다 사고, 직전보다 더 사는 회사<br>"
           "⑥ <b>뉴스·공시 초입</b>: 방금 공시·뉴스가 나왔는데 아직 조금(+2~5%)만 오르고 거래가 붙는 회사<br>"
           "⭐ = 여러 기준에 같이 걸린 회사 · <b>잔량</b> = 팔려고 걸어 둔 물량 ÷ 사려고 걸어 둔 물량<br>"
           "급하게 오른 종목은 그만큼 급하게 빠지기도 해요. 매매 신호가 아니라 '오늘 어디에 힘이 붙나' 보는 지도예요.</div></details>")
    return (f'<div class="card" style="grid-column:1/-1"><h2>⚡ 당일 부각 (장중 · 1분마다)</h2><div class="why">{why}</div>{how}'
            '<div class="hptab"><button data-m="now" onclick="hpMode(\'now\')">🔴 지금 (5분마다)</button><button data-m="am" onclick="hpMode(\'am\')">🕘 09:30 확정</button></div>'
            '<div id="hp" class="hpgrid">불러오는 중…</div><div class="small" id="hpat" style="margin-top:6px"></div></div>')


CSS = """
 .hpgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px}
 .hpbox{border:1px solid var(--bd);border-radius:10px;padding:8px}.hpbox h3{font-size:13px;margin:0 0 2px}
 .hpbox .d{font-size:11px;color:var(--sub);margin-bottom:4px}.star{color:var(--y);font-weight:700}
 .hptab{display:flex;gap:6px;margin:4px 0 8px}.hptab button{background:var(--card);color:var(--sub);border:1px solid var(--bd);border-radius:8px;padding:6px 10px;font-size:13px;cursor:pointer}
 .hptab button.on{color:var(--tx);border-color:#60a5fa;background:#1e293b}
"""

JS = r"""
let HPM=(()=>{try{return localStorage.getItem('hpMode')||''}catch(e){return ''}})();
function hpMode(m){HPM=m;try{localStorage.setItem('hpMode',m)}catch(e){}hpDraw();}
function hpDraw(){fetch('api/hot_picks?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(H=>{
 const E=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 const P=v=>v==null?'-':`<span class="${v>0?'p':(v<0?'m':'')}">${v>0?'+':''}${(+v).toFixed(1)}%</span>`;
 const el=document.getElementById('hp'),C=H.cards||{};
 const hmNow=new Date(Date.now()+9*3600e3).toISOString().slice(11,16);
 const mode=HPM||((C.stair_now&&hmNow>='09:35')?'now':'am');
 document.querySelectorAll('.hptab button').forEach(b=>b.classList.toggle('on',b.dataset.m===mode));
 const S=(mode==='now'?H.star_now:H.star)||{};
 const today=new Date(Date.now()+9*3600e3).toISOString().slice(0,10);
 if(!H.date){el.innerHTML='<div class="small">아직 기록 없음 — 거래일 08:00(프리장)부터 쌓이고 09:05부터 카드가 생겨요</div>';return;}
 const tail=r=>(S[r.code]?` <span class="star" title="여러 카드에 겹침">⭐${S[r.code].join('')}</span>`:'')+
   (r.jr!=null?` <span class="small${r.jr>=2.5?' warn':''}">잔량 ${r.jr}배</span>`:'')+(r.cntr?` <span class="small">체결 ${Math.round(r.cntr)}</span>`:'');
 const row=(r,i,extra)=>`<div class="row"><span>${i+1}. <b>${E(r.name)}</b> ${P(r.flu)}${tail(r)}</span><span class="small">${extra}</span></div>`;
 const box=(k,title,desc,body,at)=>`<div class="hpbox"><h3>${title}${at?` <span class="small">${E(at)}</span>`:''}</h3><div class="d">${desc}</div>${body||'<div class="small">아직 없음</div>'}</div>`;
 const rows=(k,f)=>{const d=C[k];return d&&(d.rows||[]).length?d.rows.map((r,i)=>row(r,i,f(r))).join(''):''};
 const fin=k=>C[k]?(C[k].final?`${C[k].at} 확정`:`${C[k].at} 진행 중`):'';
 let h='';
 if(mode==='now'){
  h+=box('stair_now','① 계단식 (최근 60분)','최근 60분 꾸준히 +3%↑ · 되밀림 3% 안 · 하루 +5%↑',rows('stair_now',r=>`60분 +${r.gain}% · 되밀림 ${r.mdd}% · 계단 ${r.steps}/4`),C.stair_now?C.stair_now.at:'');
  h+=box('sector_now','② 섹터 연동 (지금)','지금 키움 상위 테마 10개 소속 · 달력·뉴스·공시 · +5%↑',rows('sector_now',r=>`${E(r.theme||'')}${r.rank?` (${r.rank}위)`:''}${(r.tags||[]).length?' · '+r.tags.map(E).join(' '):''}`),C.sector_now?C.sector_now.at:'');
  h+=box('turn_now','③ 거래 폭발 (최근 30분)','최근 30분 거래대금÷시총 큰 순 · 최근 10분이 오늘 평균보다 활발 · +5%↑',rows('turn_now',r=>`30분 회전율 ${r.turn}% · 대금 ${(+r.value).toLocaleString()}억 · 10분 ${r.act}배`),C.turn_now?C.turn_now.at:'');
  h+=box('high_now','④ 눌림 돌파 (언제든)','당일 고점(아무 때나) → 3%↑ 눌림 → 최근 10분에 그 고점 재돌파 · 거래 붙음',rows('high_now',r=>`고점 ${E(r.hi_t)} → 눌림 -${r.dip}% (${E(r.low_t)}) → 돌파 ${E(r.brk_t)} · 거래 ${r.vr}배`),C.high_now?C.high_now.at:'');
 }else{
 h+=box('stair','① 계단식 상승','프리장~09:30 꾸준히 +5%↑ · 되밀림 3% 안',rows('stair',r=>`되밀림 ${r.mdd}% · 계단 ${r.steps}/4${r.pre?' · 프리장부터':''}`),fin('stair'));
 h+=box('sector','② 오늘의 섹터 연동','09:30까지 상위 테마·아침 방송·달력·뉴스와 +5%↑',rows('sector',r=>`${E(r.theme||'')}${r.rank?` (${r.rank}위)`:''}${(r.tags||[]).length?' · '+r.tags.map(E).join(' '):''}`),fin('sector'));
 h+=box('turn','③ 시총 대비 거래 폭발','회전율 큰 순 · 최근 10분 거래가 평균보다 활발 · +5%↑',rows('turn',r=>`회전율 ${r.turn}% · 대금 ${(+r.value).toLocaleString()}억 · 10분 ${r.act}배`),fin('turn'));
 const hs=(C.high||{}).slots||{};let hb='';
 const SL={'11:00':'09:30~11시','13:00':'11~13시','14:00':'13~14시'};
 for(const at of ['11:00','13:00','14:00']){const L=hs[at];hb+=`<div class="small" style="margin-top:4px"><b>${at}</b> <span class="small">(${SL[at]} 돌파)</span>${L==null?' 대기':(L.length?'':' 없음')}</div>`+(L||[]).map((r,i)=>row(r,i,`아침 고점 ${E(r.hi_t)} ${P(r.hi_flu)} → 눌림 -${r.dip}% (${E(r.low_t)}) → 돌파 ${E(r.brk_t)} · 거래 ${r.vr}배`)).join('');}
 h+=box('high','④ 눌림 돌파','09:30 전 +5%↑ 아침 고점 → 3%↑ 눌렸다가 → 그 고점을 다시 뚫음 (뚫을 때 거래 붙음)',hb,'');
 }
 h+=box('inv','⑤ 장중 외인·기관 동반','키움 잠정(외인 09:30·11:20·13:20·14:30 / 기관 10:00~) · 둘 다 순매수 & 직전 갱신보다 늘어남 · +2~+7%',rows('inv',r=>`외인 ${r.frgn_eok}억 · 기관 ${r.orgn_eok}억 · 최근 갱신${r.upd?' '+E(r.upd):''} +${r.inc_eok}억`),C.inv?C.inv.at:'');
 h+=box('news','⑥ 뉴스·공시 초입','공시 15분·뉴스 30분 안 · 아직 +2~+5% · 10분 거래 급증',rows('news',r=>`${E(r.kind)} ${E(r.tm)} ${E(r.title)}`),C.news?C.news.at:'');
 el.innerHTML=h;
 document.getElementById('hpat').innerHTML=`${mode==='now'?'🔴 지금 판(09:35~15:20 5분마다, 시각 제한 없음)':'🕘 09:30 확정 판(④는 11·13·14시)'} · ${E(H.date)}${H.date!==today?' <span class="warn">⚠️ 오늘 것 아님(마지막 기록)</span>':''} · 마지막 시세 ${E((H.last_snap||'').slice(11,16))} · LS 순위(키움은 대조) 기준 · 매매 신호 아님`;
}).catch(()=>{document.getElementById('hp').innerHTML='<div class="small">불러오기 실패</div>';});}
hpDraw();setInterval(()=>{const h=+new Date(Date.now()+9*3600e3).toISOString().slice(11,13);if(h>=8&&h<16)hpDraw();},60000);
"""


def qa_card(guest: bool = False) -> str:
    """★ 12-29 🧲 조용한 매집 — 기관·외국인 연속 순매수(키움 통합 일별, 매일 밤 20시대 갱신)."""
    why = ("기관이나 외국인이 <b>10일 넘게 하루도 안 쉬고</b> 사 모으는데 주가는 아직 덜 오른(+20% 안) 회사 — 며칠~몇 주 보는 쪽"
           if guest else
           "기관 또는 외국인 <b>10거래일↑ 연속 순매수</b>(둘 다 5일↑ = 🤝) · 그 기간 누적 금액 ≥ 시총 0.5% · 그 기간 주가 +20% 이하(아직 매집 중) · "
           "키움 통합(KRX+NXT) 일별 · 대장 12-29 \"키다리 봐봐\" · <b>키움 실전용, 봇 X</b> · 🏦 = 최근 자사주 취득 공시 — 기관 매수가 회사 자사주(증권사 신탁)일 수 있음")
    return (f'<div class="card"><h2>🧲 조용한 매집 (연속 순매수)</h2><div class="why">{why}</div><div id="qa">불러오는 중…</div></div>')


QA_JS = r"""
fetch('api/quiet_accum?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(Q=>{
 const E=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 const el=document.getElementById('qa');if(!el)return;
 if(Q.err){el.innerHTML='<div class="warn">불러오기 실패</div>';return;}
 const row=(r,i)=>`<div class="row"><span>${i+1}. <b>${E(r.name)}</b> <span class="small">${E(r.who)} <b>${r.days>=40?'40일↑':r.days+'일'}</b>${r.both?' 🤝':''}</span></span>`+
  `<span class="small">누적 ${(+r.amt_eok).toLocaleString()}억(시총 ${r.pct}%) · 그동안 ${r.run>0?'+':''}${r.run}% · ${E((r.start||'').slice(5))}~${r.trust?' · 🏦'+E(r.trust):''}</span></div>`;
 let h=(Q.rows||[]).map(row).join('')||'<div class="small">조건에 맞는 종목이 없어요</div>';
 el.innerHTML=h+((Q.trust||[]).length?`<div class="small" style="margin-top:8px"><b>🏦 자사주 취득 공시가 겹친 종목</b> — 기관 연속 매수가 회사 자사주(증권사 신탁)일 수 있어요:</div>`+
   (Q.trust||[]).map(row).join(''):'')+
  `<div class="small" style="margin-top:4px">${E(Q.date||'')} 종가 기준${Q.frgn_missing?' · 그날 외국인 값이 아직 없어 외국인 연속은 전날까지':''} · 조건 맞는 ${Q.total||0}종목 · 매매 신호 아님</div>`;
 if(typeof fold==='function')fold('qa');
}).catch(()=>{const el=document.getElementById('qa');if(el)el.innerHTML='<div class="small">불러오기 실패</div>';});
"""
