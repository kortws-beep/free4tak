"""
broker_view.py — 증권사 눈높이 쌓기(한투 증권사별 투자의견 + 종목 추정실적) (2026-12-15, 대장 '얹혀가기')
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "갸네들(증권사)이 기업 분석해 둔 것과 우리 종목을 연계해서 우리만의 것도 가미해 객관화 — 우리는 소규모니까 얹혀가기"
  → 얹혀가기 성적표(5축: 가치·실적 흐름·시장 눈높이 변화·재료·수급)의 '증권사 쪽 재료'를 매일 쌓음. 매매엔 안 씀(데이터 수집).
  ① 증권사별 투자의견(한투 FHKST663300C0): 날짜·증권사·의견(이전 의견)·목표가 — 한 번에 최대 100줄, 날짜 구간으로 과거도 받음
     → 목표가 상향·하향 뒤 주가가 어떻게 갔나 검증 가능(과거 채우기 backfill)
  ② 종목 추정실적(한투 HHKST668300C0): 연도별(…2026.12E·2027.12E) 매출·영업이익 등 — 지금 값만 줘서 매일 찍어 둠(snapshot)
     → '올해 이익 급증이 꼭지인지, 내년이 더 큰지'(🔻 피크아웃) 판단 재료
저장: intelligence/broker_view.db (opinion · estimate). 시세 전용 키(KisAPI.for_quotes) 사용.
"""
import datetime
import json
import os
import sqlite3
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(_HERE, "broker_view.db")
OPINION_PATH = "/uapi/domestic-stock/v1/quotations/invest-opinion"
ESTIMATE_PATH = "/uapi/domestic-stock/v1/quotations/estimate-perform"


def _conn(db: str = None):
    c = sqlite3.connect(db or DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS opinion (date TEXT, code TEXT, broker TEXT, opinion TEXT, prev_opinion TEXT, "
              "target INTEGER, prev_close INTEGER, collected_at TEXT, PRIMARY KEY(date, code, broker, target))")
    c.execute("CREATE TABLE IF NOT EXISTS estimate (snap_date TEXT, code TEXT, estdate TEXT, years TEXT, out2 TEXT, out3 TEXT, "
              "op_this_e REAL, op_next_e REAL, this_label TEXT, next_label TEXT, PRIMARY KEY(snap_date, code))")
    return c


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


class Kis:
    """한투 조회 두 가지(시세 전용 키). 시험 땐 get을 바꿔 끼움."""
    def __init__(self, get=None):
        self._get = get

    def get(self, path: str, tr: str, params: dict) -> dict:
        if self._get:
            return self._get(path, tr, params)
        from kis_api import KisAPI, _get
        a = KisAPI.for_quotes()
        h = {"authorization": f"Bearer {a.token}", "appkey": a.appkey, "appsecret": a.secret, "tr_id": tr, "custtype": "P"}
        return _get(a.base_url + path, headers=h, params=params, timeout=10).json()

    def opinions(self, code: str, d1: str, d2: str) -> list:
        r = self.get(OPINION_PATH, "FHKST663300C0", {"FID_COND_MRKT_DIV_CODE": "J", "FID_COND_SCR_DIV_CODE": "16633",
                                                      "FID_INPUT_ISCD": code, "FID_INPUT_DATE_1": d1, "FID_INPUT_DATE_2": d2})
        return (r.get("output") or []) if str(r.get("rt_cd")) == "0" else []

    def estimate(self, code: str) -> dict:
        r = self.get(ESTIMATE_PATH, "HHKST668300C0", {"SHT_CD": code})
        return r if str(r.get("rt_cd")) == "0" else {}


def save_opinions(c, code: str, rows: list) -> int:
    now = datetime.datetime.now().isoformat(timespec="seconds")
    n = 0
    for x in rows:
        cur = c.execute("INSERT OR IGNORE INTO opinion VALUES (?,?,?,?,?,?,?,?)",
                        (f"{x['stck_bsop_date'][:4]}-{x['stck_bsop_date'][4:6]}-{x['stck_bsop_date'][6:8]}", code,
                         (x.get("mbcr_name") or "").strip(), (x.get("invt_opnn") or "").strip(), (x.get("rgbf_invt_opnn") or "").strip(),
                         int(_num(x.get("hts_goal_prc")) or 0), int(_num(x.get("stck_prdy_clpr")) or 0), now))
        n += cur.rowcount
    return n


def parse_estimate(r: dict) -> dict:
    """연도 칸(output4 dt) + 표(output2: 0 매출 · 2 영업이익 …) → 올해·내년 추정 영업이익(억)."""
    years = [y.get("dt", "") for y in (r.get("output4") or [])]
    o2 = r.get("output2") or []
    out = {"estdate": (r.get("output1") or {}).get("estdate", ""), "years": years, "out2": o2, "out3": r.get("output3") or []}
    est = [i for i, y in enumerate(years) if y.endswith("E")]
    if len(o2) > 2 and est:
        row = o2[2]
        vals = [_num(row.get(f"data{i + 1}")) for i in range(len(years))]
        out["op_this_e"], out["this_label"] = vals[est[0]], years[est[0]]
        if len(est) > 1:
            out["op_next_e"], out["next_label"] = vals[est[1]], years[est[1]]
    return out


def save_estimate(c, day: str, code: str, e: dict) -> None:
    c.execute("INSERT OR REPLACE INTO estimate VALUES (?,?,?,?,?,?,?,?,?,?)",
              (day, code, e.get("estdate", ""), json.dumps(e.get("years"), ensure_ascii=False), json.dumps(e.get("out2"), ensure_ascii=False),
               json.dumps(e.get("out3"), ensure_ascii=False), e.get("op_this_e"), e.get("op_next_e"), e.get("this_label"), e.get("next_label")))


def run_daily(codes: list, day: str = None, kis: Kis = None, db: str = None, pause: float = 0.12) -> dict:
    """매일 — 최근 120일 의견(새 것만 들어감) + 오늘 추정실적 찍기. → {opinions 새 줄, estimates}"""
    day = day or datetime.date.today().isoformat()
    kis = kis or Kis()
    d2 = day.replace("-", "")
    d1 = (datetime.date.fromisoformat(day) - datetime.timedelta(days=120)).strftime("%Y%m%d")
    c = _conn(db)
    n_op = n_es = 0
    try:
        for code in codes:
            try:
                n_op += save_opinions(c, code, kis.opinions(code, d1, d2))
                e = parse_estimate(kis.estimate(code))
                if e.get("years"):
                    save_estimate(c, day, code, e)
                    n_es += 1
            except Exception as ex:
                print(f"⚠️ [증권사 눈높이] {code}: {ex}")
            if pause:
                time.sleep(pause)
        c.commit()
    finally:
        c.close()
    return {"opinions": n_op, "estimates": n_es}


def backfill(codes: list, months: int = 12, until: str = None, kis: Kis = None, db: str = None, pause: float = 0.12) -> int:
    """과거 의견 채우기 — 3개월 구간씩(한 번에 100줄 한도). 이미 있는 줄은 건너뜀."""
    kis = kis or Kis()
    end = datetime.date.fromisoformat(until) if until else datetime.date.today()
    c = _conn(db)
    n = 0
    try:
        for code in codes:
            hi = end
            for _ in range((months + 2) // 3):
                lo = hi - datetime.timedelta(days=91)
                try:
                    n += save_opinions(c, code, kis.opinions(code, lo.strftime("%Y%m%d"), hi.strftime("%Y%m%d")))
                except Exception as ex:
                    print(f"⚠️ [증권사 눈높이] {code} 과거: {ex}")
                hi = lo - datetime.timedelta(days=1)
                if pause:
                    time.sleep(pause)
            c.commit()
    finally:
        c.close()
    return n


def universe() -> list:
    """💎 적정주가와 같은 대상(관심그룹 + 오늘의 후보 + S7 대형주)."""
    import fair_value
    return list(dict.fromkeys([c for v in fair_value._groups().values() for c, _ in v] + fair_value._pick_codes()
                              + sorted(fair_value._s7())))          # ★ 12-16 S7 대형주(하이닉스 등)도


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "core"))
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(_HERE), ".env"))
    if len(sys.argv) > 1 and sys.argv[1] == "backfill":
        print("과거 의견", backfill(universe()), "줄")
    else:
        print(run_daily(universe()))


# ── 평가서용 요약(읽기) ─────────────────────────────────
# ★ 12-15 아라: Underperform 빠져 있었음(NotRated는 순위 없음 → '의견 없음'으로 따로 셈)
RANK = {"매도": 0, "SELL": 0, "REDUCE": 0, "UNDERPERFORM": 0, "중립": 1, "HOLD": 1, "NEUTRAL": 1, "MARKETPERFORM": 1, "보유": 1,
        "매수": 2, "BUY": 2, "OUTPERFORM": 2, "TRADING BUY": 2, "강력매수": 3, "STRONG BUY": 3}


def rank(s):
    return RANK.get(str(s or "").strip().upper(), RANK.get(str(s or "").strip()))


def _classify(rows: list) -> list:
    """같은 증권사 직전 리포트 대비: up(목표가 +5%↑·의견 상향) / dn / keep / init(처음·180일 공백)."""
    out, last = [], {}
    for d, broker, opn, prev_opn, tgt in rows:
        p = last.get(broker)
        k = "init"
        if p and (datetime.date.fromisoformat(d) - datetime.date.fromisoformat(p[0])).days <= 180:
            a, b = rank(opn), rank(p[1])
            if tgt >= p[2] * 1.05 or (a is not None and b is not None and a > b):
                k = "up"
            elif tgt <= p[2] * 0.95 or (a is not None and b is not None and a < b):
                k = "dn"
            else:
                k = "keep"
        last[broker] = (d, opn, tgt)
        out.append((d, broker, opn, tgt, k))
    return out


def summary(code: str, day: str = None, db: str = None) -> dict:
    """증권사 평가 요약 — 최근 180일 증권사별 최신 1건 기준. 커버 없으면 {'n': 0}."""
    day = day or datetime.date.today().isoformat()
    D = datetime.date.fromisoformat(day)
    try:
        c = sqlite3.connect(f"file:{db or DB}?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT date, broker, opinion, prev_opinion, target FROM opinion WHERE code=? AND date<=? AND target>0 "
                         "ORDER BY date", (code, day)).fetchall()
        est = c.execute("SELECT snap_date, op_this_e, op_next_e, this_label, next_label FROM estimate WHERE code=? AND snap_date<=? "
                        "ORDER BY snap_date DESC LIMIT 1", (code, day)).fetchone()
        c.close()
    except sqlite3.Error:
        return {"n": 0}
    cl = _classify(rows)

    def latest(lo, hi):
        w = {}
        for d, broker, opn, tgt, k in cl:
            age = (D - datetime.date.fromisoformat(d)).days
            if lo <= age <= hi:
                w[broker] = (d, opn, tgt, k)
        return w
    def change(lo, hi):
        """★ 12-15 아라: 창 안 '최신 1건'의 분류만 보면 30일 안 상향 뒤 '유지' 리포트가 상향을 덮음
        → 증권사별 (창 시작 전 마지막 목표가·의견) vs (창 안 최신 목표가·의견)으로 비교."""
        out = {}
        for d, broker, opn, tgt, _ in cl:
            age = (D - datetime.date.fromisoformat(d)).days
            if age > hi:
                if age <= hi + 180:
                    out.setdefault(broker, {})["base"] = (opn, tgt)
            elif age >= lo:
                out.setdefault(broker, {})["new"] = (opn, tgt)
        res = {}
        for b, v in out.items():
            if "new" not in v:
                continue
            if "base" not in v:
                res[b] = "init"
                continue
            (o0, t0), (o1, t1) = v["base"], v["new"]
            a, z = rank(o1), rank(o0)
            res[b] = ("up" if t1 >= t0 * 1.05 or (a is not None and z is not None and a > z)
                      else "dn" if t1 <= t0 * 0.95 or (a is not None and z is not None and a < z) else "keep")
        return res
    w180 = latest(0, 180)
    c30, c60 = change(0, 30), change(31, 60)
    out = {"n": len(w180)}
    if est:
        out.update(est_date=est[0], op_this_e=est[1], op_next_e=est[2], this_label=est[3], next_label=est[4])
    if not w180:
        return out
    tg = [v[2] for v in w180.values()]
    ranks = [rank(v[1]) for v in w180.values()]
    newest = max(w180.items(), key=lambda kv: kv[1][0])
    out.update(avg=round(sum(tg) / len(tg)), hi=max(tg), lo=min(tg), buy=sum(1 for r in ranks if r is not None and r >= 2),
               hold=sum(1 for r in ranks if r == 1), sell=sum(1 for r in ranks if r == 0), unrated=sum(1 for r in ranks if r is None),
               latest_date=newest[1][0], latest_broker=newest[0], latest_target=newest[1][2],
               up30=sum(1 for k in c30.values() if k == "up"), dn30=sum(1 for k in c30.values() if k == "dn"),
               up_prev=sum(1 for k in c60.values() if k == "up"),
               brokers=sorted(([b, v[0], v[1], v[2]] for b, v in w180.items()), key=lambda x: x[1], reverse=True))
    # ★ 12-15 1차 검증: 30일 안 2곳↑ 상향 + 그 전 달에도 상향 몰림 = '상향 끝물'(이후 20일 평균 -9%) → '이미 늦었을 수 있음'
    out["crowded"] = out["up30"] >= 2 and out["dn30"] == 0 and out["up_prev"] >= 2
    # ★ 12-19 안건 19-0: 커버 3곳↑이면 최근 3곳 평균(avg3)과 180일 평균 대비 괴리(gap3, %) 추가
    if len(out["brokers"]) >= 3 and out["avg"]:
        avg3 = round(sum(b[3] for b in out["brokers"][:3]) / 3)
        out["avg3"] = avg3
        out["gap3"] = round((avg3 / out["avg"] - 1) * 100, 1)
    return out
