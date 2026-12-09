"""
ai_usage.py — AI(클로드) 호출 토큰 계량기 (2026-12-08, 아라 AI 비용 조사)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
아라 조사(12-08): AI 호출 14곳 중 토큰 기록은 MTN 화면 판독 1곳뿐 — 어디서 돈이 나가는지 안 보였음
(전기 계량기가 냉장고 하나에만 달린 셈). → 응답을 받을 때마다 날짜·기능·모델·입력/출력 토큰을 intelligence/ai_usage.db에.
  · common_utils.extract_claude_text()가 응답을 받으면 자동으로 기록(부른 파일·함수 이름 = 기능)
  · extract를 안 쓰는 곳은 record(res, "기능")을 직접 부름
  · 기록 실패는 조용히 넘어감(본 기능을 막지 않음)
보기: venv/bin/python core/ai_usage.py [일수]  → 기능·모델별 호출 수·토큰·추정 비용
"""
import datetime
import os
import sqlite3
import sys
import threading

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence", "ai_usage.db")
_LOCK = threading.Lock()
# 100만 토큰당 달러(입력, 출력) — 모르는 모델은 0으로(호출 수·토큰은 그대로 기록)
PRICE = {"haiku-5-5": (0.10, 0.50), "haiku-4-5": (1.00, 5.00), "sonnet-5": (2.00, 10.00), "sonnet-4": (3.00, 15.00),
         "opus-5-5": (5.00, 25.00)}


def _price(model: str):
    for k, v in PRICE.items():
        if k in (model or ""):
            return v
    return (0.0, 0.0)


def _caller(depth: int = 3) -> str:
    try:
        f = sys._getframe(depth)
        return f"{os.path.basename(f.f_code.co_filename)}:{f.f_code.co_name}"
    except Exception:
        return "?"


def record(res, feature: str = None, db: str = None, depth: int = 2):
    """응답(res) 한 번 기록 — usage가 없으면 안 함."""
    try:
        u = getattr(res, "usage", None)
        if u is None:
            return
        tin, tout = int(getattr(u, "input_tokens", 0) or 0), int(getattr(u, "output_tokens", 0) or 0)
        model = str(getattr(res, "model", "") or "")
        feature = feature or _caller(depth + 1)
        with _LOCK:
            c = sqlite3.connect(db or DB, timeout=5)
            c.execute("PRAGMA journal_mode=WAL")    # ★ 12-10 아라 기타 지도 3: 여러 프로그램이 동시에 기록 — 잠김 줄이기
            c.execute("CREATE TABLE IF NOT EXISTS calls (ts TEXT, feature TEXT, model TEXT, tin INTEGER, tout INTEGER)")
            c.execute("INSERT INTO calls VALUES (?,?,?,?,?)",
                      (datetime.datetime.now().isoformat(timespec="seconds"), feature, model, tin, tout))
            c.commit()
            c.close()
    except Exception:
        pass


def report(days: int = 7, db: str = None) -> str:
    c = sqlite3.connect(db or DB, timeout=5)
    since = (datetime.date.today() - datetime.timedelta(days=days - 1)).isoformat()
    try:
        rows = c.execute("SELECT feature, model, COUNT(*), SUM(tin), SUM(tout) FROM calls WHERE ts>=? "
                         "GROUP BY feature, model", (since,)).fetchall()
    except sqlite3.OperationalError:
        rows = []
    c.close()
    out, total = [], 0.0
    for f, m, n, ti, to in rows:
        pi, po = _price(m)
        cost = (ti or 0) / 1e6 * pi + (to or 0) / 1e6 * po
        total += cost
        out.append((cost, f"{f:<45} {m:<28} {n:>5}회 입력 {ti or 0:>9,} 출력 {to or 0:>8,} ≈ ${cost:.3f}"))
    lines = [x for _, x in sorted(out, reverse=True)]
    return f"[AI 사용량 최근 {days}일 · {since}~]\n" + "\n".join(lines) + f"\n합계 ≈ ${total:.2f}"


if __name__ == "__main__":
    print(report(int(sys.argv[1]) if len(sys.argv) > 1 else 7))
