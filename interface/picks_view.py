"""
picks_view.py — 대시보드 '🎯 후보' 탭: 아침 09:10 고무공·반도체·반작용·방패 한 장 (2026-11-26, 대장 "바쁘면 잊어먹고 지나갈 수 있거든")
================================================================
dashboard.py의 /picks(화면)·/api/picks(데이터). 데이터는 리나가 매 거래일 09:10에 만드는 intelligence/morning_picks.json.
오늘 것이 아니면 '어제(마지막) 기록'이라고 표시. 읽기 전용.
"""

try:
    import anchor_card as _ac
    import fold_js as _fj
    import hot_view as _hv
except ImportError:
    from interface import anchor_card as _ac
    from interface import fold_js as _fj
    from interface import hot_view as _hv

HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>오늘의 후보</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8;--g:#4ade80;--r:#f87171;--y:#facc15}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:19px;margin:6px 0 2px}.sub{color:var(--sub);font-size:13px;margin-bottom:8px}
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:10px}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px}
 h2{font-size:16px;margin:0 0 4px}.why{font-size:12px;color:var(--sub);margin-bottom:8px}
 .row{display:flex;justify-content:space-between;gap:8px;padding:6px 0;border-top:1px solid var(--bd);font-size:14px}
 .row b{font-weight:600}.small{font-size:12px;color:var(--sub)}.p{color:var(--g)}.m{color:var(--r)}
 .warn{color:var(--y);font-size:13px;margin:4px 0}
  /* ★ 12-31 PC: 당일 부각은 맨 위 그대로, 아래 후보 카드는 왼쪽 메뉴 → 오른쪽 한 화면(고른 것만) */
 .pkm{display:none}.pk{margin-top:10px}
 @media (min-width:1100px){.pk{display:grid;grid-template-columns:240px 1fr;gap:12px;align-items:start}
  .pkm{display:flex;flex-direction:column;gap:6px;position:sticky;top:76px}
  .pkm button{text-align:left;padding:11px 12px;border-radius:10px;border:1px solid var(--bd);background:var(--card);color:var(--sub);font-size:15px;cursor:pointer}
  .pkm button:hover{color:var(--tx);border-color:#60a5fa}
  .pkm button.on{color:#fff;font-weight:700;border-color:transparent;background:linear-gradient(135deg,#2563eb,#7c3aed);box-shadow:0 0 12px rgba(99,102,241,.4)}
  #pkg{display:block}#pkg>.card{display:none;min-height:420px}#pkg>.card.on{display:block}}
 /*ANCHOR_CSS*//*FOLD_CSS*/
</style></head><body>
<h1>🎯 오늘의 후보</h1><div class="sub" id="sub">불러오는 중…</div>
<div class="grid">
 <div class="card"><h2>🏀 고무공</h2><div class="why">3개월 주도 유지 & 1개월 고점 -15%↓ · 과거 급락 뒤 되돌림 순 — 짧게 튀는 쪽</div><div id="rb"></div></div>
 <div class="card"><h2>🔬 반도체 (김태성 전략)</h2><div class="why">소부장 6개월 고점 -50%↓ & 올해 영업이익 증가 — 가치 회복 쪽</div><div id="sm"></div></div>
 <div class="card"><h2>⚖️ 반작용 (AI 안 묻은 섹터)</h2><div class="why">조선·방산·2차전지·바이오·화장품·방패 등에 반도체와 같은 기준 — 연속 상승(AI 쏠림) 때 방어용</div><div id="ct"></div></div>
 <div class="card"><h2>🏔️ 버팀목 (고점 근처 + 수급 + 이익↑)</h2><div class="why">김태성표(많이 빠진 종목)의 <b>반대편</b> — 6개월 고점 -10% 이내 & 최근 5일 외인·기관 순매수 & 이익 증가(김태성 기준) & 20일 대금 30억↑ · 관심그룹 전부(대형주 포함) · 쌍끌이 먼저 · 하락장엔 덜 깨지고 반등장엔 덜 오름(아라 실측) → 김태성표와 나란히 쌓아 비교 · <b>대장 키움 실 테스트용</b>(12-25~, 봇 연결 X)</div><div id="pp"></div></div>
 <div class="card"><h2>⚓ 미국 닻 (어젯밤 → 오늘 아침)</h2><div class="why">미국 대표주가 크게 움직이면 한국 묶음이 같은 방향으로 시작 — 효과는 거의 시가 갭에서 끝남(후행), 봇 매매엔 안 씀 · 단타 아침 지도용</div><div id="an"></div></div>
 <div class="card"><h2>💰 저PBR (지금 등락)</h2><div class="why">질 좋은 저PBR 목록(매주 갱신, 리나 !저PBR)의 지금 등락 오른 순 — 12-07~ 지주사·저PBR로 돈이 도는 흐름(대장 추정: 주가 누르기 방지) · 🏛️ 지주사 · 2분마다 새로</div><div id="lp">불러오는 중…</div><div class="small" style="margin-top:4px">고점 = 6개월 고점 대비 · 💎 -50%↓ 👀 -30~-50% 🌱 -10~-30% · 📈 올해 영업이익 증가(증권사 추정) 📊 추정치는 없지만 실적으로 증가(최근 4분기 합 > 작년 연간 & 최근 분기 전년비 증가) 📉 감소 ❓ 판단 못 함(통과 안 시킴) · 5일 = 최근 5거래일 등락, 🔥 +15%↑ 이미 달린 종목(오리온홀딩스 3일 +22% 교훈) (!반도체와 같은 김태성 기준) · 🏛️ 지주사는 자회사 편입으로 영업이익이 튈 수 있어 본업·지배주주 순이익 한 번 확인</div></div>
 <div class="card"><h2>💰 저PBR2 (중소형 · 실적 점프)</h2><div class="why">시총 1,000~5,000억 & PBR 1 미만 중 <b>영업이익 +70%↑</b>(연간 확정·최근 분기 전년비·올해 추정 중 하나라도, 직전 30억 미만 저기저는 안 셈) · 증권사·부채비율 200%↑·분기 적자·거래정지 뺌 · 점프 많은 순 → PBR 낮은 순 · 매주 월요일 다시 고름(아라 #32 기준 — 11-17→12-24 18개 중 15승) · 분할·연결 편입으로 튄 숫자는 공시 확인 · <b>대장 키움 실 테스트용</b></div><div id="p2"></div></div>
 <div class="card"><h2>📺 유튜브 카드 (매경·MTN)</h2><div class="why">두 방송 화면 추천 카드(매수·목표·손절) 중 <b>최근 10방송일 3번 이상</b> 추천된 종목만(같은 전문가가 2일 안에 다른 방송 = 1번) — 말로만 언급·지난 성과 카드는 뺌 · 2분마다 새로 (12-09~)</div><div id="mk">불러오는 중…</div></div>
 <div class="card"><h2>🛡️ 방패</h2><div class="why">대장 관심그룹 '방패_' · AI 빠지는데 방패 버티면 헤지 작동 중</div><div id="sh"></div></div>
</div></div>
<div class="small" style="margin-top:10px">리나가 거래일 06:00(고무공·반도체·반작용·🏔️버팀목·⚓닻, 전일 종가·어젯밤 미국장 기준)·09:10(방패, 특별일은 밀림)에 계산 · 매매 신호 아님 — 대장 판단 재료 · 리나 <b>!고무공</b> <b>!반도체</b> <b>!반작용</b> <b>!방패</b>로 지금 값 다시 보기</div>
<script>
/*FOLD_JS*/
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const sg=v=>v>0?'+':'';const pc=v=>v==null?'-':`<span class="${v>0?'p':(v<0?'m':'')}">${sg(v)}${(+v).toFixed(1)}%</span>`;
fetch('api/picks?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(d=>{
 const today=new Date(Date.now()+9*3600e3).toISOString().slice(0,10);
 document.getElementById('sub').innerHTML=d.date?`${esc(d.date)} `+(d.pre_at?`새벽 ${esc(d.pre_at)} 계산(고무공·반도체·반작용 = 전일 종가 기준)`+(d.shield_at?` · 방패 ${esc(d.shield_at)}`:' · 방패는 09:10'):`${esc(d.at)} 계산`)+(d.date!==today?' · <span class="warn">⚠️ 오늘 것 아님(마지막 기록)</span>':''):'아직 계산 기록 없음 — 거래일 09:10에 생겨요';
 const rb=d.rubber||[];
 document.getElementById('rb').innerHTML=d.rubber_err?`<div class="warn">계산 오류: ${esc(d.rubber_err)}</div>`:(rb.length?rb.map((r,i)=>`<div class="row"><span>${i+1}. ${r.mat?'🔥':''}<b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span> <span class="small">${esc((r.groups||[]).slice(0,2).join('·'))}</span></span>
  <span class="small">1개월 ${(+r.dd1m).toFixed(0)}% · 3개월 ${sg(r.r3m)}${(+r.r3m).toFixed(0)}%${r.rb_avg!=null?` · 반등 +${(+r.rb_avg).toFixed(0)}%`:''}</span></div>`).join(''):'<div class="small">오늘 후보 없음(3개월 주도 유지 종목이 급락한 게 없음)</div>');fold('rb');
 const val=(el,s,err)=>{document.getElementById(el).innerHTML=err?`<div class="warn">계산 오류: ${esc(err)}</div>`:
  ((s.good||[]).map((r,i)=>`<div class="row"><span>${i+1}. ${r.new?'<span class="warn" title="어제 💎에 없던 종목 — 실적 좋은데 새로 -50%↓, 파 볼 놈">🆕</span>':''}<b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span>${(r.leader||[]).length?' <span class="small" title="관심그룹 안 시가총액 1등">👑</span>':''}${(r.new_tags||[]).length?` <span class="small warn">${esc(r.new_tags.join(' · '))}</span>`:''} <span class="small">${esc((r.groups||[]).slice(0,1).join(''))}</span></span>
   <span class="small">고점 ${(+r.dd).toFixed(0)}% · ${esc(r.y_this||'')}E 영업익 ${r.op_this!=null?Math.round(r.op_this).toLocaleString()+'억':'-'}${r.op_diff!=null?` (${sg(r.op_diff)}${Math.round(r.op_diff).toLocaleString()}억)`:''}</span></div>`).join('')||'<div class="small">없음</div>')+
  ((s.new||[]).length?`<div class="small warn" style="margin-top:6px">🆕 새로 💎 진입: ${(s.new||[]).map(esc).join(', ')} — 대장주(👑)면 섹터 붕괴 경고 · 같은 분야 여러 개면 섹터 문제 · 2~3등주 혼자면 반등 실마리 쪽</div>`:'')+
  ((s.swap||[]).length?`<div class="small" style="margin-top:6px">🔁 교체 후보(이익 감소): ${(s.swap||[]).map(r=>esc(r.name)+`<span class="pl" data-c="${esc(r.code)}"></span>`+'('+(+r.dd).toFixed(0)+'%)').join(', ')}</div>`:'')+
  ((s.watch||[]).length?`<div class="small" style="margin-top:6px">👀 지켜보기(-30~-50% & 이익 증가): ${(s.watch||[]).map(r=>esc(r.name)+`<span class="pl" data-c="${esc(r.code)}"></span>`+'('+(+r.dd).toFixed(0)+'%)').join(', ')}</div>`:'')+
  ((s.hold||[]).length?`<div class="small" style="margin-top:6px">📒 내 보유: ${(s.hold||[]).map(h=>`${h[5]}${esc(h[0])}(${h[1]}) ${sg(h[4])}${(+h[4]).toFixed(0)}%`).join(' · ')}</div>`:'');fold(el);};
 val('sm',d.semi||{},d.semi_err);
 const L2=d.lowpbr2||{},jp=v=>v==null?'':`${v>=0?'+':''}${Math.round(v).toLocaleString()}%`;
 document.getElementById('p2').innerHTML=d.lowpbr2_err?`<div class="warn">계산 오류: ${esc(d.lowpbr2_err)}</div>`:(!d.lowpbr2?'<div class="small">이날 기록엔 저PBR2 없음(12-25 신설)</div>':
  ((L2.good||[]).map((r,i)=>`<div class="row"><span>${i+1}. <b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span> <span class="small">PBR ${(+r.pbr).toFixed(2)} · ${Math.round(r.mcap||0).toLocaleString()}억</span></span>
   <span class="small">영업익 ${r.op_y!=null?`연간(${esc(r.y_label||'')}) ${jp(r.op_y)}`:''}${r.op_q!=null?` · 분기(${esc(r.q_label||'')}) ${jp(r.op_q)}`:''}${r.op_e!=null?` · ${esc(r.y_e||'')}E ${jp(r.op_e)}`:''}${r.debt!=null?` · 부채 ${Math.round(r.debt)}%`:''}</span></div>`).join('')||'<div class="small">이번 주 통과 없음</div>')+
  `<div class="small" style="margin-top:4px">${esc(L2.week||'')} 고름 · 통과 ${L2.n||0}종목 중 위 ${(L2.good||[]).length}개</div>`);fold('p2');
 const P=d.prop||{};
 document.getElementById('pp').innerHTML=d.prop_err?`<div class="warn">계산 오류: ${esc(d.prop_err)}</div>`:(!d.prop?'<div class="small">이날 기록엔 버팀목 없음(12-25 신설 — 다음 거래일 06:00부터)</div>':
  ((P.good||[]).map((r,i)=>`<div class="row"><span>${i+1}. ${r.both?'<span title="외인·기관 쌍끌이">🤝</span>':''}<b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span> <span class="small">${esc((r.groups||[]).slice(0,1).join(''))}</span></span>
   <span class="small">고점 ${(+r.dd).toFixed(1)}% · 5일 ${esc(r.flow)}(${esc(r.flow_src)}) · ${r.grow_src==='실적'?'📊':'📈'} ${r.op_diff!=null?`영업익 ${sg(r.op_diff)}${Math.round(r.op_diff).toLocaleString()}억`:(r.ttm_diff!=null?`4분기 합 ${sg(r.ttm_diff)}${Math.round(r.ttm_diff).toLocaleString()}억`:'')} · 대금 ${r.amt20}억</span></div>`).join('')||`<div class="small">오늘 통과 없음(관심그룹 ${P.n||0}종목 중)</div>`));fold('pp');
 val('ct',d.counter||{},d.counter_err||(d.date&&!d.counter?'이날 기록엔 반작용 없음(12-01 신설)':''));
 // ★ 12-13 대장 '고무공·반도체·반작용만 현재가가 빠져 괴리감' — 이름 옆에 지금 등락(닻 카드와 같은 방식, 1분 캐시)
 if(document.querySelectorAll('.pl').length)fetch('api/picks_live?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(L=>{
  const q=L.q||{};document.querySelectorAll('.pl').forEach(e=>{const v=q[e.dataset.c];if(v&&v.chg!=null)e.innerHTML=' '+pc(v.chg);});
  const note=L.err?('지금 등락 못 받음: '+L.err):`이름 옆 색 숫자 = 지금 등락(${L.session} ${L.at}, 1분마다 새로 받음)`;
  ['rb','sm','ct','pp','p2'].forEach(id=>{const el=document.getElementById(id);if(el&&el.innerHTML)el.insertAdjacentHTML('afterbegin',`<div class="small" style="margin-bottom:4px">${esc(note)}</div>`)});
 }).catch(()=>{});
/*ANCHOR_JS*/
 fold('an','.an-item');
 const S=d.shield||{};
 document.getElementById('sh').innerHTML=d.shield_err?`<div class="warn">계산 오류: ${esc(d.shield_err)}</div>`:
  ((S.groups||[]).length?`<div class="row"><b>방패 평균 ${pc(S.avg)}</b><span>🤖 AI 분야 ${pc(S.ai)}</span></div>`+
   S.groups.map(g=>`<div class="row"><span><b>${esc(g.group)}</b> ${pc(g.chg_w)}</span><span class="small">${g.members.slice(0,4).map(m=>esc(m.name)+' '+pc(m.chg)).join(' · ')}</span></div>`).join('')
   :'<div class="small">방패 분야 없음 — 한투 관심그룹을 "방패_…"로</div>');fold('sh');
}).catch(e=>{document.getElementById('sub').textContent='불러오기 실패: '+e});
const hot5=r=>r.r5==null?'':` · 5일 ${r.r5>0?'+':''}${(+r.r5).toFixed(0)}%${r.r5>=15?' 🔥':''}`;
const kimTag=r=>r.dd==null?'':` · 고점 ${(+r.dd).toFixed(0)}%${r.bucket&&r.bucket!=='·'?' '+r.bucket:''}${r.grow===true?(r.grow_src==='실적'?' 📊':' 📈'):(r.grow===false?' 📉':' ❓')}`;
fetch('api/lowpbr_live?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(P=>{
 const el=document.getElementById('lp');
 if(P.err){el.innerHTML=`<div class="warn">시세 못 받음: ${esc(P.err)}</div>`;return;}
 el.innerHTML=`<div class="row"><b>평균 ${pc(P.avg)}</b><span class="small">오른 ${P.up}/${P.n}종목 · 🏛️ 지주사 평균 ${pc(P.hold_avg)}</span></div>`+
  (P.top||[]).map((r,i)=>`<div class="row"><span>${i+1}. ${r.hold?'🏛️':''}<b>${esc(r.name)}</b> ${pc(r.chg)}</span><span class="small">PBR ${(+r.pbr).toFixed(2)}${kimTag(r)}${hot5(r)} · 시총 ${Math.round(r.mcap||0).toLocaleString()}억</span></div>`).join('')+
  ((P.kim||[]).length?`<div class="small" style="margin-top:8px"><b>🔬 김태성 기준 통과</b>(6개월 고점 -30%↓ & 올해 영업이익 증가 — 싸게 빠졌는데 이익은 느는 쪽, 고점 많이 빠진 순):</div>`+
   P.kim.map(r=>`<div class="row"><span>${r.bucket} ${r.hold?'🏛️':''}<b>${esc(r.name)}</b> ${pc(r.chg)}</span><span class="small">고점 ${(+r.dd).toFixed(0)}% · PBR ${(+r.pbr).toFixed(2)}${hot5(r)} · ${r.grow_src==='실적'?'📊 최근 4분기 영업익 작년보다':'영업익'} ${r.op_diff>0?'+':''}${Math.round(r.op_diff||0).toLocaleString()}억</span></div>`).join('')
   :(P.kim_ready?'<div class="small" style="margin-top:6px">🔬 김태성 기준(고점 -30%↓ & 이익 증가) 통과 없음</div>':'<div class="small" style="margin-top:6px">🔬 김태성 기준 계산 중(첫 계산 2~3분, 새로고침)</div>'))+
  (P.nocons?`<div class="small" style="margin-top:4px">❓ 증권사 추정치 없는 종목 ${P.nocons}개는 김태성 통과 판정에서 빠짐</div>`:'')+
  `<div class="small" style="margin-top:4px">${esc(P.session)} ${esc(P.at)} 기준 · 목록 ${P.total}종목 중 시세 있는 ${P.n}종목 · 매매 신호 아님</div>`;fold('lp');
}).catch(()=>{document.getElementById('lp').innerHTML='<div class="small">시세 못 받음</div>';});
fetch('api/mk_cards?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(M=>{
 const el=document.getElementById('mk'),won=v=>v?(+v).toLocaleString():'-';let h='';
 for(const r of (M.rows||[])){
  h+=`<div class="row"><span><b>${esc(r.stock)}</b> <span class="warn">${r.n}회</span> ${r.vs_buy==null?'':'매수가 대비 '+pc(r.vs_buy)} ${r.hit?'<b>'+r.hit+'</b>':''}</span>`+
   `<span class="small">매수 ${r.buy?won(r.buy):esc(r.buy_raw||'-')} · 목표 ${won(r.target)}${r.to_target!=null&&!r.hit?' (남은 '+sg(r.to_target)+r.to_target+'%)':''} · 손절 ${won(r.stop)}${r.price?' · 지금 '+won(r.price):''}<br>${esc((r.picks||[]).join(' · '))}</span></div>`}
 el.innerHTML=(h||'<div class="small">최근 10방송일에 3번 이상 추천된 종목이 없어요</div>')+(M.err?`<div class="warn">시세 못 받음: ${esc(M.err)}</div>`:'')+
  `<div class="small" style="margin-top:4px">${esc(M.session||'')} ${esc(M.at||'')} 기준 · 가격은 가장 최근 카드 · 매매 신호 아님(sbot 연결은 12-19 평가 뒤)</div>`;fold('mk');
}).catch(()=>{document.getElementById('mk').innerHTML='<div class="small">불러오기 실패</div>';});
</script>
<script>/* ★ 12-31 후보 왼쪽 메뉴 */
(function(){const g=document.getElementById('pkg'),m=document.getElementById('pkm');if(!g||!m)return;
 const cs=[...g.children].filter(c=>c.classList.contains('card'));
 cs.forEach((c,i)=>{c.dataset.k='k'+i;const h=c.querySelector('h2');const b=document.createElement('button');
  b.textContent=h?h.textContent.replace(/\s*\(.*$/,''):('카드 '+(i+1));b.dataset.k='k'+i;b.onclick=()=>pick('k'+i);m.appendChild(b)});
 function pick(k){cs.forEach(c=>c.classList.toggle('on',c.dataset.k==k));[...m.children].forEach(b=>b.classList.toggle('on',b.dataset.k==k));
  try{localStorage.setItem('picks_pane',k)}catch(e){}}
 let k='k0';try{k=localStorage.getItem('picks_pane')||'k0'}catch(e){};if(!cs.some(c=>c.dataset.k==k))k='k0';pick(k);
})();</script>
</body></html>""".replace("/*ANCHOR_CSS*/", _ac.css(guest=False)).replace("/*ANCHOR_JS*/", _ac.js(guest=False)) \
    .replace("/*FOLD_CSS*/", _fj.CSS + _hv.CSS).replace("/*FOLD_JS*/", _fj.JS + _hv.JS + _hv.QA_JS) \
    .replace('<div class="grid">', '<div class="grid">' + _hv.card(guest=False) + '</div><div class="pk"><div class="pkm" id="pkm"></div>'
             '<div class="grid" id="pkg">' + _hv.qa_card(guest=False), 1)   # ★ 12-29 ⚡ 당일 부각 맨 위
