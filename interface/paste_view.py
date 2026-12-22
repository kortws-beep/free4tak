"""
paste_view.py — 대시보드 '📥 붙여넣기' 화면 (2026-12-15, 대장)
================================================================
대장: "세이브 마감 자료하고 특징주 자료를 대시보드에 붙여 넣을 공간 — 내가 바로 거기로 붙여 넣으면 되잖아"
  ① 인포스탁 특징주(키움 [0700]) → 미리보기 표 → 저장(특징주 장부)
     ★ 12-16 한투 HTS가 저장한 HTML 파일을 끌어다 놓기(여러 개 한 번에) → 글로 풀어 같은 미리보기 (출처 '한투')
  ② 세이브티커 마감 리포트 → 날짜 자동(본문 → 없으면 어젯밤 미국 장) → ~/다운로드/YYYYMMDD마감.txt
저장은 대시보드 PIN(브라우저가 기억). 대장 대시보드에만 있음 — 손님 화면(:5100)엔 없음.
뒷단 = intelligence/paste_ingest.py
"""

HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>붙여넣기</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8;--g:#4ade80;--r:#f87171;--y:#facc15;--b:#60a5fa}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:18px;margin:6px 0 2px}.sub{color:var(--sub);font-size:12px;margin-bottom:8px;line-height:1.5}
 .tabs{display:flex;gap:6px;margin:6px 0 10px}.tabs button{flex:1;background:var(--card);color:var(--sub);border:1px solid var(--bd);border-radius:10px;padding:9px 4px;font-size:14px}
 .tabs button.on{color:var(--tx);border-color:var(--tx);font-weight:700}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;margin-bottom:10px}
 textarea{width:100%;min-height:220px;background:#0b0d14;color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:10px;font-size:14px;line-height:1.45}
 .bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:8px;font-size:13px;color:var(--sub)}
 .bar input{background:#0b0d14;color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:7px 8px;font-size:14px}
 .bar input[type=date]{min-width:150px}.bar input.pin{width:90px}
 button.go{background:var(--b);color:#0b0d14;border:0;border-radius:8px;padding:9px 16px;font-size:15px;font-weight:700}
 button.sv{background:var(--g)}button.ow{background:var(--y)}button:disabled{opacity:.35}
 .msg{margin-top:8px;font-size:14px;line-height:1.5}.ok{color:var(--g)}.bad{color:var(--r)}
 table{width:100%;border-collapse:collapse;font-size:13px;margin-top:8px}td{border-top:1px solid var(--bd);padding:6px 4px;vertical-align:top}
 td.n{white-space:nowrap;font-weight:700}td.c{color:var(--sub);white-space:nowrap}.lb{color:var(--y);font-size:12px;font-weight:700;padding-top:10px}
 .dup{color:var(--sub);text-decoration:line-through}
 .drop{display:block;border:2px dashed var(--bd);border-radius:10px;padding:12px;margin-bottom:8px;text-align:center;color:var(--sub);font-size:13px;cursor:pointer}
 .drop.on{border-color:var(--b);color:var(--tx)}.drop input{display:none}.drop b{color:var(--b)}
 .ff{font-size:12px;color:var(--y);margin-bottom:6px}
</style></head><body>
<h1>📥 붙여넣기</h1>
<div class="sub">장 끝나고 2분 — 키움 [0700] 인포스탁 특징주(또는 한투 HTS에서 저장한 HTML 파일), 세이브티커 마감 리포트를 여기에 붙여 넣으면 장부·날씨판이 읽는 자리에 저장돼요. 저장은 대시보드 PIN(한 번 넣으면 이 기기가 기억).</div>
<div class="tabs"><button data-t="f" class="on">📒 특징주(인포스탁)</button><button data-t="c">🌙 세이브 마감 리포트</button></div>

<div id="p-f" class="card">
 <label class="drop" id="dz"><input type="file" id="fi" accept=".html,.htm" multiple>📂 <b>한투 HTML 파일</b>을 여기로 끌어다 놓거나 눌러서 고르기 (여러 개 한 번에 OK)</label>
 <div class="ff" id="ff"></div>
 <textarea id="tf" placeholder="키움 [0700] 종합시황뉴스 → '오전장 특징주★(코스피)'… 본문을 열어 통째로 복사해 붙여 넣기 (4개를 이어 붙여도 돼요)"></textarea>
 <div class="bar">장 날짜 <input type="date" id="df"> <button class="go" id="bf">미리보기</button>
  <input class="pin" type="password" id="pf" placeholder="PIN" inputmode="numeric"> <button class="go sv" id="sf">저장</button></div>
 <div class="msg" id="mf"></div><div id="tbl"></div>
</div>

<div id="p-c" class="card" style="display:none">
 <textarea id="tc" placeholder="세이브티커 'SAVE 마감 리포트 | 26년 12월 14일 (월) - 텍스트' 본문을 통째로 붙여 넣기"></textarea>
 <div class="bar">미국 장 날짜 <input type="date" id="dc"> <button class="go" id="bc">날짜 확인</button>
  <input class="pin" type="password" id="pc" placeholder="PIN" inputmode="numeric"> <button class="go sv" id="sc">저장</button>
  <button class="go ow" id="oc" style="display:none">덮어쓰기</button></div>
 <div class="msg" id="mc"></div>
</div>

<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function store(k,v){try{if(v===undefined)return localStorage.getItem(k)||'';localStorage.setItem(k,v)}catch(e){return ''}}
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tabs button').forEach(x=>x.classList.toggle('on',x===b));
 $('p-f').style.display=b.dataset.t==='f'?'':'none';$('p-c').style.display=b.dataset.t==='c'?'':'none';store('paste_tab',b.dataset.t)});
if(store('paste_tab')==='c')document.querySelector('.tabs button[data-t=c]').click();
$('pf').value=$('pc').value=store('dash_pin');
const today=new Date(Date.now()+9*3600e3).toISOString().slice(0,10);$('df').value=today;
async function post(u,b){try{const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});return await r.json()}catch(e){return {ok:false,error:'서버 연결 실패 — 잠시 뒤 다시('+e+')',rows:[],dup:0,exists:[],chars:0}}}
// ① 특징주
let tF=null,tC=null,via='키움',groups=null;   // groups = 한투 파일을 날짜별로 묶은 것 [{date,text,names}] (파일마다 자기 날짜로 저장)
$('tf').oninput=()=>{via='키움';groups=null;$('ff').textContent='';clearTimeout(tF);tF=setTimeout(()=>$('bf').click(),600)};
// ★ 한투 HTML 파일 — 한투 파일은 옛 한글 인코딩(CP949)이라 브라우저에서 UTF-8 먼저, 안 되면 euc-kr로 풀어 서버로
// ★ 12-16 여러 개 올리면 하나만 들어가던 버그: 브라우저 파일 목록은 읽는 사이 비워짐(고르기 칸 초기화·끌어놓기 끝) → 먼저 배열로 복사
async function loadFiles(list){const arr=Array.from(list||[]).filter(f=>/[.]html?$/i.test(f.name));
 if(!arr.length){$('mf').innerHTML='<span class="bad">.html 파일이 아니에요</span>';return}
 $('mf').innerHTML='파일 '+arr.length+'개 읽는 중…';const files=[];
 for(const f of arr){const b=await f.arrayBuffer();let t;
  try{t=new TextDecoder('utf-8',{fatal:true}).decode(b)}catch(e){t=new TextDecoder('euc-kr').decode(b)}files.push({name:f.name,html:t})}
 const d=await post('api/paste/features/fromhtml',{files});
 if(d.error||!d.files){$('mf').innerHTML='<span class="bad">'+esc(d.error||'파일에서 글을 못 찾았어요')+'</span>';return}
 const by={};d.files.forEach(f=>{const k=f.date||'';(by[k]=by[k]||{date:k,text:[],names:[]});by[k].text.push(f.text);by[k].names.push(f.name)});
 groups=Object.values(by).sort((x,y)=>x.date<y.date?-1:1).map(g=>({date:g.date,text:g.text.join('\\n\\n'),names:g.names}));
 via='한투';if(groups.length===1&&groups[0].date)$('df').value=groups[0].date;
 $('tf').value=groups.map(g=>'### '+(g.date||'날짜 모름')+'\\n'+g.text).join('\\n\\n');
 $('ff').textContent='📂 한투 파일 '+arr.length+'개 → '+groups.map(g=>(g.date||'날짜 모름(위 장 날짜 칸 사용)')+' '+g.names.length+'개').join(' · ')+
  (groups.length>1?' — 날짜가 여러 개라 파일마다 자기 날짜로 저장해요':'');
 $('bf').click()}
$('fi').onchange=e=>{const l=Array.from(e.target.files);e.target.value='';loadFiles(l)};
['dragenter','dragover'].forEach(ev=>$('p-f').addEventListener(ev,e=>{e.preventDefault();$('dz').classList.add('on')}));
['dragleave','drop'].forEach(ev=>$('p-f').addEventListener(ev,e=>{e.preventDefault();$('dz').classList.remove('on')}));
$('p-f').addEventListener('drop',e=>loadFiles(Array.from(e.dataTransfer.files)));
['dragover','drop'].forEach(ev=>document.addEventListener(ev,e=>e.preventDefault()));   // 다른 곳에 떨어뜨려도 브라우저가 파일을 열어 버리지 않게
function jobs(){return groups?groups.map(g=>({date:(groups.length===1||!g.date)?$('df').value:g.date,text:g.text})):[{date:$('df').value,text:$('tf').value}]}
$('bf').onclick=async()=>{if(!$('tf').value.trim()){$('mf').innerHTML='<span class="bad">붙여 넣은 글이 없어요</span>';return}
 let h='<table>',n=0,dup=0;const js=jobs();
 for(const j of js){const d=await post('api/paste/features/preview',{text:j.text,date:j.date});
  if(d.error){$('mf').innerHTML='<span class="bad">'+esc(d.error)+'</span>';return}
  if(js.length>1)h+='<tr><td colspan=3 class="lb" style="color:var(--b)">📅 '+esc(j.date)+' — '+d.rows.length+'종목</td></tr>';
  let lb=null;d.rows.forEach(r=>{if(r.label!==lb){lb=r.label;h+='<tr><td colspan=3 class="lb">'+esc(lb||'구역 없음')+'</td></tr>'}
   h+='<tr class="'+(r.dup?'dup':'')+'"><td class="n">'+esc(r.name)+'</td><td class="c">'+esc(r.code)+'</td><td>'+esc(r.head)+(r.dup?' (이미 있음)':'')+'</td></tr>'});
  (d.themes||[]).forEach(t=>{h+='<tr><td colspan=3 class="lb" style="color:var(--y)">🧭 '+esc(t.session)+' 테마동향 — 강세 '+t.strong+' · 약세 '+t.weak+' · 이유 '+t.issues.length+'개</td></tr>';
   t.issues.forEach(x=>{h+='<tr><td colspan=3>'+esc(x)+'</td></tr>'});n+=t.issues.length||1});
  (d.schedule||[]).forEach(t=>{h+='<tr><td colspan=3 class="lb" style="color:var(--g)">📅 '+esc(t.date)+' 이슈&테마 스케줄 — '+t.n+'건(→ 이벤트 달력)</td></tr>';
   t.items.forEach(x=>{h+='<tr><td colspan=3>'+esc(x)+'</td></tr>'});n+=t.n});
  n+=d.rows.length;dup+=d.dup}
 $('tbl').innerHTML=h+'</table>';
 $('mf').innerHTML=n?('<span class="ok">'+n+'개 잘림(특징주·테마 이유·일정)'+(js.length>1?(' ('+js.length+'개 날짜)'):'')+'</span>'+(dup?(' · 이미 있는 '+dup+'종목은 건너뜀'):'')+' — 맞으면 저장'):'<span class="bad">종목·테마동향·스케줄을 못 찾았어요 — 본문(종목명·(코드)·이유)이 들어갔는지 확인</span>';
 };
$('sf').onclick=async()=>{if(!$('tf').value.trim()){$('mf').innerHTML='<span class="bad">붙여 넣은 글이 없어요</span>';return}
 if(!$('pf').value){$('mf').innerHTML='<span class="bad">PIN을 넣어 주세요</span>';return}
 $('mf').innerHTML='저장 중…';store('dash_pin',$('pf').value);$('pc').value=$('pf').value;
 let saved=0,skipped=0,th=0,sc=0;const done=[];
 for(const j of jobs()){const d=await post('api/paste/features/save',{text:j.text,date:j.date,pin:$('pf').value,via});
  if(!d.ok){$('mf').innerHTML='<span class="bad">'+esc(d.msg||d.error)+(done.length?(' (앞의 '+done.join(', ')+'는 저장됨)'):'')+'</span>';return}
  saved+=d.saved;skipped+=d.skipped;th+=(d.saved_issues||0);sc+=(d.saved_sched||0);done.push(j.date)}
 $('mf').innerHTML='<span class="ok">✅ '+saved+'종목 저장('+via+(done.length>1?(' · '+done.join(', ')):'')+')'+(skipped?(' · 이미 있던 '+skipped+'종목 건너뜀'):'')+(th?(' · 🧭 테마 이유 '+th+'개 저장'):'')+(sc?(' · 📅 일정 '+sc+'건 달력에'):'')+'</span>';
 };
// ② 마감 리포트
$('tc').oninput=()=>{$('oc').style.display='none';clearTimeout(tC);tC=setTimeout(()=>$('bc').click(),600)};
$('bc').onclick=async()=>{if(!$('tc').value.trim()){$('mc').innerHTML='<span class="bad">붙여 넣은 글이 없어요</span>';return}
 const d=await post('api/paste/close/preview',{text:$('tc').value,date:$('dc').value});
 if(d.error){$('mc').innerHTML='<span class="bad">'+esc(d.error)+'</span>';return}
 if(!$('dc').value||d.guessed)$('dc').value=d.date;
 $('mc').innerHTML='미국 장 날짜 <b>'+esc(d.date)+'</b> ('+esc(d.how)+') · '+d.chars.toLocaleString()+'자'+(d.exists.length?(' · <span class="bad">이미 있음: '+esc(d.exists.join(', '))+'</span>'):'');
 if(d.chars<200)$('mc').innerHTML+=' · <span class="bad">너무 짧아요(마감 리포트 전체를 붙여 주세요)</span>';
 $('oc').style.display=d.exists.length?'':'none'};
async function saveClose(ow){if(!$('tc').value.trim()){$('mc').innerHTML='<span class="bad">붙여 넣은 글이 없어요</span>';return}
 if(!$('pc').value){$('mc').innerHTML='<span class="bad">PIN을 넣어 주세요</span>';return}
 $('mc').innerHTML='저장 중…';store('dash_pin',$('pc').value);$('pf').value=$('pc').value;
 const d=await post('api/paste/close/save',{text:$('tc').value,date:$('dc').value,pin:$('pc').value,overwrite:ow});
 $('mc').innerHTML=d.ok?'<span class="ok">'+esc(d.msg)+' ('+esc(d.path)+')</span>':'<span class="bad">'+esc(d.msg||d.error)+'</span>';
 $('oc').style.display=(!d.ok&&d.exists)?'':'none'}
$('sc').onclick=()=>saveClose(false);$('oc').onclick=()=>{if(confirm('같은 날짜 마감 파일을 바꿀까요?'))saveClose(true)};
</script>
</body></html>
"""
