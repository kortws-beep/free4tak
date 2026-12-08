"""
us_intraday_watch.py — 우리 장중 미국(23시간 거래)·아시아 흐름 기록 + '장중 날씨 하향' 관찰 알림 (2026-12-06)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(12-06): "내일부터 우리 장중에 나스닥 야간 거래 → 급등락이 날씨판에 영향 줄 정도면 거의 실시간 연동돼야",
"선물보다 지수를 따라가는 게", "거꾸로 우리·대만·일본을 비교선으로 두고 걔네가 거래할 수도".
  · 09:00~15:20 1분마다 기록: 지수 ETF QQQ(나스닥100)·SMH(반도체) = 주 신호, NQ 선물 = 확인용(야간조 얇을 때 헛신호 거름),
    아시아 비교선 닛케이·대만 가권, 한국 KODEX200·코스닥150(한투) → intelligence/us_intraday.db (누가 먼저 움직였나 나중에 분석)
  · 우리 장 시작(09:00) 대비 미국 지수가 -1%면 "방어였을 것", -2%면 "쉼이었을 것" 알림 — ★ 관찰 모드: 날씨판은 안 바꿈
    (60일 검증: 장중 NQ -1% 7일 중 5일 코스피200 더 빠짐, 평균 -1.11% vs 평소 -0.61% · 표본 적음 → 1~2주 쌓고 대장 OK 뒤 실제 제어)
  · 주 신호는 QQQ(★ 12-07 한투 미국 주간거래 BAQ — 10시쯤 열림), 시세가 20분 넘게 멈춰 있으면 NQ 선물(야후, 약 10분 지연)로 대신. QQQ로 울릴 땐 NQ도 -0.5% 이하여야(확인).
키키(interface/kiki_system.us_watch_once)가 거래일에 부름.
"""
import datetime
import os
import sqlite3

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.path.join(_BASE, "intelligence", "us_intraday.db")
US = {"QQQ": "나스닥100(QQQ)", "SMH": "반도체(SMH)", "NQ=F": "나스닥 선물"}
ASIA = {"^N225": "닛케이", "^TWII": "대만 가권"}
KR = {"069500": "코스피200", "229200": "코스닥150"}
MAIN, CONFIRM = "QQQ", "NQ=F"
LEVELS = ((-2.0, "쉼"), (-1.0, "방어"))
CONFIRM_MIN = -0.5
STALE_MIN = 20          # ★ 12-07 실측: 야후 NQ 선물 약 10분 지연 → 10분 기준이면 늘 '멈춤' 판정
START, END = "0900", "1520"


def _conn(db: str = DB):
    c = sqlite3.connect(db, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS ticks (ts TEXT, sym TEXT, price REAL, quote_ts TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_ticks ON ticks(ts, sym)")
    c.execute("CREATE TABLE IF NOT EXISTS alerts (date TEXT, at TEXT, level TEXT, basis TEXT, detail TEXT)")
    return c


def fetch_yf(syms) -> dict:
    """→ {sym: (가격, 시세 시각 KST 'YYYY-MM-DD HH:MM')} — 마지막 1분봉(야간 포함)."""
    import yfinance as yf
    import pandas as pd
    out = {}
    # ★ 12-07 threads=False: 야후가 종목마다 새 스레드를 만들고 스레드마다 시간대 캐시 DB를 열어 안 닫음 →
    #   키키가 매분 부르니 하루 만에 파일 1,024개 한도에 걸려 16:00 성적표까지 막혔음(Too many open files)
    d = yf.download(list(syms), period="2d", interval="1m", prepost=True, progress=False, group_by="ticker", threads=False)
    for s in syms:
        try:
            c = d[s]["Close"] if isinstance(d.columns, pd.MultiIndex) else d["Close"]
            c = c.dropna()
            if len(c):
                t = c.index[-1].tz_convert("Asia/Seoul")
                out[s] = (float(c.iloc[-1]), t.strftime("%Y-%m-%d %H:%M"))
        except Exception:
            continue
    return out


KIS_US = ("QQQ", "SMH")          # ★ 12-07 실측: 야후는 미국 야간 시세 없음 → 한투 미국 주간거래(BAQ, 10:00 KST쯤 열림)


def fetch_kis_us(syms=KIS_US) -> dict:
    """한투 해외시세 '주간거래'(EXCD=BAQ) — 거래량이 0이면(아직 안 열림) 안 넣음(금요일 종가로 기준점 잡히면 안 됨)."""
    from kis_api import KisAPI, _get
    a = KisAPI.for_quotes()
    url = f"{a.base_url}/uapi/overseas-price/v1/quotations/price"
    h = {"authorization": f"Bearer {a.token}", "appkey": a.appkey, "appsecret": a.secret, "tr_id": "HHDFS00000300"}
    now, out = datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), {}
    for s in syms:
        try:
            o = _get(url, headers=h, params={"AUTH": "", "EXCD": "BAQ", "SYMB": s}, timeout=10).json().get("output") or {}
            if float(o.get("tvol") or 0) > 0 and float(o.get("last") or 0) > 0:
                out[s] = (float(o["last"]), now)
        except Exception:
            continue
    return out


def _fetch_us_all() -> dict:
    q = fetch_yf(list(US) + list(ASIA))
    now = datetime.datetime.now()
    # ★ 12-08: 야후가 이제 미국 야간(23시간) 시세를 줌 + 한투 주간거래가 09:00에 거래량 있는 '지난 값'(652.35)을 줘서
    #   기준점이 틀어지고 09:01 '방어였을 것' 헛알림 → 야후 시세가 살아 있으면 야후, 멈췄을 때만 한투로 대신
    if any(not (s in q and fresh(q[s][1], now)) for s in KIS_US):
        try:
            k = fetch_kis_us()
            for s, v in k.items():
                if not (s in q and fresh(q[s][1], now)):
                    q[s] = v
        except Exception as e:
            print(f"⚠️ [장중 미국] 한투 주간거래 시세 오류: {e}")
    return q


def fetch_kr() -> dict:
    from kis_api import KisAPI
    api, out, now = KisAPI.for_quotes(), {}, datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    for code in KR:
        try:
            px = float((api.get_market_data(code) or {}).get("stck_prpr") or 0)
            if px > 0:
                out[code] = (px, now)
        except Exception:
            continue
    return out


def ret_from_open(conn, sym: str, day: str, price: float):
    """그날 09:00 이후 첫 기록 대비 %."""
    # ★ 12-07 기준점은 '오늘 09:00 이후 시세'인 첫 기록 — 멈춘 지난 시세(야후 QQQ 금요일 값)가 기준이 되면 안 됨
    r = conn.execute("SELECT price FROM ticks WHERE sym=? AND ts>=? AND quote_ts>=? ORDER BY ts LIMIT 1",
                     (sym, f"{day} 09:00", f"{day} 09:00")).fetchone()
    return None if not r or not r[0] else (price / r[0] - 1) * 100


def fresh(quote_ts: str, now: datetime.datetime) -> bool:
    try:
        q = datetime.datetime.strptime(quote_ts, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return False
    return (now - q).total_seconds() <= STALE_MIN * 60


def judge(rets: dict, fresh_main: bool) -> tuple:
    """rets {sym: %} → (레벨 '쉼'/'방어'/'', 기준 설명)."""
    main, conf = rets.get(MAIN), rets.get(CONFIRM)
    if fresh_main and main is not None:
        basis, v, ok = f"{US[MAIN]} {main:+.2f}%" + (f" · 선물 {conf:+.2f}%" if conf is not None else ""), main, \
            conf is None or conf <= CONFIRM_MIN
    elif conf is not None:
        basis, v, ok = f"{US[CONFIRM]} {conf:+.2f}% (QQQ 야간 시세 없음 → 선물로 판단)", conf, True
    else:
        return "", ""
    if not ok:
        return "", basis
    for th, lv in LEVELS:
        if v <= th:
            return lv, basis
    return "", basis


class Watch:
    def __init__(self, db: str = DB, fetch_us=None, fetch_k=None):
        self.db = db
        self.fetch_us = fetch_us or _fetch_us_all
        self.fetch_k = fetch_k or fetch_kr
        self.sent = {}            # {(날짜, 레벨)}
        self.status_day = ""

    def tick(self, now: datetime.datetime = None) -> list:
        """1분에 한 번 → 보낼 DM 문구 목록."""
        now = now or datetime.datetime.now()
        hhmm, day = now.strftime("%H%M"), now.strftime("%Y-%m-%d")
        if not (START <= hhmm <= END):
            return []
        q = {}
        try:
            q.update(self.fetch_us())
        except Exception as e:
            print(f"⚠️ [장중 미국] 시세 오류: {e}")
        try:
            q.update(self.fetch_k())
        except Exception as e:
            print(f"⚠️ [장중 미국] 한국 시세 오류: {e}")
        if not q:
            return []
        ts = now.strftime("%Y-%m-%d %H:%M")
        conn = _conn(self.db)
        msgs = []
        try:
            conn.executemany("INSERT INTO ticks VALUES (?,?,?,?)", [(ts, s, p, qt) for s, (p, qt) in q.items()])
            conn.commit()
            rets = {s: ret_from_open(conn, s, day, p) for s, (p, qt) in q.items() if fresh(qt, now)}
            rets = {s: v for s, v in rets.items() if v is not None}
            if self.status_day != day and hhmm >= "0905":
                self.status_day = day
                msgs.append(self.status_line(q, now))
            lv, basis = judge(rets, MAIN in q and fresh(q[MAIN][1], now))
            if lv:                                        # 쉼을 보냈으면 방어는 안 보냄
                if (day, lv) not in self.sent and not (lv == "방어" and (day, "쉼") in self.sent):
                    self.sent[(day, lv)] = True
                    if lv == "쉼":
                        self.sent[(day, "방어")] = True
                    side = " · ".join(f"{n} {rets[s]:+.2f}%" for s, n in {**ASIA, **KR, "SMH": "반도체(SMH)"}.items()
                                      if s in rets)
                    conn.execute("INSERT INTO alerts VALUES (?,?,?,?,?)", (day, now.strftime("%H:%M"), lv, basis, side))
                    conn.commit()
                    msgs.append(f"🌩️ **[장중 날씨 관찰] {now:%H:%M} 미국 지수 급락 — 지금이면 '{lv}'였을 것**\n"
                                f"   기준(우리 장 시작 대비): {basis}\n   비교선: {side or '-'}\n"
                                f"   (관찰 모드 — 날씨판·봇은 그대로. 1~2주 쌓아 맞았는지 보고 대장 OK 뒤 실제 제어)")
        finally:
            conn.close()
        return msgs

    @staticmethod
    def status_line(q: dict, now: datetime.datetime) -> str:
        """첫날 확인용 — 미국 시세가 지금 시각으로 들어오나(야간 거래 잡히나)."""
        parts = []
        for s, n in {**US, **ASIA}.items():
            if s in q:
                parts.append(f"{n} {q[s][1][11:]}" + ("" if fresh(q[s][1], now) else "(멈춤)"))
            else:
                parts.append(f"{n} 없음")
        return "🛰️ [장중 미국 감시] 오늘 시세 수신(마지막 시세 시각): " + " · ".join(parts)


def report(day: str = None, db: str = DB) -> str:
    """그날 알림과 그 뒤 코스피200 흐름(나중에 검증용)."""
    day = day or datetime.date.today().isoformat()
    conn = _conn(db)
    try:
        rows = conn.execute("SELECT at, level, basis FROM alerts WHERE date=? ORDER BY at", (day,)).fetchall()
        out = []
        for at, lv, basis in rows:
            a = conn.execute("SELECT price FROM ticks WHERE sym='069500' AND ts>=? ORDER BY ts LIMIT 1", (f"{day} {at}",)).fetchone()
            z = conn.execute("SELECT price FROM ticks WHERE sym='069500' AND ts LIKE ? ORDER BY ts DESC LIMIT 1", (f"{day}%",)).fetchone()
            after = f"{(z[0] / a[0] - 1) * 100:+.2f}%" if a and z and a[0] else "-"
            out.append(f"{at} {lv} ({basis}) → 그 뒤 코스피200 {after}")
        return "\n".join(out) or "알림 없음"
    finally:
        conn.close()


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.join(_BASE, "core"))
    if len(sys.argv) > 1 and sys.argv[1] == "report":
        print(report(sys.argv[2] if len(sys.argv) > 2 else None))
    else:
        print(fetch_yf(list(US) + list(ASIA)))
