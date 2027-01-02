"""
kiwoom_care_view.py — 🛡️ KIWOOM CARE (리나 등록 + 보유 점검을 한 화면으로) (2026-12-17, 대장)
================================================================
대장: "보유하고 리나 등록 종목을 합쳐서 'KIWOOM CARE'로 — 열 때 무조건 핀번호 방식, 2단 화면으로 재편하고 1페이지나 2페이지로 볼 수
  있게. 내용들도 합쳐 두자." + 12-17 보충: "양쪽 종목이 같잖아 — 따로 떼지 말고 합쳐서. 한투에선 단타·등록 안 함(봇만 → 정확한 분석),
  대장이 개입하는 건 키움만 → 리나 등록 = 키움 종목뿐."
  · 종목 하나 = 카드 하나: 지금가·손익·추적 단계·매도선 + 누리 판정 + 아라 판정·대응 플랜 + 🧭 리나 판정 + 근거(접기)
    + ⚡단타 체크 + [전량 매도]/[해제만]/[🧹 정리]
  · 넓은 화면은 카드 2단(1~2페이지 스크롤), 폰은 1단. 위에 필터(의견 갈림·정리 쪽·들고 감·신용·⚡단타·매도선 근접)와 정렬.
  · 열 때마다 PIN(브라우저에 저장 안 함) — 데이터는 서버가 PIN 맞을 때만 줌(/api/care). 버튼도 그 PIN으로.
  · 키움 아닌 리나 등록(한투 봇 계좌 — 예: 데이봇 이무기 정리용)은 맨 아래 작은 칸으로 따로.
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
 h1{font-size:19px;margin:6px 0 2px;letter-spacing:.5px}.sub{color:var(--sub);font-size:13px;line-height:1.5}
 .gate{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px;max-width:360px;margin-top:10px}
 .gate input{width:100%;background:#0b0d14;color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:10px;font-size:18px;letter-spacing:4px;margin:8px 0}
 button{background:var(--b);color:#0b0d14;border:0;border-radius:8px;padding:8px 12px;font-size:14px;font-weight:700;cursor:pointer}
 button.ghost{background:transparent;color:var(--sub);border:1px solid var(--bd);font-weight:400}button.red{background:var(--r);color:#fff}
 .top{display:flex;flex-wrap:wrap;gap:10px;align-items:baseline;margin:8px 0}.big{font-size:20px;font-weight:700}
 .grid{display:block}@media (min-width:1000px){.grid{display:grid;grid-template-columns:1fr 1fr;gap:0 14px;align-items:start}}
 @media (min-width:1300px){.grid{grid-template-columns:1fr 1fr 1fr}}   /* ★ 12-31 대장: PC 3단 */
 .card.mini{opacity:.85}h2{font-size:14px}.evl{font-size:13px;color:var(--sub);line-height:1.6;margin:4px 0;padding-left:18px}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;margin-bottom:10px}
 .card.near{border-color:var(--y)}.card.split{border-color:var(--y)}
 .r1,.r2{display:flex;justify-content:space-between;gap:8px;align-items:baseline;flex-wrap:wrap}.r2{font-size:14px;color:var(--sub);margin-top:3px}
 .nm{font-size:16px;font-weight:700}.tg{font-size:12px;color:var(--sub);border:1px solid var(--bd);border-radius:6px;padding:0 4px;margin-left:4px}
 .oh{font-size:12px;border-radius:6px;padding:0 5px;margin-left:4px;border:1px solid;font-weight:700}.oh3{color:#f87171;border-color:#f87171}.oh2{color:#fb923c;border-color:#fb923c}.oh1{color:#facc15;border-color:#facc1588;font-weight:400}
 .cr{font-size:12px;color:var(--o);border:1px solid var(--o);border-radius:6px;padding:0 4px;margin-left:4px}
 .up{color:var(--r)}.dn{color:var(--b)}.rate{font-weight:700;font-size:16px}.small{font-size:13px;color:var(--sub)}
 .st{font-size:13px;color:var(--sub);margin-top:6px}.badge{color:var(--y);font-weight:700}
 .bar{height:5px;background:#0b0d14;border-radius:3px;margin-top:6px}.bar i{display:block;height:5px;background:var(--y);border-radius:3px}
 .ev1{font-size:13px;margin-top:6px;cursor:pointer}.danta{display:block;margin-top:8px;font-size:14px;color:var(--y)}.danta input{transform:scale(1.2);margin-right:6px}
 .btns{display:flex;gap:8px;margin-top:10px}.btns button{flex:1}
 .row{margin-top:8px;font-size:14px;line-height:1.55}.who{display:inline-block;min-width:44px;font-weight:700}
 .tag{font-size:13px;border-radius:6px;padding:1px 6px;margin-right:4px;border:1px solid var(--bd)}
 .t-보유,.t-본전권{color:var(--g);border-color:var(--g)}.t-관찰{color:var(--y);border-color:var(--y)}
 .t-정리{color:var(--r);border-color:var(--r)}.t-반등{color:var(--o);border-color:var(--o)}.t-재료{color:var(--b);border-color:var(--b)}
 details{margin-top:8px}summary{cursor:pointer;color:var(--sub);font-size:13px}.ev{font-size:13px;color:var(--sub);line-height:1.6}
 .chips{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.chips button{background:var(--card);color:var(--sub);border:1px solid var(--bd);font-weight:400;padding:6px 10px;font-size:14px}
 .chips button.on{color:var(--tx);border-color:var(--tx);font-weight:700}.split-badge{color:var(--y);font-size:13px;font-weight:700}
 table{width:100%;border-collapse:collapse;font-size:13px}td{border-top:1px solid var(--bd);padding:5px 4px;vertical-align:top}
 .msg{margin:8px 0;font-size:14px}.bad{color:var(--r)}
 .memo{margin-top:8px;font-size:14px;line-height:1.55;background:#0b0d14;border:1px solid var(--bd);border-radius:8px;padding:6px 8px;position:relative}
 .memo .mini-b{position:absolute;top:4px;right:4px;padding:2px 6px;font-size:13px}.memo.quiet{color:var(--sub);font-size:13px;cursor:pointer;border-style:dashed}
 .memo.empty{color:var(--y);cursor:pointer;border-color:var(--y);border-style:dashed}.memo.edit label{display:block;font-size:13px;color:var(--sub);margin-top:4px}
 .memo textarea{width:100%;box-sizing:border-box;background:var(--card);color:var(--tx);border:1px solid var(--bd);border-radius:6px;font-size:14px;padding:4px;margin-top:2px}
</style></head><body>
<h1>🛡️ KIWOOM CARE</h1>
<div class="sub">대장 키움 보유 = 리나 등록 — 종목마다 한 카드에 실시간(리나) + 평가·대응(누리·아라). 목적: 이무기 생산 줄이기 · 지금 이무기 대응. PIN은 열 때마다.</div>
<div id="gate" class="gate">🔒 대시보드 PIN<input id="pin" type="password" inputmode="numeric" autocomplete="off" autofocus>
 <button id="go">들어가기</button><div class="msg" id="gm"></div></div>
<div id="main" style="display:none">
 <div class="top"><span class="big" id="pnl"></span><span class="small" id="meta"></span></div>
 <div class="chips" id="chips"></div>
 <div class="chips" id="sorts"></div>
 <div class="grid" id="list"></div>
 <div id="other"></div>
 <details><summary>🧹 정리 기록</summary><div id="dl"></div></details>
</div>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const f=n=>n==null?'-':Math.round(n).toLocaleString('ko-KR');
const sp=(n,d=2)=>n==null?'-':(n>0?'+':'')+n.toFixed(d)+'%';
const c=n=>n==null?'':(n>0?'up':n<0?'dn':'');
const MODE={paper:'🧪 연습(주문 X)',live:'💰 실제 매도',off:'🔔 알림만'};
let PIN='',D=null,F='all',SO='near',CARDS=[],timer=null,EDIT=false;
async function post(u,b){try{const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});return await r.json()}catch(e){return {ok:false,msg:'서버 연결 실패('+e+')'}}}
function lock(m){PIN='';clearInterval(timer);$('main').style.display='none';$('gate').style.display='';$('gm').innerHTML='<span class="bad">'+esc(m||'PIN이 틀렸어요')+'</span>'}
async function load(){const d=await post('api/care',{pin:PIN});if(!d.ok){lock(d.msg);return}D=d;$('gate').style.display='none';$('main').style.display='';render()}
$('go').onclick=()=>{PIN=$('pin').value.trim();$('pin').value='';if(!PIN){$('gm').innerHTML='<span class="bad">PIN을 넣어 주세요</span>';return}
 $('gm').textContent='확인 중…';load().then(()=>{clearInterval(timer);timer=setInterval(()=>{if(PIN&&!EDIT&&!document.querySelector('details.ev[open]'))load()},15000)})};
$('pin').addEventListener('keydown',e=>{if(e.key==='Enter')$('go').click()});
function cls(t){t=t||'';return t.includes('정리')&&t.includes('반등')?'t-반등':t.includes('정리')?'t-정리':t.includes('재료')?'t-재료':'t-'+t}
function side(t){t=t||'';return t.includes('정리')?-1:(t.includes('보유')||t.includes('본전권')||t.includes('재료'))?1:0}
function evid(e){const ev=[];e=e||{};
 if(e.grade)ev.push(`💎 ${esc(e.grade)} ${esc(e.flags||'')} · ① ${e.gap_op==null?'-':Math.round(e.gap_op)+'%'} · ② ${e.gap_srim==null?'-':Math.round(e.gap_srim)+'%'} · ③ ${e.gap_cons==null?'-':Math.round(e.gap_cons)+'%'}${e.cons_src?' ('+esc(e.cons_src)+')':''}${e.grp?' · '+esc(e.grp):''}`);
 if(e.agree)ev.push(esc(e.agree));(e.good||[]).slice(0,3).forEach(x=>ev.push('✅ '+esc(x)));(e.warn||[]).slice(0,3).forEach(x=>ev.push('⚠️ '+esc(x)));
 if(e.flow)ev.push(esc(e.flow));(e.feats||[]).slice(0,2).forEach(x=>ev.push('📰 '+esc(x[0].slice(5))+' '+esc(x[1])));return ev}
// 리나 줄(키움) + 평가 줄을 종목코드로 한 카드로
function merge(){const rv={},out=[];D.review.forEach(r=>rv[r.code]=r);const seen={};
 D.lina.rows.forEach((x,i)=>{if(x.account!=='키움')return;seen[x.code]=1;out.push({x,i,r:rv[x.code]||null})});
 D.review.forEach(r=>{if(!seen[r.code])out.push({x:null,i:-1,r})});
 out.forEach(o=>{const x=o.x,r=o.r;o.code=(x||r).code;o.name=(x||r).name;o.rate=x&&x.rate!=null?x.rate:(r&&r.avg&&r.px?(r.px/r.avg-1)*100:null);
  o.split=!!(r&&r.split);o.cut=!!(r&&(side(r.nuri_tag)<0||side(r.ara_tag)<0));o.keep=!!(r&&side(r.nuri_tag)>0&&side(r.ara_tag)>0);
  o.credit=!!(r&&r.credit);o.danta=!!(x&&x.danta);o.near=!!(x&&x.near);o.oh=(x&&x.overheat)||null;o.note=(x&&x.note)||null;
  o.nonote=!!(x&&!o.note&&x.reg_at&&(Date.now()-new Date(x.reg_at.slice(0,10)+'T00:00:00'))/864e5<=3)});return out}
const FL=[['all','전체',o=>1],['oh','🔥 과열',o=>o.oh&&o.oh.stage>=2],['nonote','📝 메모 없음',o=>o.nonote],['split','⚡ 의견 갈림',o=>o.split],['cut','🔴 정리 쪽',o=>o.cut],['keep','🟢 둘 다 들고 감',o=>o.keep],['credit','신용',o=>o.credit],['danta','⚡단타 체크',o=>o.danta],['near','⚠️ 매도선 근접',o=>o.near]];
const SL=[['near','근접·수익 순',(a,b)=>(b.near-a.near)||((b.rate??-999)-(a.rate??-999))],['low','손실 큰 순',(a,b)=>(a.rate??999)-(b.rate??999)],['name','이름순',(a,b)=>a.name.localeCompare(b.name,'ko')]];
function card(o,k){const x=o.x,r=o.r;
 const price=x?x.price:(r&&r.px),qty=x&&x.qty?x.qty:(r&&r.qty),avg=x?x.entry:(r&&r.avg);
 const pnl=x&&x.pnl!=null?x.pnl:(qty&&avg&&price?qty*(price-avg):null);
 const w=x&&x.gap!=null?Math.max(0,Math.min(100,100-x.gap*20)):0,ev=r?evid(r.evidence):[];
 return `<div class="card${o.near?' near':o.split?' split':''}" id="c-${esc(o.code)}">
  <div class="r1"><div><span class="nm">${esc(o.name)}</span>${o.credit?'<span class="cr">신용</span>':''}${o.split?' <span class="split-badge">⚡ 의견 갈림</span>':''}${o.oh&&o.oh.stage>=2?` <span class="oh oh${o.oh.stage}" title="${esc(o.oh.why)} (${esc(o.oh.date)} 종가)">${o.oh.stage>=3?'🔴':'🟠'} 과열 ${o.oh.stage}단계</span>`:(o.oh&&o.oh.stage==1?` <span class="oh oh1" title="${esc(o.oh.why)}">🟡 주의</span>`:'')}</div><div class="rate ${c(o.rate)}">${sp(o.rate)}</div></div>
  <div class="r2"><span>${f(price)}원${x&&x.chg!=null?` <span class="${c(x.chg)}">(오늘 ${sp(x.chg)})</span>`:''}</span><span class="${c(pnl)}">${pnl==null?'-':(pnl>0?'+':'')+f(pnl)+'원'}</span></div>
  <div class="r2"><span>평단 ${f(avg)} · ${qty||'-'}주</span><span>${x?'등록 '+esc(x.registered):'<span class="bad">리나 미등록</span>'}</span></div>
  ${x?`<div class="st">${x.near?'<span class="badge">⚠️ 매도선 근접 </span>':''}${esc(x.status)}</div>${x.stage>0&&x.gap!=null?`<div class="bar"><i style="width:${w}%"></i></div>`:''}`:''}
  ${r?`<div class="row"><span class="who">누리</span><span class="tag ${cls(r.nuri_tag)}">${esc(r.nuri_tag)}</span>${esc(r.nuri)}</div>
  <div class="row"><span class="who">아라</span>${r.ara_tag?`<span class="tag ${cls(r.ara_tag)}">${esc(r.ara_tag)}</span>`:''}${esc(r.ara||'-')}</div>`:'<div class="row small">평가 없음(새 종목 — 다음 분석 때 들어가요)</div>'}
  ${x&&x.style?`<div class="row"><span class="who">리나</span>🧭 <b>${esc(x.style)}</b>${x.style_why?' — '+esc(x.style_why):''}</div>`:''}
  ${x?noteBox(o):''}
  ${ev.length?`<details class="ev"><summary>근거 보기${r?' · 분석 '+esc(r.base_date):''}</summary><ul class="evl">${ev.map(t=>'<li>'+t+'</li>').join('')}</ul></details>`:''}
  ${x?`<label class="danta"><input type="checkbox" ${x.danta?'checked':''} onchange="danta(${o.i},this)"> ⚡단타 — 평단 -8%${x.cut_line?' ('+f(x.cut_line)+'원)':''} 아래 2분이면 리나가 전량 손절</label>`:''}
  <div class="btns">${x?`<button class="red" onclick="act(${o.i},'sell')">전량 매도</button><button class="ghost" onclick="act(${o.i},'release')">해제만</button>`:''}${r?`<button class="ghost" onclick="doneIt('${esc(o.code)}','${esc(o.name)}')">🧹 정리</button>`:''}</div></div>`}
// ★ 2027-01-02 📝 매수 메모 — 대장이 적는 왜 샀나·어디까지 보나·나갈 조건(판 뒤에도 남음 → 나중에 이유별 성적)
function noteBox(o){const n=o.note,i=o.i;
 const view=n?`<div class="memo">${n.why?`<div>📝 <b>왜</b> ${esc(n.why)}</div>`:''}${n.target?`<div>🎯 <b>어디까지</b> ${esc(n.target)}</div>`:''}${n.exit?`<div>🚪 <b>나갈 때</b> ${esc(n.exit)}</div>`:''}<button class="ghost mini-b" onclick="noteEdit(${i})">✏️</button></div>`
  :`<div class="memo ${o.nonote?'empty':'quiet'}" onclick="noteEdit(${i})">${o.nonote?'📝 메모 없음 — 산 이유·어디까지 볼지 적어 두세요 ✏️':'✏️ 매수 메모 적기'}</div>`;
 return `<div id="nb-${i}">${view}</div>`}
function noteEdit(i){const x=D.lina.rows[i],n=x.note||{};EDIT=true;
 $('nb-'+i).innerHTML=`<div class="memo edit"><label>📝 왜 샀나<textarea id="nw-${i}" rows="2" placeholder="예: 원전 순환 2등주 · 대장주 먼저 감 · 잔량비 3배">${esc(n.why||'')}</textarea></label>
 <label>🎯 어디까지 보나<textarea id="nt-${i}" rows="2" placeholder="예: +8~10% 또는 실적 발표 전까지">${esc(n.target||'')}</textarea></label>
 <label>🚪 나갈 조건(선택)<textarea id="ne-${i}" rows="2" placeholder="예: 대장주 꺾이면 · 어떤 가격 깨지면">${esc(n.exit||'')}</textarea></label>
 <div class="btns"><button onclick="noteSave(${i})">저장</button><button class="ghost" onclick="EDIT=false;render()">취소</button></div></div>`;$('nw-'+i).focus()}
async function noteSave(i){const x=D.lina.rows[i];
 const d=await post('api/care/note',{pin:PIN,code:x.code,reg_at:x.reg_at,name:x.name,why:$('nw-'+i).value,target:$('nt-'+i).value,exit:$('ne-'+i).value});
 if(d.pin===false){lock();return}if(!d.ok){alert(d.msg||'저장 실패');return}EDIT=false;load()}
function render(){
 const S=D.lina.summary;CARDS=merge();
 $('pnl').innerHTML=`<span class="${c(S.pnl)}">${(S.pnl>0?'+':'')+f(S.pnl)}원 (${sp(S.rate)})</span>`;
 $('meta').textContent=`${CARDS.length}종목 · ${MODE[S.mode]||S.mode} · ${D.lina.at} 기준 · 15초마다`;
 $('chips').innerHTML=FL.map(([k,n,fn])=>`<button class="${F===k?'on':''}" onclick="F='${k}';render()">${n} ${CARDS.filter(fn).length}</button>`).join('');
 $('sorts').innerHTML='<span class="small" style="align-self:center">정렬</span>'+SL.map(([k,n])=>`<button class="${SO===k?'on':''}" onclick="SO='${k}';render()">${n}</button>`).join('');
 const fn=FL.find(a=>a[0]===F)[2],so=SL.find(a=>a[0]===SO)[2];
 $('list').innerHTML=CARDS.filter(fn).sort(so).map(card).join('')||'<div class="small">해당 종목 없음</div>';
 const O=D.lina.rows.map((x,i)=>[x,i]).filter(([x])=>x.account!=='키움');
 $('other').innerHTML=O.length?'<h2 class="small" style="margin-top:14px">한투 봇 계좌 리나 등록(대장 개입 X — 정리용)</h2>'+O.map(([x,i])=>`<div class="card mini"><div class="r1"><div><span class="nm">${esc(x.name)}</span><span class="tg">${esc(x.account)}</span></div><div class="rate ${c(x.rate)}">${sp(x.rate)}</div></div><div class="r2"><span>${f(x.price)}원 · 평단 ${f(x.entry)} · ${x.qty||'-'}주</span><span class="${c(x.pnl)}">${x.pnl==null?'':(x.pnl>0?'+':'')+f(x.pnl)+'원'}</span></div><div class="st">${esc(x.status)}</div><div class="btns"><button class="red" onclick="act(${i},'sell')">전량 매도</button><button class="ghost" onclick="act(${i},'release')">해제만</button></div></div>`).join(''):'';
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
async function doneIt(code,name){const note=prompt(name+' 평가 정리 — 어떻게 정리했는지 메모(예: 5,000원 반등 때 상계 정리). 비워도 돼요.\\n(평가 칸만 빠지고 리나 등록은 그대로예요)','');
 if(note===null)return;const d=await post('api/holdings_review/done',{pin:PIN,code,note});if(!d.ok){alert(d.msg||'실패');return}load()}
async function undoIt(code){if(!confirm('정리 기록을 되돌릴까요?'))return;const d=await post('api/holdings_review/undo',{pin:PIN,code});if(!d.ok){alert(d.msg||'실패');return}load()}
</script></body></html>
"""
