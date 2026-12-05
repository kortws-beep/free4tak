"""
yt_av_test.py — 유튜브 추천 '음성+사진' 시험 (2026-12-05, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-05): "월요일 07:55~08:45 매경 아침 코너에서 두 종목이 추천될 거야 — 음성+사진 형식으로 테스트해 보자."
지금 유튜브 수집은 소리만 받아써서 목표가·손절가가 틀리게 잡히기도 함(11-24 한진 '목표가 2,700 / 손절가 14,500',
11-27 '손절가 만천원'). 화면에는 매수가·목표가·손절가가 표로 나오니까 사진으로 바로잡을 수 있나 보는 시험.
  ① record  : 라이브 영상(720p, 소리 없음)과 소리를 같은 시각에 따로 녹화 → logs/yt_av_test/날짜_채널.mp4/.m4a
  ② analyze : 소리 받아쓰기(시각 붙임) → 추천 종목·목표가/손절가(지금 방식) + 전문가 이름
              → 그 종목이 말해진 시각·'목표가/손절가/매수가'가 나온 시각 근처만 사진(앞뒤 몇 초, 비슷한 것 버림)
              → AI가 사진에서 종목·매수가·목표가·손절가 읽기 → 소리 vs 화면 비교 보고서
실행: venv/bin/python intelligence/yt_av_test.py record [채널핸들] [시작HHMM] [끝HHMM]
      venv/bin/python intelligence/yt_av_test.py analyze [채널핸들] [YYYYMMDD]
"""
import base64
import datetime
import json
import os
import subprocess
import sys
import threading
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
for _d in ("core", "intelligence", ""):
    sys.path.insert(0, os.path.join(_BASE, _d))
OUT = os.path.join(_BASE, "logs", "yt_av_test")
YTDLP = os.path.join(_BASE, "venv", "bin", "yt-dlp")
HANDLE = "MKeconomy_TV"
LABEL = {"MKeconomy_TV": "매일경제TV", "mtn": "MTN 머니투데이방송"}
VIDEO_FMT = "bv*[height<=720][height>=480]/bv*[height<=720]"
AUDIO_FMT = "ba/bestaudio"
SUB = 4000                 # 받아쓰기를 이 글자 수로 쪼개 종목 찾기(라이브 모니터와 같음)
OFFSETS = (0, 4, 8, 15)    # 말한 시각 기준 몇 초 뒤 사진
DUP_DIFF = 6.0
VISION_MODEL = os.getenv("YT_AV_MODEL", "claude-haiku-5-5")
PRICE_WORDS = ("목표가", "손절가", "매수가", "진입가", "매수 가격", "손절 가격", "목표 가격")


def _day(arg=None):
    return arg or datetime.date.today().strftime("%Y%m%d")


def _base(handle, day):
    os.makedirs(OUT, exist_ok=True)
    return os.path.join(OUT, f"{day}_{handle}")


def record(handle=HANDLE, start="0750", end="0850"):
    import mtn_morning_brief as mb
    day = _day()
    base = _base(handle, day)
    while datetime.datetime.now().strftime("%H%M") < start:
        time.sleep(10)
    vid = ""
    for _ in range(10):
        vid = mb.live_video_id(handle)
        if vid:
            break
        time.sleep(30)
    if not vid:
        print("라이브 못 찾음 — 시험 쉼", flush=True)
        return
    stop = datetime.datetime.now().replace(hour=int(end[:2]), minute=int(end[2:]), second=0, microsecond=0)
    sec = max(60, int((stop - datetime.datetime.now()).total_seconds()))
    url = f"https://www.youtube.com/watch?v={vid}"
    t0 = datetime.datetime.now()
    print(f"{t0:%H:%M:%S} 녹화 시작 {vid} {sec}초 → {base}.mp4/.m4a", flush=True)
    res = {}

    def run(kind, fmt, path):
        cmd = [YTDLP, "-f", fmt, "--downloader", "ffmpeg", "--downloader-args", f"ffmpeg_i:-t {sec}",
               "-o", path, url]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=sec + 300)
        res[kind] = (r.returncode, r.stderr[-300:])

    th = [threading.Thread(target=run, args=("video", VIDEO_FMT, base + ".mp4")),
          threading.Thread(target=run, args=("audio", AUDIO_FMT, base + ".m4a"))]
    for t in th:
        t.start()
    for t in th:
        t.join()
    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump({"video_id": vid, "start": t0.isoformat(timespec="seconds"), "sec": sec}, f)
    for k, p in (("video", base + ".mp4"), ("audio", base + ".m4a")):
        print(f"{datetime.datetime.now():%H:%M:%S} {k} {'끝' if os.path.exists(p) else '실패 ' + str(res.get(k))}", flush=True)


def transcribe(path):
    from whisper_loader import load_whisper
    model, dev = load_whisper("small")
    segs, _ = model.transcribe(path, language="ko", vad_filter=True)
    out = [(s.start, s.end, s.text.strip()) for s in segs]
    print(f"받아쓰기 {len(out)}조각 ({dev})", flush=True)
    return out


def _times_for(keys, segs):
    """그 종목(정식 이름·들린 이름)·가격 낱말이 나온 시각들(초)."""
    keys = {k.replace(" ", "").upper() for k in keys if k}
    hit = [s for s in segs if any(k in s[2].replace(" ", "").upper() for k in keys)]
    if not hit:
        return []
    lo, hi = hit[0][0] - 60, hit[-1][1] + 180
    price = [s for s in segs if lo <= s[0] <= hi and any(w in s[2] for w in PRICE_WORDS)]
    return sorted({round(s[0]) for s in hit + price})


def grab_frames(video, times, fdir):
    from PIL import Image, ImageChops, ImageStat
    os.makedirs(fdir, exist_ok=True)
    kept, prev = [], None
    for t in sorted({t + o for t in times for o in OFFSETS}):
        f = os.path.join(fdir, f"t{t:05d}.jpg")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", str(t), "-i", video, "-frames:v", "1",
                        "-q:v", "3", f], check=False)
        if not os.path.exists(f):
            continue
        im = Image.open(f).convert("L").resize((64, 36))
        if prev is not None and ImageStat.Stat(ImageChops.difference(im, prev)).mean[0] < DUP_DIFF:
            os.remove(f)
            continue
        prev = im
        kept.append((t, f))
    return kept


PROMPT = """경제방송 화면 사진이야. 화면에 '글자로' 나온 추천 종목 정보만 읽어 줘(추측 금지, 말소리 모름).
JSON 하나로만: {"stock": "종목명 또는 null", "buy": "매수가(진입가) 글자 그대로 또는 null",
"target": "목표가 글자 그대로 또는 null", "stop": "손절가 글자 그대로 또는 null", "expert": "화면에 나온 출연자 이름 또는 null",
"other": "그 밖의 핵심 글자(짧게) 또는 null"}"""


def read_frame(client, path):
    b64 = base64.standard_b64encode(open(path, "rb").read()).decode()
    r = client.messages.create(model=VISION_MODEL, max_tokens=1500, output_config={"effort": "low"},
                               messages=[{"role": "user", "content": [
                                   {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                                   {"type": "text", "text": PROMPT}]}])
    txt = "".join(getattr(b, "text", "") for b in r.content)
    try:
        d = json.loads(txt[txt.find("{"): txt.rfind("}") + 1])
    except ValueError:
        d = {"raw": txt[:200]}
    return d, r.usage.input_tokens, r.usage.output_tokens


def analyze(handle=HANDLE, day=None):
    import anthropic
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    import youtube_stock_monitor as M
    day = _day(day)
    base = _base(handle, day)
    meta = json.load(open(base + ".json", encoding="utf-8"))
    t0 = datetime.datetime.fromisoformat(meta["start"])
    cache = base + "_segs.json"
    if os.path.exists(cache):
        segs = [tuple(x) for x in json.load(open(cache, encoding="utf-8"))]
    else:
        segs = transcribe(base + ".m4a")
        json.dump(segs, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    with open(base + "_transcript.txt", "w", encoding="utf-8") as f:
        for s in segs:
            f.write(f"[{(t0 + datetime.timedelta(seconds=s[0])):%H:%M:%S}] {s[2]}\n")
    text = " ".join(s[2] for s in segs)
    llm = M._get_llm_client()
    picks = {}
    for i in range(0, len(text), SUB):
        sub = text[i:i + SUB]
        for raw in M.extract_stock_picks(f"{LABEL.get(handle, handle)} 라이브", sub, llm):
            name = M.validate_stock_name(raw)
            if name and name not in picks:
                picks[name] = dict(audio=M.generate_comment(name, sub, llm), raw={raw, name},
                                   expert=M.find_expert(name, text[max(0, i - SUB): i + SUB], llm))
            elif name:
                picks[name]["raw"].add(raw)
    client = anthropic.Anthropic()
    tin = tout = 0
    lines = [f"■ 음성+사진 시험 {day} {LABEL.get(handle, handle)} {t0:%H:%M}~ ({meta['sec'] // 60}분) · 사진 AI {VISION_MODEL}"]
    lines.append(f"받아쓰기에서 잡힌 추천 {len(picks)}종목: {', '.join(picks) or '없음'}")
    for name, p in picks.items():
        times = _times_for(p["raw"], segs)
        frames = grab_frames(base + ".mp4", times, f"{base}_frames/{name}")
        reads = []
        for t, f in frames:
            d, a, b = read_frame(client, f)
            tin, tout = tin + a, tout + b
            if any(d.get(k) for k in ("buy", "target", "stop")):
                reads.append((t, d))
        lines.append(f"\n[{name}] 전문가(소리) {p['expert'] or '?'}")
        lines.append(f"  소리: {p['audio'] or '목표가/손절가 못 찾음'}")
        lines.append(f"  들린 이름 {sorted(p['raw'])} · 말한 시각 {len(times)}곳 · 사진 {len(frames)}장 중 가격 보인 것 {len(reads)}장")
        for t, d in reads[:6]:
            lines.append(f"   {(t0 + datetime.timedelta(seconds=t)):%H:%M:%S} 화면: 종목 {d.get('stock')} · 매수 {d.get('buy')} · "
                         f"목표 {d.get('target')} · 손절 {d.get('stop')} · 출연 {d.get('expert')}")
    cost = tin / 1e6 * 0.10 + tout / 1e6 * 0.50
    lines.append(f"\n사진 AI 토큰 입력 {tin:,}/출력 {tout:,} ≈ ${cost:.3f}")
    rep = "\n".join(lines)
    with open(base + "_report.txt", "w", encoding="utf-8") as f:
        f.write(rep)
    print(rep)
    return rep


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "analyze"
    args = sys.argv[2:]
    {"record": record, "analyze": analyze}[what](*args)
