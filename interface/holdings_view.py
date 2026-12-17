"""
holdings_view.py — 대시보드 '📋 보유 점검' 화면 (2026-12-17, 대장)
================================================================
대장: "누리 의견과 아라 내용을 통합해 대시보드 한켠에 — 종목별 평가 내용 + 정리 버튼(정리되면 삭제), 핀번호를 매번 입력해야 볼 수 있게.
  목적은 차후 이무기 생산을 줄이고 현재 이무기들과 종목별 대응을 참고하려고."
  · 처음엔 PIN 칸만 — 데이터는 PIN 맞을 때만 서버가 줌. 브라우저에 PIN 저장 안 함(새로 고침하면 다시 입력).
  · 종목 카드: 수량·평단·지금가·손익 · 누리 판정 · 아라 판정·대응 플랜 · 근거(💎·🧲·증권사·재료) · [정리](메모 남김) — 정리한 건 아래 '정리 기록'.
  · ⚡ 의견 갈림 = 누리·아라가 반대 방향(한쪽 '정리', 다른 쪽 '보유·재료').
뒷단 = intelligence/holdings_review.py · 대장 대시보드에만(손님 :5100엔 없음).
"""

HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>보유 점검</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8;--g:#4ade80;--r:#f87171;--y:#facc15;--b:#60a5fa;--o:#fb923c}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:18px;margin:6px 0 2px}.sub{color:var(--sub);font-size:12px;margin-bottom:8px;line-height:1.5}
 .gate{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px;max-width:360px}
 .gate input{width:100%;background:#0b0d14;color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:10px;font-size:18px;letter-spacing:4px;margin:8px 0}
 button{background:var(--b);color:#0b0d14;border:0;border-radius:8px;padding:8px 14px;font-size:14px;font-weight:700;cursor:pointer}
 button.ghost{background:transparent;color:var(--sub);border:1px solid var(--bd)}button.done{background:var(--r);color:#fff}
 .chips{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.chips button{background:var(--card);color:var(--sub);border:1px solid var(--bd);font-weight:400}
 .chips button.on{color:var(--tx);border-color:var(--tx);font-weight:700}
 .sum{font-size:13px;color:var(--sub);margin:6px 0}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;margin-bottom:10px}
 .card.split{border-color:var(--y)}
 .hd{display:flex;justify-content:space-between;gap:8px;align-items:baseline;flex-wrap:wrap}
 .nm{font-size:16px;font-weight:700}.cr{font-size:11px;color:var(--o);border:1px solid var(--o);border-radius:6px;padding:0 4px;margin-left:4px}
 .pl{font-weight:700}.up{color:var(--r)}.dn{color:var(--b)}.small{font-size:12px;color:var(--sub)}
 .row{margin-top:8px;font-size:13px;line-height:1.55}.who{display:inline-block;min-width:44px;font-weight:700}
 .tag{font-size:12px;border-radius:6px;padding:1px 6px;margin-right:4px;border:1px solid var(--bd)}
 .t-보유,.t-본전권{color:var(--g);border-color:var(--g)}.t-관찰{color:var(--y);border-color:var(--y)}
 .t-정리{color:var(--r);border-color:var(--r)}.t-반등{color:var(--o);border-color:var(--o)}.t-재료{color:var(--b);border-color:var(--b)}
 details{margin-top:8px}summary{cursor:pointer;color:var(--sub);font-size:12px}
 .ev{font-size:12px;color:var(--sub);line-height:1.6;margin-top:4px}.ev li{margin:2px 0}
 .split-badge{color:var(--y);font-size:12px;font-weight:700}
 .act{margin-top:10px;display:flex;justify-content:flex-end}
 .msg{margin:8px 0;font-size:14px}.bad{color:var(--r)}.ok{color:var(--g)}
 table{width:100%;border-collapse:collapse;font-size:12px}td{border-top:1px solid var(--bd);padding:5px 4px;vertical-align:top}
</style></head><body>
<h1>📋 보유 점검 <span class="small">— 대장 키움 보유 · 누리 + 아라 평가</span></h1>
<div class="sub">목적: <b>이무기 생산을 줄이고, 지금 이무기들의 종목별 대응을 참고</b>. 정리하면 이 목록에서 빠지고 아래 '정리 기록'에 남아요(나중에 교훈으로).
 PIN은 매번 입력(브라우저에 저장 안 함).</div>
<div id="gate" class="gate">🔒 대시보드 PIN<input id="pin" type="password" inputmode="numeric" autocomplete="off" autofocus>
 <button id="go">들어가기</button><div class="msg" id="gm"></div></div>
<div id="main" style="display:none">
 <div class="sum" id="sum"></div>
 <div class="chips" id="chips"></div>
 <div id="list"></div>
 <details id="donebox"><summary>🧹 정리 기록</summary><div id="dl"></div></details>
</div>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
let PIN='',DATA=null,F='all';
async function post(u,b){try{const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});return await r.json()}catch(e){return {ok:false,msg:'서버 연결 실패('+e+')'}}}
function cls(t){t=t||'';return t.includes('정리')&&t.includes('반등')?'t-반등':t.includes('정리')?'t-정리':t.includes('재료')?'t-재료':'t-'+t}
const fmt=n=>n==null?'-':Number(n).toLocaleString('ko-KR');
function card(it){
 const px=it.live||it.px, pct=it.avg&&px?(px/it.avg-1)*100:null, pnl=it.avg&&px?Math.round(it.qty*(px-it.avg)):null;
 const e=it.evidence||{};
 const ev=[];
 if(e.grade)ev.push(`💎 ${esc(e.grade)} ${esc(e.flags||'')} · ① ${e.gap_op==null?'-':Math.round(e.gap_op)+'%'} · ② ${e.gap_srim==null?'-':Math.round(e.gap_srim)+'%'} · ③ ${e.gap_cons==null?'-':Math.round(e.gap_cons)+'%'}${e.cons_src?' ('+esc(e.cons_src)+')':''}${e.grp?' · '+esc(e.grp):''}`);
 if(e.agree)ev.push(esc(e.agree));
 (e.good||[]).slice(0,3).forEach(x=>ev.push('✅ '+esc(x)));(e.warn||[]).slice(0,3).forEach(x=>ev.push('⚠️ '+esc(x)));
 if(e.flow)ev.push(esc(e.flow));
 (e.feats||[]).slice(0,2).forEach(f=>ev.push('📰 '+esc(f[0].slice(5))+' '+esc(f[1])));
 return `<div class="card${it.split?' split':''}" data-code="${esc(it.code)}">
 <div class="hd"><div><span class="nm">${esc(it.name)}</span>${it.credit?'<span class="cr">신용</span>':''}
  ${it.split?' <span class="split-badge">⚡ 의견 갈림</span>':''}</div>
  <div class="pl ${pct!=null&&pct>=0?'up':'dn'}">${pct==null?'-':(pct>=0?'+':'')+pct.toFixed(1)+'%'} <span class="small">${pnl==null?'':(pnl>=0?'+':'')+fmt(pnl)+'원'}</span></div></div>
 <div class="small">${fmt(it.qty)}주 · 평단 ${fmt(Math.round(it.avg))} → ${it.live?'지금 '+fmt(it.live):esc(it.base_date)+' '+fmt(it.px)}</div>
 <div class="row"><span class="who">누리</span><span class="tag ${cls(it.nuri_tag)}">${esc(it.nuri_tag)}</span>${esc(it.nuri)}</div>
 <div class="row"><span class="who">아라</span>${it.ara_tag?`<span class="tag ${cls(it.ara_tag)}">${esc(it.ara_tag)}</span>`:''}${esc(it.ara||'-')}</div>
 <details><summary>근거 보기</summary><ul class="ev">${ev.map(x=>'<li>'+x+'</li>').join('')}</ul></details>
 <div class="act"><button class="done" onclick="doneIt('${esc(it.code)}','${esc(it.name)}')">정리</button></div></div>`}
function side(t){t=t||'';return t.includes('정리')?-1:(t.includes('보유')||t.includes('본전권')||t.includes('재료'))?1:0}
function render(){
 const L=(DATA.items||[]).filter(it=>F==='all'||(F==='split'&&it.split)||(F==='cut'&&(side(it.nuri_tag)<0||side(it.ara_tag)<0))||
   (F==='keep'&&side(it.nuri_tag)>0&&side(it.ara_tag)>0)||(F==='credit'&&it.credit));
 L.sort((a,b)=>((a.live||a.px)/a.avg)-((b.live||b.px)/b.avg));
 $('list').innerHTML=L.map(card).join('')||'<div class="small">해당 종목 없음</div>';
 const all=DATA.items||[],cost=all.reduce((s,i)=>s+i.qty*i.avg,0),pl=all.reduce((s,i)=>s+i.qty*((i.live||i.px)-i.avg),0);
 $('sum').innerHTML=`${all.length}종목 · 매입 ${fmt(Math.round(cost/1e4))}만 · 평가손익 <b class="${pl>=0?'up':'dn'}">${fmt(Math.round(pl/1e4))}만(${(pl/cost*100).toFixed(1)}%)</b> · 신용 ${all.filter(i=>i.credit).length}종목 · ${DATA.live_at?'시세 '+esc(DATA.live_at):'기준가 '+esc(all[0]?.base_date||'')}`;
 const c=[['all','전체'],['split','⚡ 의견 갈림'],['cut','🔴 정리 쪽(누리·아라 중 하나라도)'],['keep','🟢 둘 다 들고 감'],['credit','신용만']];
 $('chips').innerHTML=c.map(([k,n])=>`<button class="${F===k?'on':''}" onclick="F='${k}';render()">${n} ${k==='all'?all.length:all.filter(it=>k==='split'?it.split:k==='cut'?(side(it.nuri_tag)<0||side(it.ara_tag)<0):k==='keep'?(side(it.nuri_tag)>0&&side(it.ara_tag)>0):it.credit).length}</button>`).join('');
 const D=DATA.done||[];
 $('dl').innerHTML=D.length?'<table>'+D.map(d=>`<tr><td><b>${esc(d.name)}</b><br><span class="small">${esc((d.done_at||'').replace('T',' ').slice(0,16))}</span></td><td>${esc(d.done_note||'')}<br><span class="small">누리 ${esc(d.nuri_tag)} · 아라 ${esc(d.ara_tag||'-')}</span></td><td><button class="ghost" onclick="undoIt('${esc(d.code)}')">되돌리기</button></td></tr>`).join('')+'</table>':'<div class="small">아직 없음</div>';
}
async function load(){const d=await post('api/holdings_review',{pin:PIN});
 if(!d.ok){$('gate').style.display='';$('main').style.display='none';$('gm').innerHTML='<span class="bad">'+esc(d.msg||'PIN이 틀렸어요')+'</span>';PIN='';return}
 DATA=d;$('gate').style.display='none';$('main').style.display='';render()}
$('go').onclick=()=>{PIN=$('pin').value.trim();$('pin').value='';if(!PIN){$('gm').innerHTML='<span class="bad">PIN을 넣어 주세요</span>';return}$('gm').textContent='확인 중…';load()};
$('pin').addEventListener('keydown',e=>{if(e.key==='Enter')$('go').click()});
async function doneIt(code,name){const note=prompt(name+' 정리 — 어떻게 정리했는지 메모(예: 5,000원 반등 때 상계 정리). 비워도 돼요.','');
 if(note===null)return;const d=await post('api/holdings_review/done',{pin:PIN,code,note});if(!d.ok){alert(d.msg||'실패');return}load()}
async function undoIt(code){if(!confirm('정리 기록을 되돌릴까요?'))return;const d=await post('api/holdings_review/undo',{pin:PIN,code});if(!d.ok){alert(d.msg||'실패');return}load()}
</script></body></html>
"""
