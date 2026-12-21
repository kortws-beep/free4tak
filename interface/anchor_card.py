"""
anchor_card.py — 대시보드(/picks)·손님 화면(:5100) 공용 '⚓ 미국 닻' 카드 CSS·JS (2026-12-22)
================================================================
대장: "손님 화면도 같이 반영되어야 해 — 내 정보들은 모두 빼고 나머진 같아야 해. 따로 관리하면 복잡해져."
→ 이 파일 한 곳만 고치면 picks_view.py와 guest_view.py가 같이 바뀐다.
→ guest=True면 글씨를 조금 키우고, 내부 메모(theme 등)와 우리끼리 용어를 뺀다.
"""


def css(guest: bool = False) -> str:
    sz = (
        {"head": "16px", "mv": "17px", "sub": "13px", "chip": "14px", "stat": "12px", "pill": "12px", "lbl": "13px"}
        if guest else
        {"head": "13px", "mv": "14px", "sub": "10px", "chip": "11.5px", "stat": "10px", "pill": "10px", "lbl": "10px"}
    )
    return (
        f".an-top{{display:flex;justify-content:space-between;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px;font-size:{sz['pill']};color:var(--sub)}}"
        f".an-pill{{display:inline-block;font-size:{sz['pill']};padding:1px 7px;border-radius:999px;border:1px solid var(--bd);background:rgba(15,17,23,.55);color:var(--sub);vertical-align:middle}}"
        ".an-pill.up{color:var(--g);border-color:var(--g);font-weight:700}"
        ".an-pill.dn{color:var(--r);border-color:var(--r);font-weight:700}"
        ".an-pill.smr{color:#60a5fa;border-color:#2563eb;background:#101c33;font-weight:700}"
        f".an-pill.key{{font-family:ui-monospace,monospace;font-size:{sz['pill']};color:var(--tx)}}"
        ".an-item{padding:8px 0 7px 8px;border-top:1px solid var(--bd);border-left:3px solid transparent}"
        ".an-item.up{border-left-color:var(--g)}"
        ".an-item.dn{border-left-color:var(--r)}"
        ".an-item.smr{border-left-color:#3b82f6}"
        ".an-item.quiet{opacity:.74}"
        ".an-head{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}"
        f".an-left{{display:flex;align-items:center;gap:5px;flex-wrap:wrap;font-size:{sz['head']}}}"
        f".an-right{{display:flex;align-items:center;gap:5px;font-size:{sz['head']};font-variant-numeric:tabular-nums}}"
        f".an-mv{{font-size:{sz['mv']};font-weight:700}}"
        f".an-subline{{font-size:{sz['sub']};color:var(--sub);margin:2px 0 5px}}"
        ".an-chips{display:flex;flex-wrap:wrap;gap:5px;margin:2px 0 4px}"
        f".an-chip{{display:inline-flex;align-items:center;gap:4px;padding:3px 7px;border-radius:7px;background:rgba(15,17,23,.5);border:1px solid var(--bd);font-size:{sz['chip']};line-height:1.3}}"
        ".an-chip.ex{opacity:.82}"
        ".an-chip.hit-up{border-color:var(--g)}"
        ".an-chip.hit-dn{border-color:var(--r)}"
        ".an-chip .lv{font-weight:700;font-variant-numeric:tabular-nums}"
        f".an-stat{{font-size:{sz['stat']};padding:0 5px;border-radius:4px;background:rgba(148,163,184,.16);color:var(--sub);font-variant-numeric:tabular-nums;white-space:nowrap}}"
        f".an-lbl{{font-size:{sz['lbl']};color:var(--sub);margin-top:4px}}"
    )


def js(guest: bool = False) -> str:
    empty_txt = "오늘은 기록이 없어요" if guest else "이날 기록엔 닻 없음(12-06 신설)"
    err_live = "지금 등락을 못 받았어요" if guest else "지금 등락 못 받음"
    ex_lbl = "📊 지난 1년 같이 움직인 종목" if guest else "📊 같이 움직인 종목(1년 데이터)"
    alone_title = "미국 시장 전체 평균을 뺀 움직임" if guest else "QQQ·SMH 평균을 뺀 혼자 움직임"
    foot_note = (
        "배지 = 지난 1년 기준(방향 맞은 비율 · 시장 대비 %p) · 종목 옆 색 숫자 = 지금/프리장 등락 · 🌀 여러 종목과 공통으로 크게 출렁이는 종목"
        if guest else
        "배지 = 1년 검증(방향 맞은 비율 · 시장 대비 %p) · 종목 옆 색 숫자 = 프리장/지금 등락 · 🌀 여러 닻 공통(고베타)"
    )
    sub_theme = "''" if guest else "(a.theme?' · '+esc(a.theme):'')"
    live_fmt = (
        "`이름 옆 숫자 = ${L.session} ${L.at} 지금 등락`"
        if guest else
        "`한국 등락 = ${L.session} ${L.at} (1분 캐시)`"
    )
    live_err = (
        f"'{err_live}'"
        if guest else
        f"'{err_live}: '+L.err"
    )
    return f""" const A=[...(d.anchor||[])].sort((x,y)=>{{
  const ax=x.raw==null?-1:Math.abs(+x.raw),ay=y.raw==null?-1:Math.abs(+y.raw);
  if(ay!==ax)return ay-ax;
  return (x.sig?0:1)-(y.sig?0:1);
 }});
 const statBadge=k=>(k.hit!=null||k.close!=null)?`<span class="an-stat" title="1년 검증: 닻 방향 맞은 비율 · 시장 대비 종가 %p">${{k.hit!=null?k.hit+'%':''}}${{k.hit!=null&&k.close!=null?' · ':''}}${{k.close!=null?sg(k.close)+(+k.close).toFixed(1)+'%p':''}}</span>`:'';
 const chip=(k,isEx)=>`<span class="an-chip${{isEx?' ex':''}}" data-cc="${{esc(k.code)}}"><span class="an-nm">${{!isEx?'':(k.beta?'🌀':'')}}${{esc(k.name)}}</span><span class="lv" data-c="${{esc(k.code)}}"></span>${{statBadge(k)}}</span>`;
 const hasSmr=A.some(a=>a.key==='SMR'||String(a.name||'').includes('뉴스케일'));
 const smrNote=hasSmr?'':'<div class="an-subline">🆕 뉴스케일(SMR) 닻은 다음 06:00 계산부터 자동으로 표시돼요.</div>';
 document.getElementById('an').innerHTML=d.anchor_err?`<div class="warn">계산 오류: ${{esc(d.anchor_err)}}</div>`:(A.length?`<div class="an-top"><span id="anl">지금 등락 불러오는 중…</span><span class="an-pill">어젯밤 큰 움직임 순</span></div>`+smrNote+A.map(a=>{{
  const isSmr=a.key==='SMR'||String(a.name||'').includes('뉴스케일');
  const sigCls=a.sig==='up'?'up':(a.sig==='down'?'dn':'');
  const sigTxt=a.sig==='up'?'⭐ 순풍':(a.sig==='down'?'🔻 역풍':'· 조용');
  const kr=(a.kr||[]).map(k=>chip(k,false)).join('');
  const ex=(a.extra||[]).map(k=>chip(k,true)).join('');
  const cls=['an-item',sigCls||'quiet',(!sigCls&&isSmr)?'smr':''].filter(Boolean).join(' ');
  const mv=a.raw!=null?`<span class="an-mv">${{pc(a.raw)}}</span>`:'<span class="small">시세 없음</span>';
  const alone=a.alone!=null?`<span class="an-pill" title="{alone_title}">혼자 ${{pc(a.alone)}}</span>`:'';
  return `<div class="${{cls}}" data-asig="${{esc(a.sig||'')}}">
   <div class="an-head">
    <span class="an-left"><span class="an-pill ${{sigCls}}">${{sigTxt}}</span><b>${{esc(a.name)}}</b><span class="an-pill key">${{esc(a.key||'')}}</span>${{isSmr?'<span class="an-pill smr">신규 SMR</span>':''}}</span>
    <span class="an-right">${{mv}}${{alone}}</span>
   </div>
   <div class="an-subline">${{a.date?esc(a.date)+' 미국장 · ':''}}${{a.idio?'혼자 움직임 기준 ':'등락 기준 '}}±${{a.th}}%${{{sub_theme}}}</div>
   <div class="an-chips">${{kr}}</div>`+(ex?`<div class="an-lbl">{ex_lbl}</div><div class="an-chips">${{ex}}</div>`:'')+`</div>`;}}).join('')+
  `<div class="small" style="margin-top:6px">{foot_note}${{A[0]&&A[0].extra_date?' · 통계 '+esc(A[0].extra_date)+' 기준':''}}</div>`
  :'<div class="small">{empty_txt}</div>');
 if(A.length&&!d.anchor_err)fetch('api/anchor_live?t='+Date.now(),{{cache:'no-store'}}).then(r=>r.json()).then(L=>{{
  const q=L.q||{{}};
  document.querySelectorAll('.lv').forEach(e=>{{
   const v=q[e.dataset.c];
   if(v&&v.chg!=null){{
    e.innerHTML=pc(v.chg);
    const wrap=e.closest('.an-chip');
    const item=e.closest('.an-item');
    const sig=item?item.dataset.asig:'';
    if(wrap&&sig==='up'&&+v.chg>0)wrap.classList.add('hit-up');
    else if(wrap&&sig==='down'&&+v.chg<0)wrap.classList.add('hit-dn');
   }}
  }});
  const el=document.getElementById('anl');if(el)el.textContent=L.err?({live_err}):{live_fmt};
 }}).catch(()=>{{const el=document.getElementById('anl');if(el)el.textContent='{err_live}';}});"""
