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
    cmd = [YTDLP, "-f", VIDEO_FMT, "--downloader", "ffmpeg", "--downloader-args", f"ffmpeg_i:-t {sec}",
           "-o", path, f"https://www.youtube.com/watch?v={vid}"]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=sec + 300)
    ok = os.path.exists(path)
    print(f"{datetime.datetime.now():%H:%M:%S} 녹화 {'끝' if ok else '실패'} rc={res.returncode} {res.stderr[-300:] if not ok else ''}", flush=True)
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
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", src, "-vf", vf, "-vsync", "vfr", "-q:v", "3",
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
"items": [{"name": "종목·지수·항목", "value": "숫자·등락률 그대로", "note": "설명(있으면)"}],
"caption": "아래 자막·헤드라인 글자 그대로(있으면)"}
사람만 나오거나 글자가 거의 없으면 {"kind":"사람만"} 만."""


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
    out, tin, tout = [], 0, 0
    for f in files:
        buf = io.BytesIO()
        _crop(Image.open(f)).convert("RGB").save(buf, "JPEG", quality=85)
        b64 = base64.standard_b64encode(buf.getvalue()).decode()
        try:
            r = client.messages.create(model=model, max_tokens=2500, output_config={"effort": "low"},
                                       messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                {"type": "text", "text": PROMPT}]}])
            txt = "".join(getattr(b, "text", "") for b in r.content).strip()
            tin += r.usage.input_tokens
            tout += r.usage.output_tokens
            try:
                data = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
            except ValueError:
                data = {"kind": "기타", "raw": txt[:500]}
        except Exception as e:
            data = {"kind": "오류", "error": str(e)[:200]}
        out.append({"file": os.path.basename(f), **data})
    res = {"day": day, "model": model, "frames": len(files), "input_tokens": tin, "output_tokens": tout, "items": out}
    with open(os.path.join(OUT, f"{day}{tag}.json"), "w", encoding="utf-8") as fp:
        json.dump(res, fp, ensure_ascii=False, indent=1)
    print(f"읽음 {len(files)}장 · 입력 {tin:,} · 출력 {tout:,} 토큰")
    return res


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
    {"record": record, "frames": frames, "read": read, "report": report}[what](arg)
