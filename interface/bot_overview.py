"""
bot_overview.py — 🧭 봇 지도 + 변경 이력 (대시보드 /bots, 2026-10-22 대장 요청 · 12-09 지도와 합침)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "봇들에 어떤 기능이 붙어 있는지 정리 — 그래야 활용도 하고 추가할 것도 안다. 이후 변동 이력도.
       기존 두 화면(/lina, /feed)과 왔다 갔다 할 수 있게."
→ 기능 지도(INVENTORY)는 이 파일에 직접 적음 — 기능이 바뀌면 같이 고침(★ 날짜가 최근 7일이면 🆕).
   변경 이력은 docs/CHANGELOG_KO.md(odt 변경이력과 같은 한글 문장)를 읽고, 개발 기록(git)은 접어서 같이 보여줌.
★ 12-09 대장: "봇 기능과 지도를 합치고, 기능 자리에 지도 · 옆에 변경 이력 · 대항전은 따로 있으니 빼자"
   → 첫 탭 = 🧭 지도(interface/bot_maps.py, 아라 작성·누리 검수 docs/botmaps/<봇>.md). 지도가 아직 없는 봇은
   아래 INVENTORY(예전 기능 목록)를 '지도 준비 중'으로 접어서 보여 줌 — 지도가 생기면 그 봇 INVENTORY는 지워도 됨.
   봇이 바뀌면 지도(docs/botmaps)도 같이 고침. 대항전은 /engines 따로.
접속: http://100.81.218.118:5000/bots
"""
import os
import re
import datetime
import subprocess

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGELOG = os.path.join(_BASE, "docs", "CHANGELOG_KO.md")
NEW_DAYS = 7
# 대상 → (색, 아이콘)
TARGETS = {"sbot": ("#3b82f6", "🤖"), "daybot": ("#f59e0b", "⚡"), "cbot": ("#a855f7", "🪙"), "리나": ("#ec4899", "🌸"),
           "키키": ("#14b8a6", "🦊"), "대시보드": ("#64748b", "📱"), "서버": ("#475569", "🔐"), "분석": ("#22c55e", "🔬")}

# (텍스트, 들어간 날짜 또는 "") — 날짜가 최근 7일이면 🆕
INVENTORY = [
    {"id": "sbot", "name": "sbot — 스윙봇", "emoji": "🤖", "sub": "한투 스윙 계좌 · 시드 ~650만(계단 120만~200만, 1,200만 넘으면 출금) · 6슬롯 · 자세한 흐름은 🧭 지도", "groups": [
        ("🎯 종목 고르기", [
            ("5개 소스 한 줄 경쟁: 관심그룹(NEW·SUB)·모멘텀·완화·유튜브(MTN·매경)·S7 — 동점이면 모멘텀>S7>완화>관심그룹>유튜브", "2026-12-05"),
            ("S7: 대형주 8종목이 10일 고점 -10%면 급락 매수", ""),
            ("AI 점수(하이쿠) + NEW 가산점 → 85점 이상 · 09:20부터 · 60일 변동폭 3% 미만은 뺌(하락장·S7 예외)", "2026-12-06"),
            ("종목당 금액 같게(켈리 끔) · 마지막 슬롯도 20만~종목당 최대 · 고가주는 반올림(목표 +30%까지)", "2026-12-08"),
            ("리나가 스윙 계좌로 관리하는 종목(@s)은 안 삼 · 정규장 덜 체결분은 저녁 보충 매수", "2026-12-07"),
        ]),
        ("🛡️ 매수 막는 장치 (매도·손절은 항상 돔)", [
            ("날씨 쉼 → 정지 · 방어/하락장(국면 35% 미만)/전날 투매 → 1슬롯만", "2026-11-17"),
            ("장중 하락 감지: 10:00~14:30 코스피200·코스닥150 시가 대비 -1.5%면 그날 쉬기", "2026-10-19"),
            ("약한 장(국면 50% 미만) 매수금 절반 · 일 손실 -50만 · 4봇 합산 -70만이면 전봇 중단(키키 감시)", ""),
            ("재매수 금지: 손실·본전으로 판 종목만(익절 종목은 허용)", ""),
        ]),
        ("💰 매도", [
            ("손절 -10% 고정(ATR 끔) · 물타기 안 함", "2026-12-05"),
            ("+5%에 30% 익절(손절선 올림) → 나머지 고점 -3% 트레일링", "2026-12-05"),
            ("프리장·정규장·애프터장 모두 매도(동시호가·20시~08시만 쉼) — 체결 확인 뒤 기록(정규장 5분·장외 2분 기다림)", "2026-12-08"),
            ("!h 홀드 / !r 해제 · 대장이 직접 산 종목도 받아서 sbot 규칙으로(평단 바뀌면 손절·목표 다시 계산)", ""),
        ]),
    ]},
    {"id": "daybot", "name": "daybot — 단기 스윙 + 자사주", "emoji": "⚡", "sub": "한투 · 시드 ~414만(계단 115만~150만, 500만 넘으면 출금) · 스윙 3슬롯 + 자사주 1 · 자세한 흐름은 🧭 지도", "groups": [
        ("🎯 종목 고르기", [
            ("🔁 단기 스윙: 리나 06:00 후보(고무공·반도체·반작용) → 3슬롯(반작용 1 고정) · 09:01~10:00, 날씨 해제 뒤 60분", "2026-12-08"),
            ("하락장(국면 35% 미만): 고무공·반도체 1 + 반작용 1 · 금액은 날씨로(방어 절반, 보통 전액 — 국면 무관)", "2026-12-08"),
            ("🏦 자사주 엔진: 주주가치 목적·상장주식 1%↑ 자사주 공시 → 50만 전용 1슬롯(하락장은 시총 1천억↑)", "2026-11-27"),
            ("옛 엔진(조건검색·음봉·이벤트) 신규 매수 끔 — 남은 보유분 매도만", "2026-12-03"),
        ]),
        ("🛡️ 매수 막는 장치", [
            ("날씨 쉼 → 정지 · 방어면 금액 절반(하락장 아니면 반작용만)", "2026-12-08"),
            ("일 손실 = 시드 5%(계단 따라) · 재매수 금지 · 리나 등록·다른 봇 보유 안 삼", "2026-12-08"),
        ]),
        ("💰 매도", [
            ("스윙: +3% 추적 → +5% 30% 익절(2~3주면 1주) → 고점 -4%/-3% · 손절 -15% · 최대 7거래일", "2026-12-08"),
            ("자사주: 손절 -10% · 5거래일 · +5% 30% → 고점 -2%(최소 +1%)", ""),
            ("프리장·애프터장도 매도·익절 추적(대장 '줄 때 먹자') · 90초 뒤 실제 잔고로 체결 확인", "2026-12-08"),
        ]),
    ]},
    {"id": "cbot", "name": "cbot — 코인봇 (12-06 접음)", "emoji": "🪙", "sub": "⛔ 12-06 대장 결정으로 접음(7개월 -27만·하락장 구조적 손실) — 코드·기록 보관 · 아래는 마지막 설정", "groups": [
        ("🎯 종목 고르기", [
            ("필터 통과 전체 풀 + 고정 4개(BTC·ETH·XRP·SOL) · AI 점수 55+(최근 승률 따라 조정)", ""),
            ("위험 기준 금액: 손절 1번에 약 5만 · 최저 50만(마지막 빈 슬롯은 남은 돈 전부)", "2026-10-19"),
        ]),
        ("🛡️ 매수 막는 장치", [
            ("비트 24시간 -1% 미만이면 쉬기", "2026-10-16"),
            ("바이낸스 BTC 펀딩비 0.003%/8h 미만이면 쉬기", "2026-10-18"),
            ("일 손실 -15만 → 멈춤, 4시간마다 시장 점검(업비트 경보·원화마켓·뉴스·AI)", ""),
            ("손실·본전 매도 코인 5시간 재매수 금지", ""),
        ]),
        ("💰 매도", [
            ("손절 ATR×2 · 급락감지(10분 창 고점 대비 ATR×1, 야간 ×1.4)", ""),
            ("보호선: +2.5% 찍은 뒤 +0.3%로 내려오면 전량 매도(10-18 +3% → 10-24 +2.5%)", "2026-10-24"),
            ("+10% 조기 30% 익절 → 목표·트레일링", ""),
        ]),
        ("🪤 눌림목 주머니 (BTC·ETH·XRP·SOL 각 25만)", [
            ("7일 고가 -10% & 200일선 위면 매수 → +8% 익절 · 손절 없음 · 최대 20일", ""),
            ("매수선 3% 안에 들어온 슬롯만 cbot 현금에서 떼어둠", "2026-10-18"),
        ]),
    ]},
    # ★ 12-09 리나·산야는 🧭 지도(docs/botmaps/lina.md)로 — 예전 기능 목록 지움
    # ★ 12-09 키키는 🧭 지도(docs/botmaps/kiki.md)로 — 예전 기능 목록 지움
    # ★ 12-09 대시보드는 🧭 지도(docs/botmaps/dashboard.md)로 — 예전 기능 목록 지움
]


def _is_new(d: str, today: datetime.date) -> bool:
    try:
        return bool(d) and (today - datetime.date.fromisoformat(d)).days < NEW_DAYS
    except ValueError:
        return False


def inventory(today: datetime.date = None) -> list:
    today = today or datetime.date.today()
    out = []
    for b in INVENTORY:
        groups = [{"title": t, "items": [{"text": x, "since": d, "new": _is_new(d, today)} for x, d in items]}
                  for t, items in b["groups"]]
        out.append(dict(b, groups=groups, new=sum(i["new"] for g in groups for i in g["items"])))
    return out


_LINE = re.compile(r"^-\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([^|]+?)\s*\|\s*(.+)$")


def changelog(path: str = CHANGELOG) -> list:
    """[{"date","target","text","color","icon"}] 최신 위."""
    out = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = _LINE.match(line.strip())
                if m:
                    color, icon = TARGETS.get(m.group(2), ("#64748b", "•"))
                    out.append({"date": m.group(1), "target": m.group(2), "text": m.group(3), "color": color, "icon": icon})
    except OSError:
        pass
    return sorted(out, key=lambda x: x["date"], reverse=True)


def git_log(days: int = 14, limit: int = 80) -> list:
    """개발 기록(git) [{"when","msg"}] — 실패하면 []."""
    try:
        r = subprocess.run(["git", "-C", _BASE, "log", f"--since={days}.days", f"-n{limit}", "--date=format:%m-%d %H:%M",
                            "--pretty=%ad\t%s"], capture_output=True, text=True, timeout=5)
        return [{"when": w, "msg": m} for w, m in (ln.split("\t", 1) for ln in r.stdout.splitlines() if "\t" in ln)]
    except Exception:
        return []


def build() -> dict:
    return {"bots": inventory(), "changes": changelog(), "git": git_log(), "targets": list(TARGETS)}


MAP_SKIP = {"cbot"}     # 접은 봇은 지도 탭에 안 띄움


def _fallback_cards(have: set) -> str:
    """지도(MAPS)가 아직 없는 봇 → 예전 기능 목록을 접어서(지도 준비 중)."""
    import html as _h
    out = []
    for b in inventory():
        if b["id"] in have or b["id"] in MAP_SKIP:
            continue
        body = "".join(f"<div class='gt'>{_h.escape(g['title'])}</div>" + "".join(
            f"<div class='it {'new' if i['new'] else ''}'>{_h.escape(i['text'])}</div>" for i in g["items"]) for g in b["groups"])
        out.append(f"<div class='card' id='{b['id']}'><details><summary>{b['emoji']} <b>{_h.escape(b['name'])}</b>"
                   f" <span class='small'>· 지도 준비 중 — 예전 기능 목록</span></summary>{body}</details></div>")
    return "".join(out)


def page() -> str:
    """★ 12-09 /bots — 🧭 지도(첫 탭) + 📜 변경 이력."""
    import bot_maps
    have = {m["id"] for m in bot_maps.MAPS}
    names = [(m["id"], m["name"].split(" — ")[0]) for m in bot_maps.MAPS] + \
            [(b["id"], b["emoji"] + " " + b["name"].split(" ")[0]) for b in INVENTORY if b["id"] not in have and b["id"] not in MAP_SKIP]
    # ★ 12-31 대장 "아래로 펼침 → 화면 전환으로 하나씩": 칩 = 지도 고르기(그 지도 하나만 보임, 고른 것 기억)
    names = [("glossary", "📖 읽는 법")] + names
    jump = "".join(f"<button class='chip mapbtn' data-map='{i}' onclick=\"showMap('{i}')\">{n}</button>" for i, n in names)
    p1 = (f"<div class='chips mapbar'>{jump}</div><div id='maps'>" + bot_maps.cards_html() + _fallback_cards(have) + "</div>"
          "<script>function showMap(id){const w=document.getElementById('maps');if(!w)return;"
          "if(!w.querySelector('#'+CSS.escape(id)))id='daybot';"
          "[...w.children].forEach(c=>{if(c.id)c.style.display=c.id==id?'':'none'});"
          "document.querySelectorAll('.mapbtn').forEach(b=>b.classList.toggle('on',b.dataset.map==id));"
          "try{localStorage.setItem('bots_map',id)}catch(e){};if(window.renderMaps)renderMaps();window.scrollTo(0,0)}"
          "let __m='daybot';try{__m=localStorage.getItem('bots_map')||'daybot'}catch(e){};showMap(__m);</script>")
    return (HTML.replace("__MAPCSS__", bot_maps.CSS).replace("__MAP__", p1).replace("__MAPJS__", bot_maps.SCRIPTS))


def engines_html() -> str:
    """★ 10-24 /engines — 엔진 대항전만 바로 여는 화면(12-09부터 /bots에선 대항전 탭을 뺌 → 여기서만)."""
    return (HTML.replace("<title>봇 지도</title>", "<title>엔진 대항전</title>")
            .replace("<h1>🧭 봇 지도</h1>", "<h1>🏁 엔진 대항전</h1>")
            .replace('<div class="tabs">', '<div class="tabs" style="display:none">')
            .replace("__MAPCSS__", "").replace("__MAP__", "").replace("__MAPJS__", "")
            .replace("let __t=1;try{__t=localStorage.getItem('bots_tab')=='2'?2:1}catch(e){};tab(__t);", "tab(3);setV(ev);"))


NAV = """<nav class="nav" aria-label="메뉴">
<span class="ng"><a href="./" data-p="" title="홈" class="home">🏠</a></span>
<span class="ng"><i>🌅 아침</i><a href="weather" data-p="weather">🌦️ 날씨</a><a href="theme" data-p="theme">🧭 테마</a><a href="map" data-p="map">🗺️ 맵</a><a href="picks" data-p="picks">🎯 후보</a><a href="calendar" data-p="calendar">📅 달력</a><a href="stocknews" data-p="stocknews">📰 종목</a></span>
<span class="ng"><i>💼 계좌</i><a href="care" data-p="care">🛡️ KIWOOM CARE</a><a href="feed" data-p="feed">🗂️ 메시지</a></span>
<span class="ng"><i>🤖 봇</i><a href="bots" data-p="bots">🧭 봇 지도</a><a href="engines" data-p="engines">🏁 대항전</a><a class="ext" data-vbt="1" data-p="_vbt" href="http://100.81.218.118:5200/" title="가상 백테스터 연구소(:5200, Tailscale)">🧪 VBT ↗</a></span>
<span class="ng"><i>🤝 협업</i><a href="meeting" data-p="meeting">💬 회의실</a><a href="paste" data-p="paste">📥 붙여넣기</a></span>
<span class="ng"><i>🏡 생활</i><a href="life" data-p="life todo money sugar">🏡 생활</a><a href="agri" data-p="agri farm smartfarm">🌾 농업</a></span></nav>
<style>/* ★ 12-31 대장 대시보드 개편: 메뉴 묶음(아침·계좌·봇·협업·생활) · 글자 한 단계(1.1배, 맵 빼고) · 시인성·미래 느낌 */
.z11{zoom:1.1}
.nav{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin:0 0 12px;position:sticky;top:0;z-index:5;padding:9px 10px;
 background:rgba(15,17,23,.82);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);border:1px solid rgba(96,165,250,.18);
 border-radius:14px;box-shadow:0 4px 24px rgba(0,0,0,.35)}
.nav .ng{display:inline-flex;gap:5px;align-items:center}
.nav .ng i{font-style:normal;font-size:11px;color:#64748b;letter-spacing:.3px;margin-right:2px;white-space:nowrap}
.nav .ng+.ng{border-left:1px solid rgba(148,163,184,.22);padding-left:10px}
@media (max-width:1900px){.nav .ng i{display:none}.nav{gap:6px 8px}.nav a{padding:7px 9px}.nav .ng+.ng{padding-left:8px}}
.nav a.home{font-size:15px;padding:6px 10px}
@media (max-width:1600px){.nav{gap:6px 6px}.nav a{padding:7px 8px}.nav .ng{gap:4px}.nav .ng+.ng{padding-left:6px}}
.nav a.ext{border-style:dashed;border-color:#7c3aed88;color:#c4b5fd}.nav a.ext:hover{border-color:#a78bfa;color:#ede9fe}   /* PC 한 줄 — 묶음은 세로 칸막이로 */
.nav a{text-align:center;padding:7px 11px;white-space:nowrap;border-radius:10px;border:1px solid var(--bd,#2a2d3a);color:var(--sub,#94a3b8);
 text-decoration:none;font-size:13px;background:var(--card,#1a1d27);transition:all .15s}
.nav a:hover{color:#e2e8f0;border-color:#60a5fa;box-shadow:0 0 0 1px rgba(96,165,250,.25)}
.nav a.on{color:#fff;font-weight:700;border-color:transparent;background:linear-gradient(135deg,#2563eb,#7c3aed);box-shadow:0 0 14px rgba(99,102,241,.45)}
.subtab{display:flex;gap:8px;margin:0 0 14px}.subtab a{padding:9px 18px;border-radius:12px;border:1px solid #2a2d3a;background:#1a1d27;color:#94a3b8;
 text-decoration:none;font-size:15px;font-weight:600}.subtab a.on{color:#fff;background:linear-gradient(135deg,#0ea5e9,#6366f1);border-color:transparent;box-shadow:0 0 12px rgba(14,165,233,.4)}
</style>
<script>document.querySelectorAll('.nav a[data-vbt]').forEach(a=>{if(location.hostname)a.href=location.protocol+'//'+location.hostname+':5200/'});   // ★ 12-31 대장 'VBT로 넘나들게' — 지금 서버 이름 그대로 :5200
document.querySelectorAll('.nav a').forEach(a=>{const ps=(a.dataset.p||'').split(' ');
 if(ps.some(p=>p?location.pathname.endsWith('/'+p):/\/$/.test(location.pathname)))a.classList.add('on')});
if(document.body&&!/\/map$/.test(location.pathname))document.body.classList.add('z11');   // ★ 12-31 글자 한 단계(맵 빼고)
// ★ 11-26 대장 "맵에서 n 누르면 다음 화면으로" — n 다음 · p 이전 · 1~8 바로 가기(11-28 📅 달력 추가). 한글 입력 상태여도 되게 키 자리(e.code)로 봄,
//   입력칸(리나 PIN 등)에서 칠 땐 꺼짐. 큰 화면 모드(?tv=1)는 넘어가도 유지
// ★ 11-28 대장 "노트북 덮어 두고 마우스로" — 오른쪽 아래 ◀ ▶ 버튼(평소 흐리게, 마우스 올리면 진하게, 큰 화면 모드에서도 보임)
if(!window.__navKeys){window.__navKeys=1;
 const go=d=>{const L=[...document.querySelectorAll('.nav a:not(.ext)')];if(!L.length)return;let i=L.findIndex(a=>a.classList.contains('on'));if(i<0)i=0;
  const j=typeof d==='string'?+d:(i+d+L.length)%L.length;if(j===i||j<0||j>=L.length)return;
  const tv=new URLSearchParams(location.search).has('tv')||document.body.classList.contains('tv');location.href=L[j].getAttribute('href')+(tv?'?tv=1':'')};
 document.addEventListener('keydown',e=>{
 if(e.ctrlKey||e.metaKey||e.altKey)return;const t=e.target;if(t&&(/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)||t.isContentEditable))return;
 let j=null;if(e.code==='KeyN')j=1;else if(e.code==='KeyP')j=-1;
 else{const m=/^(Digit|Numpad)([1-9])$/.exec(e.code);if(m)j=String(+m[2]-1)}
 if(j==null)return;e.preventDefault();go(j)});
 const f=document.createElement('div');f.className='navfloat';
 f.innerHTML='<button type="button" title="이전 화면 (p)">◀</button><button type="button" title="다음 화면 (n)">▶</button>';
 const [b1,b2]=f.querySelectorAll('button');b1.onclick=()=>go(-1);b2.onclick=()=>go(1);
 const add=()=>document.body.appendChild(f);document.body?add():document.addEventListener('DOMContentLoaded',add)}</script>
<style>.navfloat{position:fixed;right:14px;bottom:14px;display:flex;gap:8px;z-index:50;opacity:.35;transition:opacity .2s}
.navfloat:hover{opacity:1}.navfloat button{width:52px;height:52px;border-radius:50%;border:1px solid var(--bd,#2a2d3a);
background:var(--card,#1a1d27);color:var(--tx,#e2e8f0);font-size:22px;cursor:pointer}</style>"""

HTML = """<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#0f1117">
<title>봇 지도</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8}
 *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 40px}
 h1{font-size:18px;margin:4px 0 2px}.sub{color:var(--sub);font-size:13px}
 .tabs{display:flex;gap:6px;margin:10px 0}.tabs button{flex:1;padding:8px;border-radius:10px;border:1px solid var(--bd);background:var(--card);color:var(--sub);font-size:15px}
 .tabs button.on{color:var(--tx);border-color:var(--tx);font-weight:700}
 .chips{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}.chip{padding:5px 10px;border-radius:14px;border:1px solid var(--bd);background:var(--card);color:var(--sub);font-size:13px}
 .mapbar{position:sticky;top:64px;z-index:4;background:var(--bg);padding:6px 0}.mapbar .chip{font-size:14px;padding:7px 13px;cursor:pointer}
 .mapbar .chip.on{color:#fff;font-weight:700;border-color:transparent;background:linear-gradient(135deg,#0ea5e9,#6366f1)}
 .vbar .chip{font-size:15px;padding:8px 16px;cursor:pointer}.vbar .chip.on{color:#fff;font-weight:700;border-color:transparent;background:linear-gradient(135deg,#2563eb,#7c3aed)}
 .tg2{display:block}@media (min-width:1100px){.tg2{display:grid;grid-template-columns:1fr 1fr;gap:0 16px;align-items:start}}
 .th3{font-size:16px;margin:14px 0 6px}.tt{width:100%;border-collapse:collapse;font-size:14px}.tt td,.tt th{padding:6px 5px;border-bottom:1px solid var(--bd);text-align:left}
 .tt th{color:var(--sub);font-weight:500;font-size:13px}.tmute{color:var(--sub);font-size:13px}.tsh{color:#c4b5fd;font-size:13px}.trl{color:#93c5fd;font-size:13px}
 .ch.tun{border-left-color:#3b82f6}.ch.tun.shadow{border-left-color:#7c3aed;background:#1b1830}.tline{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}
 .tb{color:#ef4444;font-weight:700}.tw{color:#facc15;font-weight:700}.ts2{color:#94a3b8;font-weight:700}
 .chip.on{color:var(--tx);border-color:var(--tx)}
 .bot{background:var(--card);border:1px solid var(--bd);border-radius:12px;margin:8px 0;overflow:hidden}
 .bh{display:flex;justify-content:space-between;align-items:center;padding:12px;cursor:pointer}
 .bn{font-size:17px;font-weight:700}.bs{font-size:13px;color:var(--sub);margin-top:2px}
 .badge{font-size:12px;background:#7c3aed;color:#fff;border-radius:8px;padding:1px 6px;margin-left:6px}
 .bb{padding:0 12px 10px;display:none}.bot.open .bb{display:block}
 .gt{font-size:14px;color:var(--sub);margin:10px 0 4px;font-weight:700}
 .it{font-size:15px;line-height:1.45;padding:3px 0 3px 10px;border-left:2px solid var(--bd);margin:3px 0}
 .it.new{border-left-color:#7c3aed}.nw{font-size:12px;color:#c4b5fd;margin-left:4px}
 .day{color:var(--sub);font-size:13px;margin:14px 0 4px;border-bottom:1px solid var(--bd);padding-bottom:2px}
 .ch{background:var(--card);border:1px solid var(--bd);border-left:5px solid #64748b;border-radius:10px;padding:8px 10px;margin:6px 0;font-size:15px;line-height:1.45}
 .tg{font-size:12px;color:#fff;border-radius:8px;padding:0 6px;margin-right:6px}
 details{margin-top:14px}summary{color:var(--sub);font-size:14px;cursor:pointer}
 .er{background:var(--card);border:1px solid var(--bd);border-radius:10px;padding:8px 10px;margin:6px 0}
 .eh{display:flex;justify-content:space-between;font-size:15px}.eb{height:6px;border-radius:3px;margin-top:5px;background:var(--bd);overflow:hidden}
 .eb i{display:block;height:100%}.es{font-size:13px;color:var(--sub);margin-top:3px}.tot{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}
 .tot span{font-size:13px;border:1px solid var(--bd);border-radius:8px;padding:3px 8px;background:var(--card)}
 .git{font-size:13px;color:var(--sub);padding:3px 0;border-bottom:1px dashed var(--bd)}.git b{color:var(--tx);font-weight:400}
 a.chip{text-decoration:none}__MAPCSS__
</style></head><body>
""" + NAV + """
<h1>🧭 봇 지도</h1><div class="sub" id="at">불러오는 중…</div>
<div class="tabs"><button id="t1" class="on" onclick="tab(1)">🧭 지도</button><button id="t2" onclick="tab(2)">📜 변경 이력</button><button id="t3" style="display:none" onclick="tab(3)">🏁 대항전</button></div>
<div id="p1">__MAP__</div>
<div id="p2" style="display:none"><div class="chips" id="cf"></div><div id="cl"></div>
 <details><summary>🛠️ 개발 기록(git, 최근 14일)</summary><div id="gl"></div></details></div>
<div id="p3" style="display:none">
 <div class="chips vbar"><button class="chip" id="vb-e" onclick="setV('e')">🏁 엔진 대항전</button><button class="chip" id="vb-t" onclick="setV('t')">🚇 매수 터널</button></div>
 <div id="p3e"><div class="chips" id="ep"></div><div class="sub" id="es"></div><div id="el"></div>
 <div class="sub" style="margin-top:10px">sbot·daybot은 '산 곳', cbot은 '판 이유'별 · 금액은 매수·매도가 차이×수량(수수료 전) · 리나는 수량 기록이 없어 수익률만</div></div>
 <div id="p3t" style="display:none"><div class="chips" id="tp"></div><div class="chips" id="tk"></div><div class="sub" id="ts"></div>
  <div class="tg2"><div><h3 class="th3">📊 판정별 그 뒤 성적</h3><div id="tgr"></div></div><div><h3 class="th3">🚧 관문별 — 막은 종목 그 뒤</h3><div id="tga"></div></div></div>
  <h3 class="th3">📜 판정 목록</h3><div id="tl"></div>
  <div class="sub" style="margin-top:10px">실제 = 봇이 사려던 순간 터널 판정 · 👻 그림자 = 칸이 없어 못 산 후보를 판정만(주문 0, 12-31~) · 성적 = 사려던 값 대비 당일·D+1·D+5·D+10 종가 수익(리나 20:45 채점 — D+5는 1주일 뒤부터) · 1-28쯤 이 숫자로 관문 조이기</div></div>
</div>
__MAPJS__
<script>
let D=null,fc='전체',openSet=new Set();
try{openSet=new Set(JSON.parse(localStorage.getItem('bots_open')||'[]'));fc=localStorage.getItem('bots_fc')||'전체'}catch(e){}
const esc=s=>s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
let ep='week';try{ep=localStorage.getItem('bots_ep')||'week'}catch(e){}
const P={day:'오늘',week:'이번 주',month:'이번 달'};
const won=n=>(n>0?'+':'')+Math.round(n).toLocaleString('ko-KR')+'원';
async function loadE(){
 document.getElementById('ep').innerHTML=Object.entries(P).map(([k,v])=>`<button class="chip ${ep==k?'on':''}" onclick="setE('${k}')">${v}</button>`).join('');
 try{const E=await (await fetch('api/engines?p='+ep)).json();
  const mx=Math.max(1,...E.rows.filter(r=>r.krw!=null).map(r=>Math.abs(r.krw)));
  document.getElementById('es').innerHTML=`<div class="tot">${Object.entries(E.totals).map(([b,v])=>`<span>${({sbot:'🤖 sbot',daybot:'⚡ daybot',cbot:'🪙 cbot'})[b]||b} <b style="color:${v>=0?'#ef4444':'#4dabf7'}">${won(v)}</b></span>`).join('')}</div>${E.since} 이후 매도 기준`;
  document.getElementById('el').innerHTML=E.rows.map((r,i)=>{const c=(r.krw??r.avg??0)>=0?'#ef4444':'#4dabf7';
   const w=r.krw==null?0:Math.abs(r.krw)/mx*100;
   return `<div class="er"><div class="eh"><span>${i+1}. ${r.bot_name} · <b>${esc(r.engine)}</b></span><b style="color:${c}">${r.krw==null?'-':won(r.krw)}</b></div>
    <div class="eb"><i style="width:${w}%;background:${c}"></i></div>
    <div class="es">${r.n}건 · 승 ${r.wins} · 평균 ${r.avg==null?'-':(r.avg>0?'+':'')+r.avg.toFixed(2)+'%'}</div></div>`}).join('')||'<div class="er">이 기간엔 매도 기록이 없어요</div>';
 }catch(e){document.getElementById('el').innerHTML='<div class="er">⚠️ 불러오기 실패</div>'}
}
function setE(k){ep=k;try{localStorage.setItem('bots_ep',k)}catch(e){};loadE()}
// ★ 12-31 대장 "그림자 판정 결과물도 확인" — 대항전 안 '🚇 매수 터널' 보기
let ev='e',tpp='all',tkk='all';try{ev=localStorage.getItem('eng_view')||'e';tpp=localStorage.getItem('tun_p')||'all';tkk=localStorage.getItem('tun_k')||'all'}catch(e){}
const TP={day:'오늘',week:'이번 주',all:'터널 시작(12-28)부터'},TK={all:'전체',real:'실제',shadow:'👻 그림자'};
const pc2=v=>v==null?'<span class="tmute">-</span>':`<span style="color:${v>0?'#ef4444':(v<0?'#4dabf7':'inherit')}">${v>0?'+':''}${(+v).toFixed(2)}%</span>`;
function setV(k){ev=k;try{localStorage.setItem('eng_view',k)}catch(e){};
 document.getElementById('p3e').style.display=k=='e'?'':'none';document.getElementById('p3t').style.display=k=='t'?'':'none';
 document.getElementById('vb-e').classList.toggle('on',k=='e');document.getElementById('vb-t').classList.toggle('on',k=='t');
 if(k=='t')loadT();else loadE()}
function setT(a,k){if(a=='p')tpp=k;else tkk=k;try{localStorage.setItem('tun_p',tpp);localStorage.setItem('tun_k',tkk)}catch(e){};loadT()}
async function loadT(){
 document.getElementById('tp').innerHTML=Object.entries(TP).map(([k,v])=>`<button class="chip ${tpp==k?'on':''}" onclick="setT('p','${k}')">${v}</button>`).join('');
 document.getElementById('tk').innerHTML=Object.entries(TK).map(([k,v])=>`<button class="chip ${tkk==k?'on':''}" onclick="setT('k','${k}')">${v}</button>`).join('');
 try{const T=await (await fetch('api/tunnel?p='+tpp+'&t='+Date.now(),{cache:'no-store'})).json();
  const keep=x=>tkk=='all'||(tkk=='shadow')==!!x.shadow;
  const C=T.counts||{};
  document.getElementById('ts').textContent=`${T.since}부터 · 실제 ${C.real||0}종목 · 👻 그림자 ${C.shadow||0}종목 · ${C.days||0}일`;
  const kind=x=>x.shadow?'<span class="tsh">👻 그림자</span>':'<span class="trl">실제</span>';
  const g=(T.grade||[]).filter(keep);
  document.getElementById('tgr').innerHTML=g.length?`<table class="tt"><tr><th>구분</th><th>판정</th><th>종목</th><th>D+1</th><th>D+5</th><th>D+10</th><th>D+5 오름</th></tr>`+
   g.map(r=>`<tr><td>${kind(r)}</td><td><b>${r.label}</b>${r.bought?` <span class="tmute">(산 것 ${r.bought})</span>`:''}</td><td>${r.n}</td><td>${pc2(r.d1)}</td><td>${pc2(r.d5)}${r.n5&&r.n5<r.n?` <span class="tmute">${r.n5}건</span>`:''}</td><td>${pc2(r.d10)}</td><td>${r.up5==null?'<span class="tmute">-</span>':r.up5+'%'}</td></tr>`).join('')+'</table>'
   :'<div class="er">아직 판정 기록이 없어요 — 1-4(월) 10시 개장부터 쌓여요</div>';
  const a=(T.gates||[]).filter(keep);
  document.getElementById('tga').innerHTML=a.length?`<table class="tt"><tr><th>구분</th><th>막은 관문</th><th>종목</th><th>D+1</th><th>D+5</th><th>D+5 오름</th></tr>`+
   a.map(r=>`<tr><td>${kind(r)}</td><td>${esc(r.gate)}</td><td>${r.n}</td><td>${pc2(r.d1)}</td><td>${pc2(r.d5)}</td><td>${r.up5==null?'<span class="tmute">-</span>':r.up5+'%'}</td></tr>`).join('')+'</table>'+
   '<div class="tmute" style="margin-top:4px">D+5가 마이너스·오름 비율이 낮을수록 "잘 막은" 관문</div>'
   :'<div class="er">skip한 종목이 아직 없어요</div>';
  let day='',h='';
  for(const x of (T.items||[]).filter(keep)){
   if(x.day!=day){day=x.day;h+=`<div class="day">${day}</div>`;}
   const cls=x.action=='buy'?'tb':(x.action=='wait'?'tw':'ts2');
   h+=`<div class="ch tun ${x.shadow?'shadow':''}"><div class="tline"><span>${kind(x)} <b>${esc(x.name||x.code)}</b> <span class="tmute">${esc(x.code)} · ${x.bot} · ${esc(x.engine||'')}</span></span>`+
    `<span class="${cls}">${({buy:x.bought?'✅ 삼':'통과',wait:'⏳ 대기로 끝',skip:'⛔ skip'})[x.action]||x.action}</span></div>`+
    `<div class="tmute">${x.first}${x.last!=x.first?'~'+x.last:''} · 판정 ${x.n}번${x.waited&&x.action!='wait'?' (대기 거쳐)':''}${x.why?' · '+esc(x.why):''}${x.slot?' · 칸: '+esc(x.slot):''}</div>`+
    `<div class="tmute">성적 당일 ${pc2(x.d0)} · D+1 ${pc2(x.d1)} · D+5 ${pc2(x.d5)} · D+10 ${pc2(x.d10)}</div></div>`;
  }
  document.getElementById('tl').innerHTML=h||'<div class="er">이 기간엔 판정 기록이 없어요</div>';
 }catch(e){document.getElementById('tl').innerHTML='<div class="er">⚠️ 불러오기 실패</div>'}
}
function tab(n){if(n==3)loadE();[1,2,3].forEach(i=>{document.getElementById('p'+i).style.display=i==n?'':'none';document.getElementById('t'+i).classList.toggle('on',i==n)});
 if(n==1&&window.renderMaps)renderMaps();   // 지도는 보이는 상태에서 그려야 그림 크기가 맞음
 if(n!=3)try{localStorage.setItem('bots_tab',n)}catch(e){}}
function tog(id){openSet.has(id)?openSet.delete(id):openSet.add(id);try{localStorage.setItem('bots_open',JSON.stringify([...openSet]))}catch(e){};render()}
function setF(t){fc=t;try{localStorage.setItem('bots_fc',t)}catch(e){};render()}
function render(){
 document.getElementById('cf').innerHTML=['전체',...D.targets].map(t=>`<button class="chip ${fc==t?'on':''}" onclick="setF('${t}')">${t}</button>`).join('');
 let day='',h='';
 for(const c of D.changes){if(fc!='전체'&&c.target!=fc)continue;if(c.date!=day){day=c.date;h+=`<div class="day">${day}</div>`}
  h+=`<div class="ch" style="border-left-color:${c.color}"><span class="tg" style="background:${c.color}">${c.icon} ${esc(c.target)}</span>${esc(c.text)}</div>`}
 document.getElementById('cl').innerHTML=h||'<div class="ch">기록 없음</div>';
 document.getElementById('gl').innerHTML=D.git.map(g=>`<div class="git">${g.when} <b>${esc(g.msg)}</b></div>`).join('');
}
async function load(){try{D=await (await fetch('api/bots')).json();
 document.getElementById('at').textContent=`봇이 바뀌면 지도도 같이 고침 · 변경 이력 ${D.changes.length}건`;render()}
 catch(e){document.getElementById('at').textContent='⚠️ 불러오기 실패'}}
let __t=1;try{__t=localStorage.getItem('bots_tab')=='2'?2:1}catch(e){};tab(__t);
load();
</script></body></html>"""
