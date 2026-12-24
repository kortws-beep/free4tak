"""★ 12-25 매수 터널이 두 봇 매수 길에 제대로 끼었나 — 판정은 가짜로 바꿔 끼움(진짜 DB에 안 씀)."""
import os
import unittest

from _helpers import stub, use_temp_cwd

for _n in ["kis_websocket", "kiwoom_api", "notifier", "master_db", "sector_monitor", "sbot_analyzer", "risk_manager",
           "candidate_pool", "account_sync"]:
    stub(_n)
stub("kis_websocket", KisWebSocket=object)
stub("kiwoom_api", KiwoomAPI=object)
stub("notifier", Notifier=object)
stub("kis_api", KisAPI=object)
stub("sbot_analyzer", SwingAnalyzer=object)
stub("risk_manager", RiskManager=object)

_tmp = use_temp_cwd()
import buy_tunnel  # noqa: E402
import daybot      # noqa: E402
import sbot        # noqa: E402
import sbot_db     # noqa: E402

sbot._master_record = sbot._master_remove = sbot._master_upsert = None
sbot.BOT_STATE_FILE = "sbot_state.json"

daybot.BOT_STATE_FILE = "test_state.json"
daybot._master_record = daybot._master_remove = daybot._master_upsert = None


class API:
    def __init__(self):
        self.buys = []
    def get_psbl_order_cash(self, code, price=0): return 3_000_000
    def buy(self, code, price, amount, **k):
        self.buys.append((code, amount)); return True, "O", "B1", int(amount // price)
    def get_market_data(self, c): return {"stck_prpr": "10000"}
    def get_multi_price(self, codes, market="J", pause=0): return {}


class DB:
    def __getattr__(self, n):
        return lambda *a, **k: None


class WS:
    def subscribe_price(self, c): pass


def mk():
    import threading
    b = object.__new__(daybot.DayBot)
    b.api, b.db, b._ws = API(), DB(), WS()
    b._notify = lambda *a, **k: None
    b.positions, b.code_name_map, b.sold_today, b._pending_orders = {}, {}, {}, {}
    b._positions_lock = threading.Lock()
    b._order_lock = threading.Lock()
    b._last_buy_fail = ""
    b._market_breadth = lambda: 80.0
    b._pace_block = lambda: ""
    return b


class Daybot(unittest.TestCase):
    def setUp(self):
        os.environ["BUY_TUNNEL"] = "on"
        self.res = {"action": "buy", "why": [], "factors": {}, "amount": 800_000}
        self.calls = []
        buy_tunnel.judge = lambda bot, code, *a, **k: (self.calls.append((bot, code, a, k)) or self.res)
        for n in ("log", "mark_bought"):
            setattr(buy_tunnel, n, lambda *a, **k: None)
        buy_tunnel.held_codes = lambda bot: []
        buy_tunnel.quote_of = lambda api, code: {}
        buy_tunnel.rest_buys_today = lambda bot: 0
        buy_tunnel.waited_minutes = lambda bot, code: 0

    def tearDown(self):
        os.environ["BUY_TUNNEL"] = "off"

    def test_buy_uses_tunnel_amount(self):
        b = mk()
        self.assertTrue(b._do_buy("111110", "가", 10000, "swing"))
        self.assertEqual(b.api.buys[-1], ("111110", 800_000))                     # 터널 80만(예전 115만)
        self.assertEqual(self.calls[-1][3]["positions"], {})

    def test_wait_and_skip_block(self):
        b = mk()
        self.res = {"action": "wait", "why": ["장 시작 10분"], "factors": {}, "amount": 800_000}
        self.assertFalse(b._do_buy("111110", "가", 10000, "swing"))
        self.assertEqual(b._tunnel_last["111110"], "wait"); self.assertEqual(b.api.buys, [])
        self.res = {"action": "skip", "why": ["과열"], "factors": {}, "amount": 0}
        self.assertFalse(b._do_buy("111111", "나", 10000, "swing"))

    def test_buyback_engine_name(self):
        b = mk()
        b._do_buy("111110", "가", 10000, daybot.buyback_signal.TAG, amount_cap=1_000_000)
        self.assertEqual(self.calls[-1][2][2], "buyback")                         # 자사주 = 전용 칸
        self.assertEqual(b.api.buys[-1][1], 800_000)                              # 자사주도 80만(대장)

    def test_swing_src_passed(self):          # ★ 12-25 2차 ⑤-나②: 고무공 출처가 터널까지
        b = mk()
        b._swing_src_hint = {"111110": "rubber"}
        b._do_buy("111110", "가", 10000, daybot.swing_pick.TAG)
        self.assertEqual(self.calls[-1][3]["sub"], "rubber")
        b._do_buy("111112", "다", 10000, daybot.buyback_signal.TAG)
        self.assertEqual(self.calls[-1][3]["sub"], "")

    def test_log_mode_buys_anyway(self):
        os.environ["BUY_TUNNEL"] = "log"
        self.res = {"action": "skip", "why": ["과열"], "factors": {}, "amount": 0}
        b = mk()
        self.assertTrue(b._do_buy("111110", "가", 10000, "swing"))

    def test_judge_error_fail_open(self):
        def boom(*a, **k):
            raise RuntimeError("x")
        buy_tunnel.judge = boom
        b = mk()
        self.assertTrue(b._do_buy("111110", "가", 10000, "swing"))               # 판정 오류면 옛 방식으로 삼



class SAPI:
    def __init__(self):
        self.buys = []
    def buy(self, code, price, amount, names=None, **k):
        self.buys.append((code, amount)); return True, "O", "B1", int(amount // price)
    def get_multi_price(self, codes, market="J", pause=0): return {}


def mk_s():
    b = object.__new__(sbot.SBot)
    b.api, b.db = SAPI(), sbot_db.SwingDB()
    b.db.init_db()
    b.positions, b.peak_tracker, b.buy_context, b.code_tag_map = {}, {}, {}, {}
    b.sold_today, b.code_name_map, b._recent_sells, b.new_codes_list = {}, {}, {}, []
    b._pending_orders, b._buy_sync_guard = {}, {}
    b._notify = lambda *a, **k: None
    b._get_atr_rate = lambda c: 0
    return b


class Sbot(Daybot):
    def test_engine_buy_through_tunnel(self):
        self.res = {"action": "buy", "why": [], "factors": {}, "amount": 1_000_000}
        b = mk_s()
        self.assertTrue(b._do_buy("222220", 10000, 1_200_000, engine="momentum"))
        self.assertEqual(b.api.buys[-1], ("222220", 1_000_000))                    # min(120만, 터널 100만)
        self.assertEqual(self.calls[-1][0], "sbot")

    def test_manual_and_topup_bypass(self):
        self.res = {"action": "skip", "why": ["과열"], "factors": {}, "amount": 0}
        b = mk_s()
        self.assertTrue(b._do_buy("222220", 10000, 500_000))                       # 대장 명령 매수(엔진 없음) — 안 거침
        b.positions["222221"] = {"entry_price": 10000, "qty": 10}
        self.assertTrue(b._do_buy("222221", 10000, 300_000, is_second=True, engine="momentum"))   # 보충·물타기 — 안 거침
        self.assertFalse(b._do_buy("222222", 10000, 500_000, engine="momentum"))   # 엔진 매수는 skip이면 안 삼

    def test_high_price_amount(self):
        self.res = {"action": "buy", "why": [], "factors": {"high_price": "고가주 1주"}, "amount": 1_500_000}
        b = mk_s()
        b._do_buy("222220", 1_480_000, 1_000_000, engine="s7")
        self.assertEqual(b.api.buys[-1][1], 1_500_000)                             # 고가주는 1주 값


class SbotLowPbr(unittest.TestCase):
    def setUp(self):
        os.environ["BUY_TUNNEL"] = "on"
        import lowpbr_pick
        self.L = lowpbr_pick
        self.cands = [{"code": "333330", "name": "저", "grade": "lowpbr", "score": 0, "curr": 5000, "ai_reason": "x"}]
        lowpbr_pick.candidates = lambda today=None, **k: list(self.cands)
        lowpbr_pick.prepare = lambda codes, today=None: None
        lowpbr_pick.universe = lambda db=None: []

    def tearDown(self):
        os.environ["BUY_TUNNEL"] = "off"

    def test_reserved_when_candidates(self):
        b = mk_s()
        r = b._get_lowpbr_candidates()
        self.assertEqual([c["code"] for c in r], ["333330"]); self.assertTrue(b._lowpbr_today)
        seen = {}
        buy_tunnel.judge = lambda bot, code, *a, **k: (seen.update(k) or {"action": "buy", "why": [], "factors": {}, "amount": 0})
        for n in ("log", "mark_bought"):
            setattr(buy_tunnel, n, lambda *a, **k: None)
        buy_tunnel.held_codes = lambda bot: []
        buy_tunnel.quote_of = lambda api, code: {}
        buy_tunnel.rest_buys_today = lambda bot: 0
        buy_tunnel.waited_minutes = lambda bot, code: 0
        b._do_buy("333330", 5000, 1_000_000, engine="lowpbr")
        self.assertEqual(seen["active_reserved"], ["lowpbr"])

    def test_yield_when_none(self):
        self.cands = []
        b = mk_s()
        self.assertEqual(b._get_lowpbr_candidates(), []); self.assertFalse(b._lowpbr_today)   # 0개면 일반에 양보

    def test_off_when_tunnel_off(self):
        os.environ["BUY_TUNNEL"] = "off"
        self.assertEqual(mk_s()._get_lowpbr_candidates(), [])

if __name__ == "__main__":
    unittest.main()
