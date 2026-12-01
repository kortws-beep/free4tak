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
  · 주달 테마 DB(kr_theme_stocks)·★11-30 인포스탁 테마(키움 ka10106·ka10107, infostock_themes.py)는 '참고 테마'로 같이 보여줌
  · ★ 11-30 대장 우선순위: ① 우리 장부(섹터·위치 — 새로 부각되는 종목 중심으로 키움) ② 인포스탁 테마 ③ 주달 테마
    (인포스탁도 아주 예전 테마가 섞여 있음 · 실제 거래 종목의 테마는 한정돼 있으니 우리 분류가 기준)
  · 들어오는 종목 기록(seen): sbot·daybot 후보, 리나 등록 — 자리가 없는 종목은 '미분류 대기열'로 → 하나씩 자리 정해 주기
매매에 안 씀(아직) — 백테스트·이벤트(달력)와 맞물려 종목 선정에 쓰려고 분류를 쌓는 단계.
실행: venv/bin/python intelligence/sector_engine.py [종목명|코드]   (인자 없으면 다시 읽기 + 요약)
리나: !분류 종목명  ·  !미분류  ·  !분류 종목 = 섹터 / 위치(대장 확정)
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
AUTO_SOURCES = ("한투관심그룹", "semi_map", "robot_map", "누리정리", "인포스탁자동")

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
            if cu.startswith("LG"):      # ★ 11-25 대장 "LG가 로봇에 워낙 투자해 안 걸치는 종목이 없을 정도 — LG향은 표시 안 함"
                continue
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
    # ⑤ ★ 11-30 대장 "미분류가 나오면 먼저 인포스탁에서 찾아" — 들어온 종목(seen) 중 다른 출처 자리가 없는 건
    #   인포스탁 테마 이름으로 섹터가 분명하면 자동으로 앉힘(위치 = 그 인포스탁 테마, 섹터 최대 2개). 대장 확정이 있으면 그게 먼저.
    try:
        c0 = _conn(db)
        manual = {r[0] for r in c0.execute("SELECT DISTINCT code FROM placement WHERE source NOT IN (%s)"
                                           % ",".join("?" * len(AUTO_SOURCES)), AUTO_SOURCES)}
        seen = c0.execute("SELECT code, name FROM seen").fetchall()
        isrows = c0.execute("SELECT m.stk_cd, t.name FROM infostock_member m JOIN infostock_theme t ON t.code=m.theme_code").fetchall()
        c0.close()
        have = manual | {r[0] for r in rows}
        its = {}
        for cd, t in isrows:
            its.setdefault(cd, []).append(t)
        for cd, nm in seen:
            if cd in have or cd not in its:
                continue
            got = []
            for t in sorted(its[cd]):
                for pat, sec in THEME_HINT:
                    if re.search(pat, t) and sec not in [g[0] for g in got]:
                        got.append((sec, t))
                        break
            for sec, t in got[:2]:
                rows.append((cd, nm, sec, t, "", "인포스탁 테마로 자동(대장 확인 전)", "인포스탁자동"))
    except sqlite3.Error:
        pass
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
    try:
        import infostock_themes
        info = infostock_themes.themes_of(code or "", db)
    except Exception:
        info = []
    return {"code": code, "name": name, "places": places, "themes": themes_of(name), "infostock": info}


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
    try:
        import us_pairs
        for t, n, th, src in us_pairs.anchors_of(d["code"]):
            L.append(f"   ⚓ 미국 닻: {n}({t}) 관련 — {th}  _({src})_")
    except Exception:
        pass
    if d.get("infostock"):
        L.append(f"   🏷️ 인포스탁 테마: {', '.join(d['infostock'][:10])}{' …' if len(d['infostock']) > 10 else ''}")
    if d["themes"]:
        L.append(f"   📚 주달 테마: {', '.join(d['themes'][:10])}{' …' if len(d['themes']) > 10 else ''}")
    return "\n".join(L)


# ── 들어오는 종목 기록 → 미분류 대기열 ────────────────────
FUND_PAT = re.compile(r"^(KODEX|TIGER|RISE|ACE|SOL|PLUS|KBSTAR|HANARO|KOSEF|ARIRANG|TIMEFOLIO|KIWOOM|WON)\b|레버리지|인버스|선물|ETN|2X")


def _is_fund(name: str) -> bool:
    return bool(FUND_PAT.search((name or "").strip()))


def note_seen(items, db: str = None) -> int:
    """items = [(code, name, 어디서)] — 처음 보면 넣고, 또 보면 횟수 +1(하루 한 번만 세려고 날짜 비교)."""
    today = datetime.date.today().isoformat()
    c = _conn(db)
    n = 0
    try:
        for code, name, frm in items:
            if not code or _is_fund(name):     # ★ 11-30 대장 "레버리지 등 삭제" — ETF·ETN·레버리지·인버스는 분류 대상 아님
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


def backfill_seen(db: str = None) -> int:
    """★ 11-29 지난 후보 소급(sbot 11-16~·daybot 10-06~) — 종목별 처음·마지막 날, 들어온 날 수."""
    agg = {}
    for path, tag in ((os.path.join(_BASE, "sbot_trade_history.db"), "sbot 후보"), (os.path.join(_BASE, "daybot_trade_history.db"), "daybot 후보")):
        try:
            k = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            for code, name, d in k.execute("SELECT DISTINCT code, stock_name, substr(ts,1,10) FROM candidate_log WHERE code IS NOT NULL"):
                if _is_fund(name):
                    continue
                a = agg.setdefault(code, {"name": name, "days": set(), "from": tag})
                a["days"].add(d)
                a["name"] = name or a["name"]
                if d >= max(a["days"]):
                    a["from"] = tag
            k.close()
        except sqlite3.Error:
            pass
    c = _conn(db)
    try:
        for code, a in agg.items():
            ds = sorted(a["days"])
            r = c.execute("SELECT first_seen, last_seen, cnt FROM seen WHERE code=?", (code,)).fetchone()
            if r is None:
                c.execute("INSERT INTO seen VALUES (?,?,?,?,?,?)", (code, a["name"], ds[0], ds[-1], len(ds), a["from"]))
            else:
                c.execute("UPDATE seen SET first_seen=?, last_seen=?, cnt=?, name=? WHERE code=?",
                          (min(r[0], ds[0]), max(r[1], ds[-1]), max(r[2], len(ds)), a["name"], code))
        c.commit()
    finally:
        c.close()
    return len(agg)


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
        sg = suggest(code, name)
        hint = f" → 추천: {sg[0][0]}({sg[0][3]})" + (f" / {sg[1][0]}" if len(sg) > 1 else "") if sg else " → 추천 없음(주달 테마 없음)"
        L.append(f"   • {name}({code}) {cnt}회 · 처음 {first[5:]} · {frm}{hint}")
    L.append("   → 확정: `!분류 종목 = 섹터 / 위치` (예: `!분류 원익 = 지주사 / 원익그룹`)")
    return "\n".join(L)


# ── 미분류 자동 추천 ───────────────────────────────────────
# ★ 11-29 대장 "아는 게 나오면 정해 주고, 모르면 검색" — 누리가 먼저 후보를 붙여 두면 대장은 맞다/아니다만.
#   ① 같은 주달 테마에 묶인 종목들이 이미 앉은 자리에 투표(테마가 작을수록 1표가 무거움) ② 테마 이름으로 섹터 짐작.
THEME_HINT = [(r"반도체|HBM|D램|낸드|파운드리|소캠", "반도체"), (r"로봇|휴머노이드", "로봇"), (r"2차전지|배터리|전고체|리튬|양극재|음극재", "2차전지"),
              (r"바이오|신약|제약|비만|탈모|항암", "바이오"), (r"화장품|뷰티", "화장품"), (r"의료기기|미용", "미용·의료기기"),
              (r"원자력|원전|SMR", "원전"), (r"전력|변압기|전선|송전", "전력"), (r"조선|LNG선", "조선"), (r"방산|방위", "방산"),
              (r"우주|위성|항공우주", "우주"), (r"태양광|풍력|ESS|신재생", "신재생"), (r"통신|5G|광통신", "통신"), (r"엔터|K-?POP|드라마|콘텐츠", "엔터"),
              (r"여행|항공|카지노|면세", "여행레저"), (r"보안|사이버", "보안"), (r"가상화폐|블록체인|비트코인|STO", "코인"),
              (r"지주사|홀딩스", "지주사"), (r"철강", "철강"), (r"스마트폰|갤럭시|폴더블", "스마트폰부품"), (r"자동차|전기차|자율주행", "자동차"),
              (r"게임", "게임"), (r"클라우드|인공지능|AI 챗봇|소프트웨어|데이터센터", "소프트웨어·AI"), (r"건설|플랜트|재건", "건설"),
              (r"은행|증권|보험|핀테크", "금융"), (r"화학|정유|석유", "화학·에너지")]
_THEME_CACHE = {}
# 두루뭉술한 테마(지수 편입·그룹·정책·배당)는 투표에서 뺌 — 'SK스퀘어 → 방어주'처럼 흐려져서(11-29 소급 때 발견)
GENERIC = re.compile(r"MSCI|코스피|코스닥|KRX|그룹$|밸류업|고배당|배당|우선주|스팩|정치|대선|총선|테마없음|신규상장|외국인|저PBR")


def _theme_members() -> dict:
    """{테마: set(이름)} · {이름: set(테마)} (하루 캐시)."""
    today = datetime.date.today().isoformat()
    if _THEME_CACHE.get("day") == today:
        return _THEME_CACHE
    by_t, by_n = {}, {}
    try:
        k = sqlite3.connect(f"file:{KR_DB}?mode=ro", uri=True)
        for t, s in k.execute("SELECT DISTINCT theme_name, stock_name FROM kr_theme_stocks"):
            if t in ("테마없음", ""):
                continue
            n = re.sub(r"(KOSPI|KOSDAQ|KONEX).*$", "", s).strip()
            by_t.setdefault(t, set()).add(n)
            by_n.setdefault(n, set()).add(t)
        k.close()
    except sqlite3.Error:
        pass
    try:   # ★ 11-30 인포스탁 테마(키움, 최신)도 같이 — 이름 충돌 피하려고 'IS:' 붙임
        c = _conn()
        rows = c.execute("SELECT t.name, m.stk_cd FROM infostock_member m JOIN infostock_theme t ON t.code=m.theme_code").fetchall()
        c.close()
        m = _master()["code"]
        for t, cd in rows:
            n = m.get(cd)
            if n:
                by_t.setdefault("IS:" + t, set()).add(n)
                by_n.setdefault(n, set()).add("IS:" + t)
    except sqlite3.Error:
        pass
    _THEME_CACHE.update(day=today, by_t=by_t, by_n=by_n)
    return _THEME_CACHE


def suggest(code: str, name: str, db: str = None, top: int = 3) -> list:
    """[(섹터, 위치, 점수, 이유)] 점수 높은 순."""
    tm = _theme_members()
    themes = tm["by_n"].get((name or "").strip(), set())
    if not themes:
        return []
    c = _conn(db)
    try:
        placed = {}
        for cd, nm, sec, pos in c.execute("SELECT code, name, sector, position FROM placement"):
            placed.setdefault(nm.replace(" ", ""), set()).add((sec, (pos or "").replace(" ", "")))
    finally:
        c.close()
    score, why = {}, {}
    for t in [x for x in themes if not GENERIC.search(x)]:
        mem = tm["by_t"].get(t, set()) - {name}
        # ★ 11-30 대장 우선순위: 1 우리 장부(투표 대상 자체) · 2 인포스탁 · 3 주달 — 주달 테마 표는 반만
        src_w = 1.0 if t.startswith("IS:") else 0.5
        w = src_w / max(1, len(mem)) ** 0.5
        for n in mem:
            for sec, pos in placed.get(n.replace(" ", ""), ()):
                key = (sec, "")                         # 위치까지 맞히긴 어려워 섹터 단위로 투표
                score[key] = score.get(key, 0) + w
                why.setdefault(key, set()).add(t)
        for pat, sec in THEME_HINT:
            if re.search(pat, t):
                key = (sec, "")
                score[key] = score.get(key, 0) + 0.8 * src_w
                why.setdefault(key, set()).add(t)
    out = sorted(((k[0], k[1], round(v, 2), "테마: " + ", ".join(sorted(why[k])[:3])) for k, v in score.items()),
                 key=lambda x: -x[2])
    return out[:top]


def import_review(path: str, source: str = None, db: str = None) -> dict:
    """★ 11-29 대장이 고친 정리표(~/다운로드/섹터분류_검토_*.txt) → 장부. 줄 형식 '종목(코드) = 섹터 / 위치  # 메모'.
    '?'로 시작하거나 섹터가 '?'·빈칸이면 건너뜀. 출처 = '대장 일괄 MM-DD'(매일 다시 읽어도 안 지워짐)."""
    source = source or f"대장 일괄 {datetime.date.today():%m-%d}"
    ok, skip = 0, 0
    if path.lower().endswith(".xlsx"):
        # ★ 11-30 대장 "엑셀로 — 윈도우에서 키움 [0659] 인포스탁 테마 보며 작업" · 열: 종목·코드·섹터·위치·인포스탁 테마·…
        from openpyxl import load_workbook
        ws = load_workbook(path, read_only=True, data_only=True).worksheets[0]
        col = {}
        for i, r in enumerate(ws.iter_rows(values_only=True)):
            if i == 0:   # 제목 이름으로 칸 찾기(대장이 칸 순서를 바꿔도 됨)
                for j, h in enumerate(r):
                    h = str(h or "")
                    for key, pat in (("name", "종목"), ("code", "코드"), ("sec", "섹터"), ("pos", "위치"), ("tag", "인포스탁")):
                        if pat in h and key not in col:
                            col[key] = j
                continue
            if not r or not r[col.get("name", 0)]:
                continue
            g = lambda k, d="": str(r[col[k]] or "").strip() if k in col and col[k] < len(r) else d
            name, code = g("name"), g("code").zfill(6)
            sec, pos, tags = g("sec"), g("pos"), g("tag")
            if not sec or sec.startswith("?"):
                skip += 1
                continue
            ok += place(code, name, sec, pos, ("인포스탁: " + tags) if tags else "", "", source, db=db)
        return {"ok": ok, "skip": skip}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith("?"):
                skip += bool(line)
                continue
            m = re.match(r"(.+?)\((\w{6})\)\s*=\s*([^/]*)(?:/(.*))?$", line)
            if not m:
                skip += 1
                continue
            name, code, sec, pos = m.group(1).strip(), m.group(2), m.group(3).strip(), (m.group(4) or "").strip()
            if not sec or sec == "?":
                skip += 1
                continue
            ok += place(code, name, sec, pos, "", "", source, db=db)
    return {"ok": ok, "skip": skip}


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
    extra = ""
    try:   # ★ 11-30 인포스탁 테마는 일주일에 한 번(월요일) 또는 비어 있으면
        c = _conn()
        c.execute("CREATE TABLE IF NOT EXISTS infostock_theme (code TEXT PRIMARY KEY, name TEXT, updated_at TEXT)")
        last = (c.execute("SELECT MAX(updated_at) FROM infostock_theme").fetchone() or [None])[0]
        c.close()
        if not last or datetime.date.today().weekday() == 0 and last[:10] < datetime.date.today().isoformat():
            import infostock_themes
            extra = f", 인포스탁 {infostock_themes.collect()}"
    except Exception as e:
        extra = f", 인포스탁 갱신 실패: {e}"
    return f"섹터 장부 {r['codes']}종목·{r['sectors']}섹터, 새로 들어온 종목 {n}{extra}"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(format_locate(locate(" ".join(sys.argv[1:]))))
    else:
        print(rebuild())
        print("오늘 들어온", collect_today())
        print(summary())
        print(format_unplaced(unplaced(15)))
