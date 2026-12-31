"""
home_board.py — 🏠 홈 '대장 아침 한 장' 자료 (2026-12-31, 대장 대시보드 개편 ②③)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-29): "봇이나 키움 감시 등이 모두 수면 아래서 움직여서 이런 기능이 있었나 잊어먹어 — 대시보드에 표시되고 정보가 보이면
더 나은 내용이 생각나" → 홈 맨 위에 ① 오늘 날씨(태세·100점) ② 대장 키움 오늘/이달 실현손익(PIN) ③ '지금 돌아가는 것' 판.
  · weather(): money_weather.db board_daily(주식 태세·AI 검토) + board_score100
  · kiwoom(): manual_daily.db daily_total(리나가 20:05에 적는 키움 실현손익) — 대장 개인 정보라 PIN 뒤에서만
  · status(): 기능마다 '마지막으로 일한 때'(DB 최신 시각) + 서비스 켜짐 — ✅ 제때 · ⚠️ 늦음 · ⏸️ 쉬는 시간
읽기 전용 · AI 0.
"""
import datetime
import os
import sqlite3
import subprocess

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DB = lambda *p: os.path.join(_BASE, *p)


def _one(db: str, sql: str, args=()):
    try:
        c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3)
        r = c.execute(sql, args).fetchone()
        c.close()
        return r
    except sqlite3.Error:
        return None


def weather(day: str = None) -> dict:
    day = day or datetime.date.today().isoformat()
    db = _DB("intelligence", "money_weather.db")
    st = _one(db, "SELECT date, state, created_at FROM board_daily WHERE layer='stock_total' ORDER BY date DESC LIMIT 1")
    ai = _one(db, "SELECT state FROM board_daily WHERE layer='ai_review1' AND date=?", (st[0],)) if st else None
    sc = _one(db, "SELECT date, total, global_, kr FROM board_score100 ORDER BY date DESC LIMIT 1")
    prev = _one(db, "SELECT total FROM board_score100 WHERE date<? ORDER BY date DESC LIMIT 1", (sc[0],)) if sc else None
    return {"date": st[0] if st else None, "state": st[1] if st else None, "at": (st[2] or "")[11:16] if st else "",
            "ai": ai[0] if ai else None, "score": sc[1] if sc else None, "global": sc[2] if sc else None,
            "kr": sc[3] if sc else None, "prev": prev[0] if prev else None, "today": day}


def kiwoom(day: str = None) -> dict:
    """대장 키움 실현손익 — 오늘(없으면 마지막 거래일)·이달·이달 플러스 날 수."""
    day = day or datetime.date.today().isoformat()
    db = _DB("intelligence", "manual_daily.db")
    last = _one(db, "SELECT date, pnl FROM daily_total WHERE broker='키움' AND date<=? ORDER BY date DESC LIMIT 1", (day,))
    ym = (last[0] if last else day)[:7]
    m = _one(db, "SELECT COUNT(*), COALESCE(SUM(pnl),0), SUM(pnl>0) FROM daily_total WHERE broker='키움' AND date LIKE ?", (ym + "%",))
    return {"last_date": last[0] if last else None, "last_pnl": last[1] if last else None, "month": ym,
            "month_pnl": m[1] if m else 0, "days": m[0] if m else 0, "plus_days": m[2] if m else 0}


def _svc(name: str) -> bool:
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", name], timeout=3).returncode == 0
    except Exception:
        return False


_OPEN = {"day": "", "v": None}


def is_open_today(now: datetime.datetime = None) -> bool:
    """오늘 주식시장 열리나 — 한투 휴장 달력 opnd_yn(12-31 고친 것), 하루 한 번만 묻고 기억. 못 물으면 평일=열림."""
    now = now or datetime.datetime.now()
    day = now.date().isoformat()
    if _OPEN["day"] != day:
        v = None
        try:
            import sys
            sys.path.insert(0, os.path.join(_BASE, "core"))
            from kis_api import KisAPI
            v = KisAPI.for_quotes().is_market_open()
        except Exception:
            v = None
        _OPEN.update(day=day, v=(now.weekday() < 5) if v is None else bool(v))
    return _OPEN["v"]


def _trading_hours(now: datetime.datetime) -> bool:
    return now.weekday() < 5 and "08:00" <= now.strftime("%H:%M") <= "15:35" and is_open_today(now)


# (이름, 설명, 서비스, DB, SQL(마지막 시각), 장중 기준 몇 분 안이면 ✅, 날짜 기준(일 단위)이면 True)
ITEMS = [
    ("🦊 리나", "등록 종목 추적 익절·키움 자동등록·프리장 익절", "yeongam9-lina", None, None, None, False),
    ("🤖 daybot", "단기 스윙 3슬롯 + 자사주 1슬롯", "yeongam9-daybot", None, None, None, False),
    ("🤖 sbot", "스윙 6슬롯", "yeongam9-sbot", None, None, None, False),
    ("🛰️ 키키", "날씨판 07:10·08:55 · 서버 관제", "yeongam9-kiki", None, None, None, False),
    ("🌦️ 날씨판", "오늘 태세 판정", None, ("intelligence", "money_weather.db"),
     "SELECT MAX(created_at) FROM board_daily WHERE layer='stock_total'", None, True),
    ("🚇 매수 터널", "봇 매수 앞 관문 판정", None, ("intelligence", "buy_tunnel.db"), "SELECT MAX(ts) FROM tunnel_log", None, True),
    ("⚡ 당일 부각", "LS 1분 시세 → 카드 6종", "yeongam9-sector", ("intelligence", "hot_pick.db"), "SELECT MAX(ts) FROM snap", 3, False),
    ("🧭 섹터 수집", "키움 테마 흐름 1분", "yeongam9-sector", ("intelligence", "sector_monitor.db"), "SELECT MAX(ts) FROM sector_flow", 3, False),
    ("🔌 LS 테마 병행", "LS 테마 264개 1분(대조 중)", None, ("intelligence", "ls_theme.db"), "SELECT MAX(ts) FROM theme_flow", 3, False),
    ("🧲 통합 수급", "키움 기관·외인 1,300종목(20:10·다음 날 07:00 보강)", None, ("intelligence", "kiwoom_flow.db"),
     "SELECT MAX(updated_at) FROM flow", None, True),
    ("📒 키움 장부", "대장 실현손익(20:05)", None, ("intelligence", "manual_daily.db"), "SELECT MAX(created_at) FROM daily_total", None, True),
    ("📢 공시", "KIND 공시 수집", None, ("intelligence", "kind_disclosure.db"), "SELECT MAX(date || ' ' || time) FROM disc", 30, False),
    ("🧪 가상 리그", "연구소 계좌 5개(21:15, 🚇 터널 쌍둥이 포함)", None, None, None, None, True),
]


def status(now: datetime.datetime = None) -> dict:
    now = now or datetime.datetime.now()
    live = _trading_hours(now)
    return {"live": live, "open_today": is_open_today(now), "at": now.strftime("%H:%M"), "items": _items(now, live)}


def _items(now: datetime.datetime, live: bool) -> list:
    out = []
    for name, desc, svc, db, sql, fresh_min, daily in ITEMS:
        last = None
        if name == "🧪 가상 리그":
            r = _one("/home/free4tak/virtual_bt/data/paper_league.db", "SELECT MAX(ran_at) FROM daily_runs")
            last = r[0] if r else None
        elif db and sql:
            r = _one(_DB(*db), sql)
            last = r[0] if r else None
        on = _svc(svc) if svc else None
        state = "✅"
        if svc and not on:
            state = "🔴"
        elif last and fresh_min and live:
            try:
                age = (now - datetime.datetime.fromisoformat(str(last)[:19].replace("T", " "))).total_seconds() / 60
                state = "✅" if age <= fresh_min else "⚠️"
            except ValueError:
                pass
        elif fresh_min and not live:
            state = "⏸️"
        elif daily and not last:
            state = "⏸️"          # 기록이 아직 없음(예: 날씨 방어로 매수 시도 0 → 터널 0줄) — ✅로 속이지 않게
        elif daily and last:
            age_d = (now.date() - datetime.date.fromisoformat(str(last)[:10])).days
            state = "✅" if age_d <= (4 if now.weekday() == 0 else 2) else "⚠️"   # 주말·연휴 하루 이틀은 괜찮게
        out.append({"name": name, "desc": desc, "state": state, "last": (str(last)[5:16].replace("T", " ") if last else "-"),
                    "svc": on})
    return out
