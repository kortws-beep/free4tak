"""monthly_env_check.py — 📅 월간 시장 환경 점검 + 봇 대응 보정 스크립트 (AI 0, 읽기 전용)
================================================================================
[이 파일이 하는 일 — 비개발자용 설명]
대장(2026-12-19 회의실):
  "트렌드 대응도 신경 써야 해 — 한 달에 한 번씩 시장 전체 환경과 우리 봇 대응 방식을
   점검하고 보정하자. 단, 휘둘리지 않도록 균형이 중요!"
매달 첫 토요일(첫 회 2027-01-09) 점검 때 실행해, 아래 숫자를 한 장짜리 마크다운 표로 뽑는다.
  ① 시장 환경: 속도(시가 갭↑ 음봉·윗꼬리·일중 변동폭 · 특징주/유튜브 카드 고점 도달일 ·
               섹터 대장 유지 기간) · 수급 주도(키움 통합 외인/기관) · 국면 날 수·날씨판 적중률
  ② 봇 대응: sbot·daybot 평균 보유일 vs 보유 중 최고가 도달일 · 트레일링 포착률 · -10%↓ 건수
  ③ 균형 판정: 평시 = 2달 연속 같은 방향일 때만 보정 제안 / 급변 달 = 1달 임시 방어 모드 경보

사용법:
  python3 scripts/monthly_env_check.py
  python3 scripts/monthly_env_check.py --month 2026-12
  python3 scripts/monthly_env_check.py --month 2026-12 --out /path/to/report.md
  python3 scripts/monthly_env_check.py --base /home/free4tak/k-bot/stock_bot
"""
import argparse
import datetime
import os
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)
_THEME_CAND = os.path.join(_PARENT, "lina_bot", "kr_theme_finance.db")
DEFAULT_BASE = (
    _PARENT
    if os.path.isfile(_THEME_CAND) and os.path.getsize(_THEME_CAND) > 0
    else "/home/free4tak/k-bot/stock_bot"
)

# 급변 경보 임계값 (전월 대비)
ALERT_GAP_BEAR_PP = 10.0     # 시가 갭↑ 날 음봉 마감 비율 급등 (+10%p↑)
ALERT_RANGE_RATIO = 1.30     # 평균 일중 변동폭 급증 (1.3배↑)
ALERT_WICK_PP = 12.0         # 특징주 D+0 윗꼬리 비율 급등 (+12%p↑)


def _ro(path: str):
    if not path or not os.path.exists(path):
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def _prev_month(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"


def _detect_latest_month(base: str) -> str:
    c = _ro(os.path.join(base, "lina_bot", "kr_theme_finance.db"))
    if not c:
        return datetime.date.today().strftime("%Y-%m")
    try:
        row = c.execute("SELECT MAX(date) FROM kr_stock_daily_data").fetchone()
        if row and row[0]:
            return str(row[0])[:7]
    except sqlite3.Error:
        pass
    finally:
        c.close()
    return datetime.date.today().strftime("%Y-%m")


def _wick_ratio(high, low, close):
    if high is None or low is None or close is None or high <= low:
        return None
    return (high - close) / (high - low) * 100.0


def _table_exists(conn, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _month_daily_speed(theme_db: str, ym: str) -> dict:
    """일봉 기반 시장 속도: 평균 일중 변동폭, 시가 갭(+2%↑) 음봉 마감 비율, 평균 윗꼬리."""
    c = _ro(theme_db)
    if not c:
        return {}
    try:
        if not _table_exists(c, "kr_stock_daily_data"):
            return {}
        pm = _prev_month(ym)
        # 전일 종가를 구하기 위해 직전월 말 10일치부터 함께 조회
        start_d = f"{pm}-20"
        end_d = f"{ym}-31"
        rows = c.execute(
            "SELECT stock_name, date, open_price, high_price, low_price, close_price "
            "FROM kr_stock_daily_data "
            "WHERE date >= ? AND date <= ? AND close_price > 0 AND open_price > 0 "
            "ORDER BY stock_name, date",
            (start_d, end_d),
        ).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        c.close()

    days = set()
    ranges = []
    gap_total = 0
    gap_bear = 0
    gap_wicks = []
    all_wicks = []
    prev_name, prev_close = None, None
    for name, dt, op, hi, lo, cl in rows:
        if name != prev_name:
            prev_name, prev_close = name, cl
            continue
        if dt[:7] == ym and prev_close and prev_close > 0:
            days.add(dt)
            if hi is not None and lo is not None and hi >= lo:
                ranges.append((hi - lo) / prev_close * 100.0)
                w = _wick_ratio(hi, lo, cl)
                if w is not None:
                    all_wicks.append(w)
            gap_pct = (op / prev_close - 1.0) * 100.0
            if gap_pct >= 2.0:
                gap_total += 1
                if cl < op:
                    gap_bear += 1
                w = _wick_ratio(hi, lo, cl)
                if w is not None:
                    gap_wicks.append(w)
        prev_close = cl

    if not days:
        return {}
    return {
        "days": len(days),
        "avg_range_pct": round(sum(ranges) / len(ranges), 2) if ranges else 0.0,
        "all_wick_pct": round(sum(all_wicks) / len(all_wicks), 1) if all_wicks else 0.0,
        "gap_n": gap_total,
        "gap_bear_pct": round(gap_bear / gap_total * 100.0, 1) if gap_total else None,
        "gap_wick_pct": round(sum(gap_wicks) / len(gap_wicks), 1) if gap_wicks else None,
    }


def _load_price_map(theme_db: str, start_d: str, end_d: str) -> tuple:
    """{stock_name: [(date, o, h, l, c), ...]}와 코드→이름 맵 반환."""
    c = _ro(theme_db)
    if not c:
        return {}, {}
    try:
        c2n = {}
        if _table_exists(c, "kr_stock_master"):
            c2n = {r[0]: r[1] for r in c.execute("SELECT code, name FROM kr_stock_master") if r[0] and r[1]}
        px = {}
        if _table_exists(c, "kr_stock_daily_data"):
            rows = c.execute(
                "SELECT stock_name, date, open_price, high_price, low_price, close_price "
                "FROM kr_stock_daily_data WHERE date >= ? AND date <= ? AND close_price > 0 "
                "ORDER BY stock_name, date",
                (start_d, end_d),
            ).fetchall()
            for nm, dt, op, hi, lo, cl in rows:
                px.setdefault(nm, []).append((dt, op or cl, hi or cl, lo or cl, cl))
        return px, c2n
    except sqlite3.Error:
        return {}, {}
    finally:
        c.close()


def _events_reaction(events: list, px: dict, c2n: dict) -> dict:
    """[(date, name, code), ...] 공개 정보 이후 D+0/D+1 윗꼬리, D+1/D+5 수익, 평균 고점 도달일(0~5)."""
    w0, w1, r1, r5, peak_days = [], [], [], [], []
    n_used = 0
    for dt, nm, cd in events:
        key = nm if nm in px else c2n.get(cd or "", "")
        series = px.get(key)
        if not series:
            continue
        idx = next((i for i, row in enumerate(series) if row[0] >= dt), None)
        if idx is None or idx >= len(series):
            continue
        # 당일(D+0)이 이벤트 날짜와 다르면 다음 거래일로 간주
        _, op0, hi0, lo0, cl0 = series[idx]
        if op0 <= 0:
            continue
        n_used += 1
        wk0 = _wick_ratio(hi0, lo0, cl0)
        if wk0 is not None:
            w0.append(wk0)
        if idx + 1 < len(series):
            _, _, hi1, lo1, cl1 = series[idx + 1]
            wk1 = _wick_ratio(hi1, lo1, cl1)
            if wk1 is not None:
                w1.append(wk1)
            r1.append((cl1 / op0 - 1.0) * 100.0)
        if idx + 5 < len(series):
            r5.append((series[idx + 5][4] / op0 - 1.0) * 100.0)
        end_idx = min(len(series) - 1, idx + 5)
        best_off, best_hi = 0, hi0
        for j in range(idx, end_idx + 1):
            if series[j][2] > best_hi:
                best_hi = series[j][2]
                best_off = j - idx
        peak_days.append(best_off)

    if not n_used:
        return {"n": 0}
    return {
        "n": n_used,
        "d0_wick_pct": round(sum(w0) / len(w0), 1) if w0 else None,
        "d1_wick_pct": round(sum(w1) / len(w1), 1) if w1 else None,
        "d1_ret_pct": round(sum(r1) / len(r1), 2) if r1 else None,
        "d5_ret_pct": round(sum(r5) / len(r5), 2) if r5 else None,
        "avg_peak_day": round(sum(peak_days) / len(peak_days), 2) if peak_days else None,
    }


def _public_info_speed(base: str, ym: str, px: dict, c2n: dict) -> dict:
    """특징주(manual_feature)와 유튜브 화면카드(mk_cards.db) 공개 이후 반응 속도."""
    out = {"feature": {"n": 0}, "card": {"n": 0}}
    nl = _ro(os.path.join(base, "intelligence", "news_ledger.db"))
    if nl:
        try:
            if _table_exists(nl, "manual_feature"):
                evs = nl.execute(
                    "SELECT date, name, code FROM manual_feature WHERE substr(date,1,7)=?",
                    (ym,),
                ).fetchall()
                out["feature"] = _events_reaction(evs, px, c2n)
        except sqlite3.Error:
            pass
        finally:
            nl.close()

    mc = _ro(os.path.join(base, "intelligence", "mk_cards.db"))
    if mc:
        try:
            if _table_exists(mc, "cards"):
                evs = mc.execute(
                    "SELECT DISTINCT date, stock, code FROM cards WHERE kind='추천' AND substr(date,1,7)=?",
                    (ym,),
                ).fetchall()
                out["card"] = _events_reaction(evs, px, c2n)
        except sqlite3.Error:
            pass
        finally:
            mc.close()
    return out


def _sector_leader_tenure(mw_db: str, ym: str) -> dict:
    """섹터 대장(leader) 연속 유지 거래일 평균 & 교체 횟수."""
    c = _ro(mw_db)
    if not c:
        return {}
    try:
        if not _table_exists(c, "sector_board"):
            return {}
        rows = c.execute(
            "SELECT grp, date, leader FROM sector_board "
            "WHERE substr(date,1,7)=? AND leader IS NOT NULL AND leader != '' "
            "ORDER BY grp, date",
            (ym,),
        ).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        c.close()

    if not rows:
        return {}
    runs = []
    switches = 0
    cur_grp, cur_ld, cur_len = None, None, 0
    for grp, _, ld in rows:
        if grp != cur_grp:
            if cur_len > 0:
                runs.append(cur_len)
            cur_grp, cur_ld, cur_len = grp, ld, 1
        elif ld == cur_ld:
            cur_len += 1
        else:
            runs.append(cur_len)
            switches += 1
            cur_ld, cur_len = ld, 1
    if cur_len > 0:
        runs.append(cur_len)
    return {
        "n_groups": len({r[0] for r in rows}),
        "n_days": len({r[1] for r in rows}),
        "avg_tenure_days": round(sum(runs) / len(runs), 2) if runs else 0.0,
        "switches": switches,
    }


def _kiwoom_flow_summary(flow_db: str, ym: str) -> dict:
    """키움 통합(KRX+NXT) 기관·외국인 순매수 우세 요약."""
    c = _ro(flow_db)
    if not c:
        return {}
    try:
        if not _table_exists(c, "flow"):
            return {}
        row = c.execute(
            "SELECT COUNT(*), COUNT(DISTINCT date), "
            "SUM(COALESCE(frgn,0)), SUM(CASE WHEN COALESCE(frgn,0) > 0 THEN 1 ELSE 0 END), "
            "SUM(COALESCE(inst,0)), SUM(CASE WHEN COALESCE(inst,0) > 0 THEN 1 ELSE 0 END) "
            "FROM flow WHERE substr(date,1,7)=?",
            (ym,),
        ).fetchone()
    except sqlite3.Error:
        return {}
    finally:
        c.close()
    if not row or not row[0]:
        return {}
    tot, days, fsum, fpos, isum, ipos = row
    return {
        "rows": tot,
        "days": days,
        "frgn_sum": int(fsum or 0),
        "frgn_pos_pct": round(fpos / tot * 100.0, 1),
        "inst_sum": int(isum or 0),
        "inst_pos_pct": round(ipos / tot * 100.0, 1),
    }


def _regime_and_weather(leader_db: str, mw_db: str, ym: str) -> dict:
    """국면(상승≥55 / 혼조35~55 / 하락<35) 날 수 & 날씨판(stock_total) vs KOSPI 당일 적중률."""
    out = {"up": 0, "mid": 0, "down": 0, "weather_n": 0, "weather_hit_pct": None, "by_state": {}}
    idx_chg = {}
    lc = _ro(leader_db)
    if lc:
        try:
            if _table_exists(lc, "market_regime"):
                for (b,) in lc.execute(
                    "SELECT breadth FROM market_regime WHERE substr(date,1,7)=? AND breadth IS NOT NULL",
                    (ym,),
                ).fetchall():
                    if b >= 55:
                        out["up"] += 1
                    elif b >= 35:
                        out["mid"] += 1
                    else:
                        out["down"] += 1
            if _table_exists(lc, "market_index"):
                for dt, chg in lc.execute(
                    "SELECT date, chg FROM market_index WHERE idx='KOSPI' AND substr(date,1,7)=?",
                    (ym,),
                ).fetchall():
                    if chg is not None:
                        idx_chg[dt] = float(chg)
        except sqlite3.Error:
            pass
        finally:
            lc.close()

    mc = _ro(mw_db)
    if mc:
        try:
            if _table_exists(mc, "board_daily"):
                rows = mc.execute(
                    "SELECT date, state FROM board_daily WHERE layer='stock_total' AND substr(date,1,7)=?",
                    (ym,),
                ).fetchall()
                hits = 0
                tot = 0
                by_st = {}
                for dt, st in rows:
                    if dt not in idx_chg or not st:
                        continue
                    chg = idx_chg[dt]
                    key = next((k for k in ("쉼", "방어", "보통", "공격") if k in st), st)
                    by_st.setdefault(key, []).append(chg)
                    tot += 1
                    if (key in ("쉼", "방어") and chg <= 0) or (key in ("보통", "공격") and chg >= 0):
                        hits += 1
                out["weather_n"] = tot
                out["weather_hit_pct"] = round(hits / tot * 100.0, 1) if tot else None
                out["by_state"] = {
                    k: {"n": len(v), "avg_kospi": round(sum(v) / len(v), 2)}
                    for k, v in by_st.items()
                }
        except sqlite3.Error:
            pass
        finally:
            mc.close()
    return out


def _bot_response(trade_db: str, ym: str, px: dict, c2n: dict) -> dict:
    """봇 매도 완료 건(리나 이관 제외): 보유일 vs 최고가 도달일, 트레일링 포착률, -10%↓ 건수."""
    c = _ro(trade_db)
    if not c:
        return {"n": 0}
    try:
        if not _table_exists(c, "trades"):
            return {"n": 0}
        rows = c.execute(
            "SELECT code, stock_name, buy_price, buy_time, sell_price, sell_time, "
            "profit_rate, COALESCE(sell_reason,''), hold_days "
            "FROM trades WHERE sell_time IS NOT NULL AND substr(sell_time,1,7)=? "
            "AND COALESCE(sell_reason,'') NOT LIKE '%리나%'",
            (ym,),
        ).fetchall()
    except sqlite3.Error:
        return {"n": 0}
    finally:
        c.close()

    if not rows:
        return {"n": 0}

    wins = 0
    rets = []
    hold_days = []
    peak_days = []
    capture = []
    deep_loss = 0
    for code, nm, bp, bt, sp, st, pr, _, hd in rows:
        if pr is None and bp and sp:
            pr = (sp / bp - 1.0) * 100.0
        pr = float(pr or 0.0)
        rets.append(pr)
        if pr > 0:
            wins += 1
        if pr <= -10.0:
            deep_loss += 1
        bd, sd = str(bt or "")[:10], str(st or "")[:10]
        if hd is not None:
            hold_days.append(int(hd))
        elif bd and sd:
            try:
                hold_days.append(max(0, (datetime.date.fromisoformat(sd) - datetime.date.fromisoformat(bd)).days))
            except ValueError:
                pass
        key = nm if nm in px else c2n.get(code or "", "")
        series = px.get(key)
        if series and bp and bp > 0 and bd and sd:
            window = [r for r in series if bd <= r[0] <= sd]
            if window:
                best_i, best_hi = 0, window[0][2]
                for i, r in enumerate(window):
                    if r[2] > best_hi:
                        best_hi = r[2]
                        best_i = i
                peak_days.append(best_i)
                max_gain = (best_hi / bp - 1.0) * 100.0
                if pr > 0 and max_gain > 0:
                    capture.append(min(100.0, pr / max_gain * 100.0))

    n = len(rows)
    return {
        "n": n,
        "win_pct": round(wins / n * 100.0, 1),
        "avg_ret_pct": round(sum(rets) / n, 2),
        "avg_hold_days": round(sum(hold_days) / len(hold_days), 2) if hold_days else 0.0,
        "avg_peak_day": round(sum(peak_days) / len(peak_days), 2) if peak_days else None,
        "trail_capture_pct": round(sum(capture) / len(capture), 1) if capture else None,
        "deep_loss_n": deep_loss,
    }


def _check_alerts(cur: dict, prev: dict) -> list:
    """전월 대비 급변 경보 판별 (아라 2단 균형 장치)."""
    alerts = []
    cs, ps = cur.get("speed") or {}, prev.get("speed") or {}
    if cs.get("gap_bear_pct") is not None and ps.get("gap_bear_pct") is not None:
        diff = cs["gap_bear_pct"] - ps["gap_bear_pct"]
        if diff >= ALERT_GAP_BEAR_PP:
            alerts.append(f"시가 갭↑ 음봉 마감 비율 급등 ({ps['gap_bear_pct']}% → {cs['gap_bear_pct']}%, +{diff:.1f}%p)")
    if cs.get("avg_range_pct") and ps.get("avg_range_pct"):
        ratio = cs["avg_range_pct"] / ps["avg_range_pct"]
        if ratio >= ALERT_RANGE_RATIO:
            alerts.append(f"평균 일중 변동폭 급증 ({ps['avg_range_pct']}% → {cs['avg_range_pct']}%, {ratio:.2f}배)")
    cf = (cur.get("info") or {}).get("feature") or {}
    pf = (prev.get("info") or {}).get("feature") or {}
    if cf.get("d0_wick_pct") is not None and pf.get("d0_wick_pct") is not None:
        diff = cf["d0_wick_pct"] - pf["d0_wick_pct"]
        if diff >= ALERT_WICK_PP:
            alerts.append(f"특징주 D+0 윗꼬리 비율 급등 ({pf['d0_wick_pct']}% → {cf['d0_wick_pct']}%, +{diff:.1f}%p)")
    return alerts


def collect_month(base: str, ym: str) -> dict:
    """한 달치 모든 지표를 읽기 전용으로 집계해 dict로 반환."""
    theme_db = os.path.join(base, "lina_bot", "kr_theme_finance.db")
    leader_db = os.path.join(base, "lina_bot", "three_month_leader_log.db")
    mw_db = os.path.join(base, "intelligence", "money_weather.db")
    flow_db = os.path.join(base, "intelligence", "kiwoom_flow.db")

    # 앞뒤 여유(보유 구간·D+5 수익 계산용)
    pm = _prev_month(ym)
    ny, nm = (int(ym[:4]) + 1, 1) if int(ym[5:7]) == 12 else (int(ym[:4]), int(ym[5:7]) + 1)
    px, c2n = _load_price_map(theme_db, f"{pm}-01", f"{ny}-{nm:02d}-15")

    return {
        "month": ym,
        "speed": _month_daily_speed(theme_db, ym),
        "info": _public_info_speed(base, ym, px, c2n),
        "sector": _sector_leader_tenure(mw_db, ym),
        "flow": _kiwoom_flow_summary(flow_db, ym),
        "regime": _regime_and_weather(leader_db, mw_db, ym),
        "sbot": _bot_response(os.path.join(base, "sbot_trade_history.db"), ym, px, c2n),
        "daybot": _bot_response(os.path.join(base, "daybot_trade_history.db"), ym, px, c2n),
    }


def _fmt(val, suffix=""):
    return "—" if val is None else f"{val}{suffix}"


def render_markdown(cur: dict, prev: dict) -> str:
    alerts = _check_alerts(cur, prev)
    cm, pm = cur["month"], prev["month"]
    cs, ps = cur["speed"], prev["speed"]
    cf, pf = cur["info"]["feature"], prev["info"]["feature"]
    cc, pc = cur["info"]["card"], prev["info"]["card"]
    cr, pr = cur["regime"], prev["regime"]
    cfl, pfl = cur["flow"], prev["flow"]
    csc, psc = cur["sector"], prev["sector"]

    lines = [
        f"# 📅 월간 시장 환경 점검 & 봇 대응 리포트 ({cm} vs {pm})",
        "",
        f"- **생성:** `scripts/monthly_env_check.py` (AI 0 · 읽기 전용) · **실행 시각:** `{datetime.datetime.now().strftime('%Y-%m-%d %H:%M KST')}`",
        "",
        "## ① 시장 환경 — 속도 · 수급 · 국면",
        "",
        f"| 지표 | {pm} (전월) | {cm} (당월) | 비고 |",
        "|---|---:|---:|---|",
        f"| 일봉 거래일 수 | {_fmt(ps.get('days'),'일')} | {_fmt(cs.get('days'),'일')} | `kr_stock_daily_data` |",
        f"| 평균 일중 변동폭 `(고-저)/전일종가` | {_fmt(ps.get('avg_range_pct'),'%')} | {_fmt(cs.get('avg_range_pct'),'%')} | 클수록 흔들림 큼 |",
        f"| 전체 평균 윗꼬리 비율 | {_fmt(ps.get('all_wick_pct'),'%')} | {_fmt(cs.get('all_wick_pct'),'%')} | `(고-종)/(고-저)` |",
        f"| **시가 갭 +2%↑ 음봉 마감 비율** | {_fmt(ps.get('gap_bear_pct'),'%')} ({ps.get('gap_n',0)}건) | {_fmt(cs.get('gap_bear_pct'),'%')} ({cs.get('gap_n',0)}건) | 높을수록 추격 위험↑ |",
        f"| 시가 갭 +2%↑ 평균 윗꼬리 | {_fmt(ps.get('gap_wick_pct'),'%')} | {_fmt(cs.get('gap_wick_pct'),'%')} | 장중 차익실현 속도 |",
        f"| **특징주 D+0 / D+1 윗꼬리** | {_fmt(pf.get('d0_wick_pct'),'%')} / {_fmt(pf.get('d1_wick_pct'),'%')} ({pf.get('n',0)}건) | {_fmt(cf.get('d0_wick_pct'),'%')} / {_fmt(cf.get('d1_wick_pct'),'%')} ({cf.get('n',0)}건) | `manual_feature` |",
        f"| 특징주 D+5 평균수익 / 고점일 | {_fmt(pf.get('d5_ret_pct'),'%')} / D+{_fmt(pf.get('avg_peak_day'))} | {_fmt(cf.get('d5_ret_pct'),'%')} / D+{_fmt(cf.get('avg_peak_day'))} | D+0~5 중 최고가 날 |",
        f"| **유튜브 카드 D+0 / D+1 윗꼬리** | {_fmt(pc.get('d0_wick_pct'),'%')} / {_fmt(pc.get('d1_wick_pct'),'%')} ({pc.get('n',0)}건) | {_fmt(cc.get('d0_wick_pct'),'%')} / {_fmt(cc.get('d1_wick_pct'),'%')} ({cc.get('n',0)}건) | `mk_cards(추천)` |",
        f"| 유튜브 카드 D+5 수익 / 고점일 | {_fmt(pc.get('d5_ret_pct'),'%')} / D+{_fmt(pc.get('avg_peak_day'))} | {_fmt(cc.get('d5_ret_pct'),'%')} / D+{_fmt(cc.get('avg_peak_day'))} | D+0~5 중 최고가 날 |",
        f"| **섹터 대장 평균 유지 기간** | {_fmt(psc.get('avg_tenure_days'),'일')} (교체 {_fmt(psc.get('switches',0),'회')}) | {_fmt(csc.get('avg_tenure_days'),'일')} (교체 {_fmt(csc.get('switches',0),'회')}) | `sector_board` |",
        f"| 키움 통합 외국인 양수 비율 | {_fmt(pfl.get('frgn_pos_pct'),'%')} | {_fmt(cfl.get('frgn_pos_pct'),'%')} | `kiwoom_flow` (KRX+NXT) |",
        f"| 키움 통합 기관 양수 비율 | {_fmt(pfl.get('inst_pos_pct'),'%')} | {_fmt(cfl.get('inst_pos_pct'),'%')} | `kiwoom_flow` (KRX+NXT) |",
        f"| 국면 (상승/혼조/하락 날 수) | {pr['up']}/{pr['mid']}/{pr['down']} | {cr['up']}/{cr['mid']}/{cr['down']} | `market_regime` |",
        f"| 날씨판 적중률 (vs KOSPI) | {_fmt(pr.get('weather_hit_pct'),'%')} ({pr.get('weather_n',0)}일) | {_fmt(cr.get('weather_hit_pct'),'%')} ({cr.get('weather_n',0)}일) | 방어/쉼≤0 · 보통/공격≥0 |",
        "",
        "## ② 봇 대응 점검 (매도 완료 · 리나 이관 제외)",
        "",
        "| 봇 (월) | 건수 | 승률 | 평균수익 | 평균보유일 | 최고가도달일 | 트레일링 포착률 | `-10%↓` 건수 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for label, b in [(f"sbot ({pm})", prev["sbot"]), (f"sbot ({cm})", cur["sbot"]),
                     (f"daybot ({pm})", prev["daybot"]), (f"daybot ({cm})", cur["daybot"])]:
        if not b.get("n"):
            lines.append(f"| {label} | 0 | — | — | — | — | — | — |")
        else:
            lines.append(
                f"| {label} | {b['n']} | {b['win_pct']}% | {b['avg_ret_pct']:+.2f}% | "
                f"{b['avg_hold_days']}일 | D+{_fmt(b.get('avg_peak_day'))} | "
                f"{_fmt(b.get('trail_capture_pct'),'%')} | {b['deep_loss_n']}건 |"
            )

    lines += ["", "## ③ 균형 장치 판정 (휘둘림 방지)"]
    if alerts:
        lines.append("")
        lines.append("> ⚠️ **급변 경보 후보 감지** — 전월 대비 지표가 크게 튀었어요. 대장 OK 시 **1달 임시 방어 모드** 제안 검토!")
        for a in alerts:
            lines.append(f"- {a}")
    else:
        lines.append("")
        lines.append("- **평시 범위** (전월 대비 급변 경보 없음) → 규칙 보정은 **2달 연속 같은 방향**일 때만 대장 OK로 제안.")
    lines += [
        "",
        "## ④ 아라 해석 · 대장 결정 칸 (회의 때 작성)",
        "- **이번 달 버릴 것 1개:** ",
        "- **이번 달 살릴 것 1개:** ",
        "- **대장 결정:** `☐ 현행 유지`  `☐ 임시 방어`  `☐ 보정 진행`",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="월간 시장 환경 점검 + 봇 대응 리포트(AI 0, 읽기 전용)")
    ap.add_argument("--month", help="점검 월 (YYYY-MM). 생략 시 최신 데이터 월.")
    ap.add_argument("--base", default=DEFAULT_BASE, help="stock_bot 루트 폴더 (읽기 전용).")
    ap.add_argument("--out", help="마크다운 저장 경로. 생략 시 화면 출력.")
    args = ap.parse_args(argv)

    ym = args.month or _detect_latest_month(args.base)
    pm = _prev_month(ym)
    cur = collect_month(args.base, ym)
    prev = collect_month(args.base, pm)
    md = render_markdown(cur, prev)

    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"✅ 월간 점검 리포트 저장: {args.out}")
    else:
        print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
