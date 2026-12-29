"""
money_weather.py — 자금시장 날씨판 1단계: 글로벌 자금 지표·이벤트 달력 저장 (2026-11-17, 대장 "자금시장 자체의 날씨판, 키키가 관제탑")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장 구상: 주가·수급·뉴스·해외 지표(금리·금·코인·유가)·주도 섹터·이벤트(실적·IPO·전쟁)를 한 판에 모아 '지금은 공격/보통/방어/쉼'을
정하고, 그 판으로 주식·코인 봇을 같이 제어. 3층 — ①글로벌 자금 날씨 ②시장별(한국 주식·코인) ③섹터·테마.
②·③ 재료는 이미 쌓이는 중(국면·수급·신용·섹터·뉴스·코인 공포지수 등, docs/DATA_CATALOG.md). 빠져 있던 ①과 이벤트 달력을 여기서 쌓는다.
  · global_daily : 해외 지표 일봉(미국 지수·반도체·VIX·금리·달러·금·유가·구리·비트코인·원달러·닛케이·대만) — 출처 provider 칸
                   (매일 키키 07:10 — 미국장 끝난 뒤 최근 10일을 다시 받아 덮어씀: 장중에 받힌 임시값도 확정값으로 고쳐짐)
  · events       : 시장을 흔드는 일정(실적·IPO·FOMC·금통위·전쟁 등) — 출처 source 칸 필수, 사람이 넣은 것도 출처 적기
아직 판단(점수·태세)은 안 함 — 2단계 '관찰판'에서. 이 파일은 데이터만.
★ 날짜 기준(헷갈리기 쉬움): global_daily.date = 그 시장 '현지' 거래일 — 미국 지수·ETF·선물·금리 = 미국 날짜(미국 11-16 장은 한국
  11-17 06:00 마감), 비트코인 = UTC 날짜(한국 09:00에 하루가 바뀜), 코스피·원달러·닛케이 = 한국·아시아 날짜. 날씨판은 한국 날짜 D 아침에
  'date < D'인 줄만 씀 → 미국은 전날 밤 끝난 장, 한국은 전 거래일. 그 밖의 시각(이벤트 time_kst·2차 점검·뉴스 창)은 전부 한국시간.
실행: venv/bin/python intelligence/money_weather.py --backfill [년수, 기본 5]   (과거 이력 한 번에)
      venv/bin/python intelligence/money_weather.py                         (최근 10일 갱신)
      venv/bin/python intelligence/money_weather.py --events                 (이벤트 달력 보기)
"""
import datetime
import math
import os
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(_HERE, "money_weather.db")
MACRO_DB = os.path.join(_HERE, "macro_calendar.db")
PROVIDER = "Yahoo Finance(yfinance)"

# 심볼 → (이름, 층/분야) — ①글로벌 자금 날씨 재료
SYMBOLS = {
    "^IXIC": ("나스닥 종합", "미국 주식"), "^GSPC": ("S&P 500", "미국 주식"), "^SOX": ("필라델피아 반도체", "미국 주식"),
    "^VIX": ("VIX 공포지수", "심리"), "^TNX": ("미국 10년 금리", "금리"), "^IRX": ("미국 3개월 금리", "금리"),
    "DX-Y.NYB": ("달러 인덱스", "환율"), "KRW=X": ("원/달러", "환율"), "GC=F": ("금", "원자재"), "CL=F": ("WTI 유가", "원자재"),
    "HG=F": ("구리", "원자재"), "BTC-USD": ("비트코인(달러)", "코인"), "^N225": ("닛케이", "아시아 주식"),
    "^TWII": ("대만 가권", "아시아 주식"),
    "^KS11": ("코스피", "한국 주식"), "^KQ11": ("코스닥", "한국 주식"),   # ★ 날씨판 판단 검증용(다음 날·5일 뒤 성적)
    # ★ 11-17 대장 "미장 섹터 움직임 추가" — S&P 11개 섹터 ETF(SPDR) + 반도체·방산·원전·로봇 테마 ETF
    "XLK": ("미국 기술", "미국 섹터"), "XLC": ("미국 커뮤니케이션", "미국 섹터"), "XLY": ("미국 경기소비재", "미국 섹터"),
    "XLP": ("미국 필수소비재", "미국 섹터"), "XLV": ("미국 헬스케어", "미국 섹터"), "XLF": ("미국 금융", "미국 섹터"),
    "XLI": ("미국 산업재", "미국 섹터"), "XLE": ("미국 에너지", "미국 섹터"), "XLB": ("미국 기초소재", "미국 섹터"),
    "XLU": ("미국 유틸리티", "미국 섹터"), "XLRE": ("미국 부동산", "미국 섹터"),
    "SMH": ("미국 반도체 ETF", "미국 테마"), "ITA": ("미국 방산 ETF", "미국 테마"), "URA": ("우라늄·원전 ETF", "미국 테마"),
    "BOTZ": ("로봇·AI ETF", "미국 테마"), "LIT": ("리튬·2차전지 ETF", "미국 테마"), "TAN": ("태양광 ETF", "미국 테마"),
}


def _conn():
    c = sqlite3.connect(DB_PATH, timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS global_daily (date TEXT, symbol TEXT, name TEXT, area TEXT, open REAL, high REAL, "
              "low REAL, close REAL, chg REAL, provider TEXT, updated_at TEXT, PRIMARY KEY(date, symbol))")
    c.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, time_kst TEXT, kind TEXT, "
              "title TEXT, scope TEXT, impact TEXT, source TEXT, created_at TEXT, UNIQUE(date, kind, title))")
    return c


def _num(v):
    try:
        f = float(v)
        return None if math.isnan(f) else f
    except (TypeError, ValueError):
        return None


def collect(period: str = "10d") -> int:
    """yfinance로 SYMBOLS 일봉을 받아 global_daily에 덮어씀 → 저장한 줄 수. 심볼 하나 실패해도 나머지는 계속."""
    import yfinance as yf
    now = datetime.datetime.now().isoformat(timespec="seconds")
    rows = []
    for sym, (name, area) in SYMBOLS.items():
        try:
            h = yf.Ticker(sym).history(period=period, auto_adjust=False)
        except Exception as e:
            print(f"⚠️ [자금날씨] {sym} 받기 실패: {e}")
            continue
        prev = None
        for idx, r in h.iterrows():
            close = _num(r.get("Close"))
            if close is None:
                continue
            chg = (close / prev - 1) * 100 if prev else None
            prev = close
            rows.append((idx.date().isoformat(), sym, name, area, _num(r.get("Open")), _num(r.get("High")),
                         _num(r.get("Low")), close, chg, PROVIDER, now))
    if not rows:
        return _kr_ls()
    c = _conn()
    # 맨 앞 하루는 전일이 없어 chg가 None — 이미 저장된 값이 있으면 그 chg를 지우지 않게 None일 땐 기존 유지
    c.executemany("INSERT INTO global_daily VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(date, symbol) DO UPDATE SET "
                  "open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close, "
                  "chg=COALESCE(excluded.chg, global_daily.chg), provider=excluded.provider, updated_at=excluded.updated_at",
                  rows)
    c.commit()
    c.close()
    return len(rows) + _kr_ls()


def _kr_ls() -> int:
    """★ 12-29 대장 출처 규칙(LS에 있으면 LS) — 야후 저장 뒤 최근 10거래일 한국 지수를 LS t1514로 덮어씀(실패하면 야후 값 그대로)."""
    try:
        n = fill_kr_from_ls()
        if n:
            print(f"🌦️ [자금날씨] 한국 지수 최근 {n}줄 LS증권(t1514)로")
        return n
    except Exception as e:
        print(f"⚠️ [자금날씨] 한국 지수 LS 실패(야후 값 그대로): {e}")
        return 0


LS_KR = {"^KS11": ("001", "코스피"), "^KQ11": ("301", "코스닥")}


def fill_kr_from_ls(days: int = 10, ls=None, db: str = None) -> int:
    """★ 12-29 야후 ^KS11·^KQ11이 12-24에서 멈춤(12-28·29 빈칸 — 날씨판 검증·100점 소급·VBT 기준선이 0%로 멈춤, 아라 #44)
    → LS증권 t1514(업종 기간별 추이, 코스피 001·코스닥 301)로 최근 days일을 덮어씀(대장 출처 규칙: LS에 있으면 LS · 옛 8년치는 야후 그대로). 읽기 전용 LS."""
    if ls is None:
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
        from ls_api import LSApi
        ls = LSApi()
        if not ls.enabled:
            return 0
    now = datetime.datetime.now().isoformat(timespec="seconds")
    rows = []
    for sym, (upcode, name) in LS_KR.items():
        j, _ = ls.tr("/indtp/market-data", "t1514", {"t1514InBlock": {"upcode": upcode, "gubun1": "", "gubun2": "1",
                                                                       "cts_date": "", "cnt": days + 1, "rate_gbn": "1"}})
        pts = sorted(((r.get("date"), _num(r.get("jisu")), _num(r.get("openjisu")), _num(r.get("highjisu")),
                       _num(r.get("lowjisu"))) for r in (j or {}).get("t1514OutBlock1") or [] if r.get("date")))
        prev = None
        for d, cl, op, hi, lo in pts:
            if cl is None:
                continue
            chg = (cl / prev - 1) * 100 if prev else None
            prev = cl
            rows.append((f"{d[:4]}-{d[4:6]}-{d[6:]}", sym, name, "한국 주식", op, hi, lo, cl, chg, "LS증권(t1514)", now))
    if not rows:
        return 0
    c = _conn() if db is None else sqlite3.connect(db)
    before = c.total_changes
    c.executemany("INSERT INTO global_daily VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(date, symbol) DO UPDATE SET "
                  "open=excluded.open, high=excluded.high, low=excluded.low, close=excluded.close, "
                  "chg=COALESCE(excluded.chg, global_daily.chg), provider=excluded.provider, updated_at=excluded.updated_at",
                  rows)                                             # 맨 앞 하루 chg(None)는 기존 값 유지
    c.commit()
    n = c.total_changes - before
    c.close()
    return n


def add_event(date: str, kind: str, title: str, source: str, time_kst: str = "", scope: str = "", impact: str = "") -> bool:
    """이벤트 하나(같은 날·종류·제목이면 무시). source(출처)는 반드시 — 비면 저장 안 함(대장 '출처는 명확히')."""
    if not (date and kind and title and source):
        print("⚠️ [자금날씨] 이벤트는 날짜·종류·제목·출처가 다 있어야 저장")
        return False
    c = _conn()
    cur = c.execute("INSERT OR IGNORE INTO events (date, time_kst, kind, title, scope, impact, source, created_at) "
                    "VALUES (?,?,?,?,?,?,?,?)", (date, time_kst, kind, title, scope, impact, source,
                                                 datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()
    return cur.rowcount > 0


def import_macro_calendar() -> int:
    """macro_calendar.db(FOMC·금통위)를 이벤트 달력으로 옮김(원래 출처 그대로)."""
    try:
        m = sqlite3.connect(MACRO_DB, timeout=10)
        rows = m.execute("SELECT date, event_type, description, source FROM macro_events").fetchall()
        m.close()
    except Exception as e:
        print(f"⚠️ [자금날씨] 매크로 일정 읽기 실패: {e}")
        return 0
    # ★ 11-28 대장 "미국 일정은 한국 시간 기준" — FOMC 발표(美 14:00 ET)는 한국 다음 날 새벽(서머타임 03:00 · 아니면 04:00)
    def _kst(d, k):
        if k != "FOMC":
            return d, ""
        x = datetime.date.fromisoformat(d) + datetime.timedelta(days=1)
        return x.isoformat(), ("03:00" if 3 <= x.month <= 10 or (x.month == 11 and x.day <= 7) else "04:00")
    n = 0
    for d, k, desc, src in rows:
        kd, tm = _kst(d, k)
        n += add_event(kd, k, desc + (f" — 美 현지 {d[5:]} 발표" if k == "FOMC" else ""), src or "macro_calendar.db",
                       time_kst=tm, scope="금리", impact="높음")
    return n


def upcoming(days: int = 14, today: str = None) -> list:
    today = today or datetime.date.today().isoformat()
    end = (datetime.date.fromisoformat(today) + datetime.timedelta(days=days)).isoformat()
    c = _conn()
    try:
        return c.execute("SELECT date, time_kst, kind, title, scope, impact, source FROM events WHERE date BETWEEN ? AND ? "
                         "ORDER BY date, time_kst", (today, end)).fetchall()
    finally:
        c.close()


def latest(n: int = 1) -> dict:
    """심볼별 최근 n개 (date, close, chg)."""
    c = _conn()
    try:
        out = {}
        for sym in SYMBOLS:
            out[sym] = c.execute("SELECT date, close, chg FROM global_daily WHERE symbol=? ORDER BY date DESC LIMIT ?",
                                 (sym, n)).fetchall()
        return out
    finally:
        c.close()


if __name__ == "__main__":
    if "--backfill" in sys.argv:
        yrs = next((a for a in sys.argv[sys.argv.index("--backfill") + 1:] if a.isdigit()), "5")
        print(f"✅ 과거 {yrs}년 저장: {collect(f'{yrs}y'):,}줄")
        print(f"✅ 매크로 일정 옮김: {import_macro_calendar()}건")
    elif "--events" in sys.argv:
        for r in upcoming(60):
            print(r)
    else:
        print(f"✅ 최근 갱신: {collect():,}줄")


# ── ★ 12-12 아침 스냅샷(아라 제안 · 대장 "자료 수집은 빠짐없이") ─────────────────────
# 미국 정규장이 06:00에 닫힌 뒤 07:10·08:55 판정 사이 선물·원달러가 더 무너지거나 돌아서는 걸 남김(외부 5분봉은 60일 뒤 사라짐).
# 장중 미국 감시(us_intraday)는 09:00부터라 아침 이 구간이 비어 있었음. 기록만 — 판정에 안 씀.
def morning_snapshot(tag: str, now=None) -> dict:
    import yfinance as yf
    import pandas as pd
    now = now or datetime.datetime.now()
    t0 = pd.Timestamp(datetime.datetime.combine(now.date(), datetime.time(6, 0)), tz="Asia/Seoul")
    out = {"date": now.date().isoformat(), "tag": tag, "time": now.strftime("%H:%M")}
    for sym, key in (("NQ=F", "nq"), ("ES=F", "es"), ("KRW=X", "krw")):
        try:
            h = yf.Ticker(sym).history(period="5d", interval="5m").tz_convert("Asia/Seoul")["Close"].dropna()
            a = h[h.index <= t0]
            out[key] = float(h.iloc[-1]) if len(h) else None
            out[key + "_chg"] = (float(h.iloc[-1]) / float(a.iloc[-1]) - 1) * 100 if len(a) and len(h) else None
            out[key + "_at"] = h.index[-1].strftime("%m-%d %H:%M") if len(h) else None
        except Exception as e:
            print(f"⚠️ [아침 스냅샷] {sym} 실패: {e}")
    c = _conn()
    c.execute("CREATE TABLE IF NOT EXISTS morning_snap (date TEXT, tag TEXT, time TEXT, nq REAL, nq_chg REAL, es REAL, es_chg REAL, "
              "krw REAL, krw_chg REAL, quote_at TEXT, provider TEXT, PRIMARY KEY(date, tag))")
    c.execute("INSERT OR REPLACE INTO morning_snap VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (out["date"], tag, out["time"], out.get("nq"), out.get("nq_chg"), out.get("es"), out.get("es_chg"),
               out.get("krw"), out.get("krw_chg"), f"NQ {out.get('nq_at')} · KRW {out.get('krw_at')}",
               "yfinance 5분봉 · 변화율은 당일 06:00 대비"))
    c.commit()
    c.close()
    return out


# ── ★ 11-17 2차 점검(11:50, 대장 "미국 야간선물 반영") ─────────────────────────
# 44일 검증(야간선물 06:00→11:50 · 코스피 오전 → 오후 11:50→종가): 선물 -0.5%↓ & 오전 -1%↓인 날 오후 오히려 +0.65%(8일 중 5일 상승),
# 선물 +0.5%↑ 날 오후 -0.23% — 표본이 4~10일이라 규칙 못 정함 → 매일 기록·표시만, 오후 태세 자동 변경은 기록 쌓인 뒤 대장 OK로.
# (야간선물 분봉은 외부에서 최근 60일만 받을 수 있어 우리가 매일 쌓아야 나중에 검증 가능)
def midday_check(now=None) -> dict:
    import yfinance as yf
    import pandas as pd
    now = now or datetime.datetime.now()
    day = now.date().isoformat()
    t0 = pd.Timestamp(datetime.datetime.combine(now.date(), datetime.time(6, 0)), tz="Asia/Seoul")
    out = {"date": day, "time": now.strftime("%H:%M")}
    for sym, key in (("NQ=F", "nq"), ("ES=F", "es")):
        try:
            h = yf.Ticker(sym).history(period="2d", interval="5m").tz_convert("Asia/Seoul")
            a = h[h.index <= t0]["Close"]
            out[key] = (float(h["Close"].iloc[-1]) / float(a.iloc[-1]) - 1) * 100 if len(a) and len(h) else None
        except Exception as e:
            print(f"⚠️ [2차 점검] {sym} 실패: {e}")
            out[key] = None
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "core"))
        import dip_leader
        st = dip_leader.index_status()
        out["kospi"], out["kospi_bounce"] = st.get("kospi", (None, None))
        out["kosdaq"], out["kosdaq_bounce"] = st.get("kosdaq", (None, None))
    except Exception as e:
        print(f"⚠️ [2차 점검] 지수 실패: {e}")
    try:
        c = sqlite3.connect(DB_PATH, timeout=10)
        first = dict(c.execute("SELECT layer, state FROM board_daily WHERE date=? AND layer IN ('stock_total','coin_total')",
                               (day,)).fetchall())
        c.close()
    except Exception:
        first = {}
    out["first_stock"], out["first_coin"] = first.get("stock_total", ""), first.get("coin_total", "")
    c = _conn()
    c.execute("CREATE TABLE IF NOT EXISTS midday_check (date TEXT PRIMARY KEY, time TEXT, nq REAL, es REAL, kospi REAL, "
              "kospi_bounce REAL, kosdaq REAL, kosdaq_bounce REAL, first_stock TEXT, first_coin TEXT, provider TEXT)")
    c.execute("INSERT OR REPLACE INTO midday_check VALUES (?,?,?,?,?,?,?,?,?,?,?)",
              (day, out["time"], out.get("nq"), out.get("es"), out.get("kospi"), out.get("kospi_bounce"), out.get("kosdaq"),
               out.get("kosdaq_bounce"), out["first_stock"], out["first_coin"], "선물 yfinance 5분봉 · 지수 네이버"))
    c.commit()
    c.close()
    return out


def format_midday(m: dict) -> str:
    f = lambda v: "-" if v is None else f"{v:+.2f}%"   # noqa: E731
    hint = ""
    if (m.get("nq") or 0) <= -0.5 and min(m.get("kospi") or 0, m.get("kosdaq") or 0) <= -1:
        hint = "\n   💡 선물·오전 둘 다 약한 날 — 44일 기록상 오후엔 오히려 반등이 많았음(8일 중 5일, 표본 작음)"
    return (f"🕛 **2차 점검** {m['date']} {m['time']} (기록·표시만 — 오후 태세는 안 바꿈)\n"
            f"   미국 야간선물(06:00→지금): 나스닥 {f(m.get('nq'))} · S&P {f(m.get('es'))}\n"
            f"   우리 장 지금: 코스피 {f(m.get('kospi'))} (저가 대비 {f(m.get('kospi_bounce'))}) · "
            f"코스닥 {f(m.get('kosdaq'))} (저가 대비 {f(m.get('kosdaq_bounce'))})\n"
            f"   1차(07:10) 태세: 주식 {m.get('first_stock') or '-'}{hint}")
