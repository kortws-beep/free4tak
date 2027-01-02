"""
hot_pick.py — ⚡ 당일 부각 종목 카드 (2026-12-29, 대장 설계 ①~④ + 아라 추천 ⑤⑥)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-29 새벽): "지금 후보들은 스윙용 — 다음은 당일 부각되는 종목. 봇들과 성향이 달라서 **키움용**(대장 수동 단타).
후보·테마 화면에 바로 보여 줘서 내가 실전에서 가다듬어야 해. 봇용 아님"(나중에 위치가 확인되면 daybot 정도 검토).
  ① 계단식 상승: 프리장(NXT 08:00~)부터 09:30까지 계단처럼 꾸준히 올라 +5%↑ — 되밀림 작고 저점·고점이 차례로 높아짐
  ② 오늘의 섹터 연동: 09:30까지 키움 상위 테마(지금)·아침 방송 '오늘 조명 테마'·이벤트 달력·뉴스·공시와 묶여 +5%↑
  ③ 시총 대비 거래 폭발: 09:30까지 거래대금 ÷ 시총(회전율) 크고, 최근 10분 거래량이 그 전보다 활발하며 +5%↑
  ④ 눌림 돌파(12-29 대장 정정): 09:30 전 +5%↑ 아침 고점 → 3%↑ 눌림(09:30 포함) → 그 고점을 다시 뚫음 · 11·13·14시 회차, 뚫을 때 거래 붙음
  ⑤ 장중 외인·기관 동반(아라): 09:20~14:20 10분마다 키움 장중 투자자별 순매수(ka10065) — 둘 다 사는데 직전보다 늘었고 +2~+7%
  ⑥ 뉴스·공시 초입(아라): 공시 15분·뉴스 30분 안 + 아직 +2~+5%(초입) + 최근 10분 거래량 급증(ka10023)
  공통: 시총 1,000억↑(low_pbr_watch.mcap — ETF·스팩은 여기 없음) · 관리종목 뺌(키움 조건) · 스팩 이름 뺌 · +25% 넘은 상한가 근처 뺌
        · 각 카드 TOP5(01-02~, 전 TOP3) · 여러 카드에 겹치면 ⭐(②+③ = 재료와 돈이 같이 = 대장 "당연히 대박")
[기술 — 키움 토큰]
  키움은 새 토큰을 받으면 앞 토큰이 무효가 될 수 있어 **새 프로그램을 따로 안 띄움** → 이미 키움을 쓰는 섹터 수집기
  (sector_monitor.py, 서비스 yeongam9-sector) 안에서 **별도 스레드**로 돎 — 같은 프로세스라 토큰 공유(_SHARED_TOKEN), 새 발급 0.
  스레드가 죽어도(예외) 섹터 수집은 그대로. 리나·봇 매매 경로와 무관(읽기 전용 순위 조회만).
  호출량: 1분마다 ka10027(등락률 상위, 2장) + ka10023(거래량 급증) · 10분마다 ka10065 2번 · 09:30 테마 10개.
저장: intelligence/hot_pick.db — snap(1분 시세)·surge(10분 급증)·inv(장중 순매수)·cards(카드 결과 JSON). 데이터는 전부 남김.
화면: 대시보드 🎯 후보 맨 위 · 손님 화면(:5100)도 같은 카드(후보 정보만).
"""
import datetime
import json
import os
import re
import sqlite3
import threading
import time

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(_BASE, "intelligence", "hot_pick.db")
MCAP_DB = os.path.join(_BASE, "intelligence", "low_pbr_watch.db")
THEME_DB = os.path.join(_BASE, "lina_bot", "kr_theme_finance.db")
MW_DB = os.path.join(_BASE, "intelligence", "money_weather.db")
NEWS_DB = os.path.join(_BASE, "intelligence", "feature_news.db")
DISC_DB = os.path.join(_BASE, "intelligence", "kind_disclosure.db")
MTN_DB = os.path.join(_BASE, "intelligence", "mtn_morning.db")

MIN_MCAP = 1000        # 억 (대장 기본 모집단)
MAX_FLU = 25.0         # 상한가 근처 — 들어갈 자리 없음
TOP = 5                # ★ 2027-01-02 대장 "3→5 — 2~3종목은 내가 고른 것과 겹쳐" (cards payload 순서 = 순위 → 1~3위 vs 4~5위 나중에 비교)
KINDS = {
    "stair": "① 계단식 상승",
    "sector": "② 오늘의 섹터 연동",
    "turn": "③ 시총 대비 거래 폭발",
    "high": "④ 눌림 돌파",
    "inv": "⑤ 장중 외인·기관 동반",
    "news": "⑥ 뉴스·공시 초입",
    # ★ 12-29 대장 "시간 한정을 두면 에이치브이엠 같은 종목을 놓친다"(10:10~11:00 +3%→+10%) → '지금' 판(5분마다 ~15:20, 굴러가는 창)
    "stair_now": "① 계단식(최근 60분)",
    "sector_now": "② 섹터 연동(지금)",
    "turn_now": "③ 거래 폭발(최근 30분)",
    "high_now": "④ 눌림 돌파(언제든)",
}
NOW_KINDS = ("stair_now", "sector_now", "turn_now", "high_now")
NOW_END = "15:20"


# ============================================================
# DB
# ============================================================
def conn(db: str = None) -> sqlite3.Connection:
    c = sqlite3.connect(db or DB, timeout=30)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript("""
        CREATE TABLE IF NOT EXISTS snap (date TEXT, ts TEXT, code TEXT, name TEXT, price REAL, flu REAL, qty INTEGER,
                                         cntr REAL, sel_req INTEGER, buy_req INTEGER, stex TEXT);
        CREATE INDEX IF NOT EXISTS idx_snap_d ON snap(date, code, ts);
        CREATE TABLE IF NOT EXISTS surge (date TEXT, ts TEXT, code TEXT, name TEXT, price REAL, flu REAL,
                                          sdnin_rt REAL, now_qty INTEGER, prev_qty INTEGER);
        CREATE INDEX IF NOT EXISTS idx_surge_d ON surge(date, ts);
        CREATE TABLE IF NOT EXISTS inv (date TEXT, ts TEXT, kind TEXT, code TEXT, name TEXT, net INTEGER);
        CREATE INDEX IF NOT EXISTS idx_inv_d ON inv(date, ts);
        CREATE TABLE IF NOT EXISTS cards (date TEXT, kind TEXT, at TEXT, payload TEXT, PRIMARY KEY (date, kind, at));
        CREATE TABLE IF NOT EXISTS snap_kw (date TEXT, ts TEXT, code TEXT, name TEXT, price REAL, flu REAL, qty INTEGER,
                                            cntr REAL, sel_req INTEGER, buy_req INTEGER);
        CREATE TABLE IF NOT EXISTS cards_extra (date TEXT, kind TEXT, at TEXT, payload TEXT, PRIMARY KEY (date, kind, at));
    """)
    return c


def _num(v) -> float:
    try:
        return float(str(v).replace(",", "").replace("+", "") or 0)
    except ValueError:
        return 0.0


def T(day: str, hhmm: str) -> str:
    """★ 12-30 'HH:MM'을 그날 장 시각에 맞게 민 값(core/market_hours — 수능일·새해 첫 거래일 10:00 개장 등).
    12시 전 시각은 개장 지연, 12시 뒤는 마감 지연 적용. 평소엔 그대로."""
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(_BASE, "core"))
        import market_hours
        v = market_hours.shifted(hhmm.replace(":", ""), day)
        return f"{v[:2]}:{v[2:]}"
    except Exception:
        return hhmm


def code6(raw: str) -> str:
    """키움 통합·NXT 코드 '005930_AL'·'229640_NX' → '005930'."""
    return (raw or "").split("_")[0].lstrip("A")


# ============================================================
# 모집단
# ============================================================
def load_mcap(db: str = None, min_eok: float = MIN_MCAP) -> dict:
    """{코드: 시총(억)} 최근 주 min_eok억↑ — ETF·스팩은 이 표에 없음."""
    try:
        c = sqlite3.connect(f"file:{db or MCAP_DB}?mode=ro", uri=True, timeout=10)
        w = c.execute("SELECT MAX(week) FROM mcap").fetchone()[0]
        out = {r[0]: float(r[1]) for r in c.execute("SELECT code, mcap_eok FROM mcap WHERE week=? AND mcap_eok>=?",
                                                     (w, min_eok))} if w else {}
        c.close()
        return out
    except sqlite3.Error:
        return {}


def eligible(code: str, name: str, flu: float, mcap: dict) -> bool:
    return code in mcap and flu <= MAX_FLU and "스팩" not in (name or "")


# ============================================================
# 키움 수집 (같은 프로세스의 KiwoomAPI — 토큰 공유)
# ============================================================
def _call(kw, api: str, body: dict, next_key=None, with_next=False):
    """★ 12-29 아라 #42: '허용된 요청 개수 초과'(1700)면 1초 쉬고 한 번 더 — 피크 분에 한 회차 조용히 빠지지 않게."""
    for i in range(2):
        out = kw._post("rkinfo", api, body, next_key=next_key, with_next=with_next)
        res = out[0] if with_next else out
        msg = str((res or {}).get("return_msg", ""))
        if (res or {}).get("return_code") in (0, None) or ("1700" not in msg and "허용" not in msg) or i:
            return out
        time.sleep(1.0)
    return out


def fetch_rise(kw, stex: str = "3", pages: int = 3) -> list:
    """ka10027 전일대비 등락률 상위(관리종목 제외) → [{code,name,price,flu,qty,cntr,sel_req,buy_req}]."""
    body = {"mrkt_tp": "000", "sort_tp": "1", "trde_qty_cnd": "0000", "stk_cnd": "1", "crd_cnd": "0",
            "updown_incls": "1", "pric_cnd": "0", "trde_prica_cnd": "0", "stex_tp": stex}
    out, nk = [], None
    for _ in range(pages):
        res, nk = _call(kw, "ka10027", body, next_key=nk, with_next=True)
        for r in (res or {}).get("pred_pre_flu_rt_upper") or []:
            out.append({"code": code6(r.get("stk_cd")), "name": (r.get("stk_nm") or "").strip(),
                        "price": abs(_num(r.get("cur_prc"))), "flu": _num(r.get("flu_rt")),
                        "qty": int(_num(r.get("now_trde_qty"))), "cntr": _num(r.get("cntr_str")),
                        "sel_req": int(_num(r.get("sel_req"))), "buy_req": int(_num(r.get("buy_req")))})
        if not nk:
            break
        time.sleep(0.25)
    return out


def fetch_rise_ls(ls, exch: str = "U", pages: int = 12) -> list:
    """★ 12-29 1단계 LS 이전: t1441 등락률 상위(50개씩 × 12 = 600, U 통합 · N 프리장 NXT) — 키움 ka10027 대신.
    LS t1441엔 체결강도·총잔량이 없음(잔량은 1호가만) → 그 둘은 카드에 뜬 종목만 t8407로(enrich)."""
    out, seen = [], set()
    for r in ls.rise_top(exch, pages):              # ★ 12-30 실측: 16장을 25초에 걸쳐 받는 사이 순위가 움직여 일부 겹침·건너뜀
        code = (r.get("shcode") or "").strip()      #   (11:00 800줄 중 778종목) → 겹친 건 첫 것만 · 건너뛴 종목은 카드가 앞 분 값을 씀
        if not code or code in seen:
            continue
        seen.add(code)
        out.append({"code": code, "name": (r.get("hname") or "").strip(), "price": abs(_num(r.get("price"))),
                    "flu": _num(r.get("diff")), "qty": int(_num(r.get("volume"))), "cntr": None, "sel_req": None, "buy_req": None})
    return out


def ls_quotes(ls, codes: list) -> dict:
    """t8407 복수시세(50개씩) → {코드: {sel_req: 총매도잔량, buy_req: 총매수잔량, cntr: 체결강도}}."""
    out, codes = {}, [c for c in dict.fromkeys(codes) if c]
    for i in range(0, len(codes), 50):
        part = codes[i:i + 50]
        j, _nk = ls.tr("/stock/market-data", "t8407", {"t8407InBlock": {"nrec": len(part), "shcode": "".join(part)}})
        for r in (j or {}).get("t8407OutBlock1") or []:
            out[r.get("shcode")] = {"sel_req": int(_num(r.get("totofferrem"))), "buy_req": int(_num(r.get("totbidrem"))),
                                    "cntr": _num(r.get("chdegree"))}
    return out


LS_THEME_DB = os.path.join(_BASE, "intelligence", "ls_theme.db")


def ls_theme_collect(ls, ts: str, with_members: bool, db: str = None) -> tuple:
    """★ 12-30 LS 이전 2단계 '병행 수집'(바꾸진 않음) — 섹터 수집기(키움 ka90001·ka90002 1분마다)와 같이 받아 1~2주 대조.
    1분마다 t1533(테마 264개 평균 등락·상승 비율·거래 증가) 1번 · 10분마다 상위 10 테마 t1537(구성종목 시세·시총) 10번.
    → ls_theme.db theme_flow / theme_member. 반환 (테마 줄 수, 구성 줄 수)."""
    c = sqlite3.connect(db or LS_THEME_DB, timeout=30)
    c.executescript("""
        CREATE TABLE IF NOT EXISTS theme_flow (ts TEXT, tmcode TEXT, tmname TEXT, avgdiff REAL, uprate REAL, upcnt INTEGER,
                                               totcnt INTEGER, diff_vol REAL, chgdiff REAL);
        CREATE INDEX IF NOT EXISTS idx_tf_ts ON theme_flow(ts);
        CREATE TABLE IF NOT EXISTS theme_member (ts TEXT, tmcode TEXT, tmname TEXT, shcode TEXT, hname TEXT, price REAL,
                                                 diff REAL, volume INTEGER, value REAL, marketcap REAL);
        CREATE INDEX IF NOT EXISTS idx_tm_ts ON theme_member(ts);
    """)
    try:
        j, _ = ls.tr("/stock/sector", "t1533", {"t1533InBlock": {"gubun": "1", "chgdate": 1}})
        th = (j or {}).get("t1533OutBlock1") or []
        c.executemany("INSERT INTO theme_flow VALUES (?,?,?,?,?,?,?,?,?)",
                      [(ts, t.get("tmcode"), t.get("tmname"), _num(t.get("avgdiff")), _num(t.get("uprate")), int(_num(t.get("upcnt"))),
                        int(_num(t.get("totcnt"))), _num(t.get("diff_vol")), _num(t.get("chgdiff"))) for t in th])
        nm = 0
        if with_members:
            for t in sorted(th, key=lambda x: -_num(x.get("avgdiff")))[:10]:
                k, _ = ls.tr("/stock/sector", "t1537", {"t1537InBlock": {"tmcode": t.get("tmcode")}})
                rows = (k or {}).get("t1537OutBlock1") or []
                c.executemany("INSERT INTO theme_member VALUES (?,?,?,?,?,?,?,?,?,?)",
                              [(ts, t.get("tmcode"), t.get("tmname"), r.get("shcode"), r.get("hname"), _num(r.get("price")),
                                _num(r.get("diff")), int(_num(r.get("volume"))), _num(r.get("value")), _num(r.get("marketcap")))
                               for r in rows if r.get("shcode")])
                nm += len(rows)
        c.commit()
        return len(th), nm
    finally:
        c.close()


def fetch_surge(kw, minutes: int = 10) -> list:
    """ka10023 거래량 급증(최근 N분) → [{code,name,price,flu,sdnin_rt,now_qty,prev_qty}]."""
    res = _call(kw, "ka10023", {"mrkt_tp": "000", "sort_tp": "2", "tm_tp": "1", "trde_qty_tp": "5",
                                         "tm": str(minutes), "stk_cnd": "1", "pric_tp": "0", "stex_tp": "3"})
    return [{"code": code6(r.get("stk_cd")), "name": (r.get("stk_nm") or "").strip(), "price": abs(_num(r.get("cur_prc"))),
             "flu": _num(r.get("flu_rt")), "sdnin_rt": _num(r.get("sdnin_rt")), "now_qty": int(_num(r.get("now_trde_qty"))),
             "prev_qty": int(_num(r.get("prev_trde_qty")))} for r in (res or {}).get("trde_qty_sdnin") or []]


def fetch_inv(kw, orgn: str) -> list:
    """ka10065 장중 투자자별 순매수 상위(orgn 9000 외국인 · 9999 기관계) → [(code, name, 순매수 수량)]."""
    res = _call(kw, "ka10065", {"trde_tp": "1", "mrkt_tp": "000", "orgn_tp": orgn})
    return [(code6(r.get("stk_cd")), (r.get("stk_nm") or "").strip(), int(_num(r.get("netslmt"))))
            for r in (res or {}).get("opmr_invsr_trde_upper") or []]


# ============================================================
# 카드 계산 (순수 함수 — 시험 가능)
# ============================================================
def series(c, day: str, until: str = None) -> dict:
    """{코드: [(ts, price, qty, flu)]} 그날 스냅샷 시간순."""
    q = "SELECT code, ts, price, qty, flu FROM snap WHERE date=?" + (" AND ts<=?" if until else "") + " ORDER BY ts"
    out = {}
    for code, ts, p, qy, fl in c.execute(q, (day, until) if until else (day,)):
        out.setdefault(code, []).append((ts, p, qy, fl))
    return out


def latest(c, day: str, until: str = None) -> dict:
    """{코드: {name, price, flu, qty, cntr, sel_req, buy_req, ts}} — 그 시각까지 마지막 스냅샷."""
    q = ("SELECT code, name, price, flu, qty, cntr, sel_req, buy_req, MAX(ts) FROM snap WHERE date=?"
         + (" AND ts<=?" if until else "") + " GROUP BY code")
    return {r[0]: {"name": r[1], "price": r[2], "flu": r[3], "qty": r[4], "cntr": r[5], "sel_req": r[6],
                   "buy_req": r[7], "ts": r[8]} for r in c.execute(q, (day, until) if until else (day,))}


def stair_metrics(pts: list) -> dict:
    """pts [(ts, price, ...)] → 되밀림(고점 대비 최대 %) · 계단(세 토막 저점·고점이 높아진 횟수 0~4) · 지금 고점 근처."""
    ps = [p for _, p, *_ in pts if p > 0]
    if len(ps) < 6:
        return {}
    hi, mdd = 0.0, 0.0
    for p in ps:
        hi = max(hi, p)
        mdd = max(mdd, (hi - p) / hi * 100)
    n = len(ps) // 3
    ch = [ps[:n], ps[n:2 * n], ps[2 * n:]]
    lows, highs = [min(x) for x in ch], [max(x) for x in ch]
    steps = sum([lows[0] < lows[1], lows[1] < lows[2], highs[0] < highs[1], highs[1] < highs[2]])
    return {"mdd": round(mdd, 2), "steps": steps, "near": ps[-1] >= max(ps) * 0.98, "first": ps[0], "n": len(ps)}


def card_stair(c, day: str, mcap: dict, until: str = "09:30") -> list:
    last, out = latest(c, day, f"{day} {until}:59"), []
    ser = series(c, day, f"{day} {until}:59")
    for code, L in last.items():
        if L["flu"] < 5 or not eligible(code, L["name"], L["flu"], mcap):
            continue
        m = stair_metrics(ser.get(code, []))
        if not m or m["steps"] < 3 or m["mdd"] > 3.0 or not m["near"]:
            continue
        pre = any(ts[11:16] < T(day, "09:00") for ts, *_ in ser.get(code, []))
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "mdd": m["mdd"],
                    "steps": m["steps"], "pre": pre,
                    "score": m["steps"] * 2 - m["mdd"] + min(L["flu"], 20) * 0.2 + (1 if pre else 0)})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def _today_event_words(day: str) -> list:
    try:
        c = sqlite3.connect(f"file:{MW_DB}?mode=ro", uri=True, timeout=5)
        rows = [r[0] or "" for r in c.execute("SELECT title || ' ' || COALESCE(sectors,'') FROM events WHERE date=?", (day,))]
        c.close()
        return rows
    except sqlite3.Error:
        return []


def _news_codes(day: str, since: str = None) -> dict:
    """{코드: (종류, 시각, 제목)} 오늘 뉴스(feature_news)·공시(kind_disclosure) — since(HH:MM) 뒤만."""
    out = {}
    try:
        c = sqlite3.connect(f"file:{DISC_DB}?mode=ro", uri=True, timeout=5)
        for code, tm, title in c.execute("SELECT code, time, title FROM disc WHERE date=? ORDER BY time", (day,)):
            if code and (not since or (tm or "") >= since):
                out[code] = ("📢 공시", tm, title)
        c.close()
    except sqlite3.Error:
        pass
    try:
        c = sqlite3.connect(f"file:{NEWS_DB}?mode=ro", uri=True, timeout=5)
        for code, ts, title in c.execute("SELECT code, pub_ts, title FROM news WHERE pub_ts LIKE ? ORDER BY pub_ts",
                                         (day + "%",)):
            tm = (ts or "")[11:16]
            if code and code not in out and (not since or tm >= since):
                out[code] = ("📰 뉴스", tm, title)
        c.close()
    except sqlite3.Error:
        pass
    return out


def lina_theme_members(themes: list) -> dict:
    """리나 테마 DB 테마 이름 → {코드: 테마}."""
    out = {}
    if not themes:
        return out
    try:
        c = sqlite3.connect(f"file:{THEME_DB}?mode=ro", uri=True, timeout=5)
        for th in themes:
            for (sn,) in c.execute("SELECT stock_name FROM kr_theme_stocks WHERE theme_name=?", (th,)):
                m = re.search(r"(\d{6})\s*$", sn or "")
                if m:
                    out.setdefault(m.group(1), th)
        c.close()
    except sqlite3.Error:
        pass
    return out


def card_sector(c, day: str, mcap: dict, hot: dict, event_members: dict, until: str = "09:30",
                words: list = None, news: dict = None, streak: dict = None) -> list:
    """hot {코드: (키움 테마 이름, 순위)} · event_members {코드: 아침 방송 조명 테마}."""
    last, out = latest(c, day, f"{day} {until}:59"), []
    words = words if words is not None else _today_event_words(day)
    news = news if news is not None else _news_codes(day)
    for code, L in last.items():
        if L["flu"] < 5 or not eligible(code, L["name"], L["flu"], mcap):
            continue
        th, rank = hot.get(code, (None, 99))
        ev = event_members.get(code)
        if not th and not ev:
            continue
        tags = []
        if ev:
            k = (streak or {}).get(ev, 1)
            tags.append(f"🎙️ {ev}" + (f" 방송 {k}일째" if k >= 2 else ""))
        if any(L["name"] and L["name"] in w for w in words):
            tags.append("📅 달력")
        if code in news:
            tags.append(news[code][0])
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "theme": th or ev,
                    "rank": rank if th else None, "tags": tags,
                    "score": L["flu"] + (3 if ev else 0) + (2 * min(((streak or {}).get(ev, 1) - 1), 3) if ev else 0) + 2 * len([t for t in tags if t[0] in "📅📰📢"]) + (10 - min(rank, 10)) * 0.3})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def _qty_at(pts: list, ts: str):
    q = None
    for t, _p, qy, _f in pts:
        if t <= ts:
            q = qy
        else:
            break
    return q


def _minus(day: str, hhmm: str, minutes: int) -> str:
    t = datetime.datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M") - datetime.timedelta(minutes=minutes)
    return t.strftime("%Y-%m-%d %H:%M")


def card_turn(c, day: str, mcap: dict, until: str = "09:30") -> list:
    end = f"{day} {until}:59"
    last, ser, out = latest(c, day, end), series(c, day, end), []
    t10 = _minus(day, until, 10) + ":59"
    for code, L in last.items():
        if L["flu"] < 5 or not eligible(code, L["name"], L["flu"], mcap):
            continue
        pts = [x for x in ser.get(code, []) if x[0][11:16] >= T(day, "09:00")]
        if len(pts) < 5:
            continue
        q_now, q_10, q_0 = pts[-1][2], _qty_at(pts, t10), pts[0][2]
        if not q_10 or q_now <= q_10:
            continue
        mins = max((datetime.datetime.strptime(pts[-1][0][:16], "%Y-%m-%d %H:%M")
                    - datetime.datetime.strptime(pts[0][0][:16], "%Y-%m-%d %H:%M")).seconds / 60, 10)
        v10 = q_now - q_10
        avg10 = (q_now - q_0) / mins * 10 if q_now > q_0 else 0
        act = v10 / avg10 if avg10 else 0
        if act < 1.2:                       # 최근 10분이 평균 10분보다 20%↑ 활발
            continue
        value = L["price"] * q_now / 1e8
        turn = value / mcap[code] * 100
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "turn": round(turn, 1),
                    "value": round(value), "act": round(act, 1), "score": turn * act})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


HIGH_SLOTS = {"11:00": "09:30", "13:00": "11:00", "14:00": "13:00"}   # 회차 → 이 회차가 맡는 돌파 구간 시작
PULLBACK = 3.0          # 아침 고점 대비 이만큼(%) 눌려야 '눌림'
HIGH_VR = 1.2           # 돌파 구간 분당 거래 ÷ 눌림 구간 분당 거래


def _mins_between(a: str, b: str) -> float:
    f = "%Y-%m-%d %H:%M"
    return (datetime.datetime.strptime(b[:16], f) - datetime.datetime.strptime(a[:16], f)).seconds / 60


def card_high(c, day: str, mcap: dict, at: str) -> list:
    """★ 12-29 대장 정정(첫날 11시 전): "아침에 5%↑ 상승(09:30 전) → 눌렸다가(09:30 포함) → 이후 그걸 돌파하는 종목".
    (처음 만든 건 '꾸준히 오르다 고가 또 넘기' = ① 계단식과 같은 결이었음)
      아침 고점 = 09:00~09:30 최고가, 그때 등락 +5%↑ · 눌림 = 고점 뒤 고점 대비 3%↑ 빠짐(그전에 고점을 넘으면 계단식이라 뺌)
      · 돌파 = 눌림 뒤 아침 고점을 처음 넘은 시각이 이 회차 구간(11시 = 09:30~11:00, 13시 = 11:00~13:00, 14시 = 13:00~14:00)
      · 지금도 아침 고점 99% 위 · 거래 = 돌파 구간(바닥→지금) 분당 거래 ÷ 눌림 구간(고점→바닥) 분당 거래 ≥1.2(눌릴 땐 줄고 뚫을 땐 붙음)."""
    since = {T(day, k): T(day, v) for k, v in HIGH_SLOTS.items()}.get(at, T(day, "09:30"))
    end = f"{day} {at}:59"
    ser, last, out = series(c, day, end), latest(c, day, end), []
    for code, pts in ser.items():
        L = last.get(code)
        if not L or not eligible(code, L["name"], L["flu"], mcap):
            continue
        pts = [x for x in pts if x[0][11:16] >= T(day, "09:00")]
        am = [x for x in pts if x[0][11:16] <= T(day, "09:30")]
        if len(am) < 5:
            continue
        hi = max(am, key=lambda x: x[1])
        if hi[3] < 5:
            continue
        low, brk = None, None
        for x in (x for x in pts if x[0] > hi[0]):
            if x[1] > hi[1]:
                if low and (hi[1] - low[1]) / hi[1] * 100 >= PULLBACK:
                    brk = x
                break                                   # 눌림 없이 넘으면 계단식 → 아님
            if low is None or x[1] < low[1]:
                low = x
        if not brk or not (since < brk[0][11:16] <= at) or L["price"] < hi[1] * 0.99:
            continue
        m_dn, m_up = _mins_between(hi[0], low[0]), _mins_between(low[0], L["ts"])
        if m_dn <= 0 or m_up <= 0:
            continue
        v_dn, v_up = (low[2] - hi[2]) / m_dn, (L["qty"] - low[2]) / m_up
        vr = v_up / v_dn if v_dn > 0 else 0
        if vr < HIGH_VR:
            continue
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"],
                    "hi_t": hi[0][11:16], "hi_flu": hi[3], "dip": round((hi[1] - low[1]) / hi[1] * 100, 1),
                    "low_t": low[0][11:16], "brk_t": brk[0][11:16], "vr": round(vr, 1), "score": vr})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def card_high_stair(c, day: str, mcap: dict, at: str) -> list:
    """★ 12-29 첫 ④(대장 "계단식 돌파 유형") — 화면엔 안 씀, cards_extra에 기록만(새 ④ 눌림 돌파와 비교용). 09:30에 +3%↑였던 종목이 최근 10분 고가를 새로 쓰고 거래량 1.5배."""
    base = latest(c, day, f"{day} {T(day, '09:30')}:59")
    end = f"{day} {at}:59"
    t10 = _minus(day, at, 10) + ":59"
    ser, last, out = series(c, day, end), latest(c, day, end), []
    for code, B in base.items():
        L = last.get(code)
        if not L or B["flu"] < 3 or not eligible(code, L["name"], L["flu"], mcap):
            continue
        pts = [x for x in ser.get(code, []) if x[0][11:16] >= T(day, "09:00")]
        before = [x for x in pts if x[0] <= t10]
        recent = [x for x in pts if x[0] > t10]
        if len(before) < 5 or not recent:
            continue
        hb = max(x[1] for x in before)
        if max(x[1] for x in recent) <= hb or L["price"] < hb:
            continue
        q930 = _qty_at(pts, f"{day} 09:30:59") or before[0][2]
        q10 = before[-1][2]
        mins = max((datetime.datetime.strptime(t10[:16], "%Y-%m-%d %H:%M")
                    - datetime.datetime.strptime(f"{day} 09:30", "%Y-%m-%d %H:%M")).seconds / 60, 10)
        avg10 = (q10 - q930) / mins * 10 if q10 > q930 else 0
        v10 = L["qty"] - q10
        vr = v10 / avg10 if avg10 else 0
        if vr < 1.5:
            continue
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "flu930": B["flu"],
                    "vr": round(vr, 1), "hb": hb, "score": vr})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def _win(pts: list, since_ts: str) -> list:
    return [x for x in pts if x[0] >= since_ts and x[0][11:16] >= T(since_ts[:10], "09:00")]


def card_stair_now(c, day: str, mcap: dict, at: str, window: int = 60) -> list:
    """① 지금 판: 최근 60분 창에서 계단식(세 토막 저점·고점 오름 3/4↑·되밀림 3% 안·고점 근처) & 창 안에서 +3%↑ & 하루 +5%↑."""
    end, since = f"{day} {at}:59", _minus(day, at, window) + ":00"
    last, ser, out = latest(c, day, end), series(c, day, end), []
    for code, L in last.items():
        if L["flu"] < 5 or not eligible(code, L["name"], L["flu"], mcap):
            continue
        pts = _win(ser.get(code, []), since)
        m = stair_metrics(pts)
        if not m or m["steps"] < 3 or m["mdd"] > 3.0 or not m["near"] or m["n"] < window * 0.6:
            continue
        gain = (pts[-1][1] / m["first"] - 1) * 100
        if gain < 3:
            continue
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "mdd": m["mdd"],
                    "steps": m["steps"], "gain": round(gain, 1), "score": m["steps"] * 2 - m["mdd"] + min(gain, 15) * 0.4})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def card_turn_now(c, day: str, mcap: dict, at: str, window: int = 30) -> list:
    """③ 지금 판: 최근 30분 거래대금 ÷ 시총(회전율) 큰 순 · 최근 10분이 오늘 평균 10분보다 1.2배↑ · 하루 +5%↑."""
    end = f"{day} {at}:59"
    last, ser, out = latest(c, day, end), series(c, day, end), []
    t10, t30 = _minus(day, at, 10) + ":59", _minus(day, at, window) + ":59"
    for code, L in last.items():
        if L["flu"] < 5 or not eligible(code, L["name"], L["flu"], mcap):
            continue
        pts = [x for x in ser.get(code, []) if x[0][11:16] >= T(day, "09:00")]
        if len(pts) < 10:
            continue
        q_now, q_10, q_30, q_0 = pts[-1][2], _qty_at(pts, t10), _qty_at(pts, t30), pts[0][2]
        if not q_10 or not q_30 or q_now <= q_10:
            continue
        mins = max(_mins_between(pts[0][0], pts[-1][0]), 10)
        avg10 = (q_now - q_0) / mins * 10 if q_now > q_0 else 0
        act = (q_now - q_10) / avg10 if avg10 else 0
        if act < 1.2:
            continue
        v30 = L["price"] * (q_now - q_30) / 1e8
        turn = v30 / mcap[code] * 100
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "turn": round(turn, 2),
                    "value": round(v30), "act": round(act, 1), "score": turn * act})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def card_high_now(c, day: str, mcap: dict, at: str, recent: int = 10) -> list:
    """④ 지금 판(시각 제한 없음): 최근 10분 전까지의 당일 고점(언제든) → 그 뒤 3%↑ 눌림 → 최근 10분 안에 그 고점 재돌파 & 거래 붙음."""
    end, cut = f"{day} {at}:59", _minus(day, at, recent) + ":59"
    last, ser, out = latest(c, day, end), series(c, day, end), []
    for code, L in last.items():
        if L["flu"] < 5 or not eligible(code, L["name"], L["flu"], mcap):
            continue
        pts = [x for x in ser.get(code, []) if x[0][11:16] >= T(day, "09:00")]
        before = [x for x in pts if x[0] <= cut]
        if len(before) < 10:
            continue
        hi = max(before, key=lambda x: x[1])
        after = [x for x in before if x[0] > hi[0]]
        if not after:
            continue
        low = min(after, key=lambda x: x[1])
        dip = (hi[1] - low[1]) / hi[1] * 100
        rec = [x for x in pts if x[0] > cut]
        if dip < PULLBACK or not rec or max(x[1] for x in rec) <= hi[1] or L["price"] < hi[1] * 0.99:
            continue
        brk = next(x for x in rec if x[1] > hi[1])
        m_dn, m_up = _mins_between(hi[0], low[0]), _mins_between(low[0], L["ts"])
        if m_dn <= 0 or m_up <= 0:
            continue
        v_dn, v_up = (low[2] - hi[2]) / m_dn, (L["qty"] - low[2]) / m_up
        vr = v_up / v_dn if v_dn > 0 else 0
        if vr < HIGH_VR:
            continue
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "hi_t": hi[0][11:16],
                    "hi_flu": hi[3], "dip": round(dip, 1), "low_t": low[0][11:16], "brk_t": brk[0][11:16],
                    "vr": round(vr, 1), "score": vr})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def card_inv(c, day: str, mcap: dict, ts: str) -> list:
    """ts 회차 외인(9000)·기관(9999) 둘 다 순매수 & '직전 갱신'보다 늘었고 +2~+7%.
    ★ 12-29 첫날 고침: 키움 장중 잠정은 정해진 시각에만 바뀜(외인 09:30·11:20·13:20·14:30 / 기관 10:00·11:20·13:20·14:30 쯤)
      → 10분 전 회차와 비교하면 대부분 '그대로'라 다 빠졌음 → 종목마다 **값이 마지막으로 바뀌기 직전 값**과 비교."""
    rounds = [r[0] for r in c.execute("SELECT DISTINCT ts FROM inv WHERE date=? AND ts<=? ORDER BY ts", (day, ts))]
    if not rounds:
        return []
    now = rounds[-1]
    hist = {}
    for t, kind, code, net in c.execute("SELECT ts, kind, code, net FROM inv WHERE date=? AND ts<=? ORDER BY ts", (day, ts)):
        h = hist.setdefault((kind, code), [])
        if not h or h[-1][1] != net:
            h.append((t, net))                      # 바뀐 값만 남김

    def inc(kind, code):
        h = hist.get((kind, code)) or []
        if not h:
            return None, None, None
        if h[-1][0] > now:
            return None, None, None
        prev = h[-2][1] if len(h) > 1 else 0
        return h[-1][1], h[-1][1] - prev, h[-1][0][11:16]
    cur = {k: {r[0] for r in c.execute("SELECT code FROM inv WHERE date=? AND ts=? AND kind=?", (day, now, k))}
           for k in ("frgn", "orgn")}
    last, out = latest(c, day, ts + ":59"), []
    for code in cur["frgn"] & cur["orgn"]:
        L = last.get(code)
        if not L or not (2 <= L["flu"] <= 7) or not eligible(code, L["name"], L["flu"], mcap):
            continue
        fn, df, ft = inc("frgn", code)
        on, do, ot = inc("orgn", code)
        if not fn or not on or fn <= 0 or on <= 0 or (df <= 0 and do <= 0):
            continue
        amt = (max(df, 0) + max(do, 0)) * L["price"] / 1e8
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"],
                    "frgn_eok": round(fn * L["price"] / 1e8, 1), "orgn_eok": round(on * L["price"] / 1e8, 1),
                    "inc_eok": round(amt, 1), "upd": max(ft or "", ot or ""), "score": amt})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


def activity10(c, day: str, at: str) -> dict:
    """{코드: 최근 10분 거래량 ÷ 오늘(09:00~) 평균 10분 거래량} — 1분 스냅샷으로(키움 ka10023 대신)."""
    end, t10 = f"{day} {at}:59", _minus(day, at, 10) + ":59"
    out = {}
    for code, pts in series(c, day, end).items():
        pts = [x for x in pts if x[0][11:16] >= T(day, "09:00")]
        if len(pts) < 12:
            continue
        q10 = _qty_at(pts, t10)
        mins = max(_mins_between(pts[0][0], pts[-1][0]), 10)
        avg10 = (pts[-1][2] - pts[0][2]) / mins * 10 if pts[-1][2] > pts[0][2] else 0
        if q10 and avg10 > 0:
            out[code] = (pts[-1][2] - q10) / avg10
    return out


def card_news(c, day: str, mcap: dict, at: str, news: dict = None) -> list:
    """공시 15분·뉴스 30분 안 + 지금 +2~+5% + 최근 10분 거래량 급증(ka10023 목록)."""
    since_disc, since_news = _minus(day, at, 15)[11:], _minus(day, at, 30)[11:]
    news = news if news is not None else _news_codes(day)
    srow = c.execute("SELECT MAX(ts) FROM surge WHERE date=? AND ts<=? AND ts>=?",
                     (day, f"{day} {at}:59", _minus(day, at, 3))).fetchone()[0]
    surge = {r[0]: r[1] for r in c.execute("SELECT code, sdnin_rt FROM surge WHERE date=? AND ts=?", (day, srow))} if srow else {}
    if not surge:                                   # ★ 12-29 LS 이전(키움 ka10023 안 부름) — 1분 스냅샷으로 10분 거래 활발
        surge = {k: v * 100 for k, v in activity10(c, day, at).items() if v >= 1.5}
    last, out = latest(c, day, f"{day} {at}:59"), []
    for code, (kind, tm, title) in news.items():
        if (kind == "📢 공시" and tm < since_disc) or (kind != "📢 공시" and tm < since_news):
            continue
        L = last.get(code)
        if not L or not (2 <= L["flu"] <= 5) or code not in surge or not eligible(code, L["name"], L["flu"], mcap):
            continue
        out.append({"code": code, "name": L["name"], "flu": L["flu"], "price": L["price"], "kind": kind, "tm": tm,
                    "title": (title or "")[:60], "surge": round(surge[code]), "score": surge[code]})
    return sorted(out, key=lambda x: -x["score"])[:TOP]


_LS = {"api": None}      # 스레드가 LSApi를 넣어 둠(없으면 키움 스냅샷 잔량만)


def enrich(c, day: str, at: str, rows: list) -> list:
    """★ 대장 진입 기준(매도잔량 ÷ 매수잔량 2.5배↑, 3배 이상적) — 카드 줄마다 잔량비·체결강도(그 시각 스냅샷)."""
    if not rows:
        return rows
    last = latest(c, day, f"{day} {at}:59")
    need = [r.get("code") for r in rows if (last.get(r.get("code")) or {}).get("buy_req") is None]
    if need and _LS["api"] is not None:
        try:
            q = ls_quotes(_LS["api"], need)
            for code, v in q.items():
                last[code] = {**(last.get(code) or {}), **v}
        except Exception:
            pass
    for r in rows:
        L = last.get(r.get("code")) or {}
        b = L.get("buy_req") or 0
        r["jr"] = round((L.get("sel_req") or 0) / b, 1) if b > 0 else None
        r["cntr"] = L.get("cntr")
    return rows


def save_card(c, day: str, kind: str, at: str, rows: list, extra: dict = None) -> None:
    rows = enrich(c, day, at, rows)
    c.execute("INSERT OR REPLACE INTO cards VALUES (?,?,?,?)",
              (day, kind, at, json.dumps({"rows": rows, **(extra or {})}, ensure_ascii=False)))
    c.commit()


def load_cards(day: str = None, db: str = None) -> dict:
    """화면용: 그날(없으면 마지막 날) 카드별 최신 결과 + ④는 11·13·14시 따로 + 겹침 ⭐."""
    try:
        c = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return {"date": None, "cards": {}}
    try:
        day = day or (c.execute("SELECT MAX(date) FROM cards").fetchone() or [None])[0]
        if not day:
            return {"date": None, "cards": {}}
        cards = {}
        for kind, at, payload in c.execute("SELECT kind, at, payload FROM cards WHERE date=? ORDER BY at", (day,)):
            d = json.loads(payload)
            if kind == "high":
                cards.setdefault("high", {"slots": {}})["slots"][at] = d.get("rows", [])
            else:
                cards[kind] = {"at": at, **d}
        def stars(kinds):
            hits = {}
            for kind in kinds:
                d = cards.get(kind)
                if not d:
                    continue
                rows = [r for s in d["slots"].values() for r in s] if kind == "high" else d.get("rows", [])
                for r in rows:
                    hits.setdefault(r["code"], set()).add(kind)
            return {k: [KINDS[x][0] for x in sorted(v, key=list(KINDS).index)] for k, v in hits.items() if len(v) > 1}
        last = c.execute("SELECT MAX(ts) FROM snap WHERE date=?", (day,)).fetchone()[0]
        return {"date": day, "cards": cards, "star": stars(("stair", "sector", "turn", "high", "inv", "news")),
                "star_now": stars(NOW_KINDS + ("inv", "news")), "names": KINDS, "last_snap": last}
    except sqlite3.Error as e:
        return {"date": day, "cards": {}, "err": str(e)}
    finally:
        c.close()


# ============================================================
# 스레드 (섹터 수집기 안에서)
# ============================================================
class Runner:
    def __init__(self, kw, is_holiday=lambda: False, db: str = None, ls=None):
        self.kw, self.is_holiday, self.db, self.ls = kw, is_holiday, db, ls
        self.src = ""              # 마지막 스냅샷 출처(LS / 키움)
        self.done = set()          # (date, 할 일) 한 번만
        self.mcap, self.mcap_day = {}, ""
        self.last_snap = 0.0
        self.last_inv = ""
        self.hot_cache = {}

    def _mcap(self, day):
        if self.mcap_day != day or not self.mcap:
            self.mcap, self.mcap_day = load_mcap(), day
            if not self.mcap:                       # ★ 12-29 아라 #42: 비면 그날 카드가 조용히 전부 빈칸
                print("⚠️ [당일 부각] 시총 표(low_pbr_watch.mcap)를 못 읽음 — 카드가 비어 보일 수 있음")
        return self.mcap

    def snap(self, c, day, now, stex):
        """★ 12-29 1단계 LS 이전(대장 3사 역할 분담) — LS t1441 600개(통합 U · 프리장 N) 먼저, 안 되면 그 분만 키움 ka10027.
        키움 급증(ka10023)은 안 부름(⑥은 1분 스냅샷 10분 거래로) · 키움은 09:30·11:00·14:00에만 대조용(snap_kw)."""
        ts = now.strftime("%Y-%m-%d %H:%M:%S")
        rows = []
        if self.ls is not None:
            try:
                rows = fetch_rise_ls(self.ls, "N" if stex == "2" else "U", 16)   # 800개 — 강한 날 600은 +4%대에서 끊김(12-29)
                self.src = "LS"
                if not rows:                        # ★ 12-30 토큰 무효 등으로 빈 응답이면 조용히 넘어가지 말고 찍기
                    print(f"⚠️ [당일 부각] LS 빈 응답 → 이번 분은 키움 ({now:%H:%M})")
            except Exception as e:
                print(f"⚠️ [당일 부각] LS 실패 → 이번 분은 키움: {e}")
        if not rows:
            rows = fetch_rise(self.kw, stex=stex, pages=3)
            self.src = "키움"
            if stex == "3":
                time.sleep(0.25)
                sg = fetch_surge(self.kw)
                c.executemany("INSERT INTO surge VALUES (?,?,?,?,?,?,?,?,?)",
                              [(day, ts, r["code"], r["name"], r["price"], r["flu"], r["sdnin_rt"], r["now_qty"], r["prev_qty"])
                               for r in sg if r["code"]])
        hm = now.strftime("%H:%M")
        if self.src == "LS" and hm[:5] in (T(day, "09:30"), T(day, "11:00"), "14:00") and (day, "kw", hm) not in self.done:
            self.done.add((day, "kw", hm))                     # 키움 대조(하루 3번 × 3장)
            try:
                kr = fetch_rise(self.kw, stex="3", pages=3)
                c.executemany("INSERT INTO snap_kw VALUES (?,?,?,?,?,?,?,?,?,?)",
                              [(day, ts, r["code"], r["name"], r["price"], r["flu"], r["qty"], r["cntr"], r["sel_req"], r["buy_req"])
                               for r in kr if r["code"]])
            except Exception as e:
                print(f"⚠️ [당일 부각] 키움 대조 실패: {e}")
        c.executemany("INSERT INTO snap VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                      [(day, ts, r["code"], r["name"], r["price"], r["flu"], r["qty"], r["cntr"], r["sel_req"], r["buy_req"], stex)
                       for r in rows if r["code"]])
        c.commit()
        return len(rows)

    def hot_themes(self) -> dict:
        """상위 테마 10개 → {코드: (테마, 순위)} — ★ 12-29 LS t1533(264 테마 평균 등락) + t1537(구성), 안 되면 키움."""
        if self.ls is not None:
            try:
                j, _ = self.ls.tr("/stock/sector", "t1533", {"t1533InBlock": {"gubun": "1", "chgdate": 1}})
                th = sorted((j or {}).get("t1533OutBlock1") or [], key=lambda x: -_num(x.get("avgdiff")))[:10]
                hot = {}
                for i, t in enumerate(th, 1):
                    k, _ = self.ls.tr("/stock/sector", "t1537", {"t1537InBlock": {"tmcode": t.get("tmcode")}})
                    for r in (k or {}).get("t1537OutBlock1") or []:
                        if r.get("shcode"):
                            hot.setdefault(r["shcode"], (t.get("tmname", ""), i))
                if hot:
                    return hot
            except Exception as e:
                print(f"⚠️ [당일 부각] LS 테마 실패 → 키움: {e}")
        hot = {}
        for i, t in enumerate(self.kw.get_theme_top(10) or [], 1):
            cd = t.get("thema_grp_cd", t.get("thma_grp_cd", ""))
            nm = t.get("thema_nm", t.get("thema_grp_nm", ""))
            for code, _n in self.kw.get_theme_stocks(cd) or []:
                hot.setdefault(code, (nm, i))
            time.sleep(0.25)
        return hot

    def step(self, now: datetime.datetime = None) -> str:
        now = now or datetime.datetime.now()
        day, hm = now.strftime("%Y-%m-%d"), now.strftime("%H:%M")
        if now.weekday() >= 5 or self.is_holiday():
            return "쉬는 날"
        if not ("08:00" <= hm <= T(day, "15:30")) or (T(day, "08:50") < hm < T(day, "09:00")):
            return "시간 밖"
        c = conn(self.db)
        try:
            mcap = self._mcap(day)
            if time.time() - self.last_snap >= 55 and hm <= T(day, "15:20"):
                self.last_snap = time.time()
                self.snap(c, day, now, "2" if hm < T(day, "09:00") else "3")
            if hm < T(day, "09:00"):
                return "프리장 기록"
            # ★ 12-30 LS 2단계 병행 수집 — 1분마다 테마 264개, 10분마다 상위 10 구성(정규장 ~15:30, 섹터 수집기와 같은 시간)
            if self.ls is not None and hm <= T(day, "15:30") and (day, "lsth", hm) not in self.done:
                self.done.add((day, "lsth", hm))
                try:
                    ls_theme_collect(self.ls, now.strftime("%Y-%m-%d %H:%M"), with_members=hm[-1] == "0")
                except Exception as e:
                    if (day, "lsth_err") not in self.done:
                        self.done.add((day, "lsth_err"))
                        print(f"⚠️ [LS 테마 병행] {e}")
            # ⑤ 10분마다(09:20~15:20 — 12-29 대장 '시간 한정 풀기')
            slot = hm[:4] + "0"
            if T(day, "09:20") <= hm <= T(day, NOW_END) and slot != self.last_inv:
                self.last_inv = slot
                ts = f"{day} {hm}"
                for kind, orgn in (("frgn", "9000"), ("orgn", "9999")):
                    c.executemany("INSERT INTO inv VALUES (?,?,?,?,?,?)",
                                  [(day, ts, kind, cd, nm, net) for cd, nm, net in fetch_inv(self.kw, orgn) if cd])
                    time.sleep(0.25)
                c.commit()
                save_card(c, day, "inv", hm, card_inv(c, day, mcap, ts))
            # ①②③ 09:05~09:30 5분마다(진행 중) → 09:30 확정
            o930 = T(day, "09:30")                          # ★ 12-30 새해 첫 거래일(10:00 개장)엔 10:30 확정
            if T(day, "09:05") <= hm and (day, "fix930") not in self.done:
                at = hm if hm < o930 else o930              # 09:30을 놓쳤어도(재시작) 09:30까지 자료로 확정
                if (at == o930 or hm[-1] in "05") and (day, "sec", at) not in self.done:
                    self.done.add((day, "sec", at))
                    final = at == o930
                    self.hot_cache = self.hot_themes() or self.hot_cache
                    ev_themes, _why = _event_theme(day)
                    evm = lina_theme_members(ev_themes)
                    save_card(c, day, "stair", at, card_stair(c, day, mcap, at), {"final": final})
                    stk = theme_streak(day)
                    save_card(c, day, "sector", at, card_sector(c, day, mcap, self.hot_cache, evm, at, streak=stk),
                              {"final": final, "event_themes": ev_themes, "theme_streak": stk})
                    save_card(c, day, "turn", at, card_turn(c, day, mcap, at), {"final": final})
                    if final:
                        self.done.add((day, "fix930"))
            # ④ 11·13·14시
            for at in (T(day, "11:00"), T(day, "13:00"), T(day, "14:00")):
                if hm >= at and (day, "high", at) not in self.done and hm <= _minus(day, at, -20)[11:]:
                    self.done.add((day, "high", at))
                    save_card(c, day, "high", at, card_high(c, day, mcap, at))
                    rows = enrich(c, day, at, card_high_stair(c, day, mcap, at))      # 첫 ④(계단 돌파) — 기록만
                    c.execute("INSERT OR REPLACE INTO cards_extra VALUES (?,?,?,?)",
                              (day, "high_stair", at, json.dumps({"rows": rows}, ensure_ascii=False)))
                    c.commit()
            # ★ 12-29 '지금' 판 ①②③④ — 09:35~15:20 5분마다(굴러가는 창, 시각 제한 없음)
            if T(day, "09:35") <= hm <= T(day, NOW_END) and hm[-1] in "05" and (day, "now", hm) not in self.done:
                self.done.add((day, "now", hm))
                if hm[-1] == "0" or not self.hot_cache:          # 테마는 10분마다 다시(키움 11번)
                    self.hot_cache = self.hot_themes() or self.hot_cache
                save_card(c, day, "stair_now", hm, card_stair_now(c, day, mcap, hm))
                save_card(c, day, "sector_now", hm, card_sector(c, day, mcap, self.hot_cache, {}, hm))
                save_card(c, day, "turn_now", hm, card_turn_now(c, day, mcap, hm))
                save_card(c, day, "high_now", hm, card_high_now(c, day, mcap, hm))
            # ⑥ 5분마다 09:00~15:20
            if T(day, "09:00") <= hm <= T(day, NOW_END) and hm[-1] in "05" and (day, "news", hm) not in self.done:
                self.done.add((day, "news", hm))
                save_card(c, day, "news", hm, card_news(c, day, mcap, hm))
            return "장중"
        finally:
            c.close()


def theme_streak(day: str, db: str = None) -> dict:
    """★ 12-29 대장 "어제 MTN에 나온 이야기가 오늘도 비중 있게 나오면 연속성 확보 — 신경 써서 봐야" →
    {오늘 방송 조명 테마: 연속 방송일 수}(오늘 포함, 방송 없는 날(빈 줄)은 건너뜀 · 다른 테마 나온 날에서 끊김)."""
    try:
        c = sqlite3.connect(f"file:{db or MTN_DB}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT date, theme FROM event_theme WHERE date<=? ORDER BY date DESC LIMIT 30", (day,)).fetchall()
        c.close()
    except sqlite3.Error:
        return {}
    days = [(d, set(t for t in (th or "").split("|") if t)) for d, th in rows if th]
    if not days or days[0][0] != day:
        return {}
    out = {}
    for th in days[0][1]:
        n = 0
        for _d, ths in days:
            if th in ths:
                n += 1
            else:
                break
        out[th] = n
    return out


def _event_theme(day: str):
    try:
        import sys
        sys.path.insert(0, os.path.join(_BASE, "core"))
        import event_sector
        return event_sector.load_theme(day)
    except Exception:
        return [], None


def start_thread(kw, is_holiday=lambda: False) -> threading.Thread:
    """섹터 수집기가 부름 — 20초마다 step(). 예외는 찍고 계속(수집기 본업에 영향 X).
    ★ 12-29 LS 키가 있으면 순위·테마·잔량은 LS(1단계 이전), 키움은 ⑤ 장중 투자자 + 하루 3번 대조 + LS 실패한 분만."""
    ls = None
    try:
        import sys as _s
        _s.path.insert(0, os.path.join(_BASE, "core"))
        from ls_api import LSApi
        ls = LSApi()
        if not ls.enabled:
            ls = None
    except Exception as e:
        print(f"⚠️ [당일 부각] LS 연결 못 함 → 키움만: {e}")
    _LS["api"] = ls
    r = Runner(kw, is_holiday, ls=ls)

    def loop():
        print(f"⚡ [당일 부각] 스레드 시작 (08:00~15:20, 순위·테마 = {'LS' if ls else '키움'} · 장중 투자자 = 키움)")
        err_at = 0
        while True:
            try:
                r.step()
            except Exception as e:
                if time.time() - err_at > 300:
                    print(f"⚠️ [당일 부각] {e}")
                    err_at = time.time()
            time.sleep(20)

    th = threading.Thread(target=loop, name="hot_pick", daemon=True)
    th.start()
    return th


if __name__ == "__main__":
    import sys
    print(json.dumps(load_cards(sys.argv[1] if len(sys.argv) > 1 else None), ensure_ascii=False, indent=1)[:3000])
