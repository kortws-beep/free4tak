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
  · ★ 12-15 대장·아라: 기준점 오염 수정(09:00 첫 기록 = 개장 전 값(국내 지수는 전날 종가, 한투 BAQ는 지난 값) → 기준·고점에서 뺌,
    한투 BAQ는 10:05 뒤에만 대신 씀) + '장중 고점 대비 꺾임'까지 보는 장중 날씨 판정(A 국내 지수 · B 미국 · C 동조) —
    이번 주는 '걸렸을 것' 기록(money_weather.db intraday_weather)·알림만, 봇 태세는 안 건드림 → 12-19·20 평가에서 실전 여부 결정.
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
STANCE_RANK = {"쉼": 0, "방어": 1, "보통": 2, "공격": 3}     # 장중 판정은 '내리기만'(안건 17) — 지금 태세와 견줘 실전이면 바뀌었을지


def effect_line(prev: str, lv: str) -> str:
    """★ 12-16 대장이 '쉼'인데 '방어였을 것' 알림을 '간만에 상향'으로 읽음 → 실전이었다면 실제로 바뀌었을지 한 줄로."""
    cur = next((k for k in STANCE_RANK if (prev or "").startswith(k)), "")
    if not cur:
        return ""
    if STANCE_RANK[cur] <= STANCE_RANK[lv]:
        return f"   → 실전이어도 그대로: 지금 태세({cur})가 이미 같거나 더 낮음(장중 판정은 내리기만 함 — 올림 아님)\n"
    return f"   → 실전이었다면: {cur} → {lv}로 내림\n"
CONFIRM_MIN = -0.5
STALE_MIN = 20          # ★ 12-07 실측: 야후 NQ 선물 약 10분 지연 → 10분 기준이면 늘 '멈춤' 판정
START, END = "0900", "1520"
BASE_FROM = "09:01"     # ★ 12-15 09:00 첫 기록은 개장 전 값(12-14 KODEX200 78,885=전날 종가 → 09:01 80,170) → 기준·고점에서 뺌
KIS_FROM = "1005"       # ★ 12-15 한투 BAQ가 09:00에 지난 값(12-14 QQQ 625.36)을 줘 기준점 오염 → 주간거래 안정 뒤에만 대신 씀
BRAKE_START, BRAKE_END = "0915", "1510"   # 개장 직후 호가 튐 구간 빼고
# 장중 날씨 판정(아라 설계 12-14) — (종류, 레벨, 연속 분). 숫자는 % (음수 = 하락)
KR_DEF, KR_REST = -2.0, -3.0              # A: 코스피200·코스닥150 중 하나가 장중 고점 대비 — ★ 12-19 안건 17: -1.2/-2.0은 9일 중 5일 틀림 → -2.0/-3.0(5승 0패)
US_DEF, US_REST = -0.8, -1.5              # B: QQQ 우리 장 시작·고점 대비 중 더 나쁜 쪽(선물 확인 -0.4 / -0.8)
US_CONF_DEF, US_CONF_REST = -0.4, -0.8
CO_KR_DEF, CO_KR_REST = -1.0, -1.6        # C: 국내 고점 대비 + 미국(QQQ 없으면 선물) 동시
SUSTAIN = {"A": 3, "B": 1, "C": 2}
TRIGGER_NAME = {"A": "국내 지수 고점 대비 꺾임", "B": "미국 장중 급락", "C": "국내+미국 동조 꺾임"}
MW_DB = os.path.join(_BASE, "intelligence", "money_weather.db")
RELEASE_PCT = 0.7       # ★ 12-25 2차 ①(대장 "누리 제안대로"): 걸린 뒤 저점에서 두 지수 모두 +0.7%↑ & 나스닥 선물 10분 안 빠짐 → '한 단계 풀었을 것'
RELEASE_OBS = True      #   첫 주는 기록만(봇 태세 안 바꿈) — 13일 재생: 브레이크가 주로 바닥 근처에서 걸려 그 뒤 종가까지 평균 + → 01-16 1차 점검 때 실전 결정
RELEASE_UP = {"쉼": "방어", "방어": "보통(아침 태세)"}
LIVE = True    # ★ 12-19 안건 17(대장 전체 OK): 실전 — 걸리면 봇 태세를 내림(weather_control.apply_intraday). False면 예전 관찰 모드


def _conn(db: str = DB):
    c = sqlite3.connect(db, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS ticks (ts TEXT, sym TEXT, price REAL, quote_ts TEXT)")
    c.execute("CREATE INDEX IF NOT EXISTS ix_ticks ON ticks(ts, sym)")
    c.execute("CREATE TABLE IF NOT EXISTS alerts (date TEXT, at TEXT, level TEXT, basis TEXT, detail TEXT)")
    c.execute("CREATE TABLE IF NOT EXISTS release_obs (date TEXT, at TEXT, from_lv TEXT, to_lv TEXT, alert_at TEXT, "
              "kospi_rb REAL, kosdaq_rb REAL, nq10 REAL, kospi_px REAL, PRIMARY KEY(date, from_lv))")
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
    if now.strftime("%H%M") >= KIS_FROM and any(not (s in q and fresh(q[s][1], now)) for s in KIS_US):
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
    """그날 09:01 이후 첫 기록 대비 %."""
    # ★ 12-07 기준점은 '오늘 장중 시세'인 첫 기록 — 멈춘 지난 시세(야후 QQQ 금요일 값)가 기준이 되면 안 됨
    # ★ 12-15 09:00 기록도 뺌(개장 전 값)
    r = conn.execute("SELECT price FROM ticks WHERE sym=? AND ts>=? AND quote_ts>=? ORDER BY ts LIMIT 1",
                     (sym, f"{day} {BASE_FROM}", f"{day} {BASE_FROM}")).fetchone()
    return None if not r or not r[0] else (price / r[0] - 1) * 100


def ret_from_high(conn, sym: str, day: str, price: float):
    """★ 12-15 그날 장중(09:01~) 최고가 대비 % — 아침 급반등 뒤 꺾임(12-14 10:06→10:50)은 시가 대비로는 안 잡힘."""
    r = conn.execute("SELECT MAX(price) FROM ticks WHERE sym=? AND ts>=? AND quote_ts>=?",
                     (sym, f"{day} {BASE_FROM}", f"{day} {BASE_FROM}")).fetchone()
    return None if not r or not r[0] else (price / r[0] - 1) * 100


def brake_hits(kr: float = None, qqq: float = None, nq: float = None) -> list:
    """지금 조건에 맞는 [(종류, 레벨)] — kr = 국내 두 지수 중 더 나쁜 고점 대비 %, qqq·nq = 시작·고점 대비 중 더 나쁜 %."""
    out = []
    if kr is not None:
        if kr <= KR_REST:                          # ★ 12-15 아라: 쉼이면 방어도 같이(elif면 방어→쉼 넘어갈 때 연속 분이 끊김)
            out.append(("A", "쉼"))
        if kr <= KR_DEF:
            out.append(("A", "방어"))
    if qqq is not None:
        if qqq <= US_REST and (nq is None or nq <= US_CONF_REST):
            out.append(("B", "쉼"))
        if qqq <= US_DEF and (nq is None or nq <= US_CONF_DEF):
            out.append(("B", "방어"))
    elif nq is not None:                           # QQQ 시세 없음(야간 멈춤 등) → 선물로
        if nq <= US_REST:
            out.append(("B", "쉼"))
        if nq <= US_DEF:
            out.append(("B", "방어"))
    us = qqq if qqq is not None else nq
    if kr is not None and us is not None:
        if kr <= CO_KR_REST and us <= US_CONF_REST:
            out.append(("C", "쉼"))
        if kr <= CO_KR_DEF and us <= US_CONF_DEF:
            out.append(("C", "방어"))
    return out


def _mw_conn(db: str = None):
    c = sqlite3.connect(db or MW_DB, timeout=10)
    c.execute("CREATE TABLE IF NOT EXISTS intraday_weather (date TEXT, at TEXT, trigger_type TEXT, prev_state TEXT, "
              "new_state TEXT, kospi200_dd REAL, kosdaq150_dd REAL, qqq_dd REAL, nq_dd REAL, mode TEXT, detail TEXT)")
    return c


def _bot_weather() -> str:
    """지금 봇 태세(sbot 상태 파일의 오늘 날씨) — 없으면 ''."""
    try:
        import json
        w = (json.load(open(os.path.join(_BASE, "sbot_state.json"), encoding="utf-8")) or {}).get("weather") or {}
        if w.get("date") != datetime.date.today().isoformat():
            return ""
        return w.get("state", "") + ("(대장 해제)" if w.get("override") else "")
    except Exception:
        return ""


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
    def __init__(self, db: str = DB, fetch_us=None, fetch_k=None, mw_db: str = None, state_now=None, live=None, apply_fn=None):
        self.db = db
        self.fetch_us = fetch_us or _fetch_us_all
        self.fetch_k = fetch_k or fetch_kr
        self.mw_db = mw_db                    # 장중 날씨 판정 기록(None = 진짜 money_weather.db)
        self.state_now = state_now or _bot_weather
        self.live = LIVE if live is None else live
        self.apply_fn = apply_fn               # 시험용(None = 진짜 weather_control.apply_intraday)
        self.sent = {}            # {(날짜, 레벨)}
        self.streak = {}          # {(종류, 레벨): 연속 분}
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
            dds = {s: ret_from_high(conn, s, day, p) for s, (p, qt) in q.items() if fresh(qt, now)}
            dds = {s: v for s, v in dds.items() if v is not None}
            if self.status_day != day and hhmm >= "0905":
                self.status_day = day
                msgs.append(self.status_line(q, now))
            if BRAKE_START <= hhmm <= BRAKE_END:
                msgs += self._brake(conn, day, now, rets, dds, MAIN in q and fresh(q[MAIN][1], now))
            if RELEASE_OBS:
                try:
                    msgs += self._release_watch(conn, day, now, q)
                except Exception as e:
                    print(f"⚠️ [장중 날씨] 자동 해제 관찰 오류: {e}")
        finally:
            conn.close()
        return msgs

    def _brake(self, conn, day: str, now: datetime.datetime, rets: dict, dds: dict, fresh_main: bool) -> list:
        """★ 12-15 장중 날씨 판정 — 조건이 정해진 분 동안 이어지면 '걸렸을 것' 기록·알림(관찰 모드, 하루 레벨별 한 번)."""
        worst = lambda s: min(v for v in (rets.get(s), dds.get(s)) if v is not None) \
            if (rets.get(s) is not None or dds.get(s) is not None) else None   # noqa: E731
        krs = [dds[s] for s in KR if s in dds]
        kr = min(krs) if krs else None
        qqq = worst(MAIN) if fresh_main else None
        nq = worst(CONFIRM)
        if getattr(self, "streak_day", "") != day:    # ★ 12-15 아라: 어제 쌓인 연속 분이 다음 날 09:15로 넘어가지 않게
            self.streak_day, self.streak = day, {}
        hits = set(brake_hits(kr, qqq, nq))
        for key in list(self.streak):
            if key not in hits:
                self.streak.pop(key)
        fired = []
        for key in hits:
            self.streak[key] = self.streak.get(key, 0) + 1
            if self.streak[key] >= SUSTAIN[key[0]]:
                fired.append(key)
        if not fired:
            return []
        lv = "쉼" if any(l == "쉼" for _, l in fired) else "방어"
        if (day, lv) in self.sent or (lv == "방어" and (day, "쉼") in self.sent):
            return []
        if self.live:                                   # ★ 12-19 대장 해제 쿨다운 중이면 '보냄' 표시 없이 넘김 → 쿨다운 끝나고 아직 걸려 있으면 그때 내림
            try:
                import weather_control as WC
                from common_utils import read_state
                sts = [read_state(os.path.join(_BASE, f), default={}) or {} for f in WC.STATE_FILES.values()]
                blocks = [WC.intraday_block(st, lv, now) for st in sts]
                if blocks and any("쿨다운" in b for b in blocks) and all("쿨다운" in b or "같거나 더 낮음" in b for b in blocks):
                    return []
            except Exception as e:
                print(f"⚠️ [장중 날씨] 쿨다운 확인 오류(그냥 진행): {e}")
        self.sent[(day, lv)] = True
        if lv == "쉼":
            self.sent[(day, "방어")] = True
        types = sorted(t for t, l in fired if l == lv)
        why = " + ".join(f"{t} {TRIGGER_NAME[t]}({SUSTAIN[t]}분)" for t in types)
        f = lambda v: "-" if v is None else f"{v:+.2f}%"     # noqa: E731
        nums = (f"코스피200 {f(dds.get('069500'))} · 코스닥150 {f(dds.get('229200'))} (장중 고점 대비) · "
                f"QQQ {f(qqq)} · 나스닥 선물 {f(nq)} (시작·고점 대비 중 나쁜 쪽)")
        prev = self.state_now() or "-"
        at = now.strftime("%H:%M")
        conn.execute("INSERT INTO alerts VALUES (?,?,?,?,?)", (day, at, lv, why, nums))
        conn.commit()
        try:
            mc = _mw_conn(self.mw_db)
            mc.execute("INSERT INTO intraday_weather VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (day, at, ",".join(types), prev, lv, dds.get("069500"), dds.get("229200"), qqq, nq, "실전" if self.live else "관찰", nums))
            mc.commit()
            mc.close()
        except Exception as e:
            print(f"⚠️ [장중 날씨] 기록 실패: {e}")
        if not self.live:
            return [f"🌩️ **[장중 날씨 관찰] {at} 지금이면 '{lv}'{'이었을' if lv == '쉼' else '였을'} 것** — {why}\n   {nums}\n"
                    f"   지금 봇 태세: {prev}\n"
                    + effect_line(prev, lv) +
                    f"   (관찰 모드 — 봇은 그대로)"]
        try:
            fn = self.apply_fn
            if fn is None:
                import weather_control as WC
                fn = WC.apply_intraday
            rows = fn(lv, why, now)
        except Exception as e:
            rows = []
            print(f"⚠️ [장중 날씨] 실전 적용 실패: {e}")
        acts = "\n".join(f"   • {b}: {a} → {c} — {d}" for b, a, c, d in rows) or "   • ⚠️ 적용 실패(로그 확인)"
        changed = any(a != c for _, a, c, _d in rows)
        return [f"🌩️ **[장중 날씨 실전] {at} '{lv}'{'로 내림' if changed else ' 조건 — 태세는 그대로'}** — {why}\n   {nums}\n{acts}\n"
                f"   (내리기만 함 · 올리려면 `!날씨해제` — 해제 뒤 {30}분은 안 내리고, 장중 판정 뒤 다시 해제하면 오늘은 끝)"]

    def _release_watch(self, conn, day: str, now: datetime.datetime, q: dict) -> list:
        """★ 12-25 2차 ① 자동 해제 관찰 — 오늘 걸린 마지막 장중 날씨(alerts) 뒤 두 지수 저점 대비 반등 & 나스닥 선물 10분 변화.
        조건 맞으면 release_obs에 한 번(레벨별) 기록하고 DM '여기서 풀었을 것'. 봇 태세는 안 바꿈(첫 주 기록만)."""
        a = conn.execute("SELECT at, level FROM alerts WHERE date=? ORDER BY CASE level WHEN '쉼' THEN 0 ELSE 1 END, at DESC LIMIT 1",
                         (day,)).fetchone()
        if not a:
            return []
        at0, lv = a
        done = conn.execute("SELECT at FROM release_obs WHERE date=? AND from_lv=?", (day, lv)).fetchone()
        if done and lv == "쉼":                     # ★ 아라 #34①: 쉼→방어 풀었을 것 뒤엔 그 시각부터 방어→보통도 관찰
            at0, lv = done[0], "방어"
            done = conn.execute("SELECT 1 FROM release_obs WHERE date=? AND from_lv='방어'", (day,)).fetchone()
        if done:
            return []
        since, rbs = f"{day} {at0}", {}
        for s in KR:
            if s not in q or not fresh(q[s][1], now):
                return []
            lo = conn.execute("SELECT MIN(price) FROM ticks WHERE sym=? AND ts>=?", (s, since)).fetchone()[0]
            if not lo:
                return []
            rbs[s] = (q[s][0] / lo - 1) * 100
        if CONFIRM not in q or not fresh(q[CONFIRM][1], now):
            return []
        try:                                        # ★ 아라 #34①: 야후 선물은 ~10분 지연 → 기록 시각(ts) 말고 시세 시각(quote_ts)으로 10분
            qnow = datetime.datetime.strptime(q[CONFIRM][1], "%Y-%m-%d %H:%M")
        except (TypeError, ValueError):
            return []
        ago = (qnow - datetime.timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M")
        r = conn.execute("SELECT price FROM ticks WHERE sym=? AND quote_ts<=? AND ts>=? ORDER BY ts DESC LIMIT 1",
                         (CONFIRM, ago, since)).fetchone()
        if not r or not r[0]:
            return []
        nq10 = (q[CONFIRM][0] / r[0] - 1) * 100
        if not (all(v >= RELEASE_PCT for v in rbs.values()) and nq10 >= 0):
            return []
        hm = now.strftime("%H:%M")
        conn.execute("INSERT OR IGNORE INTO release_obs VALUES (?,?,?,?,?,?,?,?,?)",
                     (day, hm, lv, RELEASE_UP.get(lv, ""), at0, rbs.get("069500"), rbs.get("229200"), nq10,
                      q.get("069500", (None,))[0]))
        conn.commit()
        return [f"🌤️ **[장중 날씨 자동 해제 관찰] {hm} 여기서 '{lv}' → '{RELEASE_UP.get(lv, '')}' 풀었을 것** (기록만 — 봇 태세 그대로)\n"
                f"   {at0} 걸린 뒤 저점 대비 코스피200 {rbs['069500']:+.2f}% · 코스닥150 {rbs['229200']:+.2f}% "
                f"(둘 다 +{RELEASE_PCT:g}%↑) · 나스닥 선물 10분 {nq10:+.2f}% (안 빠짐)\n"
                f"   첫 주 기록 → 01-16 1차 점검 때 실전 여부 결정"]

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
        for at, f_lv, t_lv, px in conn.execute("SELECT at, from_lv, to_lv, kospi_px FROM release_obs WHERE date=? ORDER BY at", (day,)):
            z = conn.execute("SELECT price FROM ticks WHERE sym='069500' AND ts LIKE ? ORDER BY ts DESC LIMIT 1", (f"{day}%",)).fetchone()
            after = f"{(z[0] / px - 1) * 100:+.2f}%" if z and px else "-"
            out.append(f"{at} 🌤️ 풀었을 것 {f_lv}→{t_lv} → 그 뒤 코스피200 {after}")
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
