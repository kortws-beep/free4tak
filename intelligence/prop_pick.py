"""
prop_pick.py — 🏔️ 버팀목 후보: 고점 근처 + 수급 + 이익↑ (2026-12-25, 2차 평가 · 아라 #33 · 대장 "나란히 쌓아가자, 대시보드 후보에 넣어 키움 실 테스트")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
지금 후보 도구(!고무공·!반도체·!반작용·저PBR 김태성표)는 전부 '많이 빠진 종목 줍기'(역발상)다. 아라 #33 실측:
  · 하락장(08-18→11-17): 6개월 고점 -10% 이내가 -14.9%로 제일 덜 깨짐 / -50%↓는 -20.1%(68%가 -15%↓ 폭락)
  · 반등장(11-17→12-24): -50%↓가 +19.9%(이긴 78%)로 압도 / 고점 근처는 +3.3%
→ 정반대 무기 '안 깨지고 버티는 종목'을 하나 띄워, 김태성표와 **나란히 성적을 쌓는다**(지금이 버티기장인지 반등장인지 보이게).
  · 대상: 한투 관심그룹 전부(알림용 isee5·끼·v알림만 뺌, S7 대형주도 넣음 — 김태성표 사각지대)
  · 거름(셋 다): ① 6개월 고점 -10% 이내(수정주가) ② 이익 증가(증권사 추정 있으면 올해 > 작년, 없으면 최근 4분기 합 > 작년
         & 최근 분기 전년비 증가 — semi_pick과 같은 김태성 이익 기준) ③ 최근 5일 외국인 또는 기관 순매수(키움 통합, 없으면 일봉 KRX)
         + 20일 평균 거래대금 30억↑(얇은 종목 뺌)
  · 순서: 외인·기관 쌍끌이 먼저 → 고점에 가까운 순
  · 쌓기: 매일 06:00 버팀목·김태성(반도체·반작용 💎) 목록을 intelligence/prop_watch.db에 → 1월 말 D+5·D+20 나란히 비교
매매 신호 아님 — 대장 키움 실 테스트·관찰용(봇 연결 X). 리나 morning_picks 06:00에 계산 → 대시보드 🎯 후보 '🏔️ 버팀목' 칸.
확인: venv/bin/python3 intelligence/prop_pick.py
"""
import datetime
import os
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
NOT_SECTOR = {"isee5", "끼", "v알림"}
PROP_DD = -10.0
MIN_AMT_EOK = 30
LIMIT = 8
FLOW_DB = os.path.join(_HERE, "kiwoom_flow.db")
DAILY_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
WATCH_DB = os.path.join(_HERE, "prop_watch.db")


def universe(groups: dict) -> dict:
    """{(code, name): [그룹...]} — 알림용만 빼고 전부(S7 포함)."""
    out = {}
    for g, v in groups.items():
        if g.strip().lower() in NOT_SECTOR:
            continue
        for code, n in v:
            out.setdefault((code, n), []).append(g)
    return out


def _ro(p):
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)


def flow5(code: str, name: str, fc=None, dc=None) -> tuple:
    """→ (외국인 5일 합, 기관 5일 합, 출처) — 키움 통합 먼저, 없으면 일봉(KRX만). 둘 다 없으면 (None, None, '')."""
    try:
        if fc is not None:
            rows = fc.execute("SELECT frgn, inst FROM flow WHERE code=? ORDER BY date DESC LIMIT 5", (code,)).fetchall()
            if len(rows) >= 3:
                return sum(r[0] or 0 for r in rows), sum(r[1] or 0 for r in rows), "키움"
        if dc is not None:
            rows = dc.execute("SELECT foreign_net_buy, institution_net_buy FROM kr_stock_daily_data WHERE stock_name=? "
                              "ORDER BY date DESC LIMIT 5", (name,)).fetchall()
            if len(rows) >= 3:
                return sum(r[0] or 0 for r in rows), sum(r[1] or 0 for r in rows), "KRX"
    except sqlite3.Error:
        pass
    return None, None, ""


def amt20(name: str, dc) -> float:
    """20일 평균 거래대금(억)."""
    try:
        rows = dc.execute("SELECT trade_value FROM kr_stock_daily_data WHERE stock_name=? ORDER BY date DESC LIMIT 20",
                          (name,)).fetchall()
        v = [r[0] for r in rows if r[0]]
        return sum(v) / len(v) / 1e8 if v else 0.0
    except sqlite3.Error:
        return 0.0


def pick(rows: list, flow_db: str = None, daily_db: str = None, limit: int = LIMIT) -> list:
    """semi_pick.candidates 줄(dd·재무 포함) → 버팀목 거름·순서."""
    import semi_pick
    try:
        fc = _ro(flow_db or FLOW_DB)
    except sqlite3.Error:
        fc = None
    dc = _ro(daily_db or DAILY_DB)
    out = []
    try:
        for r in rows:
            if r.get("dd") is None or r["dd"] < PROP_DD:
                continue
            cons = r.get("op_diff") is not None
            if not (semi_pick.grow_ok(r) if cons else semi_pick.grow_alt(r)):
                continue
            fr, ins, src = flow5(r["code"], r["name"], fc, dc)
            if fr is None or not (fr > 0 or ins > 0):
                continue
            a = amt20(r["name"], dc)
            if a < MIN_AMT_EOK:
                continue
            out.append({**{k: r.get(k) for k in ("name", "code", "groups", "dd", "op_this", "op_yoy", "op_diff", "y_this",
                                                 "chg", "op_ttm", "ttm_diff")},
                        "grow_src": "추정" if cons else "실적", "both": fr > 0 and ins > 0,
                        "flow": ("외인+" if fr > 0 else "") + ("기관+" if ins > 0 else ""), "flow_src": src,
                        "amt20": round(a)})
    finally:
        dc.close()
        if fc is not None:
            fc.close()
    out.sort(key=lambda x: (not x["both"], -x["dd"]))
    return out[:limit]


def block(groups: dict = None) -> dict:
    """morning_picks용 → {"good": [...], "n": 대상 수}."""
    import kr_heatmap
    import semi_pick
    groups = groups if groups is not None else kr_heatmap.load_groups()
    rows = semi_pick.candidates(groups, uni_fn=universe)
    return {"good": pick(rows), "n": len(rows)}


def record(day: str, prop: list, kim: list, db: str = None) -> int:
    """나란히 쌓기 — 그날 버팀목·김태성 목록 저장(같은 날 덮어씀). kim = [(code, name, dd, 출처)]."""
    c = sqlite3.connect(db or WATCH_DB, timeout=10)
    try:
        c.execute("CREATE TABLE IF NOT EXISTS picks (date TEXT, side TEXT, rank INTEGER, code TEXT, name TEXT, dd REAL, "
                  "src TEXT, PRIMARY KEY(date, side, code))")
        c.execute("DELETE FROM picks WHERE date=?", (day,))
        for i, r in enumerate(prop, 1):
            c.execute("INSERT OR REPLACE INTO picks VALUES (?,?,?,?,?,?,?)",
                      (day, "버팀목", i, r["code"], r["name"], r.get("dd"), r.get("flow", "")))
        for i, (code, name, dd, src) in enumerate(kim, 1):
            c.execute("INSERT OR REPLACE INTO picks VALUES (?,?,?,?,?,?,?)", (day, "김태성", i, code, name, dd, src))
        c.commit()
        return len(prop) + len(kim)
    finally:
        c.close()


if __name__ == "__main__":
    b = block()
    print(f"대상 {b['n']}종목")
    for i, r in enumerate(b["good"], 1):
        print(i, r["name"], f"고점 {r['dd']:.1f}%", r["flow"], r["flow_src"], f"이익↑({r['grow_src']})", f"{r['amt20']}억")
