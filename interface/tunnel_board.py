"""
tunnel_board.py — 🏁 대항전 화면의 '🚇 터널' 탭 자료 (2026-12-31, 대장 "그림자 판정 결과물도 확인할 수 있게")
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
매수 터널(core/buy_tunnel.py) 장부 buy_tunnel.db를 **읽기만** 해서 세 가지를 만든다.
  ① 성적표: 판정(통과·대기로 끝·skip)별로 그 뒤 성적(D+1·D+5·D+10, 리나 20:45 채점 follow 표) — 실제 / 👻 그림자 나란히
  ② 관문별: skip 이유(과열·같은 분야·30일 재매수·물량 일정…)마다 "막은 종목이 그 뒤 어땠나" — 1-28 '조이기' 재료
  ③ 판정 목록: 날짜·봇·종목·판정·이유·시각 (실제 = 봇이 사려던 순간, 그림자 = 칸이 없어 판정만)
보유·계좌 자료 없음(후보 이름과 판정만) · 대장 화면(:5000)에만 · AI 0.
"""
import datetime
import json
import os
import re
import sqlite3

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence", "buy_tunnel.db")
START = "2026-12-28"                    # 터널 실전 첫날
SHADOW = "_shadow"
ACT = {"buy": "통과", "wait": "대기로 끝", "skip": "skip"}


def _since(period: str, today: datetime.date) -> str:
    if period == "day":
        return today.isoformat()
    if period == "week":
        return (today - datetime.timedelta(days=today.weekday())).isoformat()
    return START


def _cat(why: str) -> str:
    """skip 이유 첫 마디에서 숫자를 지워 묶음 이름으로(15:40 요약과 같은 방식)."""
    return re.sub(r"[\d,.+%()-]+", "", (why or "").split(" · ")[0]).strip()[:22] or "-"


def _avg(vals):
    v = [x for x in vals if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def board(period: str = "all", today: datetime.date = None, db: str = None) -> dict:
    today = today or datetime.date.today()
    since = _since(period, today)
    path = db or DB
    if not os.path.exists(path):
        return {"ok": True, "since": since, "items": [], "grade": [], "gates": [], "counts": {}}
    try:
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT day, ts, bot, engine, code, name, price, action, why, factors, bought_qty FROM tunnel_log "
                         "WHERE day>=? AND day<=? ORDER BY ts", (since, today.isoformat())).fetchall()
        fol = {(d, b, cd, a): (d0, d1, d5, d10) for d, b, cd, a, _p, d0, d1, d5, d10 in
               c.execute("SELECT day, bot, code, action, price, close0, d1, d5, d10 FROM follow WHERE day>=?", (since,))}
        c.close()
    except sqlite3.Error as e:
        return {"ok": False, "msg": str(e)[:120], "since": since, "items": [], "grade": [], "gates": [], "counts": {}}

    final = {}
    for day, ts, bot, eng, code, name, price, act, why, fac, bq in rows:
        k = (day, bot, code)
        it = final.get(k)
        if it is None:
            it = final[k] = {"day": day, "first": ts[11:16], "bot": bot.replace(SHADOW, ""), "shadow": bot.endswith(SHADOW),
                             "code": code, "name": name, "engine": eng, "n": 0, "bought": False, "waited": False}
        it["n"] += 1
        it["waited"] = it["waited"] or act == "wait"
        it.update(last=ts[11:16], action=act, why=why or "", price=price or it.get("price"))
        if bq:
            it["bought"] = True
        try:
            f = json.loads(fac or "{}")
            if f.get("shadow_slot"):
                it["slot"] = f["shadow_slot"]
        except ValueError:
            pass
    items = sorted(final.values(), key=lambda x: (x["day"], x["last"]), reverse=True)
    for it in items:
        key_bot = it["bot"] + (SHADOW if it["shadow"] else "")
        d = fol.get((it["day"], key_bot, it["code"], it["action"])) or (None,) * 4
        it["d0"], it["d1"], it["d5"], it["d10"] = d

    grade, gates = [], []
    for shadow in (False, True):
        sub = [x for x in items if x["shadow"] == shadow]
        for a in ("buy", "wait", "skip"):
            g = [x for x in sub if x["action"] == a]
            if not g:
                continue
            d5 = [x["d5"] for x in g if x["d5"] is not None]
            grade.append({"shadow": shadow, "action": a, "label": ACT[a], "n": len(g),
                          "bought": sum(1 for x in g if x["bought"]), "d1": _avg(x["d1"] for x in g),
                          "d5": _avg(d5), "d10": _avg(x["d10"] for x in g), "n5": len(d5),
                          "up5": round(sum(1 for v in d5 if v > 0) / len(d5) * 100) if d5 else None})
        cats = {}
        for x in sub:
            if x["action"] == "skip":
                cats.setdefault(_cat(x["why"]), []).append(x)
        for k, g in sorted(cats.items(), key=lambda kv: -len(kv[1])):
            d5 = [x["d5"] for x in g if x["d5"] is not None]
            gates.append({"shadow": shadow, "gate": k, "n": len(g), "d1": _avg(x["d1"] for x in g), "d5": _avg(d5),
                          "n5": len(d5), "up5": round(sum(1 for v in d5 if v > 0) / len(d5) * 100) if d5 else None})
    counts = {"real": sum(1 for x in items if not x["shadow"]), "shadow": sum(1 for x in items if x["shadow"]),
              "days": len({x["day"] for x in items})}
    return {"ok": True, "since": since, "today": today.isoformat(), "items": items[:300], "grade": grade, "gates": gates,
            "counts": counts}
