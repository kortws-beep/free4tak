"""리나등록 자동 익절 — +3% 추적, 고점-4% 전량 / +5% 30% → 고점-3% 나머지, 모드별 동작."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lina_bot"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import manual_autosell as A  # noqa: E402


class Kiwoom:
    def __init__(self, avail=100, ok=True):
        self.avail, self.ok, self.orders = avail, ok, []
    def holdings(self):
        return {"111111": {"qty": self.avail, "avail": self.avail}}
    def sell_market(self, code, qty, credit=None):
        self.orders.append((code, qty)); return self.ok, "x"


def w(qty=100):
    return {"name": "테스트", "entry_price": 10000, "peak_price": None, "qty": qty}


class Step(unittest.TestCase):
    def test_rules(self):
        x = w()
        self.assertIsNone(A.step(x, 10200))                        # +2% — 아무것도
        self.assertEqual(A.step(x, 10300)["type"], "start")       # +3% 추적 시작
        self.assertIsNone(A.step(x, 10450))
        self.assertEqual(A.step(x, 10030)["type"], "final")       # 고점 10450 -4% = 10032 이하
        y = w()
        A.step(y, 10300)
        self.assertEqual(A.step(y, 10500)["type"], "partial")      # +5%
        y["stage"] = 2
        A.step(y, 11000)
        self.assertIsNone(A.step(y, 10700))                        # 고점 -2.7%
        self.assertEqual(A.step(y, 10670)["type"], "final")       # 고점 -3%
        self.assertEqual(A.part_qty(100), 30); self.assertEqual(A.part_qty(2), 1)
        self.assertEqual(A.part_qty(1), 0); self.assertEqual(A.part_qty(None), 0)

    def test_first_price_already_over_tp1(self):
        """★ 12-09 GST: 등록 뒤 처음 본 가격이 이미 +5.1% → 추적 시작만 하고 30% 익절 놓쳤음 → 바로 30% 익절."""
        x = w()
        a = A.step(x, 10512)
        self.assertEqual(a["type"], "partial")
        self.assertEqual((x["peak_price"], x["stage"]), (10512, 1))
        self.assertEqual(A.step(w(), 10400)["type"], "start")          # +4%면 예전처럼 추적 시작만

    def test_legacy_watch_without_stage(self):
        x = {"entry_price": 10000, "peak_price": 10400}            # 예전 등록(단계 없음, 이미 추적 중)
        self.assertEqual(A.step(x, 9980)["type"], "final")


class Scalp(unittest.TestCase):
    """★ 10-20 단타 — +2% 30% 익절 → 고점 -1.5%(고점 +4.5% 넘으면 -2%) 트레일링, 최소 +1%."""
    def test_rules(self):
        x = dict(w(), mode="scalp")
        self.assertIsNone(A.step(x, 10190))                         # +1.9% — 아무것도
        self.assertEqual(A.step(x, 10200)["type"], "partial")       # +2% 바로 30%
        x["stage"] = 2
        self.assertIsNone(A.step(x, 10300))
        self.assertIsNone(A.step(x, 10150))                         # 고점 10300 -1.5% = 10145.5보다 위
        self.assertEqual(A.step(x, 10140)["type"], "final")
        y = dict(w(), mode="scalp", peak_price=10200, stage=2)
        self.assertEqual(A.step(y, 10100)["type"], "final")         # 최소 +1%(10100) 지킴
        self.assertAlmostEqual(A.scalp_line(10000, 10600), 10600 * 0.98)   # 고점 +6% → -2% 폭

    def test_partial_order_failed_then_drop_sells_all(self):
        x = dict(w(), mode="scalp")
        A.step(x, 10250)                                            # 30% 신호(주문 실패 가정 — 단계 1 그대로)
        self.assertEqual(A.step(x, 10050)["type"], "final")

    def test_live_messages(self):
        x, k = dict(w(), mode="scalp"), Kiwoom()
        r = A.handle("111111", x, 10200, "1000", "live", k)
        self.assertEqual(k.orders, [("111111", 30)]); self.assertIn("트레일링", r["msgs"][0])


class RegimeTurn(unittest.TestCase):
    def test_alert_only_when_resumed_and_scalp_left(self):
        ws = {"353200@d": dict(w(10), name="대덕전자", code="353200", mode="scalp"), "111111": w()}
        self.assertIsNone(A.regime_turn_msg(ws, "2026-10-22", 30.0, {}, 35))           # 아직 하락장
        m = A.regime_turn_msg(ws, "2026-10-22", 38.0, {"353200": 10120}, 35)
        self.assertIn("국면 전환 38%", m); self.assertIn("대덕전자(353200) 10주 (+1.2%)", m)
        self.assertNotIn("111111", m)                                                    # 일반 등록은 빼고
        self.assertIsNone(A.regime_turn_msg({"111111": w()}, "2026-10-22", 38.0, {}, 35))


class Handle(unittest.TestCase):
    def test_paper_never_orders(self):
        x, k = w(), Kiwoom()
        A.handle("111111", x, 10300, "1000", "paper", k)
        r = A.handle("111111", x, 10500, "1000", "paper", k)
        self.assertIn("연습", r["msgs"][0]); self.assertEqual(k.orders, [])
        self.assertEqual((x["stage"], x["qty"]), (2, 70)); self.assertFalse(r["deregister"])

    def test_live_partial_then_final(self):
        x, k = w(), Kiwoom()
        A.handle("111111", x, 10300, "1000", "live", k)
        r = A.handle("111111", x, 10500, "1000", "live", k)
        self.assertEqual(k.orders, [("111111", 30)]); self.assertEqual(x["qty"], 70)
        self.assertFalse(r["deregister"]); self.assertEqual(r["sell_price"], 10500)
        A.handle("111111", x, 11000, "1000", "live", k)
        k.avail = 70
        r = A.handle("111111", x, 10600, "1000", "live", k)
        self.assertEqual(k.orders[-1], ("111111", 70)); self.assertTrue(r["deregister"])

    def test_live_guards(self):
        x, k = w(qty=None), Kiwoom(avail=40)
        A.handle("111111", x, 10300, "1000", "live", k)
        A.handle("111111", x, 10450, "1000", "live", k)
        self.assertEqual(A.handle("111111", x, 10000, "1600", "live", k)["msgs"], [])   # 장 끝 — 다음에
        self.assertEqual(k.orders, [])
        r = A.handle("111111", x, 10000, "1000", "live", k)
        self.assertEqual(k.orders, []); self.assertIn("등록 수량이 없어", r["msgs"][0])   # 수량 없으면 안 팜(10-16)
        x2, k4 = w(qty=10), Kiwoom(avail=4)
        A.handle("111111", x2, 10300, "1000", "live", k4)
        A.handle("111111", x2, 9800, "1000", "live", k4)
        self.assertEqual(k4.orders, [("111111", 4)])                                     # 등록 10주 > 잔고 4주 → 4주
        self.assertEqual(x2["qty"], 6)                                                   # ★ 12-07 남은 6주는 등록 유지
        k4.avail = 6
        r4 = A.handle("111111", x2, 9800, "1000", "live", k4)
        self.assertEqual(k4.orders[-1], ("111111", 6)); self.assertTrue(r4["deregister"])  # 다음 루프에 나머지
        y, k2 = w(qty=100), Kiwoom(avail=0)
        A.handle("111111", y, 10300, "1000", "live", k2)
        r = A.handle("111111", y, 9800, "1000", "live", k2)
        self.assertIn("매도가능수량 0", r["msgs"][0]); self.assertEqual(k2.orders, [])
        z, k3 = w(), Kiwoom(ok=False)
        A.handle("111111", z, 10300, "1000", "live", k3)
        r = A.handle("111111", z, 9800, "1000", "live", k3)
        self.assertIn("실패", r["msgs"][0]); self.assertEqual(z.get("stage"), 1)       # 실패하면 상태 그대로

    def test_premarket_ignored(self):
        x, k = w(), Kiwoom()
        r = A.handle("111111", x, 10500, "0830", "live", k)          # 프리장 +5% — 무시
        self.assertEqual((r["msgs"], x["peak_price"]), ([], None))
        r = A.handle("111111", x, 9600, "0900", "live", k)           # 정규장 -4% 시작 — 추적 전이라 안 팜
        self.assertEqual((r["msgs"], k.orders), ([], []))
        r = A.handle("111111", x, 10500, "1730", "paper", k)         # 시간외도 무시
        self.assertEqual(r["msgs"], [])

    def test_off_alert_only(self):
        x = w()
        A.handle("111111", x, 10300, "1000", "off")
        r = A.handle("111111", x, 9800, "1000", "off")
        self.assertIn("매도 신호", r["msgs"][0]); self.assertEqual(x["stage"], 3)

    def test_mode_env(self):
        old = os.environ.get("LINA_AUTOSELL")
        try:
            os.environ["LINA_AUTOSELL"] = "LIVE"; self.assertEqual(A.mode(), "live")
            os.environ["LINA_AUTOSELL"] = "이상한값"; self.assertEqual(A.mode(), "paper")
            del os.environ["LINA_AUTOSELL"]; self.assertEqual(A.mode(), "paper")
        finally:
            if old is not None:
                os.environ["LINA_AUTOSELL"] = old


class KisBrokerTest(unittest.TestCase):
    """10-16 — daybot 계좌(한투)에서 대장이 산 종목도 리나 규칙으로."""
    def test_broker_and_label(self):
        class Api:
            def __init__(self): self.sells = []
            def get_current_positions(self, force=False): return {"111111": {"qty": 10, "entry_price": 1}}
            def sell(self, code, qty, price=0): self.sells.append((code, qty, price)); return True
        api = Api()
        b = A.KisBroker(api)
        self.assertEqual(b.holdings(), {"111111": {"qty": 10, "avail": 10}})
        x = w(qty=10)
        A.handle("111111", x, 10300, "1000", "live", b)
        r = A.handle("111111", x, 10500, "1000", "live", b)
        self.assertEqual(api.sells, [("111111", 3, 0)])                 # 30% = 3주, 시장가(price=0)
        self.assertIn("한투(데이봇 계좌)", r["msgs"][0])



class DantaCut(unittest.TestCase):              # ★ 12-17 대장 ⚡단타 체크 → 평단 -8% 아래 2분이면 전량 손절(실매도, 12-17 대장 1분→2분)
    def setUp(self):
        import market_hours
        self.old = market_hours.SPECIAL_DAYS
        market_hours.SPECIAL_DAYS = {}

    def tearDown(self):
        import market_hours
        market_hours.SPECIAL_DAYS = self.old

    def test_cut_after_one_minute(self):
        import datetime
        x, k = {**w(), "danta_cut": True}, Kiwoom()
        r = A.handle("111111", x, 9150, "1000", "live", k)              # -8.5% 처음 — 1분 확인 시작, 주문 X
        self.assertEqual(k.orders, []); self.assertTrue(x.get("cut_seen")); self.assertTrue(r["changed"])
        r = A.handle("111111", x, 9300, "1000", "live", k)              # 선 위로 돌아옴 → 확인 처음부터
        self.assertNotIn("cut_seen", x); self.assertEqual(k.orders, [])
        A.handle("111111", x, 9150, "1001", "live", k)
        x["cut_seen"] = (datetime.datetime.now() - datetime.timedelta(seconds=90)).isoformat(timespec="seconds")
        A.handle("111111", x, 9150, "1002", "live", k)                  # ★ 12-17 2분 확인 — 1분 30초면 아직
        self.assertEqual(k.orders, [])
        x["cut_seen"] = (datetime.datetime.now() - datetime.timedelta(minutes=3)).isoformat(timespec="seconds")
        r = A.handle("111111", x, 9150, "1003", "live", k)              # 2분 넘게 선 아래 → 전량 매도
        self.assertEqual(k.orders, [("111111", 100)]); self.assertTrue(r["deregister"])
        self.assertIn("단타 -8% 손절", " ".join(r["msgs"]))

    def test_unchecked_and_off_session(self):
        import datetime
        x, k = w(), Kiwoom()
        x["cut_seen"] = (datetime.datetime.now() - datetime.timedelta(minutes=5)).isoformat(timespec="seconds")
        A.handle("111111", x, 8000, "1000", "live", k)                  # 미체크 — -20%여도 손절 안 함
        self.assertEqual(k.orders, [])
        y = {**w(), "danta_cut": True, "cut_seen": x["cut_seen"]}
        A.handle("111111", y, 8000, "0830", "live", k)                  # 프리장 — 판단 안 함
        self.assertEqual(k.orders, [])


class StopAlertOnce(unittest.TestCase):
    def test_stop_alert_marks_changed_once(self):
        # ★ 12-02 일진전기: 손절선 근처에서 매분 알림 — changed가 덮어써져 stop_alert_day 저장 안 되던 버그
        old_on, A.STOP_ALERT_ON = A.STOP_ALERT_ON, True     # ★ 12-17 기본 꺼짐 — 켰을 때 동작 시험
        self.addCleanup(setattr, A, "STOP_ALERT_ON", old_on)
        w = {"name": "일진전기", "entry_price": 75775.0, "qty": 80, "stage": 0, "peak_price": None, "stop_alert": 64409}
        r1 = A.handle("103590", w, 64300.0, "1145", "1202")
        self.assertEqual(len(r1["msgs"]), 1)
        self.assertTrue(r1["changed"])                     # 저장해야 하루 한 번이 지켜짐
        r2 = A.handle("103590", w, 64400.0, "1146", "1202")
        self.assertEqual(r2["msgs"], [])                    # 같은 날 다시 안 울림


class DeepStopLine(unittest.TestCase):
    def test_stop_line(self):
        self.assertEqual(A.stop_line(75775.0, 70000.0), (64409, False))      # 보통: 평단 -15%
        self.assertEqual(A.stop_line(75775.0, 63700.0), (57330, True))       # ★ 12-02 이미 -16% → 지금가 -10%
        self.assertEqual(A.stop_line(75775.0, 0), (64409, False))            # 시세 못 받으면 평단 기준


class PreBroker(Kiwoom):
    def sell_pre(self, code, qty, credit=None, nx_price=0):
        self.orders.append(("pre", code, qty, nx_price)); return self.ok, "NXT 주문번호 1"


class PreMarket(unittest.TestCase):
    """★ 12-22 프리장(NXT 08:00~08:50) 익절 — 따로 추적·평단 +1% 이상만·09:00 새로."""
    def test_step_pre(self):
        x = w()
        self.assertIsNone(A.step_pre(x, 10200, "2026-12-23"))
        self.assertEqual(A.step_pre(x, 10300, "2026-12-23")["type"], "start")
        self.assertIsNone(x["peak_price"])                                   # 정규장 고점은 안 건드림
        self.assertIsNone(A.step_pre(x, 10450, "2026-12-23"))
        self.assertIsNone(A.step_pre(x, 10030, "2026-12-23"))                # 고점 -4%여도 +0.3% → 평단 +1% 밑이라 안 팜
    def test_only_profit(self):
        x = w()
        A.step_pre(x, 10400, "2026-12-23")
        self.assertIsNone(A.step_pre(x, 9980, "2026-12-23"))                 # 고점 -4%지만 평단 아래 → 손절 X
        self.assertIsNone(A.step_pre(x, 10050, "2026-12-23"))                # +0.5% → 아직 +1% 밑
        y = w()
        A.step_pre(y, 10800, "2026-12-23")                                   # 처음부터 +8% → 30%
        self.assertEqual(y["pre_stage"], 1)
        z = w(); z["stage"] = 2                                              # 정규장에서 30% 이미 → 프리장은 고점 -3%만
        self.assertEqual(A.step_pre(z, 10800, "2026-12-23")["type"], "start")
        self.assertEqual(A.step_pre(z, 10470, "2026-12-23")["type"], "final")
    def test_handle_pre_live_kis(self):
        x = dict(w(), account="daybot")
        b = PreBroker()
        A.handle_pre("111111", x, 10300.0, "0805", "live", b)
        r = A.handle_pre("111111", x, 10600.0, "0810", "live", b)            # +6% → 30%
        self.assertEqual(b.orders, [("pre", "111111", 30, 10600.0)])
        self.assertEqual((x["stage"], x["qty"], x["pre_stage"]), (2, 70, 2))
        self.assertFalse(r["deregister"])
        r = A.handle_pre("111111", x, 10280.0, "0815", "live", b)            # 고점 10600 -3% = 10282
        self.assertTrue(r["deregister"]); self.assertEqual(b.orders[-1][2], 70)
    def test_kiwoom_alert_only(self):
        os.environ.pop("LINA_PRE_KIWOOM", None)
        x = w(); b = PreBroker()
        A.handle_pre("111111", x, 10600.0, "0805", "live", b)
        self.assertEqual(b.orders, [])                                       # 키움은 알림만(실거래 확인 전)
        self.assertEqual((x.get("stage"), x["qty"], x["pre_stage"]), (None, 100, 2))
    def test_skip_and_reset(self):
        x = w(); b = PreBroker()
        self.assertEqual(A.handle_pre("111111", x, 0.0, "0805", "live", b)["msgs"], [])   # NXT 없는 종목
        self.assertEqual(A.handle_pre("111111", x, 10600.0, "0855", "live", b)["msgs"], [])  # 08:50 뒤 주문 불가
        A.step_pre(x, 10400, "2026-12-23")
        r = A.handle("111111", x, 10100.0, "0900", "live", b)                 # 정규장 → 프리장 값 지움
        self.assertTrue(r["changed"]); self.assertNotIn("pre_peak", x)
    def test_regular_after_pre_partial(self):
        x = w(); x["stage"] = 2                                              # 프리장에서 30% 팜, 정규장 고점 없음
        self.assertIsNone(A.step(x, 10200))
        self.assertEqual(A.step(x, 10600)["type"], "start")                  # 30% 다시 안 팜
        self.assertEqual(x["stage"], 2)
        self.assertEqual(A.step(x, 10280)["type"], "final")


class SyncHoldings(unittest.TestCase):
    """★ 12-23 서연이화 — 30% 익절 뒤 대장이 더 사서 평단이 오르면 옛 고점으로 평단 아래 '최종익절' 하던 것."""
    def test_buy_more_resets_tracking(self):
        x = {"name": "서연이화", "code": "200880", "entry_price": 10638, "peak_price": 11360, "stage": 2, "qty": 105}
        m = A.sync_to_holdings(x, 300, 11183)
        self.assertIn("추적 새로", m)
        self.assertEqual((x["entry_price"], x["peak_price"], x["stage"], x["qty"]), (11183, None, 0, 300))
        self.assertIsNone(A.step(x, 11010))                    # 예전엔 여기서 300주 '최종익절'(평단 -1.5%)
        self.assertEqual(A.step(x, 11520)["type"], "start")    # 새 평단 +3%부터
    def test_partial_sell_keeps_tracking(self):
        x = {"name": "t", "code": "1", "entry_price": 10000, "peak_price": 10600, "stage": 2, "qty": 300}
        A.sync_to_holdings(x, 150, 10000)                      # 대장이 반 팜 → 추적 그대로
        self.assertEqual((x["peak_price"], x["stage"], x["qty"]), (10600, 2, 150))
        self.assertIsNone(A.sync_to_holdings(x, 150, 10000))
    def test_rebuy_same_avg_also_resets(self):
        x = {"name": "t", "code": "1", "entry_price": 10000, "peak_price": 10600, "stage": 2, "qty": 100}
        A.sync_to_holdings(x, 300, 10005)                      # 다 팔고 비슷한 값에 다시 삼(3분 사이) → 그래도 새로
        self.assertEqual((x["entry_price"], x["peak_price"], x["stage"], x["qty"]), (10000, None, 0, 300))


class FillBroker(Kiwoom):
    """서연이화 12-22 체결 내역 그대로(대장 [0350] 화면)."""
    def __init__(self, fills, qty=300, avg=11183):
        super().__init__(avail=qty); self.fills, self.qty, self.avg = fills, qty, avg
    def holdings(self):
        return {"200880": {"qty": self.qty, "avail": self.qty, "avg": self.avg}}
    def fills_today(self, code):
        return self.fills


SEOYON = [{"tm": "08:07:19", "side": "sell", "qty": 150, "price": 11760},
          {"tm": "09:00:58", "side": "sell", "qty": 45, "price": 11380},
          {"tm": "09:04:01", "side": "sell", "qty": 105, "price": 11158},
          {"tm": "09:04:17", "side": "buy", "qty": 57, "price": 11170},
          {"tm": "09:05:03", "side": "buy", "qty": 93, "price": 11236},
          {"tm": "09:10:39", "side": "buy", "qty": 50, "price": 11100},
          {"tm": "09:16:40", "side": "buy", "qty": 100, "price": 11180}]


class FillCheck(unittest.TestCase):
    """★ 12-23 대장 "체결 확인을 한 번 거치면" — 3분 잔고 확인이 못 본 '다 팔고 바로 재매수'를 팔기 직전에 잡음."""
    def _w(self, since):
        return {"name": "서연이화", "entry_price": 10638, "peak_price": 11360, "stage": 2, "qty": 105,
                "track_since": since}
    def test_seoyon_no_sell(self):
        import datetime
        today = datetime.date.today().isoformat()
        x = self._w(today + " 09:00:30")
        b = FillBroker(SEOYON)
        r = A.handle("200880", x, 11010.0, "1318", "live", b)
        self.assertEqual(b.orders, [])                                         # 예전엔 300주 시장가 매도
        self.assertIn("매도 안 함", r["msgs"][0]); self.assertIn("09:04 57주", r["msgs"][0])
        self.assertEqual((x["entry_price"], x["qty"], x["peak_price"], x["stage"]), (11183, 300, None, 0))
    def test_no_rebuy_sells(self):
        import datetime
        x = self._w(datetime.date.today().isoformat() + " 09:20:00")         # 추적 시작 뒤엔 매수 없음
        b = FillBroker(SEOYON)
        A.handle("200880", x, 11010.0, "1318", "live", b)
        self.assertEqual(b.orders, [("200880", 105)])
    def test_fill_query_fail_keeps_old_behavior(self):
        x = self._w("2026-12-01 10:00:00"); b = FillBroker(None)
        A.handle("200880", x, 11010.0, "1318", "live", b)
        self.assertEqual(len(b.orders), 1)                                     # 조회 실패면 원래대로 매도
    def test_start_records_time(self):
        x = {"name": "t", "entry_price": 10000, "peak_price": None, "qty": 10}
        A.handle("1", x, 10300.0, "1000", "paper", None)
        self.assertTrue(x.get("track_since"))


class PreFillCheck(unittest.TestCase):
    """★ 12-23 아라 #23①: 프리장 지정가 접수≠체결 — 키움은 체결 내역 확인 뒤에만 해제·차감."""
    def setUp(self):
        A.PRE_FILL_WAIT = 0
    def _b(self, fills):
        b = PreBroker()
        b.fills_today = lambda code: fills
        return b
    def test_not_filled_keeps_registration(self):
        x = dict(w(), account="daybot"); x["stage"] = 2
        A.handle_pre("111111", x, 10800.0, "0805", "live", self._b([]))
        r = A.handle_pre("111111", x, 10470.0, "0806", "live", self._b([]))      # 고점 -3% → 최종 매도 접수, 체결 0
        self.assertFalse(r["deregister"]); self.assertEqual(x["qty"], 100); self.assertIn("아직 안 잡힘", r["msgs"][0])
        self.assertIsNone(A.handle_pre("111111", x, 10400.0, "0807", "live", self._b([]))["sell_price"])   # 다시 안 냄
    def test_filled_deregisters(self):
        x = dict(w(), account="daybot"); x["stage"] = 2
        A.handle_pre("111111", x, 10800.0, "0805", "live", self._b([]))
        r = A.handle_pre("111111", x, 10470.0, "0806", "live", self._b([{"tm": "23:59:59", "side": "sell", "qty": 100}]))
        self.assertTrue(r["deregister"])
    def test_part_filled_keeps_rest(self):
        x = dict(w(), account="daybot"); x["stage"] = 2
        A.handle_pre("111111", x, 10800.0, "0805", "live", self._b([]))
        r = A.handle_pre("111111", x, 10470.0, "0806", "live", self._b([{"tm": "235959", "side": "sell", "qty": 40}]))
        self.assertFalse(r["deregister"]); self.assertEqual(x["qty"], 60)
    def test_digits(self):
        self.assertEqual(A._digits("08:07:19"), "080719"); self.assertEqual(A._digits("080719"), "080719")


class OffhoursMargin(unittest.TestCase):
    def test_margin(self):
        import market_hours as M
        self.assertTrue(M.offhours_loss_block("0830", 10000, 10030))      # +0.3% → 장외엔 안 팖(+0.5% 여유)
        self.assertFalse(M.offhours_loss_block("0830", 10000, 10060))
        self.assertFalse(M.offhours_loss_block("1000", 10000, 9000))      # 정규장 손절은 그대로

if __name__ == "__main__":
    unittest.main()
