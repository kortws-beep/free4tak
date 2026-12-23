"""
mtn_morning_brief.py — MTN 아침 방송(전일장·미장 정리) 요약 (2026-11-03, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "매일 06시55분부터 07시35분정도까지 MTN에서 전일장·미장 정리를 하고 있거든 꽤 깔끔해..
      라이브로 하니까.. 우리 유튜브캐치를 그대로 쓰면 되."
youtube_live_monitor(07~20시, 60분 단위 종목 캐치)와 같은 방식 — 라이브 오디오를 yt-dlp로 받아
로컬 Whisper(CPU)로 글로 바꾼 뒤, 소넷이 핵심만 요약해서 리나 이름으로 보냄.
  ★ 11-06: 05:54 크론 → 06:00~07:41 녹음(①06:51까지·②07:41까지, ①은 ② 녹음 중 받아씀) → 07:50쯤 '아침 정리'
            + 07:41~08:11 '오늘 전문가 전략' 녹음 → 08:20쯤 따로 발송. 광고·유료 회원 홍보는 요약에서 뺌.
  라이브가 아니면(주말·휴일 등) 조용히 끝냄.
youtube_live_monitor를 import하지 않는 이유: 그 파일은 import 순간 자기 임시폴더를 비워서
  돌고 있는 서비스의 녹음 파일을 지울 수 있음 — 캡처 몇 줄만 여기 따로 둠.
================================================================
"""
import os
import sys
import re
import time
import datetime
import subprocess
import tempfile
import threading
import sqlite3

_here = os.path.dirname(os.path.abspath(__file__))
_base = os.path.dirname(_here)
for _d in ["core", "intelligence", "interface", "bots", ""]:
    _p = os.path.join(_base, _d)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from dotenv import load_dotenv
for _ep in [os.path.join(_here, ".env"), os.path.join(_base, ".env")]:
    if os.path.exists(_ep):
        load_dotenv(_ep)
        break

import requests

HANDLE = "mtn"
END_HHMM = "0742"           # 11-03 대장: 끝의 "오늘 주목"(매일 돌아가며 섹터 소개)까지 07:40쯤 — ★ 12-14 아라: 0741이면 07:40 대담이 "지난주에"에서 끊김 → +1분 더
# ★ 11-06 대장 — MTN 아침 구성: 06:00~06:50 미장 정리 / 06:55~07:40 미장·국장·섹터 뉴스 / 07:40~08:10 오늘 전문가 전략
#   → 06:00부터 세 구간 다 받음: ①06:00~06:51 ②~07:41 → 07:50쯤 '아침 정리'(①은 ② 녹음 중에 미리 받아씀) ③07:41~08:11 → 08:20쯤 '전문가 전략'
SEG1_END, EXPERT_END = "0651", "0811"
WAIT_UNTIL = "0730"         # 이때까지 라이브 안 잡히면 그날은 쉼 — 11-04 06:54~07:05 내내 못 잡음(07:26에야 잡힘) → 늘림
MAX_SEC = 60 * 60
AUDIO_FORMAT = "233"
YTDLP_BIN = os.path.join(os.path.dirname(sys.executable), "yt-dlp")
SAVE_DIR = os.path.join(_base, "logs", "mtn_morning")   # 전사 원문 보관(요약 검증용)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "ko-KR,ko;q=0.9",
}


def live_video_id(handle: str = HANDLE) -> str:
    """페이지의 isLiveNow로 먼저 보고, 못 찾으면 yt-dlp로 한 번 더 — 11-04 대장이 라이브를 보고 있었는데
    페이지 확인은 06:54~07:25 내내 '라이브 아님'(유튜브가 다른 페이지를 준 듯)."""
    return _page_live_id(handle) or _ytdlp_live_id(handle)


def _ytdlp_live_id(handle: str) -> str:
    try:
        res = subprocess.run([YTDLP_BIN, "--skip-download", "--print", "%(id)s %(is_live)s",
                              f"https://www.youtube.com/@{handle}/live"],
                             capture_output=True, text=True, timeout=60)
        parts = res.stdout.split()
        if len(parts) >= 2 and parts[1] == "True":
            print(f"{datetime.datetime.now():%H:%M:%S} yt-dlp로 라이브 확인 {parts[0]}")
            return parts[0]
        print(f"{datetime.datetime.now():%H:%M:%S} yt-dlp도 라이브 아님: {res.stdout.strip()[:80]} {res.stderr.strip()[-120:]}")
    except Exception as e:
        print(f"⚠️ yt-dlp 라이브 확인 오류: {e}")
    return ""


def _page_live_id(handle: str) -> str:
    try:
        r = requests.get(f"https://www.youtube.com/@{handle}/live", headers=HEADERS, timeout=15)
        if '"isLiveNow":true' not in r.text:
            title = re.search(r"<title>(.*?)</title>", r.text)
            print(f"{datetime.datetime.now():%H:%M:%S} 라이브 아님 — HTTP {r.status_code} · {len(r.text)}자 · "
                  f"{title.group(1)[:60] if title else '제목없음'}")
            return ""
        m = re.search(r'"videoId":"([^"]+)"', r.text)
        return m.group(1) if m else ""
    except Exception as e:
        print(f"⚠️ 라이브 확인 오류: {e}")
        return ""


def seconds_until(hhmm: str, now: datetime.datetime = None) -> int:
    now = now or datetime.datetime.now()
    end = now.replace(hour=int(hhmm[:2]), minute=int(hhmm[2:]), second=0, microsecond=0)
    return max(0, min(MAX_SEC, int((end - now).total_seconds())))


def capture(video_id: str, sec: int, out_path: str) -> bool:
    cmd = [YTDLP_BIN, "-f", AUDIO_FORMAT, "--add-header", "Accept-Encoding:gzip",   # ★ 11-14 재생목록 압축(수신량 1/74)
           "--downloader", "ffmpeg",
           "--downloader-args", f"ffmpeg_i:-t {sec}", "-o", out_path,
           f"https://www.youtube.com/watch?v={video_id}"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=sec + 120)
        if res.returncode != 0 or not os.path.exists(out_path):
            print(f"⚠️ 캡처 실패: {res.stderr[-500:]}")
            return False
        return True
    except Exception as e:
        print(f"⚠️ 캡처 오류: {e}")
        return False


_MODEL = None
_MODEL_LOCK = threading.Lock()


def transcribe(path: str) -> str:
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            from whisper_loader import load_whisper  # GPU 우선, 실패 시 CPU (2026-11-09)
            _MODEL, _dev = load_whisper(os.getenv("YT_WHISPER_MODEL", "small"))
            print(f"🤖 Whisper 로드 — {_dev}")
        segments, _ = _MODEL.transcribe(path, language="ko", vad_filter=True)
        return " ".join(s.text for s in segments)


def week_days(today: str) -> str:
    """오늘부터 7일 날짜·요일 — ★ 12-14 AI가 월요일을 '일'로 적음 → 달력을 그대로 줌."""
    d0 = datetime.date.fromisoformat(today)
    return " ".join(f"{(d0 + datetime.timedelta(i)):%m/%d}({'월화수목금토일'[(d0 + datetime.timedelta(i)).weekday()]})" for i in range(7))


LOG_DB = os.path.join(_base, "lina_bot", "three_month_leader_log.db")


def kr_facts(today: str, db: str = None) -> str:
    """★ 12-17 대장 '전일 국장 부분 오타' — 요약이 받아쓰기 숫자를 믿어 코스피 +0.59%를 +0.9%, 4,900선을 5,900선으로 씀.
    우리 DB(리나 18:30 수집 — 네이버, KRX 기준)의 전 거래일 지수·수급을 사실표로 줘서 숫자는 이걸 쓰게."""
    try:
        c = sqlite3.connect(f"file:{db or LOG_DB}?mode=ro", uri=True, timeout=5)
        d = c.execute("SELECT MAX(date) FROM market_index WHERE date < ?", (today,)).fetchone()[0]
        if not d:
            return ""
        L = [f"[우리 데이터 — 전 거래일 {d} 국장 사실표(받아쓰기 숫자보다 우선)]"]
        for idx, nm in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")):
            r = c.execute("SELECT open, high, low, close, chg FROM market_index WHERE date=? AND idx=?", (d, idx)).fetchone()
            if r and r[3]:
                L.append(f"- {nm} 종가 {r[3]:,.2f} ({r[4]:+.2f}%) · 시가 {r[0]:,.2f} · 고가 {r[1]:,.2f} · 저가 {r[2]:,.2f}")
        for mk, nm in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥"), ("FUT", "코스피200 선물")):
            r = c.execute("SELECT personal, foreign_, institution FROM market_investor WHERE date=? AND market=?", (d, mk)).fetchone()
            if r:
                L.append(f"- {nm} 순매수(억원, KRX 18:30 기준): 개인 {r[0]:+,.0f} · 외국인 {r[1]:+,.0f} · 기관 {r[2]:+,.0f}")
        c.close()
        return "\n".join(L) if len(L) > 1 else ""
    except Exception as e:
        print(f"⚠️ [MTN 요약] 국장 사실표 못 읽음: {e}", flush=True)
        return ""


def build_prompt(text: str, today: str, facts: str = "") -> str:
    return (
        f"오늘은 {today}이야. 날짜·요일은 이 달력대로만 써: {week_days(today)}. 아래는 MTN 머니투데이방송 아침 라이브(06:00~07:40 — 앞쪽은 간밤 미장 정리, 뒤쪽은 미장·국장·섹터 뉴스)를 "
        "음성인식으로 받아적은 글이야. 음성인식이라 종목명·숫자가 틀리게 적혔을 수 있어.\n\n"
        + (f"{facts}\n\n" if facts else "") +
        f"[방송 받아쓰기]\n{text}\n\n"
        "[작성 지침]\n"
        "1. 한국어로, 두 부분으로 정리해(★ 12-14 대장·아라 — 1500자 한 통이라 뒤쪽 국장 재료·종목·이번 주 일정이 잘려 나갔음).\n"
        "   [1부] 1500자 이내: 🇺🇸 간밤 미장(지수 + 왜 움직였나) → 🇰🇷 전일 국장(흐름·수급 + 왜) → 🧭 방송의 시각(오늘 장 해석·섹터 흐름) "
        "→ 🔦 오늘 주목(방송 끝부분에 매일 돌아가며 소개하는 섹터 — 어떤 섹터를 왜 골랐는지, 업황·근거, 방송이 든 종목 전부).\n"
        "   그다음 빈 줄 하나 두고 '━━ 2부 ━━' 한 줄, 다시 빈 줄.\n"
        "   [2부] 1200자 이내: 📌 국장 재료·언급 종목(단독·수주·공급계약·루머·시간외/애프터 특징주·업종 재료 — 방송에 나온 종목을 빠짐없이, 종목마다 한 줄 이유) "
        "→ 📅 이번 주 일정(방송의 '이번 주 일정'·'주목할 이슈' 코너를 **빠짐없이**: 날짜(요일)·한국 시간·방송이 짚은 포인트(왜 중요/덜 중요하다고 했는지), "
        "방송이 '핵심'이라고 강조한 날은 ⭐) → ⚠️ 오늘 변수.\n"
        "2. ★ 1부는 '내용'이 중요해 — 시장이 왜 그렇게 움직였는지(원인·해석·자금 흐름)와 방송이 짚은 관전 포인트. 종목명은 흐름 설명 예시로 짧게.\n"
        "3. 2부의 일정은 방송이 말한 것만(지어내지 마). 날짜가 '오늘·내일·이번 주 목요일'처럼 나오면 위 날짜 기준으로 계산해 MM/DD(요일)로.\n"
        "4. 각 항목은 짧은 글머리표로. 방송에서 말한 숫자만 쓰고, 어색한 숫자는 빼거나 '(확인 필요)'. "
        "★ 종목명·기관명·고유명사가 음성인식으로 어색하면(예: '디에이 데이비친', '에이징랜드', '오픈했지') 문맥상 추정명을 괄호로 적고 "
        "반드시 '(확인 필요)'를 붙여 — 확신 없으면 단정하지 마.\n"
        "5. 방송에 없는 내용은 절대 지어내지 마. 광고·시청자 안내·유료 회원/리딩 가입 홍보 같은 건 다 빼.\n"
        "5-1. ★ 위 '국장 사실표'가 있으면 🇰🇷 전일 국장의 지수·등락률·장중 고저·수급 숫자는 **사실표 숫자로** 써(받아쓰기 숫자와 다르면 사실표가 맞음). 해석·이유는 방송 내용대로.\n"
        "6. 받아쓰기가 너무 짧거나 방송 내용이 아니면 '오늘 방송 내용을 제대로 못 받았어'라고만 해."
    )


def _ask(prompt: str) -> str:
    import anthropic
    from common_utils import extract_claude_text
    client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    res = client.messages.create(
        model=os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5"),
        max_tokens=16000,    # ★ 12-14 1부·2부로 길어지자 6000을 생각이 다 먹어 본문 0자(반복 버그 패턴 6) → 넉넉히 + 생각 중간
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": prompt}],
    )
    return extract_claude_text(res)


def summarize(text: str, today: str) -> str:
    return _ask(build_prompt(text, today, kr_facts(today)))


# ★ 12-16 대장 확인 — 받아쓰기로 이름이 흐린 단골 출연자(소속 · 이름). 비슷하게 들리면 이 이름으로.
KNOWN_EXPERTS = ["IBK투자증권 함정남"]


def expert_prompt(text: str, today: str) -> str:
    return (
        f"오늘은 {today}이야. 아래는 MTN 아침 라이브 '오늘 전문가 전략'(07:40~08:10)을 음성인식으로 받아적은 글이야. "
        "음성인식이라 종목명·숫자가 틀리게 적혔을 수 있어.\n\n"
        f"[방송 받아쓰기]\n{text}\n\n"
        "[작성 지침]\n"
        "1. 한국어로, 1200자 이내.\n"
        "2. 전문가별로: 🎙️ 이름(나오면) → 오늘 시장 대응 전략 한두 줄 → 주목 섹터·종목(매수가·목표가·손절가를 말했으면 그대로).\n"
        "3. 마지막에 🧭 공통 의견(여러 전문가가 같이 말한 방향)을 한 줄.\n"
        "4. 광고·시청자 안내·유료 회원/리딩 가입 홍보·전화번호 안내는 전부 빼. 방송에 없는 내용은 절대 지어내지 마.\n"
        "5. 어색한 종목명·숫자는 빼거나 '(확인 필요)'. 받아쓰기가 방송 내용이 아니면 '전문가 전략을 제대로 못 받았어'라고만 해.\n"
        f"6. 대장이 확인한 단골 출연자: {', '.join(KNOWN_EXPERTS)} — 받아쓰기 이름이 비슷하게 들리면 이 이름·소속으로 적고 '추정' 말은 붙이지 마."
    )


def pick_event_theme(summary: str, today: str, ask=None, text: str = "") -> str:
    """★ 11-04 대장 — 방송에서 오늘 '이벤트로 조명받을' 테마 → event_sector에 저장(daybot 이벤트 섹터 엔진).
    ★ 11-05 대장 — 하나가 아니라 언급 1·2·3위(받아쓰기에서 자연스럽게 많이 나온 것만, 많이 나온 순). → 알림 한 줄(없으면 "")."""
    import event_sector
    import theme_open_obs
    all_themes = theme_open_obs.load_themes()
    themes = sorted(all_themes)
    picked = event_sector.parse_choice((ask or _ask)(event_sector.choose_prompt(summary, themes, today)), themes)
    ok, why = [], []
    for th, w in picked:
        n, parts = event_sector.mention_stats(text, th, all_themes.get(th, []))
        if event_sector.natural(text, th, all_themes.get(th, [])):
            ok.append((n, th, w))
        else:
            print(f"🎯 이벤트 섹터 후보 '{th}' 탈락 — 받아쓰기 언급 {n}번·{parts}구간(억지로 고르지 않음)")
    ok.sort(key=lambda x: -x[0])
    names = [th for _, th, _ in ok][:event_sector.MAX_THEMES]
    reason = " / ".join(f"{th}: {w}" for _, th, w in ok[:event_sector.MAX_THEMES])
    event_sector.save_theme(today, names, reason)
    if not names:
        return ""
    return (f"🎯 오늘 이벤트 섹터(언급순): **{' · '.join(names)}** — {reason}\n"
            f"   (daybot: 지수 장중 -{event_sector.INDEX_DROP:g}%~-{event_sector.PANIC_DROP:g}% 사이면 1슬롯 확보 → 지수 바닥 확인 뒤 "
            f"이 테마들 대장주 중 강반등 1종목)")


DB_PATH = os.path.join(_here, "mtn_morning.db")


def featured_section(summary: str) -> str:
    """요약에서 '🔦 오늘 주목' 칸만 떼어냄(없으면 "")."""
    m = re.search(r"🔦[^\n]*\n(.*?)(?=\n[^\n]*⚠️|\Z)", summary, re.S)
    return m.group(1).strip() if m else ""


def save_day(date: str, summary: str, db: str = DB_PATH):
    """★ 11-03 대장: '오늘 주목'은 전일 강했던 섹터를 돌아가며 소개 — 쌓아두면 섹터 대장 재선정(SUB 등) 때 참고."""
    import sqlite3
    c = sqlite3.connect(db)
    c.execute("CREATE TABLE IF NOT EXISTS mtn_morning (date TEXT PRIMARY KEY, featured TEXT, summary TEXT)")
    c.execute("INSERT OR REPLACE INTO mtn_morning VALUES (?,?,?)", (date, featured_section(summary), summary))
    c.commit()
    c.close()


def split_msg(msg: str, limit: int = 1800) -> list:
    """디스코드 한 통 한도(1900자)를 넘으면 섹션(빈 줄) 단위로 나눔 — 넘치면 Notifier가 뒤를 잘라버림."""
    parts, cur = [], ""
    for block in msg.split("\n\n"):
        if cur and len(cur) + 2 + len(block) > limit:
            parts.append(cur)
            cur = block
        else:
            cur = f"{cur}\n\n{block}" if cur else block
    if cur:
        parts.append(cur)
    return [p[i:i + limit] for p in parts for i in range(0, len(p), limit)]


FUSION = os.path.join(_here, "fusion_morning.json")


def fusion_text(today: str, wait_sec: int = 0) -> str:
    """★ 12-05 대장 — 리나 07:30 융합 마스터 브리핑(파일) → MTN 아침 정리 앞에 '융합 먼저'. 오늘 것 없으면 ''."""
    import json as _json
    end = time.time() + wait_sec
    while True:
        try:
            with open(FUSION, encoding="utf-8") as f:
                d = _json.load(f)
            if d.get("date") == today and d.get("text"):
                return d["text"]
        except (OSError, ValueError):
            pass
        if time.time() >= end:
            return ""
        time.sleep(15)


def _with_fusion(today: str, msg: str) -> str:
    """MTN이 쉬거나 실패한 날도 리나 07:30 융합 브리핑은 나가게(있으면 앞에 붙임)."""
    fus = fusion_text(today, wait_sec=0)
    return (f"☀️ [융합 마스터 전략 {today[5:]}]\n{fus}\n\n" if fus else "") + msg


def _notify(msg: str):
    from notifier import Notifier
    n = Notifier(name="MTN아침", route="scan")
    for part in split_msg(msg):
        n.send(part)


def _record(vid: str, end: str, tag: str) -> str:
    """지금부터 end까지 녹음 → 파일 경로("" = 실패·이미 지남)."""
    sec = seconds_until(end)
    if sec < 60:
        return ""
    path = os.path.join(tempfile.gettempdir(), f"mtn_morning_{tag}_{int(time.time())}.m4a")
    print(f"🔴 MTN {tag} {vid} — {sec // 60}분 녹음(~{end[:2]}:{end[2:]})", flush=True)
    return path if capture(vid, sec, path) else ""


def _text_of(path: str) -> str:
    if not path:
        return ""
    try:
        return transcribe(path)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def _save_text(today: str, name: str, text: str):
    os.makedirs(SAVE_DIR, exist_ok=True)
    with open(os.path.join(SAVE_DIR, f"{today}{name}.txt"), "w", encoding="utf-8") as f:
        f.write(text)


def _already_running(today: str) -> bool:
    """같은 날 두 번 돌지 않게(크론 시각을 바꾸는 날 수동 실행·옛 크론이 겹칠 수 있음) — 살아 있는 프로세스가 잡고 있으면 True."""
    os.makedirs(SAVE_DIR, exist_ok=True)
    lock = os.path.join(SAVE_DIR, f".run_{today}")
    try:
        pid = int(open(lock).read().strip())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        pass
    with open(lock, "w") as f:
        f.write(str(os.getpid()))
    return False


def main():
    today = datetime.date.today().isoformat()
    if _already_running(today):
        print(f"{today} 이미 도는 중 — 쉼")
        return
    vid = live_video_id()
    while not vid and datetime.datetime.now().strftime("%H%M") < WAIT_UNTIL:
        time.sleep(60)
        vid = live_video_id()
    if not vid:
        print(f"{today} MTN 라이브 없음 — 쉼")
        if datetime.date.today().weekday() < 5:
            _notify(_with_fusion(today, f"[MTN 아침] {WAIT_UNTIL[:2]}:{WAIT_UNTIL[2:]}까지 라이브를 못 찾아 오늘 요약 없음"))
        return
    # ① 06:00~06:51 녹음 → ② 녹음하는 동안 ① 받아쓰기(스레드)
    p1 = _record(vid, SEG1_END, "1미장")
    part1 = {}
    t1 = threading.Thread(target=lambda: part1.setdefault("t", _text_of(p1)), daemon=True)
    t1.start()
    p2 = _record(vid, END_HHMM, "2국장")
    if not (p1 or p2):
        _notify(_with_fusion(today, "[MTN 아침] 방송 녹음 실패 — 오늘 요약 없음"))
        return
    # ③ 전문가 전략 녹음은 바로 이어서(스레드) — 그동안 ② 받아쓰고 아침 정리 발송
    p3box = {}
    t3 = threading.Thread(target=lambda: p3box.setdefault("p", _record(vid, EXPERT_END, "3전문가")), daemon=True)
    t3.start()
    t1.join()
    text = (part1.get("t", "") + " " + _text_of(p2)).strip()
    print(f"📝 아침 정리 전사 {len(text)}자", flush=True)
    _save_text(today, "", text)
    if len(text) < 300:
        _notify(_with_fusion(today, f"[MTN 아침] 받아쓰기가 {len(text)}자뿐이라 요약 생략"))
    else:
        summary = summarize(text, today)
        import name_fix                                # ★ 12-07 대장 — 받아쓰기 종목명(탄일전기·암호텍) 실제 종목으로
        summary = name_fix.fix(summary)[0]
        try:
            save_day(today, summary)
        except Exception as e:
            print(f"⚠️ 요약 저장 실패: {e}")
        try:
            evt = pick_event_theme(summary, today, text=text)
        except Exception as e:
            print(f"⚠️ 이벤트 섹터 고르기 실패: {e}")
            evt = ""
        fus = fusion_text(today, wait_sec=300)   # 07:30 융합이 늦으면 5분까지 기다림
        _notify((f"☀️ [융합 마스터 전략 {today[5:]}]\n{fus}\n\n" if fus else "")
                + f"📺 [MTN 아침 정리 {today[5:]}]\n{summary}" + (f"\n\n{evt}" if evt else ""))
    t3.join()
    etext = _text_of(p3box.get("p", ""))
    print(f"📝 전문가 전략 전사 {len(etext)}자", flush=True)
    if len(etext) >= 300:
        _save_text(today, "_전문가", etext)
        import importlib
        import name_fix
        # ★ 12-24 대장 "G2파워 좀 전에 고쳤잖아" — 이 프로그램은 06:00에 켜져 07:4x 아침 정리 때 보정표를 한 번 읽고 08:1x까지
        #   그대로 들고 있어서, 그 사이(07:58) 고친 보정이 전문가 전략엔 안 들어갔음 → 전문가 전략 직전에 보정표 다시 읽기
        importlib.reload(name_fix)
        _notify(f"🎙️ [MTN 오늘 전문가 전략 {today[5:]}]\n{name_fix.fix(_ask(expert_prompt(etext, today)))[0]}")


if __name__ == "__main__":
    main()
