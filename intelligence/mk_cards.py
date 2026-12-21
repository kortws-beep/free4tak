"""
mk_cards.py — 매경 '일발장전' 추천 카드 매일 수집 (2026-12-09 대장 "유튜브 소스를 쓰니까 좀 정확해야지 — 진행하자")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
매일경제TV 아침 '일발장전'(08:00~08:50)에서 전문가(김준호·김태윤 등)가 종목을 추천하면 화면 아래에
'매수가·목표가·손절가' 카드가 뜬다. 말 받아쓰기는 언급만 된 종목까지 추천으로 섞이고 가격도 틀리게 잡혔음
(11-24 한진 '손절가 14,500' 등) → 12-07~09 시험: 화면 카드만 읽으면 진짜 추천 2개씩 정확히 잡힘(하루 약 $0.11).
  ① 리나가 거래일 07:50에 이 파일 daily를 띄움 → 07:58~08:52 영상만 녹화(intelligence/yt_av_test.record)
  ② 5초마다 사진 → 화면 아래가 바뀐 장면만 하이쿠가 읽음(yt_av_test.scan_cards)
  ③ 매수 칸이 가격이 아니라 날짜('11/16 매수')거나 목표 '달성'이면 = 지난 추천 성과 자랑 카드 → '성과'로 따로 저장(추천 아님)
  ④ intelligence/mk_cards.db cards 표에 전부 저장(kind 추천/성과) → 산야에 '📺 매경 일발장전 추천 카드'
  ⑤ 대시보드 🎯 후보 '📺 매경 카드'(최근 5거래일 추천 + 지금 등락·목표/손절까지)
  ⑥ 사흘 지난 영상·사진은 지움(디스크)
★ 12-09 대장 "다른 추천주들도 — 유튜브 두 방송 다"(나 안): 하루 종일(07~20시) 두 방송(매경·MTN)도 —
  youtube_live_monitor가 60분 구간 소리와 함께 영상도 녹화 → 받아쓰기에서 '목표가·손절가·매수가'가 나온 시각만
  앞 60초~뒤 90초 화면 카드를 읽음(scan_windows) → 같은 cards 표(channel 매경/MTN) → 새 추천만 산야. 영상은 바로 지움.
  하루 약 $1 안팎 — ★ 하루 상한 DAILY_BUDGET $1.0(넘으면 그날 남은 구간은 안 읽고 산야에 한 번 알림).
sbot 유튜브 소스 연결은 아직 안 함 — 12-19 평가(안건 2번)에서 이 데이터로 정함.
실행: venv/bin/python intelligence/mk_cards.py daily | show [YYYY-MM-DD]
"""
import datetime
import glob
import json
import os
import re
import shutil
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
for _d in ("core", "intelligence", ""):
    p = os.path.join(_BASE, _d)
    if p not in sys.path:
        sys.path.insert(0, p)
DB = os.path.join(_HERE, "mk_cards.db")
HANDLE = "MKeconomy_TV"
CHANNEL = "매경"
START, END = "0758", "0852"
KEEP_DAYS = 3
CARD_CHANNELS = {"MKeconomy_TV": "매경", "mtn": "MTN"}      # 유튜브 핸들 → 카드 표 channel
PRICE_WORDS = ("목표가", "손절가", "매수가", "진입가", "매수 가격", "손절 가격", "목표 가격")
WIN_PRE, WIN_POST, WIN_STEP = 45, 75, 5                     # 가격 낱말 앞 45초 ~ 뒤 75초, 5초마다 사진(12-09 60/90 → 비용 20%↓)
DAILY_BUDGET = float(os.getenv("YT_CARD_BUDGET", "1.0"))     # ★ 12-09 대장 "하루 1달러만 안 넘으면" — 카드 판독(아침+종일) 합계
CARD_FEATURE = "yt_av_test:매경 카드 판독"                    # core/ai_usage 기록 이름(아침·종일 같이)
# ★ 12-09 대장 "추천하는 방송 시간대가 있고 분석만 하는 시간대가 있지 — 내일은 매경, 모레는 MTN 체크해서 그 시간만, 개편하면 수정"
#   SURVEY 날 = 그 채널만 종일 읽어 추천 코너 시간대 찾기(다른 채널 카드는 쉼) · SLOTS = 찾은 시간대(채널별 "HHMM"~"HHMM")
#   SLOTS가 비어 있고 SURVEY 날도 아니면 종일 읽음(하루 상한 $1은 늘 걸림). 시간대 정리: `mk_cards.py slots 채널 날짜`
SURVEY = {"2026-12-10": "매경", "2026-12-11": "MTN"}
# ★ 12-12 대장 결정(12-10 매경·12-11 MTN 종일 조사 뒤): "3시 이후는 종가매매·애프터장용, 장중에 나오는 양반들이 각 방송 주력 —
#   다 가져갈 필요 없다" → 두 방송 모두 장중 15:00까지. (조사: 매경 33·MTN 22개 중 15:30 뒤 11개, 2회+ 종목엔 매경 저녁 4개만 기여)
#   매경 아침(07:58~08:52 통째 읽기)은 리나가 따로 돌림 — 여기 시간대와 별개.
SLOTS = {"매경": [("0700", "1500")], "MTN": [("0830", "1500")]}
SLOT_PAD_MIN = 5


def price(v):
    """카드 칸 글자 → 가격(원, int) · 날짜('11/16 매수')·'달성'·숫자 없음이면 None."""
    s = str(v or "")
    if not s or re.search(r"\d{1,2}/\d{1,2}", s) or "달성" in s:
        return None
    m = re.search(r"\d[\d,]*", s)
    n = int(m.group(0).replace(",", "")) if m else 0
    return n if n >= 100 else None


def kind_of(r: dict) -> str:
    """'성과'(지난 추천 자랑 카드) = 매수 칸이 날짜('11/16 매수')거나 어디든 '달성'.
    '추천' = 매수가+목표·손절 중 하나, 또는 ★ 12-09 MTN처럼 매수 칸이 '현재가'·빈칸이어도 목표가+손절가 둘 다 가격.
    (12-09 첫날 MTN 진짜 추천 6개가 매수 칸 '현재가'라 성과로 잘못 분류됐었음)"""
    b, t, s = (str(r.get(k) or "") for k in ("buy", "target", "stop"))
    if re.search(r"\d{1,2}/\d{1,2}", b) or any("달성" in v for v in (b, t, s)):
        return "성과"
    if (price(b) and (price(t) or price(s))) or (price(t) and price(s)):
        return "추천"
    return "성과"


def buy_text(r: dict) -> str:
    b = price(r.get("buy"))
    return f"{b:,}" if b else (str(r.get("buy") or "").strip() or "-")


def _codes() -> dict:
    try:
        c = sqlite3.connect(f"file:{os.path.join(_BASE, 'lina_bot', 'kr_theme_finance.db')}?mode=ro", uri=True)
        m = {n: cd for cd, n in c.execute("SELECT code, name FROM kr_stock_master")}
        c.close()
        return m
    except Exception:
        return {}


_COLS = ("date TEXT, channel TEXT, stock TEXT, code TEXT, kind TEXT, buy INTEGER, target INTEGER, stop INTEGER, expert TEXT, "
         "first_seen TEXT, last_seen TEXT, frames INTEGER, raw TEXT, created_at TEXT")


def _conn(db=None):
    """★ 12-10 PK에 first_seen 추가: 전엔 (날짜·채널·종목)이라 같은 날 같은 종목이 다른 시각·다른 전문가로 또 나오면 앞 기록을 덮어씀
    (현대모비스 07:28 박병주 → 14:15 문서진, 에스비비테크 10:54 추천이 뒤 성과 카드에 덮여 사라짐) → 카드가 뜬 시각마다 한 줄."""
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute(f"CREATE TABLE IF NOT EXISTS cards ({_COLS}, PRIMARY KEY(date, channel, stock, first_seen))")
    sql = (c.execute("SELECT sql FROM sqlite_master WHERE name='cards'").fetchone() or [""])[0]
    if "PRIMARY KEY(date, channel, stock)" in sql:
        c.execute(f"CREATE TABLE cards_new ({_COLS}, PRIMARY KEY(date, channel, stock, first_seen))")
        c.execute("INSERT INTO cards_new SELECT * FROM cards")
        c.execute("DROP TABLE cards")
        c.execute("ALTER TABLE cards_new RENAME TO cards")
        c.commit()
    return c


def save(day: str, rows: list, db=None, channel=CHANNEL) -> int:
    """scan_cards 결과 → cards 표(같은 날·같은 종목은 덮어씀). → 추천 개수."""
    import youtube_count
    codes = _codes()
    c = _conn(db)
    n = 0
    for r in rows:
        k = kind_of(r)
        n += k == "추천"
        c.execute("INSERT OR REPLACE INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (day, channel, r["stock"], codes.get(r["stock"], ""), k, price(r.get("buy")), price(r.get("target")),
                   price(r.get("stop")), youtube_count.fix_expert(r.get("expert")) or "", r.get("first", ""), r.get("last", ""), r.get("n", 0),
                   json.dumps({x: r.get(x) for x in ("buy", "target", "stop", "expert")}, ensure_ascii=False),
                   datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()
    return n


def reclassify(db=None) -> int:
    """저장된 카드의 kind를 지금 규칙으로 다시 매김(★ 12-09 MTN '현재가' 카드). → 바뀐 개수."""
    c = _conn(db)
    n = 0
    for date, ch, st, raw, kind in c.execute("SELECT date, channel, stock, raw, kind FROM cards").fetchall():
        try:
            k = kind_of(json.loads(raw or "{}"))
        except ValueError:
            continue
        if k != kind:
            c.execute("UPDATE cards SET kind=? WHERE date=? AND channel=? AND stock=?", (k, date, ch, st))
            n += 1
    c.commit()
    c.close()
    return n


def known(day: str, channel: str, db=None) -> set:
    """그날 그 채널에 이미 '추천'으로 저장된 종목(새 추천만 알리려고)."""
    if not os.path.exists(db or DB):
        return set()
    c = _conn(db)
    s = {n for (n,) in c.execute("SELECT stock FROM cards WHERE date=? AND channel=? AND kind='추천'", (day, channel))}
    c.close()
    return s


def recent(days: int = 5, db=None) -> list:
    """최근 N개 방송일의 추천(성과 카드 빼고) — 최신 위. [{date, channel, stock, code, buy, target, stop, expert, first_seen}]"""
    if not os.path.exists(db or DB):
        return []
    c = _conn(db)
    ds = [d for (d,) in c.execute("SELECT DISTINCT date FROM cards ORDER BY date DESC LIMIT ?", (days,))]
    out = []
    if ds:
        q = (f"SELECT date, channel, stock, code, buy, target, stop, expert, first_seen, raw FROM cards WHERE kind='추천' "
             f"AND date IN ({','.join('?' * len(ds))}) ORDER BY date DESC, first_seen")
        for row in c.execute(q, ds):
            d = dict(zip(("date", "channel", "stock", "code", "buy", "target", "stop", "expert", "first_seen"), row[:9]))
            try:
                d["buy_raw"] = (json.loads(row[9] or "{}").get("buy") or "") if not d["buy"] else ""
            except ValueError:
                d["buy_raw"] = ""
            out.append(d)
    c.close()
    return out


REPEAT_DAYS, REPEAT_MIN = 10, 3      # ★ 12-09 대장 "2회 이상만 — 너무 많아" → ★ 12-16 "어느 정도 안정되니 많아지네" 3회 이상(32→15종목)


def repeated(days: int = REPEAT_DAYS, min_n: int = REPEAT_MIN, db=None) -> list:
    """최근 days 방송일 화면 추천 카드 중 min_n번 이상 추천된 종목만(같은 전문가가 2일 안에 다른 방송 = 1번, core/youtube_count).
    종목당 한 줄 — 가격은 매수가·손절가가 다 있는 가장 최근 카드, 없으면 가장 최근 카드. 추천 많은 순 → 최근 순."""
    import youtube_count
    by, seen = {}, set()
    for r in recent(days, db):
        # 같은 날·같은 방송·같은 전문가(모르면 같은 시간대) = 한 번(아침 통째 읽기와 종일 구간 읽기가 같은 카드를 두 번 잡음)
        k = (r["date"], r["channel"], r["stock"], youtube_count.norm_expert(r.get("expert")) or (r.get("first_seen") or "")[:2])
        if k in seen:
            continue
        seen.add(k)
        by.setdefault(r["stock"], []).append(r)
    out = []
    for st, rs in by.items():
        n = len(youtube_count.counted([(r["date"], r["channel"], r.get("expert") or "") for r in rs]))
        if n < min_n:
            continue
        rs = sorted(rs, key=lambda r: (r["date"], r.get("first_seen") or ""), reverse=True)
        # 기준 가격 = 매수가·손절가가 다 있는 가장 최근 카드(12-09 레인보우로보틱스: 매경 19:28 '매수 393,000·손절 없음' = 지난 성과로 보임,
        #   지금 529,000이라 '매수가 대비 +34.6%'로 잘못 보였음) → 없으면 가장 최근 카드(매수가 없이 목표·손절만)
        base = dict(next((r for r in rs if r.get("buy") and r.get("stop")),
                         next((r for r in rs if r.get("stop")), rs[0])))   # 다음은 손절가 있는 카드(매수가 '현재가' 형) → 마지막 수단 최근 카드
        base.update(n=n, last=rs[0]["date"],
                    picks=[f"{r['date'][5:]} {r['channel']} {r.get('expert') or '?'}" for r in rs])
        out.append(base)
    return sorted(out, key=lambda r: (r["n"], r["last"]), reverse=True)


def _pct(a, b):
    return f"{(a / b - 1) * 100:+.1f}%" if a and b else "-"


def message(day: str, rows: list, cost: float = None, title: str = "매경 일발장전 추천 카드") -> str:
    picks = [r for r in rows if kind_of(r) == "추천"]
    past = [r for r in rows if kind_of(r) != "추천"]
    L = [f"📺 **{title}** {day[5:]} (화면 카드만 — 말로만 언급한 종목은 안 넣음)"]
    for r in picks:
        b, t, s = price(r.get("buy")), price(r.get("target")), price(r.get("stop"))
        L.append(f"   🎯 **{r['stock']}** — {r.get('expert') or '출연자 못 읽음'} · 매수 {buy_text(r)} · "
                 f"목표 {f'{t:,}' if t else '-'}({_pct(t, b)}) · 손절 {f'{s:,}' if s else '-'}({_pct(s, b)}) · {r.get('first', '')[:5]}")
    if not picks:
        L.append("   오늘은 추천 카드가 안 잡혔어(방송 쉼·카드 없음·녹화 실패 중 하나 — 로그 logs/yt_av_test)")
    if past:
        L.append(f"   (지난 추천 성과 카드 {len(past)}장은 뺌: {', '.join(r['stock'] for r in past)})")
    if cost is not None:
        L.append(f"   사진 읽기 약 ${cost:.2f} · 대시보드 🎯 후보 '📺 매경 카드' · 매매 신호 아님(sbot 연결은 12-19 평가 뒤)")
    return "\n".join(L)


def windows(times, pre=WIN_PRE, post=WIN_POST, end=None) -> list:
    """가격 낱말이 나온 초들 → 겹치면 합친 [(시작초, 끝초)]."""
    out = []
    for t in sorted(times):
        a, b = max(0, int(t - pre)), int(t + post)
        if end is not None:
            b = min(b, int(end))
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        elif b > a:
            out.append((a, b))
    return out


def price_times(segs) -> list:
    """받아쓰기 조각 [(시작초, 끝초, 글)] → 가격 낱말이 나온 시작초."""
    return [s for s, _e, tx in segs if any(w in (tx or "") for w in PRICE_WORDS)]


def scan_windows(video: str, t0: datetime.datetime, times: list, work: str, step: int = WIN_STEP):
    """★ 12-09 종일 두 방송 — 영상에서 가격 낱말 구간만 step초마다 사진 → yt_av_test.aggregate(매경 아침과 같은 판독).
    → (카드 목록, 비용$)"""
    import anthropic
    import subprocess
    from PIL import Image, ImageChops, ImageStat
    import yt_av_test
    os.makedirs(work, exist_ok=True)
    frames = {}
    for a, b in windows(times):
        pat = os.path.join(work, f"w{a:05d}_%03d.jpg")
        subprocess.run(["ffmpeg", "-loglevel", "error", "-threads", "2", "-ss", str(a), "-t", str(b - a), "-i", video,
                        "-vf", f"fps=1/{step}", "-q:v", "3", pat], check=False)
        for f in sorted(glob.glob(os.path.join(work, f"w{a:05d}_*.jpg"))):
            k = int(os.path.basename(f).split("_")[1].split(".")[0])
            frames[a + (k - 1) * step] = f
    keep, prev = [], None
    for t in sorted(frames):
        im = Image.open(frames[t]).convert("L")
        w, h = im.size
        low = im.crop((0, int(h * 0.62), w, h)).resize((96, 24))
        if prev is not None and ImageStat.Stat(ImageChops.difference(low, prev)).mean[0] < yt_av_test.CARD_DIFF:
            continue
        prev = low
        keep.append((t, frames[t]))
    if not keep:
        return [], 0.0
    ts = sorted(frames)

    def frame_at(t):
        best = min(ts, key=lambda x: abs(x - t))
        return frames[best] if abs(best - t) <= step else None
    seen, tin, tout = yt_av_test.aggregate(anthropic.Anthropic(), keep, frame_at, t0, os.path.join(work, "low"))
    try:
        import ai_usage
        pi, po = ai_usage._price(yt_av_test.VISION_MODEL)
    except Exception:
        pi, po = 0.10, 0.50
    return sorted(seen.values(), key=lambda r: r["first"]), tin / 1e6 * pi + tout / 1e6 * po


def plan_times(ch: str, day: str, times_clock: list) -> list:
    """가격 낱말 시각(datetime) 중 오늘 읽을 것만 — SURVEY·SLOTS 규칙. → 남길 datetime 목록."""
    sv = SURVEY.get(day)
    if sv:
        return list(times_clock) if sv == ch else []
    slots = SLOTS.get(ch)
    if not slots:
        return list(times_clock)
    pad = datetime.timedelta(minutes=SLOT_PAD_MIN)
    out = []
    for t in times_clock:
        for a, b in slots:
            lo = t.replace(hour=int(a[:2]), minute=int(a[2:]), second=0, microsecond=0) - pad
            hi = t.replace(hour=int(b[:2]), minute=int(b[2:]), second=0, microsecond=0) + pad
            if lo <= t <= hi:
                out.append(t)
                break
    return out


def slot_report(ch: str, day: str, db=None) -> str:
    """SURVEY 날 결과 → 추천 카드가 뜬 시각(시간대 정하기 재료)."""
    c = _conn(db)
    rows = c.execute("SELECT first_seen, stock, expert, kind FROM cards WHERE date=? AND channel=? ORDER BY first_seen",
                     (day, ch)).fetchall()
    c.close()
    hours = {}
    for fs, st, ex, k in rows:
        if k == "추천" and fs:
            hours.setdefault(fs[:2], []).append(f"{fs[:5]} {st}({ex or '?'})")
    return f"📺 {ch} {day} 추천 카드 시각\n" + "\n".join(f"  {h}시: {len(v)}개 — {', '.join(v)}" for h, v in sorted(hours.items()))


def spent_today(day: str = None, db: str = None) -> float:
    """오늘 카드 판독에 쓴 돈($) — core/ai_usage 계량기에서."""
    try:
        import ai_usage
        day = day or datetime.date.today().isoformat()
        c = sqlite3.connect(db or ai_usage.DB, timeout=5)
        rows = c.execute("SELECT model, SUM(tin), SUM(tout) FROM calls WHERE ts LIKE ? AND feature=? GROUP BY model",
                         (day + "%", CARD_FEATURE)).fetchall()
        c.close()
        return sum((ti or 0) / 1e6 * ai_usage._price(m)[0] + (to or 0) / 1e6 * ai_usage._price(m)[1] for m, ti, to in rows)
    except Exception:
        return 0.0


_BUDGET_WARNED = {"day": ""}


def live_job(handle: str, video: str, vt0: datetime.datetime, audio_t0: datetime.datetime, segs: list, notify=None):
    """youtube_live_monitor 60분 구간 끝 → (따로 도는 스레드) 카드 읽기·저장·새 추천만 알림 → 영상 지움."""
    ch = CARD_CHANNELS.get(handle)
    work = video + "_cards"
    try:
        if not ch or not os.path.exists(video):
            return []
        off = (audio_t0 - vt0).total_seconds()             # 소리·영상 녹화 시작 차이
        times = [t + off for t in price_times(segs)]
        if not times:
            print(f"   📺 [{ch} 카드] 가격 낱말 없음 — 안 읽음", flush=True)
            return []
        keep = plan_times(ch, vt0.date().isoformat(), [vt0 + datetime.timedelta(seconds=t) for t in times])
        if not keep:
            print(f"   📺 [{ch} 카드] 오늘 이 채널·시간대는 안 읽음(SURVEY/SLOTS) — 가격 구간 {len(windows(times))}개 건너뜀", flush=True)
            return []
        times = [(t - vt0).total_seconds() for t in keep]
        day0 = vt0.date().isoformat()
        spent = spent_today(day0)
        if spent >= DAILY_BUDGET:
            print(f"   📺 [{ch} 카드] 오늘 카드 판독 ${spent:.2f} — 하루 상한 ${DAILY_BUDGET:.2f} 넘어 안 읽음", flush=True)
            if notify and _BUDGET_WARNED["day"] != day0:
                _BUDGET_WARNED["day"] = day0
                notify(f"📺 유튜브 카드 — 오늘 판독 비용 ${spent:.2f}가 하루 상한 ${DAILY_BUDGET:.2f}에 닿아 남은 시간은 안 읽어(받아쓰기 추천은 그대로)")
            return []
        rows, cost = scan_windows(video, vt0, times, work)
        day = vt0.date().isoformat()
        before = known(day, ch)
        save(day, rows, channel=ch)
        new = [r for r in rows if kind_of(r) == "추천" and r["stock"] not in before]
        print(f"   📺 [{ch} 카드] 가격 구간 {len(windows(times))}개 · 카드 {len(rows)}개 · 새 추천 {len(new)}개 · ${cost:.3f}", flush=True)
        if new and notify:
            notify(message(day, new, None, title=f"{ch} 추천 카드(장중)"))
        return rows
    except Exception as e:
        print(f"⚠️ [{ch} 카드] 실패: {e}", flush=True)
        return []
    finally:
        shutil.rmtree(work, ignore_errors=True)
        try:
            os.remove(video)
        except OSError:
            pass


def cleanup(today: datetime.date = None, keep: int = KEEP_DAYS, root: str = None) -> list:
    """사흘 지난 매경 녹화 영상·소리·사진 폴더만 지움(보고서·로그·json은 남김). → 지운 경로."""
    import yt_av_test
    root = root or yt_av_test.OUT
    cut = ((today or datetime.date.today()) - datetime.timedelta(days=keep)).strftime("%Y%m%d")
    gone = []
    for p in glob.glob(os.path.join(root, f"*_{HANDLE}*")):
        m = re.match(r"(\d{8})_" + re.escape(HANDLE) + r"(\.mp4|\.m4a|_scan|_scan_low|_frames)$", os.path.basename(p))
        if not m or m.group(1) >= cut:
            continue
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
        gone.append(p)
    return gone


def notify(msg: str):
    """★ 12-10 아라 리나·산야 지도 메모 9: 매경 카드·종일 카드 알림이 mtn_morning_brief._notify를 빌려 로그에 [MTN아침]으로 찍혔음 → 이름 따로."""
    from notifier import Notifier
    Notifier(name="유튜브카드", route="scan").send(msg)


def daily():
    import yt_av_test
    day = datetime.date.today().isoformat()
    yt_av_test.record(HANDLE, START, END, audio=False)
    base = yt_av_test._base(HANDLE, day.replace("-", ""))
    if not os.path.exists(base + ".mp4") or not os.path.exists(base + ".json"):
        msg = f"📺 매경 일발장전 {day[5:]} — 녹화 실패(라이브 못 찾음 등), 오늘 카드 없음"
        cost, rows = None, []
    else:
        rows = yt_av_test.scan_cards(HANDLE, day.replace("-", ""))
        cost = yt_av_test.LAST_COST.get("cost")
        n = save(day, rows)
        print(f"저장 완료 · 추천 {n}개 · 전체 카드 {len(rows)}개", flush=True)
        msg = message(day, rows, cost)
    try:
        notify(msg)
    except Exception as e:
        print(f"⚠️ 산야 전송 실패: {e}", flush=True)
    for p in cleanup():
        print(f"🧹 지움 {p}", flush=True)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "show"
    if what == "daily":
        daily()
    elif what == "slots":
        print(slot_report(sys.argv[2], sys.argv[3]))
    else:
        for r in recent(10):
            print(r)
