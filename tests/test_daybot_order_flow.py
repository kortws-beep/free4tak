"""daybot 주문 흐름 — "접수≠체결" 대응(2026-10-06) 시나리오.

매도 미체결/부분체결/거부, 매수 취소 후 부분체결, 수동 일부매도,
잔고 {} 오류, 키키 매도 결과 보고를 가짜 API로 재현한다."""
import os
import threading
import time
import unittest

from _helpers import stub, use_temp_cwd

for _n in ["kis_websocket", "kiwoom_api", "notifier", "master_db", "sector_monitor"]:
    stub(_n)
stub("kis_websocket", KisWebSocket=object)
stub("kiwoom_api", KiwoomAPI=object)
stub("notifier", Notifier=object)
stub("kis_api", KisAPI=object)

_tmp = use_temp_cwd()
import daybot  # noqa: E402

daybot.BOT_STATE_FILE = "test_state.json"
daybot._master_record = daybot._master_remove = daybot._master_upsert = None


class WS:
    def __init__(self):
        self.live_prices, self.positions = {}, {}
    def subscribe_price(self, c): pass
    def unsubscribe_price(self, c): pass


class DB:
    def __init__(self):
        self.calls = []
    def __getattr__(self, n):
        return lambda *a, **k: self.calls.append((n, a, k))


class API:
    def __init__(self):
        self.sell_ok, self.real, self.cancel_ok, self.sells = True, {}, True, []
    def sell(self, code, qty, price=0):
        self.sells.append((code, qty, price))
        self.last_sell_order = {"code": code, "orgno": "O", "odno": "S1", "qty": qty, "excg": "NXT"}
        return self.sell_ok
    def get_current_positions(self, force=False): return self.real
    def cancel_order(self, *a, **k):
        self.cancels = getattr(self, "cancels", []) + [(a, k)]; return self.cancel_ok
    def get_market_data(self, c): return {"stck_prpr": "10000"}
    def get_period_trade_profit(self, a, b): return {"trades": []}


def mk():
    b = object.__new__(daybot.DayBot)
    b.api, b.db, b._ws, b.notes = API(), DB(), WS(), []
    b._notify = lambda m, critical=False: b.notes.append((critical, m))
    b.positions, b.code_name_map, b.sold_today, b._pending_orders = {}, {}, {}, {}
    b._sell_verify, b._cancel_reconcile, b._sell_fail, b._partial_verify = {}, {}, {}, {}
    b._empty_balance_streak = 0
    b._positions_lock = threading.Lock()
    b._last_manual_check_ts = 0
    return b


def pos(q=10, entry=10000, age=1000):
    return {"entry_price": entry, "qty": q, "buy_time": "x", "source_tier": "t", "buy_tag": "t",
            "peak_price": None, "buy_ts": time.time() - age, "held_trading_days": 0}


def expire(d, code):
    d[code]["ts"] -= 200


def booked(b):
    return [c for c in b.db.calls if c[0] == "save_sell"]


class DaybotOrderFlow(unittest.TestCase):
    def setUp(self):
        daybot.now_hhmm = lambda: "1000"   # 정규장

    def test_after_regular_hours_defers_without_calling_api(self):
        # ★ 2026-10-08: 장종료동시마감(15:20~15:30)은 시장가 거부 → 매도 시도 자체를 보류(API 호출 없음).
        daybot.now_hhmm = lambda: "1525"
        b = mk(); b.positions["0035S0"] = pos()
        self.assertFalse(b._do_sell("0035S0", 10, "손절", 9600))
        self.assertEqual(b.api.sells, [])
        self.assertIn("0035S0", b.positions)
        # ★ 11-04 애프터장(15:30~20:00)은 NXT 지정가로 매도함(대장 "그거도 풀어")
        daybot.now_hhmm = lambda: "1600"
        b = mk(); b.positions["0035S0"] = pos()
        # ★ 12-23 대장 "프리장과 애프터장은 익절만" — 평단 아래(손절)는 보류, 익절은 나감, 대장 즉시매도는 나감
        self.assertFalse(b._do_sell("0035S0", 10, "손절", 9600))
        self.assertEqual(b.api.sells, [])
        b = mk(); b.positions["0035S0"] = pos()
        self.assertTrue(b._do_sell("0035S0", 10, "트레일링", 10500))
        self.assertEqual(b.api.sells[-1][:2], ("0035S0", 10))
        b = mk(); b.positions["0035S0"] = pos()
        self.assertTrue(b._do_sell("0035S0", 10, "즉시매도(AI비서)", 9600))

    def test_unfilled_sell_is_readopted_not_booked(self):
        b = mk(); b.positions["0035S0"] = pos()
        self.assertTrue(b._do_sell("0035S0", 10, "손절", 9600))
        self.assertNotIn("0035S0", b.positions)
        self.assertEqual(b.api.sells[-1][2], 0, "정규장도 price=0(daybot._do_sell 관례)")
        expire(b._sell_verify, "0035S0")
        b.api.real = {"0035S0": {"qty": 10, "entry_price": 10000}}
        self.assertTrue(b._reconcile_due())
        b._reconcile_with_account()
        self.assertEqual(b.positions["0035S0"]["qty"], 10)
        self.assertFalse(booked(b))
        self.assertTrue(any(c for c, _ in b.notes))
        # ★ 12-06 아라 검토 1-1: 되살리기 전에 걸린 매도 주문(S1) 10주를 취소
        a, k = b.api.cancels[-1]
        self.assertEqual((a[1], a[2], a[3], k.get("excg")), ("S1", "0035S0", 10, "NXT"))

    def test_premarket_sell_passes_price(self):
        daybot.now_hhmm = lambda: "0830"
        b = mk(); b.positions["A"] = pos()
        b._do_sell("A", 10, "x", 10500)
        self.assertEqual(b.api.sells[-1][2], 10500)
        b = mk(); b.positions["B"] = pos()
        self.assertFalse(b._do_sell("B", 10, "손절", 9600))              # ★ 12-23 프리장 손절 보류

    def test_filled_sell_is_booked(self):
        b = mk(); b.positions["005930"] = pos()
        b._do_sell("005930", 10, "트레일링", 10500); expire(b._sell_verify, "005930")
        b.api.real = {"999999": {"qty": 1, "entry_price": 1}}
        b._reconcile_with_account()
        self.assertNotIn("005930", b.positions)
        self.assertEqual(booked(b)[0][2]["sold_qty"], 0)

    def test_partial_sell(self):
        b = mk(); b.positions["005930"] = pos()
        b._do_sell("005930", 10, "손절", 9600); expire(b._sell_verify, "005930")
        b.api.real = {"005930": {"qty": 4, "entry_price": 10000}}
        b._reconcile_with_account()
        self.assertEqual(b.positions["005930"]["qty"], 4)
        self.assertEqual(booked(b)[0][2]["sold_qty"], 6)

    def test_rejected_sell_backs_off(self):
        b = mk(); b.positions["005930"] = pos(); b.api.sell_ok = False
        for _ in range(5):
            b._do_sell("005930", 10, "손절", 9600)
        self.assertEqual(len(b.api.sells), 1)
        self.assertEqual(len(b.notes), 1); self.assertTrue(b.notes[0][0])
        self.assertIn("005930", b.positions)

    def test_cancelled_buy_partial_fill_kept(self):
        b = mk(); b.positions["005930"] = pos(age=40)
        b._pending_orders["005930"] = ("o", "d", 10, time.time() - 60)
        b._check_pending_orders()
        self.assertIn("005930", b._cancel_reconcile)
        expire(b._cancel_reconcile, "005930")
        b.api.real = {"005930": {"qty": 3, "entry_price": 10010}}
        b._reconcile_with_account()
        self.assertEqual(b.positions["005930"]["qty"], 3)
        self.assertEqual(b.positions["005930"]["entry_price"], 10010)
        names = [c[0] for c in b.db.calls]
        self.assertIn("update_open_buy", names); self.assertNotIn("void_buy", names)

    def test_cancelled_buy_unfilled_voided(self):
        b = mk(); b.positions["005930"] = pos(age=40)
        b._pending_orders["005930"] = ("o", "d", 10, time.time() - 60); b._check_pending_orders()
        expire(b._cancel_reconcile, "005930"); b.api.real = {"999999": {"qty": 1}}
        b._reconcile_with_account()
        self.assertNotIn("005930", b.positions)
        self.assertIn("void_buy", [c[0] for c in b.db.calls])

    def test_manual_partial_sell_syncs_qty(self):
        b = mk(); b.positions["005930"] = pos(q=10)
        b.api.real = {"005930": {"qty": 6, "entry_price": 10000}}
        b._reconcile_with_account()
        self.assertEqual(b.positions["005930"]["qty"], 6)
        self.assertFalse(b.positions["005930"].get("partial_done"))      # +5% 전 수동 일부매도 — 1차 익절은 그대로 남김

    def test_manual_partial_in_trailing_counts_as_first_tp(self):
        # ★ 11-27 케이엔제이 — 대장이 트레일링 중 직접 일부 팔면 봇은 1차 익절 다시 안 함
        b = mk(); b.positions["005930"] = dict(pos(q=24), peak_price=11000)
        b.api.real = {"005930": {"qty": 17, "entry_price": 10000}}
        b._reconcile_with_account()
        self.assertEqual(b.positions["005930"]["qty"], 17)
        self.assertTrue(b.positions["005930"]["partial_done"])

    def test_empty_balance_glitch_ignored(self):
        b = mk(); b.positions["005930"] = pos(); b.api.real = {}
        b._reconcile_with_account(); b._reconcile_with_account()
        self.assertIn("005930", b.positions)

    def test_kiki_sell_failure_reported(self):
        st = {}
        daybot.update_state = lambda f, **k: st.update(k)
        b = mk(); b.positions["005930"] = pos(); b.api.sell_ok = False
        b._get_current_price = lambda c: 10000.0
        b._handle_pending_command({"pending_cmd": {"type": "sell", "code": "005930"}})
        self.assertTrue(st["cmd_result"].startswith("❌"))


class DaybotTopupCancel(unittest.TestCase):
    """12-06 아라 검토 1-3: 보충매수만 취소되면 본 물량은 감시 유지(예전엔 통째로 90초 빠졌음) · 대조 중 종목은 다시 안 삼."""
    def test_topup_cancel_keeps_position(self):
        daybot.now_hhmm = lambda: "1000"
        b = mk(); b.positions["T1"] = pos(q=15)                    # 본 10 + 보충 5(주문 때 올려둔 수량)
        b._pending_orders["T1"] = ("O", "B1", 5, time.time() - 999, {"topup": True, "qty": 10, "avg": 10000})
        b.api.real = {"T1": {"qty": 12, "entry_price": 10050}}      # 보충 중 2주만 체결
        b._check_pending_orders()
        self.assertIn("T1", b.positions); self.assertEqual(b.positions["T1"]["qty"], 12)
        self.assertNotIn("T1", b._cancel_reconcile)

    def test_in_flight_blocks_rebuy(self):
        b = mk(); b._sell_verify["X"] = {"ts": time.time()}; b._cancel_reconcile["Y"] = {"ts": time.time()}
        self.assertEqual(b._in_flight(), {"X", "Y"})


class DaybotManualSellMaster(unittest.TestCase):
    """2026-10-13 — 수동매도·수동일부매도도 master_trades에(성적표에서 빠지던 문제, 가온전선)."""
    def setUp(self):
        self.rec = []
        daybot._master_record = lambda **k: self.rec.append(k)

    def tearDown(self):
        daybot._master_record = None

    def test_full_and_partial(self):
        b = mk(); b.positions["A"] = pos(q=10); b.positions["B"] = pos(q=10)
        b.api.real = {"B": {"qty": 6, "entry_price": 10000}, "Z": {"qty": 1}}
        b._reconcile_with_account()
        got = sorted((r["code"], r["qty"], r["sell_reason"]) for r in self.rec)
        self.assertEqual(got, [("A", 10, "수동매도"), ("B", 4, "수동일부매도")])


class DaybotLinaWatches(unittest.TestCase):
    def test_reads_only_daybot_account(self):
        import json, os
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(daybot.__file__))),
                            "lina_bot", "manual_watch_state.json")
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"005930@d": {"account": "daybot", "code": "005930"}, "005930": {"account": "kiwoom"},
                           "000660": {"account": "daybot"}, "003160": {"account": "kiwoom"}, "111111": {}}, f)
            self.assertEqual(daybot._lina_daybot_watches(), {"005930", "000660"})
            self.assertEqual(daybot._lina_all_watches(), {"005930", "000660", "003160", "111111"})
        finally:
            if old is None:
                os.remove(path)
            else:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(old)


class DipEngine(unittest.TestCase):
    """★ 10-30 음봉 엔진 종목은 따로 매도. ★ 10-31 +5%에 50%(실주문 흐름), 손절 -10%(-3.5%엔 안 팜). 일반 종목은 그대로."""
    def setUp(self):
        daybot.now_hhmm = lambda: "1000"

    def _hit(self, b, price):
        b._get_current_price = lambda c: float(price)
        b._check_all_positions_for_exit()

    def test_dip_tp_and_normal(self):
        b = mk(); p = pos(q=10); p["buy_tag"] = daybot.dip_leader.TAG; b.positions["005930"] = p
        b.positions["000660"] = pos(q=10)                                      # 일반 종목
        self._hit(b, 10300)                                                    # +3% — 둘 다 안 팜(10-31부터 음봉도 +5%)
        self.assertEqual(b.api.sells, [])
        self._hit(b, 10500)                                                    # +5% — 음봉 50%·일반 30%
        self.assertEqual(sorted(b.api.sells), [("000660", 3, 0), ("005930", 5, 0)])
        self.assertEqual(b.positions["005930"]["qty"], 5)

    def test_dip_stop_minus10(self):
        b = mk(); p = pos(q=10); p["buy_tag"] = daybot.dip_leader.TAG; b.positions["005930"] = p
        self._hit(b, 9640)                                                     # -3.6% — 예전 손절선, 이제 안 팜
        self.assertEqual(b.api.sells, [])
        self._hit(b, 8990)                                                     # -10.1%
        self.assertEqual([s[0] for s in b.api.sells], ["005930"])


class DaybotFirstTakeProfit(unittest.TestCase):
    """2026-10-12 — +5% 도달 때 30% 매도(트레일링 시작도 +5%), 나머지는 트레일링. 장부는 체결 확인 뒤."""
    def setUp(self):
        daybot.now_hhmm = lambda: "1000"

    def _hit(self, b, price):
        b._get_current_price = lambda c: float(price)
        b._check_all_positions_for_exit()

    def test_sells_30pct_then_trails_rest(self):
        b = mk(); b.positions["005930"] = pos(q=10)
        self._hit(b, 10300)                                   # +3% — 아무것도 안 함
        self.assertEqual(b.api.sells, []); self.assertIsNone(b.positions["005930"]["peak_price"])
        self._hit(b, 10500)                                   # +5% — 30%
        self.assertEqual(b.api.sells, [("005930", 3, 0)])
        self.assertEqual(b.positions["005930"]["qty"], 7)
        self.assertIsNotNone(b.positions["005930"]["peak_price"])
        self.assertFalse(booked(b))                           # 체결 확인 전엔 장부 X
        self._hit(b, 10600)                                   # 한 번만
        self.assertEqual(len(b.api.sells), 1)
        expire(b._partial_verify, "005930")
        b.api.real = {"005930": {"qty": 7, "entry_price": 10000}}
        b._reconcile_with_account()
        self.assertEqual(booked(b)[0][2]["sold_qty"], 3)
        self.assertEqual(b.positions["005930"]["qty"], 7)

    def test_unfilled_partial_restored(self):
        b = mk(); b.positions["005930"] = pos(q=10)
        self._hit(b, 10500)
        expire(b._partial_verify, "005930")
        b.api.real = {"005930": {"qty": 9, "entry_price": 10000}}  # 1주만 체결
        b._reconcile_with_account()
        self.assertEqual(b.positions["005930"]["qty"], 9)
        self.assertEqual(booked(b)[0][2]["sold_qty"], 1)

    def test_too_small_skips(self):
        b = mk(); b.positions["005930"] = pos(q=3)            # ★ 12-08 30% = 0주 → 리나처럼 1주
        self._hit(b, 10500)
        self.assertEqual([x[1] for x in b.api.sells], [1])
        b2 = mk(); b2.positions["005930"] = pos(q=1)          # 1주는 남겨야 하니 건너뜀
        self._hit(b2, 10500)
        self.assertEqual(b2.api.sells, [])
        self.assertTrue(b2.positions["005930"]["partial_done"])

    def test_premarket_retries_after_open(self):
        daybot.now_hhmm = lambda: "0850"
        b = mk(); b.positions["005930"] = pos(q=10)
        self._hit(b, 10500)
        self.assertEqual(b.api.sells, [])
        daybot.now_hhmm = lambda: "0901"
        self._hit(b, 10500)
        self.assertEqual(b.api.sells, [("005930", 3, 0)])

    def test_partial_in_premarket_and_after(self):
        # ★ 11-27 프리장은 NXT 지정가(현재가 넘김), 애프터장은 price=0(kis_api가 체결보장가 합성)
        daybot.now_hhmm = lambda: "0810"
        b = mk(); b.positions["005930"] = pos(q=10)
        self._hit(b, 10500)
        self.assertEqual(b.api.sells, [("005930", 3, 10500)])
        daybot.now_hhmm = lambda: "1800"
        b = mk(); b.positions["005930"] = pos(q=10)
        self._hit(b, 10500)
        self.assertEqual(b.api.sells, [("005930", 3, 0)])

    def test_partial_ext_fail_retries(self):
        daybot.now_hhmm = lambda: "0810"
        b = mk(); b.positions["005930"] = pos(q=10); b.api.sell_ok = False
        self._hit(b, 10500)
        self.assertFalse(b.positions["005930"].get("partial_done"))      # NXT 없는 종목 — 다시 시도 대기
        b._sell_fail.clear(); b.api.sell_ok = True
        daybot.now_hhmm = lambda: "0901"
        self._hit(b, 10500)
        self.assertEqual(b.api.sells[-1], ("005930", 3, 0))

    def test_partial_then_full_trailing_sell(self):
        b = mk(); b.positions["005930"] = pos(q=10)
        self._hit(b, 10500)                                   # +5%: 3주 매도
        self._hit(b, 10200)                                   # 고점 10500 -1.5%↓ → 나머지 7주
        self.assertEqual(b.api.sells[-1], ("005930", 7, 0))
        expire(b._partial_verify, "005930"); expire(b._sell_verify, "005930")
        b.api.real = {}
        b._empty_balance_streak = 99
        b._reconcile_with_account()
        self.assertEqual([c[2]["sold_qty"] for c in booked(b)], [3, 0])


class DaybotManualSellDB(unittest.TestCase):
    """★ 12-08 아라 지도 검토 B-7 — 수동 매도가 봇의 열린 매수 행을 닫음(일부면 떼어냄), 없으면 새 행."""
    def test_close_open_row(self):
        import sqlite3, tempfile
        import daybot_db
        d = tempfile.mkdtemp()
        old = daybot_db.DAYBOT_HIST_DB
        daybot_db.DAYBOT_HIST_DB = os.path.join(d, "t.db")
        try:
            db = daybot_db.DayTradeDB()
            db.init_db()
            con = sqlite3.connect(daybot_db.DAYBOT_HIST_DB)
            con.execute("insert into trades (code, buy_price, buy_time, qty, buy_tag) values ('M', 100, 'x', 10, 'swing')"); con.commit()
            db.save_manual_trade("M", "엠", 100, 110, 4, "수동매도")
            self.assertEqual(con.execute("select qty, sell_price, buy_tag from trades where code='M' order by id").fetchall(),
                             [(6, None, "swing"), (4, 110.0, "swing")])
            db.save_manual_trade("M", "엠", 100, 120, 6, "수동매도")
            self.assertEqual(con.execute("select count(*), sum(sell_price is null) from trades where code='M'").fetchone(), (2, 0))
            db.save_manual_trade("N", "새", 50, 55, 3, "수동매도")
            self.assertEqual(con.execute("select qty, sell_price from trades where code='N'").fetchall(), [(3, 55.0)])
        finally:
            daybot_db.DAYBOT_HIST_DB = old


if __name__ == "__main__":
    unittest.main()

