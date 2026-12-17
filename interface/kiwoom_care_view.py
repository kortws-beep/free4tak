"""
kiwoom_care_view.py — 🛡️ KIWOOM CARE (리나 등록 + 보유 점검을 한 화면으로) (2026-12-17, 대장)
================================================================
대장: "보유하고 리나 등록 종목을 합쳐서 'KIWOOM CARE'로 — 열 때 무조건 핀번호 방식, 2단 화면으로 재편하고 1페이지나 2페이지로 볼 수
  있게. 내용들도 합쳐 두자."
  · 열 때마다 PIN(브라우저에 저장 안 함) — 데이터는 서버가 PIN 맞을 때만 줌(/api/care). 버튼(매도·해제·⚡단타·정리)도 그 PIN으로.
  · ① 실시간 관리(리나): 지금가·손익·추적 단계·매도선·🧭 리나 판정·⚡단타 체크·[전량 매도]/[해제만] + 평가 한 줄(누리·아라·의견 갈림)
  · ② 평가·대응(보유 점검): 누리 판정 · 아라 판정·대응 플랜 · 근거(💎·🧲·증권사·재료) · [정리](메모) · 🧹 정리 기록
  · 넓은 화면은 ①·② 나란히(2단), 폰은 위 탭으로 1페이지/2페이지.
뒷단 = lina_watch_view.build/act · holdings_review · 대장 대시보드에만(손님 :5100엔 없음).
"""

HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#0f1117"><title>KIWOOM CARE</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8;--g:#4ade80;--r:#f87171;--y:#facc15;--b:#60a5fa;--o:#fb923c}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:19px;margin:6px 0 2px;letter-spacing:.5px}.sub{color:var(--sub);font-size:12px;line-height:1.5}
 .gate{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px;max-width:360px;margin-top:10px}
 .gate input{width:100%;background:#0b0d14;color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:10px;font-size:18px;letter-spacing:4px;margin:8px 0}
 button{background:var(--b);color:#0b0d14;border:0;border-radius:8px;padding:8px 12px;font-size:14px;font-weight:700;cursor:pointer}
 button.ghost{background:transparent;color:var(--sub);border:1px solid var(--bd);font-weight:400}button.red{background:var(--r);color:#fff}
 .top{display:flex;flex-wrap:wrap;gap:10px;align-items:baseline;margin:8px 0}.big{font-size:20px;font-weight:700}
 .tabs{display:flex;gap:6px;margin:8px 0}.tabs button{flex:1;background:var(--card);color:var(--sub);border:1px solid var(--bd);font-weight:400}
 .tabs button.on{color:var(--tx);border-color:var(--tx);font-weight:700}
 .cols{display:block}.pane h2{font-size:15px;margin:6px 0}
 @media (min-width:1100px){.tabs{display:none}.cols{display:grid;grid-template-columns:1fr 1fr;gap:14px}.pane{display:block!important}}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;margin-bottom:10px}
 .card.near{border-color:var(--y)}.card.split{border-color:var(--y)}
 .r1,.r2{display:flex;justify-content:space-between;gap:8px;align-items:baseline;flex-wrap:wrap}.r2{font-size:13px;color:var(--sub);margin-top:3px}
 .nm{font-size:16px;font-weight:700}.tg{font-size:11px;color:var(--sub);border:1px solid var(--bd);border-radius:6px;padding:0 4px;margin-left:4px}
 .cr{font-size:11px;color:var(--o);border:1px solid var(--o);border-radius:6px;padding:0 4px;margin-left:4px}
 .up{color:var(--r)}.dn{color:var(--b)}.rate{font-weight:700;font-size:16px}.small{font-size:12px;color:var(--sub)}
 .st{font-size:12px;color:var(--sub);margin-top:6px}.badge{color:var(--y);font-weight:700}
 .bar{height:5px;background:#0b0d14;border-radius:3px;margin-top:6px}.bar i{display:block;height:5px;background:var(--y);border-radius:3px}
 .ev1{font-size:12px;margin-top:6px;cursor:pointer}.danta{display:block;margin-top:8px;font-size:13px;color:var(--y)}.danta input{transform:scale(1.2);margin-right:6px}
 .btns{display:flex;gap:8px;margin-top:10px}.btns button{flex:1}
 .row{margin-top:8px;font-size:13px;line-height:1.55}.who{display:inline-block;min-width:44px;font-weight:700}
 .tag{font-size:12px;border-radius:6px;padding:1px 6px;margin-right:4px;border:1px solid var(--bd)}
 .t-보유,.t-본전권{color:var(--g);border-color:var(--g)}.t-관찰{color:var(--y);border-color:var(--y)}
 .t-정리{color:var(--r);border-color:var(--r)}.t-반등{color:var(--o);border-color:var(--o)}.t-재료{color:var(--b);border-color:var(--b)}
 details{margin-top:8px}summary{cursor:pointer;color:var(--sub);font-size:12px}.ev{font-size:12px;color:var(--sub);line-height:1.6}
 .chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.chips button{background:var(--card);color:var(--sub);border:1px solid var(--bd);font-weight:400;padding:6px 10px;font-size:13px}
 .chips button.on{color:var(--tx);border-color:var(--tx);font-weight:700}.split-badge{color:var(--y);font-size:12px;font-weight:700}
 table{width:100%;border-collapse:collapse;font-size:12px}td{border-top:1px solid var(--bd);padding:5px 4px;vertical-align:top}
 .msg{margin:8px 0;font-size:14px}.bad{color:var(--r)}
</style></head><body>
<h1>🛡️ KIWOOM CARE</h1>
<div class="sub">대장 키움 보유·리나 등록 한 화면 — ① 실시간 관리(리나) · ② 평가·대응(누리+아라). 목적: 이무기 생산 줄이기 · 지금 이무기 대응. PIN은 열 때마다.</div>
<div id="gate" class="gate">🔒 대시보드 PIN<input id="pin" type="password" inputmode="numeric" autocomplete="off" autofocus>
 <button id="go">들어가기</button><div class="msg" id="gm"></div></div>
<div id="main" style="display:none">
 <div class="top"><span class="big" id="pnl"></span><span class="small" id="meta"></span></div>
 <div class="tabs"><button data-p="1" class="on">① 실시간 관리</button><button data-p="2">② 평가·대응</button></div>
 <div class="cols">
  <div class="pane" id="p1"><h2>① 실시간 관리 <span class="small" id="at"></span></h2><div id="l1"></div></div>
  <div class="pane" id="p2" style="display:none"><h2>② 평가·대응 <span class="small">누리 + 아라</span></h2>
   <div class="chips" id="chips"></div><div id="l2"></div>
   <details><summary>🧹 정리 기록</summary><div id="dl"></div></details></div>
 </div>
</div>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const f=n=>n==null?'-':Math.round(n).toLocaleString('ko-KR');
const sp=(n,d=2)=>n==null?'-':(n>0?'+':'')+n.toFixed(d)+'%';
const c=n=>n==null?'':(n>0?'up':n<0?'dn':'');
const MODE={paper:'🧪 연습(주문 X)',live:'💰 실제 매도',off:'🔔 알림만'};
let PIN='',D=null,F='all',timer=null;
async function post(u,b){try{const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});return await r.json()}catch(e){return {ok:false,msg:'서버 연결 실패('+e+')'}}}
function lock(m){PIN='';clearInterval(timer);$('main').style.display='none';$('gate').style.display='';$('gm').innerHTML='<span class="bad">'+esc(m||'PIN이 틀렸어요')+'</span>'}
async function load(){const d=await post('api/care',{pin:PIN});if(!d.ok){lock(d.msg);return}D=d;$('gate').style.display='none';$('main').style.display='';render()}
$('go').onclick=()=>{PIN=$('pin').value.trim();$('pin').value='';if(!PIN){$('gm').innerHTML='<span class="bad">PIN을 넣어 주세요</span>';return}
 $('gm').textContent='확인 중…';load().then(()=>{clearInterval(timer);timer=setInterval(()=>{if(PIN)load()},15000)})};
$('pin').addEventListener('keydown',e=>{if(e.key==='Enter')$('go').click()});
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));
 $('p1').style.display=b.dataset.p==='1'?'':'none';$('p2').style.display=b.dataset.p==='2'?'':'none'});
function cls(t){t=t||'';return t.includes('정리')&&t.includes('반등')?'t-반등':t.includes('정리')?'t-정리':t.includes('재료')?'t-재료':'t-'+t}
function side(t){t=t||'';return t.includes('정리')?-1:(t.includes('보유')||t.includes('본전권')||t.includes('재료'))?1:0}
function goEval(code){document.querySelectorAll('.tabs button')[1].click();const el=document.getElementById('ev-'+code);if(el){el.scrollIntoView({behavior:'smooth'});el.style.outline='2px solid #facc15';setTimeout(()=>el.style.outline='',1500)}}
function liveCard(x,i){
 const w=x.gap==null?0:Math.max(0,Math.min(100,100-x.gap*20)),rv=x.review;
 return `<div class="card ${x.near?'near':''}">
  <div class="r1"><div><span class="nm">${esc(x.name)}</span><span class="tg">${esc(x.account)}</span>${rv&&rv.credit?'<span class="cr">신용</span>':''}</div><div class="rate ${c(x.rate)}">${sp(x.rate)}</div></div>
  <div class="r2"><span>${f(x.price)}원 <span class="${c(x.chg)}">(오늘 ${sp(x.chg)})</span></span><span class="${c(x.pnl)}">${x.pnl==null?'수량 없음':(x.pnl>0?'+':'')+f(x.pnl)+'원'}</span></div>
  <div class="r2"><span>평단 ${f(x.entry)} · ${x.qty||'-'}주</span><span>등록 ${esc(x.registered)}</span></div>
  <div class="st">${x.near?'<span class="badge">⚠️ 매도선 근접 </span>':''}${esc(x.status)}</div>
  ${x.stage>0&&x.gap!=null?`<div class="bar"><i style="width:${w}%"></i></div>`:''}
  ${rv?`<div class="ev1" onclick="goEval('${esc(x.code)}')">📋 누리 <span class="tag ${cls(rv.nuri_tag)}">${esc(rv.nuri_tag)}</span> 아라 ${rv.ara_tag?`<span class="tag ${cls(rv.ara_tag)}">${esc(rv.ara_tag)}</span>`:'-'}${rv.split?' <span class="split-badge">⚡ 의견 갈림</span>':''} <span class="small">→ 평가 보기</span></div>`:''}
  ${x.style?`<div class="small" style="margin-top:6px">🧭 리나 판정: <b>${esc(x.style)}</b>${x.style_why?' — '+esc(x.style_why):''}</div>`:''}
  <label class="danta"><input type="checkbox" ${x.danta?'checked':''} onchange="danta(${i},this)"> ⚡단타 — 평단 -8%${x.cut_line?' ('+f(x.cut_line)+'원)':''} 아래 2분이면 리나가 전량 손절</label>
  <div class="btns"><button class="red" onclick="act(${i},'sell')">전량 매도</button><button class="ghost" onclick="act(${i},'release')">해제만</button></div></div>`}
function evalCard(it){
 const e=it.evidence||{},ev=[],px=it.live||it.px,pct=it.avg&&px?(px/it.avg-1)*100:null,pnl=it.avg&&px?Math.round(it.qty*(px-it.avg)):null;
 if(e.grade)ev.push(`💎 ${esc(e.grade)} ${esc(e.flags||'')} · ① ${e.gap_op==null?'-':Math.round(e.gap_op)+'%'} · ② ${e.gap_srim==null?'-':Math.round(e.gap_srim)+'%'} · ③ ${e.gap_cons==null?'-':Math.round(e.gap_cons)+'%'}${e.cons_src?' ('+esc(e.cons_src)+')':''}${e.grp?' · '+esc(e.grp):''}`);
 if(e.agree)ev.push(esc(e.agree));(e.good||[]).slice(0,3).forEach(x=>ev.push('✅ '+esc(x)));(e.warn||[]).slice(0,3).forEach(x=>ev.push('⚠️ '+esc(x)));
 if(e.flow)ev.push(esc(e.flow));(e.feats||[]).slice(0,2).forEach(x=>ev.push('📰 '+esc(x[0].slice(5))+' '+esc(x[1])));
 return `<div class="card${it.split?' split':''}" id="ev-${esc(it.code)}">
  <div class="r1"><div><span class="nm">${esc(it.name)}</span>${it.credit?'<span class="cr">신용</span>':''}${it.split?' <span class="split-badge">⚡ 의견 갈림</span>':''}</div>
   <div class="rate ${c(pct)}">${pct==null?'-':sp(pct,1)} <span class="small">${pnl==null?'':(pnl>=0?'+':'')+f(pnl)+'원'}</span></div></div>
  <div class="r2"><span>${f(it.qty)}주 · 평단 ${f(it.avg)} → ${f(px)}</span><span class="small">분석 ${esc(it.base_date)}</span></div>
  <div class="row"><span class="who">누리</span><span class="tag ${cls(it.nuri_tag)}">${esc(it.nuri_tag)}</span>${esc(it.nuri)}</div>
  <div class="row"><span class="who">아라</span>${it.ara_tag?`<span class="tag ${cls(it.ara_tag)}">${esc(it.ara_tag)}</span>`:''}${esc(it.ara||'-')}</div>
  <details><summary>근거 보기</summary><ul class="ev">${ev.map(x=>'<li>'+x+'</li>').join('')}</ul></details>
  <div class="btns"><button class="ghost" onclick="doneIt('${esc(it.code)}','${esc(it.name)}')">🧹 정리(평가 목록에서 빼기)</button></div></div>`}
function render(){
 const S=D.lina.summary,R=D.lina.rows;
 $('pnl').innerHTML=`<span class="${c(S.pnl)}">${(S.pnl>0?'+':'')+f(S.pnl)}원 (${sp(S.rate)})</span>`;
 $('meta').textContent=`${S.count}종목 · ${MODE[S.mode]||S.mode}${S.near?' · ⚠️ 매도선 근접 '+S.near:''} · 평가 ${D.review.length}종목(의견 갈림 ${D.review.filter(x=>x.split).length})`;
 $('at').textContent=D.lina.at+' 기준 · 15초마다';
 $('l1').innerHTML=R.map(liveCard).join('')||'<div class="card">등록된 종목이 없어요</div>';
 const all=D.review,live={};R.forEach(x=>{if(x.price)live[x.code]=x.price});all.forEach(it=>{if(live[it.code])it.live=live[it.code]});
 const L=all.filter(it=>F==='all'||(F==='split'&&it.split)||(F==='cut'&&(side(it.nuri_tag)<0||side(it.ara_tag)<0))||(F==='keep'&&side(it.nuri_tag)>0&&side(it.ara_tag)>0)||(F==='credit'&&it.credit));
 L.sort((a,b)=>((a.live||a.px)/a.avg)-((b.live||b.px)/b.avg));
 const cnt=k=>all.filter(it=>k==='split'?it.split:k==='cut'?(side(it.nuri_tag)<0||side(it.ara_tag)<0):k==='keep'?(side(it.nuri_tag)>0&&side(it.ara_tag)>0):it.credit).length;
 $('chips').innerHTML=[['all','전체'],['split','⚡ 의견 갈림'],['cut','🔴 정리 쪽'],['keep','🟢 둘 다 들고 감'],['credit','신용']].map(([k,n])=>`<button class="${F===k?'on':''}" onclick="F='${k}';render()">${n} ${k==='all'?all.length:cnt(k)}</button>`).join('');
 $('l2').innerHTML=L.map(evalCard).join('')||'<div class="small">해당 종목 없음</div>';
 const DN=D.done||[];
 $('dl').innerHTML=DN.length?'<table>'+DN.map(d=>`<tr><td><b>${esc(d.name)}</b><br><span class="small">${esc((d.done_at||'').replace('T',' ').slice(0,16))}</span></td><td>${esc(d.done_note||'')}<br><span class="small">누리 ${esc(d.nuri_tag)} · 아라 ${esc(d.ara_tag||'-')}</span></td><td><button class="ghost" onclick="undoIt('${esc(d.code)}')">되돌리기</button></td></tr>`).join('')+'</table>':'<div class="small">아직 없음</div>';
}
async function act(i,action){const x=D.lina.rows[i];
 const amt=x.qty&&x.price?' (약 '+f(x.qty*x.price)+'원, '+sp(x.rate)+')':'';
 if(!confirm(action==='sell'?`${x.name} ${x.qty||'?'}주 시장가 전량 매도할까요?${amt}\\n접수되면 리나 등록도 해제돼요.`:`${x.name} 리나 등록만 해제할까요? (매도 주문 안 나가요)`))return;
 const d=await post('api/lina/act',{key:x.key,action,pin:PIN});if(d.pin===false){lock();return}alert((d.ok?'✅ ':'⚠️ ')+d.msg);load()}
async function danta(i,el){const x=D.lina.rows[i],on=el.checked;
 if(!confirm(on?`${x.name} ⚡단타 체크 — 평단 -8%${x.cut_line?'('+f(x.cut_line)+'원)':''} 아래로 2분 이어지면 리나가 전량 손절해요. 체크할까요?`:`${x.name} ⚡단타 해제 — 자동 손절을 끌까요?`)){el.checked=!on;return}
 const d=await post('api/lina/act',{key:x.key,action:on?'danta_on':'danta_off',pin:PIN});if(d.pin===false){lock();return}
 if(!d.ok)el.checked=!on;alert((d.ok?'✅ ':'⚠️ ')+d.msg);load()}
async function doneIt(code,name){const note=prompt(name+' 정리 — 어떻게 정리했는지 메모(예: 5,000원 반등 때 상계 정리). 비워도 돼요.','');
 if(note===null)return;const d=await post('api/holdings_review/done',{pin:PIN,code,note});if(!d.ok){alert(d.msg||'실패');return}load()}
async function undoIt(code){if(!confirm('정리 기록을 되돌릴까요?'))return;const d=await post('api/holdings_review/undo',{pin:PIN,code});if(!d.ok){alert(d.msg||'실패');return}load()}
</script></body></html>
"""
