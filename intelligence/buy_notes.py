"""
buy_notes.py — 📝 매수 메모 (2027-01-02, 대장 "왜 샀는지·어디까지 보는지 적어 두면 팔 때 참고·나중에 분석")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
KIWOOM CARE 카드마다 대장이 직접 적는 세 칸:
  📝 왜 샀나 · 🎯 어디까지 보나 · 🚪 나갈 조건(선택)
  · 짝 키 = 종목코드 + 리나 등록 시각(reg_at) → 같은 종목을 팔고 다시 사면 새 메모(옛 메모는 그대로 남음)
  · 판 뒤에도 안 지움: CARE에서 사라진 메모는 sold_at(사라진 날)만 찍어 둠 → 나중에 키움 장부(manual_daily)와 이어 '이유별 성적' 분석
  · 저장: intelligence/buy_notes.db (*.db라 git에 안 올라감 — 대장 개인 메모) · 화면·API 모두 PIN 뒤
주문 0 · AI 0.
"""
import datetime
import os
import sqlite3

_HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(_HERE, "buy_notes.db")
MAX_LEN = 500


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS notes (code TEXT, reg_at TEXT, name TEXT, why TEXT, target TEXT, exit_cond TEXT, "
              "created_at TEXT, updated_at TEXT, sold_at TEXT, PRIMARY KEY(code, reg_at))")
    return c


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def save(code: str, reg_at: str, name: str, why: str = "", target: str = "", exit_cond: str = "", db: str = None) -> dict:
    """메모 저장(덮어쓰기). 세 칸 다 비우면 지움."""
    code = str(code or "").strip()
    if not code:
        return {"ok": False, "msg": "종목코드 없음"}
    reg_at = str(reg_at or "").strip()
    why, target, exit_cond = (str(v or "").strip()[:MAX_LEN] for v in (why, target, exit_cond))
    c = _conn(db)
    if not (why or target or exit_cond):
        c.execute("DELETE FROM notes WHERE code=? AND reg_at=?", (code, reg_at))
        c.commit()
        c.close()
        return {"ok": True, "msg": "메모 지움"}
    old = c.execute("SELECT created_at FROM notes WHERE code=? AND reg_at=?", (code, reg_at)).fetchone()
    now = _now()
    c.execute("INSERT OR REPLACE INTO notes VALUES (?,?,?,?,?,?,?,?,NULL)",
              (code, reg_at, name or code, why, target, exit_cond, old[0] if old else now, now))
    c.commit()
    c.close()
    return {"ok": True, "msg": "✅ 메모 저장"}


def attach(rows: list, db: str = None) -> int:
    """CARE 리나 줄(키움)에 note 붙이기 + 지금 없는 종목 메모엔 sold_at 찍기(줄이 하나도 없으면 안 찍음 — 조회 실패 대비)."""
    try:
        c = _conn(db)
    except sqlite3.Error:
        return 0
    notes = {(r[0], r[1]): r for r in c.execute("SELECT code, reg_at, why, target, exit_cond, updated_at FROM notes")}
    live = set()
    n = 0
    for x in rows or []:
        if x.get("account") != "키움":
            continue
        k = (str(x.get("code") or ""), str(x.get("reg_at") or ""))
        live.add(k)
        r = notes.get(k)
        if r:
            x["note"] = {"why": r[2], "target": r[3], "exit": r[4], "at": r[5]}
            n += 1
    if live:
        gone = [k for k in notes if k not in live]
        if gone:
            c.executemany("UPDATE notes SET sold_at=? WHERE code=? AND reg_at=? AND sold_at IS NULL",
                          [(datetime.date.today().isoformat(), *k) for k in gone])
        c.executemany("UPDATE notes SET sold_at=NULL WHERE code=? AND reg_at=?", list(live))   # 잠깐 빠졌다 돌아온 종목
        c.commit()
    c.close()
    return n
