"""
infostock_themes.py — 인포스탁 테마(키움 REST) 전체 수집 → 섹터 엔진 장부 옆에 보관 (2026-11-30, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "가장 정확한 분류는 인포스탁(개인 생각) — DB는 유료라 키움 [0659] 제공분을 이용해야." → 찾아보니 키움 REST에 인포스탁 TR이 있음:
  · ka10106 '인포스탁 테마코드 리스트'  (POST /api/dostk/thme, 본문 {})        → [{code, name}] 약 265개
  · ka10107 '인포스탁 테마상세 종목리스트'(POST /api/dostk/thme, 본문 {"code"}) → [{stk_cd}]
  (AI 요약엔 ka06550·ka50092로 나왔지만 ka50092는 금현물 차트, ka06550은 섹터 구성종목으로 thema_grp_cd 필요 — 11-30 실측)
→ intelligence/sector_engine.db 의 infostock_theme / infostock_member 표로 저장(통째로 덮어씀, 수집 날짜 남김).
쓰는 곳: sector_engine.locate(종목 → 인포스탁 테마), 미분류 추천 투표, 정리표 엑셀 '인포스탁 테마' 칸 자동 채움.
초당 5회 제한 → 0.25초 간격, 한 번에 1~2분. 실행: venv/bin/python intelligence/infostock_themes.py
"""
import datetime
import os
import sqlite3
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
for _d in ("core", "intelligence"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))

URL = "https://api.kiwoom.com/api/dostk/thme"


def _post(token: str, api_id: str, body: dict) -> dict:
    import requests
    h = {"Content-Type": "application/json;charset=UTF-8", "authorization": f"Bearer {token}", "cont-yn": "N",
         "next-key": "", "api-id": api_id}
    for _ in range(3):
        r = requests.post(URL, headers=h, json=body, timeout=15)
        d = r.json()
        if d.get("return_code") == 0:
            return d
        time.sleep(1.5)
    raise RuntimeError(f"{api_id} 실패: {d.get('return_msg')}")


def collect(db: str = None, pause: float = 0.25) -> dict:
    import sector_engine
    from kiwoom_api import KiwoomAPI
    tok = KiwoomAPI().get_token()
    themes = _post(tok, "ka10106", {}).get("list") or []
    members = []
    for t in themes:
        lst = _post(tok, "ka10107", {"code": t["code"]}).get("list") or []
        members += [(t["code"], x.get("stk_cd", "").strip()) for x in lst if x.get("stk_cd")]
        time.sleep(pause)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    c = sector_engine._conn(db)
    try:
        c.execute("CREATE TABLE IF NOT EXISTS infostock_theme (code TEXT PRIMARY KEY, name TEXT, updated_at TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS infostock_member (theme_code TEXT, stk_cd TEXT, updated_at TEXT, PRIMARY KEY(theme_code, stk_cd))")
        if themes and members:               # 받기 실패로 비면 옛 자료 유지
            c.execute("DELETE FROM infostock_theme")
            c.execute("DELETE FROM infostock_member")
            c.executemany("INSERT INTO infostock_theme VALUES (?,?,?)", [(t["code"], t["name"], now) for t in themes])
            c.executemany("INSERT OR IGNORE INTO infostock_member VALUES (?,?,?)", [(a, b, now) for a, b in members])
        c.commit()
    finally:
        c.close()
    return {"themes": len(themes), "links": len(members), "stocks": len({b for _, b in members})}


def themes_of(code: str, db: str = None) -> list:
    import sector_engine
    c = sector_engine._conn(db)
    try:
        c.execute("CREATE TABLE IF NOT EXISTS infostock_theme (code TEXT PRIMARY KEY, name TEXT, updated_at TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS infostock_member (theme_code TEXT, stk_cd TEXT, updated_at TEXT, PRIMARY KEY(theme_code, stk_cd))")
        return [r[0] for r in c.execute("SELECT t.name FROM infostock_member m JOIN infostock_theme t ON t.code=m.theme_code "
                                        "WHERE m.stk_cd=? ORDER BY t.name", (code,))]
    finally:
        c.close()


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    print(collect())
