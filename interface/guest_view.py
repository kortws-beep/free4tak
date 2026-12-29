"""
guest_view.py — 손님(큰형님)용 '오늘의 후보' 화면 (2026-12-09, interface/guest_dashboard.py가 보여 줌)
================================================================
우리 🎯 후보(picks_view.py)와 같은 데이터·같은 종목. 다른 점: 대장 보유 표시 없음 · 글씨 크게 · 카드마다 '이게 뭔가요 /
어떻게 보나요' 설명을 자세히 · 우리끼리 쓰는 말(리나 명령·봇 이름·대장 추정)은 뺌. 정보만 — 매매 권유 아님.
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
<meta name="theme-color" content="#111827"><title>오늘의 관심 종목</title>
<style>
 :root{--bg:#111827;--card:#1f2937;--bd:#374151;--tx:#f3f4f6;--sub:#cbd5e1;--g:#f87171;--r:#60a5fa;--y:#fde047;--hint:#0b3b2e}
 *{box-sizing:border-box}
 body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR','Malgun Gothic',sans-serif;padding:8px 16px 48px;font-size:17px;line-height:1.55}
 h1{font-size:24px;margin:8px 0 4px}.sub{color:var(--sub);font-size:15px;margin-bottom:10px}
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:14px}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:16px}
 h2{font-size:20px;margin:0 0 6px}
 .why{font-size:15px;color:var(--sub);margin-bottom:6px}
 details.how{margin:0 0 10px;background:#162231;border-radius:10px;padding:8px 12px}
 details.how summary{cursor:pointer;font-size:15px;color:var(--y)}
 details.how div{font-size:15px;color:var(--tx);margin-top:6px}
 .row{display:flex;justify-content:space-between;flex-wrap:wrap;gap:4px 10px;padding:9px 0;border-top:1px solid var(--bd);font-size:17px}
 .row b{font-weight:700}.small{font-size:14px;color:var(--sub)}.p{color:var(--g);font-weight:700}.m{color:var(--r);font-weight:700}
 .warn{color:var(--y);font-size:15px;margin:6px 0}
 .guide{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:14px 16px;margin:8px 0 14px;font-size:16px}
 .guide li{margin:4px 0}
 .note{font-size:14px;color:var(--sub);margin-top:16px;line-height:1.6}
 .refresh{display:block;width:100%;margin:10px 0 14px;padding:16px;font-size:20px;font-weight:700;border-radius:14px;border:2px solid #60a5fa;
  background:#1e3a5f;color:#fff;cursor:pointer;font-family:inherit}
 .refresh:active{background:#2b5285}
 .refresh small{display:block;font-size:14px;font-weight:400;color:var(--sub);margin-top:4px}
 /*ANCHOR_CSS*//*FOLD_CSS*/
 details.more>summary{font-size:16px;padding:10px 0}
</style></head><body>
<h1>📋 오늘의 관심 종목 <a href="theme" style="font-size:14px;font-weight:600;color:#60a5fa;text-decoration:none;margin-left:8px;white-space:nowrap">🧭 오늘의 테마 →</a></h1><div class="sub" id="sub">불러오는 중…</div>
<button class="refresh" onclick="location.reload()">🔄 새로 고침 (지금 시세로 다시 보기)<small id="seen">방금 불러옴</small></button>
<div class="guide">
 <b>이 화면은 이런 곳이에요</b>
 <ul>
  <li>매일 아침 컴퓨터가 <b>정해진 기준</b>으로 "한번 살펴볼 만한 종목"을 골라 놓은 목록이에요. <b>사라는 추천이나 매매 신호가 아니에요.</b> 사고팔지는 직접 판단하세요.</li>
  <li>카드마다 고르는 기준이 달라요. 각 카드의 <b>「이게 뭔가요?」</b>를 누르면 자세한 설명이 펼쳐져요.</li>
  <li>숫자 색깔은 증권사 앱과 같아요: <span class="p">빨간색 = 오름(+)</span>, <span class="m">파란색 = 내림(−)</span>.</li>
  <li>아침 6시와 9시 10분에 새로 계산해요. 화면을 켜 두면 <b>아침 8시~저녁 8시엔 2분마다 저절로 새로 고쳐져요.</b> 바로 보고 싶으면 맨 위 파란 <b>「🔄 새로 고침」</b> 버튼을 누르세요.</li>
 </ul>
</div>
<div class="grid">
 <div class="card"><h2>🏀 고무공 (튀어 오를 후보)</h2><div class="why">최근 석 달 동안 시장을 이끌던 종목인데, 한 달 사이 고점보다 15% 넘게 떨어진 것</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>잘 오르던 주도주가 갑자기 많이 빠지면, 과거에도 짧게 다시 튀어 오른 경우가 많았어요(고무공처럼). 그런 종목을 <b>예전에 반등이 컸던 순서</b>로 보여 드려요.<br>
  · <b>1개월</b> = 한 달 안 가장 높았던 값보다 몇 % 빠졌나<br>· <b>3개월</b> = 석 달 전보다 몇 % 올랐나(주도주였다는 표시)<br>· <b>반등</b> = 과거 이렇게 빠졌을 때 평균 몇 % 튀었나<br>· 🔥 = 빠진 폭이 특히 커서 눈여겨볼 것<br>
  짧게 튀는 쪽이라 <b>오래 들고 가는 용도는 아니에요.</b></div></details>
  <div id="rb"></div></div>
 <div class="card"><h2>🔬 반도체 소재·부품·장비 (가치 회복 후보)</h2><div class="why">반도체 소재·부품·장비 회사 중 6개월 고점보다 절반(−50%) 넘게 빠졌는데, 올해 영업이익은 늘어나는 회사</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>한 증권 전문가(김태성 님)의 방법이에요. "<b>회사 돈벌이(영업이익)는 좋아지는데 주가만 반토막</b>" 났다면, 시간이 지나 제값을 찾아갈 가능성이 있다는 생각이에요.<br>
  · <b>고점</b> = 6개월 안 가장 높았던 값보다 몇 % 빠졌나<br>· <b>영업익</b> = 올해 예상 영업이익(증권사 추정)과 작년보다 얼마나 늘었나<br>· 👑 = 그 분야 시가총액 1등 회사 · 🆕 = 어제는 목록에 없다 오늘 새로 들어온 회사<br>
  · <b>지켜보기</b> = 아직 −30~−50%라 조금 더 지켜볼 회사<br>· <b>교체 후보</b> = 많이 빠졌지만 이익이 줄어드는 회사(조심)<br>단기보다는 <b>몇 주~몇 달 보는 쪽</b>이에요.</div></details>
  <div id="sm"></div></div>
 <div class="card"><h2>⚖️ 반작용 (AI와 상관없는 분야)</h2><div class="why">조선·방산·2차전지·바이오·화장품 같은 AI와 거리가 먼 분야에 반도체 카드와 같은 기준</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>요즘 시장 돈이 AI·반도체로 몰렸다가 빠지면 크게 흔들려요. 그럴 때 <b>반대편(AI와 상관없는 분야)</b>에서 "이익은 좋은데 많이 빠진" 회사를 찾는 카드예요. 숫자 읽는 법은 바로 위 반도체 카드와 같아요.</div></details>
  <div id="ct"></div></div>
 <div class="card"><h2>🏔️ 버팀목 (고점 근처에서 버티는 회사)</h2><div class="why">6개월 고점에서 10% 안쪽으로 버티고 있고, 최근 5일 외국인이나 기관이 사들이며, 이익도 늘어나는 회사</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>위의 반도체·반작용 카드는 "많이 빠진 회사"를 찾는 쪽이에요. 이 카드는 <b>정반대</b>로 "안 빠지고 버티는 회사"를 찾아요.<br>
  지난 하락장(8~11월)엔 고점 근처 회사가 가장 덜 빠졌고, 반대로 바닥 뒤 반등장(11~12월)엔 많이 빠진 회사가 더 크게 올랐어요. 두 카드를 같이 보면 <b>지금이 버티는 장인지, 반등하는 장인지</b> 감을 잡을 수 있어요.<br>
  · <b>고점</b> = 6개월 안 가장 높았던 값보다 몇 % 아래(0%면 지금이 최고 근처)<br>· <b>5일</b> = 최근 5거래일 외국인(외인)·기관이 산 쪽 · 🤝 = 둘 다 산 회사(먼저 보여 드려요)<br>
  · 📈 올해 영업이익 증가(증권사 추정) · 📊 추정은 없지만 실제 실적으로 증가<br>· <b>대금</b> = 하루 평균 거래 금액(30억 넘는 회사만)<br>이미 많이 오른 회사라 <b>크게 빠질 때 덜 빠지는 쪽</b>이지, 크게 튀는 쪽은 아니에요.</div></details>
  <div id="pp"></div></div>
 <div class="card"><h2>⚓ 미국 닻 (어젯밤 미국 → 오늘 한국)</h2><div class="why">미국 대표 종목이 밤사이 크게 움직이면, 한국 관련 종목들이 같은 방향으로 시작하는 경우가 많아요</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>예: 미국 스페이스X 관련주가 밤에 크게 오르면 한국 우주·위성 종목도 아침에 같이 오르는 식이에요.<br>
  · ⭐ 순풍 = 미국이 기준보다 크게 올랐음 · 🔻 역풍 = 크게 내렸음 · 조용 = 큰 움직임 없음<br>· 📌 = 그 미국 종목과 연결된 한국 종목 · 📊 = 지난 1년 데이터상 같이 움직인 종목(사업 연결은 확인 안 됨)<br>
  · 이름 옆 색 숫자 = <b>지금</b> 등락<br><b>주의:</b> 이 효과는 대부분 <b>아침 시작 가격에서 끝나요.</b> 이미 많이 오른 뒤 따라 사면 늦을 수 있어요. 순풍인데 아직 덜 오른 종목을 찾는 용도예요.</div></details>
  <div id="an"></div></div>
 <div class="card"><h2>💰 저PBR (재산보다 싼 회사)</h2><div class="why">회사가 가진 재산(순자산)보다 주가 합계가 싼 회사 중 질 좋은 곳의 지금 등락 — 2분마다 새로</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div><b>PBR</b>은 "주가 ÷ 회사 순자산"이에요. 1보다 작으면 회사를 지금 값에 통째로 사도 재산보다 싸다는 뜻이에요. 정부가 이런 회사들에 주주환원(배당·자사주 소각)을 늘리라고 하고 있어 요즘 돈이 들어오는 흐름이 있어요.<br>
  골라 놓은 기준: PBR 0.8 미만 · 3년 연속 영업흑자 · 시가총액 3천억 이상(매주 다시 고름).<br>
  · 🏛️ = 지주회사(자회사를 거느린 회사) · <b>고점</b> = 6개월 고점 대비 · 💎 −50%↓ 👀 −30~−50% 🌱 −10~−30%<br>
  · 📈 올해 영업이익 증가(증권사 추정) · 📊 추정은 없지만 실제 실적으로 증가 · 📉 감소 · ❓ 판단 못 함<br>· <b>5일</b> = 최근 5거래일 등락, 🔥 = 이미 15% 넘게 달린 종목(쫓아 사기 조심)</div></details>
  <div id="lp">불러오는 중…</div></div>
 <div class="card"><h2>💰 저PBR 2 (작은 회사 · 실적 점프)</h2><div class="why">시가총액 1천억~5천억 회사 중 재산보다 싸고(PBR 1 미만), 영업이익이 70% 넘게 뛴 회사 — 매주 월요일 다시 고름</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>위 저PBR 카드는 큰 회사(시총 3천억↑) 위주예요. 이 카드는 <b>작은 회사 중 돈벌이가 갑자기 크게 좋아진 곳</b>을 찾아요.<br>
  영업이익이 아래 셋 중 하나라도 70% 넘게 늘었으면 골라요: <b>연간</b>(작년 실적이 재작년보다) · <b>분기</b>(최근 분기가 1년 전 같은 분기보다) · <b>E</b>(올해 증권사 예상이 작년보다). 여러 개 뛴 회사부터, 그다음 PBR 낮은 순이에요.<br>
  빼는 회사: 원래 이익이 30억도 안 돼서 %만 부풀려진 곳 · 증권회사 · 빚(부채비율)이 200% 넘는 곳 · 최근 분기 적자 · 거래정지<br>
  <b>주의:</b> 회사를 나누거나 합쳐서 숫자가 튄 경우도 섞일 수 있어요. 작은 회사라 하루에 크게 움직여요. 실적 발표 뒤 한두 달이 제일 신선해요.</div></details>
  <div id="p2"></div></div>
 <div class="card"><h2>📺 경제방송 추천 (매경·MTN)</h2><div class="why">매일경제TV·MTN 방송 화면에 <b>추천 카드(매수가·목표가·손절가)</b>로 뜬 종목 중 <b>최근 10방송일에 3번 이상</b> 추천된 것만</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>방송에서 전문가가 종목을 추천하면 화면 아래에 "매수가·목표가·손절가" 표가 떠요. 컴퓨터가 방송 화면을 보고 그 표만 옮겨 적어요(말로만 잠깐 언급한 종목은 넣지 않아요).<br>
  · <b>매수가 대비</b> = 지금 값이 전문가가 말한 매수가보다 몇 % 위·아래인지<br>· <b>남은</b> = 목표가까지 몇 % 남았나<br>· 🎯 목표 도달 / 🛑 손절선 아래 = 이미 그 선을 넘었음<br>
  여러 번(다른 전문가·다른 날) 추천될수록 방송가에서 주목하는 종목이에요. 같은 전문가가 이틀 안에 다른 방송에 나와 또 추천한 건 1번으로 세요. 아래 작은 글씨는 언제·어느 방송·누가 추천했는지예요.<br>전문가 추천도 틀릴 수 있어요. <b>매수가보다 많이 오른 뒤라면 늦었을 수 있어요.</b></div></details>
  <div id="mk">불러오는 중…</div></div>
 <div class="card"><h2>🛡️ 방패 분야</h2><div class="why">시장이 AI·반도체 때문에 흔들릴 때 덜 빠지는(버티는) 분야들의 오늘 등락</div>
  <details class="how"><summary>이게 뭔가요? (눌러서 펼치기)</summary><div>통신·음식료·유틸리티처럼 경기와 상관없이 꾸준한 분야를 "방패"로 묶어 둔 거예요. <b>AI 분야가 빠지는데 방패가 버티면</b> 시장 돈이 안전한 쪽으로 옮겨 가는 중이라는 신호예요. 9시 10분에 계산해요.</div></details>
  <div id="sh"></div></div>
</div>
<button class="refresh" onclick="window.scrollTo(0,0);location.reload()">🔄 새로 고침 (맨 위로 가서 다시 보기)</button>
<div class="note">⚠️ 이 화면은 정보 제공용이에요. 컴퓨터가 정해진 기준으로 고른 목록이라 틀릴 수 있고, 투자 판단과 결과는 본인 책임이에요. 문의는 알려 준 분께 해 주세요.</div>
<script>
/*FOLD_JS*/
// ★ 12-10 큰 새로 고침 버튼(위·아래) + 마지막으로 불러온 시각 — 어르신이 헤매지 않게
try{const n=new Date(Date.now()+9*3600e3);document.getElementById('seen').textContent=`마지막으로 불러온 시각 ${String(n.getUTCHours()).padStart(2,'0')}:${String(n.getUTCMinutes()).padStart(2,'0')}`}catch(e){}
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const grp=g=>(g||[]).filter(x=>!/^(new|SUB|isee\\d*)$/i.test(x)).map(x=>String(x).replace(/_/g,' '));   // 우리 관심그룹 이름(new·SUB 등)은 빼고 분야만
const sg=v=>v>0?'+':'';const pc=v=>v==null?'-':`<span class="${v>0?'p':(v<0?'m':'')}">${sg(v)}${(+v).toFixed(1)}%</span>`;
fetch('api/picks?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(d=>{
 const today=new Date(Date.now()+9*3600e3).toISOString().slice(0,10);
 document.getElementById('sub').innerHTML=d.date?`${esc(d.date)} 기준 · `+(d.pre_at?`새벽 ${esc(d.pre_at)} 계산(어제 마감 가격 기준)`+(d.shield_at?` · 방패 ${esc(d.shield_at)}`:' · 방패는 9시 10분'):`${esc(d.at)} 계산`)+(d.date!==today?' · <span class="warn">⚠️ 오늘 것이 아니라 마지막 기록이에요(휴장일 등)</span>':''):'아직 계산 기록이 없어요 — 장이 열리는 날 아침에 생겨요';
 const rb=d.rubber||[];
 document.getElementById('rb').innerHTML=d.rubber_err?`<div class="warn">계산 오류: ${esc(d.rubber_err)}</div>`:(rb.length?rb.map((r,i)=>`<div class="row"><span>${i+1}. ${r.mat?'🔥':''}<b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span> <span class="small">${esc(grp(r.groups).slice(0,2).join(' · '))}</span></span>
  <span class="small">1개월 ${(+r.dd1m).toFixed(0)}% · 3개월 ${sg(r.r3m)}${(+r.r3m).toFixed(0)}%${r.rb_avg!=null?` · 반등 평균 +${(+r.rb_avg).toFixed(0)}%`:''}</span></div>`).join(''):'<div class="small">오늘은 해당 종목이 없어요</div>');fold('rb');
 const val=(el,s,err)=>{document.getElementById(el).innerHTML=err?`<div class="warn">계산 오류: ${esc(err)}</div>`:
  ((s.good||[]).map((r,i)=>`<div class="row"><span>${i+1}. ${r.new?'🆕 ':''}<b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span>${(r.leader||[]).length?' 👑':''} <span class="small">${esc(grp(r.groups).slice(0,1).join(''))}</span></span>
   <span class="small">고점 ${(+r.dd).toFixed(0)}% · ${esc(r.y_this||'')}년 영업익 ${r.op_this!=null?Math.round(r.op_this).toLocaleString()+'억':'-'}${r.op_diff!=null?` (작년보다 ${sg(r.op_diff)}${Math.round(r.op_diff).toLocaleString()}억)`:''}</span></div>`).join('')||'<div class="small">오늘은 기준을 통과한 회사가 없어요</div>')+
  ((s.watch||[]).length?`<div class="small" style="margin-top:8px">👀 지켜보기(−30~−50% & 이익 증가): ${(s.watch||[]).map(r=>esc(r.name)+'('+(+r.dd).toFixed(0)+'%)').join(', ')}</div>`:'')+
  ((s.swap||[]).length?`<div class="small" style="margin-top:6px">⚠️ 많이 빠졌지만 이익이 줄어드는 회사(조심): ${(s.swap||[]).map(r=>esc(r.name)+'('+(+r.dd).toFixed(0)+'%)').join(', ')}</div>`:'');fold(el);};
 val('sm',d.semi||{},d.semi_err);
 const P=d.prop||{};
 document.getElementById('pp').innerHTML=d.prop_err?'<div class="warn">계산 중 문제가 있었어요</div>':(!d.prop?'<div class="small">다음 거래일 아침부터 보여 드려요</div>':
  ((P.good||[]).map((r,i)=>`<div class="row"><span>${i+1}. ${r.both?'🤝 ':''}<b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span> <span class="small">${esc(grp(r.groups).slice(0,1).join(''))}</span></span>
   <span class="small">고점 ${(+r.dd).toFixed(1)}% · 5일 ${esc(String(r.flow||'').replace('외인+','외국인 매수 ').replace('기관+','기관 매수'))} · ${r.grow_src==='실적'?'📊':'📈'} ${r.op_diff!=null?`올해 영업익 작년보다 ${sg(r.op_diff)}${Math.round(r.op_diff).toLocaleString()}억`:(r.ttm_diff!=null?`최근 4분기 영업익 작년보다 ${sg(r.ttm_diff)}${Math.round(r.ttm_diff).toLocaleString()}억`:'')} · 하루 대금 ${r.amt20}억</span></div>`).join('')||'<div class="small">오늘은 기준을 통과한 회사가 없어요</div>'));fold('pp');
 const L2=d.lowpbr2||{},jp=v=>v==null?'':`${v>=0?'+':''}${Math.round(v).toLocaleString()}%`;
 document.getElementById('p2').innerHTML=d.lowpbr2_err?'<div class="warn">계산 중 문제가 있었어요</div>':(!d.lowpbr2?'<div class="small">다음 거래일 아침부터 보여 드려요</div>':
  ((L2.good||[]).map((r,i)=>`<div class="row"><span>${i+1}. <b>${esc(r.name)}</b><span class="pl" data-c="${esc(r.code)}"></span> <span class="small">PBR ${(+r.pbr).toFixed(2)} · 시총 ${Math.round(r.mcap||0).toLocaleString()}억</span></span>
   <span class="small">영업이익 ${r.op_y!=null?`연간 ${jp(r.op_y)}`:''}${r.op_q!=null?` · 분기(${esc(r.q_label||'')}) ${jp(r.op_q)}`:''}${r.op_e!=null?` · ${esc(r.y_e||'')}년 예상 ${jp(r.op_e)}`:''}${r.debt!=null?` · 부채비율 ${Math.round(r.debt)}%`:''}</span></div>`).join('')||'<div class="small">이번 주는 기준을 통과한 회사가 없어요</div>')+
  `<div class="small" style="margin-top:6px">${esc(L2.week||'')} 고름 · 통과한 ${L2.n||0}개 회사 중 위 ${(L2.good||[]).length}개</div>`);fold('p2');
 val('ct',d.counter||{},d.counter_err||'');
 // ★ 12-13 손님 화면도 — 이름 옆 색 숫자 = 지금 등락(대시보드와 같은 1분 캐시를 함께 씀)
 if(document.querySelectorAll('.pl').length)fetch('api/picks_live?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(L=>{
  const q=L.q||{};document.querySelectorAll('.pl').forEach(e=>{const v=q[e.dataset.c];if(v&&v.chg!=null)e.innerHTML=' '+pc(v.chg);});
  const note=L.err?'지금 등락을 못 받았어요':`이름 옆 색 숫자 = 지금 등락이에요(${L.session} ${L.at} 기준, 새로고침하면 다시 받아요)`;
  ['rb','sm','ct','pp','p2'].forEach(id=>{const el=document.getElementById(id);if(el&&el.innerHTML)el.insertAdjacentHTML('afterbegin',`<div class="small" style="margin-bottom:4px">${esc(note)}</div>`)});
 }).catch(()=>{});
/*ANCHOR_JS*/
 fold('an','.an-item');
 const S=d.shield||{};
 document.getElementById('sh').innerHTML=d.shield_err?`<div class="warn">계산 오류: ${esc(d.shield_err)}</div>`:
  ((S.groups||[]).length?`<div class="row"><b>방패 평균 ${pc(S.avg)}</b><span>🤖 AI 분야 ${pc(S.ai)}</span></div>`+
   S.groups.map(g=>`<div class="row"><span><b>${esc(String(g.group).replace(/^방패_/,''))}</b> ${pc(g.chg_w)}</span><span class="small">${g.members.slice(0,4).map(m=>esc(m.name)+' '+pc(m.chg)).join(' · ')}</span></div>`).join('')
   :'<div class="small">아직 계산 전이에요(9시 10분)</div>');fold('sh');
}).catch(e=>{document.getElementById('sub').textContent='불러오기에 실패했어요. 잠시 뒤 새로고침해 주세요.'});
const hot5=r=>r.r5==null?'':` · 5일 ${r.r5>0?'+':''}${(+r.r5).toFixed(0)}%${r.r5>=15?' 🔥':''}`;
const kimTag=r=>r.dd==null?'':` · 고점 ${(+r.dd).toFixed(0)}%${r.bucket&&r.bucket!=='·'?' '+r.bucket:''}${r.grow===true?(r.grow_src==='실적'?' 📊':' 📈'):(r.grow===false?' 📉':' ❓')}`;
fetch('api/lowpbr_live?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(P=>{
 const el=document.getElementById('lp');
 if(P.err){el.innerHTML=`<div class="warn">지금 시세를 못 받았어요</div>`;return;}
 el.innerHTML=`<div class="row"><b>평균 ${pc(P.avg)}</b><span class="small">오른 종목 ${P.up}/${P.n} · 🏛️ 지주회사 평균 ${pc(P.hold_avg)}</span></div>`+
  (P.top||[]).map((r,i)=>`<div class="row"><span>${i+1}. ${r.hold?'🏛️':''}<b>${esc(r.name)}</b> ${pc(r.chg)}</span><span class="small">PBR ${(+r.pbr).toFixed(2)}${kimTag(r)}${hot5(r)} · 시총 ${Math.round(r.mcap||0).toLocaleString()}억</span></div>`).join('')+
  ((P.kim||[]).length?`<div class="small" style="margin-top:10px"><b>🔬 많이 빠졌는데 이익은 느는 회사</b>(6개월 고점 −30%↓ & 올해 영업이익 증가, 많이 빠진 순):</div>`+
   P.kim.map(r=>`<div class="row"><span>${r.bucket} ${r.hold?'🏛️':''}<b>${esc(r.name)}</b> ${pc(r.chg)}</span><span class="small">고점 ${(+r.dd).toFixed(0)}% · PBR ${(+r.pbr).toFixed(2)}${hot5(r)} · ${r.grow_src==='실적'?'📊 최근 4분기 영업익 작년보다':'영업익'} ${r.op_diff>0?'+':''}${Math.round(r.op_diff||0).toLocaleString()}억</span></div>`).join('')
   :(P.kim_ready?'<div class="small" style="margin-top:8px">🔬 오늘은 "많이 빠졌는데 이익은 느는 회사" 기준을 통과한 곳이 없어요</div>':'<div class="small" style="margin-top:8px">🔬 계산 중이에요(처음 2~3분) — 잠시 뒤 새로고침</div>'))+
  (P.nocons?`<div class="small" style="margin-top:4px">❓ 증권사 예상치가 없는 ${P.nocons}개 회사는 이 기준에서 빠졌어요</div>`:'')+
  `<div class="small" style="margin-top:6px">${esc(P.session)} ${esc(P.at)} 기준 · 목록 ${P.total}종목 중 오른 순 · 🏛️ 지주회사는 자회사 덕에 이익이 튈 수 있어 한 번 더 확인</div>`;fold('lp');
}).catch(()=>{document.getElementById('lp').innerHTML='<div class="small">지금 시세를 못 받았어요</div>';});
fetch('api/mk_cards?t='+Date.now(),{cache:'no-store'}).then(r=>r.json()).then(M=>{
 const el=document.getElementById('mk'),won=v=>v?(+v).toLocaleString()+'원':'-';let h='';
 for(const r of (M.rows||[])){
  h+=`<div class="row"><span><b>${esc(r.stock)}</b> <span class="warn">${r.n}번 추천</span> ${r.vs_buy==null?'':'매수가 대비 '+pc(r.vs_buy)} ${r.hit?'<b>'+r.hit+'</b>':''}</span>`+
   `<span class="small">매수가 ${r.buy?won(r.buy):esc(r.buy_raw||'-')} · 목표가 ${won(r.target)}${r.to_target!=null&&!r.hit?' (남은 '+sg(r.to_target)+r.to_target+'%)':''} · 손절가 ${won(r.stop)}${r.price?' · 지금 '+won(r.price):''}<br>${esc((r.picks||[]).join(' · '))}</span></div>`}
 el.innerHTML=(h||'<div class="small">최근 10방송일에 3번 이상 추천된 종목이 없어요</div>')+`<div class="small" style="margin-top:6px">${esc(M.session||'')} ${esc(M.at||'')} 기준 · 가격은 가장 최근 추천 카드</div>`;fold('mk');
}).catch(()=>{document.getElementById('mk').innerHTML='<div class="small">불러오기에 실패했어요</div>';});
// ★ 12-09 '2분마다 바뀐다'고 적었는데 자동 새로고침이 없었음 → 08~20시 2분마다
setInterval(()=>{const h=new Date(Date.now()+9*3600e3).getUTCHours();if(h>=8&&h<20)location.reload();},120000);
</script></body></html>""".replace("/*ANCHOR_CSS*/", _ac.css(guest=True)).replace("/*ANCHOR_JS*/", _ac.js(guest=True)) \
    .replace("/*FOLD_CSS*/", _fj.CSS + _hv.CSS).replace("/*FOLD_JS*/", _fj.JS + _hv.JS + _hv.QA_JS) \
    .replace('<div class="grid">', '<div class="grid">' + _hv.card(guest=True) + _hv.qa_card(guest=True), 1)   # ★ 12-29 ⚡ 당일 부각 맨 위
