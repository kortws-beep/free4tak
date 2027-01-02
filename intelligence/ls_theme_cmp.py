"""
ls_theme_cmp.py — 섹터 테마 흐름 '키움 ↔ LS' 대조 점검표 (2027-01-02, 대장 01-01 3사 역할 분담 확정 ① — LS 이관 판정용)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
섹터 수집기(키움 ka90001·ka90002, 1분마다)를 LS(t1533 테마 264개·t1537 구성)로 옮겨도 되는지 숫자로 보려고
① 짝표: 키움 테마 ↔ LS 테마를 '소속 종목이 얼마나 겹치나'로 짝지음(아라 12-22 theme_dict와 같은 생각)
   — 키움 테마 종목(장중 강했던 것 위주, 최대 ~12개) 중 LS 테마에 들어 있는 비율(포함률) 0.5↑ & 3종목↑ 겹침이면 짝
② 대조: 그날 10분마다 키움 상위 10 테마 vs LS 상위 10 테마(짝표로 이름 맞춤) 겹침 · 상위 3 겹침 · 키움 1위가 LS 상위 5 안인가
   → ls_theme.db cmp_day(하루 한 줄) · 리나 15:45
판정(1-16 무렵, 10거래일): 상위 10 겹침이 꾸준히 높고 키움 1위를 LS가 놓치지 않으면 LS로 옮겨도 됨(대장 OK 뒤)
읽기 전용(주문 0). ※ LS 테마 병행 수집은 12-30 21:20에 넣어 1-4 개장부터 첫 자료.
"""
import datetime
import os
import re
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_BASE, "core"))
LS_DB = os.path.join(_HERE, "ls_theme.db")
KW_DB = os.path.join(_HERE, "sector_monitor.db")
MIN_SHARE, MIN_COMMON = 0.5, 3


def _conn(db: str = None):
    c = sqlite3.connect(db or LS_DB, timeout=30)
    c.execute("CREATE TABLE IF NOT EXISTS theme_map (kw_name TEXT PRIMARY KEY, ls_code TEXT, ls_name TEXT, share REAL, common INT, "
              "kw_n INT, updated_at TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS ls_members (tmcode TEXT, tmname TEXT, shcode TEXT, updated_at TEXT, PRIMARY KEY(tmcode, shcode))")
    c.execute("CREATE TABLE IF NOT EXISTS cmp_day (date TEXT PRIMARY KEY, slots INT, top10_overlap REAL, top3_overlap REAL, "
              "kw_top1_in_ls5 REAL, mapped_share REAL, created_at TEXT)")
    return c


def _norm(s: str) -> str:
    return re.sub(r"[\s_()\[\]/·,.-]", "", str(s or "")).lower()


def fetch_ls_members(ls, db: str = None) -> int:
    """LS 테마 264개 목록(t1533) → 테마마다 구성(t1537) 전부 저장. 주말·연구소 시간에 한 번(1~2분)."""
    j, _ = ls.tr("/stock/sector", "t1533", {"t1533InBlock": {"gubun": "1", "chgdate": 1}})
    ths = (j or {}).get("t1533OutBlock1") or []
    c = _conn(db)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    for t in ths:
        k, _ = ls.tr("/stock/sector", "t1537", {"t1537InBlock": {"tmcode": t.get("tmcode")}})
        rows = [r.get("shcode") for r in ((k or {}).get("t1537OutBlock1") or []) if r.get("shcode")]
        c.executemany("INSERT OR REPLACE INTO ls_members VALUES (?,?,?,?)", [(t.get("tmcode"), t.get("tmname"), s, now) for s in rows])
        n += len(rows)
    c.commit()
    c.close()
    return n


def build_map(db: str = None, kw_db: str = None, since: str = None) -> dict:
    """키움 테마(stock_momentum 종목) ↔ LS 테마(ls_members) 포함률로 짝. → {짝 지은 수, 키움 테마 수}."""
    since = since or (datetime.date.today() - datetime.timedelta(days=90)).isoformat()
    k = sqlite3.connect(f"file:{kw_db or KW_DB}?mode=ro", uri=True, timeout=10)
    kw = {}
    for nm, code in k.execute("SELECT DISTINCT theme_nm, code FROM stock_momentum WHERE ts>=?", (since,)):
        kw.setdefault(nm, set()).add(str(code).zfill(6))
    k.close()
    c = _conn(db)
    ls = {}
    names = {}
    for tm, tn, s in c.execute("SELECT tmcode, tmname, shcode FROM ls_members"):
        ls.setdefault(tm, set()).add(str(s).zfill(6)); names[tm] = tn
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    for knm, ks in kw.items():
        best = None
        for tm, lset in ls.items():
            com = len(ks & lset)
            if not com:
                continue
            share = com / len(ks)
            key = (share, com, _norm(names[tm]) == _norm(knm))
            if best is None or key > best[0]:
                best = (key, tm)
        if best and best[0][0] >= MIN_SHARE and best[0][1] >= MIN_COMMON:
            c.execute("INSERT OR REPLACE INTO theme_map VALUES (?,?,?,?,?,?,?)",
                      (knm, best[1], names[best[1]], round(best[0][0], 3), best[0][1], len(ks), now))
            n += 1
    c.commit()
    c.close()
    return {"mapped": n, "kw_themes": len(kw), "ls_themes": len(ls)}


def compare(day: str, db: str = None, kw_db: str = None, top: int = 10) -> dict:
    """그날 10분마다(양쪽 다 있는 분) 키움 상위 top vs LS 상위 top(짝표로 키움 이름으로) 겹침."""
    c = _conn(db)
    if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='theme_flow'").fetchone():
        c.close()
        return {}                                   # LS 테마 병행 자료가 아직 없음(1-4 개장부터)
    mp = {r[0]: r[1] for r in c.execute("SELECT ls_code, kw_name FROM theme_map")}          # LS 코드 → 키움 이름
    lsr = {}
    for ts, tm, v in c.execute("SELECT ts, tmcode, avgdiff FROM theme_flow WHERE ts LIKE ? AND substr(ts,16,1)='0'", (day + "%",)):
        lsr.setdefault(ts[:16], []).append((v or 0, tm))
    k = sqlite3.connect(f"file:{kw_db or KW_DB}?mode=ro", uri=True, timeout=10)
    kwr = {}
    for ts, nm, v in k.execute("SELECT ts, theme_nm, flu_rt FROM sector_flow WHERE ts LIKE ? AND substr(ts,16,1)='0'", (day + "%",)):
        kwr.setdefault(ts[:16], []).append((v or 0, nm))
    k.close()
    slots = sorted(set(lsr) & set(kwr))
    if not slots:
        c.close()
        return {}
    o10 = o3 = t1 = ms = 0.0
    for s in slots:
        kt = [nm for _v, nm in sorted(kwr[s], reverse=True)[:top]]
        lt_codes = [tm for _v, tm in sorted(lsr[s], reverse=True)[:top]]
        lt = [mp.get(tm) for tm in lt_codes]
        ms += sum(1 for x in lt if x) / top
        o10 += len(set(kt) & {x for x in lt if x}) / top
        o3 += len(set(kt[:3]) & {x for x in lt[:3] if x}) / 3
        t1 += 1 if kt and kt[0] in {x for x in lt[:5] if x} else 0
    n = len(slots)
    res = {"date": day, "slots": n, "top10_overlap": round(o10 / n * 100, 1), "top3_overlap": round(o3 / n * 100, 1),
           "kw_top1_in_ls5": round(t1 / n * 100, 1), "mapped_share": round(ms / n * 100, 1)}
    c.execute("INSERT OR REPLACE INTO cmp_day VALUES (?,?,?,?,?,?,?)", (day, n, res["top10_overlap"], res["top3_overlap"],
                                                                    res["kw_top1_in_ls5"], res["mapped_share"],
                                                                    datetime.datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()
    return res


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    from ls_api import LSApi
    print("LS 구성:", fetch_ls_members(LSApi(gap=0.3)))
    print("짝표:", build_map())
