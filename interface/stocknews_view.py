"""
stocknews_view.py — 대시보드 '📰 종목' 화면: 종목 뉴스 이력·키워드 검색·강세 종목+뉴스 (2026-12-13, 대장)
================================================================
대장 3년 전 엑셀 두 개를 대시보드로:
  ① '특징주DB' — 종목명·키워드 검색하면 이력이 쫘악(2019~2025 대장 수기 + 한투 뉴스 장부)
  ② '오늘의 시세 불러오기' — 강세 종목 순 + 종목마다 최신 뉴스 한 줄
데이터 = intelligence/news_ledger.py (resolve·history·keyword·movers). 읽기 전용, 매매 안 함.
"""

HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>종목 뉴스 이력</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8;--g:#4ade80;--r:#f87171;--y:#facc15;--b:#60a5fa;--p:#c084fc}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:18px;margin:6px 0 2px}.sub{color:var(--sub);font-size:12px;margin-bottom:8px}
 .tabs{display:flex;gap:6px;margin:6px 0 10px}.tabs button{flex:1;background:var(--card);color:var(--sub);border:1px solid var(--bd);border-radius:10px;padding:9px 4px;font-size:14px}
 .tabs button.on{color:var(--tx);border-color:var(--tx);font-weight:700}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;margin-bottom:10px}
 .q{display:flex;gap:6px}.q input{flex:1;min-width:0;background:#0b0d14;color:var(--tx);border:1px solid var(--bd);border-radius:8px;padding:10px;font-size:16px}
 .q button{background:var(--b);color:#0b0d14;border:0;border-radius:8px;padding:0 16px;font-size:15px;font-weight:700}
 .pick{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}.pick a{font-size:13px;color:var(--b);border:1px solid var(--bd);border-radius:8px;padding:4px 8px;text-decoration:none;cursor:pointer}
 .row{padding:8px 0;border-top:1px solid var(--bd);font-size:14px;line-height:1.45}.row:first-child{border-top:0}
 .meta{font-size:11px;color:var(--sub)}.manual{color:var(--y)}.nm{color:var(--b);cursor:pointer;font-weight:700}
 .up{color:var(--r)}.dn{color:var(--b)}.year{font-size:12px;color:var(--p);margin:10px 0 2px;font-weight:700}
 .mv{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;padding:8px 0;border-top:1px solid var(--bd);font-size:14px}
 .mv .p{font-weight:700;text-align:right;min-width:64px}
 .empty{color:var(--sub);font-size:13px;padding:8px 0}
 .txt{display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;cursor:pointer}.txt.open{display:block}
</style></head><body>
<h1>📰 종목 뉴스 이력</h1>
<div class="sub">대장 엑셀 두 개(특징주DB · 오늘의 시세)를 화면으로 — 대장 수기 특징주 2019~2025 + 한투 뉴스 장부(12-11~, 10분마다). 매매 신호 아님.</div>
<div class="tabs"><button data-t="stock" class="on">🔎 종목</button><button data-t="kw">🔤 키워드</button><button data-t="mv">📈 강세+뉴스</button></div>
<div id="p-stock">
 <div class="card"><div class="q"><input id="qs" placeholder="종목명 또는 코드 (예: 디아이, 두산, 000660)" enterkeyhint="search"><button id="bs">찾기</button></div><div class="pick" id="picks"></div></div>
 <div class="card" id="hist"><div class="empty">종목을 찾으면 2019년 대장 기록부터 오늘 뉴스까지 이력이 나와요.</div></div>
</div>
<div id="p-kw" style="display:none">
 <div class="card"><div class="q"><input id="qk" placeholder="키워드 (예: 유리기판, 공급계약, FDA, 자사주)" enterkeyhint="search"><button id="bk">찾기</button></div></div>
 <div class="card" id="kwres"><div class="empty">이유·뉴스 제목에 키워드가 들어간 기록을 찾아요(2글자 이상).</div></div>
</div>
<div id="p-mv" style="display:none"><div class="card" id="mvres"><div class="empty">불러오는 중…</div></div></div>
<script>
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const pct=p=>p==null||p===''?'':`<b class="${+p>=0?'up':'dn'}">${+p>=0?'+':''}${(+p).toFixed(2)}%</b> `;
const J=u=>fetch(u+(u.includes('?')?'&':'?')+'t='+Date.now(),{cache:'no-store'}).then(r=>r.json());
function tab(t){document.querySelectorAll('.tabs button').forEach(b=>b.classList.toggle('on',b.dataset.t===t));
 ['stock','kw','mv'].forEach(x=>document.getElementById('p-'+x).style.display=x===t?'':'none');
 if(t==='mv'&&!window._mv)loadMv();try{localStorage.setItem('sn_tab',t)}catch(e){}}
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>tab(b.dataset.t));
function rows(list,withName){if(!list.length)return '<div class="empty">기록 없음</div>';let y='',h='';
 list.forEach(x=>{const yy=x.date.slice(0,4);if(yy!==y){y=yy;h+=`<div class="year">${yy}</div>`}
  h+=`<div class="row">${withName&&x.name?`<span class="nm" data-n="${esc(x.code||x.name)}">${esc(x.name)}</span> `:''}<span class="txt">${pct(x.pct)}${esc(x.text)}</span>
   <div class="meta"><span class="${x.kind==='manual'?'manual':''}">${esc(x.src)}</span> · ${esc(x.date)} ${esc(x.time)}</div></div>`});return h}
function bindTxt(el){el.querySelectorAll('.txt').forEach(t=>t.onclick=()=>t.classList.toggle('open'))}
function bindNames(el){bindTxt(el);el.querySelectorAll('.nm').forEach(a=>a.onclick=()=>{document.getElementById('qs').value=a.dataset.n.split(',')[0];tab('stock');findStock()})}
function findStock(code){const q=code||document.getElementById('qs').value.trim();if(!q)return;
 const el=document.getElementById('hist');el.innerHTML='<div class="empty">찾는 중…</div>';
 J('api/stocknews/stock?q='+encodeURIComponent(q)).then(d=>{
  document.getElementById('picks').innerHTML=(d.matches||[]).length>1?d.matches.map(m=>`<a data-c="${m[0]}">${esc(m[1])} ${m[0]}</a>`).join(''):'';
  document.querySelectorAll('#picks a').forEach(a=>a.onclick=()=>findStock(a.dataset.c));
  if(!d.code){el.innerHTML='<div class="empty">종목을 못 찾았어요</div>';return}
  const n=d.items.filter(x=>x.kind==='manual').length;
  el.innerHTML=`<b>${esc(d.name)}</b> <span class="meta">${d.code} · 기록 ${d.items.length}건(대장 수기 ${n} · 뉴스 ${d.items.length-n})</span>`+rows(d.items,false);bindTxt(el)});}
function findKw(){const q=document.getElementById('qk').value.trim();if(q.length<2)return;const el=document.getElementById('kwres');el.innerHTML='<div class="empty">찾는 중…</div>';
 J('api/stocknews/keyword?q='+encodeURIComponent(q)).then(d=>{el.innerHTML=`<span class="meta">'${esc(q)}' ${d.items.length}건 — 종목 이름 누르면 그 종목 이력</span>`+rows(d.items,true);bindNames(el)})}
function loadMv(){window._mv=1;J('api/stocknews/movers').then(d=>{const el=document.getElementById('mvres');
 el.innerHTML=`<span class="meta">${esc(d.date)} 종가 기준(전 거래일 ${esc(d.prev)} 대비) · 거래대금 50억↑ 강세 순 · 뉴스는 한투 장부 최근 한 줄 — 이름 누르면 이력</span>`+
  (d.rows||[]).map(r=>`<div class="mv"><span class="p up">${r.pct>=0?'+':''}${r.pct.toFixed(2)}%</span><span><span class="nm" data-n="${esc(r.code||r.name)}">${esc(r.name)}</span> <span class="meta">${(+r.close).toLocaleString()}원 · ${Math.round(r.value/1e8).toLocaleString()}억</span>
   <div class="meta">${r.news?`📰 ${esc(r.news.text)} <i>(${esc(r.news.src)} ${esc(r.news.date.slice(5))} ${esc(r.news.time)})</i>`:'뉴스 장부에 없음'}</div></span></div>`).join('');bindNames(el)})}
document.getElementById('bs').onclick=()=>findStock();document.getElementById('bk').onclick=findKw;
document.getElementById('qs').onkeydown=e=>{if(e.key==='Enter')findStock()};document.getElementById('qk').onkeydown=e=>{if(e.key==='Enter')findKw()};
const P=new URLSearchParams(location.search);let t0='stock';try{t0=localStorage.getItem('sn_tab')||'stock'}catch(e){}
if(P.get('q')){document.getElementById('qs').value=P.get('q');t0='stock';findStock()}if(P.get('kw')){document.getElementById('qk').value=P.get('kw');t0='kw';findKw()}
tab(t0);
</script></body></html>"""
