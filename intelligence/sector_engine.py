"""
sector_engine.py — 우리만의 섹터 엔진 뼈대: 종목 → '어느 분야·어느 위치' 장부 (2026-11-29, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "지금 바로 할 일은 데이터가 쌓이는데 세분화할 수 있도록 기반을 마련하는 거야. 종목이나 섹터가 들어오면 이놈은
어느 분야, 어느 위치인지 파악할 수 있도록 지정해 두는 거지." (계기: 화장품을 브랜드·ODM·유통으로 나누니 광군제 반응이 정반대)
→ 흩어져 있던 분류를 한 장부(intelligence/sector_engine.db)로 모음:
  · 섹터(큰 분야) / 위치(공정·밸류체인·사업모델) / 꼬리표(고객사 등) / 한 줄 설명 / 출처
  · 자동으로 다시 읽는 출처(매일): ① 한투 관심그룹(대장 분류 — '반도체_전공정장비' → 반도체/전공정장비)
    ② semi_map.py(반도체 공정별, 부산달팽이 14부) ③ robot_map.py(로봇 밸류체인·고객사) ④ 아래 MANUAL(대화로 정한 것)
  · 주달 테마 DB(kr_theme_stocks)는 '참고 테마'로만 같이 보여줌(테마는 수백 개라 분류 장부엔 안 넣음)
  · 들어오는 종목 기록(seen): sbot·daybot 후보, 리나 등록 — 자리가 없는 종목은 '미분류 대기열'로 → 하나씩 자리 정해 주기
매매에 안 씀(아직) — 백테스트·이벤트(달력)와 맞물려 종목 선정에 쓰려고 분류를 쌓는 단계.
실행: venv/bin/python intelligence/sector_engine.py [종목명|코드]   (인자 없으면 다시 읽기 + 요약)
리나: !분류 종목명  ·  !미분류
"""
import datetime
import json
import os
import re
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
for _d in ("core", "intelligence"):
    if os.path.join(_BASE, _d) not in sys.path:
        sys.path.insert(0, os.path.join(_BASE, _d))

DB_PATH = os.path.join(_HERE, "sector_engine.db")
KR_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
AUTO_SOURCES = ("한투관심그룹", "semi_map", "robot_map", "누리정리")

# 관심그룹 이름 → (섹터, 위치). '_' 앞이 섹터, 뒤가 위치. 분류가 아닌 그룹은 뺌.
GROUP_SKIP = {"new", "SUB", "isee5"}
GROUP_SECTOR = {"방패": "방어주", "미용의료기기": "미용·의료기기", "조선": "조선", "신재생": "신재생"}

# 대화로 정한 분류(출처 '누리정리' — 대장 확인한 것만 넣기)
MANUAL = [
    # 11-29 대장: 화장품은 브랜드·ODM·유통을 나눠야(실리콘투는 유통 — 만드는 회사 아님). 광군제 반응이 갈림.
    ("화장품", "브랜드", ["아모레퍼시픽", "LG생활건강", "에이피알", "클리오", "달바글로벌", "브이티", "토니모리", "마녀공장"],
     "자기 브랜드로 판매 — 이벤트 판매가 곧 매출"),
    ("화장품", "ODM·OEM", ["한국콜마", "코스맥스", "코스메카코리아", "씨앤씨인터내셔널", "콜마비앤에이치"],
     "브랜드 대신 만들어 줌 — 주문이 몇 달 전에 끝나 이벤트 직전 기대 약함(11-29 검증: 콜마 광군제 전 -3.3%p)"),
    ("화장품", "유통", ["실리콘투"], "K뷰티 해외 유통(역직구·도매) — 해외 판매량이 곧 매출(대장 11-29)"),
]


def _conn(db: str = None):
    c = sqlite3.connect(db or DB_PATH, timeout=15)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS placement (code TEXT, name TEXT, sector TEXT, position TEXT, tags TEXT, descr TEXT, "
              "source TEXT, updated_at TEXT, PRIMARY KEY(code, sector, position, source))")
    c.execute("CREATE TABLE IF NOT EXISTS seen (code TEXT PRIMARY KEY, name TEXT, first_seen TEXT, last_seen TEXT, cnt INTEGER, "
              "last_from TEXT)")
    return c


def _master() -> dict:
    """이름(공백 빼고 대문자) → 코드, 코드 → 이름."""
    try:
        k = sqlite3.connect(f"file:{KR_DB}?mode=ro", uri=True)
        rows = k.execute("SELECT code, name FROM kr_stock_master").fetchall()
        k.close()
    except sqlite3.Error:
        rows = []
    by_name = {n.replace(" ", "").upper(): c for c, n in rows}
    by_code = {c: n for c, n in rows}
    return {"name": by_name, "code": by_code}


def _code(name: str, m: dict):
    return m["name"].get((name or "").replace(" ", "").upper())


def _group_place(g: str):
    if g in GROUP_SKIP:
        return None
    if "_" in g:
        a, b = g.split("_", 1)
        return GROUP_SECTOR.get(a, a), b
    return GROUP_SECTOR.get(g, g), ""


def rebuild(db: str = None) -> dict:
    """자동 출처 다시 읽기(수동으로 넣은 다른 출처는 그대로)."""
    m = _master()
    now = datetime.datetime.now().isoformat(timespec="seconds")
    rows = []
    # ① 한투 관심그룹
    try:
        import kr_heatmap
        with open(kr_heatmap.GROUP_CACHE, encoding="utf-8") as f:
            groups = json.load(f)["groups"]
        for g, mem in groups.items():
            p = _group_place(g)
            if p:
                rows += [(c, n, p[0], p[1], "", "", "한투관심그룹") for c, n in mem]
    except Exception as e:
        print(f"⚠️ 관심그룹 읽기 실패: {e}")
    # ② 반도체 지도
    try:
        import semi_map
        for g, mem in semi_map.GROUPS.items():
            for n, d in mem.items():
                c = _code(n, m)
                if c:
                    rows.append((c, n, "반도체", g, "", d if isinstance(d, str) else str(d), "semi_map"))
    except Exception as e:
        print(f"⚠️ 반도체 지도 읽기 실패: {e}")
    # ③ 로봇 지도(밸류체인 + 고객사 꼬리표)
    try:
        import robot_map
        cust = {}
        for cu, mem in robot_map.CUSTOMER.items():
            for n in mem:
                cust.setdefault(n, []).append(f"{cu}향")
        for g, mem in robot_map.GROUPS.items():
            for n, d in mem.items():
                c = _code(n, m)
                if c:
                    desc = d[0] if isinstance(d, (tuple, list)) else str(d)
                    rows.append((c, n, "로봇", g, "·".join(cust.get(n, [])), desc, "robot_map"))
    except Exception as e:
        print(f"⚠️ 로봇 지도 읽기 실패: {e}")
    # ④ 대화로 정한 것
    for sec, pos, names, desc in MANUAL:
        for n in names:
            c = _code(n, m)
            if c:
                rows.append((c, n, sec, pos, "", desc, "누리정리"))
    c = _conn(db)
    try:
        q = ",".join("?" * len(AUTO_SOURCES))
        c.execute(f"DELETE FROM placement WHERE source IN ({q})", AUTO_SOURCES)
        c.executemany("INSERT OR REPLACE INTO placement VALUES (?,?,?,?,?,?,?,?)", [r + (now,) for r in rows])
        c.commit()
        n_codes = c.execute("SELECT COUNT(DISTINCT code) FROM placement").fetchone()[0]
        n_sec = c.execute("SELECT COUNT(DISTINCT sector) FROM placement").fetchone()[0]
    finally:
        c.close()
    return {"rows": len(rows), "codes": n_codes, "sectors": n_sec}


def place(code: str, name: str, sector: str, position: str = "", tags: str = "", descr: str = "", source: str = "",
          db: str = None) -> bool:
    """사람·누리가 자리 정해 주기(출처 필수 — 자동 출처 이름은 못 씀, 다시 읽기 때 지워지니까)."""
    if not (code and sector and source) or source in AUTO_SOURCES:
        return False
    c = _conn(db)
    try:
        c.execute("INSERT OR REPLACE INTO placement VALUES (?,?,?,?,?,?,?,?)",
                  (code, name, sector, position, tags, descr, source, datetime.datetime.now().isoformat(timespec="seconds")))
        c.commit()
        return True
    finally:
        c.close()


def themes_of(name: str) -> list:
    try:
        k = sqlite3.connect(f"file:{KR_DB}?mode=ro", uri=True)
        rows = k.execute("SELECT DISTINCT theme_name, stock_name FROM kr_theme_stocks").fetchall()
        k.close()
    except sqlite3.Error:
        return []
    key = (name or "").replace(" ", "")
    return sorted({t for t, s in rows if re.sub(r"(KOSPI|KOSDAQ|KONEX).*$", "", s).strip().replace(" ", "") == key
                   and t not in ("테마없음", "")})


def locate(q: str, db: str = None) -> dict:
    """종목명 또는 코드 → {code, name, places:[{sector, position, tags, descr, source}], themes:[주달 테마]}."""
    m = _master()
    q = (q or "").strip()
    code = q if re.fullmatch(r"\d{6}", q) else _code(q, m)
    name = m["code"].get(code, q) if code else q
    c = _conn(db)
    try:
        rows = c.execute("SELECT sector, position, tags, descr, source FROM placement WHERE code=? ORDER BY sector, position",
                         (code or "",)).fetchall()
    finally:
        c.close()
    places = [dict(zip(("sector", "position", "tags", "descr", "source"), r)) for r in rows]
    return {"code": code, "name": name, "places": places, "themes": themes_of(name)}


def format_locate(d: dict) -> str:
    if not d.get("code"):
        return f"🔎 '{d.get('name')}' — 종목 마스터에서 못 찾음(이름 확인)"
    L = [f"🗂️ **{d['name']}**({d['code']}) 어디에 있나"]
    if d["places"]:
        seen = set()
        kf = lambda x: (x["sector"], (x["position"] or "").replace(" ", ""))     # '전공정 장비'·'전공정장비' 같은 위치로
        for p in sorted(d["places"], key=lambda x: (x["sector"], -len(x["position"] or ""), -len(x["descr"] or ""))):
            key = kf(p)
            if key in seen:
                continue
            seen.add(key)
            src = sorted({x["source"] for x in d["places"] if kf(x) == key})
            tag = f" · {p['tags']}" if p["tags"] else ""
            L.append(f"   • {p['sector']}{' / ' + p['position'] if p['position'] else ''}{tag}  _({'·'.join(src)})_")
            if p["descr"]:
                L.append(f"     {p['descr'][:90]}")
    else:
        L.append("   • 아직 자리 없음(미분류) — 정해 주면 장부에 넣을게")
    if d["themes"]:
        L.append(f"   📚 주달 테마: {', '.join(d['themes'][:10])}{' …' if len(d['themes']) > 10 else ''}")
    return "\n".join(L)


# ── 들어오는 종목 기록 → 미분류 대기열 ────────────────────
def note_seen(items, db: str = None) -> int:
    """items = [(code, name, 어디서)] — 처음 보면 넣고, 또 보면 횟수 +1(하루 한 번만 세려고 날짜 비교)."""
    today = datetime.date.today().isoformat()
    c = _conn(db)
    n = 0
    try:
        for code, name, frm in items:
            if not code:
                continue
            r = c.execute("SELECT last_seen FROM seen WHERE code=?", (code,)).fetchone()
            if r is None:
                c.execute("INSERT INTO seen VALUES (?,?,?,?,?,?)", (code, name, today, today, 1, frm))
                n += 1
            elif r[0] != today:
                c.execute("UPDATE seen SET last_seen=?, cnt=cnt+1, last_from=?, name=? WHERE code=?", (today, frm, name, code))
        c.commit()
    finally:
        c.close()
    return n


def collect_today(db: str = None) -> int:
    """오늘 들어온 종목: sbot·daybot 후보, 리나 등록."""
    today = datetime.date.today().isoformat()
    items = []
    for path, tag in ((os.path.join(_BASE, "sbot_trade_history.db"), "sbot 후보"), (os.path.join(_BASE, "daybot_trade_history.db"), "daybot 후보")):
        try:
            k = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            cols = {r[1] for r in k.execute("PRAGMA table_info(candidate_log)")}
            tcol = "ts" if "ts" in cols else ("created_at" if "created_at" in cols else None)
            if tcol:
                items += [(c, n, tag) for c, n in k.execute(
                    f"SELECT DISTINCT code, stock_name FROM candidate_log WHERE substr({tcol},1,10)=?", (today,))]
            k.close()
        except sqlite3.Error:
            pass
    try:
        with open(os.path.join(_BASE, "lina_bot", "manual_watch_state.json"), encoding="utf-8") as f:
            st = json.load(f)
        pos = st.get("positions", st)
        items += [(k.split("@")[0], v.get("name", ""), "리나 등록") for k, v in pos.items() if isinstance(v, dict)]
    except (OSError, ValueError):
        pass
    return note_seen(items, db)


def unplaced(limit: int = 30, db: str = None) -> list:
    """들어왔는데 자리 없는 종목(자주 들어온 순)."""
    c = _conn(db)
    try:
        return c.execute("SELECT s.code, s.name, s.cnt, s.first_seen, s.last_from FROM seen s "
                         "LEFT JOIN placement p ON p.code=s.code WHERE p.code IS NULL "
                         "ORDER BY s.cnt DESC, s.last_seen DESC LIMIT ?", (limit,)).fetchall()
    finally:
        c.close()


def format_unplaced(rows) -> str:
    if not rows:
        return "🗂️ 미분류 대기열 비었음 — 들어온 종목 모두 자리 있음"
    L = [f"🗂️ **미분류 대기열** {len(rows)}개 (들어왔는데 섹터·위치 없음, 자주 들어온 순)"]
    for code, name, cnt, first, frm in rows:
        th = themes_of(name)[:3]
        L.append(f"   • {name}({code}) {cnt}회 · 처음 {first[5:]} · {frm}{' · 주달: ' + ', '.join(th) if th else ''}")
    L.append("   → 자리 정해 주면 장부에 넣을게(예: '○○는 로봇 / 감속기')")
    return "\n".join(L)


def summary(db: str = None) -> str:
    c = _conn(db)
    try:
        secs = c.execute("SELECT sector, COUNT(DISTINCT code), COUNT(DISTINCT position) FROM placement GROUP BY sector "
                         "ORDER BY 2 DESC").fetchall()
        n = c.execute("SELECT COUNT(DISTINCT code) FROM placement").fetchone()[0]
        s = c.execute("SELECT COUNT(*) FROM seen").fetchone()[0]
    finally:
        c.close()
    return (f"종목 {n}개 · 섹터 {len(secs)}개 · 들어온 종목 {s}개(미분류 {len(unplaced(9999, db))})\n"
            + " · ".join(f"{a} {b}(위치 {p})" for a, b, p in secs))


def daily() -> str:
    r = rebuild()
    n = collect_today()
    return f"섹터 장부 {r['codes']}종목·{r['sectors']}섹터, 새로 들어온 종목 {n}"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(format_locate(locate(" ".join(sys.argv[1:]))))
    else:
        print(rebuild())
        print("오늘 들어온", collect_today())
        print(summary())
        print(format_unplaced(unplaced(15)))
