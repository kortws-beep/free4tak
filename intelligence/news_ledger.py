"""
news_ledger.py — 뉴스 장부: 들어온 뉴스를 빠짐없이 쌓기 (2026-12-12, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장: "자료 수집은 빠짐이 없어야 한다" · "작은 이벤트성 뉴스는 장부에 저장해 나중에 종목·다른 뉴스와 연관성 백테스트".
지금까지 날씨판 뉴스 층(news_weather)은 하루 600건 넘게 모아 점수만 매기고 기사 목록은 버렸음 → 여기 장부에 남긴다.
그리고 한투 '뉴스 제목' API(키움 영웅문 뉴스 창과 같은 인포스탁 '증시요약'·종목별 특징 기사·언론사·거래소 공시)를
종목 코드와 함께 쌓아, 대장이 3년 전 엑셀로 하던 '종목 찾으면 이력이 쫘악'을 자동으로 만든다.

  테이블(intelligence/news_ledger.db):
   · weather_news  — 날씨판 판정 때 읽은 뉴스 전부(date·phase·시각·제목·요약·출처·AI에 들어갔나)
   · kis_news      — 한투 뉴스 제목(일련번호 기준 중복 없음, 관련 종목 코드·이름). 한투는 최근 2,000건만 보여 줘서
                     리나가 10분마다 받아 둠(이미 받은 기사가 나오면 멈춤).
   · manual_feature — 대장 수기 특징주 엑셀(2019-08~2025-02, 1.5만 건) 옮긴 것 — import_manual_xlsm()

매매 안 함(기록만). 실행: venv/bin/python intelligence/news_ledger.py kis   (한투 뉴스 한 번 받기)
                         venv/bin/python intelligence/news_ledger.py manual <xlsm 경로>
"""
import datetime
import os
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_BASE = os.path.dirname(_HERE)
DB_PATH = os.path.join(_HERE, "news_ledger.db")
KIS_NEWS_URL = "/uapi/domestic-stock/v1/quotations/news-title"
KIS_NEWS_TR = "FHKST01011800"
MAX_CALLS = 80          # 한 번에 최대 80쪽(40건씩) — 한투가 최근 2,000건만 주므로 50쪽이면 끝


def _db(db: str = DB_PATH):
    c = sqlite3.connect(db, timeout=10)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS weather_news (date TEXT, phase INTEGER, ts TEXT, title TEXT, descr TEXT, src TEXT, "
              "used INTEGER, saved_at TEXT, PRIMARY KEY(date, phase, src, title))")
    c.execute("CREATE TABLE IF NOT EXISTS kis_news (srno TEXT PRIMARY KEY, dt TEXT, tm TEXT, provider TEXT, provider_code TEXT, "
              "lrdv_code TEXT, title TEXT, codes TEXT, names TEXT, collected_at TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS kis_news_dt ON kis_news(dt, tm)")
    c.execute("CREATE TABLE IF NOT EXISTS manual_feature (row_no INTEGER PRIMARY KEY, date TEXT, session TEXT, name TEXT, "
              "code TEXT, value_mil REAL, pct REAL, reason TEXT, target TEXT, source TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS manual_feature_code ON manual_feature(code, date)")
    return c


# ── 1. 날씨판 뉴스 층이 읽은 뉴스 ─────────────────────────────────────────
def save_weather_items(day: str, phase: int, items: list, used: int, db: str = DB_PATH) -> int:
    """items = news_weather 형식 [(ts 'MM-DD HH:MM', 제목, 요약, 출처)], 앞에서 used개가 AI에 들어감. → 새로 넣은 수."""
    now = datetime.datetime.now().isoformat(timespec="seconds")
    c = _db(db)
    before = c.total_changes
    for i, (ts, title, descr, src) in enumerate(items):
        c.execute("INSERT OR IGNORE INTO weather_news VALUES (?,?,?,?,?,?,?,?)",
                  (day, phase, ts, title, descr, src, 1 if i < used else 0, now))
    n = c.total_changes - before
    c.commit()
    c.close()
    return n


# ── 2. 한투 뉴스 제목 ─────────────────────────────────────────────────────
def _row(o: dict) -> tuple:
    codes = [o.get(f"iscd{i}", "").strip() for i in range(1, 11)]
    names = [o.get(f"kor_isnm{i}", "").strip() for i in range(1, 11)]
    pairs = [(a, b) for a, b in zip(codes, names) if a]
    return (o.get("cntt_usiq_srno"), o.get("data_dt"), o.get("data_tm"), o.get("dorg", "").strip(),
            o.get("news_ofer_entp_code"), o.get("news_lrdv_code"), (o.get("hts_pbnt_titl_cntt") or "").strip(),
            ",".join(a for a, _ in pairs), ",".join(b for _, b in pairs))


def _step_back(dt: str, tm: str) -> tuple:
    t = datetime.datetime.strptime(dt + tm, "%Y%m%d%H%M%S") - datetime.timedelta(seconds=1)
    return t.strftime("%Y%m%d"), t.strftime("%H%M%S")


def collect_kis(fetch=None, now: datetime.datetime = None, db: str = DB_PATH) -> int:
    """지금부터 거꾸로 받다가 이미 받은 기사를 만나면 멈춤. fetch(dt, tm) → 한투 output 목록(테스트용 주입). → 새 기사 수."""
    if fetch is None:
        fetch = _kis_fetcher()
    now = now or datetime.datetime.now()
    dt, tm = now.strftime("%Y%m%d"), now.strftime("%H%M%S")
    c = _db(db)
    stamp = datetime.datetime.now().isoformat(timespec="seconds")
    new = 0
    try:
        for _ in range(MAX_CALLS):
            out = fetch(dt, tm) or []
            if not out:
                break
            hit_old = False
            for o in out:
                r = _row(o)
                if not r[0]:
                    continue
                if c.execute("SELECT 1 FROM kis_news WHERE srno=?", (r[0],)).fetchone():
                    hit_old = True
                    continue
                c.execute("INSERT INTO kis_news VALUES (?,?,?,?,?,?,?,?,?,?)", r + (stamp,))
                new += 1
            c.commit()
            oldest = min((o.get("data_dt", "") + o.get("data_tm", ""), o.get("data_dt"), o.get("data_tm")) for o in out)
            nd, nt = _step_back(oldest[1], oldest[2])
            if hit_old or (nd, nt) >= (dt, tm):
                break
            dt, tm = nd, nt
    finally:
        c.close()
    return new


def _kis_fetcher():
    sys.path.insert(0, os.path.join(_BASE, "core"))
    import kis_api
    cls = next(getattr(kis_api, n) for n in dir(kis_api) if hasattr(getattr(kis_api, n), "for_quotes"))
    k = cls.for_quotes()

    def fetch(dt, tm):
        h = {"authorization": f"Bearer {k.token}", "appkey": k.appkey, "appsecret": k.secret,
             "tr_id": KIS_NEWS_TR, "custtype": "P"}
        p = {"FID_NEWS_OFER_ENTP_CODE": "", "FID_COND_MRKT_CLS_CODE": "", "FID_INPUT_ISCD": "", "FID_TITL_CNTT": "",
             "FID_INPUT_DATE_1": "00" + dt, "FID_INPUT_HOUR_1": tm, "FID_RANK_SORT_CLS_CODE": "", "FID_INPUT_SRNO": ""}
        r = kis_api._get(k.base_url + KIS_NEWS_URL, headers=h, params=p, timeout=10).json()
        if r.get("rt_cd") not in ("0", None):
            raise RuntimeError(f"한투 뉴스 조회 실패: {r.get('msg1')}")
        return r.get("output") or []
    return fetch


def stock_history(code: str, limit: int = 50, db: str = DB_PATH) -> list:
    """종목 하나의 뉴스 이력(최신 먼저) — 한투 뉴스 + 대장 수기. [(날짜, 시각/구분, 출처, 제목·이유)]"""
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
    try:
        a = c.execute("SELECT dt, tm, provider, title FROM kis_news WHERE ','||codes||',' LIKE ? ORDER BY dt DESC, tm DESC LIMIT ?",
                      (f"%,{code},%", limit)).fetchall()
        b = c.execute("SELECT date, session, source, reason FROM manual_feature WHERE code=? ORDER BY date DESC LIMIT ?",
                      (code, limit)).fetchall()
    finally:
        c.close()
    return sorted(a + b, key=lambda r: (r[0], r[1] or ""), reverse=True)[:limit]


# ── 3. 대장 수기 특징주 엑셀 ─────────────────────────────────────────────
def _name_map() -> dict:
    """종목명(대소문자 무시, 공백 제거) → 코드. 우리 종목 마스터 + 엑셀 '기준종목' 시트."""
    m = {}
    try:
        sys.path.insert(0, _HERE)
        import feature_news
        for name, code in feature_news._master().items():
            m[str(name).replace(" ", "").upper()] = code
    except Exception:
        pass
    return m


def import_manual_xlsm(path: str, db: str = DB_PATH) -> tuple:
    """대장 특징주DB 엑셀 → manual_feature (다시 돌리면 덮어씀). → (넣은 줄, 코드 찾은 줄)."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    names = _name_map()
    if "기준종목-20250216" in wb.sheetnames:
        for row in wb["기준종목-20250216"].iter_rows(values_only=True):
            if row and row[0] and row[1]:
                names.setdefault(str(row[1]).replace(" ", "").upper(), str(row[0]).zfill(6))
    rows, coded = [], 0
    for i, r in enumerate(wb["특징주DB"].iter_rows(min_row=2, values_only=True), start=2):
        if not r or not r[0] or not r[3]:
            continue
        d = str(r[0])
        date = f"{d[:4]}-{d[4:6]}-{d[6:8]}" if len(d) == 8 and d.isdigit() else str(r[1])[:10]
        code = str(r[4]).strip().zfill(6) if r[4] not in (None, "") else names.get(str(r[3]).replace(" ", "").upper())
        coded += 1 if code else 0

        def num(x):
            try:
                return float(str(x).replace(",", ""))
            except (TypeError, ValueError):
                return None
        rows.append((i, date, r[2], str(r[3]).strip(), code, num(r[5]), num(r[6]), (r[7] or "").strip() if isinstance(r[7], str) else r[7],
                     None if r[8] is None else str(r[8]), "대장 수기(키움 인포스탁 증시요약 옮김)"))
    c = _db(db)
    c.execute("DELETE FROM manual_feature")
    c.executemany("INSERT INTO manual_feature VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    c.commit()
    c.close()
    return len(rows), coded


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(os.path.join(_BASE, ".env"))
    cmd = sys.argv[1] if len(sys.argv) > 1 else "kis"
    if cmd == "manual":
        n, k = import_manual_xlsm(sys.argv[2])
        print(f"✅ [뉴스장부] 대장 수기 특징주 {n}건 (종목코드 찾음 {k}건)")
    else:
        n = collect_kis()
        c = sqlite3.connect(DB_PATH)
        print(f"✅ [뉴스장부] 한투 뉴스 새로 {n}건 · 전체 {c.execute('SELECT count(*) FROM kis_news').fetchone()[0]}건")
