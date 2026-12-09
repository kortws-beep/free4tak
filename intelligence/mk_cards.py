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


def price(v):
    """카드 칸 글자 → 가격(원, int) · 날짜('11/16 매수')·'달성'·숫자 없음이면 None."""
    s = str(v or "")
    if not s or re.search(r"\d{1,2}/\d{1,2}", s) or "달성" in s:
        return None
    m = re.search(r"\d[\d,]*", s)
    n = int(m.group(0).replace(",", "")) if m else 0
    return n if n >= 100 else None


def kind_of(r: dict) -> str:
    """'추천' = 매수가가 가격이고 목표·손절 중 하나 이상도 가격 · 그 밖(매수 칸이 날짜 등) = '성과'(지난 추천 자랑 카드)."""
    if price(r.get("buy")) and (price(r.get("target")) or price(r.get("stop"))):
        return "추천"
    return "성과"


def _codes() -> dict:
    try:
        c = sqlite3.connect(f"file:{os.path.join(_BASE, 'lina_bot', 'kr_theme_finance.db')}?mode=ro", uri=True)
        m = {n: cd for cd, n in c.execute("SELECT code, name FROM kr_stock_master")}
        c.close()
        return m
    except Exception:
        return {}


def _conn(db=None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS cards (date TEXT, channel TEXT, stock TEXT, code TEXT, kind TEXT, "
              "buy INTEGER, target INTEGER, stop INTEGER, expert TEXT, first_seen TEXT, last_seen TEXT, frames INTEGER, "
              "raw TEXT, created_at TEXT, PRIMARY KEY(date, channel, stock))")
    return c


def save(day: str, rows: list, db=None, channel=CHANNEL) -> int:
    """scan_cards 결과 → cards 표(같은 날·같은 종목은 덮어씀). → 추천 개수."""
    codes = _codes()
    c = _conn(db)
    n = 0
    for r in rows:
        k = kind_of(r)
        n += k == "추천"
        c.execute("INSERT OR REPLACE INTO cards VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (day, channel, r["stock"], codes.get(r["stock"], ""), k, price(r.get("buy")), price(r.get("target")),
                   price(r.get("stop")), r.get("expert") or "", r.get("first", ""), r.get("last", ""), r.get("n", 0),
                   json.dumps({x: r.get(x) for x in ("buy", "target", "stop", "expert")}, ensure_ascii=False),
                   datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()
    return n


def recent(days: int = 5, db=None) -> list:
    """최근 N개 방송일의 추천(성과 카드 빼고) — 최신 위. [{date, stock, code, buy, target, stop, expert, first_seen}]"""
    if not os.path.exists(db or DB):
        return []
    c = _conn(db)
    ds = [d for (d,) in c.execute("SELECT DISTINCT date FROM cards ORDER BY date DESC LIMIT ?", (days,))]
    out = []
    if ds:
        q = f"SELECT date, stock, code, buy, target, stop, expert, first_seen FROM cards WHERE kind='추천' AND date IN ({','.join('?' * len(ds))}) ORDER BY date DESC, first_seen"
        out = [dict(zip(("date", "stock", "code", "buy", "target", "stop", "expert", "first_seen"), row)) for row in c.execute(q, ds)]
    c.close()
    return out


def _pct(a, b):
    return f"{(a / b - 1) * 100:+.1f}%" if a and b else "-"


def message(day: str, rows: list, cost: float = None) -> str:
    picks = [r for r in rows if kind_of(r) == "추천"]
    past = [r for r in rows if kind_of(r) != "추천"]
    L = [f"📺 **매경 일발장전 추천 카드** {day[5:]} (화면 카드만 — 말로만 언급한 종목은 안 넣음)"]
    for r in picks:
        b, t, s = price(r.get("buy")), price(r.get("target")), price(r.get("stop"))
        L.append(f"   🎯 **{r['stock']}** — {r.get('expert') or '출연자 못 읽음'} · 매수 {b:,} · "
                 f"목표 {f'{t:,}' if t else '-'}({_pct(t, b)}) · 손절 {f'{s:,}' if s else '-'}({_pct(s, b)}) · {r.get('first', '')[:5]}")
    if not picks:
        L.append("   오늘은 추천 카드가 안 잡혔어(방송 쉼·카드 없음·녹화 실패 중 하나 — 로그 logs/yt_av_test)")
    if past:
        L.append(f"   (지난 추천 성과 카드 {len(past)}장은 뺌: {', '.join(r['stock'] for r in past)})")
    if cost is not None:
        L.append(f"   사진 읽기 약 ${cost:.2f} · 대시보드 🎯 후보 '📺 매경 카드' · 매매 신호 아님(sbot 연결은 12-19 평가 뒤)")
    return "\n".join(L)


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
        import mtn_morning_brief as mb
        mb._notify(msg)
    except Exception as e:
        print(f"⚠️ 산야 전송 실패: {e}", flush=True)
    for p in cleanup():
        print(f"🧹 지움 {p}", flush=True)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "show"
    if what == "daily":
        daily()
    else:
        for r in recent(10):
            print(r)
