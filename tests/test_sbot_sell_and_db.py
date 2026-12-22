"""sbot — 손절/트레일링 실패 처리, 물타기 DB 합산, 애프터장 매도가, 키키 결과 보고."""
import os
import sqlite3
import unittest

from _helpers import stub, use_temp_cwd

for _n in ["notifier", "sbot_analyzer", "risk_manager", "candidate_pool", "account_sync", "master_db"]:
    stub(_n)
stub("notifier", Notifier=object)
stub("sbot_analyzer", SwingAnalyzer=object)
stub("risk_manager", RiskManager=object)
stub("kis_api", KisAPI=object)

_tmp = use_temp_cwd()
import sbot_strategy  # noqa: E402
import sbot_db        # noqa: E402
import sbot           # noqa: E402

sbot._master_record = sbot._master_remove = sbot._master_upsert = None
sbot.BOT_STATE_FILE = "sbot_state.json"


def tracker(stage=0, **kw):
    t = {"peak_rate": 0, "peak_price": 100, "stage": stage, "buy2_done": True, "buy1_price": 100,
         "stop_price": 95, "target1": 120, "target_next": 120, "atr_val": 2.5,
         "buy_date": "2026-10-01", "last_entry": 100}
    t.update(kw)
    return t


class StrategySellFailure(unittest.TestCase):
    def setUp(self):
        self.s = sbot_strategy.SwingStrategy()

    def _check(self, pt, price, sell_ok, losses):
        return self.s.check_sell("X", {"entry_price": 100, "qty": 10}, {"stck_prpr": str(price)},
                                 "normal", pt, False, lambda *a: None,
                                 lambda *a: sell_ok, lambda: losses.append(1))

    def test_failed_stop_loss_keeps_tracker_and_counter(self):
        pt, losses = {"X": tracker()}, []
        self.assertIsNone(self._check(pt, 94, False, losses))
        self.assertIn("X", pt); self.assertEqual(losses, [])
        self.assertEqual(self._check(pt, 94, True, losses), "손절")
        self.assertNotIn("X", pt); self.assertEqual(losses, [1])

    def test_failed_trailing_keeps_stage(self):
        pt = {"X": tracker(stage=1, peak_rate=.2, peak_price=120, stop_price=103, target_next=130)}
        self.assertIsNone(self._check(pt, 113, False, []))
        self.assertEqual(pt["X"]["stage"], 1)


class StrategyOct12(unittest.TestCase):
    """2026-10-12 대장 결정 — 손절 상한 -10%, 물타기 끔, +8%에 30%, 고점 -5% 트레일링."""
    def setUp(self):
        self.s = sbot_strategy.SwingStrategy()
        self.sold, self.bought = [], []

    def _check(self, pt, price, qty=10):
        return self.s.check_sell("X", {"entry_price": 100, "qty": qty}, {"stck_prpr": str(price)},
                                 "normal", pt, False, lambda *a: self.bought.append(a),
                                 lambda *a: self.sold.append(a) or True, lambda: None, ma20=90)

    def test_stop_capped_for_new_levels(self):
        self.assertEqual(self.s.calc_atr_levels(100, 0.08)["stop_price"], 90)   # ATR×2=-16% → -10%
        self.assertEqual(self.s.calc_atr_levels(100, 0.02)["stop_price"], 90)   # ★ 12-05 ATR 얕아도 고정 -10%(USE_ATR_STOP=False)

    def test_existing_position_stop_kept(self):
        pt = {"X": tracker(stop_price=80)}       # 이미 보유 중 — 손절가 그대로(대장 결정)
        self._check(pt, 95)
        self.assertEqual(pt["X"]["stop_price"], 80); self.assertEqual(self.sold, [])

    def test_hold_never_stopped_but_rides_new_take_profit(self):
        pt = {"X": tracker(hold=True)}
        self.assertIsNone(self._check(pt, 80))   # 홀드 — 손절 안 함
        self._check(pt, 105)                     # +5% — 30% 익절, 홀드 해제(12-03 +8→+5)
        self.assertEqual(self.sold[0][1], 3); self.assertFalse(pt["X"]["hold"])

    def test_no_averaging_down(self):
        self._check({"X": tracker(buy2_done=False)}, 96)
        self.assertEqual(self.bought, [])

    def test_first_take_profit_sells_30pct(self):
        pt = {"X": tracker()}
        self.assertIsNone(self._check(pt, 104.9)); self.assertEqual(self.sold, [])   # +5% 전엔 안 팖
        self._check(pt, 105)
        self.assertEqual(self.sold[0][1], 3); self.assertIn("30%", self.sold[0][2])
        self.assertEqual(pt["X"]["stage"], 1)
        self.sold.clear()
        self._check({"X": tracker()}, 105, qty=2)
        self.assertEqual(self.sold[0][1], 1)    # 최소 1주, 나머지 1주

    def test_trailing_3pct_from_peak(self):
        # ★ 12-03 대장 -5% → -3%
        pt = {"X": tracker(stage=1, peak_rate=.2, peak_price=120)}
        self.assertIsNone(self._check(pt, 116.5))  # 고점 -2.9%
        self.assertEqual(self._check(pt, 116.3, qty=7), "트레일링")
        self.assertEqual(self.sold[-1][1], 7)


class SwingDBSecondBuy(unittest.TestCase):
    def test_second_buy_merges_into_open_row(self):
        db = sbot_db.SwingDB(); db.init_db()
        db.save_buy("A", 100, 10, 50, "r")
        self.assertTrue(db.add_to_open_buy("A", 90, 10))
        con = sqlite3.connect(sbot_db.SBOT_HIST_DB)
        self.assertEqual(con.execute("select buy_price, qty from trades where code='A'").fetchall(),
                         [(95.0, 20)])
        db.save_sell("A", 110, "half", sold_qty=10); db.save_sell("A", 120, "rest")
        self.assertEqual(con.execute("select count(*) from trades where code='A' "
                                     "and sell_price is null").fetchone()[0], 0)
        self.assertFalse(db.add_to_open_buy("NONE", 1, 1))

    def test_sell_uses_real_avg(self):
        """★ 12-23 로보티즈: 장부 매수가가 주문 시세(289,500)라 실체결(290,000)과 달랐음 → 매도 때 실계좌 평단으로."""
        db = sbot_db.SwingDB(); db.init_db()
        db.save_buy("RB", 289500, 4, 88, "r")
        db.save_sell("RB", 261000, "손절", buy_price=290000)
        con = sqlite3.connect(sbot_db.SBOT_HIST_DB)
        self.assertEqual(con.execute("select buy_price, profit_rate from trades where code='RB'").fetchone(),
                         (290000.0, -10.0))

    def test_manual_sell_closes_adopted_open_row(self):
        """★ 10-22 대덕전자 — 재시작 때 받아둔 열린 행이 있으면 수동매도가 그 행을 닫음(유령 행 방지), 일부 매도는 떼어냄."""
        db = sbot_db.SwingDB(); db.init_db()
        con = sqlite3.connect(sbot_db.SBOT_HIST_DB)
        con.execute("insert into trades (code, buy_price, buy_time, qty) values ('M', 100, 'x', 15)"); con.commit()
        db.save_manual_trade("M", "엠", 100, 110, 15, "수동매도")
        self.assertEqual(con.execute("select count(*), sum(sell_price is null) from trades where code='M'").fetchone(), (1, 0))
        con.execute("insert into trades (code, buy_price, buy_time, qty) values ('P', 100, 'x', 10)"); con.commit()
        db.save_manual_trade("P", "피", 100, 120, 4, "수동매도")
        self.assertEqual(con.execute("select qty, sell_price from trades where code='P' order by id").fetchall(),
                         [(6, None), (4, 120.0)])
        db.save_manual_trade("N", "새것", 50, 55, 3, "수동매도")                  # 열린 행 없으면 예전처럼 새 행
        self.assertEqual(con.execute("select qty, sell_price from trades where code='N'").fetchall(), [(3, 55.0)])


class API:
    def __init__(self):
        self.ok, self.sells = True, []
    def sell(self, c, q, price=0):
        self.sells.append(price)
        self.last_sell_order = {"code": c, "orgno": "O", "odno": "N1", "qty": q, "excg": "NXT"}
        return self.ok
    def cancel_order(self, orgno, odno, code, qty, excg=None):
        self.cancels = getattr(self, "cancels", []) + [(odno, code, qty, excg)]; return True
    def get_market_data(self, c): return {"stck_prpr": "1000"}


def mk():
    b = object.__new__(sbot.SBot)
    b.api, b.db = API(), sbot_db.SwingDB()
    b.db.init_db()
    b.positions, b.peak_tracker, b.buy_context = {}, {}, {}
    b.sold_today, b.code_name_map, b._recent_sells = {}, {}, {}
    b.market_status = "normal"
    b._notify = lambda *a, **k: None
    return b


class SbotSell(unittest.TestCase):
    def test_closing_auction_defers_without_calling_api(self):
        # ★ 2026-10-08: 장종료동시마감(15:20~15:30)엔 매도 시도 자체를 보류(API 호출 없음).
        #   ★ 12-06 대장 (나)안: 애프터장(15:30~20:00)은 이제 매도함(AfterHoursSell 참고) — 막는 건 동시호가 10분만.
        sbot.now_hhmm = lambda: "1525"
        b = mk(); b.positions = {"C": {"entry_price": 900, "qty": 5}}; b.peak_tracker = {"C": {"stage": 1}}
        self.assertFalse(b._do_sell("C", 5, "트레일링", 1000))
        self.assertEqual(b.api.sells, [])
        self.assertIn("C", b.peak_tracker)   # 보류 — tracker 그대로 유지

    def test_premarket_passes_price(self):
        sbot.now_hhmm = lambda: "0830"
        b = mk(); b.positions = {"D": {"entry_price": 900, "qty": 5}}
        b._do_sell("D", 5, "x", 1000)
        self.assertEqual(b.api.sells[-1], 1000)

    def test_offhours_loss_held_profit_sold(self):
        """★ 12-23 대장 "프리장과 애프터장은 익절만"(로보티즈 19:44 애프터장 -10% 손절) — 장외 손실 매도 보류."""
        for t in ("0830", "1944"):
            sbot.now_hhmm = lambda t=t: t
            b = mk(); b.positions = {"R": {"entry_price": 290000, "qty": 4}}
            self.assertFalse(b._do_sell("R", 4, "손절(-10.00%)", 261000))
            self.assertEqual(b.api.sells, [])
            self.assertTrue(b._do_sell("R", 4, "트레일링", 300000))           # 익절은 그대로
            b2 = mk(); b2.positions = {"R": {"entry_price": 290000, "qty": 4}}
            self.assertTrue(b2._do_sell("R", 4, "즉시매도(AI비서)", 261000))  # 대장 명령은 그대로
        sbot.now_hhmm = lambda: "0905"
        b = mk(); b.positions = {"R": {"entry_price": 290000, "qty": 4}}
        self.assertTrue(b._do_sell("R", 4, "손절(-10.00%)", 261000))         # 정규장 손절은 그대로

    def test_kiki_sell_failure_reported(self):
        res = {}
        sbot._write_cmd_result = lambda r: res.update(r=r)
        b = mk(); b.positions = {"E": {"entry_price": 900, "qty": 5}}; b.api.ok = False
        b._handle_pending_command({"pending_cmd": {"type": "sell", "code": "E"}})
        self.assertTrue(res["r"].startswith("❌"))


class SbotLossLimit(unittest.TestCase):
    def test_amount_limit(self):
        b = object.__new__(sbot.SBot)
        b.positions, b.peak_tracker, b.daily_loss_count, b.notes = {}, {}, 0, []
        b._notify = lambda m, critical=False: b.notes.append(m)
        b.risk = type("R", (), {"should_stop_trading": lambda self, n: (True, "손절 9회")})()   # 횟수 한도는 안 씀
        b.db = type("D", (), {"get_today_realized": lambda self: -500_000})()
        boom = [{"code": "X"}]                         # 한도에 걸리면 후보를 아예 안 봄
        b._execute_buys_unified(boom, "1000", 10_000_000)
        self.assertEqual(len(b.notes), 1); self.assertIn("신규매수 중단", b.notes[0])
        b._execute_buys_unified(boom, "1010", 10_000_000)
        self.assertEqual(len(b.notes), 1)
        self.assertNotIn("손절 9회", " ".join(b.notes))


class SbotWeakMarket(unittest.TestCase):
    """2026-10-12 — 국면 50% 미만이면 매수금 절반(마지막 슬롯도 목표금액 한도 뒤 절반)."""
    def _bot(self, breadth):
        b = object.__new__(sbot.SBot)
        b.notes = []
        b._notify = lambda m, critical=False: b.notes.append(m)
        sbot.market_regime.latest = lambda: ("2026-10-08", breadth)
        return b

    def test_half(self):
        old = sbot.market_regime.latest
        try:
            base = sbot.BUY_1ST_AMT_BASE
            self.assertEqual(self._bot(48.0)._regime_amount(base), base // 2)
            self.assertEqual(self._bot(48.0)._regime_amount(3_000_000), base // 2)   # 마지막 슬롯(현금 전부)
            self.assertEqual(self._bot(48.0)._regime_amount(400_000), 400_000)        # 켈리로 작게 잡히면 그대로(한도만 원 시드 절반)
            amt = base // 2 - 3                                                        # ★ 10-28 원 시드 절반 이하로 남은 현금 → 다 씀(예전엔 그 절반)
            self.assertEqual(self._bot(48.0)._regime_amount(amt), amt)
            self.assertEqual(self._bot(55.0)._regime_amount(3_000_000), 3_000_000)
            self.assertEqual(self._bot(None)._regime_amount(base), base)
            b = self._bot(48.0); b._regime_amount(base)
            self.assertIn("약한 장", b.notes[0]); b._regime_amount(base); self.assertEqual(len(b.notes), 1)
        finally:
            sbot.market_regime.latest = old


class OpenUp(unittest.TestCase):
    """★ 10-28 대장 추가매수(삼성E&A 6주 → 더 삼) — 장부 열린 행 수량·평단을 잔고 기준으로, 줄어든 경우는 안 건드림."""
    def test_sync_open_up(self):
        import sbot_db
        db = sbot_db.SwingDB()
        db.init_db()
        db.save_buy(code="028050", buy_price=64000, qty=6, ai_score=0, ai_reason="", stock_name="삼성E&A", buy_tag="sub")
        self.assertTrue(db.sync_open_up("028050", 12, 63500))
        self.assertFalse(db.sync_open_up("028050", 12, 63500))           # 같으면 그대로
        self.assertFalse(db.sync_open_up("028050", 5, 63500))            # 줄어든 건 다른 경로(수동 일부매도)
        import sqlite3 as _sq
        row = _sq.connect(sbot_db.SBOT_HIST_DB).execute(
            "SELECT qty, buy_price FROM trades WHERE code='028050' AND sell_price IS NULL").fetchone()
        self.assertEqual(row, (12, 63500))
        # 열린 행이 두 줄(로보티즈 4주@345,500 + 1주@333,000 = 5주, 잔고도 5주)이면 안 건드림 — 합계로 비교
        db.save_buy(code="108490", buy_price=345500, qty=4, ai_score=0, ai_reason="")
        db.save_buy(code="108490", buy_price=333000, qty=1, ai_score=0, ai_reason="")
        self.assertFalse(db.sync_open_up("108490", 5, 343000))
        self.assertTrue(db.sync_open_up("108490", 7, 340000))            # 2주 더 → 마지막 행 3주, 전체 평단 340,000
        rows = _sq.connect(sbot_db.SBOT_HIST_DB).execute(
            "SELECT qty, buy_price FROM trades WHERE code='108490' AND sell_price IS NULL ORDER BY id").fetchall()
        self.assertEqual([q for q, _ in rows], [4, 3])
        self.assertAlmostEqual(sum(q * p for q, p in rows) / 7, 340000)
        # ★ 10-29 장중 새로 산 종목(장부에 행 없음)은 '수동' 열린 행으로 추가
        self.assertTrue(db.sync_open_up("328380", 40, 25000, name="비나텍"))
        self.assertEqual(_sq.connect(sbot_db.SBOT_HIST_DB).execute(
            "SELECT stock_name, qty, buy_price, buy_tag FROM trades WHERE code='328380' AND sell_price IS NULL").fetchone(),
            ("비나텍", 40, 25000.0, "수동"))


class PoolLiquidity(unittest.TestCase):
    """★ 10-28 대장 — 통합 4소스(모멘텀·추세·완화·유튜브)도 시총 3,000억·20일 평균 거래대금 30억 이상만(파로스아이바이오 763억·4억 사례)."""
    def test_reason(self):
        R = sbot.pool_liquidity_reason
        self.assertIn("시총", R(763, 4.0))
        self.assertIn("거래대금", R(5000, 4.0))
        self.assertIn("모름", R(5000, None))
        self.assertEqual(R(5000, 45.0), "")
        self.assertEqual(sbot.POOL_GRADES, ("momentum", "trend", "light", "youtube"))

    def test_avg_value(self):
        import sqlite3 as _sq
        c = _sq.connect("daily.db")
        c.execute("CREATE TABLE kr_stock_daily_data (stock_name TEXT, date TEXT, trade_value INTEGER)")
        c.executemany("INSERT INTO kr_stock_daily_data VALUES (?,?,?)",
                      [("가", f"2026-10-{d:02d}", 4e8) for d in range(1, 25)] + [("나", "2026-10-01", 9e9)])
        c.commit(); c.close()
        self.assertAlmostEqual(sbot.avg_trade_value_eok("가", db="daily.db"), 4.0)
        self.assertIsNone(sbot.avg_trade_value_eok("나", db="daily.db"))        # 5일 미만이면 모름


class SbotPauseDownMarket(unittest.TestCase):
    """2026-10-17 — 전날 하락장(국면<35%)·전날 투매(리나 15:40 기록)면 신규매수 쉬기."""
    def test_reason(self):
        import json as _j
        R = sbot.SBot._down_market_reason
        self.assertIn("하락장", R(("2026-10-16", 30.0), "없음.json"))
        self.assertEqual(R(("2026-10-16", 40.0), "없음.json"), "")
        self.assertEqual(R(None, "없음.json"), "")                     # 국면 못 구하면 막지 않음
        with open("cap.json", "w", encoding="utf-8") as f:
            _j.dump({"date": "2026-10-16", "share": 54.2}, f)
        self.assertIn("전날 투매(신저가 54%)", R(("2026-10-16", 40.0), "cap.json"))
        self.assertEqual(R(("2026-10-17", 40.0), "cap.json"), "")       # 투매 기록이 그 전날 것이 아니면 무시
        old = sbot.PAUSE_BELOW_PCT
        try:
            sbot.PAUSE_BELOW_PCT = 0
            self.assertEqual(R(("2026-10-16", 30.0), "cap.json"), "")   # .env로 끄기
        finally:
            sbot.PAUSE_BELOW_PCT = old

    def test_buys_skipped(self):
        old, old_slots = sbot.market_regime.latest, sbot.DOWN_SLOTS
        try:
            sbot.DOWN_SLOTS = 0                                         # 10-27 하락장 1슬롯을 끈 경우 = 예전처럼 완전 쉬기
            sbot.market_regime.latest = lambda: ("2026-10-16", 30.0)
            b = object.__new__(sbot.SBot)
            b.positions, b.peak_tracker, b.notes = {}, {}, []
            b._notify = lambda m, critical=False: b.notes.append(m)
            b.db = type("D", (), {"get_today_realized": lambda self: 0})()
            b._execute_buys_unified([{"code": "X"}], "1000", 10_000_000)   # 후보를 보면 KeyError(grade) — 안 봐야 함
            self.assertIn("신규매수 쉬기", b.notes[0])
        finally:
            sbot.market_regime.latest, sbot.DOWN_SLOTS = old, old_slots

    def test_lina_swing_skip_in_buy_loop(self):
        """★ 12-07 아라 리나 리뷰 1 — 리나 스윙 등록(@s) 종목은 신규 매수 루프에서 건너뜀."""
        import inspect
        src = inspect.getsource(sbot.SBot._execute_buys_unified)
        self.assertIn("_lina_swing_codes()", src)
        self.assertIn("if code in _lina_s:", src)

    def test_down_slot(self):
        # ★ 10-27 대장 — 하락장에도 1슬롯은 운영. 하락장에 산 종목(상태파일)이 아직 보유 중이면 안 삼, 팔렸으면 정리 후 다시 1자리
        st = {"down_slot_codes": ["A"]}
        old = sbot._read_state, sbot._update_state, sbot.market_regime.latest
        try:
            sbot._read_state = lambda: dict(st)
            sbot._update_state = lambda **kw: st.update(kw)
            sbot.market_regime.latest = lambda: ("2026-10-16", 30.0)
            b = object.__new__(sbot.SBot)
            b.positions, b.peak_tracker, b.notes = {"A": {}}, {}, []
            b._notify = lambda m, critical=False: b.notes.append(m)
            b.db = type("D", (), {"get_today_realized": lambda self: 0})()
            self.assertEqual(b._down_slots_left(), 0)
            b._execute_buys_unified([{"code": "X"}], "1000", 10_000_000)   # 슬롯 찼으면 후보를 안 봄
            self.assertIn("1슬롯만 운영", b.notes[0])
            b.positions = {}                                                # A가 팔림
            self.assertEqual(b._down_slots_left(), 1)
            self.assertEqual(st["down_slot_codes"], [])
            b._regime = ("x", None)
            sbot.market_regime.latest = lambda: ("2026-10-16", 30.0)
            b._pause_reason = ""
            b.market_status = "normal"
            reached = []
            b._intraday_guard = type("G", (), {"check": lambda self, d, t: (reached.append(t) or "멈춤", False)})()
            b._execute_buys_unified([{"code": "X"}], "1000", 10_000_000)   # 자리가 있으면 하락장 관문을 지나 다음 점검까지 감
            self.assertEqual(reached, ["1000"])
        finally:
            sbot._read_state, sbot._update_state, sbot.market_regime.latest = old


class SubGroup(unittest.TestCase):
    """★ 10-21 관심그룹 SUB — new와 합치되 중복 빼고, sub에만 있는 종목은 따로 표시."""
    def test_merge(self):
        pool, only = sbot.merge_groups(["A", "B"], ["B", "C", "C", "D"])
        self.assertEqual(pool, ["A", "B", "C", "D"]); self.assertEqual(only, {"C", "D"})
        self.assertEqual(sbot.merge_groups(["A"], []), (["A"], set()))

    def test_load_with_sub_group(self):
        b = object.__new__(sbot.SBot)
        b.code_name_map, b.new_codes_list, b.sub_codes = {}, [], set()

        class Api:
            def get_watchlist_groups(self, hts_id):
                return {"001": "NEW", "002": "SUB", "003": "반도체"}

            def get_watchlist_stocks(self, grp, hts_id, cmap):
                return {"001": [("111111", "a"), ("222222", "b")], "002": [("222222", "b"), ("333333", "c")]}[grp]
        b.api = Api()
        os.environ["KIS_HTS_ID2"] = "x"
        b._load_new_codes()
        self.assertEqual(b.new_codes_list, ["111111", "222222", "333333"]); self.assertEqual(b.sub_codes, {"333333"})


class MarketStatusGate(unittest.TestCase):
    """★ 10-22 장 상태 판단(코스피 -2% 약세·-4.5% 중단) 끔 — 상태는 늘 normal, 장 초반 급락 강제 중단도 안 함."""
    def test_off_by_default(self):
        self.assertFalse(sbot.MARKET_STATUS_GATE)
        b = object.__new__(sbot.SBot)
        b.market_status, b._notify = "normal", lambda *a, **k: None

        class Api:
            def get_market_index(self): return {"kospi": -5.0, "kosdaq": -6.0}
        b.api = Api()
        b._update_market_status()
        self.assertEqual((b.market_status, b.market_rate), ("normal", -5.0))
        b._prev_kospi = -3.5
        self.assertFalse(b._check_opening_crash("0910"))


class RankKeyTieBreak(unittest.TestCase):
    """12-05: 바닥점수 110 동점 → 소스 실측 순(모멘텀>S7>완화>관심그룹>유튜브) → AI 점수."""
    def test_order(self):
        b = sbot.SBot.__new__(sbot.SBot)
        cs = [{"grade": "youtube", "score": 50}, {"grade": "light", "score": 50},
              {"grade": "momentum", "score": 75}, {"grade": sbot.SLOT_S7, "score": 60},
              {"grade": sbot.SLOT_KISNEW, "score": 90}, {"grade": "light", "score": 70}]
        got = [(c["grade"], c["score"]) for c in sorted(cs, key=b._rank_key, reverse=True)]
        self.assertEqual(got, [("momentum", 75), (sbot.SLOT_S7, 60), ("light", 70), ("light", 50),
                               (sbot.SLOT_KISNEW, 90), ("youtube", 50)])


class FixedStop(unittest.TestCase):
    """12-05 대장: ATR 손절 빼고 고정 -10%(ATR 있든 없든)."""
    def test_fixed(self):
        st = sbot_strategy.SwingStrategy()
        for atr in (0.0, 0.02, 0.09):
            self.assertEqual(st.calc_atr_levels(10_000, atr)["stop_price"], 9_000)


class LowVolFilter(unittest.TestCase):
    """12-06 대장: 60일 하루 변동 3% 미만 일반 후보 제외 — 하락장·S7 예외."""
    def _bot(self, breadth):
        b = sbot.SBot.__new__(sbot.SBot)
        b._market_breadth = lambda: breadth
        return b

    def test_filter(self):
        vols = {"느림": 2.1, "보통": 4.5, "대형": 1.8}
        old = sbot.daily_vol_pct
        sbot.daily_vol_pct = lambda n, **k: vols.get(n)
        try:
            cs = [{"name": "느림", "grade": "light"}, {"name": "보통", "grade": "light"},
                  {"name": "대형", "grade": sbot.SLOT_S7}, {"name": "모름", "grade": "youtube"}]
            got = [c["name"] for c in self._bot(55)._drop_low_vol(cs)]
            self.assertEqual(got, ["보통", "대형", "모름"])
            self.assertEqual(len(self._bot(20)._drop_low_vol(cs)), 4)          # 하락장은 안 거름
        finally:
            sbot.daily_vol_pct = old


class DailyResetScoreCache(unittest.TestCase):
    """12-06 아라 검토 3-3: 하루 바뀌면 AI 점수 캐시도 비움."""
    def test_reset(self):
        b = sbot.SBot.__new__(sbot.SBot)
        b.api = type("A", (), {})()
        b.score_cache = {"005930": (90, {})}
        old = sbot._update_state
        sbot._update_state = lambda **k: None
        try:
            b._daily_reset("2026-12-08")
        finally:
            sbot._update_state = old
        self.assertEqual(b.score_cache, {})


class AfterHoursSell(unittest.TestCase):
    """12-06 대장 (나)안: sbot 애프터장(15:30~20:00) 매도 열기 — 15:20~15:30·08:50~09:00·20:00~08:00만 막음, 애프터장은 price=0."""
    def _bot(self):
        b = sbot.SBot.__new__(sbot.SBot)
        b.calls = []
        b.api = type("A", (), {"sell": lambda s_, code, qty, price=0: b.calls.append(price) or False})()
        return b

    def test_windows(self):
        old = sbot.now_hhmm
        try:
            for t, called, price in (("1525", False, None), ("1545", True, 0), ("1959", True, 0), ("2005", False, None),
                                     ("0855", False, None), ("0810", True, 1000), ("1000", True, 0)):
                b = self._bot()
                sbot.now_hhmm = lambda t=t: t
                b._do_sell("005930", 1, "test", 1000.0)
                self.assertEqual(bool(b.calls), called, t)
                if called:
                    self.assertEqual(b.calls[0], price, t)
        finally:
            sbot.now_hhmm = old


class PendingExtSell(unittest.TestCase):
    """12-06 아라 검토 1-1: 프리장·애프터장 지정가 매도는 체결 확인 뒤 기록, 2분 미체결이면 남은 주문 취소."""
    def _open(self, b):
        return sqlite3.connect("sbot_trade_history.db").execute("SELECT count(*) FROM trades WHERE code='E' AND sell_price IS NOT NULL").fetchone()[0]

    def setUp(self):
        sbot.now_hhmm = lambda: "1600"
        self.b = mk(); self.b._pending_sells = {}
        self.b.positions = {"E": {"entry_price": 900, "qty": 10}}
        self.b.peak_tracker = {"E": {"stage": 1}}

    def test_filled_then_booked(self):
        b = self.b
        self.assertTrue(b._do_sell("E", 10, "트레일링", 1000))
        self.assertIn("E", b._pending_sells); self.assertIn("E", b.positions)       # 아직 기록 안 함
        b._settle_pending_sells({})                                                  # 잔고에서 사라짐 = 체결
        self.assertNotIn("E", b._pending_sells); self.assertNotIn("E", b.positions)

    def test_unfilled_cancelled(self):
        b = self.b
        b._do_sell("E", 10, "트레일링", 1000)
        b._pending_sells["E"]["ts"] -= sbot.PENDING_SELL_SEC + 1
        b._settle_pending_sells({"E": {"qty": 10}})
        self.assertEqual(b.api.cancels[-1], ("N1", "E", 10, "NXT"))
        self.assertIn("E", b.positions); self.assertEqual(b.positions["E"]["qty"], 10)   # 그대로 보유, 다음에 다시

    def test_partial_fill(self):
        b = self.b
        b._do_sell("E", 10, "트레일링", 1000)
        b._pending_sells["E"]["ts"] -= sbot.PENDING_SELL_SEC + 1
        b._settle_pending_sells({"E": {"qty": 4}})
        self.assertEqual(b.api.cancels[-1][2], 4)                                    # 남은 4주만 취소
        self.assertEqual(b.positions["E"]["qty"], 4)

    def test_unfilled_partial_restores_stage0_tracker(self):
        """★ 12-08 아라 P1-2 — 30% 익절이 하나도 안 팔리고 취소되면 접수 전 tracker(stage 0)로 되돌림."""
        b = self.b
        b.peak_tracker = {"E": {"stage": 0, "stop_price": 810}}
        b._do_sell("E", 3, "익절5%달성30%", 1000)
        b.peak_tracker["E"] = {"stage": 1, "stop_price": 0}                         # 익절 로직이 접수 때 단계를 올림
        b._pending_sells["E"]["ts"] -= sbot.PENDING_SELL_SEC + 1
        b._settle_pending_sells({"E": {"qty": 10}})
        self.assertEqual(b.peak_tracker["E"]["stage"], 0)

    def test_regular_hours_also_waits_for_fill(self):
        """★ 12-08 정규장 시장가도 체결 확인 뒤 기록(VI·하한가 대비), 5분까지 기다림."""
        sbot.now_hhmm = lambda: "1000"
        b = self.b
        b._do_sell("E", 10, "트레일링", 1000)
        self.assertIn("E", b._pending_sells); self.assertIn("E", b.positions)
        self.assertEqual(b._pending_sells["E"]["ttl"], sbot.PENDING_SELL_SEC_REGULAR)
        b._pending_sells["E"]["ts"] -= sbot.PENDING_SELL_SEC + 1                     # 2분 지나도(VI 단일가) 아직 안 취소
        b._settle_pending_sells({"E": {"qty": 10}})
        self.assertIn("E", b._pending_sells)
        b._settle_pending_sells({})                                                  # 체결되면 기록
        self.assertNotIn("E", b.positions)


class SbotDBVoidUpdate(unittest.TestCase):
    """12-06 아라 검토 1-2: 미체결 취소 — 0주면 매수 줄 삭제, 일부 체결이면 수량·평단 보정."""
    def test_void_and_update(self):
        d = sbot_db.SwingDB(); d.init_db()
        c = sqlite3.connect("sbot_trade_history.db")
        c.execute("INSERT INTO trades (code, stock_name, buy_price, buy_time, qty) VALUES ('V1','v',1000,'2026-12-08T10:00',10)")
        c.execute("INSERT INTO trades (code, stock_name, buy_price, buy_time, qty) VALUES ('V2','w',1000,'2026-12-08T10:00',10)")
        c.commit()
        self.assertTrue(d.void_buy("V1"))
        self.assertTrue(d.update_open_buy("V2", 4, 1010))
        rows = dict((r[0], (r[1], r[2])) for r in c.execute("SELECT code, qty, buy_price FROM trades WHERE code IN ('V1','V2')"))
        self.assertNotIn("V1", rows); self.assertEqual(rows["V2"], (4, 1010))


if __name__ == "__main__":
    unittest.main()
