"""
holdings_review.py — 📋 보유 점검(대장 키움 보유 종목 · 누리+아라 평가 · 정리 기록) (2026-12-17, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장 12-17: "키움 보유 종목을 우리 종목분석으로 — 누리 의견과 아라 내용을 통합해서 대시보드 한켠에. 종목별로 평가 내용, 정리 버튼
  (정리되면 삭제), 핀번호를 매번 입력해야 볼 수 있게. 목적은 차후 이무기 생산을 줄이고 지금 이무기들과 종목별 대응을 참고하려고."
  · 표 review: 종목마다 수량·평단·기준가·손익·신용 · 누리 판정(🟢 보유/🟡 관찰/🔴 정리 후보/💡 재료·수급) · 아라 판정·대응 플랜
    · 근거(💎·🧲·증권사) · 정리 시각·메모
  · [정리] = 화면에서 빠짐(지우지 않고 done_at 기록 — "언제·얼마에·무슨 판단으로 정리했나"를 나중에 이무기 교훈으로)
  · 다시 분석하면(scripts/holdings_report.py) 누리 칸·근거만 새로 쓰고 아라 칸·정리 기록은 그대로.
⚠️ 대장 보유 정보 — 대장 대시보드에서만, PIN 필수, 손님 화면(:5100)엔 없음.
"""
import datetime
import json
import os
import sqlite3

_HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(_HERE, "holdings_review.db")
TAGS = {"보유": "🟢", "관찰": "🟡", "정리 후보": "🔴", "반등 시 정리": "🟠", "재료·수급": "💡", "본전권": "🟢"}


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("""CREATE TABLE IF NOT EXISTS review (code TEXT PRIMARY KEY, name TEXT, qty INTEGER, avg REAL, px REAL, base_date TEXT,
                 credit INTEGER, nuri_tag TEXT, nuri TEXT, ara_tag TEXT, ara TEXT, evidence TEXT, created_at TEXT, updated_at TEXT,
                 done_at TEXT, done_note TEXT)""")
    return c


def upsert(items: list, db: str = None, who: str = "both") -> int:
    """items: [{code,name,qty,avg,px,base_date,credit,nuri_tag,nuri,ara_tag,ara,evidence}] — who='nuri'면 아라 칸은 안 건드림."""
    c = _conn(db)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    try:
        for it in items:
            old = c.execute("SELECT ara_tag, ara, created_at, done_at, done_note FROM review WHERE code=?", (it["code"],)).fetchone()
            ara_tag, ara = (it.get("ara_tag"), it.get("ara")) if who != "nuri" or not old else (old[0], old[1])
            c.execute("INSERT OR REPLACE INTO review VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (it["code"], it["name"], it.get("qty"), it.get("avg"), it.get("px"), it.get("base_date"), int(it.get("credit") or 0),
                       it.get("nuri_tag"), it.get("nuri"), ara_tag, ara, json.dumps(it.get("evidence") or {}, ensure_ascii=False),
                       old[2] if old else now, now, old[3] if old else None, old[4] if old else None))
            n += 1
        c.commit()
    finally:
        c.close()
    return n


def items(include_done: bool = False, db: str = None) -> list:
    try:
        c = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return []
    try:
        cols = ["code", "name", "qty", "avg", "px", "base_date", "credit", "nuri_tag", "nuri", "ara_tag", "ara", "evidence",
                "created_at", "updated_at", "done_at", "done_note"]
        q = "SELECT " + ",".join(cols) + " FROM review" + ("" if include_done else " WHERE done_at IS NULL")
        out = []
        for r in c.execute(q).fetchall():
            d = dict(zip(cols, r))
            d["evidence"] = json.loads(d["evidence"] or "{}")
            d["split"] = _split(d.get("nuri_tag"), d.get("ara_tag"))
            out.append(d)
        return out
    except sqlite3.Error:
        return []
    finally:
        c.close()


def _side(tag: str) -> int:
    """+1 들고 감 · -1 정리 쪽 · 0 중간."""
    t = tag or ""
    if "정리" in t:
        return -1
    if "보유" in t or "본전권" in t or "재료" in t:       # 💡 재료·수급 = 들고 갈 이유가 있다는 쪽
        return 1
    return 0


def _split(a: str, b: str) -> bool:
    """누리·아라 판정이 반대 방향이면 True(의견 갈림)."""
    return _side(a) * _side(b) < 0


def done(code: str, note: str = "", db: str = None) -> bool:
    c = _conn(db)
    try:
        cur = c.execute("UPDATE review SET done_at=?, done_note=? WHERE code=? AND done_at IS NULL",
                        (datetime.datetime.now().isoformat(timespec="seconds"), (note or "")[:300], code))
        c.commit()
        return cur.rowcount > 0
    finally:
        c.close()


def undo(code: str, db: str = None) -> bool:
    c = _conn(db)
    try:
        cur = c.execute("UPDATE review SET done_at=NULL, done_note=NULL WHERE code=?", (code,))
        c.commit()
        return cur.rowcount > 0
    finally:
        c.close()
