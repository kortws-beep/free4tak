"""
fold_js.py — 후보 카드 '앞 5개만 보이고 나머지는 펼침' (2026-12-25, 대장 "너무 길게 늘어진 것들은 5개 정도 보여 주고 나머진 펼침으로")
================================================================
picks_view.py(대장 🎯 후보)·guest_view.py(손님 화면)가 같이 씀. fold('카드 id', '.row')를 카드 그린 뒤 부르면
줄(.row · 닻은 .an-item)이 5개 넘는 카드는 6번째부터(그 뒤 작은 글씨 포함) <details> 안으로 옮김.
마지막 줄 뒤 작은 글씨(교체 후보·지켜보기·기준 시각 등)는 밖에 남김. 같은 카드를 두 번 접지 않음.
"""

CSS = """
 details.more{margin-top:4px}
 details.more>summary{cursor:pointer;color:#60a5fa;font-size:13px;padding:6px 0;list-style:none}
 details.more>summary::-webkit-details-marker{display:none}
 details.more[open]>summary .o{display:none}details.more:not([open])>summary .c{display:none}
"""

JS = r"""
function fold(id,sel,n){sel=sel||'.row';n=n||5;const el=document.getElementById(id);if(!el||el.querySelector(':scope>details.more'))return;
 const kids=[...el.children];let seen=0,cut=-1;
 for(let i=0;i<kids.length;i++){if(kids[i].matches(sel)){seen++;if(seen===n+1){cut=i;break;}}}
 if(cut<0)return;
 let lastRow=cut;kids.forEach((k,i)=>{if(k.matches(sel))lastRow=i;});
 const rest=kids.slice(cut,lastRow+1),more=rest.filter(k=>k.matches(sel)).length;   // 마지막 줄 뒤 작은 글씨(교체 후보·기준 시각 등)는 밖에
 const d=document.createElement('details');d.className='more';
 d.innerHTML=`<summary><span class="o">▼ 나머지 ${more}개 더 보기</span><span class="c">▲ 접기</span></summary>`;
 el.insertBefore(d,kids[cut]);rest.forEach(k=>d.appendChild(k));}
"""
