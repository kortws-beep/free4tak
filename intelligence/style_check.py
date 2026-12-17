"""
style_check.py — 새로 산 종목 '성향 판정' (⚡ 단타 성향 / 🟢 들고 갈 근거 / 🟡 애매) (2026-12-17, 대장)
================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장 12-17: "리나가 바쁘겠지만 우리 3눈금 등 종목 분석을 통과시켜서 단타 성향의 종목은 알려 주는 거지 — 내 판단과 종목분석이
  상충할 때는 내 판단이 우선." (같은 날 만든 ⚡단타 체크 → 평단 -8% 2분 자동 손절의 짝)
  · 리나가 새 종목을 등록할 때(5분 자동·대장 명령) 이걸 돌려 **추천만** 알림 — 체크는 대장이 함(자동 체크 X).
  · 🟢 들고 갈 근거: 💎 저평가·증권사/①② '싸다' 겹침·증권사 3곳↑ 목표 +20%↑·이익 증가·🧲 외국인/기관 연속 매수·20일 동반 매수
  · ⚡ 단타 신호: 💎 고평가·①② 모두 비쌈·증권사 커버 없음·감익/적자·🧲 20일 동반 매도·최근 3일 특징주 급등·상한가(테마)·산 날 +10%↑(추격)
  · 단타 신호 2개↑이고 근거보다 많으면 '⚡ 단타 성향(체크 추천)', 근거 2개↑이고 많으면 '🟢 들고 갈 근거', 나머지 '🟡 애매(대장 판단)'.
매매는 안 함(판정·알림만).
"""
import datetime
import json
import os
import sqlite3
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
NEWS_DB = os.path.join(_HERE, "news_ledger.db")


def _fv(code: str, day: str) -> dict:
    """💎 — 오늘(최근 5일) 저장된 줄, 없으면 저장 없이 지금 계산."""
    import fair_value as FV
    r = FV.many([code], day).get(code)
    if r:
        return r
    try:
        c = sqlite3.connect(f"file:{FV.DB}?mode=ro", uri=True, timeout=5)
        gm, bias = FV._latest_gm(c), FV._latest_bias(c)
        c.close()
        p = FV.use_broker_target(code, FV.fetch(code), day)
        return FV.apply_bias(FV.evaluate(code, p, FV._membership(FV._groups()).get(code, []), gm), bias)
    except Exception:
        return {}


def _chg_today(code: str) -> float:
    """네이버 실시간 등락률(%) — 실패 None."""
    try:
        d = json.load(urllib.request.urlopen(f"https://polling.finance.naver.com/api/realtime/domestic/stock/{code}", timeout=5))["datas"][0]
        return float(str(d.get("fluctuationsRatio")).replace(",", ""))
    except Exception:
        return None


def _flow(code: str, token: str = None) -> dict:
    import kiwoom_flow as KF
    s = KF.stats(code)
    if not s.get("n") and token:                      # 관심 종목 밖 — 지금 100일 받아 두고 계산(공개 수급 자료)
        try:
            end = datetime.date.today()
            KF.save(code, KF.fetch(code, (end - datetime.timedelta(days=150)).strftime("%Y%m%d"), end.strftime("%Y%m%d"), token))
            s = KF.stats(code)
        except Exception:
            pass
    return s


def _recent_hot(code: str, day: str, db: str = None) -> str:
    """최근 3일 특징주에 '급등·상한가'면 그 이유(테마성 단기 재료) — 없으면 ''."""
    try:
        c = sqlite3.connect(f"file:{db or NEWS_DB}?mode=ro", uri=True, timeout=5)
        since = (datetime.date.fromisoformat(day) - datetime.timedelta(days=4)).isoformat()
        r = c.execute("SELECT date, reason FROM manual_feature WHERE code=? AND date>=? ORDER BY date DESC", (code, since)).fetchall()
        c.close()
        for d, why in r:
            if any(k in (why or "")[:60] for k in ("상한가", "급등")):
                return f"{d[5:]} {why[:40]}"
    except Exception:
        pass
    return ""


def classify(code: str, day: str = None, fv: dict = None, bv: dict = None, flow: dict = None, chg: float = None,
             hot: str = None, token: str = None) -> dict:
    """→ {verdict, emoji, hold:[...], danta:[...]}"""
    day = day or datetime.date.today().isoformat()
    if fv is None:
        fv = _fv(code, day)
    if bv is None:
        import broker_view
        bv = broker_view.summary(code, day)
    if flow is None:
        flow = _flow(code, token)
    if chg is None:
        chg = _chg_today(code)
    if hot is None:
        hot = _recent_hot(code, day)
    hold, danta = [], []
    g = str(fv.get("grade") or "")
    if "저평가" in g:
        hold.append("💎 저평가")
    elif "고평가" in g:
        danta.append("💎 고평가")
    elif "산출" in g:
        danta.append("💎 계산 밖(적자 등)")
    ro, rs = fv.get("rel_op"), fv.get("rel_srim")
    if ro is not None and rs is not None:
        if ro >= 15 and rs >= 15:
            hold.append("①② 모두 싸다")
        elif ro <= -15 and rs <= -15:
            danta.append("①② 모두 비쌈")
    n = int(bv.get("n") or 0)
    price = fv.get("price")
    if n >= 3 and bv.get("avg") and price and (bv["avg"] / price - 1) * 100 >= 20:
        hold.append(f"증권사 {n}곳 목표 +{(bv['avg'] / price - 1) * 100:.0f}%")
    elif n == 0:
        danta.append("증권사 커버 없음")
    yoy = fv.get("op_yoy")
    t, nx = bv.get("op_this_e"), bv.get("op_next_e")
    if t and nx and t > 0 and (nx / t - 1) * 100 >= 10:
        hold.append(f"내년 이익 +{(nx / t - 1) * 100:.0f}%(증권사)")
    if yoy is not None and yoy > 10:
        hold.append(f"이익 +{yoy:.0f}%")
    elif yoy is not None and yoy < -10:
        danta.append(f"감익 {yoy:.0f}%")
    if flow.get("n"):
        fs, is_ = flow.get("frgn_streak") or 0, flow.get("inst_streak") or 0
        if fs >= 3 or is_ >= 3:
            hold.append(f"🧲 {'외국인' if fs >= 3 else '기관'} {max(fs, is_)}일 연속 순매수")
        if (flow.get("frgn20") or 0) > 0 and (flow.get("inst20") or 0) > 0:
            hold.append("🧲 20일 외국인·기관 동반 매수")
        elif (flow.get("frgn20") or 0) < 0 and (flow.get("inst20") or 0) < 0:
            danta.append("🧲 20일 외국인·기관 동반 매도")
    if hot:
        danta.append(f"📰 최근 테마 급등({hot})")
    if chg is not None and chg >= 10:
        danta.append(f"오늘 이미 +{chg:.0f}%(추격)")
    if len(danta) >= 2 and len(danta) > len(hold):
        v, e = "단타 성향 — 체크 추천", "⚡"
    elif len(hold) >= 2 and len(hold) > len(danta):
        v, e = "들고 갈 근거 있음 — 미체크", "🟢"
    else:
        v, e = "애매 — 대장 판단", "🟡"
    return {"verdict": v, "emoji": e, "hold": hold, "danta": danta}


def message(name: str, code: str, r: dict) -> str:
    L = [f"🧭 **[성향 판정] {name}({code})** — {r['emoji']} **{r['verdict']}**"]
    if r["danta"]:
        L.append("   ⚡ 단타 신호: " + " · ".join(r["danta"]))
    if r["hold"]:
        L.append("   🟢 들고 갈 근거: " + " · ".join(r["hold"]))
    L.append("   → ⚡단타 체크는 대시보드 🛡️ KIWOOM CARE에서(평단 -8% 2분이면 자동 손절) — **대장 판단이 우선**")
    return "\n".join(L)
