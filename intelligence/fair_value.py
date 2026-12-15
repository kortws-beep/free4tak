"""
fair_value.py — 적정주가 3눈금 (2026-12-15, 대장·아라 설계, 누리 검토 합의)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "고평가인지 저평가인지 참고 지표" — 한 가지 공식 대신 세 가지 잣대를 나란히(3눈금):
  ① 영업이익 배수 = 장사 실력 기준: 기준 영업이익 × 업종 배수(우리 관심그룹 흑자 종목 '시총÷영업이익' 중앙값)
       · 기준 영업이익: 올해 증권사 추정 → 없으면 최근 4분기 합 → 없으면 작년 실적
       · 성장 보정: 이익 +30~+100%면 배수 ×1.2 / -20% 이하면 ×0.8 / ★ +100% 넘으면 보정 안 함(사이클 꼭지 착시 — 아라 합의)
       · 적자·지주사·증권·보험금융은 계산 안 함
  ② 약식 S-RIM = 자산 + 초과이익: BPS × (1 + (ROE − 9)/100 × 0.8 / 0.29)  ★ 네이버 ROE는 % 숫자(15) → /100 (아라 단위 정정)
  ③ 증권사 목표주가 평균(네이버, 작성일 함께) — 커버리지 없는 중소형주는 빈칸
  → 세 눈금의 현재가 대비 괴리(%) + 종합 딱지(🟢 저평가 · 🟡 적정 · 🟡 확인 · 🔴 고평가 · ⚪ 산출제외) + 주의 배지
     (⚠️ 부채 200%↑ · 📉 감익 · 🔺 이익 급증(사이클 꼭지 주의, 예: 삼성전자 2026 추정 383조 = 작년의 9배) · 🏛️ 지주사)
매일 06:30 리나가 관심그룹 + 오늘의 후보를 한 번 계산(src='am' — 아침 원본), 16:05 봇이 산 종목 중 빈 것 채움(src='eod'),
대시보드에서 처음 찾는 종목은 그 자리에서(src='now'). 저장: intelligence/fair_value.db fair_value_daily.
★ 12-15 대장 "S-RIM 괴리감이 상당히 크네": 눈금마다 타고난 기울기가 다름(첫 계산 366종목 괴리 중앙값 ① -4% · ② S-RIM -28%
  — 사실상 'PBR이 ROE에 비해 비싼가'라 성장·테마주는 늘 비싸 보임 · ③ 목표가 +52% — 증권사 낙관·시장 빠져도 목표가 그대로)
  → 딱지는 '그날 그 눈금 전체 중앙값 대비'(rel_*)로 판정, 화면엔 원래 괴리와 '평균 대비'를 같이(gauge_bias 표에 날짜별 중앙값).
참고 지표일 뿐 매매에 안 씀(봇 거름망은 기록 쌓아 12-19 평가 뒤 결정). 네이버는 지금 값만 줘서 과거 백테스트는 불가 — 오늘부터 쌓아 검증.
"""
import datetime
import json
import os
import re
import sqlite3
import statistics
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
DB = os.path.join(_HERE, "fair_value.db")
UA = {"User-Agent": "Mozilla/5.0"}
FIN_URL = "https://m.stock.naver.com/api/stock/{}/finance/{}"
INTEG_URL = "https://m.stock.naver.com/api/stock/{}/integration"

K, W = 9.0, 0.8                      # S-RIM 요구수익률 9% · 초과이익 지속계수 0.8
MULT_MIN, MULT_MAX, MULT_N = 3.0, 35.0, 5
NON_SECTOR = {"new", "isee5", "SUB"}                   # 섞인 목록 — 업종 배수에서 뺌
NO_OP = {"지주사", "증권", "방패_보험금융"}             # 연결 영업이익 착시 — 눈금① 안 함
FIN_GROUPS = {"증권", "방패_보험금융"}                  # 부채비율 배지 안 붙임
LOW = {"철강", "조선", "조선_기자재엔진", "해운", "건설_기계", "자동차_부품", "방패_통신담배", "방패_식음료", "방패_유통패션", "통신"}
BIG_MCAP = 200000                    # ★ 12-15 아라: 시총 20조(억 단위)↑·S7 대형주는 소부장 그룹 배수를 빌리지 않음
BIG_MULT = 10.0                      #   (삼성전자가 반도체_후공정테스트 14.4배를 받아 +450%로 부풀었음) → 대형주 기본 배수
HIGH = {"방산", "우주", "로봇_휴머노이드", "로봇_피지컬AI자동화", "보안", "게임", "엔터", "바이오_신약", "바이오_대형비만"}


def fallback_mult(groups: list) -> float:
    for g in groups:
        if g in HIGH:
            return 18.0
    for g in groups:
        if g in LOW:
            return 7.0
    return 10.0


def _num(v):
    try:
        s = str(v).replace(",", "").replace("배", "").replace("원", "").replace("%", "").strip()
        return float(s)
    except (TypeError, ValueError):
        return None


def mcap_eok(v):
    """'1,024조 2,680억' → 10242680(억), '1,849억' → 1849."""
    s = str(v or "").replace(",", "").replace(" ", "")
    m = re.match(r"(?:(\d+)조)?(?:(\d+)억)?", s)
    if not m or not (m.group(1) or m.group(2)):
        return None
    return int(m.group(1) or 0) * 10000 + int(m.group(2) or 0)


def srim(bps: float, roe: float):
    """약식 S-RIM 주당 적정가 — ROE는 % 숫자(15 = 15%)."""
    if not bps or bps <= 0 or roe is None or roe <= 0:
        return None
    return bps * (1 + (roe - K) / 100 * W / (1 + K / 100 - W))


def _rows(annual: dict) -> tuple:
    info = (annual or {}).get("financeInfo") or {}
    keys = [(t["key"], t.get("isConsensus") == "Y") for t in info.get("trTitleList") or []]
    rows = {r.get("title"): {k: _num((r["columns"].get(k) or {}).get("value")) for k, _ in keys}
            for r in info.get("rowList") or []}
    return keys, rows


def parse(annual: dict, quarter: dict, integ: dict) -> dict:
    """네이버 연간·분기 재무 + 종목 요약 → 계산 재료."""
    import semi_pick
    fin = semi_pick.parse_fin(annual, quarter)
    keys, rows = _rows(annual)
    act = [k for k, c in keys if not c]
    con = [k for k, c in keys if c]
    out = {}
    if fin.get("cons") and fin.get("op_this") is not None:
        out["op_base"], out["op_src"] = fin["op_this"], f"{fin.get('y_this', '')} 증권사 추정"
        out["op_yoy"] = fin.get("op_yoy")
    elif fin.get("op_ttm") is not None:
        out["op_base"], out["op_src"] = fin["op_ttm"], "최근 4분기 합"
        last = fin.get("op_last")
        out["op_yoy"] = (fin["op_ttm"] / last - 1) * 100 if last and last > 0 else None
    elif fin.get("op_last") is not None:
        out["op_base"], out["op_src"], out["op_yoy"] = fin["op_last"], f"{fin.get('y_last', '')} 실적", None
    roe = rows.get("ROE") or {}
    rc = [roe.get(k) for k in con if roe.get(k) is not None]
    if rc:
        out["roe"], out["roe_src"] = rc[0], "올해 추정"
    else:
        ra = [roe.get(k) for k in act if roe.get(k) is not None][-3:]
        if ra:
            ws = [1, 2, 3][-len(ra):]
            out["roe"], out["roe_src"] = sum(r * w for r, w in zip(ra, ws)) / sum(ws), f"최근 {len(ra)}년 가중"
    debt = [(rows.get("부채비율") or {}).get(k) for k in act]
    debt = [d for d in debt if d is not None]
    out["debt"] = debt[-1] if debt else None
    t = {x.get("code"): x.get("value") for x in (integ or {}).get("totalInfos") or []}
    out["price"] = _num(t.get("lastClosePrice"))
    out["mcap"] = mcap_eok(t.get("marketValue"))
    bps = _num(t.get("bps"))
    if not bps:
        b = [(rows.get("BPS") or {}).get(k) for k in act]
        b = [x for x in b if x]
        bps = b[-1] if b else None
    out["bps"] = bps
    ci = (integ or {}).get("consensusInfo") or {}
    out["target"] = _num(ci.get("priceTargetMean"))
    out["cons_date"] = ci.get("createDate") or ""
    out["recomm"] = _num(ci.get("recommMean"))
    out["name"] = (integ or {}).get("stockName") or ""
    return out


def use_broker_target(code: str, p: dict, day: str = None, bv_db: str = None) -> dict:
    """★ 12-15 ③ 목표가 = 한투 증권사별 최신 1건(최근 6개월) 평균 — 네이버 평균은 옛 높은 목표가가 섞임(삼성전자 46만 vs 최근 27만).
    한투 커버가 없으면 네이버 그대로."""
    try:
        import broker_view
        s = broker_view.summary(code, day, bv_db)
    except Exception:
        s = {"n": 0}
    if s.get("n"):
        p["target"], p["cons_date"], p["cons_src"] = s["avg"], s.get("latest_date", ""), f"한투 {s['n']}곳"
    elif p.get("target"):
        p["cons_src"] = "네이버"
    return p


def fetch(code: str, get=None) -> dict:
    import requests
    get = get or (lambda url: requests.get(url, headers=UA, timeout=8).json())
    return parse(get(FIN_URL.format(code, "annual")), get(FIN_URL.format(code, "quarter")), get(INTEG_URL.format(code)))


def group_multiples(parsed: dict, groups: dict) -> dict:
    """{그룹: (흑자 종목 시총÷영업이익 중앙값, 표본 수)} — 표본 5개↑, 3~35배만."""
    out = {}
    for g, members in groups.items():
        if g in NON_SECTOR or g in NO_OP:
            continue
        ms = []
        for code, _ in members:
            p = parsed.get(code) or {}
            op, mc = p.get("op_base"), p.get("mcap")
            if is_big(code, mc):                         # 대형주는 업종(소부장) 중앙값 계산에서도 뺌
                continue
            if op and op > 0 and mc:
                m = mc / op
                if MULT_MIN <= m <= MULT_MAX:
                    ms.append(m)
        if len(ms) >= MULT_N:
            out[g] = (statistics.median(ms), len(ms))
    return out


def _s7() -> set:
    try:
        import kr_heatmap
        return set(kr_heatmap.S7_CODES)
    except Exception:
        return set()


def is_big(code: str, mcap) -> bool:
    return code in _s7() or bool(mcap and mcap >= BIG_MCAP)


def multiple_for(code_groups: list, gm: dict) -> tuple:
    """(배수, 기준 설명) — 소속 업종 그룹들 배수의 중앙값, 없으면 업종 기본 배수."""
    sec = [g for g in code_groups if g not in NON_SECTOR]
    ms = [(g, gm[g][0]) for g in sec if g in gm]
    if ms:
        return statistics.median(m for _, m in ms), "·".join(g for g, _ in ms) + " 중앙값"
    return fallback_mult(sec), "업종 기본 배수"


def adj_mult(m: float, yoy) -> tuple:
    """성장 보정 — +30~+100% ×1.2 · -20%↓ ×0.8 · +100% 넘으면 보정 안 함(🔺 사이클 꼭지 주의)."""
    if yoy is None:
        return m, ""
    if yoy > 100:
        return m, "🔺"
    if yoy >= 30:
        return m * 1.2, "×1.2"
    if yoy <= -20:
        return m * 0.8, "×0.8"
    return m, ""


def grade(gaps: list) -> str:
    g = [x for x in gaps if x is not None]
    if not g:
        return "⚪ 산출제외"
    if len(g) == 1:                                       # ★ 12-15 눈금 하나뿐이면 단정 안 함(위·아래 똑같이)
        return "🟡 확인" if abs(g[0]) >= 20 else "🟡 적정"
    pos, neg = sum(1 for x in g if x >= 20), sum(1 for x in g if x <= -20)
    med = statistics.median(g)
    if pos >= 2 and neg == 0:
        return "🟢 저평가"
    if neg > len(g) / 2 or (med <= -20 and pos == 0):
        return "🔴 고평가"
    if (pos and neg) or max(g) - min(g) >= 50:
        return "🟡 확인"
    return "🟡 적정"


def evaluate(code: str, p: dict, code_groups: list, gm: dict) -> dict:
    """한 종목 계산 결과(저장할 한 줄)."""
    price, mc = p.get("price"), p.get("mcap")
    r = {"code": code, "name": p.get("name", ""), "grp": "·".join(g for g in code_groups if g not in NON_SECTOR),
         "price": price, "mkt_cap": mc, "op_base": p.get("op_base"), "op_src": p.get("op_src", ""), "op_yoy": p.get("op_yoy"),
         "bps": p.get("bps"), "roe_base": p.get("roe"), "fv_cons": p.get("target"), "cons_date": p.get("cons_date", ""),
         "recomm": p.get("recomm"), "debt_ratio": p.get("debt"), "op_mult": None, "mult_basis": "", "fv_op": None,
         "cons_src": p.get("cons_src", "")}
    flags = []
    no_op = any(g in NO_OP for g in code_groups)
    m, basis = (BIG_MULT, "대형주 기본 배수") if is_big(code, mc) else multiple_for(code_groups, gm)
    m2, how = adj_mult(m, p.get("op_yoy"))
    if not no_op and price and mc and p.get("op_base") and p["op_base"] > 0:
        r["op_mult"], r["mult_basis"] = round(m2, 2), basis + (f" {how}" if how and how != "🔺" else "")
        r["fv_op"] = price * (p["op_base"] * m2) / mc
    r["fv_srim"] = srim(p.get("bps"), p.get("roe"))
    gaps = {}
    for k in ("op", "srim", "cons"):
        fv = r.get(f"fv_{k}")
        gaps[k] = round((fv / price - 1) * 100, 1) if fv and price else None
        r[f"gap_{k}"] = gaps[k]
    vals = [v for v in gaps.values() if v is not None]
    r["gap_med"] = round(statistics.median(vals), 1) if vals else None
    r["grade"] = grade(list(gaps.values()))
    if p.get("debt") and p["debt"] > 200 and not any(g in FIN_GROUPS for g in code_groups):
        flags.append("⚠️ 부채")
    yoy = p.get("op_yoy")
    if yoy is not None and yoy > 100:
        flags.append("🔺 이익 급증")
    elif yoy is not None and yoy < -10:
        flags.append("📉 감익")
    if "지주사" in code_groups:
        flags.append("🏛️ 지주사")
    r["flags"] = " ".join(flags)
    for k in ("fv_op", "fv_srim", "fv_cons"):
        if r[k] is not None:
            r[k] = round(r[k])
    return r


COLS = ("date", "code", "name", "grp", "price", "mkt_cap", "op_base", "op_src", "op_yoy", "op_mult", "mult_basis", "fv_op",
        "bps", "roe_base", "fv_srim", "fv_cons", "cons_date", "recomm", "debt_ratio", "gap_op", "gap_srim", "gap_cons",
        "gap_med", "grade", "flags", "src", "updated_at", "rel_op", "rel_srim", "rel_cons", "cons_src")
GAUGES = ("op", "srim", "cons")


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute(f"CREATE TABLE IF NOT EXISTS fair_value_daily ({', '.join(COLS)}, PRIMARY KEY(date, code))")
    have = {r[1] for r in c.execute("PRAGMA table_info(fair_value_daily)")}
    for col in COLS:                                     # ★ 12-15 칸 추가(rel_*) — 예전 표에도 붙임
        if col not in have:
            c.execute(f"ALTER TABLE fair_value_daily ADD COLUMN {col}")
    c.execute("CREATE TABLE IF NOT EXISTS group_mult (date TEXT, grp TEXT, mult REAL, n INTEGER, PRIMARY KEY(date, grp))")
    c.execute("CREATE TABLE IF NOT EXISTS gauge_bias (date TEXT, gauge TEXT, median REAL, n INTEGER, PRIMARY KEY(date, gauge))")
    return c


def _select(c, where: str, args: list) -> list:
    return [dict(zip(COLS, r)) for r in c.execute(f"SELECT {', '.join(COLS)} FROM fair_value_daily WHERE {where}", args)]


def _save(c, day: str, rows: list, src: str):
    now = datetime.datetime.now().isoformat(timespec="seconds")
    for r in rows:
        vals = {**{k: r.get(k) for k in COLS}, "date": day, "src": src, "updated_at": now}
        # 아침 원본(am)은 덮어쓰지 않음 — 2단계 검증 때 미래 정보 섞이지 않게(아라 합의)
        c.execute(f"INSERT OR IGNORE INTO fair_value_daily ({', '.join(COLS)}) VALUES ({','.join('?' * len(COLS))})",
                  [vals[k] for k in COLS])


def apply_bias(r: dict, bias: dict) -> dict:
    """원래 괴리 → '그 눈금 전체 중앙값 대비'(rel_*) · 딱지·대표값(gap_med)은 rel로."""
    rel = {}
    for k in GAUGES:
        g = r.get(f"gap_{k}")
        rel[k] = round(g - bias.get(k, 0.0), 1) if g is not None else None
        r[f"rel_{k}"] = rel[k]
    vals = [v for v in rel.values() if v is not None]
    r["gap_med"] = round(statistics.median(vals), 1) if vals else None
    r["grade"] = grade(list(rel.values()))
    return r


def rebias(day: str, db: str = None) -> dict:
    """그날 저장된 줄들로 눈금별 중앙값을 다시 구해 rel_*·딱지를 고침 → {눈금: 중앙값}."""
    c = _conn(db)
    try:
        rows = _select(c, "date=?", [day])
        bias = {}
        for k in GAUGES:
            v = [r[f"gap_{k}"] for r in rows if r.get(f"gap_{k}") is not None]
            if len(v) >= 30:                             # 표본 적으면(온디맨드 몇 개뿐) 보정 안 함
                bias[k] = round(statistics.median(v), 1)
                c.execute("INSERT OR REPLACE INTO gauge_bias VALUES (?,?,?,?)", (day, k, bias[k], len(v)))
        for r in rows:
            apply_bias(r, bias)
            c.execute("UPDATE fair_value_daily SET rel_op=?, rel_srim=?, rel_cons=?, gap_med=?, grade=? WHERE date=? AND code=?",
                      (r["rel_op"], r["rel_srim"], r["rel_cons"], r["gap_med"], r["grade"], day, r["code"]))
        c.commit()
        return bias
    finally:
        c.close()


def _latest_bias(c) -> dict:
    d = c.execute("SELECT MAX(date) FROM gauge_bias").fetchone()[0]
    return {g: m for g, m in c.execute("SELECT gauge, median FROM gauge_bias WHERE date=?", (d,))} if d else {}


def _groups() -> dict:
    try:
        with open(os.path.join(_HERE, "kr_heatmap_groups.json"), encoding="utf-8") as f:
            return json.load(f).get("groups") or {}
    except (OSError, ValueError):
        return {}


def _membership(groups: dict) -> dict:
    mem = {}
    for g, members in groups.items():
        for code, _ in members:
            mem.setdefault(code, []).append(g)
    return mem


def _pick_codes() -> list:
    try:
        import morning_picks
        d = morning_picks.load()
    except Exception:
        return []
    out = [r.get("code") for r in (d.get("rubber") or [])]
    for k in ("semi", "counter"):
        for part in ("good", "all_good", "swap", "watch", "new"):
            out += [r.get("code") for r in ((d.get(k) or {}).get(part) or []) if isinstance(r, dict)]
    return [c for c in dict.fromkeys(out) if c]


def run_batch(day: str = None, codes: list = None, src: str = "am", get=None, db: str = None, pause: float = 0.15) -> dict:
    """관심그룹 전 종목 + 오늘의 후보 → 계산·저장. → {n, groups}"""
    day = day or datetime.date.today().isoformat()
    groups = _groups()
    mem = _membership(groups)
    # ★ 12-16 아라 안건 19-0: SK하이닉스 등 S7 대형주가 관심그룹에 없어 계산에서 빠졌음 → 대형주 8종목 기본 포함
    codes = codes or list(dict.fromkeys(list(mem) + _pick_codes() + sorted(_s7())))
    parsed = {}
    for code in codes:
        try:
            parsed[code] = use_broker_target(code, fetch(code, get), day)
        except Exception as e:
            print(f"⚠️ [적정주가] {code} 조회 실패: {e}")
        if pause:
            time.sleep(pause)
    gm = group_multiples(parsed, groups)
    c = _conn(db)
    try:
        for g, (m, n) in gm.items():
            c.execute("INSERT OR REPLACE INTO group_mult VALUES (?,?,?,?)", (day, g, round(m, 2), n))
        _save(c, day, [evaluate(code, p, mem.get(code, []), gm) for code, p in parsed.items()], src)
        c.commit()
    finally:
        c.close()
    bias = rebias(day, db)
    return {"n": len(parsed), "groups": len(gm), "bias": bias}


def _latest_gm(c) -> dict:
    d = c.execute("SELECT MAX(date) FROM group_mult").fetchone()[0]
    return {g: (m, n) for g, m, n in c.execute("SELECT grp, mult, n FROM group_mult WHERE date=?", (d,))} if d else {}


def one(code: str, day: str = None, get=None, db: str = None, src: str = "now") -> dict:
    """한 종목 — 오늘 저장된 줄이 있으면 그것, 없으면 지금 계산해 저장(업종 배수는 가장 최근 계산 것)."""
    day = day or datetime.date.today().isoformat()
    c = _conn(db)
    try:
        r = _select(c, "date=? AND code=?", [day, code])
        if r:
            return r[0]
        p = use_broker_target(code, fetch(code, get), day)
        row = apply_bias(evaluate(code, p, _membership(_groups()).get(code, []), _latest_gm(c)), _latest_bias(c))
        _save(c, day, [row], src)
        c.commit()
        return {**row, "date": day, "src": src}
    finally:
        c.close()


def many(codes: list, day: str = None, db: str = None) -> dict:
    """{code: 줄} — 저장된 것만(오늘 것, 없으면 최근 5일 안 가장 최근). 화면용·빠름."""
    day = day or datetime.date.today().isoformat()
    since = (datetime.date.fromisoformat(day) - datetime.timedelta(days=5)).isoformat()
    if not codes:
        return {}
    c = _conn(db)
    try:
        q = ",".join("?" * len(codes))
        out = {}
        for r in _select(c, f"code IN ({q}) AND date BETWEEN ? AND ? ORDER BY date", list(codes) + [since, day]):
            out[r["code"]] = r
        return out
    finally:
        c.close()


def eod_fill(day: str = None, get=None, db: str = None) -> int:
    """16:05 — 오늘 봇이 산 종목 중 아침 계산에 없던 것 채움(src='eod', 2단계 검증용).
    ★ 12-15 아라: master_trades엔 12-11 뒤 새 매수가 안 들어오고 master_positions는 매수 시각에 날짜가 없음
      → 봇마다 자기 거래 장부(trades.buy_time 'YYYY-MM-DDTHH:MM:SS', 들고 있는 것도 있음)에서."""
    day = day or datetime.date.today().isoformat()
    codes = []
    for f in ("sbot_trade_history.db", "daybot_trade_history.db"):
        try:
            m = sqlite3.connect(f"file:{os.path.join(_BASE, f)}?mode=ro", uri=True, timeout=5)
            codes += [r[0] for r in m.execute("SELECT DISTINCT code FROM trades WHERE substr(buy_time,1,10)=?", (day,))]
            m.close()
        except Exception as e:
            print(f"⚠️ [적정주가] {f} 오늘 매수 종목 조회 실패: {e}")
    codes = list(dict.fromkeys(codes))
    have = set(many(codes, day, db))
    todo = [x for x in codes if x not in have or many([x], day, db)[x]["date"] != day]
    n = 0
    for code in todo:
        try:
            one(code, day, get, db, src="eod")
            n += 1
        except Exception as e:
            print(f"⚠️ [적정주가] {code} 보충 실패: {e}")
    return n


if __name__ == "__main__":
    import sys
    sys.path.insert(0, _HERE)
    if len(sys.argv) > 2 and sys.argv[1] == "one":
        print(json.dumps(one(sys.argv[2]), ensure_ascii=False, indent=1))
    else:
        print(run_batch())
