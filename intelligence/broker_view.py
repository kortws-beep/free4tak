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
    """💎 적정주가와 같은 대상(관심그룹 + 오늘의 후보)."""
    import fair_value
    return list(dict.fromkeys([c for v in fair_value._groups().values() for c, _ in v] + fair_value._pick_codes()))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "core"))
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(_HERE), ".env"))
    if len(sys.argv) > 1 and sys.argv[1] == "backfill":
        print("과거 의견", backfill(universe()), "줄")
    else:
        print(run_daily(universe()))
