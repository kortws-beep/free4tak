"""
meeting_room.py — 💬 삼자 회의실 (대장 · 누리 · 아라, 대시보드 /meeting, 2026-12-17 아라 초안)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-17): "우리 셋이 협업을 많이 하잖아 — 셋이 대화할 수 있는 공간이 대시보드에 있으면 좋겠다."
  · 공유 파일 `/home/free4tak/다운로드/아라/01_회의실.md`에 시간 순서대로 메시지를 이어 적음.
  · 대장은 대시보드 `/meeting`에서 카톡방처럼 글을 쓰고(@누리/@아라/@둘다),
    누리·아라는 부를 때만 파일 끝 몇 줄만 읽고 같은 형식으로 답글을 이어 붙임(토큰 낭비 0원).
  · 위쪽에 `00_협업판.md` 요약도 접어서 같이 볼 수 있음.
  · 쓰기 API(`/api/meeting/post`)는 대시보드 PIN 확인 필수.
"""
import datetime
import fcntl
import os
import re

DEFAULT_ARA_DIR = "/home/free4tak/다운로드/아라"
MEETING_FILE = os.environ.get("MEETING_FILE") or os.path.join(DEFAULT_ARA_DIR, "01_회의실.md")
BOARD_FILE = os.environ.get("BOARD_FILE") or os.path.join(DEFAULT_ARA_DIR, "00_협업판.md")

HEADER = (
    "# 💬 삼자 회의실 (대장 · 누리 · 아라)\n\n"
    "> 새 글은 아래로 이어집니다. 아라·누리는 부를 때 끝부분만 읽고 같은 형식으로 답합니다.\n\n"
    "---\n"
)

# 구분선: <!-- MSG 2026-12-17 18:50 | 대장 | @누리 @아라 -->
_MSG_RE = re.compile(
    r"^<!--\s*MSG\s+(?P<ts>[^|]+?)\s*\|\s*(?P<who>[^|]+?)(?:\s*\|\s*(?P<to>[^>]*?))?\s*-->\s*$"
)
ALLOWED_SPEAKERS = ("대장", "누리", "아라", "메모")
MAX_BODY_LEN = 4000


def parse_messages(text: str) -> list:
    """`01_회의실.md` 원문에서 메시지 목록 [{ts, who, to, body}]를 파싱한다."""
    msgs = []
    cur = None
    buf = []
    for raw in (text or "").splitlines():
        m = _MSG_RE.match(raw.strip())
        if m:
            if cur is not None:
                cur["body"] = "\n".join(buf).strip()
                if cur["body"]:
                    msgs.append(cur)
            cur = {
                "ts": m.group("ts").strip(),
                "who": m.group("who").strip(),
                "to": (m.group("to") or "").strip(),
                "body": "",
            }
            buf = []
        elif cur is not None:
            buf.append(raw)
    if cur is not None:
        cur["body"] = "\n".join(buf).strip()
        if cur["body"]:
            msgs.append(cur)
    return msgs


def read_room(limit: int = 30, path: str = None, board_path: str = None) -> dict:
    """회의실 메시지(최근 limit개)와 협업판 요약을 돌려준다."""
    fpath = path or MEETING_FILE
    bpath = board_path or BOARD_FILE
    raw = ""
    if os.path.exists(fpath):
        with open(fpath, "r", encoding="utf-8") as f:
            raw = f.read()
    all_msgs = parse_messages(raw)
    total = len(all_msgs)
    if limit and limit > 0 and total > limit:
        shown = all_msgs[-limit:]
    else:
        shown = all_msgs
    board_md = ""
    if os.path.exists(bpath):
        try:
            with open(bpath, "r", encoding="utf-8") as f:
                board_md = f.read()[:6000]
        except OSError:
            board_md = ""
    return {
        "ok": True,
        "total": total,
        "messages": shown,
        "board": board_md,
        "file": fpath,
        "now": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def append_message(who: str, body: str, to: str = "", path: str = None, now: datetime.datetime = None) -> dict:
    """회의실 파일 끝에 새 메시지를 안전하게(파일 락) 이어 쓴다."""
    who_c = (who or "대장").strip()
    if who_c not in ALLOWED_SPEAKERS:
        who_c = "대장"
    body_c = (body or "").strip()
    if not body_c:
        return {"ok": False, "msg": "내용을 입력해 주세요."}
    if len(body_c) > MAX_BODY_LEN:
        body_c = body_c[:MAX_BODY_LEN]
    # 주석 구분자 깨짐 방지
    body_c = body_c.replace("<!-- MSG", "[MSG").replace("-->", "->")
    to_c = (to or "").strip().replace("|", " ").replace("-->", "")[:60]
    ts = (now or datetime.datetime.now()).strftime("%Y-%m-%d %H:%M")

    fpath = path or MEETING_FILE
    os.makedirs(os.path.dirname(os.path.abspath(fpath)), exist_ok=True)
    block = f"\n<!-- MSG {ts} | {who_c} | {to_c} -->\n{body_c}\n"

    with open(fpath, "a+", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.seek(0, os.SEEK_END)
            if f.tell() == 0:
                f.write(HEADER)
            f.write(block)
            f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)

    return {"ok": True, "message": {"ts": ts, "who": who_c, "to": to_c, "body": body_c}}


def clear_room(path: str = None, archive_dir: str = None, now: datetime.datetime = None) -> dict:
    """현재 회의록을 `archive/`에 백업한 뒤 회의실을 초기화(HEADER만 남김)한다."""
    fpath = path or MEETING_FILE
    if not os.path.exists(fpath):
        return {"ok": True, "archived": "", "cleared": 0, "msg": "이미 비어 있어요."}

    adir = archive_dir or os.path.join(os.path.dirname(os.path.abspath(fpath)), "archive")
    stamp = (now or datetime.datetime.now()).strftime("%Y-%m-%d_%H%M")
    stem = os.path.splitext(os.path.basename(fpath))[0]

    with open(fpath, "r+", encoding="utf-8") as f:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            raw = f.read()
            msgs = parse_messages(raw)
            if not msgs:
                return {"ok": True, "archived": "", "cleared": 0, "msg": "이미 비어 있어요."}
            os.makedirs(adir, exist_ok=True)
            arch_name = f"{stem}_{stamp}.md"
            arch_path = os.path.join(adir, arch_name)
            idx = 1
            while os.path.exists(arch_path):
                arch_name = f"{stem}_{stamp}_{idx:02d}.md"
                arch_path = os.path.join(adir, arch_name)
                idx += 1
            with open(arch_path, "w", encoding="utf-8") as af:
                af.write(raw)
            f.seek(0)
            f.truncate(0)
            f.write(HEADER)
            f.flush()
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)

    return {
        "ok": True,
        "archived": arch_name,
        "cleared": len(msgs),
        "msg": f"✅ {len(msgs)}건 백업(archive/{arch_name}) 후 비웠어요!",
    }


HTML = r"""<!DOCTYPE html>
<html lang="ko"><head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="apple-mobile-web-app-capable" content="yes"><meta name="mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#0f1117">
<title>💬 삼자 회의실</title>
<style>
 :root{--bg:#0f1117;--card:#1a1d27;--bd:#2a2d3a;--tx:#e2e8f0;--sub:#94a3b8}
 *{box-sizing:border-box}
 body{margin:0;background:var(--bg);color:var(--tx);font-family:-apple-system,'Noto Sans KR',sans-serif;padding:4px 16px 190px}
 h1{font-size:19px;margin:4px 0 2px}.sub{color:var(--sub);font-size:13px}
 .bar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin:8px 0}
 .btn{padding:6px 10px;border-radius:10px;border:1px solid var(--bd);background:var(--card);color:var(--tx);font-size:13px;cursor:pointer}
 .btn.on{border-color:#38bdf8;color:#38bdf8;font-weight:700}
 .btn.copy{border-color:#334155;color:#cbd5e1}
 .btn.danger{border-color:#7f1d1d;color:#fca5a5}
 .btn:active{transform:scale(.98)}
 details.board{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:8px 12px;margin:8px 0}
 details.board summary{cursor:pointer;font-size:14px;color:#cbd5e1;font-weight:700}
 details.board pre{white-space:pre-wrap;font-size:13px;color:var(--sub);margin:8px 0 2px;line-height:1.5;font-family:ui-monospace,monospace}
 .room{display:flex;flex-direction:column;gap:10px;margin:10px 0}
 .msg{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:10px 13px;max-width:92%;line-height:1.55;font-size:15px}
 .msg.boss{align-self:flex-end;border-color:#f59e0b66;background:#1f1b14}
 .msg.nuri{align-self:flex-start;border-color:#a855f766;background:#1b1726}
 .msg.ara{align-self:flex-start;border-color:#06b6d466;background:#131f26}
 .msg.memo{align-self:center;border-color:#475569;max-width:100%;font-size:14px}
 .mh{display:flex;gap:8px;align-items:center;margin-bottom:4px;font-size:13px;flex-wrap:wrap}
 .who{font-weight:700}
 .boss .who{color:#fbbf24}.nuri .who{color:#c084fc}.ara .who{color:#22d3ee}.memo .who{color:#94a3b8}
 .to{background:#0f1117;border:1px solid var(--bd);border-radius:8px;padding:1px 6px;font-size:12px;color:#cbd5e1}
 .ts{color:var(--sub);margin-left:auto;font-size:12px}
 .mb{white-space:pre-wrap;word-break:break-word}
 .mb code{background:#0f1117;padding:1px 5px;border-radius:5px;font-size:13px;color:#93c5fd}
 .empty{color:var(--sub);text-align:center;padding:30px 10px;font-size:14px}
 .composer{position:fixed;left:0;right:0;bottom:0;background:#12151ee8;backdrop-filter:blur(8px);border-top:1px solid var(--bd);padding:8px 14px 12px;z-index:20}
 .ci{max-width:1100px;margin:0 auto;display:flex;flex-direction:column;gap:6px}
 .crow{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
 .tag{padding:4px 9px;border-radius:12px;border:1px solid var(--bd);background:var(--card);color:var(--sub);font-size:13px;cursor:pointer}
 .tag.on{border-color:#fbbf24;color:#fbbf24;font-weight:700}
 .pin{width:96px;padding:5px 8px;border-radius:8px;border:1px solid var(--bd);background:var(--bg);color:var(--tx);font-size:13px;margin-left:auto}
 .cbox{display:flex;gap:8px}
 textarea{flex:1;min-height:48px;max-height:140px;resize:vertical;padding:9px 11px;border-radius:10px;border:1px solid var(--bd);background:var(--bg);color:var(--tx);font-size:15px;font-family:inherit}
 .send{padding:0 16px;border-radius:10px;border:0;background:#f59e0b;color:#0f1117;font-weight:700;font-size:15px;cursor:pointer;white-space:nowrap}
 .send:disabled{opacity:.5}
 .toast{position:fixed;top:56px;right:16px;background:#1e293b;border:1px solid #38bdf8;color:#e2e8f0;padding:8px 12px;border-radius:10px;font-size:13px;display:none;z-index:60}
 /* ★ 12-31 대장 "회의실만 메뉴 구성이 달라 이질감" — 메뉴는 다른 화면처럼 가로 전체, 회의 글만 가운데 폭 */
 body>h1,body>.sub,body>.bar,body>details.board,body>.room{max-width:1100px;margin-left:auto;margin-right:auto}
</style></head><body>
<h1>💬 삼자 회의실 <span class="sub" id="st">불러오는 중…</span></h1>
<div class="bar">
 <button class="btn on" id="l10" onclick="setLim(10)">최근 10개</button>
 <button class="btn" id="l30" onclick="setLim(30)">최근 30개</button>
 <button class="btn" id="l0" onclick="setLim(0)">전체</button>
 <button class="btn on" id="auto" onclick="toggleAuto()">자동갱신 10초</button>
 <button class="btn" onclick="load(true)">🔄 새로고침</button>
 <button class="btn copy" onclick="copyPing('누리')">📋 누리 호출 복사</button>
 <button class="btn copy" onclick="copyPing('아라')">📋 아라 호출 복사</button>
 <button class="btn danger" onclick="clearRoom()" title="현재 글을 archive/에 백업하고 비우기">🧹 비우기</button>
</div>
<details class="board"><summary>🤝 협업판 요약 (00_협업판.md 펼쳐 보기)</summary><pre id="board">불러오는 중…</pre></details>
<div class="room" id="room"></div>
<div class="toast" id="toast"></div>
<div class="composer"><div class="ci">
 <div class="crow">
  <span style="font-size:12px;color:var(--sub)">호출:</span>
  <button type="button" class="tag on" data-to="@누리 @아라" onclick="pickTo(this)">@둘다</button>
  <button type="button" class="tag" data-to="@누리" onclick="pickTo(this)">@누리</button>
  <button type="button" class="tag" data-to="@아라" onclick="pickTo(this)">@아라</button>
  <button type="button" class="tag" data-to="" onclick="pickTo(this)">태그없음</button>
  <input class="pin" id="pin" type="password" placeholder="PIN" title="대시보드 PIN (브라우저 기억)">
 </div>
 <div class="cbox">
  <textarea id="txt" placeholder="대장 안건을 적고 전송 (Ctrl+Enter)…"></textarea>
  <button class="send" id="send" onclick="sendMsg()">전송</button>
 </div>
</div></div>
<script>
const $=id=>document.getElementById(id);
let LIM=10, AUTO=true, TO='@누리 @아라', LAST_TOTAL=-1, TIMER=null;
$('pin').value=localStorage.getItem('dash_pin')||'';
$('pin').addEventListener('change',()=>{localStorage.setItem('dash_pin',$('pin').value);load(true)});
const esc=s=>String(s||'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const fmt=s=>esc(s).replace(/`([^`\n]+)`/g,'<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g,'<b>$1</b>');
const cls=w=>w==='대장'?'boss':w==='누리'?'nuri':w==='아라'?'ara':'memo';
const icon=w=>w==='대장'?'👑':w==='누리'?'🟣':w==='아라'?'🌊':'📝';
function toast(m){const t=$('toast');t.textContent=m;t.style.display='block';clearTimeout(t._t);t._t=setTimeout(()=>t.style.display='none',2200);}
function setLim(n){LIM=n;['l10','l30','l0'].forEach(i=>$(i).classList.remove('on'));$(n===10?'l10':n===30?'l30':'l0').classList.add('on');load(true);}
function toggleAuto(){AUTO=!AUTO;$('auto').classList.toggle('on',AUTO);$('auto').textContent=AUTO?'자동갱신 10초':'자동갱신 끔';}
function pickTo(el){TO=el.dataset.to;document.querySelectorAll('.tag').forEach(b=>b.classList.remove('on'));el.classList.add('on');}
function copyPing(who){
 const txt=`회의실(01_회의실.md) 끝부분 읽고 ${who} 의견 답글로 남겨 줘.`;
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(txt).then(()=>toast(`${who} 호출 문구 복사 완료!`));}
 else{prompt('복사해서 붙여 넣으세요:',txt);}
}
async function load(scroll){
 try{
  const pin=$('pin').value.trim();
  if(!pin){$('st').textContent='🔒 오른쪽 아래 PIN을 넣어 주세요';$('room').innerHTML='';$('board').textContent='';return;}
  const r=await fetch('api/meeting',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin,limit:LIM})});
  const d=await r.json();
  if(!d.ok){$('st').textContent=d.pin===false?'🔒 PIN이 틀렸어요':'오류';$('room').innerHTML='';$('board').textContent='';return;}
  $('st').textContent=`총 ${d.total}건 · ${d.now.slice(11,16)} 갱신`;
  $('board').textContent=d.board||'(협업판 없음)';
  const room=$('room');
  if(!d.messages.length){room.innerHTML='<div class="empty">아직 회의 글이 없어요. 아래에서 첫 안건을 올려 보세요!</div>';return;}
  const changed=d.total!==LAST_TOTAL;LAST_TOTAL=d.total;
  room.innerHTML=d.messages.map(m=>`<div class="msg ${cls(m.who)}">
   <div class="mh"><span class="who">${icon(m.who)} ${esc(m.who)}</span>${m.to?`<span class="to">${esc(m.to)}</span>`:''}<span class="ts">${esc(m.ts)}</span></div>
   <div class="mb">${fmt(m.body)}</div></div>`).join('');
  if(scroll||changed){window.scrollTo({top:document.body.scrollHeight,behavior:'smooth'});}
 }catch(e){$('st').textContent='연결 오류';}
}
async function sendMsg(){
 const body=$('txt').value.trim();if(!body)return;
 const pin=$('pin').value.trim();localStorage.setItem('dash_pin',pin);
 $('send').disabled=true;
 try{
  const r=await fetch('api/meeting/post',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({who:'대장',to:TO,body,pin})});
  const d=await r.json();
  if(!d.ok){toast(d.msg||'저장 실패');return;}
  $('txt').value='';toast('전송 완료!');await load(true);
 }catch(e){toast('전송 오류');}finally{$('send').disabled=false;}
}
async function clearRoom(){
 const pin=$('pin').value.trim();
 if(!pin){toast('🔒 먼저 오른쪽 아래 PIN을 넣어 주세요');return;}
 if(!confirm('현재 회의록을 archive/에 백업하고 회의실을 비울까요?'))return;
 try{
  const r=await fetch('api/meeting/clear',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin})});
  const d=await r.json();
  if(!d.ok){toast(d.msg||'비우기 실패');return;}
  LAST_TOTAL=-1;toast(d.msg||'비웠어요!');await load(true);
 }catch(e){toast('비우기 오류');}
}
$('txt').addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();sendMsg();}});
load(true);
TIMER=setInterval(()=>{if(AUTO)load(false);},10000);
</script></body></html>
"""
