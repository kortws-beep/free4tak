"""
weather_view.py — 대시보드 '🌦️ 날씨' 탭: 자금시장 날씨판·키키 관제·분야 날씨·이벤트 (2026-11-17, 대장 "데쉬보드에도 날씨판")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
dashboard.py의 /weather(화면)·/api/weather(데이터). 키키가 아침 07:10에 정한 것과 같은 계산(weather_board·sector_weather)을
지금 기록으로 다시 보여주고, 봇 상태 파일에 적힌 '오늘 날씨'(키키가 실제로 건 태세)도 같이 보여 줌. 읽기 전용(버튼 없음).
"""
import datetime
import json
import os
import sqlite3
import sys

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _d in ("core", "intelligence"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))


def _news(day: str) -> list:
    try:
        import weather_board
        c = sqlite3.connect(f"file:{weather_board.MW_DB}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT phase, win, score, summary, detail, n, sources FROM news_board WHERE date=? ORDER BY phase",
                         (day,)).fetchall()
        c.close()
        return [{"phase": p, "win": w, "score": sc, "summary": sm, "detail": json.loads(dt or "{}"), "n": n, "sources": src}
                for p, w, sc, sm, dt, n, src in rows]
    except Exception:
        return []


def build() -> dict:
    import weather_board
    import sector_weather
    import money_weather
    import weather_control
    from common_utils import read_state
    day = datetime.date.today().isoformat()
    b = weather_board.board(day)
    sec = sector_weather.weather(day)
    bots = {}
    for bot, f in weather_control.STATE_FILES.items():
        st = read_state(os.path.join(_BASE, f), default={}) or {}
        w = weather_control.today_weather(st, day)
        bots[bot] = {"weather": w or "(오늘 설정 전)", "action": weather_control.action_for(bot, w) if w else "",
                     "paused": bool(st.get("paused")), "pause_reason": st.get("pause_reason") or "",
                     "override": bool((st.get("weather") or {}).get("override"))}
    hist = []
    try:
        c = sqlite3.connect(f"file:{weather_board.MW_DB}?mode=ro", uri=True, timeout=5)
        hist = c.execute("SELECT date, layer, score, state FROM board_daily WHERE layer IN ('global','stock_total','coin_total') "
                         "ORDER BY date DESC LIMIT 30").fetchall()
        c.close()
    except Exception:
        pass
    by = {}
    for d, layer, sc, st in hist:
        by.setdefault(d, {})[layer] = f"{st} ({sc:+d})"
    # ★ 11-30 대장 화면 혼동 — 위 카드가 키키 AI '한 칸 더 조심' 전 값(방어)을 보여 주는데 봇은 쉼이었음 →
    #   오늘 07:10에 실제로 걸린 최종 태세(board_daily 저장값)를 먼저, 대장이 풀었으면 '대장 해제'를 붙임
    final = {}
    for d, layer, sc, st in hist:
        if d == day and layer in ("stock_total", "coin_total"):
            final[layer] = st
    stock_now = final.get("stock_total") or b["stock_total"][1]
    coin_now = final.get("coin_total") or b["coin_total"][1]
    ov_stock = any(v["override"] for k, v in bots.items() if k in weather_control.STOCK_BOTS)
    ov_coin = any(v["override"] for k, v in bots.items() if k in weather_control.COIN_BOTS)
    if ov_stock:
        stock_now = f"{stock_now} → 🟡 대장 해제"
    if ov_coin:
        coin_now = f"{coin_now} → 🟡 대장 해제"
    return {
        "date": day, "now": datetime.datetime.now().strftime("%H:%M"),
        "layers": [{"name": n, "score": b[k][0], "state": b[k][1], "items": [list(i) for i in b[k][2]]}
                   for k, n in (("global", "1층 글로벌 자금"), ("kr", "2층 한국 주식"))],
        "stock": stock_now, "coin": coin_now, "bots": bots, "news": _news(day),
        "sectors": [{"grp": g, "score": sc, "state": st, "leader": ld or "",
                     "why": " · ".join(f"{n} {why}" for n, s, why in it if s)} for g, sc, st, it, ld in sec],
        "events": [list(e) for e in money_weather.upcoming(21, day)],
        "history": sorted(([d, v.get("global", ""), v.get("stock_total", ""), v.get("coin_total", "")] for d, v in by.items()),
                          reverse=True)[:10],
    }


HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="theme-color" content="#0f1117"><title>자금시장 날씨판</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8;--g:#4ade80;--y:#facc15;--o:#fb923c;--r:#f87171}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:19px;margin:6px 0 2px}.sub{color:var(--sub);font-size:13px;margin-bottom:10px}
 .card{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:12px;margin:10px 0}
 .big{display:flex;gap:8px}.big .card{flex:1;margin:0;text-align:center}.big b{font-size:21px;display:block;margin-top:4px}
 h2{font-size:15px;margin:0 0 8px}.it{font-size:14px;padding:3px 0;color:var(--sub)}.it b{color:var(--tx);font-weight:600}
 .p{color:var(--g)}.m{color:var(--r)}table{width:100%;border-collapse:collapse;font-size:14px}
 td,th{padding:6px 4px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:top}th{color:var(--sub);font-weight:500;font-size:12px}
 .small{font-size:12px;color:var(--sub)}.warn{font-size:12px;color:var(--o);margin-top:6px}
 /* ★ 12-31 대장: PC 3단 — 왼쪽 관제~2층 · 가운데 분야 공격 · 오른쪽 분야 그 밖 / 아래 이벤트·기록 2단 */
 .w3,.w2{display:block}@media (min-width:1200px){.w3{display:grid;grid-template-columns:1.05fr 1fr 1fr;gap:0 14px;align-items:start}
  .w2{display:grid;grid-template-columns:1fr 1fr;gap:0 14px;align-items:start}.w3 .big{margin-top:10px}}
 .cnt{font-size:13px;color:var(--sub);font-weight:400;margin-left:6px}
</style></head><body>
<h1>🌦️ 자금시장 날씨판</h1><div class="sub" id="sub">불러오는 중…</div>
<div class="w3"><div class="col">
<div class="big"><div class="card">주식 봇 태세<b id="stock">-</b></div></div>
<div class="card"><h2>🗼 키키 관제 — 봇에 실제로 건 오늘 태세</h2><div id="bots"></div>
 <div class="small">🔴쉼=신규매수 정지(매도·손절 계속) · 🟠방어=태세 축소(봇별 내용은 위 줄) · 🟡🟢=자유 · 키키 <b>!날씨해제</b>로 오늘 하루 풀기</div></div>
<div id="news"></div>
<div id="layers"></div></div>
<div class="col"><div class="card"><h2>🟢 분야 날씨 — 공격<span class="cnt" id="secA-n"></span></h2><div class="small">관심그룹 · 어제까지 기록</div><table id="secA"></table></div></div>
<div class="col"><div class="card"><h2>🗺️ 분야 날씨 — 그 밖<span class="cnt" id="secB-n"></span></h2><div class="small">🟡 보통 → 🟠 방어 → 🔴 쉼 순</div><table id="sec"></table>
 <div class="warn">⚠️ 검증 중 — 하락장 28일 기록으론 분야 신호가 약해 아직 봇 진입에 안 씀(관찰·기록만)</div></div></div>
</div>
<div class="w2"><div class="card"><h2>📅 다가오는 이벤트 (출처 포함)</h2><table id="ev"></table></div>
<div class="card"><h2>🕘 최근 날씨 기록</h2><table id="hist"></table></div></div>
<script>
const nm={sbot:'스윙(sbot)',daybot:'단타(daybot)',cbot:'코인(cbot)'};
const esc=s=>String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
fetch('api/weather').then(r=>r.json()).then(d=>{
 document.getElementById('sub').textContent=d.date+' · '+d.now+' 기준 · 1층(글로벌)은 5년 검증 통과, 2층은 나쁠 때 한 칸 더 조심만';
 document.getElementById('stock').textContent=d.stock;
 document.getElementById('bots').innerHTML=Object.entries(d.bots).map(([k,v])=>`<div class="it"><b>${nm[k]}</b> ${esc(v.weather)} ${v.action?'→ '+esc(v.action):''}${v.paused?' · <span class="m">정지('+esc(v.pause_reason||'수동')+')</span>':''}${v.override?' · 대장 해제':''}</div>`).join('');
 document.getElementById('news').innerHTML=(d.news||[]).map(n=>`<div class="card"><h2>📰 뉴스 층 ${n.phase}차 (${esc(n.win)}) — ${n.score>0?'+':''}${n.score}</h2><div class="it">${esc(n.summary)}</div>`+
   ((n.detail.events||[]).map(e=>`<div class="it"><span class="${e.impact=='+'?'p':'m'}">${e.impact=='+'?'＋':'－'}</span> ${esc(e.title)} <span class="small">(${esc(e.source)})</span></div>`).join(''))+
   `<div class="small">뉴스 ${n.n}건 · 출처 ${esc(n.sources)}${n.phase==1?' · -2면 태세 한 칸 더 조심':' · 표시만'}</div></div>`).join('');
 document.getElementById('layers').innerHTML=d.layers.map(L=>`<div class="card"><h2>${esc(L.name)} — ${esc(L.state)} (${L.score>0?'+':''}${L.score})</h2>`+
   L.items.map(i=>`<div class="it"><span class="${i[1]>0?'p':(i[1]<0?'m':'')}">${i[1]>0?'＋':(i[1]<0?'－':'·')}</span> <b>${esc(i[0])}</b> ${esc(i[2])}</div>`).join('')+'</div>').join('');
 const secRow=s=>`<tr><td style="word-break:keep-all;min-width:7.5em"><b>${esc(String(s.grp).replace(/_/g,' · '))}</b><div class="small">대장 ${esc(s.leader)}</div></td><td style="white-space:nowrap">${esc(s.state)} ${s.score>0?'+':''}${s.score}</td><td class="small">${esc(s.why)}</td></tr>`;
 const SH='<tr><th>분야 · 대장주</th><th>날씨</th><th>이유</th></tr>', ord={'🟡':0,'🟠':1,'🔴':2};
 const atk=d.sectors.filter(s=>String(s.state).includes('공격')), rest=d.sectors.filter(s=>!String(s.state).includes('공격'))
   .sort((a,b)=>(ord[String(a.state).slice(0,2)]??3)-(ord[String(b.state).slice(0,2)]??3)||b.score-a.score);
 document.getElementById('secA').innerHTML=atk.length?SH+atk.map(secRow).join(''):'<tr><td class="small">오늘 공격 분야 없음</td></tr>';
 document.getElementById('sec').innerHTML=SH+rest.map(secRow).join('');
 document.getElementById('secA-n').textContent=atk.length+'개';document.getElementById('secB-n').textContent=rest.length+'개';
 document.getElementById('ev').innerHTML='<tr><th>날짜</th><th>일정</th><th>출처</th></tr>'+d.events.map(e=>`<tr><td>${esc(e[0].slice(5))} ${esc(e[1])}</td><td><b>${esc(e[2])}</b> ${esc(e[3])}</td><td class="small">${esc(e[6])}</td></tr>`).join('');
 document.getElementById('hist').innerHTML='<tr><th>날짜</th><th>1층 글로벌</th><th>주식</th></tr>'+d.history.map(h=>`<tr><td>${esc(h[0].slice(5))}</td><td>${esc(h[1])}</td><td>${esc(h[2])}</td></tr>`).join('');
}).catch(e=>{document.getElementById('sub').textContent='불러오기 실패: '+e});
</script></body></html>"""
