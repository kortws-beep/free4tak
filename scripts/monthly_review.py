"""
monthly_review.py — 📊 월간 통합 점검 '모델' 1차 통합본 (AI 0 · 읽기 전용)
================================================================================================
2026-12-22 아라 (대장·누리 #22):
  목적: 개별 점검 8개를 나열하는 게 아니라, 전체를 조망해서
        "구조적인 틈 · 진행상 문제 · 개선점 · 아이디어"를 도출하는 AI 0 표준 틀.
  원칙:
    - 기존 `scripts/monthly_env_check.py`를 중심으로 나머지 7개 점검을 같은 꼴(contract)로 끼운다.
    - 표본이 모자라면 숫자를 지어내지 않고 '표본 부족'으로 정직하게 표시한다.
    - 지난달 JSON(`YYYY-MM_월간통합점검.json`)을 읽어 3개월 추세·'나쁨 2달 연속'을 자동 판정한다.
    - 진짜 DB에는 절대 쓰지 않는다(전부 `?mode=ro`).

실행:
  venv/bin/python3 scripts/monthly_review.py --month 2026-12 \
      --out-dir /home/free4tak/다운로드/아라/월간점검
"""
import argparse
import collections
import datetime
import json
import math
import os
import re
import sqlite3
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import data_check as DC  # noqa: E402
import monthly_env_check as MEC  # noqa: E402

DEFAULT_BASE = MEC.DEFAULT_BASE
DEFAULT_ARA_DIR = "/home/free4tak/다운로드/아라"
DEFAULT_OUT_DIR = os.path.join(DEFAULT_ARA_DIR, "월간점검")

# 월간 수익 목표 (12-16 대장 기준, 시드 비례 — 필요 시 CLI 인자/JSON으로 변경)
DEFAULT_TARGETS = {
    "daybot": 400_000,
    "sbot": 620_000,
    "kiwoom": 8_000_000,
}

SIGNAL = {"좋음": "🟢", "보통": "🟡", "나쁨": "🔴", "표본 부족": "⚪"}
VERDICT_RANK = {"좋음": 2, "보통": 1, "나쁨": 0, "표본 부족": None}
HAIKU55_CUTOFF = "2026-12-21 15:52"


def _ro(path: str):
    if not path or not os.path.exists(path) or os.path.getsize(path) == 0:
        return None
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)


def _tbl(con, name: str) -> bool:
    return con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone() is not None


def _shift_month(ym: str, delta: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7])
    tot = y * 12 + (m - 1) + delta
    return f"{tot // 12}-{tot % 12 + 1:02d}"


def _won(v) -> str:
    if v is None:
        return "—"
    n = int(round(float(v)))
    sign = "+" if n > 0 else ("-" if n < 0 else "")
    a = abs(n)
    if a >= 10000:
        return f"{sign}{a / 10000:,.1f}만"
    return f"{sign}{a:,}원"


def _pearson(xs: list, ys: list):
    if len(xs) < 5 or len(xs) != len(ys):
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    dx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    dy = math.sqrt(sum((y - my) ** 2 for y in ys))
    if dx == 0 or dy == 0:
        return None
    return round(num / (dx * dy), 3)


def _make_check(cid: str, title: str, easy: str, metrics: dict, n: int,
                verdict: str, note: str = "", headline=None) -> dict:
    if verdict not in SIGNAL:
        verdict = "표본 부족"
    return {
        "id": cid,
        "title": title,
        "easy": easy,
        "metrics": metrics,
        "n": int(n or 0),
        "verdict": verdict,
        "signal": SIGNAL[verdict],
        "note": note,
        "headline": headline,  # (metric_key, label, unit, direction: higher_better|lower_better)
    }


def _load_daily_pnl_by_bot(base: str, ym: str) -> dict:
    """{date: {'sbot': krw, 'daybot': krw, 'kiwoom': krw}}"""
    out = collections.defaultdict(lambda: {"sbot": 0.0, "daybot": 0.0, "kiwoom": 0.0})
    con = _ro(os.path.join(base, "master_trades.db"))
    if con:
        try:
            if _tbl(con, "master_trades"):
                for bt, st, pnl in con.execute(
                    "SELECT bot_type, substr(sell_time,1,10), COALESCE(profit_krw,0) "
                    "FROM master_trades WHERE substr(sell_time,1,7)=?",
                    (ym,),
                ):
                    if bt in ("sbot", "daybot") and st:
                        out[st][bt] += float(pnl or 0.0)
        except sqlite3.Error:
            pass
        finally:
            con.close()
    con = _ro(os.path.join(base, "intelligence", "manual_daily.db"))
    if con:
        try:
            if _tbl(con, "daily_total"):
                for dt, pnl in con.execute(
                    "SELECT date, COALESCE(pnl,0) FROM daily_total WHERE broker='키움' AND substr(date,1,7)=?",
                    (ym,),
                ):
                    if dt:
                        out[dt]["kiwoom"] += float(pnl or 0.0)
        except sqlite3.Error:
            pass
        finally:
            con.close()
    return dict(out)


def _load_market_index_map(base: str, ym: str) -> dict:
    """{date: {'KOSPI': chg_pct, 'KOSDAQ': chg_pct}}"""
    con = _ro(os.path.join(base, "lina_bot", "three_month_leader_log.db"))
    if not con:
        return {}
    try:
        if not _tbl(con, "market_index"):
            return {}
        rows = con.execute(
            "SELECT date, idx, chg FROM market_index WHERE substr(date,1,7)=? ORDER BY date",
            (ym,),
        ).fetchall()
    except sqlite3.Error:
        return {}
    finally:
        con.close()
    out = collections.defaultdict(dict)
    for dt, nm, chg in rows:
        if chg is None:
            continue
        k = str(nm or "").upper()
        if k in ("KOSPI", "KOSDAQ"):
            out[dt][k] = float(chg)
    return dict(out)


def _load_regime_map(base: str, ym: str) -> dict:
    con = _ro(os.path.join(base, "lina_bot", "three_month_leader_log.db"))
    if not con:
        return {}
    try:
        if not _tbl(con, "market_regime"):
            return {}
        return {d: float(b) for d, b in con.execute(
            "SELECT date, breadth FROM market_regime WHERE substr(date,1,7)=?", (ym,)
        ) if b is not None}
    except sqlite3.Error:
        return {}
    finally:
        con.close()


# ============================================================
# 8개 점검 함수 (Checks)
# ============================================================
def check_env_speed(ctx: dict) -> dict:
    cur, prev = ctx["env_cur"], ctx["env_prev"]
    cs = cur.get("speed") or {}
    cf = (cur.get("info") or {}).get("feature") or {}
    cc = (cur.get("info") or {}).get("card") or {}
    csc = cur.get("sector") or {}
    cfl = cur.get("flow") or {}
    alerts = MEC._check_alerts(cur, prev) if prev else []
    n = int(cs.get("days") or 0)
    gb = cs.get("gap_bear_pct")
    if n < 5 or gb is None:
        v = "표본 부족"
    elif alerts or gb >= 70:
        v = "나쁨"
    elif gb >= 55:
        v = "보통"
    else:
        v = "좋음"
    note = ("급변 경보: " + " / ".join(alerts)) if alerts else (
        f"갭+2%↑ 음봉 {gb}% (높을수록 추격 불리)" if gb is not None else "일봉 없음"
    )
    return _make_check(
        "env_speed", "① 시장 환경 · 속도",
        "시장이 얼마나 빨라졌나(갭↑음봉·윗꼬리·변동폭·섹터 대장 유지일)",
        {
            "days": n,
            "avg_range_pct": cs.get("avg_range_pct"),
            "gap_bear_pct": gb,
            "gap_n": cs.get("gap_n", 0),
            "feature_d0_wick": cf.get("d0_wick_pct"),
            "feature_peak_day": cf.get("avg_peak_day"),
            "card_d0_wick": cc.get("d0_wick_pct"),
            "sector_tenure_days": csc.get("avg_tenure_days"),
            "frgn_pos_pct": cfl.get("frgn_pos_pct"),
            "inst_pos_pct": cfl.get("inst_pos_pct"),
            "alerts": alerts,
        },
        n, v, note,
        headline=("gap_bear_pct", "갭↑음봉%", "%", "lower_better"),
    )


def check_bot_response(ctx: dict) -> dict:
    cur = ctx["env_cur"]
    sb, db = cur.get("sbot") or {}, cur.get("daybot") or {}
    n = int(sb.get("n") or 0) + int(db.get("n") or 0)
    deep = int(sb.get("deep_loss_n") or 0) + int(db.get("deep_loss_n") or 0)
    trails = [x.get("trail_capture_pct") for x in (sb, db) if x.get("trail_capture_pct") is not None]
    avg_trail = round(sum(trails) / len(trails), 1) if trails else None
    if n < 5:
        v = "표본 부족"
    elif deep >= 3 or (avg_trail is not None and avg_trail < 35):
        v = "나쁨"
    elif deep >= 1 or (avg_trail is not None and avg_trail < 50):
        v = "보통"
    else:
        v = "좋음"
    note = f"sbot {sb.get('n',0)}건({sb.get('avg_ret_pct','—')}%) · daybot {db.get('n',0)}건({db.get('avg_ret_pct','—')}%) · -10%↓ {deep}건"
    return _make_check(
        "bot_response", "② 봇 대응 속도",
        "보유일 vs 최고가 도달일 · 트레일링 포착률 · 큰 손절(-10%↓)",
        {
            "sbot_n": sb.get("n", 0), "sbot_win_pct": sb.get("win_pct"), "sbot_avg_ret": sb.get("avg_ret_pct"),
            "sbot_hold_days": sb.get("avg_hold_days"), "sbot_peak_day": sb.get("avg_peak_day"),
            "sbot_trail_pct": sb.get("trail_capture_pct"), "sbot_deep_n": sb.get("deep_loss_n", 0),
            "daybot_n": db.get("n", 0), "daybot_win_pct": db.get("win_pct"), "daybot_avg_ret": db.get("avg_ret_pct"),
            "daybot_hold_days": db.get("avg_hold_days"), "daybot_peak_day": db.get("avg_peak_day"),
            "daybot_trail_pct": db.get("trail_capture_pct"), "daybot_deep_n": db.get("deep_loss_n", 0),
            "avg_trail_pct": avg_trail, "deep_loss_n": deep,
        },
        n, v, note,
        headline=("avg_trail_pct", "트레일링%", "%", "higher_better"),
    )


def check_monthly_targets(ctx: dict) -> dict:
    daily = ctx["daily_pnl"]
    targets = ctx["targets"]
    s_pnl = sum(v["sbot"] for v in daily.values())
    d_pnl = sum(v["daybot"] for v in daily.values())
    k_pnl = sum(v["kiwoom"] for v in daily.values())
    bot_pnl = s_pnl + d_pnl
    bot_tgt = targets["sbot"] + targets["daybot"]
    bot_pct = round(bot_pnl / bot_tgt * 100.0, 1) if bot_tgt > 0 else None
    k_pct = round(k_pnl / targets["kiwoom"] * 100.0, 1) if targets["kiwoom"] > 0 else None
    tot_pnl = bot_pnl + k_pnl
    tot_tgt = bot_tgt + targets["kiwoom"]
    tot_pct = round(tot_pnl / tot_tgt * 100.0, 1) if tot_tgt > 0 else None
    days_n = len(daily)
    if days_n == 0:
        v = "표본 부족"
    elif bot_pnl >= bot_tgt * 0.8:
        v = "좋음"
    elif bot_pnl >= 0:
        v = "보통"
    else:
        v = "나쁨"
    note = f"봇 {_won(bot_pnl)}/{_won(bot_tgt)}({bot_pct}%) · 키움 {_won(k_pnl)}/{_won(targets['kiwoom'])}({k_pct}%)"
    return _make_check(
        "monthly_targets", "③ 월 수익 목표 달성률",
        "daybot(40만) · sbot(62만) · 키움(800만) 목표 대비 이달 실현손익",
        {
            "sbot_pnl": int(round(s_pnl)), "sbot_target": targets["sbot"],
            "daybot_pnl": int(round(d_pnl)), "daybot_target": targets["daybot"],
            "bot_pnl": int(round(bot_pnl)), "bot_target": bot_tgt, "bot_pct": bot_pct,
            "kiwoom_pnl": int(round(k_pnl)), "kiwoom_target": targets["kiwoom"], "kiwoom_pct": k_pct,
            "total_pnl": int(round(tot_pnl)), "total_target": tot_tgt, "total_pct": tot_pct,
            "trade_days": days_n,
        },
        days_n, v, note,
        headline=("bot_pct", "봇 목표%", "%", "higher_better"),
    )


def check_intraday_weather(ctx: dict) -> dict:
    base, ym = ctx["base"], ctx["month"]
    idx_map = ctx["idx_map"]
    con = _ro(os.path.join(base, "intelligence", "money_weather.db"))
    live_rows, obs_rows = [], []
    if con:
        try:
            if _tbl(con, "intraday_weather"):
                rows = con.execute(
                    "SELECT date, at, trigger_type, prev_state, new_state, kospi200_dd, kosdaq150_dd, mode "
                    "FROM intraday_weather WHERE substr(date,1,7)=? ORDER BY date, at",
                    (ym,),
                ).fetchall()
                for r in rows:
                    item = {
                        "date": r[0], "at": r[1], "type": r[2], "prev": r[3], "new": r[4],
                        "k200_dd": r[5], "kq150_dd": r[6], "mode": r[7] or "",
                    }
                    # 마감 지수 대비 적중 여부 추정 (마감 <= -0.5%면 방어 맞음, 반등 +0.5%↑면 오경보 후보)
                    kp = (idx_map.get(r[0]) or {}).get("KOSPI")
                    kq = (idx_map.get(r[0]) or {}).get("KOSDAQ")
                    item["kospi_close"] = round(kp, 2) if kp is not None else None
                    item["kosdaq_close"] = round(kq, 2) if kq is not None else None
                    if kp is not None or kq is not None:
                        vals = [x for x in (kp, kq) if x is not None]
                        item["hit"] = min(vals) <= -0.5
                    else:
                        item["hit"] = None
                    if item["mode"] == "실전":
                        live_rows.append(item)
                    else:
                        obs_rows.append(item)
        except sqlite3.Error:
            pass
        finally:
            con.close()

    n_live = len(live_rows)
    judged = [r for r in live_rows if r["hit"] is not None]
    hits = sum(1 for r in judged if r["hit"])
    misses = len(judged) - hits
    hit_pct = round(hits / len(judged) * 100.0, 1) if judged else None
    if n_live < 5:
        v = "표본 부족"
    elif hit_pct is not None and hit_pct >= 65:
        v = "좋음"
    elif hit_pct is not None and hit_pct >= 45:
        v = "보통"
    else:
        v = "나쁨"
    note = f"실전 {n_live}회(적중 {hits} · 오경보 {misses}) / 관찰 {len(obs_rows)}회"
    return _make_check(
        "intraday_weather", "④ 장중 날씨 실전 적중",
        "장중 방어/쉼이 걸린 날 실제로 마감까지 약했나(오경보 수)",
        {
            "live_n": n_live, "obs_n": len(obs_rows),
            "hit_n": hits, "miss_n": misses, "hit_pct": hit_pct,
            "live_events": live_rows, "obs_events": obs_rows,
        },
        n_live, v, note,
        headline=("hit_pct", "실전적중%", "%", "higher_better"),
    )


def check_morning_weather(ctx: dict) -> dict:
    reg = (ctx["env_cur"].get("regime") or {})
    idx_map = ctx["idx_map"]
    div_days = 0
    cmp_days = 0
    for d, v in idx_map.items():
        if "KOSPI" in v and "KOSDAQ" in v:
            cmp_days += 1
            if abs(v["KOSPI"] - v["KOSDAQ"]) >= 1.0:
                div_days += 1
    div_pct = round(div_days / cmp_days * 100.0, 1) if cmp_days else None
    hit = reg.get("weather_hit_pct")
    wn = int(reg.get("weather_n") or 0)
    if wn < 5 or hit is None:
        v = "표본 부족"
    elif hit >= 60:
        v = "좋음"
    elif hit >= 48:
        v = "보통"
    else:
        v = "나쁨"
    note = f"적중 {hit}%({wn}일) · 국면 상/혼/하 {reg.get('up',0)}/{reg.get('mid',0)}/{reg.get('down',0)} · 양시장 1%p↑ 괴리 {div_pct}%"
    return _make_check(
        "morning_weather", "⑤ 아침 날씨판 적중 & 시장 괴리",
        "아침 날씨판 적중률 + 코스피·코스닥이 1%p↑ 엇갈린 날 비율(분리 근거)",
        {
            "weather_hit_pct": hit, "weather_n": wn,
            "regime_up": reg.get("up", 0), "regime_mid": reg.get("mid", 0), "regime_down": reg.get("down", 0),
            "diverge_1pp_days": div_days, "cmp_days": cmp_days, "diverge_1pp_pct": div_pct,
        },
        wn, v, note,
        headline=("weather_hit_pct", "날씨적중%", "%", "higher_better"),
    )


def check_source_perf(ctx: dict) -> dict:
    base, ym = ctx["base"], ctx["month"]
    reg_map = ctx["regime_map"]
    # daybot morning_picks_history 날짜별 고무공/반도체/반작용 코드 집합
    pick_src = {}
    pc = _ro(os.path.join(base, "intelligence", "morning_picks_history.db"))
    if pc:
        try:
            if _tbl(pc, "picks"):
                for dt, raw in pc.execute("SELECT date, data FROM picks WHERE substr(date,1,7)=?", (ym,)):
                    try:
                        obj = json.loads(raw or "{}")
                    except ValueError:
                        continue
                    mp = {}
                    for r in obj.get("rubber") or []:
                        if r.get("code"):
                            mp[r["code"]] = "고무공"
                    for r in (obj.get("semi") or {}).get("good") or []:
                        if r.get("code"):
                            mp.setdefault(r["code"], "반도체")
                    for r in (obj.get("counter") or {}).get("good") or []:
                        if r.get("code"):
                            mp.setdefault(r["code"], "반작용")
                    pick_src[dt] = mp
        except sqlite3.Error:
            pass
        finally:
            pc.close()

    def _reg_lbl(dt):
        b = reg_map.get(dt)
        if b is None:
            return "미상"
        return "하락(<35%)" if b < 35 else ("횡보(35~50%)" if b < 50 else "상승(≥50%)")

    stats = collections.defaultdict(list)
    by_reg = collections.defaultdict(lambda: collections.defaultdict(list))
    total_n = 0
    for bot, db_name in (("sbot", "sbot_trade_history.db"), ("daybot", "daybot_trade_history.db")):
        con = _ro(os.path.join(base, db_name))
        if not con:
            continue
        try:
            if not _tbl(con, "trades"):
                continue
            for code, btime, stime, pr, btag in con.execute(
                "SELECT code, buy_time, sell_time, profit_rate, buy_tag FROM trades "
                "WHERE sell_time IS NOT NULL AND substr(sell_time,1,7)=? AND profit_rate IS NOT NULL",
                (ym,),
            ):
                bday = str(btime or "")[:10]
                src = str(btag or "기타").strip() or "기타"
                if bot == "daybot" and src == "swing":
                    sub = (pick_src.get(bday) or {}).get(code)
                    src = f"스윙({sub})" if sub else "스윙(기타)"
                label = f"{bot}:{src}"
                r = float(pr)
                stats[label].append(r)
                by_reg[_reg_lbl(bday)][label].append(r)
                total_n += 1
        except sqlite3.Error:
            pass
        finally:
            con.close()

    summary = {}
    for k, rs in sorted(stats.items(), key=lambda x: -len(x[1])):
        summary[k] = {
            "n": len(rs),
            "win_pct": round(sum(1 for x in rs if x > 0) / len(rs) * 100.0, 1),
            "avg_pct": round(sum(rs) / len(rs), 2),
        }
    reg_matrix = {
        rg: {k: {"n": len(vs), "avg_pct": round(sum(vs) / len(vs), 2)} for k, vs in mp.items()}
        for rg, mp in by_reg.items()
    }
    if total_n < 5:
        v = "표본 부족"
    else:
        pos = sum(1 for s in summary.values() if s["avg_pct"] > 0)
        v = "좋음" if pos >= len(summary) * 0.6 else ("보통" if pos > 0 else "나쁨")
    note = f"청산 {total_n}건 · 소스 {len(summary)}종"
    return _make_check(
        "source_perf", "⑥ 소스별 · 국면별 성적",
        "sbot buy_tag · daybot(고무공/반도체/반작용/자사주) 국면별 실전 성적",
        {"by_source": summary, "by_regime": reg_matrix, "total_n": total_n},
        total_n, v, note,
    )


def check_sbot_ai(ctx: dict) -> dict:
    base, ym = ctx["base"], ctx["month"]
    # 1) sbot_ai_cache.db 점수 분포
    scores = []
    con = _ro(os.path.join(base, "sbot_ai_cache.db"))
    if con:
        try:
            if _tbl(con, "ai_cache"):
                scores = [int(r[0]) for r in con.execute(
                    "SELECT score FROM ai_cache WHERE score IS NOT NULL AND analyzed_at >= ?",
                    (f"{ym}-01",),
                ) if r[0] is not None]
        except sqlite3.Error:
            pass
        finally:
            con.close()

    # 2) 점수 ↔ 실현수익률 상관 (sbot_trade_history)
    xs, ys = [], []
    con = _ro(os.path.join(base, "sbot_trade_history.db"))
    if con:
        try:
            if _tbl(con, "trades"):
                for sc, pr in con.execute(
                    "SELECT ai_score, profit_rate FROM trades "
                    "WHERE sell_time IS NOT NULL AND substr(sell_time,1,7)=? "
                    "AND ai_score IS NOT NULL AND ai_score > 0 AND profit_rate IS NOT NULL",
                    (ym,),
                ):
                    xs.append(float(sc))
                    ys.append(float(pr))
        except sqlite3.Error:
            pass
        finally:
            con.close()
    corr = _pearson(xs, ys)

    # 3) sbot.log 파싱 실패 수 (하이쿠 5.5 전환 이후)
    parse_fail = None
    log_p = os.path.join(base, "logs", "sbot.log")
    if os.path.exists(log_p):
        try:
            cnt = 0
            with open(log_p, encoding="utf-8", errors="ignore") as f:
                for ln in f:
                    if "파싱실패" in ln or "응답 파싱 불가" in ln:
                        cnt += 1
            parse_fail = cnt
        except OSError:
            pass

    n = len(scores)
    if len(xs) < 10 and n < 10:
        v = "표본 부족"
    elif (parse_fail or 0) >= 3 or (corr is not None and corr < -0.3):
        v = "나쁨"
    elif (parse_fail or 0) == 0 and (corr is None or corr >= 0):
        v = "좋음"
    else:
        v = "보통"
    avg_sc = round(sum(scores) / len(scores), 1) if scores else None
    note = f"캐시 {n}건(평균 {avg_sc}) · 점수↔수익 상관 {corr}({len(xs)}건) · 로그 파싱실패 {parse_fail}"
    return _make_check(
        "sbot_ai", "⑦ sbot 점수 AI (하이쿠 5.5)",
        "파싱 실패 수 · 점수 분포 · 점수↔실현수익 상관(2026-12-21 15:52 전환)",
        {
            "cache_n": n,
            "avg_score": avg_sc,
            "ge85": sum(1 for s in scores if s >= 85),
            "mid_70_84": sum(1 for s in scores if 70 <= s < 85),
            "lt70": sum(1 for s in scores if s < 70),
            "trade_corr_n": len(xs),
            "score_pnl_corr": corr,
            "log_parse_fail": parse_fail,
        },
        max(n, len(xs)), v, note,
        headline=("score_pnl_corr", "점수상관", "", "higher_better"),
    )


def check_events_theme(ctx: dict) -> dict:
    base, ym, ara_dir = ctx["base"], ctx["month"], ctx["ara_dir"]
    ti_tot = ti_up = ti_dn = feat_n = kw_themes = buzz_n = 0
    con = _ro(os.path.join(base, "intelligence", "news_ledger.db"))
    if con:
        try:
            if _tbl(con, "theme_issue"):
                for dr, c in con.execute(
                    "SELECT direction, COUNT(*) FROM theme_issue WHERE substr(date,1,7)=? GROUP BY direction", (ym,)
                ):
                    ti_tot += int(c)
                    if "상승" in str(dr):
                        ti_up += int(c)
                    elif "하락" in str(dr):
                        ti_dn += int(c)
            if _tbl(con, "manual_feature"):
                feat_n = int(con.execute(
                    "SELECT COUNT(*) FROM manual_feature WHERE substr(date,1,7)=?", (ym,)
                ).fetchone()[0] or 0)
        except sqlite3.Error:
            pass
        finally:
            con.close()

    con = _ro(os.path.join(base, "intelligence", "sector_engine.db"))
    if con:
        try:
            if _tbl(con, "kiwoom_theme_member"):
                kw_themes = int(con.execute(
                    "SELECT COUNT(DISTINCT theme_nm) FROM kiwoom_theme_member"
                ).fetchone()[0] or 0)
        except sqlite3.Error:
            pass
        finally:
            con.close()

    con = _ro(os.path.join(base, "intelligence", "youtube_picks.db"))
    if con:
        try:
            if _tbl(con, "telegram_buzz"):
                buzz_n = int(con.execute(
                    "SELECT COUNT(*) FROM telegram_buzz WHERE substr(pick_date,1,7)=?", (ym,)
                ).fetchone()[0] or 0)
        except sqlite3.Error:
            pass
        finally:
            con.close()

    ces_doc = False
    if ara_dir and os.path.isdir(ara_dir):
        ces_doc = any("CES_JPM" in fn for fn in os.listdir(ara_dir))
    n = ti_tot + feat_n
    v = "표본 부족" if n < 10 else ("좋음" if (ti_tot >= 20 and feat_n >= 100) else "보통")
    note = f"테마 이유 {ti_tot}건(↑{ti_up}/↓{ti_dn}) · 특징주 {feat_n}건 · 키움테마 {kw_themes}개 · 텔레그램 {buzz_n}건"
    return _make_check(
        "events_theme", "⑧ 행사 · 테마 장부 수집",
        "테마 이유 장부 · 특징주 · 키움 테마 사전 · CES/JPM 관찰 준비 현황",
        {
            "theme_issue_n": ti_tot, "theme_issue_up": ti_up, "theme_issue_dn": ti_dn,
            "feature_n": feat_n, "kiwoom_themes": kw_themes, "telegram_buzz_n": buzz_n,
            "ces_jpm_doc": ces_doc,
        },
        n, v, note,
        headline=("theme_issue_n", "테마이유", "건", "higher_better"),
    )


CHECKS = [
    check_env_speed,
    check_bot_response,
    check_monthly_targets,
    check_intraday_weather,
    check_morning_weather,
    check_source_perf,
    check_sbot_ai,
    check_events_theme,
]


# ============================================================
# B. 엮어 보기 (전체 조망 · 틈 찾기)
# ============================================================
def build_cross_views(ctx: dict, checks_by_id: dict) -> dict:
    daily = ctx["daily_pnl"]
    iw = checks_by_id.get("intraday_weather", {}).get("metrics") or {}
    # 1) 장중 날씨 발동/오경보 날 ↔ 그날 봇 손익
    iw_vs_pnl = []
    for ev in (iw.get("live_events") or []) + (iw.get("obs_events") or []):
        dp = daily.get(ev["date"], {"sbot": 0.0, "daybot": 0.0, "kiwoom": 0.0})
        iw_vs_pnl.append({
            "date": ev["date"], "at": ev["at"], "mode": ev["mode"],
            "hit": ev["hit"], "bot_pnl": int(round(dp["sbot"] + dp["daybot"])),
            "kiwoom_pnl": int(round(dp["kiwoom"])),
        })
    # 2) 대장은 벌고(+) 봇은 잃은(-) 날 = 봇 규칙의 틈 후보
    gap_days = []
    for dt in sorted(daily):
        dp = daily[dt]
        bot_p = dp["sbot"] + dp["daybot"]
        if dp["kiwoom"] > 0 and bot_p < 0:
            gap_days.append({
                "date": dt, "kiwoom": int(round(dp["kiwoom"])), "bot": int(round(bot_p)),
                "diff": int(round(dp["kiwoom"] - bot_p)),
            })
    # 3) 시장 속도(갭↑음봉%) ↔ 트레일링 포착률
    sp = checks_by_id.get("env_speed", {}).get("metrics") or {}
    br = checks_by_id.get("bot_response", {}).get("metrics") or {}
    speed_vs_trail = {
        "gap_bear_pct": sp.get("gap_bear_pct"),
        "avg_trail_pct": br.get("avg_trail_pct"),
        "sbot_hold_days": br.get("sbot_hold_days"),
        "sbot_peak_day": br.get("sbot_peak_day"),
    }
    return {
        "intraday_vs_pnl": iw_vs_pnl,
        "kiwoom_win_bot_loss": gap_days,
        "speed_vs_trail": speed_vs_trail,
    }


# ============================================================
# D. 지난달 결정 이행 점검
# ============================================================
def check_decisions_followup(base: str, ara_dir: str) -> dict:
    dec_file = os.path.join(ara_dir, "2026-12-19_평가결정집.md") if ara_dir else ""
    items = []
    if dec_file and os.path.exists(dec_file):
        try:
            with open(dec_file, encoding="utf-8") as f:
                in_sec = False
                for ln in f:
                    if ln.startswith("## ✅ 1차 결정"):
                        in_sec = True
                        continue
                    if in_sec and ln.startswith("## "):
                        break
                    if in_sec and ln.strip().startswith("| **"):
                        cols = [c.strip() for c in ln.strip().strip("|").split("|")]
                        if len(cols) >= 6:
                            items.append({
                                "id": re.sub(r"\*+", "", cols[0]).strip(),
                                "title": re.sub(r"\*+", "", cols[1]).strip(),
                                "when": re.sub(r"\*+", "", cols[4]).strip(),
                                "decision": cols[5].strip(),
                            })
        except OSError:
            pass
    # 실제 DB 흔적으로 빠른 이행 확인
    ev = {}
    con = _ro(os.path.join(base, "intelligence", "money_weather.db"))
    if con:
        try:
            if _tbl(con, "intraday_weather"):
                ev["intraday_live_n"] = con.execute(
                    "SELECT COUNT(*) FROM intraday_weather WHERE mode='실전'"
                ).fetchone()[0]
        except sqlite3.Error:
            pass
        finally:
            con.close()
    con = _ro(os.path.join(base, "daybot_trade_history.db"))
    if con:
        try:
            if _tbl(con, "trades"):
                ev["buyback_since_1221"] = con.execute(
                    "SELECT COUNT(*) FROM trades WHERE buy_tag='buyback' AND buy_time >= '2026-12-21'"
                ).fetchone()[0]
        except sqlite3.Error:
            pass
        finally:
            con.close()
    con = _ro(os.path.join(base, "sbot_ai_cache.db"))
    if con:
        try:
            if _tbl(con, "ai_cache"):
                ev["ai_cache_n"] = con.execute("SELECT COUNT(*) FROM ai_cache").fetchone()[0]
        except sqlite3.Error:
            pass
        finally:
            con.close()
    return {"file": os.path.basename(dec_file) if dec_file else "", "items": items, "evidence": ev}


# ============================================================
# E. 데이터 건강 (scripts/data_check.py 재사용)
# ============================================================
def check_data_health(base: str, today: datetime.date = None) -> dict:
    td = today or datetime.date.today()
    ok = stale = missing = paused = 0
    problems = []
    for rel, tbl, col, max_age, desc in DC.CATALOG:
        full = os.path.join(base, rel)
        if not os.path.exists(full):
            if max_age is None:
                paused += 1
            else:
                missing += 1
                problems.append(f"❌ 없음: `{rel}` ({tbl}) — {desc}")
            continue
        try:
            last = DC.last_date(full, tbl, col)
        except Exception:
            if max_age is None:
                paused += 1
            else:
                missing += 1
                problems.append(f"❌ 표/칸 오류: `{rel}` ({tbl}.{col})")
            continue
        if max_age is None:
            paused += 1
            continue
        if not last:
            stale += 1
            problems.append(f"⚠️ 비어 있음: `{rel}` ({tbl}) — {desc}")
            continue
        last_d = last[0] if isinstance(last, tuple) else last
        row_n = last[1] if isinstance(last, tuple) and len(last) > 1 else None
        if not last_d:
            stale += 1
            problems.append(f"⚠️ 비어 있음: `{rel}` ({tbl}) — {desc}")
            continue
        try:
            age = (td - datetime.date.fromisoformat(str(last_d)[:10])).days
        except ValueError:
            age = 999
        if age > max_age:
            stale += 1
            n_txt = f", {row_n:,}건" if isinstance(row_n, int) else ""
            problems.append(f"⚠️ 오래됨({age}일 / 허용 {max_age}일): `{rel}` ({tbl}) 마지막 `{last_d}`{n_txt}")
        else:
            ok += 1
    return {"ok": ok, "stale": stale, "missing": missing, "paused": paused, "problems": problems[:25]}


# ============================================================
# F. 미결 안건 나이 (협업판 + 안건지도)
# ============================================================
_DATE_RE = re.compile(r"(?:202[5-9]-)?(\d{2})-(\d{2})")


def _guess_age_days(text: str, today: datetime.date):
    m = _DATE_RE.search(text or "")
    if not m:
        return None
    mo, da = int(m.group(1)), int(m.group(2))
    if not (1 <= mo <= 12 and 1 <= da <= 31):
        return None
    yr = today.year
    try:
        dt = datetime.date(yr, mo, da)
        if dt > today:
            # 앞으로 60일 이내 예정일은 '오래된 안건'이 아님
            if (dt - today).days <= 60:
                return None
            dt = datetime.date(yr - 1, mo, da)
        return (today - dt).days
    except ValueError:
        return None


def check_stale_agendas(ara_dir: str, today: datetime.date = None, stale_days: int = 14) -> dict:
    td = today or datetime.date.today()
    items = []
    board = os.path.join(ara_dir, "00_협업판.md") if ara_dir else ""
    if board and os.path.exists(board):
        try:
            with open(board, encoding="utf-8") as f:
                in_sec = False
                for ln in f:
                    s = ln.strip()
                    if s.startswith("## 일감"):
                        in_sec = True
                        continue
                    if in_sec and s.startswith("## "):
                        break
                    if in_sec and s.startswith("|") and not s.startswith("| #") and "---" not in s:
                        cols = [c.strip() for c in s.strip("|").split("|")]
                        if len(cols) >= 4:
                            st_txt = cols[3]
                            if "✅" in st_txt or st_txt.startswith("완료"):
                                continue
                            age = _guess_age_days(cols[1] + " " + st_txt, td)
                            items.append({
                                "src": "협업판",
                                "id": cols[0],
                                "title": re.sub(r"\*+", "", cols[1])[:70],
                                "status": st_txt[:30],
                                "age_days": age,
                            })
        except OSError:
            pass
    old_items = [x for x in items if x["age_days"] is not None and x["age_days"] >= stale_days]
    old_items.sort(key=lambda x: -(x["age_days"] or 0))
    return {"open_count": len(items), "stale_days": stale_days, "items": items, "old_items": old_items}


# ============================================================
# 지난 달 JSON 비교 & 2달 연속 자동 판정
# ============================================================
def load_prev_json(out_dir: str, ym: str):
    if not out_dir or not os.path.isdir(out_dir):
        return None
    p = os.path.join(out_dir, f"{ym}_월간통합점검.json")
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def compare_history(checks: list, prev_json: dict = None, prev2_json: dict = None) -> dict:
    """각 점검에 3개월 줄 + '나쁨 2달 연속' 자동 감지."""
    pmap = {c["id"]: c for c in ((prev_json or {}).get("checks") or [])}
    p2map = {c["id"]: c for c in ((prev2_json or {}).get("checks") or [])}
    two_month_bad = []
    trends = []
    for c in checks:
        cid = c["id"]
        pc = pmap.get(cid)
        p2c = p2map.get(cid)
        c["prev_verdict"] = pc.get("verdict") if pc else None
        c["two_month_bad"] = bool(pc and c["verdict"] == "나쁨" and pc.get("verdict") == "나쁨")
        if c["two_month_bad"]:
            two_month_bad.append(c["title"])
        hl = c.get("headline")
        if hl:
            k, lbl, unit, direction = hl
            v2 = (p2c.get("metrics") or {}).get(k) if p2c else None
            v1 = (pc.get("metrics") or {}).get(k) if pc else None
            v0 = (c.get("metrics") or {}).get(k)
            arrow = "—"
            if v1 is not None and v0 is not None and v0 != v1:
                good_up = direction == "higher_better"
                arrow = "▲" if (v0 > v1) == good_up else "▼"
            elif v1 is not None and v0 is not None:
                arrow = "→"
            trends.append({
                "id": cid, "label": lbl, "unit": unit,
                "m2": v2, "m1": v1, "m0": v0, "arrow": arrow,
            })
    return {"two_month_bad": two_month_bad, "trends": trends}


# ============================================================
# 메인 실행 & 렌더링
# ============================================================
def run_review(base: str = DEFAULT_BASE, ym: str = None, out_dir: str = None,
               ara_dir: str = DEFAULT_ARA_DIR, targets: dict = None,
               checks: list = None, today: datetime.date = None) -> dict:
    ym = ym or MEC._detect_latest_month(base)
    pm = _shift_month(ym, -1)
    p2m = _shift_month(ym, -2)
    td = today or datetime.date.today()

    env_cur = MEC.collect_month(base, ym) if checks is None else {"month": ym, "speed": {}, "info": {"feature": {}, "card": {}}, "sector": {}, "flow": {}, "regime": {}, "sbot": {}, "daybot": {}}
    env_prev = MEC.collect_month(base, pm) if checks is None else {}
    ctx = {
        "base": base, "month": ym, "ara_dir": ara_dir,
        "env_cur": env_cur, "env_prev": env_prev,
        "daily_pnl": _load_daily_pnl_by_bot(base, ym),
        "idx_map": _load_market_index_map(base, ym),
        "regime_map": _load_regime_map(base, ym),
        "targets": dict(DEFAULT_TARGETS, **(targets or {})),
    }
    check_fns = checks if checks is not None else CHECKS
    results = [fn(ctx) for fn in check_fns]
    by_id = {r["id"]: r for r in results}

    prev_json = load_prev_json(out_dir, pm) if out_dir else None
    prev2_json = load_prev_json(out_dir, p2m) if out_dir else None
    hist = compare_history(results, prev_json, prev2_json)

    alerts = (by_id.get("env_speed", {}).get("metrics") or {}).get("alerts") or []
    return {
        "month": ym,
        "prev_month": pm,
        "prev2_month": p2m,
        "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M KST"),
        "checks": results,
        "cross": build_cross_views(ctx, by_id),
        "history": hist,
        "decisions": check_decisions_followup(base, ara_dir),
        "data_health": check_data_health(base, today=td),
        "stale_agendas": check_stale_agendas(ara_dir, today=td),
        "alerts": alerts,
    }


def render_markdown(rep: dict) -> str:
    ym, pm, p2m = rep["month"], rep["prev_month"], rep["prev2_month"]
    checks = rep["checks"]
    bad_n = sum(1 for c in checks if c["verdict"] == "나쁨")
    good_n = sum(1 for c in checks if c["verdict"] == "좋음")
    insuff_n = sum(1 for c in checks if c["verdict"] == "표본 부족")
    two_bad = (rep["history"] or {}).get("two_month_bad") or []
    alerts = rep.get("alerts") or []

    one_liner = (
        f"좋음 {good_n} · 보통 {len(checks) - good_n - bad_n - insuff_n} · 나쁨 {bad_n} · 표본 부족 {insuff_n}"
        + (f" → ⚠️ **2달 연속 나쁨 {len(two_bad)}건(보정 후보)**" if two_bad else "")
        + (f" · 🚨 **급변 경보 {len(alerts)}건(임시 방어 후보)**" if alerts else "")
    )
    lines = [
        f"# 📊 월간 통합 점검 리포트 — `{ym}` (AI 0 표준 모델)",
        "",
        f"- **생성 시각:** `{rep['generated_at']}` · **스크립트:** `scripts/monthly_review.py` (읽기 전용)",
        f"- **한 문장 결론:** {one_liner}",
        "",
        "## A. 한 장 요약 (신호등)",
        "",
        "| 상태 | 점검 항목 | 표본 | 핵심 요약 | 지난달 |",
        "|---|---|---:|---|---|",
    ]
    for c in checks:
        pv = c.get("prev_verdict") or "—"
        if c.get("two_month_bad"):
            pv = f"{pv} (**2달 연속!**)"
        lines.append(f"| {c['signal']} {c['verdict']} | **{c['title']}** | {c['n']} | {c['note']} | {pv} |")

    # B. 엮어 보기
    cr = rep.get("cross") or {}
    lines += ["", "## B. 엮어 보기 (구조적 틈 찾기)", ""]
    st_t = cr.get("speed_vs_trail") or {}
    lines.append(f"- **시장 속도 ↔ 트레일링 포착률:** 갭+2%↑ 음봉 `{st_t.get('gap_bear_pct')}%` vs 평균 트레일링 포착률 `{st_t.get('avg_trail_pct')}%` · sbot 평균 보유 `{st_t.get('sbot_hold_days')}일` vs 최고가 `D+{st_t.get('sbot_peak_day')}`")
    iw_p = cr.get("intraday_vs_pnl") or []
    if iw_p:
        lines.append(f"- **장중 날씨 발동 ↔ 그날 손익 ({len(iw_p)}회):**")
        for x in iw_p:
            hl = "적중" if x["hit"] else ("오경보?" if x["hit"] is False else "미상")
            lines.append(f"  - `{x['date']} {x['at']}` [{x['mode']}] {hl} · 봇 `{_won(x['bot_pnl'])}` · 키움 `{_won(x['kiwoom_pnl'])}`")
    else:
        lines.append("- **장중 날씨 발동 ↔ 그날 손익:** 이번 달 발동 기록 없음")
    gd = cr.get("kiwoom_win_bot_loss") or []
    if gd:
        lines.append(f"- **대장 키움(+) vs 봇(-) 틈 후보 ({len(gd)}일):** " + ", ".join(
            f"`{g['date']}`(키움 {_won(g['kiwoom'])} vs 봇 {_won(g['bot'])})" for g in gd[:6]
        ))
    else:
        lines.append("- **대장 키움(+) vs 봇(-) 틈 후보:** 이번 달 해당 날 없음")
    # 소스별 성적 상위
    sp_check = next((c for c in checks if c["id"] == "source_perf"), None)
    by_src = ((sp_check or {}).get("metrics") or {}).get("by_source") or {}
    if by_src:
        lines += ["", "### 소스별 실전 성적 요약", "", "| 소스 | 건수 | 승률 | 평균수익 |", "|---|---:|---:|---:|"]
        for k, v in list(by_src.items())[:10]:
            lines.append(f"| `{k}` | {v['n']} | {v['win_pct']}% | {v['avg_pct']:+.2f}% |")

    # C. 추세 (3개월 줄)
    lines += ["", f"## C. 방향 / 3개월 추세 (`{p2m}` → `{pm}` → `{ym}`)", ""]
    lines += [f"| 지표 | {p2m} | {pm} | {ym} | 방향 |", "|---|---:|---:|---:|---|"]
    for t in (rep["history"] or {}).get("trends") or []:
        f = lambda v: "—" if v is None else f"{v}{t['unit']}"
        lines.append(f"| {t['label']} | {f(t['m2'])} | {f(t['m1'])} | **{f(t['m0'])}** | {t['arrow']} |")

    # D. 지난달 결정 이행 점검
    dc = rep.get("decisions") or {}
    lines += ["", f"## D. 결정 이행 점검 (`{dc.get('file') or '기준 파일 없음'}`)", ""]
    ev = dc.get("evidence") or {}
    if ev:
        lines.append(
            f"- **실DB 흔적:** 장중 날씨 실전 `{ev.get('intraday_live_n', 0)}회` · "
            f"`12-21~` 자사주 매수 `{ev.get('buyback_since_1221', 0)}건` · "
            f"`ai_cache` `{ev.get('ai_cache_n', 0)}건`"
        )
    for it in (dc.get("items") or [])[:12]:
        lines.append(f"- `#{it['id']}` **{it['title']}** ({it['when']}) — {it['decision']}")

    # E. 데이터 건강
    dh = rep.get("data_health") or {}
    lines += [
        "", "## E. 데이터 건강 (`scripts/data_check.py` 기준)", "",
        f"- ✅ 정상 **{dh.get('ok', 0)}개** · ⚠️ 오래됨/빔 **{dh.get('stale', 0)}개** · ❌ 없음 **{dh.get('missing', 0)}개** · ⏸️ 멈춤(의도) **{dh.get('paused', 0)}개**",
    ]
    for p in (dh.get("problems") or [])[:15]:
        lines.append(f"  - {p}")

    # F. 미결 안건 나이
    sa = rep.get("stale_agendas") or {}
    lines += [
        "", f"## F. 미결 안건 나이 (협업판 미완료 {sa.get('open_count', 0)}건 · {sa.get('stale_days', 14)}일↑ 경고)", "",
    ]
    if sa.get("old_items"):
        for x in sa["old_items"]:
            lines.append(f"- ⏰ `#{x['id']}` **{x['title']}** — 약 **{x['age_days']}일** ({x['status']})")
    else:
        lines.append("- 오래 방치된(14일↑) 미결 안건 없음 ✅")

    # G. 자동 제안 & 사람 결정 칸
    lines += ["", "## G. 판정 · 사람 결정 칸 (회의 때 작성)", ""]
    if two_bad:
        lines.append(f"- **자동 보정 후보 (`나쁨` 2달 연속):** {', '.join(two_bad)}")
    if alerts:
        lines.append(f"- **자동 임시 방어 후보 (급변 경보):** {' / '.join(alerts)}")
    if not two_bad and not alerts:
        lines.append("- **자동 경보:** 없음 → 평시 기준 유지")
    lines += [
        "",
        "- **아라 — 이번 달 버릴 것 1개:** ",
        "- **아라 — 이번 달 살릴 것 1개:** ",
        "- **누리 대조 메모:** ",
        "- **대장 결정:** `☐ 현행 유지`  `☐ 임시 방어`  `☐ 보정 진행`",
        "",
    ]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="월간 통합 점검 모델 1차 (AI 0 · 읽기 전용)")
    ap.add_argument("--month", help="점검 월 YYYY-MM (생략 시 최신)")
    ap.add_argument("--base", default=DEFAULT_BASE)
    ap.add_argument("--ara-dir", default=DEFAULT_ARA_DIR)
    ap.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    args = ap.parse_args(argv)

    rep = run_review(base=args.base, ym=args.month, out_dir=args.out_dir, ara_dir=args.ara_dir)
    md = render_markdown(rep)

    os.makedirs(args.out_dir, exist_ok=True)
    md_path = os.path.join(args.out_dir, f"{rep['month']}_월간통합점검.md")
    js_path = os.path.join(args.out_dir, f"{rep['month']}_월간통합점검.json")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)
    with open(js_path, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(f"✅ 월간 통합 점검 저장:\n   - {md_path}\n   - {js_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
