"""아라 매수·매도 모델 가상검증 재현 스크립트 (읽기 전용 · AI 0).

협업판 #26 (2026-12-23):
- 보고서 2종의 숫자를 그대로 재현하고, 누리가 분봉 기반 별도 코드로 교차 검증할 수 있도록
  ① 매도 리플레이(E0·E1·E2·E2+위험예산)에 쓴 sbot 매수 40건 목록
  ② 매도 모델 리플레이 (master_trades.db 비수동 40건, 일봉 보수적 체결)
  ③ 매수 집행 모델 리플레이 (sbot 86건 + daybot 12월 19건, 당일 1분봉 + 이후 일봉)
  을 한 파일에 담아 실행한다.

실행 예:
  venv/bin/python3 scripts/ara_model_replay.py               # 전체 실행 (목록+매도+매수)
  venv/bin/python3 scripts/ara_model_replay.py --list-40     # sbot 40건 목록만
  venv/bin/python3 scripts/ara_model_replay.py --exit        # 매도 모델 리플레이만
  venv/bin/python3 scripts/ara_model_replay.py --buy         # 매수 집행 리플레이만
  venv/bin/python3 scripts/ara_model_replay.py --fee 0.0025  # 왕복 비용 변경(기본 0.0022)
"""
import argparse
import collections
import os
import sqlite3

_SCRIPT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MAIN_ROOT = "/home/free4tak/k-bot/stock_bot"
_HAS_LOCAL_DB = (
    os.path.exists(os.path.join(_SCRIPT_ROOT, "master_trades.db"))
    and os.path.getsize(os.path.join(_SCRIPT_ROOT, "master_trades.db")) > 0
    and os.path.exists(os.path.join(_SCRIPT_ROOT, "lina_bot/kr_theme_finance.db"))
    and os.path.getsize(os.path.join(_SCRIPT_ROOT, "lina_bot/kr_theme_finance.db")) > 0
)
BASE = _SCRIPT_ROOT if _HAS_LOCAL_DB else _MAIN_ROOT


def _ro(rel: str) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{os.path.join(BASE, rel)}?mode=ro", uri=True)


def calc_atr_pct(bl: list, idx: int, period: int = 14) -> float:
    if idx < period:
        return 0.05
    trs = []
    for i in range(idx - period + 1, idx + 1):
        _, _, h, l, _, _, _ = bl[i]
        pc = bl[i - 1][4]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        trs.append(tr / pc if pc else 0.0)
    return sum(trs) / len(trs) if trs else 0.05


def load_daily_bars(need_names: set, min_date: str = "2026-03-01"):
    kd = _ro("lina_bot/kr_theme_finance.db")
    c2n = dict(kd.execute("SELECT code, name FROM kr_stock_master"))
    bars = collections.defaultdict(list)
    nlist = sorted(n for n in need_names if n)
    for i in range(0, len(nlist), 300):
        ch = nlist[i : i + 300]
        q = ",".join("?" * len(ch))
        for nm, dt, o, h, l, c, vol, val in kd.execute(
            f"SELECT stock_name, date, open_price, high_price, low_price, close_price, volume, trade_value "
            f"FROM kr_stock_daily_data WHERE stock_name IN ({q}) AND date>=? ORDER BY stock_name, date",
            (*ch, min_date),
        ):
            if c and c > 0:
                bars[nm].append((dt, o or c, h or c, l or c, c, vol or 0, val or 0))
    kd.close()
    didx = {nm: {b[0]: idx for idx, b in enumerate(bl)} for nm, bl in bars.items()}
    return c2n, bars, didx


def load_sbot_40():
    """매도 모델 리플레이(2026-12-23_아라_매수매도모델_가상검증.md)에 쓴 sbot 비수동 고유 매수 40건."""
    kd = _ro("lina_bot/kr_theme_finance.db")
    c2n = dict(kd.execute("SELECT code, name FROM kr_stock_master"))
    kd.close()
    mt = _ro("master_trades.db")
    rows = []
    seen = set()
    for code, name, bt, bp, qty in mt.execute(
        "SELECT code, stock_name, buy_time, buy_price, qty FROM master_trades "
        "WHERE bot_type='sbot' AND buy_time!='' AND sell_reason NOT LIKE '%수동%' "
        "ORDER BY buy_time, sell_time"
    ):
        k = (code, bt[:16])
        if k in seen:
            continue
        seen.add(k)
        rows.append({
            "code": code,
            "name": c2n.get(code, name) or name,
            "raw_name": name,
            "buy_time": bt[:16],
            "date": bt[:10],
            "buy_price": float(bp),
            "qty": float(qty or 0),
        })
    mt.close()
    return rows


def sim_exit_daily(bl, entry_idx, entry_price, mode, atr_pct=0.05, max_days=35, fee=0.0022):
    if entry_price <= 0 or entry_idx >= len(bl):
        return None
    weight = 1.0
    if mode in ("E1_step_risk", "E2_half_ma10_risk"):
        eff_stop = min(0.10, max(0.055, atr_pct * 2.0))
        weight = min(1.25, max(0.45, 0.08 / eff_stop))

    rem, realized, stage, peak = 1.0, 0.0, 0, entry_price
    end_i = min(len(bl) - 1, entry_idx + max_days)

    if mode == "E0_sbot_now":
        stop_price = entry_price * 0.90
        for i in range(entry_idx, end_i + 1):
            _, o, h, l, c, _, _ = bl[i]
            if stage == 0 and l <= stop_price:
                px = min(o, stop_price) if i > entry_idx else stop_price
                realized += rem * ((px / entry_price - 1) - fee)
                return realized * 100, weight, i - entry_idx + 1, "손절"
            if stage >= 1:
                ts = peak * 0.97
                if l <= ts:
                    px = min(o, ts) if i > entry_idx else ts
                    realized += rem * ((px / entry_price - 1) - fee)
                    return realized * 100, weight, i - entry_idx + 1, "트레일링"
            if h > peak:
                peak = h
            if stage == 0 and h >= entry_price * 1.05:
                tp = max(o, entry_price * 1.05) if i > entry_idx else entry_price * 1.05
                realized += 0.30 * ((tp / entry_price - 1) - fee)
                rem -= 0.30
                stage = 1
                peak = max(peak, tp)
                if c <= peak * 0.97:
                    realized += rem * ((c / entry_price - 1) - fee)
                    return realized * 100, weight, i - entry_idx + 1, "당일트레일"
        realized += rem * ((bl[end_i][4] / entry_price - 1) - fee)
        return realized * 100, weight, end_i - entry_idx + 1, "만기"

    if mode in ("E1_step_equal", "E1_step_risk"):
        sp_rate = -min(0.10, max(0.055, atr_pct * 2.0)) if mode == "E1_step_risk" else -0.09
        stop_price = entry_price * (1 + sp_rate)
        for i in range(entry_idx, end_i + 1):
            _, o, h, l, c, _, _ = bl[i]
            if stage == 0 and l <= stop_price:
                px = min(o, stop_price) if i > entry_idx else stop_price
                realized += rem * ((px / entry_price - 1) - fee)
                return realized * 100, weight, i - entry_idx + 1, "손절"
            if stage == 1:
                ts = max(entry_price * 1.02, peak * (1 - 0.045))
                if l <= ts:
                    px = min(o, ts) if i > entry_idx else ts
                    realized += rem * ((px / entry_price - 1) - fee)
                    return realized * 100, weight, i - entry_idx + 1, "1단트레일"
            elif stage == 2:
                ts = max(entry_price * 1.05, peak * (1 - 0.06))
                if l <= ts:
                    px = min(o, ts) if i > entry_idx else ts
                    realized += rem * ((px / entry_price - 1) - fee)
                    return realized * 100, weight, i - entry_idx + 1, "2단러너"
            if h > peak:
                peak = h
            if stage == 0 and h >= entry_price * 1.05:
                tp = max(o, entry_price * 1.05) if i > entry_idx else entry_price * 1.05
                s1 = rem * 0.40
                realized += s1 * ((tp / entry_price - 1) - fee)
                rem -= s1
                stage = 1
                peak = max(peak, tp)
            if stage == 1 and h >= entry_price * 1.10:
                tp2 = max(o, entry_price * 1.10) if i > entry_idx else entry_price * 1.10
                s2 = rem * 0.50
                realized += s2 * ((tp2 / entry_price - 1) - fee)
                rem -= s2
                stage = 2
                peak = max(peak, tp2)
        realized += rem * ((bl[end_i][4] / entry_price - 1) - fee)
        return realized * 100, weight, end_i - entry_idx + 1, "만기"

    if mode in ("E2_half_ma10", "E2_half_ma10_risk"):
        sp = min(0.10, max(0.06, atr_pct * 2.0)) if mode == "E2_half_ma10_risk" else 0.09
        stop_price = entry_price * (1 - sp)
        for i in range(entry_idx, end_i + 1):
            _, o, h, l, c, _, _ = bl[i]
            if stage == 0 and l <= stop_price:
                px = min(o, stop_price) if i > entry_idx else stop_price
                realized += rem * ((px / entry_price - 1) - fee)
                return realized * 100, weight, i - entry_idx + 1, "손절"
            if stage >= 1:
                fl = max(entry_price * 1.005, peak * 0.92)
                if l <= fl:
                    px = min(o, fl) if i > entry_idx else fl
                    realized += rem * ((px / entry_price - 1) - fee)
                    return realized * 100, weight, i - entry_idx + 1, "안전핀"
            if h > peak:
                peak = h
            if stage == 0 and h >= entry_price * 1.05:
                tp = max(o, entry_price * 1.05) if i > entry_idx else entry_price * 1.05
                realized += 0.50 * ((tp / entry_price - 1) - fee)
                rem -= 0.50
                stage = 1
                peak = max(peak, tp)
            elif stage >= 1 and i > entry_idx and i >= 10:
                ma10 = sum(bl[j][4] for j in range(i - 9, i + 1)) / 10.0
                if c < ma10:
                    realized += rem * ((c / entry_price - 1) - fee)
                    return realized * 100, weight, i - entry_idx + 1, "10일선이탈"
        realized += rem * ((bl[end_i][4] / entry_price - 1) - fee)
        return realized * 100, weight, end_i - entry_idx + 1, "만기"

    if mode == "E3_fast_swing":
        stop_price = entry_price * 0.93
        for i in range(entry_idx, end_i + 1):
            _, o, h, l, c, _, _ = bl[i]
            hd = i - entry_idx + 1
            if stage == 0 and l <= stop_price:
                px = min(o, stop_price) if i > entry_idx else stop_price
                realized += rem * ((px / entry_price - 1) - fee)
                return realized * 100, weight, hd, "손절"
            if stage >= 1:
                ts = max(entry_price * 1.015, peak * 0.965)
                if l <= ts:
                    px = min(o, ts) if i > entry_idx else ts
                    realized += rem * ((px / entry_price - 1) - fee)
                    return realized * 100, weight, hd, "트레일링"
            if h > peak:
                peak = h
            if stage == 0 and h >= entry_price * 1.05:
                tp = max(o, entry_price * 1.05) if i > entry_idx else entry_price * 1.05
                realized += 0.50 * ((tp / entry_price - 1) - fee)
                rem -= 0.50
                stage = 1
                peak = max(peak, tp)
            if stage == 0 and hd >= 7 and -0.025 <= (c / entry_price - 1) <= 0.025:
                realized += rem * ((c / entry_price - 1) - fee)
                return realized * 100, weight, hd, "정체정리"
        realized += rem * ((bl[end_i][4] / entry_price - 1) - fee)
        return realized * 100, weight, end_i - entry_idx + 1, "만기"

    return None


def summarize_vals(vals: list):
    if not vals:
        return None
    wins = [v for v in vals if v > 0]
    losses = [v for v in vals if v <= 0]
    n = len(vals)
    wr = len(wins) / n * 100
    avg = sum(vals) / n
    med = sorted(vals)[n // 2]
    aw = sum(wins) / len(wins) if wins else 0.0
    al = sum(losses) / len(losses) if losses else 0.0
    ratio = (-al / aw) if aw > 0 else 99.9
    be = (-al / (aw - al) * 100) if (aw - al) > 0 else 100.0
    pf = (sum(wins) / (-sum(losses))) if losses and sum(losses) < 0 else 9.99
    eq, pk, mdd = 0.0, 0.0, 0.0
    for v in vals:
        eq += v
        pk = max(pk, eq)
        mdd = max(mdd, pk - eq)
    return {
        "n": n, "wr": wr, "be": be, "avg": avg, "med": med,
        "aw": aw, "al": al, "ratio": ratio, "pf": pf, "tot": sum(vals), "mdd": mdd,
    }


def fmt_stat(s):
    if not s:
        return "표본 0"
    return (
        f"n={s['n']:3d} | 승률 {s['wr']:4.1f}%(본전 {s['be']:4.1f}%) | "
        f"평균 {s['avg']:+5.2f}%(중앙 {s['med']:+5.2f}%) | "
        f"익/손 {s['aw']:+5.2f}%/{s['al']:+5.2f}%(1손={s['ratio']:.2f}익) | "
        f"PF {s['pf']:.2f} | 합 {s['tot']:+6.1f}%p | MDD -{s['mdd']:.1f}%p"
    )


def run_exit_replay(fee: float, print_list: bool = True):
    sbot_40 = load_sbot_40()
    need = {r["name"] for r in sbot_40} | {r["raw_name"] for r in sbot_40 if r["raw_name"]}
    _, bars, didx = load_daily_bars(need, min_date="2026-03-01")

    valid_40 = []
    for r in sbot_40:
        nm = r["name"] if r["name"] in bars else r["raw_name"]
        if nm in didx and r["date"] in didx[nm]:
            r["bar_name"] = nm
            valid_40.append(r)

    if print_list:
        print(f"=== 매도 리플레이 대상 sbot 비수동 고유 매수 목록 ({len(valid_40)}건) ===")
        print("| # | 매수시각 | 코드 | 종목명 | 매수가 | 수량 |")
        print("|---:|---|---|---|---:|---:|")
        for idx, r in enumerate(valid_40, 1):
            print(f"| {idx} | {r['buy_time']} | {r['code']} | {r['bar_name']} | {r['buy_price']:,.0f} | {r['qty']:.0f} |")

    modes = ["E0_sbot_now", "E1_step_equal", "E1_step_risk", "E2_half_ma10", "E2_half_ma10_risk", "E3_fast_swing"]
    print(f"\n=== [PART 1] sbot 실매수 {len(valid_40)}건 매도 모델 리플레이 (왕복 비용 {fee*100:.2f}%) ===")
    for label, start_d in [("전체 2026-05~12", "2026-05-01"), ("최근 2026-10~12", "2026-10-01"), ("12월만 2026-12", "2026-12-01")]:
        print(f"\n--- {label} ---")
        for m in modes:
            use_w = m in ("E1_step_risk", "E2_half_ma10_risk")
            vals = []
            for r in valid_40:
                if r["date"] < start_d:
                    continue
                bl = bars[r["bar_name"]]
                i = didx[r["bar_name"]][r["date"]]
                atr = calc_atr_pct(bl, max(0, i - 1))
                res = sim_exit_daily(bl, i, r["buy_price"], m, atr_pct=atr, max_days=35, fee=fee)
                if res:
                    vals.append(res[0] * res[1] if use_w else res[0])
            print(f"  {m:18s}: {fmt_stat(summarize_vals(vals))}")


def _run_exit_after_day0(bl, entry_idx, entry_price, exit_mode, max_days, fee, init_peak=None):
    rem, realized, stage = 1.0, 0.0, 0
    peak = max(entry_price, init_peak or entry_price)
    stop_price = entry_price * (0.90 if exit_mode == "E0" else 0.91)
    tp1_ratio = 0.30 if exit_mode == "E0" else 0.50
    end_i = min(len(bl) - 1, entry_idx + max_days)
    if entry_idx + 1 > end_i:
        return ((bl[end_i][4] / entry_price - 1) - fee) * 100
    for i in range(entry_idx + 1, end_i + 1):
        _, o, h, l, c, _, _ = bl[i]
        if stage == 0 and l <= stop_price:
            px = min(o, stop_price)
            realized += rem * ((px / entry_price - 1) - fee)
            return realized * 100
        if stage >= 1:
            fl = peak * 0.97 if exit_mode == "E0" else max(entry_price * 1.005, peak * 0.92)
            if l <= fl:
                px = min(o, fl)
                realized += rem * ((px / entry_price - 1) - fee)
                return realized * 100
        if h > peak:
            peak = h
        if stage == 0 and h >= entry_price * 1.05:
            tp = max(o, entry_price * 1.05)
            realized += tp1_ratio * ((tp / entry_price - 1) - fee)
            rem -= tp1_ratio
            stage = 1
            peak = max(peak, tp)
            if exit_mode == "E0" and c <= peak * 0.97:
                realized += rem * ((c / entry_price - 1) - fee)
                return realized * 100
        elif stage >= 1 and exit_mode == "E2" and i >= 10:
            ma10 = sum(bl[j][4] for j in range(i - 9, i + 1)) / 10.0
            if c < ma10:
                realized += rem * ((c / entry_price - 1) - fee)
                return realized * 100
    realized += rem * ((bl[end_i][4] / entry_price - 1) - fee)
    return realized * 100


def _sim_buy_case(case, bars, didx, min_bars, method, exit_mode, max_days, fee):
    nm, code, d, hhmm = case["name"], case["code"], case["date"], case["hhmm"]
    bl = bars.get(nm)
    mb = min_bars.get((code, d))
    if not bl or not mb:
        return None
    idx = didx[nm].get(d)
    if idx is None or idx < 1:
        return None

    prev_close = bl[idx - 1][4]
    day_open = mb[0][1]
    sig_tm = max("090000", hhmm + "00")
    sig_i = len(mb) - 1
    for j, b in enumerate(mb):
        if b[0] >= sig_tm:
            sig_i = j
            break
    sig_px = mb[sig_i][1] or case["sig_price"]
    chg_prev = (sig_px / prev_close - 1) * 100 if prev_close else 0.0

    def finish(start_j, avg_px, eff_w):
        stop_px = avg_px * (0.90 if exit_mode == "E0" else 0.91)
        tp1_px = avg_px * 1.05
        tp1_ratio = 0.30 if exit_mode == "E0" else 0.50
        rem, realized, stage, peak = 1.0, 0.0, 0, avg_px
        for j in range(start_j + 1, len(mb)):
            _, _, h, l, _ = mb[j]
            if stage == 0 and l <= stop_px:
                r = ((stop_px / avg_px - 1) - fee) * 100
                return {"w": eff_w, "wret": r * eff_w}
            if stage >= 1:
                fl = peak * 0.97 if exit_mode == "E0" else max(avg_px * 1.005, peak * 0.92)
                if l <= fl:
                    realized += rem * ((fl / avg_px - 1) - fee)
                    return {"w": eff_w, "wret": realized * 100 * eff_w}
            if h > peak:
                peak = h
            if stage == 0 and h >= tp1_px:
                realized += tp1_ratio * ((tp1_px / avg_px - 1) - fee)
                rem -= tp1_ratio
                stage = 1
                peak = max(peak, tp1_px)
        if stage == 0:
            r = _run_exit_after_day0(bl, idx, avg_px, exit_mode, max_days, fee, init_peak=peak)
            return {"w": eff_w, "wret": r * eff_w}
        end_i = min(len(bl) - 1, idx + max_days)
        for i in range(idx + 1, end_i + 1):
            _, o, h, l, c, _, _ = bl[i]
            fl = peak * 0.97 if exit_mode == "E0" else max(avg_px * 1.005, peak * 0.92)
            if l <= fl:
                px = min(o, fl)
                realized += rem * ((px / avg_px - 1) - fee)
                return {"w": eff_w, "wret": realized * 100 * eff_w}
            if h > peak:
                peak = h
            if exit_mode == "E2" and i >= 10:
                ma10 = sum(bl[k][4] for k in range(i - 9, i + 1)) / 10.0
                if c < ma10:
                    realized += rem * ((c / avg_px - 1) - fee)
                    return {"w": eff_w, "wret": realized * 100 * eff_w}
        realized += rem * ((bl[end_i][4] / avg_px - 1) - fee)
        return {"w": eff_w, "wret": realized * 100 * eff_w}

    if method == "B0_now":
        return finish(sig_i, sig_px, 1.0)
    if method == "B2_cut_prev4":
        return None if chg_prev >= 4.0 else finish(sig_i, sig_px, 1.0)
    if method == "B3_cut_prev5":
        return None if chg_prev >= 5.0 else finish(sig_i, sig_px, 1.0)
    if method == "B8_cut4_split50_box":
        if chg_prev >= 4.0:
            return None
        stop1 = sig_px * (0.90 if exit_mode == "E0" else 0.91)
        pm_j = None
        for j in range(sig_i + 1, len(mb)):
            if mb[j][3] <= stop1:
                r = ((stop1 / sig_px - 1) - fee) * 100
                return {"w": 0.5, "wret": r * 0.5}
            if mb[j][0] >= "143000":
                pm_j = j
                break
        if pm_j is not None:
            px2 = mb[pm_j][1]
            rel = (px2 / sig_px - 1) * 100
            if px2 >= day_open and -1.5 <= rel <= 1.5:
                return finish(pm_j, (sig_px + px2) / 2.0, 1.0)
        return finish(sig_i, sig_px, 0.5)
    if method == "H1a_dip_1.5":
        lim = sig_px * 0.985
        for j in range(sig_i + 1, len(mb)):
            if mb[j][0] > "150000":
                break
            if mb[j][3] <= lim:
                return finish(j, lim, 1.0)
        return None
    if method == "H5_split50_dip2":
        lim = sig_px * 0.98
        stop1 = sig_px * (0.90 if exit_mode == "E0" else 0.91)
        for j in range(sig_i + 1, len(mb)):
            if mb[j][3] <= stop1:
                r = ((stop1 / sig_px - 1) - fee) * 100
                return {"w": 0.5, "wret": r * 0.5}
            if mb[j][3] <= lim:
                return finish(j, (sig_px + lim) / 2.0, 1.0)
        return finish(sig_i, sig_px, 0.5)
    return None


def run_buy_replay(fee: float):
    mc = _ro("backtest/data/minute_cache.db")
    mc_pairs = set(mc.execute("SELECT DISTINCT code, date FROM bars"))
    kd = _ro("lina_bot/kr_theme_finance.db")
    c2n = dict(kd.execute("SELECT code, name FROM kr_stock_master"))
    kd.close()

    def load_cases(db_rel, min_date):
        db = _ro(db_rel)
        out, seen = [], set()
        for code, name, bt, bp in db.execute(
            "SELECT code, stock_name, buy_time, buy_price FROM trades WHERE buy_time>=? ORDER BY buy_time, id",
            (min_date,),
        ):
            if not bt or not bp or bp <= 0:
                continue
            d = bt[:10]
            if (code, d) in seen or (code, d) not in mc_pairs:
                continue
            seen.add((code, d))
            out.append({
                "code": code, "name": c2n.get(code, name) or name,
                "date": d, "hhmm": bt[11:16].replace(":", ""), "sig_price": float(bp),
            })
        db.close()
        return out

    sbot_cases = load_cases("sbot_trade_history.db", "2026-05-01")
    daybot_12 = load_cases("daybot_trade_history.db", "2026-12-01")
    _, bars, didx = load_daily_bars({c["name"] for c in sbot_cases + daybot_12}, min_date="2026-03-01")
    min_bars = {}
    for code, d in {(c["code"], c["date"]) for c in sbot_cases + daybot_12}:
        mb = list(mc.execute(
            "SELECT time, price, high, low, price FROM bars WHERE code=? AND date=? ORDER BY time",
            (code, d),
        ))
        if mb:
            min_bars[(code, d)] = mb
    mc.close()

    methods = ["B0_now", "B2_cut_prev4", "B3_cut_prev5", "B8_cut4_split50_box", "H1a_dip_1.5", "H5_split50_dip2"]
    print(f"\n=== [PART 2] 매수 집행 방법 1분봉 리플레이 (왕복 비용 {fee*100:.2f}%) ===")
    for label, cases, ems, md in [
        ("SBOT 실매수 전체(1분봉 86건)", sbot_cases, ("E0", "E2"), 30),
        ("DAYBOT 12월 스윙·자사주(19건)", daybot_12, ("E0",), 10),
    ]:
        for em in ems:
            print(f"\n--- {label} × 매도={em} ---")
            base = {}
            for c in cases:
                r0 = _sim_buy_case(c, bars, didx, min_bars, "B0_now", em, md, fee)
                if r0:
                    base[(c["code"], c["date"])] = r0
            for m in methods:
                res = []
                for c in cases:
                    k = (c["code"], c["date"])
                    if k not in base:
                        continue
                    r = _sim_buy_case(c, bars, didx, min_bars, m, em, md, fee)
                    if r:
                        res.append((k, r))
                s = summarize_vals([r["wret"] for _, r in res])
                avg_w = sum(r["w"] for _, r in res) / len(res) if res else 0.0
                picked = {k for k, _ in res}
                sk = [base[k]["wret"] for k in base if k not in picked]
                sk_t = f"패스 {len(sk):2d}건(원래평균 {sum(sk)/len(sk):+.2f}%)" if sk else "패스 0건"
                print(f"  {m:20s}: 비중 {avg_w:.2f} | {fmt_stat(s)} | {sk_t}")


def main():
    p = argparse.ArgumentParser(description="아라 매수·매도 모델 가상검증 재현 스크립트")
    p.add_argument("--list-40", action="store_true", help="sbot 40건 목록만 출력")
    p.add_argument("--exit", action="store_true", help="매도 모델 리플레이 실행")
    p.add_argument("--buy", action="store_true", help="매수 집행 모델 리플레이 실행")
    p.add_argument("--fee", type=float, default=0.0022, help="왕복 거래비용 (기본 0.0022)")
    args = p.parse_args()

    run_all = not (args.list_40 or args.exit or args.buy)
    if args.list_40 and not (args.exit or args.buy):
        run_exit_replay(args.fee, print_list=True)
        return
    if run_all or args.exit:
        run_exit_replay(args.fee, print_list=True)
    if run_all or args.buy:
        run_buy_replay(args.fee)


if __name__ == "__main__":
    main()
