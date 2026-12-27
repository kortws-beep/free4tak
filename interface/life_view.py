"""
life_view.py — 대장 개인 생활 화면 4종: 할 일(/todo) · 가계부(/money) · 농사 일지(/farm) · 스마트팜(/smartfarm, 틀만)
=================================================================================================================
공통 원칙 (대장 2026-12-22):
  - 열 때마다 PIN 입력 (KIWOOM CARE처럼 브라우저 저장 X — localStorage/sessionStorage 사용 안 함)
  - 모든 읽기·쓰기·사진 API는 dashboard.py에서 _pin_ok 확인 필수
  - 손님 화면(:5100)엔 아예 없음
"""

_BASE_CSS = """
:root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8;--g:#4ade80;--r:#f87171;--y:#facc15;--b:#60a5fa;--p:#c084fc}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR','Malgun Gothic',sans-serif;padding:4px 16px 48px;font-size:14px;line-height:1.45}
h1{font-size:20px;margin:6px 0 2px;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
h2{font-size:15px;margin:0 0 8px;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.sub{color:var(--sub);font-size:12px;margin-bottom:10px}
.wrap{max-width:1100px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px;margin-bottom:12px}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:12px}
.grid4{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin-bottom:12px}
.kpi{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px 14px}
.kpi .lbl{font-size:11px;color:var(--sub)}
.kpi .val{font-size:20px;font-weight:700;margin-top:3px;font-variant-numeric:tabular-nums}
.kpi .hint{font-size:11px;color:var(--sub);margin-top:2px}
.g{color:var(--g)}.r{color:var(--r)}.y{color:var(--y)}.b{color:var(--b)}.p{color:var(--p)}.muted{color:var(--sub)}
.pin-bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;background:#131620;border:1px solid var(--bd);border-radius:12px;padding:10px 12px;margin-bottom:12px}
.pin-bar input{flex:1;min-width:160px;max-width:240px}
input,select,textarea{background:#0f1117;border:1px solid var(--bd);border-radius:8px;color:var(--tx);padding:8px 10px;font-size:13px;font-family:inherit;outline:none}
input:focus,select:focus,textarea:focus{border-color:var(--b)}
button{background:#232838;border:1px solid var(--bd);border-radius:8px;color:var(--tx);padding:7px 12px;font-size:13px;font-family:inherit;cursor:pointer}
button:hover{background:#2c3347}
button.pri{background:#1d4ed8;border-color:#2563eb;color:#fff;font-weight:600}
button.pri:hover{background:#2563eb}
button.ok{background:#166534;border-color:#15803d;color:#dcfce7;font-weight:600}
button.dan{background:#7f1d1d44;border-color:#991b1b;color:#fca5a5}
button.sm{padding:4px 8px;font-size:11.5px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
.chip{background:#131620;border:1px solid var(--bd);color:var(--sub);padding:4px 10px;border-radius:999px;font-size:12px;cursor:pointer}
.chip.on{background:#1e3a5f;border-color:var(--b);color:#e2e8f0;font-weight:600}
.pill{display:inline-block;padding:1px 7px;border-radius:999px;font-size:10.5px;border:1px solid var(--bd);background:#12151f;color:var(--sub);white-space:nowrap}
.pill.red{color:#fca5a5;border-color:#7f1d1d;background:#450a0a66}
.pill.amber{color:#fde047;border-color:#854d0e;background:#42200666}
.pill.green{color:#86efac;border-color:#14532d;background:#052e1666}
.pill.blue{color:#93c5fd;border-color:#1e3a8a;background:#17255466}
.form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;align-items:end}
.fld{display:flex;flex-direction:column;gap:3px}
.fld label{font-size:11px;color:var(--sub)}
.row{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:9px 0;border-top:1px solid var(--bd);flex-wrap:wrap}
.row:first-child{border-top:none}
.row.overdue{border-left:3px solid var(--r);padding-left:8px;background:#7f1d1d14;border-radius:6px;margin-bottom:4px}
.row.today{border-left:3px solid var(--y);padding-left:8px}
.row.deleted{opacity:.48;text-decoration:line-through}
.bar-wrap{height:9px;background:#0f1117;border-radius:999px;overflow:hidden;border:1px solid var(--bd);margin-top:4px}
.bar-fill{height:100%;border-radius:999px;background:linear-gradient(90deg,#3b82f6,#60a5fa)}
.bar-fill.green{background:linear-gradient(90deg,#16a34a,#4ade80)}
.bar-fill.red{background:linear-gradient(90deg,#dc2626,#f87171)}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.tabs button.on{background:#1e3a5f;border-color:var(--b);color:#fff;font-weight:700}
.hide{display:none!important}
.empty{color:var(--sub);font-size:12.5px;padding:12px 0;text-align:center}
.thumbs{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.thumb-box{position:relative;width:82px;border:1px solid var(--bd);border-radius:8px;overflow:hidden;background:#0f1117;cursor:pointer}
.thumb-box img{width:82px;height:82px;object-fit:cover;display:block}
.thumb-box .tg{font-size:9.5px;padding:2px 4px;color:var(--sub);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.photo-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(145px,1fr));gap:10px}
.photo-card{background:#12151f;border:1px solid var(--bd);border-radius:10px;overflow:hidden;cursor:pointer}
.photo-card img{width:100%;height:135px;object-fit:cover;display:block;background:#0a0c12}
.photo-card .meta{padding:6px 8px;font-size:11px}
.tl-item{position:relative;padding:8px 0 8px 16px;border-left:2px solid var(--bd);margin-left:6px}
.tl-item::before{content:'';position:absolute;left:-6px;top:14px;width:10px;height:10px;border-radius:50%;background:var(--g);border:2px solid var(--card)}
.modal{position:fixed;inset:0;background:rgba(0,0,0,.85);display:flex;align-items:center;justify-content:center;padding:16px;z-index:99}
.modal img{max-width:95vw;max-height:80vh;border-radius:10px;border:1px solid var(--bd)}
.modal .cap{margin-top:8px;text-align:center;color:var(--tx);font-size:13px}
.chk{display:inline-flex;align-items:center;gap:5px;font-size:12px;color:var(--sub);cursor:pointer;padding:4px 0}
@media(max-width:600px){body{padding:4px 10px 44px}.grid4{grid-template-columns:1fr 1fr}}
"""

_PIN_HTML = """
<div class="pin-bar" id="pin-bar">
  <span>🔒</span>
  <input id="pin-in" type="password" autocomplete="off" placeholder="PIN 입력 (열 때마다 · 브라우저 저장 X)">
  <button class="pri" type="button" id="pin-btn">열기</button>
  <span class="muted" id="pin-msg" style="font-size:12px">개인 기록 보호 중 — PIN을 넣어야 보여요.</span>
</div>
"""

_PIN_JS = """
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const won=v=>{const n=Math.round(+v||0);return n.toLocaleString('ko-KR')+'원';};
let PIN='';
async function api(url,body){
  const r=await fetch(url,{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin:PIN,...(body||{})})});
  return await r.json();
}
function unlock(){
  const v=(document.getElementById('pin-in').value||'').trim();
  if(!v){document.getElementById('pin-msg').textContent='PIN을 입력해 주세요.';return;}
  PIN=v;
  document.getElementById('pin-msg').textContent='불러오는 중…';
  loadAll();
}
document.getElementById('pin-btn').onclick=unlock;
document.getElementById('pin-in').addEventListener('keydown',e=>{if(e.key==='Enter')unlock();});
"""

# ============================================================
# A. 📋 대장 할 일·일정 (/todo)
# ============================================================
TODO_HTML = f"""<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>대장 할 일·일정</title>
<style>{_BASE_CSS}</style></head><body><div class="wrap">
<h1>📋 대장 할 일·일정</h1>
<div class="sub">개인 일정·체크리스트 (누리·아라 협업판과 따로 관리) · 저장: 다운로드/대장/생활/daejang_life.db</div>
{_PIN_HTML}
<div id="app" class="hide">
  <div class="grid4" id="kpi"></div>
  <div class="card">
    <h2>➕ 새 할 일·일정</h2>
    <div class="form-grid">
      <div class="fld" style="grid-column:span 2"><label>제목</label><input id="t-title" placeholder="예: 시골집 각관 주문, 병원 예약, 고추 정식 준비" maxlength="160"></div>
      <div class="fld"><label>날짜</label><input id="t-date" type="date"></div>
      <div class="fld"><label>시간(선택)</label><input id="t-time" type="time"></div>
      <div class="fld"><label>분류</label><select id="t-cat"></select></div>
      <div class="fld"><label>메모(선택)</label><input id="t-note" placeholder="간단 메모" maxlength="300"></div>
      <button class="pri" type="button" onclick="addTodo()">추가</button>
    </div>
  </div>
  <div class="chips" id="cat-filter"></div>
  <div id="lists"></div>
  <div class="card">
    <details><summary style="cursor:pointer;font-weight:600">✅ 완료된 일정 (<span id="done-cnt">0</span>)</summary><div id="done-list" style="margin-top:8px"></div></details>
  </div>
</div>
</div>
<script>{_PIN_JS}
let DATA=null, CAT='';
async function loadAll(){{
  const d=await api('/api/todo');
  if(!d.ok){{
    document.getElementById('pin-msg').textContent=d.msg||'PIN이 틀렸어요.';
    document.getElementById('app').classList.add('hide');
    return;
  }}
  DATA=d;
  document.getElementById('pin-bar').classList.add('hide');
  document.getElementById('app').classList.remove('hide');
  const sel=document.getElementById('t-cat');
  if(!sel.options.length) sel.innerHTML=(d.categories||[]).map(c=>`<option>${{esc(c)}}</option>`).join('');
  if(!document.getElementById('t-date').value) document.getElementById('t-date').value=d.today;
  render();
}}
function matchCat(r){{return !CAT||r.category===CAT;}}
function rowHtml(r, cls, isDone){{
  const dt=(r.due_date||'날짜 없음')+(r.due_time?' '+r.due_time:'');
  const pillCls=cls==='overdue'?'red':(cls==='today'?'amber':'blue');
  return `<div class="row ${{cls}}">
    <div style="flex:1;min-width:190px">
      <div>${{isDone?'<span class="muted">✅ </span>':''}}<b>${{esc(r.title)}}</b> <span class="pill ${{pillCls}}">${{esc(dt)}}</span> <span class="pill">${{esc(r.category||'기타')}}</span></div>
      ${{r.note?`<div class="muted" style="font-size:12px;margin-top:2px">${{esc(r.note)}}</div>`:''}}
    </div>
    <div style="display:flex;gap:6px">
      ${{isDone
        ? `<button class="sm" type="button" onclick="tog(${{r.id}},false)">↩️ 되돌리기</button>`
        : `<button class="sm ok" type="button" onclick="tog(${{r.id}},true)">✅ 완료</button>`}}
      <button class="sm dan" type="button" onclick="delTodo(${{r.id}})">삭제</button>
    </div>
  </div>`;
}}
function render(){{
  const c=DATA.counts;
  document.getElementById('kpi').innerHTML=`
    <div class="kpi"><div class="lbl">지난 일정</div><div class="val ${{c.overdue?'r':''}}">${{c.overdue}}건</div></div>
    <div class="kpi"><div class="lbl">오늘</div><div class="val y">${{c.today}}건</div></div>
    <div class="kpi"><div class="lbl">7일 이내</div><div class="val b">${{c.soon}}건</div></div>
    <div class="kpi"><div class="lbl">전체 완료</div><div class="val g">${{c.done}}건</div></div>`;
  document.getElementById('cat-filter').innerHTML=['',...DATA.categories].map(x=>
    `<span class="chip ${{CAT===x?'on':''}}" onclick="CAT='${{esc(x)}}';render()">${{x?esc(x):'전체'}}</span>`).join('');
  const secs=[
    ['🚨 지난 일정', DATA.overdue.filter(matchCat), 'overdue'],
    ['🔥 오늘', DATA.today_items.filter(matchCat), 'today'],
    ['⏳ 다가오는 7일', DATA.soon.filter(matchCat), ''],
    ['🗓️ 이후 일정', DATA.later.filter(matchCat), ''],
    ['📌 날짜 없음', DATA.undated.filter(matchCat), ''],
  ];
  document.getElementById('lists').innerHTML=secs.filter(s=>s[1].length).map(s=>
    `<div class="card"><h2>${{s[0]}} <span class="pill">${{s[1].length}}건</span></h2>${{s[1].map(r=>rowHtml(r,s[2],false)).join('')}}</div>`
  ).join('') || '<div class="card"><div class="empty">표시할 할 일이 없어요 🎉</div></div>';
  const dn=DATA.done.filter(matchCat);
  document.getElementById('done-cnt').textContent=dn.length;
  document.getElementById('done-list').innerHTML=dn.length?dn.map(r=>rowHtml(r,'',true)).join(''):'<div class="empty">완료된 일정이 없어요.</div>';
}}
async function addTodo(){{
  const title=document.getElementById('t-title').value.trim();
  if(!title){{alert('제목을 입력해 주세요');return;}}
  const d=await api('/api/todo/add',{{
    title,
    due_date:document.getElementById('t-date').value,
    due_time:document.getElementById('t-time').value,
    category:document.getElementById('t-cat').value,
    note:document.getElementById('t-note').value,
  }});
  if(!d.ok){{alert(d.msg||'추가 실패');return;}}
  document.getElementById('t-title').value='';
  document.getElementById('t-note').value='';
  loadAll();
}}
async function tog(id,done){{const d=await api('/api/todo/toggle',{{id,done}});if(!d.ok){{alert(d.msg||'실패');return;}}loadAll();}}
async function delTodo(id){{if(!confirm('이 할 일을 삭제할까요?'))return;const d=await api('/api/todo/delete',{{id}});if(!d.ok){{alert(d.msg||'실패');return;}}loadAll();}}
document.getElementById('t-title').addEventListener('keydown',e=>{{if(e.key==='Enter')addTodo();}});
</script></body></html>"""

# ============================================================
# B. 💰 가계부 (/money)
# ============================================================
MONEY_HTML = f"""<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>대장 가계부</title>
<style>{_BASE_CSS}</style></head><body><div class="wrap">
<h1>💰 대장 가계부 <span class="pill blue">생활비 + 주식 계좌 입출금</span></h1>
<div class="sub">열 때마다 PIN 확인(저장 X) · 키움 이달 실현손익은 참고용으로만 보여요(장부엔 안 씀)</div>
{_PIN_HTML}
<div id="app" class="hide">
  <div class="card" style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px">
    <button type="button" onclick="shiftMonth(-1)">◀ 이전 달</button>
    <b id="m-lbl" style="font-size:16px"></b>
    <button type="button" onclick="shiftMonth(1)">다음 달 ▶</button>
  </div>
  <div class="grid4" id="kpi"></div>
  <div class="card">
    <h2><span id="form-title">➕ 빠른 입력</span><button class="sm hide" id="cancel-edit" type="button" onclick="cancelEdit()">수정 취소</button></h2>
    <div class="form-grid">
      <div class="fld"><label>날짜</label><input id="l-date" type="date"></div>
      <div class="fld"><label>구분</label><select id="l-kind" onchange="toggleTo()"><option>출금</option><option>입금</option><option>이체</option></select></div>
      <div class="fld"><label>금액(원)</label><input id="l-amt" type="number" min="1" placeholder="예: 35000"></div>
      <div class="fld"><label id="l-acct-lbl">계정</label><select id="l-acct"></select></div>
      <div class="fld hide" id="l-to-wrap"><label>받는 계정 (이체)</label><select id="l-to"></select></div>
      <div class="fld"><label>분류 (직접 입력 가능)</label><input id="l-cat" list="cat-dl" placeholder="예: 식비"><datalist id="cat-dl"></datalist></div>
      <div class="fld" style="grid-column:span 2"><label>상세내역</label><input id="l-memo" placeholder="예: 하나로마트 장보기, 4월분 전기요금" maxlength="200"></div>
      <button class="pri" type="button" id="save-btn" onclick="saveEntry()">저장</button>
    </div>
  </div>
  <div class="card">
    <h2>📌 고정 지출 <span class="muted" style="font-size:11px;font-weight:400">매달 빠지는 것 — 통장 보고 '빠졌어요' 누르면 가계부에 한 줄</span></h2>
    <div id="fx-sum" class="muted" style="font-size:12.5px;margin-bottom:6px"></div>
    <div id="fx-list"></div>
    <details style="margin-top:8px"><summary style="cursor:pointer;font-size:12.5px;color:var(--b)">＋ 고정 지출 항목 추가</summary>
      <div class="form-grid" style="margin-top:8px">
        <div class="fld" style="grid-column:span 2"><label>이름</label><input id="fx-name" placeholder="예: 전기-엄마집(주택 3kW)" maxlength="60"></div>
        <div class="fld"><label>금액(모르면 비움)</label><input id="fx-amt" type="number" min="1"></div>
        <div class="fld"><label>날짜(매달 며칠)</label><input id="fx-day" type="number" min="1" max="31"></div>
        <div class="fld"><label>구분</label><select id="fx-kind" onchange="document.getElementById('fx-to-wrap').classList.toggle('hide',this.value!=='이체')"><option>출금</option><option>이체</option></select></div>
        <div class="fld"><label>금액</label><select id="fx-var"><option value="0">늘 같음</option><option value="1">매달 바뀜(전기·수도·카드값)</option></select></div>
        <div class="fld"><label>빠지는 계정</label><select id="fx-acct"></select></div>
        <div class="fld hide" id="fx-to-wrap"><label>받는 계정(카드값 등)</label><select id="fx-to"></select></div>
        <div class="fld"><label>분류</label><input id="fx-cat" list="cat-dl" placeholder="공과금·보험료·렌탈…"></div>
        <button class="pri" type="button" onclick="addFixed()">추가</button>
      </div>
    </details>
  </div>
  <div class="grid2">
    <div class="card"><h2>📊 분류별 지출 합계</h2><div id="by-cat"></div></div>
    <div class="card"><h2>🏦 계정별 집계 <span class="muted" style="font-size:11px;font-weight:400">이번 달</span></h2><div id="by-acct"></div></div>
  </div>
  <div class="card">
    <h2>🎯 목표 저금통 <span class="muted" style="font-size:11px;font-weight:400">분류별 누적 출금 자동 집계</span></h2>
    <div id="goals"></div>
    <div class="form-grid" style="margin-top:10px">
      <div class="fld"><label>목표 이름</label><input id="g-name" placeholder="예: 시골집 사이공간"></div>
      <div class="fld"><label>목표 금액(원)</label><input id="g-tgt" type="number" placeholder="2200000"></div>
      <div class="fld"><label>연결 분류</label><input id="g-cat" list="cat-dl" placeholder="시골집"></div>
      <button type="button" onclick="addGoal()">목표 추가</button>
    </div>
  </div>
  <div class="card">
    <h2>📝 이달 기록 <label class="chk"><input type="checkbox" id="show-del" onchange="loadAll()"> 삭제 기록 보기(<span id="del-cnt">0</span>)</label></h2>
    <div id="rows"></div>
  </div>
</div>
</div>
<script>{_PIN_JS}
let MONTH='', EDIT_ID=null, DATA=null;
function pad(n){{return String(n).padStart(2,'0');}}
function curMonth(){{const d=new Date(Date.now()+9*3600e3);return d.getUTCFullYear()+'-'+pad(d.getUTCMonth()+1);}}
function shiftMonth(diff){{
  const [y,m]=MONTH.split('-').map(Number);
  const dt=new Date(Date.UTC(y,m-1+diff,1));
  MONTH=dt.getUTCFullYear()+'-'+pad(dt.getUTCMonth()+1);
  loadAll();
}}
async function loadAll(){{
  if(!MONTH) MONTH=curMonth();
  const showDel=document.getElementById('show-del').checked;
  const d=await api('/api/money',{{month:MONTH,include_deleted:showDel}});
  if(!d.ok){{
    document.getElementById('pin-msg').textContent=d.msg||'PIN이 틀렸어요.';
    document.getElementById('app').classList.add('hide');
    return;
  }}
  DATA=d;
  document.getElementById('pin-bar').classList.add('hide');
  document.getElementById('app').classList.remove('hide');
  document.getElementById('m-lbl').textContent=d.month.replace('-','년 ')+'월';
  if(!document.getElementById('l-date').value){{
    const td=new Date(Date.now()+9*3600e3).toISOString().slice(0,10);
    document.getElementById('l-date').value=td;
  }}
  // ★ 12-27 계정은 고르기만 — 현금 / 계좌 3개 / 카드 2개 묶음
  const sel=document.getElementById('l-acct'),keep=sel.value;
  sel.innerHTML=(d.account_groups||[]).map(([g,a])=>`<optgroup label="${{esc(g)}}">${{a.map(x=>`<option>${{esc(x)}}</option>`).join('')}}</optgroup>`).join('');
  if(keep&&[...sel.options].some(o=>o.value===keep))sel.value=keep;
  const grpOpts=(d.account_groups||[]).map(([g,a])=>`<optgroup label="${{esc(g)}}">${{a.map(x=>`<option>${{esc(x)}}</option>`).join('')}}</optgroup>`).join('');
  for(const id of ['l-to','fx-to']){{const e=document.getElementById(id),k=e.value;e.innerHTML=grpOpts;if(k)e.value=k;}}
  {{const e=document.getElementById('fx-acct'),k=e.value;e.innerHTML='<option value="">(모름 — 나중에)</option>'+grpOpts;if(k)e.value=k;}}
  renderFixed(d.fixed||{{}});
  document.getElementById('cat-dl').innerHTML=(d.categories||[]).map(x=>`<option value="${{esc(x)}}">`).join('');
  const kp=d.kiwoom_pnl||{{}};
  const kpTxt=kp.available?`<span class="${{kp.pnl>=0?'g':'r'}}">${{kp.pnl>=0?'+':''}}${{won(kp.pnl)}}</span>`:'<span class="muted">기록 없음</span>';
  document.getElementById('kpi').innerHTML=`
    <div class="kpi"><div class="lbl">이번 달 수입</div><div class="val g">+${{won(d.income)}}</div></div>
    <div class="kpi"><div class="lbl">이번 달 지출</div><div class="val r">-${{won(d.expense)}}</div><div class="hint">이체 ${{won(d.transfer)}}</div></div>
    <div class="kpi"><div class="lbl">남은 돈</div><div class="val ${{d.net>=0?'b':'r'}}">${{d.net>=0?'+':''}}${{won(d.net)}}</div></div>
    <div class="kpi"><div class="lbl">투자 수익(참고 · 키움)</div><div class="val">${{kpTxt}}</div><div class="hint">${{kp.available?kp.days+'거래일 실현손익 합':'manual_daily.db 읽기 전용'}}</div></div>`;
  const maxC=Math.max(1,...(d.by_category||[]).map(x=>x.amount));
  document.getElementById('by-cat').innerHTML=(d.by_category||[]).length
    ? d.by_category.map(x=>`<div style="margin-bottom:8px"><div style="display:flex;justify-content:space-between;font-size:12.5px"><span>${{esc(x.category)}}</span><b>${{won(x.amount)}}</b></div><div class="bar-wrap"><div class="bar-fill red" style="width:${{Math.min(100,x.amount/maxC*100).toFixed(1)}}%"></div></div></div>`).join('')
    : '<div class="empty">이달 지출 기록이 없어요.</div>';
  // ★ 12-27 대장 2차 보정: 현금 = 남은 금액 · 계좌 3개 = 각각 + 소계 남은 금액 · 카드 = 카드별 사용 + 사용 합계
  const G=d.by_group||{{}},sgn=v=>`<b class="${{v>=0?'b':'r'}}">${{v>=0?'+':'-'}}${{won(Math.abs(v))}}</b>`;
  const io=i=>`<span class="g">+${{won(i.in)}}</span> · <span class="r">-${{won(i.out)}}</span>${{i.xfer?` · <span class="muted">보냄 ${{won(i.xfer)}}</span>`:''}}${{i.xfer_in?` · <span class="muted">받음 ${{won(i.xfer_in)}}</span>`:''}}`;
  const fxl=i=>i.fixed_left?`<br><span class="muted" style="font-size:11.5px">앞으로 빠질 고정 -${{won(i.fixed_left)}} → 여유 </span>${{sgn(i.spendable)}}`:'';
  const sec=(title,g,isCard)=>{{if(!g)return '';
    const rows=(g.items||[]).map(i=>`<div class="row"><span>${{esc(i.account)}}</span><span style="font-size:12px;text-align:right">${{isCard?`사용 <b class="r">${{won(i.used)}}</b>${{i.in?` <span class="muted">(환불 ${{won(i.in)}} 뺌)</span>`:''}}${{i.paid?`<br><span class="muted">낸 카드값 ${{won(i.paid)}}</span>`:''}}${{i.unpaid?`<br><span class="muted">아직 안 낸 카드값 </span><b class="y">${{won(i.unpaid)}}</b>`:''}}`:`<span class="muted" style="font-size:11px">이번 달 </span>${{io(i)}}<br><span style="font-size:13.5px">잔액 ${{sgn(i.left)}}</span>${{fxl(i)}}`}}</span></div>`).join('');
    const tot=isCard?`<div class="row" style="background:#2a1d22;border-radius:6px;padding:8px"><b>💳 카드 사용 합계</b><b class="r" style="font-size:15px">${{won(g.used)}}</b></div>`
      :`<div class="row" style="background:#16233a;border-radius:6px;padding:8px"><b>${{title}} 소계 · 잔액</b><span style="font-size:15px;text-align:right">${{sgn(g.left)}}${{g.fixed_left?`<br><span class="muted" style="font-size:11.5px">고정 빼면 여유 </span>${{sgn(g.spendable)}}`:''}}</span></div>`;
    return `<div style="margin-bottom:12px"><div class="muted" style="font-size:12px;margin-bottom:2px">${{title}}</div>${{rows}}${{tot}}</div>`;}};
  document.getElementById('by-acct').innerHTML=sec('💵 현금',G['현금'])+sec('🏦 계좌 3개',G['계좌'])+sec('💳 카드',G['카드'],true)
    +(G['기타']?sec('📦 예전 계정 이름(목록 밖)',G['기타']):'')
    +'<div class="muted" style="font-size:11px">잔액 = 가계부 처음부터 이 달 끝까지 입금 − 출금 − 보낸 이체 + 받은 이체(실제 통장과 맞춰 보기) · 카드값은 통장에서 카드로 <b>이체</b>(받는 계정 = 카드)로 적으면 지출이 두 번 안 잡혀요 · 여유 = 잔액 − 이번 달 아직 안 빠진 고정 지출(바뀌는 건 지난달 금액으로 어림)</div>';
  document.getElementById('goals').innerHTML=(d.goals||[]).length
    ? d.goals.map(g=>`<div style="margin-bottom:10px"><div style="display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:13px"><span><b>${{esc(g.name)}}</b> <span class="pill">${{esc(g.match_category||'전체')}}</span></span><span><b>${{won(g.spent)}}</b> / ${{won(g.target_amount)}} (${{g.pct}}%) <button class="sm dan" type="button" onclick="delGoal(${{g.id}})">삭제</button></span></div><div class="bar-wrap"><div class="bar-fill green" style="width:${{g.pct}}%"></div></div></div>`).join('')
    : '<div class="empty">등록된 목표가 없어요. 예: 시골집 사이공간 220만원</div>';
  document.getElementById('del-cnt').textContent=d.deleted_count||0;
  document.getElementById('rows').innerHTML=(d.rows||[]).length
    ? d.rows.map(r=>`<div class="row ${{r.deleted_at?'deleted':''}}">
        <div style="flex:1;min-width:190px">
          <span class="pill ${{r.kind==='입금'?'green':(r.kind==='출금'?'red':'blue')}}">${{esc(r.kind)}}</span>
          <b style="margin-left:4px">${{esc(r.category||'기타')}}</b>
          <span class="muted" style="font-size:12px">${{esc(r.date)}} · ${{esc(r.account||'-')}}${{r.kind==='이체'&&r.to_account?' → '+esc(r.to_account):''}}</span>
          ${{r.memo?`<div class="muted" style="font-size:12px">${{esc(r.memo)}}</div>`:''}}
        </div>
        <div style="display:flex;align-items:center;gap:8px">
          <b class="${{r.kind==='입금'?'g':(r.kind==='출금'?'r':'b')}}">${{r.kind==='입금'?'+':(r.kind==='출금'?'-':'')}}${{won(r.amount)}}</b>
          ${{r.deleted_at
            ? `<button class="sm" type="button" onclick="delEntry(${{r.id}},true)">복구</button>`
            : `<button class="sm" type="button" onclick="startEdit(${{r.id}})">수정</button><button class="sm dan" type="button" onclick="delEntry(${{r.id}},false)">삭제</button>`}}
        </div>
      </div>`).join('')
    : '<div class="empty">이달 기록이 없어요.</div>';
}}
function startEdit(id){{
  const r=(DATA.rows||[]).find(x=>x.id===id); if(!r)return;
  EDIT_ID=id;
  document.getElementById('l-date').value=r.date;
  document.getElementById('l-kind').value=r.kind;
  document.getElementById('l-amt').value=r.amount;
  {{const sel=document.getElementById('l-acct'),v=r.account||'';   // 예전 계정 이름이면 임시로 넣어 그대로 저장되게(바꾸려면 목록에서 고르기)
    if(v&&![...sel.options].some(o=>o.value===v))sel.insertAdjacentHTML('afterbegin',`<option value="${{esc(v)}}">${{esc(v)}} (예전 이름)</option>`);
    sel.value=v;}}
  document.getElementById('l-cat').value=r.category||'';
  document.getElementById('l-memo').value=r.memo||'';
  if(r.to_account)document.getElementById('l-to').value=r.to_account;
  toggleTo();
  document.getElementById('form-title').textContent='✏️ 기록 수정 중 (#'+id+')';
  document.getElementById('save-btn').textContent='수정 저장';
  document.getElementById('cancel-edit').classList.remove('hide');
  window.scrollTo({{top:0,behavior:'smooth'}});
}}
function cancelEdit(){{
  EDIT_ID=null;
  document.getElementById('l-amt').value='';
  document.getElementById('l-memo').value='';
  document.getElementById('form-title').textContent='➕ 빠른 입력';
  document.getElementById('save-btn').textContent='저장';
  document.getElementById('cancel-edit').classList.add('hide');
}}
async function saveEntry(){{
  const payload={{
    date:document.getElementById('l-date').value,
    kind:document.getElementById('l-kind').value,
    amount:document.getElementById('l-amt').value,
    account:document.getElementById('l-acct').value,
    category:document.getElementById('l-cat').value,
    memo:document.getElementById('l-memo').value,
    to_account:document.getElementById('l-kind').value==='이체'?document.getElementById('l-to').value:'',
  }};
  const d=EDIT_ID
    ? await api('/api/money/update',{{id:EDIT_ID,...payload}})
    : await api('/api/money/add',payload);
  if(!d.ok){{alert(d.msg||'저장 실패');return;}}
  MONTH=(payload.date||MONTH).slice(0,7);
  cancelEdit();
  loadAll();
}}
function toggleTo(){{   // ★ 12-27 이체면 '받는 계정' 보이기
  const t=document.getElementById('l-kind').value==='이체';
  document.getElementById('l-to-wrap').classList.toggle('hide',!t);
  document.getElementById('l-acct-lbl').textContent=t?'보내는 계정':'계정';
}}
function renderFixed(F){{   // ★ 12-27 📌 고정 지출
  const today=new Date(Date.now()+9*3600e3).toISOString().slice(0,10);
  if(F.not_started){{document.getElementById('fx-sum').innerHTML=`📅 고정 지출은 <b>${{esc((F.start_month||'').replace('-','년 '))}}월</b>부터 시작해요(등록 ${{F.registered||0}}개 준비됨) — 그 전 달은 빠지는 대로 빠른 입력으로 적기`;document.getElementById('fx-list').innerHTML='';return;}}
  document.getElementById('fx-sum').innerHTML=F.count
    ?`이번 달 <b>${{F.count}}개</b> · 처리 <b>${{F.done}}/${{F.count}}</b> · 늘 같은 금액 <b>${{won(F.total_fixed)}}</b>${{F.unknown_amount?` (금액 모름 ${{F.unknown_amount}}개)`:''}} · 매달 바뀜 ${{F.variable_count}}개${{F.variable_est?` (지난달 ${{won(F.variable_est)}})`:''}} · <span class="r">아직 안 빠진 것(어림) ${{won(F.left_known)}}</span>`
    :'등록된 고정 지출이 없어요.';
  document.getElementById('fx-list').innerHTML=(F.items||[]).map(i=>{{
    const late=!i.done&&i.due&&i.due<today, acct=i.account?esc(i.account)+(i.kind==='이체'&&i.to_account?' → '+esc(i.to_account):''):'<span class="y">계정 모름</span>';
    return `<div class="row" style="${{late?'border-left:3px solid var(--r);padding-left:8px':''}}">
      <div style="flex:1;min-width:180px"><span class="pill ${{i.kind==='이체'?'blue':''}}">${{i.day?i.day+'일':'날짜?'}}</span> <b>${{esc(i.name)}}</b>${{i.variable?' <span class="pill amber">매달 바뀜</span>':''}}
        <div class="muted" style="font-size:11.5px">${{acct}} · ${{esc(i.category||'')}}${{late?' · <span class="r">날짜 지남</span>':''}}</div></div>
      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;justify-content:flex-end">
        ${{i.skipped?`<span class="muted" style="font-size:12.5px">☑️ 이번 달 처리함</span><button class="sm" type="button" onclick="skipFixed(${{i.id}},true)">되돌림</button>`
          :(i.done?`<span class="g" style="font-size:12.5px">✅ ${{won(i.actual)}} (${{esc((i.date||'').slice(5))}})</span>`
          :`<b>${{i.variable?(i.last_actual?`<span class="muted" style="font-size:11.5px;font-weight:400">지난달 </span>${{won(i.last_actual)}}`:'<span class="muted">금액 확인</span>'):(i.amount?won(i.amount):'<span class="muted">금액 모름</span>')}}</b><button class="sm ok" type="button" onclick="payFixed(${{i.id}})">빠졌어요</button><button class="sm" type="button" title="가계부 쓰기 전에 빠졌거나 따로 적은 것" onclick="skipFixed(${{i.id}},false)">이미 처리</button>`)}}
        <button class="sm" type="button" onclick="editFixed(${{i.id}})">✏️</button><button class="sm dan" type="button" onclick="delFixed(${{i.id}})">✕</button>
      </div></div>`;}}).join('');
}}
async function payFixed(id){{
  const i=((DATA.fixed||{{}}).items||[]).find(x=>x.id===id); if(!i)return;
  // 늘 같은 금액이면 확인 한 번, 매달 바뀌거나 금액 모르면 입력(지난달 금액을 미리 채움)
  let v=i.amount;
  if(i.variable||!i.amount){{v=prompt(`${{i.name}} — 이번 달 빠진 금액(원)`, (i.variable?i.last_actual:i.amount)||''); if(v===null||v==='')return;}}
  else if(!confirm(`${{i.name}} ${{won(i.amount)}} 빠진 걸로 기록할까요?`))return;
  let acct=i.account;
  if(!acct){{acct=prompt('빠진 계정? ('+(DATA.accounts||[]).join(' · ')+')',''); if(!acct)return;}}
  const d=await api('/api/money/fixed/pay',{{id,amount:v,account:acct,date:new Date(Date.now()+9*3600e3).toISOString().slice(0,10)}});
  if(!d.ok){{alert(d.msg||'기록 실패');return;}}
  loadAll();
}}
async function skipFixed(id,undo){{
  const d=await api('/api/money/fixed/'+(undo?'unskip':'skip'),{{id,month:MONTH}});
  if(!d.ok){{alert(d.msg||'실패');return;}}
  loadAll();
}}
async function editFixed(id){{
  const i=((DATA.fixed||{{}}).items||[]).find(x=>x.id===id); if(!i)return;
  const amt=prompt(`${{i.name}} — 금액(모르면 비움)`, i.amount||''); if(amt===null)return;
  const day=prompt('매달 며칠?', i.day||''); if(day===null)return;
  const acct=prompt('빠지는 계정 ('+(DATA.accounts||[]).join(' · ')+', 모르면 비움)', i.account||''); if(acct===null)return;
  const d=await api('/api/money/fixed/update',{{id,amount:amt,day:day,account:acct}});
  if(!d.ok){{alert(d.msg||'수정 실패');return;}}
  loadAll();
}}
async function delFixed(id){{
  if(!confirm('이 고정 지출을 목록에서 뺄까요? (지난 기록은 그대로)'))return;
  await api('/api/money/fixed/del',{{id}}); loadAll();
}}
async function addFixed(){{
  const kind=document.getElementById('fx-kind').value;
  const d=await api('/api/money/fixed/add',{{name:document.getElementById('fx-name').value,amount:document.getElementById('fx-amt').value,
    day:document.getElementById('fx-day').value,kind,account:document.getElementById('fx-acct').value,
    to_account:kind==='이체'?document.getElementById('fx-to').value:'',category:document.getElementById('fx-cat').value,
    variable:document.getElementById('fx-var').value==='1'}});
  if(!d.ok){{alert(d.msg||'추가 실패');return;}}
  for(const k of ['fx-name','fx-amt','fx-day'])document.getElementById(k).value='';
  loadAll();
}}
async function delEntry(id,restore){{
  const d=await api('/api/money/delete',{{id,restore}});
  if(!d.ok){{alert(d.msg||'실패');return;}}
  loadAll();
}}
async function addGoal(){{
  const d=await api('/api/money/goal/add',{{
    name:document.getElementById('g-name').value,
    target_amount:document.getElementById('g-tgt').value,
    match_category:document.getElementById('g-cat').value,
  }});
  if(!d.ok){{alert(d.msg||'추가 실패');return;}}
  document.getElementById('g-name').value='';
  document.getElementById('g-tgt').value='';
  loadAll();
}}
async function delGoal(id){{if(!confirm('목표를 삭제할까요?'))return;await api('/api/money/goal/delete',{{id}});loadAll();}}
</script></body></html>"""

# ============================================================
# B2. 🌱 농사 일지 (/farm)
# ============================================================
FARM_HTML = f"""<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>대장 농사 일지</title>
<style>{_BASE_CSS}</style></head><body><div class="wrap">
<h1>🌱 대장 농사 일지 <span class="pill green">고추 · 벼 · 사진 기록</span></h1>
<div class="sub">열 때마다 PIN 확인(저장 X) · 사진은 원본 2000px · 썸네일 400px로 자동 정리 저장 · ※ 센서·AI 병충해 판독은 2단계</div>
{_PIN_HTML}
<div id="app" class="hide">
  <div class="card" style="display:flex;justify-content:space-between;align-items:center;padding:10px 14px;flex-wrap:wrap;gap:8px">
    <div style="display:flex;align-items:center;gap:8px"><button type="button" onclick="YEAR--;loadAll()">◀</button><b id="yr-lbl" style="font-size:16px"></b><button type="button" onclick="YEAR++;loadAll()">▶</button></div>
    <div class="chips" style="margin:0" id="crop-filter"></div>
  </div>
  <div class="tabs">
    <button type="button" class="on" data-tab="log" onclick="showTab('log')">📝 일지·타임라인</button>
    <button type="button" data-tab="photo" onclick="showTab('photo')">📷 사진 모아보기</button>
    <button type="button" data-tab="pnl" onclick="showTab('pnl')">💰 수확·손익</button>
    <button type="button" data-tab="plot" onclick="showTab('plot')">🌾 밭·논 관리</button>
  </div>

  <!-- 탭 1: 일지·타임라인 -->
  <div id="tab-log">
    <div class="card hide" id="hint-card"><h2>🕰️ 직전 해 같은 시기 작업 참고</h2><div id="hint-list"></div></div>
    <div class="card">
      <h2>➕ 작업 일지 쓰기</h2>
      <div class="form-grid">
        <div class="fld"><label>날짜</label><input id="f-date" type="date"></div>
        <div class="fld"><label>밭·논</label><select id="f-plot"></select></div>
        <div class="fld"><label>작물</label><input id="f-crop" list="crop-dl" value="고추" onchange="refreshStageList()"><datalist id="crop-dl"><option value="고추"><option value="벼"></datalist></div>
        <div class="fld"><label>과정(직접 입력 가능)</label><input id="f-stage" list="stage-dl" placeholder="예: 정식(아주심기)"><datalist id="stage-dl"></datalist></div>
        <div class="fld" style="grid-column:span 2"><label>작업 내용</label><input id="f-work" placeholder="예: 탄저병 예방 약제 살포, 두둑 비닐 피복" maxlength="200"></div>
        <div class="fld"><label>자재·약제</label><input id="f-mat" placeholder="예: 탄저약/복합비료"></div>
        <div class="fld"><label>수량</label><input id="f-qty" type="number" step="0.1" placeholder="예: 2"></div>
        <div class="fld"><label>단위</label><input id="f-unit" placeholder="포·병·kg"></div>
        <div class="fld"><label>비용(원)</label><input id="f-cost" type="number" min="0" placeholder="0"></div>
        <div class="fld"><label>날씨</label><input id="f-weather" placeholder="맑음·비·바람"></div>
        <div class="fld" style="grid-column:span 2"><label>메모</label><input id="f-note" placeholder="생육 메모·특이사항"></div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-top:8px">
        <label class="chk"><input type="checkbox" id="f-link-money" checked> 💰 가계부 '농사' 출금에도 같이 기록(비용>0일 때)</label>
        <label class="chk"><input type="checkbox" id="f-link-todo"> 📋 할 일에도 같은 날짜로 등록</label>
        <select id="f-acct" style="padding:4px 8px;font-size:12px"><option>현대카드</option><option>하나카드</option><option>현금</option><option>농협583</option><option>농협448</option><option>하나은행주계좌</option></select>
      </div>
      <div style="margin-top:10px;padding:10px;border:1px dashed var(--bd);border-radius:10px;background:#12151f">
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <label class="fld" style="flex:1;min-width:170px"><span>📷 사진 첨부 (폰 카메라 바로 촬영 가능)</span><input id="f-files" type="file" accept="image/*" capture="environment" multiple></label>
          <div class="fld"><label>꼬리표</label><select id="f-ptag"></select></div>
          <div class="fld" style="flex:1;min-width:140px"><label>사진 설명(선택)</label><input id="f-pcap" placeholder="한 줄 설명"></div>
        </div>
      </div>
      <div style="margin-top:10px;text-align:right"><button class="pri" type="button" onclick="saveLog()">💾 일지 저장</button></div>
    </div>
    <div class="card"><h2>🗓️ 올해 작업 타임라인 <span class="pill" id="log-cnt">0건</span></h2><div id="timeline"></div></div>
  </div>

  <!-- 탭 2: 사진 모아보기 -->
  <div id="tab-photo" class="hide">
    <div class="card">
      <h2>📷 사진 올리기 (일지 없이 바로)</h2>
      <div class="form-grid">
        <div class="fld"><label>날짜</label><input id="p-date" type="date"></div>
        <div class="fld"><label>밭·논</label><select id="p-plot"></select></div>
        <div class="fld"><label>꼬리표</label><select id="p-tag"></select></div>
        <div class="fld" style="grid-column:span 2"><label>한 줄 설명</label><input id="p-cap" placeholder="예: 잎 끝 탄저 의심 반점"></div>
        <div class="fld" style="grid-column:span 2"><label>사진 파일(최대 15MB)</label><input id="p-files" type="file" accept="image/*" capture="environment" multiple></div>
        <button class="pri" type="button" onclick="uploadStandalone()">올리기</button>
      </div>
    </div>
    <div class="chips" id="tag-filter"></div>
    <div class="card"><h2>🖼️ 사진 타임라인 <span class="pill" id="ph-cnt">0장</span></h2><div class="photo-grid" id="photo-grid"></div></div>
  </div>

  <!-- 탭 3: 수확·손익 -->
  <div id="tab-pnl" class="hide">
    <div class="card"><h2>📊 작물별 비용·판매·손익</h2><div id="pnl-list"></div></div>
    <div class="card">
      <h2>➕ 수확·판매 기록</h2>
      <div class="form-grid">
        <div class="fld"><label>날짜</label><input id="s-date" type="date"></div>
        <div class="fld"><label>작물</label><input id="s-crop" list="crop-dl" value="고추"></div>
        <div class="fld"><label>수량</label><input id="s-qty" type="number" step="0.1" placeholder="예: 30"></div>
        <div class="fld"><label>단위</label><input id="s-unit" value="kg"></div>
        <div class="fld"><label>판매 금액(원)</label><input id="s-amt" type="number" placeholder="예: 450000"></div>
        <div class="fld"><label>판매처</label><input id="s-buyer" placeholder="농협/지인/자가"></div>
        <button class="pri" type="button" onclick="addSale()">등록</button>
      </div>
      <label class="chk" style="margin-top:6px"><input type="checkbox" id="s-link-money"> 💰 가계부 '농사' 입금에도 같이 기록</label>
    </div>
    <div class="card"><h2>🧾 올해 수확·판매 내역</h2><div id="sales-list"></div></div>
  </div>

  <!-- 탭 4: 밭·논 관리 -->
  <div id="tab-plot" class="hide">
    <div class="card">
      <h2>➕ 밭·논 등록</h2>
      <div class="form-grid">
        <div class="fld"><label>이름</label><input id="pl-name" placeholder="예: 앞밭, 아랫논"></div>
        <div class="fld"><label>면적(평)</label><input id="pl-area" type="number" step="0.1" placeholder="예: 200"></div>
        <div class="fld"><label>작물</label><input id="pl-crop" list="crop-dl" value="고추"></div>
        <div class="fld"><label>메모</label><input id="pl-note" placeholder="특이사항"></div>
        <button class="pri" type="button" onclick="addPlot()">등록</button>
      </div>
    </div>
    <div class="card"><h2>🌾 등록된 밭·논</h2><div id="plot-list"></div></div>
  </div>
</div>
<div class="modal hide" id="modal" onclick="this.classList.add('hide')"><div><img id="m-img" src=""><div class="cap" id="m-cap"></div></div></div>
</div>
<script>{_PIN_JS}
let YEAR=new Date(Date.now()+9*3600e3).getUTCFullYear(), CROP='', TAG='', DATA=null;
const BLOB_CACHE={{}};
function showTab(t){{
  document.querySelectorAll('.tabs button').forEach(b=>b.classList.toggle('on',b.dataset.tab===t));
  ['log','photo','pnl','plot'].forEach(k=>document.getElementById('tab-'+k).classList.toggle('hide',k!==t));
}}
function refreshStageList(){{
  if(!DATA)return;
  const c=document.getElementById('f-crop').value.trim();
  const base=(DATA.stages&&DATA.stages[c])||[];
  const merged=[...new Set([...base,...(DATA.custom_stages||[])])];
  document.getElementById('stage-dl').innerHTML=merged.map(s=>`<option value="${{esc(s)}}">`).join('');
}}
async function fetchPhotoUrl(id, thumb){{
  const key=id+(thumb?'_t':'_o');
  if(BLOB_CACHE[key]) return BLOB_CACHE[key];
  const r=await fetch('/api/farm/photo/'+id,{{method:'POST',headers:{{'Content-Type':'application/json'}},body:JSON.stringify({{pin:PIN,thumb:!!thumb}})}});
  if(!r.ok) return '';
  const url=URL.createObjectURL(await r.blob());
  BLOB_CACHE[key]=url;
  return url;
}}
async function hydrateThumbs(){{
  const els=document.querySelectorAll('img[data-pid]');
  for(const el of els){{
    if(el.dataset.loaded) continue;
    el.dataset.loaded='1';
    const url=await fetchPhotoUrl(el.dataset.pid,true);
    if(url) el.src=url;
  }}
}}
async function openPhoto(id, cap){{
  const url=await fetchPhotoUrl(id,false);
  if(!url){{alert('사진을 못 불러왔어요.');return;}}
  document.getElementById('m-img').src=url;
  document.getElementById('m-cap').textContent=cap||'';
  document.getElementById('modal').classList.remove('hide');
}}
async function loadAll(){{
  const d=await api('/api/farm/overview',{{year:YEAR,crop:CROP,tag:TAG}});
  if(!d.ok){{
    document.getElementById('pin-msg').textContent=d.msg||'PIN이 틀렸어요.';
    document.getElementById('app').classList.add('hide');
    return;
  }}
  DATA=d;
  document.getElementById('pin-bar').classList.add('hide');
  document.getElementById('app').classList.remove('hide');
  document.getElementById('yr-lbl').textContent=d.year+'년';
  const td=new Date(Date.now()+9*3600e3).toISOString().slice(0,10);
  ['f-date','p-date','s-date'].forEach(id=>{{if(!document.getElementById(id).value)document.getElementById(id).value=td;}});
  const plotOpts='<option value="">선택 안 함</option>'+(d.plots||[]).map(p=>`<option value="${{p.id}}">${{esc(p.name)}} (${{esc(p.crop||'-')}})</option>`).join('');
  document.getElementById('f-plot').innerHTML=plotOpts;
  document.getElementById('p-plot').innerHTML=plotOpts;
  const tOpts=(d.photo_tags||[]).map(t=>`<option>${{esc(t)}}</option>`).join('');
  document.getElementById('f-ptag').innerHTML=tOpts;
  document.getElementById('p-tag').innerHTML=tOpts;
  const cropSet=['',...new Set(['고추','벼',...(d.plots||[]).map(p=>p.crop).filter(Boolean),...(d.crop_pnl||[]).map(p=>p.crop).filter(Boolean)])];
  document.getElementById('crop-filter').innerHTML=cropSet.map(c=>`<span class="chip ${{CROP===c?'on':''}}" onclick="CROP='${{esc(c)}}';loadAll()">${{c?esc(c):'전체'}}</span>`).join('');
  document.getElementById('tag-filter').innerHTML=['',...(d.photo_tags||[])].map(t=>`<span class="chip ${{TAG===t?'on':''}}" onclick="TAG='${{esc(t)}}';loadAll()">${{t?esc(t):'전체'}}</span>`).join('');
  refreshStageList();
  // 작년 참고
  const hc=document.getElementById('hint-card');
  if((d.last_year_hints||[]).length){{
    hc.classList.remove('hide');
    document.getElementById('hint-list').innerHTML=d.last_year_hints.map(h=>`<div class="row"><span><span class="pill">${{esc(h.date)}}</span> <b>${{esc(h.crop)}}</b> ${{esc(h.stage)}} — ${{esc(h.work)}}</span></div>`).join('');
  }} else hc.classList.add('hide');
  // 타임라인
  const logs=d.logs||[];
  document.getElementById('log-cnt').textContent=logs.length+'건';
  document.getElementById('timeline').innerHTML=logs.length?logs.map(l=>`<div class="tl-item">
    <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
      <div><span class="pill blue">${{esc(l.date)}}</span> <span class="pill green">${{esc(l.crop||'기타')}}</span> ${{l.stage?`<span class="pill amber">${{esc(l.stage)}}</span>`:''}} ${{l.plot_name?`<span class="pill">${{esc(l.plot_name)}}</span>`:''}} <b>${{esc(l.work)}}</b></div>
      <div>${{l.cost?`<span class="r" style="font-weight:700">${{won(l.cost)}}</span> `:''}}<button class="sm dan" type="button" onclick="delLog(${{l.id}})">삭제</button></div>
    </div>
    <div class="muted" style="font-size:12px;margin-top:2px">${{[l.material,l.qty?l.qty+(l.unit||''):'',l.weather,l.note].filter(Boolean).map(esc).join(' · ')}}</div>
    ${{(l.photos||[]).length?`<div class="thumbs">${{l.photos.map(ph=>`<div class="thumb-box" onclick="openPhoto(${{ph.id}},'${{esc(ph.date+' · '+ph.tag+' '+ph.caption)}}')"><img data-pid="${{ph.id}}" alt=""><div class="tg">${{esc(ph.tag)}}</div></div>`).join('')}}</div>`:''}}
  </div>`).join(''):'<div class="empty">아직 기록된 작업이 없어요. 위에서 첫 일지를 써 보세요!</div>';
  // 사진 모아보기
  const phs=d.photos||[];
  document.getElementById('ph-cnt').textContent=phs.length+'장';
  document.getElementById('photo-grid').innerHTML=phs.length?phs.map(ph=>`<div class="photo-card" onclick="openPhoto(${{ph.id}},'${{esc(ph.date+' · '+ph.tag+' '+ph.caption)}}')"><img data-pid="${{ph.id}}" alt=""><div class="meta"><div><span class="pill ${{ph.tag==='병충해'?'red':'blue'}}">${{esc(ph.tag)}}</span> ${{esc(ph.date)}}</div><div class="muted" style="margin-top:2px">${{esc(ph.plot_name||'')}} ${{esc(ph.caption||'')}}</div></div></div>`).join(''):'<div class="empty">등록된 사진이 없어요.</div>';
  // 손익
  document.getElementById('pnl-list').innerHTML=(d.crop_pnl||[]).length?d.crop_pnl.map(x=>`<div class="row"><div><b>${{esc(x.crop)}}</b> <span class="muted" style="font-size:12px">판매 ${{won(x.sales)}} − 비용 ${{won(x.cost)}}</span></div><b class="${{x.profit>=0?'g':'r'}}">${{x.profit>=0?'+':''}}${{won(x.profit)}}</b></div>`).join(''):'<div class="empty">아직 비용/판매 기록이 없어요.</div>';
  document.getElementById('sales-list').innerHTML=(d.sales||[]).length?d.sales.map(s=>`<div class="row"><div><span class="pill">${{esc(s.date)}}</span> <b>${{esc(s.crop)}}</b> ${{s.qty?s.qty+esc(s.unit||''):''}} ${{esc(s.buyer||'')}}</div><b class="g">+${{won(s.amount)}}</b></div>`).join(''):'<div class="empty">수확·판매 기록이 없어요.</div>';
  // 밭·논
  document.getElementById('plot-list').innerHTML=(d.plots||[]).length?d.plots.map(p=>`<div class="row"><div><b>${{esc(p.name)}}</b> <span class="pill green">${{esc(p.crop||'-')}}</span> <span class="muted" style="font-size:12px">${{p.area_py||0}}평 · ${{p.year}}년 · ${{esc(p.note||'')}}</span></div></div>`).join(''):'<div class="empty">등록된 밭·논이 없어요.</div>';
  hydrateThumbs();
}}
async function uploadFiles(files, date, logId, plotId, tag, caption){{
  for(const f of files){{
    const fd=new FormData();
    fd.append('file', f);
    fd.append('date', date);
    fd.append('log_id', logId||'');
    fd.append('plot_id', plotId||'');
    fd.append('tag', tag);
    fd.append('caption', caption);
    const r=await fetch('/api/farm/photo/upload',{{method:'POST',headers:{{'X-Dash-Pin':PIN}},body:fd}}).then(x=>x.json());
    if(!r.ok) alert((f.name||'사진')+' 업로드 실패: '+(r.msg||'오류'));
  }}
}}
async function saveLog(){{
  const date=document.getElementById('f-date').value;
  const plotId=document.getElementById('f-plot').value;
  const d=await api('/api/farm/log/add',{{
    date, plot_id:plotId,
    crop:document.getElementById('f-crop').value,
    stage:document.getElementById('f-stage').value,
    work:document.getElementById('f-work').value,
    material:document.getElementById('f-mat').value,
    qty:document.getElementById('f-qty').value,
    unit:document.getElementById('f-unit').value,
    cost:document.getElementById('f-cost').value,
    weather:document.getElementById('f-weather').value,
    note:document.getElementById('f-note').value,
    link_money:document.getElementById('f-link-money').checked,
    money_account:document.getElementById('f-acct').value,
    link_todo:document.getElementById('f-link-todo').checked,
  }});
  if(!d.ok){{alert(d.msg||'저장 실패');return;}}
  const files=document.getElementById('f-files').files;
  if(files&&files.length) await uploadFiles(files, date, d.id, plotId, document.getElementById('f-ptag').value, document.getElementById('f-pcap').value);
  ['f-work','f-mat','f-qty','f-cost','f-note','f-pcap'].forEach(id=>document.getElementById(id).value='');
  document.getElementById('f-files').value='';
  loadAll();
}}
async function uploadStandalone(){{
  const files=document.getElementById('p-files').files;
  if(!files||!files.length){{alert('사진을 선택해 주세요.');return;}}
  await uploadFiles(files, document.getElementById('p-date').value, '', document.getElementById('p-plot').value, document.getElementById('p-tag').value, document.getElementById('p-cap').value);
  document.getElementById('p-files').value='';
  document.getElementById('p-cap').value='';
  loadAll();
}}
async function delLog(id){{if(!confirm('이 일지를 삭제할까요?'))return;await api('/api/farm/log/delete',{{id}});loadAll();}}
async function addSale(){{
  const d=await api('/api/farm/sale/add',{{
    date:document.getElementById('s-date').value,
    crop:document.getElementById('s-crop').value,
    qty:document.getElementById('s-qty').value,
    unit:document.getElementById('s-unit').value,
    amount:document.getElementById('s-amt').value,
    buyer:document.getElementById('s-buyer').value,
    link_money:document.getElementById('s-link-money').checked,
  }});
  if(!d.ok){{alert(d.msg||'등록 실패');return;}}
  document.getElementById('s-amt').value='';
  loadAll();
}}
async function addPlot(){{
  const d=await api('/api/farm/plot/add',{{
    name:document.getElementById('pl-name').value,
    area_py:document.getElementById('pl-area').value,
    crop:document.getElementById('pl-crop').value,
    year:YEAR,
    note:document.getElementById('pl-note').value,
  }});
  if(!d.ok){{alert(d.msg||'등록 실패');return;}}
  document.getElementById('pl-name').value='';
  loadAll();
}}
</script></body></html>"""

# ============================================================
# B3. 🏠 스마트팜 (/smartfarm) — 틀만 (DB·API·제어 코드 없음)
# ============================================================
SMARTFARM_HTML = f"""<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>스마트팜 — 준비 중</title>
<style>{_BASE_CSS}</style></head><body><div class="wrap">
<h1>🏠 스마트팜(밭 비닐하우스) — 준비 중 <span class="pill amber">틀만</span></h1>
<div class="sub">2027 시험 하우스(3~4평) 설치 뒤 연결할 자리예요 · 지금은 코드·DB·API 없이 화면 틀만 잡아 뒀어요.</div>
{_PIN_HTML}
<div id="app" class="hide">
  <div class="grid2">
    <div class="card"><h2>🌡️ ① 센서 지금 값</h2><div class="muted">온도 · 습도 · 빛 · 토양 · pH · 물</div><div class="empty">2027 시험 하우스(3~4평) 설치 뒤</div></div>
    <div class="card"><h2>⚙️ ② 자동 제어</h2><div class="muted">환기 · 물주기</div><div class="empty">2027 시험 하우스(3~4평) 설치 뒤</div></div>
    <div class="card"><h2>📈 ③ 기록 그래프</h2><div class="muted">일별·주별 센서 추이</div><div class="empty">2027 시험 하우스(3~4평) 설치 뒤</div></div>
    <div class="card"><h2>🔔 ④ 알림</h2><div class="muted">고온·저온·건조·누수 경보</div><div class="empty">2027 시험 하우스(3~4평) 설치 뒤</div></div>
  </div>
  <div class="card"><div class="muted" style="font-size:12px">메모: 하우스는 밭 쪽(농사용 전기) · 예전 구상 <code>control.ino + Flask(5055)</code> — 나중에 이 화면에 붙일 자리.</div></div>
</div>
</div>
<script>{_PIN_JS}
async function loadAll(){{
  const d=await api('/api/pin_check');
  if(!d.ok){{document.getElementById('pin-msg').textContent=d.msg||'PIN이 틀렸어요.';return;}}
  document.getElementById('pin-bar').classList.add('hide');
  document.getElementById('app').classList.remove('hide');
}}
</script></body></html>"""

# ============================================================
# D. 🩸 혈당 (/sugar) — 2026-12-25 대장 "식전 한 번·밤 한 번, 그래프로"
# ============================================================
SUGAR_HTML = f"""<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>대장 혈당</title>
<style>{_BASE_CSS}
.big{{font-size:22px;font-weight:700;padding:10px 12px;width:100%;text-align:center}}
.slotbtn{{flex:1;padding:12px;font-size:15px}}
.slotbtn.on{{background:#1e3a5f;border-color:var(--b);color:#fff;font-weight:700}}
#chart svg{{width:100%;height:auto;display:block}}
.lg{{display:flex;gap:14px;flex-wrap:wrap;font-size:12px;color:var(--sub);margin-top:6px}}
.lg i{{display:inline-block;width:12px;height:3px;border-radius:2px;margin-right:4px;vertical-align:middle}}
</style></head><body><div class="wrap">
<h1>🩸 대장 혈당</h1>
<div class="sub">식전(아침 공복) · 밤 — 하루 두 번 · <b class="r">100 넘으면 빨강</b> · <b class="b">100 이하 파랑</b>(주식처럼) · 같은 날 같은 때는 다시 넣으면 고쳐져요 · 저장: 다운로드/대장/생활/daejang_life.db</div>
{_PIN_HTML}
<div id="app" class="hide">
  <div class="card">
    <h2>✏️ 오늘 기록</h2>
    <div style="display:flex;gap:8px;margin-bottom:8px"><button type="button" class="slotbtn" data-s="식전" onclick="pick('식전')">🌅 식전</button><button type="button" class="slotbtn" data-s="밤" onclick="pick('밤')">🌙 밤</button></div>
    <div class="form-grid">
      <div class="fld" style="grid-column:span 2"><label>혈당 (mg/dL)</label><input id="g-val" class="big" type="number" inputmode="numeric" min="20" max="600" placeholder="예: 112"></div>
      <div class="fld"><label>날짜</label><input id="g-date" type="date"></div>
      <div class="fld"><label>메모(선택)</label><input id="g-memo" placeholder="예: 회식, 운동, 약 거름" maxlength="200"></div>
      <button class="pri" type="button" onclick="save()" style="padding:12px">저장</button>
    </div>
    <div class="muted" id="g-msg" style="font-size:12px;margin-top:6px"></div>
  </div>
  <div class="grid4" id="kpi"></div>
  <div class="card">
    <h2>📈 그래프 <span class="chips" style="margin:0" id="per"></span></h2>
    <div id="chart"></div>
    <div class="lg"><span><i style="background:#e2e8f0"></i>식전(실선)</span><span><i style="background:#94a3b8"></i>밤(점선)</span><span><b class="r">●</b> 100 넘음</span><span><b class="b">●</b> 100 이하</span><span>흰 선 = 100</span><span class="y">노란 점선 = 목표 상한 200</span></div>
  </div>
  <div class="card"><details><summary style="cursor:pointer;font-weight:600">🗒️ 기록 목록 (<span id="cnt">0</span>)</summary><div id="list" style="margin-top:8px"></div></details></div>
</div>
</div>
<script>{_PIN_JS}
let SLOT='', DAYS=30, D=null;
const kst=()=>new Date(Date.now()+9*3600e3);
function pick(s){{SLOT=s;document.querySelectorAll('.slotbtn').forEach(b=>b.classList.toggle('on',b.dataset.s===s));}}
function initForm(){{const n=kst();document.getElementById('g-date').value=n.toISOString().slice(0,10);pick(n.getUTCHours()<15?'식전':'밤');}}
async function loadAll(){{
  const d=await api('/api/sugar',{{days:DAYS}});
  if(!d.ok){{document.getElementById('pin-msg').textContent=d.msg||'PIN이 틀렸어요.';return;}}
  if(!D)initForm();
  D=d;
  document.getElementById('pin-bar').classList.add('hide');
  document.getElementById('app').classList.remove('hide');
  render();
}}
async function save(){{
  const v=document.getElementById('g-val').value;
  if(!v){{document.getElementById('g-msg').textContent='숫자를 넣어 주세요.';return;}}
  const r=await api('/api/sugar/add',{{date:document.getElementById('g-date').value,slot:SLOT,value:v,memo:document.getElementById('g-memo').value}});
  if(!r.ok){{document.getElementById('g-msg').textContent=r.msg||'저장 실패';return;}}
  document.getElementById('g-msg').textContent=`✅ ${{r.date}} ${{r.slot}} ${{r.value}} 저장`;
  document.getElementById('g-val').value='';document.getElementById('g-memo').value='';
  loadAll();
}}
async function del(id){{if(!confirm('이 기록을 지울까요?'))return;await api('/api/sugar/del',{{id}});loadAll();}}
const LINE=100;   // ★ 12-25 대장 "100 기준, 주식처럼 — 넘으면 빨강, 100 포함 아래면 파랑"
const GOAL=[100,200];   // ★ 12-25 대장 "우선 목표는 100~200 사이" — 색은 100 기준 그대로, 목표 안 비율·200 선만 더함
function col(v){{return v>LINE?'r':'b';}}
function render(){{
  const S=D.stats||{{}},k=(lbl,val,hint,c)=>`<div class="kpi"><div class="lbl">${{lbl}}</div><div class="val ${{c||''}}">${{val??'-'}}</div><div class="hint">${{hint}}</div></div>`;
  const a=S['식전']||{{}},b=S['밤']||{{}},mins=[a.min,b.min].filter(x=>x!=null),mn=mins.length?Math.min(...mins):null;
  const d30=new Date(new Date(D.today+'T00:00:00Z').getTime()-29*864e5).toISOString().slice(0,10),r30=(D.rows||[]).filter(r=>r.date>=d30);
  const inGoal={{n:r30.length,ok:r30.filter(r=>r.value>=GOAL[0]&&r.value<=GOAL[1]).length,hi:r30.filter(r=>r.value>GOAL[1]).length}};
  document.getElementById('kpi').innerHTML=
    k('🌅 식전 7일 평균',a.avg7,`30일 평균 ${{a.avg30??'-'}} · ${{a.n||0}}번`,a.avg7?col(a.avg7):'')+
    k('🌙 밤 7일 평균',b.avg7,`30일 평균 ${{b.avg30??'-'}} · ${{b.n||0}}번`,b.avg7?col(b.avg7):'')+
    k('30일 최고',Math.max(a.max||0,b.max||0)||'-','식전·밤 중',(a.max||b.max)?col(Math.max(a.max||0,b.max||0)):'')+
    k('30일 최저',mn??'-','80 밑이면 저혈당 조심',mn!=null?col(mn):'')+
    k('🎯 목표 안 (100~200)',inGoal.n?Math.round(inGoal.ok/inGoal.n*100)+'%':'-',`최근 30일 ${{inGoal.ok}}/${{inGoal.n}}번 · 200 넘음 ${{inGoal.hi}}번`,inGoal.n?(inGoal.ok/inGoal.n>=0.7?'g':'y'):'');
  document.getElementById('per').innerHTML=[[14,'2주'],[30,'1달'],[90,'3달'],[365,'1년']].map(([n,t])=>`<span class="chip ${{n===DAYS?'on':''}}" onclick="DAYS=${{n}};loadAll()">${{t}}</span>`).join('');
  chart();
  const rows=(D.rows||[]).slice().reverse();
  document.getElementById('cnt').textContent=rows.length;
  document.getElementById('list').innerHTML=rows.map(r=>`<div class="row"><span>${{esc(r.date)}} ${{r.slot==='식전'?'🌅':'🌙'}} ${{esc(r.slot)}} <b class="${{col(r.value)}}">${{r.value}}</b> <span class="muted">${{esc(r.memo||'')}}</span></span><button class="sm dan" onclick="del(${{r.id}})">지우기</button></div>`).join('')||'<div class="empty">아직 기록이 없어요</div>';
}}
function chart(){{
  const W=720,H=300,L=46,R=10,T=10,B=32,rows=D.rows||[];
  const end=new Date(D.today+'T00:00:00Z'),start=new Date(end.getTime()-(D.days-1)*864e5);
  const vals=rows.map(r=>r.value),ymin=Math.min(60,...vals)-5,ymax=Math.max(220,...vals)+10;
  const x=ds=>L+(new Date(ds+'T00:00:00Z')-start)/864e5/Math.max(1,D.days-1)*(W-L-R);
  const y=v=>T+(ymax-v)/(ymax-ymin)*(H-T-B);
  let g=`<svg viewBox="0 0 ${{W}} ${{H}}" xmlns="http://www.w3.org/2000/svg">`;
  g+=`<rect x="${{L}}" y="${{T}}" width="${{W-L-R}}" height="${{y(LINE)-T}}" fill="#f87171" opacity=".06"/><rect x="${{L}}" y="${{y(LINE)}}" width="${{W-L-R}}" height="${{H-B-y(LINE)}}" fill="#60a5fa" opacity=".06"/>`;
  for(let v=Math.ceil(ymin/40)*40;v<=ymax;v+=40)g+=`<line x1="${{L}}" x2="${{W-R}}" y1="${{y(v)}}" y2="${{y(v)}}" stroke="#2a2d3a"/><text x="${{L-6}}" y="${{y(v)+4}}" fill="#94a3b8" font-size="17" text-anchor="end">${{v}}</text>`;
  const step=Math.max(1,Math.round(D.days/6));
  for(let i=0;i<D.days;i+=step){{const dt=new Date(start.getTime()+i*864e5).toISOString().slice(0,10);g+=`<text x="${{x(dt)}}" y="${{H-6}}" fill="#94a3b8" font-size="17" text-anchor="middle">${{dt.slice(5).replace('-','/')}}</text>`;}}
  g+=`<line x1="${{L}}" x2="${{W-R}}" y1="${{y(GOAL[1])}}" y2="${{y(GOAL[1])}}" stroke="#facc15" stroke-width="1.5" stroke-dasharray="8 6" opacity=".8"/><text x="${{W-R-4}}" y="${{y(GOAL[1])-6}}" fill="#facc15" font-size="17" text-anchor="end">목표 200</text>`;
  g+=`<line x1="${{L}}" x2="${{W-R}}" y1="${{y(LINE)}}" y2="${{y(LINE)}}" stroke="#e2e8f0" stroke-width="1.5" opacity=".55"/><text x="${{W-R-4}}" y="${{y(LINE)-6}}" fill="#e2e8f0" font-size="17" text-anchor="end" opacity=".7">100</text>`;
  for(const [sl,c,dash] of [['식전','#e2e8f0',''],['밤','#94a3b8','7 6']]){{
    const p=rows.filter(r=>r.slot===sl);
    if(p.length>1)g+=`<polyline fill="none" stroke="${{c}}" stroke-width="2" stroke-dasharray="${{dash}}" opacity=".6" points="${{p.map(r=>x(r.date)+','+y(r.value)).join(' ')}}"/>`;
    g+=p.map(r=>`<circle cx="${{x(r.date)}}" cy="${{y(r.value)}}" r="${{D.days>120?3:5.5}}" fill="${{r.value>LINE?'#f87171':'#60a5fa'}}"><title>${{r.date}} ${{sl}} ${{r.value}}${{r.memo?' · '+r.memo:''}}</title></circle>`).join('');
  }}
  if(!rows.length)g+=`<text x="${{W/2}}" y="${{H/2}}" fill="#94a3b8" font-size="14" text-anchor="middle">기록을 넣으면 여기에 그래프가 그려져요</text>`;
  document.getElementById('chart').innerHTML=g+'</svg>';
}}
</script></body></html>"""
