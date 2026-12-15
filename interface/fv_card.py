"""
fv_card.py — 💎 적정주가 3눈금 카드 · 📒 특징주 한 줄 (화면 조각, 2026-12-15)
================================================================
대시보드 📰 종목(종목 하나 자세히) · 🎯 후보 · 손님 화면(:5100) 세 곳이 같이 씀.
  FV_JS    — fvCard(fv)(3눈금 자세히) · fvBadge(fv)(딱지 한 줄) 함수
  EXTRA_JS — 후보 화면의 종목 줄(.pl[data-c]) 아래에 '딱지 + 최근 특징주 한 줄'을 붙임(누르면 자세히)
             데이터 = api/picks_extra (대시보드·손님 화면 같은 함수). 우리 보유·등록·출처 문구는 안 들어감.
"""

CSS = """
.fx{font-size:12px;color:var(--sub,#94a3b8);margin:-2px 0 6px 18px;cursor:pointer;line-height:1.45}
.fx .fd{display:none;margin-top:4px;padding:6px 8px;border-left:2px solid var(--bd,#2a2d3a)}.fx.open .fd{display:block}
.fvc{background:#0b0d14;border:1px solid var(--bd,#2a2d3a);border-radius:10px;padding:8px 10px;margin:8px 0;font-size:13px;line-height:1.55}
.fvc .h{font-weight:700;margin-bottom:2px}.fvc .m{color:var(--sub,#94a3b8);font-size:11px}
.gp{color:#f87171}.gm{color:#60a5fa}
"""

FV_JS = r"""
const _w=v=>v==null?'-':Math.round(v).toLocaleString()+'원';
const _g=v=>v==null?'':` <span class="${v>0?'gp':(v<0?'gm':'')}">(${v>0?'+':''}${(+v).toFixed(1)}%)</span>`;
const _r=(raw,rel)=>raw==null?'':_g(raw)+(rel!=null&&rel!==raw?` <span class="m">평균 대비 ${rel>0?'+':''}${(+rel).toFixed(0)}%</span>`:'');
function fvBadge(f){if(!f)return '';const g=(f.grade||'').split(' ');
 return `${g[0]||''} ${g.slice(1).join(' ')}${f.gap_med!=null?` <span class="m">평균 대비</span>${_g(f.gap_med)}`:''}${f.flags?' '+f.flags:''}`}
function fvCard(f){if(!f)return '';const e=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 const op=f.fv_op!=null?`${_w(f.fv_op)}${_r(f.gap_op,f.rel_op)} <span class="m">— ${e(f.op_src)} 영업이익 ${f.op_base!=null?Math.round(f.op_base).toLocaleString()+'억':''} × ${f.op_mult}배(${e(f.mult_basis)})</span>`
  :'<span class="m">계산 안 함(적자·지주사·금융이거나 이익 정보 없음)</span>';
 const sr=f.fv_srim!=null?`${_w(f.fv_srim)}${_r(f.gap_srim,f.rel_srim)} <span class="m">— BPS ${_w(f.bps)} · ROE ${(+f.roe_base).toFixed(1)}%</span>`
  :'<span class="m">계산 안 함(ROE 0 이하·자본 정보 없음)</span>';
 const cs=f.fv_cons!=null?`${_w(f.fv_cons)}${_r(f.gap_cons,f.rel_cons)} <span class="m">— ${e(f.cons_date)} 기준 평균</span>`:'<span class="m">증권사 목표가 없음(커버리지 밖)</span>';
 return `<div class="fvc"><div class="h">💎 적정주가 3눈금 · ${fvBadge(f)}</div>
 <div class="m">${e(f.date)} 계산 · 기준가 ${_w(f.price)}(계산 때 네이버 가격 — 장중 급등락 반영 안 됨) · 참고 지표(매매 신호 아님)<br>딱지는 '평균 대비'로 판정 — 눈금마다 원래 기울기가 달라서(S-RIM은 늘 낮게, 증권사 목표가는 늘 높게)</div>
 ① 영업이익 배수: ${op}<br>② 자산+초과이익(S-RIM): ${sr}<br>③ 증권사 목표가${f.cons_src?'('+e(f.cons_src)+')':''}: ${cs}
 ${f.gap_op!=null&&f.gap_op>300?'<div class="m">⚡ 영업이익 적정가가 현재가의 4배 넘음 — 이익 급변(기저효과·사이클)일 때 나오는 극단값, 그대로 믿지 말 것</div>':''}
 ${(f.flags||'').includes('🔺')?'<div class="m">🔺 이익이 작년의 두 배 넘게 느는 중 — 사이클 꼭지일 땐 배수가 가장 싸 보임(주의)</div>':''}</div>`}
"""

REP_JS = r"""
function repLine(r){if(!r)return '';return `🧾 ✅${(r.good||[]).length} ⚠️${(r.warn||[]).length}`}
function repCard(r){if(!r)return '';const e=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
 const li=(a,ic)=>(a||[]).map(x=>`<div>${ic} ${e(x)}</div>`).join('');
 const bt=(r.brokers||[]).length?`<details><summary class="m">증권사별 최근 의견 ${r.brokers.length}곳</summary>`+
  r.brokers.map(b=>`<div class="m">${e(b[1])} ${e(b[0])} ${e(b[2])} ${(+b[3]).toLocaleString()}원</div>`).join('')+'</details>':'';
 return `<div class="fvc"><div class="h">🧾 객관 평가서 — 증권사 평가 × 우리 3눈금</div>
 ${r.agree?`<div><b>${e(r.agree)}</b></div>`:''}${li(r.good,'✅')}${li(r.warn,'⚠️')}${li(r.info,'·')}${bt}
 <div class="m">참고 근거(매매 신호 아님) — 증권사 목표가는 최근 6개월 증권사별 최신 1건(한투)</div></div>`}
"""

EXTRA_JS = FV_JS + REP_JS + r"""
(function(){let tries=0;
 function run(){const els=[...document.querySelectorAll('.pl[data-c]')];
  if(!els.length){if(++tries<20)setTimeout(run,500);return}
  fetch('api/picks_extra?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(X=>{
   const D=X.d||{},e=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
   els.forEach(el=>{const x=D[el.dataset.c];const row=el.closest('.row');if(!x||!row||row.nextElementSibling?.classList.contains('fx'))return;
    const ft=(x.feat||[])[0];
    const line=[x.fv?fvBadge(x.fv):'',x.rep?repLine(x.rep):'',ft?`📒 ${e(ft.date.slice(5))} ${e(ft.head)}`:''].filter(Boolean).join(' · ');
    if(!line)return;
    const det=(x.rep?repCard(x.rep):'')+(x.fv?fvCard(x.fv):'')+(x.feat||[]).map(f=>`<div>📒 <b>${e(f.date)}</b> ${e(f.reason)}</div>`).join('');
    row.insertAdjacentHTML('afterend',`<div class="fx">${line}<div class="fd">${det}</div></div>`);
    row.nextElementSibling.onclick=function(){this.classList.toggle('open')};});
  }).catch(()=>{});}
 run();})();
"""


def inject(html: str) -> str:
    """후보 화면 HTML에 CSS·스크립트를 끼움."""
    return html.replace("</style>", CSS + "</style>", 1).replace("</body>", "<script>" + EXTRA_JS + "</script></body>", 1)
