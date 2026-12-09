"""
mtn_video_capture.py — MTN 아침 시황 '화면'(표·자막)까지 데이터로 (2026-12-04 시험, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-02): "아침시황 06~08시는 비디오 녹화로 데이터 추출 — 많은 내용이 표나 자막으로 대체되고 있네."
지금 MTN 아침 요약(mtn_morning_brief.py)은 소리만 받아써서 화면에만 나오는 지수표·수급표·특징주 자막을 놓침.
  ① record : 라이브 영상(소리 없이, 720p 이하)을 06:00~08:11 녹화 → logs/mtn_video/YYYYMMDD.mp4
  ② frames : 화면이 크게 바뀔 때만 사진(ffmpeg 장면 전환 + 30초마다 한 장) → 비슷한 사진은 버림(작게 줄인 흑백 비교)
  ③ read   : 사진을 AI(ANTHROPIC_MODEL, 이미지 입력)가 읽어 표·자막 글자를 정리(JSON) → 비용(토큰) 계산
  ④ report : 사진 수·읽은 내용 요약·하루 비용 — 대장 판단용(반영 여부)
실행: venv/bin/python intelligence/mtn_video_capture.py record|frames|read|report [YYYYMMDD]
"""
import base64
import datetime
import glob
import json
import os
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
sys.path.insert(0, _HERE)
OUT = os.path.join(_BASE, "logs", "mtn_video")
YTDLP = os.path.join(_BASE, "venv", "bin", "yt-dlp")
START, END = "0600", "0811"
WAIT_UNTIL = "0730"
VIDEO_FMT = "bv*[height<=720][height>=480]/bv*[height<=720]/b[height<=720]"
SCENE = 0.25          # 장면 전환 민감도(0~1, 작을수록 많이)
EVERY_SEC = 30        # 장면 전환이 없어도 이 간격으로 한 장
DUP_DIFF = 6.0        # 앞 사진과 평균 밝기 차이가 이보다 작으면 같은 화면으로 봄
# ★ 12-06 개선(대장 숙제): 맨 아래 흐르는 시세 띠(720p 기준 아래 98px)는 계속 바뀌어 같은 화면도 다른 사진으로 잡히고
#   AI 토큰만 먹음 → 비교·읽기 모두 잘라냄. 읽기는 하이쿠(소넷 대비 약 1/20 값, 12-04 40장 비교로 결정).
CROP_BOTTOM = 98
VIDEO_MODEL = os.getenv("MTN_VIDEO_MODEL", "claude-haiku-5-5")


def _day(arg=None):
    return arg or datetime.date.today().strftime("%Y%m%d")


def record(day=None):
    import mtn_morning_brief as mb
    day = _day(day)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{day}.mp4")
    now = datetime.datetime.now()
    while now.strftime("%H%M") < START:
        time.sleep(20)
        now = datetime.datetime.now()
    vid = ""
    while not vid and datetime.datetime.now().strftime("%H%M") < WAIT_UNTIL:
        vid = mb.live_video_id()
        if not vid:
            time.sleep(60)
    if not vid:
        print("라이브 못 찾음 — 오늘 녹화 쉼")
        return None
    end = datetime.datetime.now().replace(hour=int(END[:2]), minute=int(END[2:]), second=0, microsecond=0)
    sec = max(60, int((end - datetime.datetime.now()).total_seconds()))
    print(f"{datetime.datetime.now():%H:%M:%S} 녹화 시작 {vid} {sec}초 → {path}", flush=True)
    # ★ 12-08 아라 검토 1: 압축·끊김 살리기·끊기면 남은 시간 이어 받기(intelligence/live_record.py) — 2시간 11분 한 통이라
    #   중간에 한 번만 끊겨도 .part로 남아 그날 녹화가 통째로 실패 처리될 수 있었음
    import live_record
    ok = live_record.record(f"https://www.youtube.com/watch?v={vid}", VIDEO_FMT, path, end,
                            log=lambda m: print(m, flush=True))
    print(f"{datetime.datetime.now():%H:%M:%S} 녹화 {'끝' if ok else '실패'}", flush=True)
    return path if ok else None


def _crop(im):
    """시세 띠(아래 CROP_BOTTOM px, 720p 기준 비율) 잘라냄."""
    w, h = im.size
    return im.crop((0, 0, w, h - int(h * CROP_BOTTOM / 720)))


def frames(day=None):
    """장면 전환 + 30초마다 → 비슷한 것 버림. → 남은 사진 경로들."""
    from PIL import Image, ImageChops, ImageStat
    day = _day(day)
    src = os.path.join(OUT, f"{day}.mp4")
    fdir = os.path.join(OUT, day)
    os.makedirs(fdir, exist_ok=True)
    for f in glob.glob(os.path.join(fdir, "*.jpg")):
        os.remove(f)
    vf = f"select='gt(scene,{SCENE})+isnan(prev_selected_t)+gte(t-prev_selected_t,{EVERY_SEC})',showinfo"
    # ★ 12-06 CPU 다 쓰지 않게(12-05 CPU 풀로드 중 서버 다운) 스레드 4개로
    subprocess.run(["ffmpeg", "-loglevel", "error", "-threads", "4", "-i", src, "-vf", vf, "-vsync", "vfr", "-q:v", "3",
                    os.path.join(fdir, "f_%05d.jpg")], check=False)
    # 각 사진의 영상 속 시각(초) — showinfo 없이 파일 순서만 쓰고, 시각은 ffprobe로 따로 안 뽑음(시험이라 단순하게)
    kept, prev = [], None
    for f in sorted(glob.glob(os.path.join(fdir, "f_*.jpg"))):
        im = _crop(Image.open(f)).convert("L").resize((64, 32))
        if prev is not None and ImageStat.Stat(ImageChops.difference(im, prev)).mean[0] < DUP_DIFF:
            os.remove(f)
            continue
        prev = im
        kept.append(f)
    print(f"사진 {len(kept)}장 남김 → {fdir}")
    return kept


PROMPT = """이 사진은 한국 경제방송(MTN) 아침 증시 시황 화면이야. 화면에 '글자로' 나온 정보만 정리해 줘(추측 금지).
JSON 하나로만 답해: {"kind": "표|자막|차트|사람만|광고|기타", "title": "화면 제목(있으면)",
"theme_table": 종목들을 분야·공급망 단계·테마별로 묶어 보여주는 표면 true 아니면 false,
"items": [{"name": "종목·지수·항목", "value": "숫자·등락률 그대로", "group": "표 안에서 속한 묶음·단계·열 이름(있으면)", "note": "설명(있으면)"}],
"caption": "아래 자막·헤드라인 글자 그대로(있으면)"}
광고면 {"kind":"광고"} 만. 사람만 나오거나 글자가 거의 없으면 {"kind":"사람만"} 만."""


def read(day=None, limit=None, model=None, src=None, tag=""):
    """사진 → AI가 글자 정리(시세 띠 잘라서). 결과·토큰을 logs/mtn_video/YYYYMMDD{tag}.json에.
    src = 사진 폴더 이름(기본 YYYYMMDD) — 비교 시험용."""
    import io
    import anthropic
    from PIL import Image
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    day = _day(day)
    fdir = os.path.join(OUT, src or day)
    files = sorted(glob.glob(os.path.join(fdir, "f_*.jpg")))[: int(limit) if limit else None]
    client = anthropic.Anthropic()
    model = model or VIDEO_MODEL
    def one(f):
        buf = io.BytesIO()
        _crop(Image.open(f)).convert("RGB").save(buf, "JPEG", quality=85)
        b64 = base64.standard_b64encode(buf.getvalue()).decode()
        try:
            r = client.messages.create(model=model, max_tokens=2500, output_config={"effort": "low"},
                                       messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                {"type": "text", "text": PROMPT}]}])
            txt = "".join(getattr(b, "text", "") for b in r.content).strip()
            toks = (r.usage.input_tokens, r.usage.output_tokens)
            try:
                import ai_usage
                ai_usage.record(r, "mtn_video_capture:MTN 화면 판독")
            except Exception:
                pass
            try:
                data = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
            except ValueError:
                data = {"kind": "기타", "raw": txt[:500]}
        except Exception as e:
            data, toks = {"kind": "오류", "error": str(e)[:200]}, (0, 0)
        return {"file": os.path.basename(f), **data}, toks

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:                  # 4장씩 동시에(하루 450장 → 약 6분)
        got = list(ex.map(one, files))
    out = [g[0] for g in got]
    tin, tout = sum(g[1][0] for g in got), sum(g[1][1] for g in got)
    res = {"day": day, "model": model, "frames": len(files), "input_tokens": tin, "output_tokens": tout, "items": out}
    with open(os.path.join(OUT, f"{day}{tag}.json"), "w", encoding="utf-8") as fp:
        json.dump(res, fp, ensure_ascii=False, indent=1)
    print(f"읽음 {len(files)}장 · 입력 {tin:,} · 출력 {tout:,} 토큰")
    return res


SCREEN_DB = os.path.join(_HERE, "mtn_screen.db")
USEFUL = ("표", "차트", "자막")


def _names():
    import sqlite3
    c = sqlite3.connect(f"file:{os.path.join(_BASE, 'lina_bot', 'kr_theme_finance.db')}?mode=ro", uri=True)
    m = {n: cd for cd, n in c.execute("SELECT code, name FROM kr_stock_master")}
    c.close()
    return m


def _fix_name(nm: str, names) -> str:
    """★ 12-08 아라 검토 5: 화면 판독 이름이 띄어쓰기('SK 하이닉스')·영문 약칭(HVM)만 달라도 묶음 표에서 빠졌음 →
    그대로 있으면 그대로, 띄어쓰기 뺀 이름, 그래도 없으면 종목명 검사기(validate_stock_name)로 한 번."""
    if not nm or nm in names:
        return nm
    if nm.replace(" ", "") in names:
        return nm.replace(" ", "")
    try:
        import youtube_stock_monitor as M
        return M.validate_stock_name(nm) or nm
    except Exception:
        return nm


def save_db(res: dict, db: str = None) -> int:
    """★ 12-06 대장 — 읽은 화면 전부 저장(mtn_screen.db screens) + '분야·공급망 묶음 표'는 종목 단위로 따로(theme_lists:
    우리 관심그룹에 있나 표시 — 지도·분류 재정립 재료). → 묶음 표에서 나온 종목 수."""
    import sqlite3
    c = sqlite3.connect(db or SCREEN_DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS screens (date TEXT, file TEXT, kind TEXT, title TEXT, theme_table INTEGER, "
              "items TEXT, caption TEXT, PRIMARY KEY (date, file))")
    c.execute("CREATE TABLE IF NOT EXISTS theme_lists (date TEXT, title TEXT, grp TEXT, name TEXT, code TEXT, value TEXT, "
              "note TEXT, in_groups INTEGER, PRIMARY KEY (date, title, name))")
    day = res["day"]
    date = f"{day[:4]}-{day[4:6]}-{day[6:]}"
    try:
        import kr_heatmap
        mine = {n for v in kr_heatmap.load_groups().values() for _, n in v}
    except Exception:
        mine = set()
    names = _names()
    n_theme = 0
    for it in res["items"]:
        c.execute("INSERT OR REPLACE INTO screens VALUES (?,?,?,?,?,?,?)",
                  (date, it.get("file"), it.get("kind"), it.get("title") or "", 1 if it.get("theme_table") else 0,
                   json.dumps(it.get("items") or [], ensure_ascii=False), it.get("caption") or ""))
        if not it.get("theme_table"):
            continue
        for x in it.get("items") or []:
            nm = _fix_name((x.get("name") or "").strip(), names)
            if nm not in names:                          # 지수·항목 말고 실제 종목만
                continue
            n_theme += 1
            c.execute("INSERT OR REPLACE INTO theme_lists VALUES (?,?,?,?,?,?,?,?)",
                      (date, it.get("title") or "", x.get("group") or "", nm, names[nm], str(x.get("value") or ""),
                       x.get("note") or "", 1 if nm in mine else 0))
    c.commit()
    c.close()
    return n_theme


DIGEST_PROMPT = """아래는 오늘 아침 MTN 증시 방송 화면에서 글자로 읽어 낸 목록이야(장면 순서, 제목 — 항목들). 화면 판독이라 차트 눈금·버튼·
화면 하단 시세 같은 잡음이 섞여 있어. 이걸 투자자가 30초 안에 읽을 수 있게 정리해 줘. 오늘은 {today}.
[형식 — 한국어, 디스코드용, 900자 이내, 아래 머리말 그대로]
🔥 오늘 화면의 화두: 방송이 화면을 가장 많이 쓴 이야기 1~3개, 각 한 줄(무슨 일·숫자 하나·한국 쪽 연결이 화면에 있으면 그것까지)
🇺🇸 간밤 숫자: 지수·반도체·금리·유가·환율·VIX 중 화면에 있는 것만 한 줄씩(값과 등락, 같은 값 반복 금지)
📌 눈에 띄는 숫자: 고용·특정 종목 급등락 등 위에 없는 핵심 숫자 2~4개
📅 이번 주 일정: 화면에 나온 일정만 한 줄로
[규칙] 화면 목록에 없는 내용·숫자는 절대 지어내지 마. 차트 눈금·기간 버튼·'이름 잘림' 같은 잡음은 버려. 값이 서로 다르면(예: 같은 지표 두 값) 빼.

[화면 목록]
{body}"""


def digest(lines: list, today: str, ask=None) -> str:
    """★ 12-07 대장 "이렇게 주면 내가 알아볼 수 있을까?" — 화면 목록을 하이쿠가 화두·숫자·일정으로 한 번 정리. 실패면 ''."""
    if not lines:
        return ""
    try:
        if ask is None:
            import anthropic
            from common_utils import extract_claude_text

            def ask(prompt):
                r = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY")).messages.create(
                    model=VIDEO_MODEL, max_tokens=8000, messages=[{"role": "user", "content": prompt}])
                return extract_claude_text(r)
        return (ask(DIGEST_PROMPT.format(today=today, body="\n".join(lines)[:20000])) or "").strip()
    except Exception as e:
        print(f"⚠️ 화면 정리 실패 — 목록으로: {e}")
        return ""


def summary(res: dict, max_screens: int = 18, ask=None) -> str:
    """산야로 보낼 '📺 MTN 화면 표' — ① 하이쿠가 정리한 화두·숫자·일정(실패면 화면 제목 목록) ② 분야·공급망 묶음 표(분야마다 한 줄, 🆕)."""
    day = res["day"]
    seen, lines, all_lines = set(), [], []
    useful = [it for it in res["items"] if it.get("kind") in USEFUL and (it.get("items") or it.get("caption"))]
    for it in useful:
        t = (it.get("title") or it.get("caption") or "").strip()[:40]
        vals_all = ", ".join(f"{x.get('name')} {x.get('value') or ''}".strip() for x in (it.get("items") or [])[:8])
        all_lines.append(f"- {t}" + (f" — {vals_all[:240]}" if vals_all else ""))
        if not t or t in seen:
            continue
        seen.add(t)
        vals = ", ".join(f"{x.get('name')} {x.get('value') or ''}".strip() for x in (it.get("items") or [])[:5])
        if len(lines) < max_screens:
            lines.append(f"• {t}" + (f" — {vals[:160]}" if vals else ""))
    names = _names()
    try:
        import kr_heatmap
        mine = {n for v in kr_heatmap.load_groups().values() for _, n in v}
    except Exception:
        mine = set()
    themes, seen_sets, n_new = [], [], 0
    for it in res["items"]:
        if not it.get("theme_table"):
            continue
        for x in it.get("items") or []:
            x["name"] = _fix_name((x.get("name") or "").strip(), names)
        st = [x for x in (it.get("items") or []) if (x.get("name") or "").strip() in names]
        if len(st) < 3:
            continue
        nm = {x["name"].strip() for x in st}
        if any(len(nm & o) >= 0.7 * min(len(nm), len(o)) for o in seen_sets):   # 같은 표가 여러 장면에 — 한 번만
            continue
        seen_sets.append(nm)
        g = {}
        for x in st:
            n = x["name"].strip()
            new = bool(mine) and n not in mine
            n_new += new
            g.setdefault(x.get("group") or "", []).append(f"**{n}**🆕" if new else n)
        rows = [f"   · {k}: {', '.join(v[:8])}" if k and k != it.get("title") else f"   · {', '.join(v[:8])}"
                for k, v in list(g.items())[:6]]
        themes.append(f"📚 **{it.get('title') or '(제목 없음)'}**\n" + "\n".join(rows))
    kinds = {}
    for it in res["items"]:
        kinds[it.get("kind")] = kinds.get(it.get("kind"), 0) + 1
    date = f"{day[:4]}-{day[4:6]}-{day[6:]}"
    head = f"📺 **[MTN 화면 정리 {day[4:6]}-{day[6:]}]**"
    dg = digest(all_lines, date, ask)
    body = dg or ("\n".join(lines) or "쓸 만한 표 없음")
    tail = ""
    if themes:
        tail = ("\n\n**📚 분야·공급망 묶음 표** (방송 화면에 나온 종목 묶음 — 🆕 = 우리 관심그룹에 없는 종목 " + str(n_new) + "개)\n"
                + "\n".join(themes))
    foot = (f"\n\n_(06:00~08:11 사진 {res['frames']}장 중 표·자막 {len(useful)}장 판독 · 광고 {kinds.get('광고', 0)}·사람만 "
            f"{kinds.get('사람만', 0)} 뺌 · 원본 mtn_screen.db)_")
    return head + "\n" + body + tail + foot


KEEP_DAYS = 3


def cleanup(today=None, keep: int = KEEP_DAYS, root: str = None) -> list:
    """★ 12-09 아라 기타 지도 메모 2: logs/mtn_video 영상·사진 폴더 정리가 없어 5GB까지 쌓임 → 사흘 지난 .mp4·사진 폴더만 지움
    (판독 결과 .json은 남김 — 재분석·지도 재료)."""
    import re
    import shutil
    root = root or OUT
    cut = ((today or datetime.date.today()) - datetime.timedelta(days=keep)).strftime("%Y%m%d")
    gone = []
    for n in os.listdir(root) if os.path.isdir(root) else []:
        m = re.match(r"^(\d{8})[a-z_]*(\.mp4)?$", n)
        p = os.path.join(root, n)
        if not m or m.group(1) >= cut or (not m.group(2) and not os.path.isdir(p)):
            continue
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
        gone.append(n)
    return gone


def daily():
    """★ 12-06 대장 — 매일: 녹화(06:00~08:11) → 사진 → 하이쿠 읽기 → DB 저장 → 산야에 '📺 MTN 화면 표'. 리나가 05:58에 띄움."""
    day = _day()
    if not record(day):
        return
    frames(day)
    res = read(day)
    n = save_db(res)
    msg = summary(res)
    cost = res["input_tokens"] / 1e6 * 0.10 + res["output_tokens"] / 1e6 * 0.50
    print(f"저장 완료 · 분야 묶음 종목 {n}개 · 비용 약 ${cost:.3f}", flush=True)
    try:
        import mtn_morning_brief as mb
        mb._notify(msg)
    except Exception as e:
        print(f"⚠️ 산야 전송 실패: {e}")
    for n in cleanup():
        print(f"🧹 지움 {n}", flush=True)


def report(day=None):
    day = _day(day)
    d = json.load(open(os.path.join(OUT, f"{day}.json"), encoding="utf-8"))
    kinds = {}
    for it in d["items"]:
        kinds[it.get("kind", "?")] = kinds.get(it.get("kind", "?"), 0) + 1
    useful = [it for it in d["items"] if it.get("kind") in ("표", "자막", "차트") and (it.get("items") or it.get("caption"))]
    print(f"{day} 사진 {d['frames']}장 · 종류 {kinds} · 쓸 만한 화면 {len(useful)}장 · 토큰 입력 {d['input_tokens']:,}/출력 {d['output_tokens']:,}")
    for it in useful[:40]:
        vals = ", ".join(f"{x.get('name')} {x.get('value')}" for x in (it.get("items") or [])[:6])
        print(f"  [{it.get('kind')}] {it.get('title', '')[:30]} | {vals[:120]} | {str(it.get('caption', ''))[:80]}")
    return d


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "report"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    {"record": record, "frames": frames, "read": read, "report": report, "daily": lambda a=None: daily()}[what](arg)
