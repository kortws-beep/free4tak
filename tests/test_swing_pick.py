"""단기 스윙 엔진(swing_pick) — 후보 순서·슬롯·매도 규칙(리나 일반 규칙과 같은 숫자) (2026-12-03)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import swing_pick as S  # noqa: E402

PICKS = {"rubber": [{"code": "R1", "name": "고1"}, {"code": "X", "name": "겹침"}],
         "semi": {"good": [{"code": "S1", "name": "반1"}, {"code": "X", "name": "겹침"}]},
         "counter": {"good": [{"code": "C1", "name": "작1"}]}}


class T(unittest.TestCase):
    def test_order_by_regime(self):
        main, ctr = S.candidates(PICKS, 72.7)
        self.assertEqual([c[0] for c in main], ["R1", "X", "S1"])          # 50%↑ 고무공 먼저, 겹침은 한 번
        self.assertEqual([c[0] for c in S.candidates(PICKS, 40)[0]], ["S1", "X", "R1"])   # 그 밑 반도체 먼저
        self.assertEqual(ctr, [("C1", "작1", "counter")])

    def test_rubber_deep_cut(self):          # ★ 12-25 2차 ⑤-나①: 1개월 -40%↓ 고무공은 안 삼
        p = {"rubber": [{"code": "D", "name": "깊", "dd1m": -41.0}, {"code": "R", "name": "보", "dd1m": -30.0},
                        {"code": "N", "name": "모름"}]}
        self.assertEqual([c[0] for c in S.candidates(p, 72.7)[0]], ["R", "N"])

    def test_free_slots(self):
        bb = {"buyback"}
        self.assertEqual(S.free_slots({}, bb), (2, 1))                       # 반작용 1 고정
        old = {"A": {"buy_tag": "tier2_주도주"}, "B": {"buy_tag": "buyback"}}
        self.assertEqual(S.free_slots(old, bb), (1, 1))                      # 옛 엔진 종목은 자리 차지, 자사주는 따로
        with_ctr = {"C": {"buy_tag": "swing", "swing_src": "counter"}}
        self.assertEqual(S.free_slots(with_ctr, bb), (2, 0))
        full = {k: {"buy_tag": "swing", "swing_src": "rubber"} for k in "ABC"}
        self.assertEqual(S.free_slots(full, bb), (0, 0))

    def test_exit_rules(self):
        p = {"held_trading_days": 0}
        self.assertEqual(S.exit_action(p, 2.0, 102, "1000")["type"], "none")
        self.assertEqual(S.exit_action(p, 3.2, 103.2, "1000")["type"], "start")      # +3% 추적 시작
        self.assertEqual(S.exit_action(p, 4.5, 104.5, "1001")["type"], "none")
        self.assertEqual(S.exit_action(p, 0.2, 100.2, "1002")["type"], "sell")       # 고점 104.5 -4%
        p = {"held_trading_days": 1, "peak_price": 103.0}
        self.assertEqual(S.exit_action(p, 5.5, 105.5, "1000")["type"], "partial")    # +5% 30%
        p["partial_done"] = True
        self.assertEqual(S.exit_action(p, 8.0, 108.0, "1001")["type"], "none")
        self.assertEqual(S.exit_action(p, 4.7, 104.7, "1002")["type"], "sell")       # 고점 108 -3%
        self.assertEqual(S.exit_action({"held_trading_days": 0}, -15.2, 84.8, "1000")["type"], "sell")   # 손절
        self.assertEqual(S.exit_action({"held_trading_days": 6}, -2.0, 98, "1511")["type"], "sell")      # 7거래일째 15:10
        self.assertEqual(S.exit_action({"held_trading_days": 6}, -2.0, 98, "1500")["type"], "none")

    def test_load_picks_today_only(self):
        import json
        import tempfile
        fd, p = tempfile.mkstemp()
        os.close(fd)
        with open(p, "w") as f:
            json.dump({"date": "2026-12-03", **PICKS}, f)
        self.assertTrue(S.load_picks("2026-12-03", p))
        self.assertEqual(S.load_picks("2026-12-04", p), {})
        os.remove(p)



class BearTurn(unittest.TestCase):                    # ★ 12-19 안건 9 — 하락장 전환일만 손절 -10
    def test_stop(self):
        self.assertEqual(S.exit_action({}, -11.0, 89, "1000")["type"], "none")              # 평소엔 -15까지
        r = S.exit_action({}, -11.0, 89, "1000", S.BEAR_TURN_STOP_PCT)
        self.assertEqual(r["type"], "sell")
        self.assertIn("하락장 전환일", r["reason"])
        self.assertEqual(S.exit_action({}, -15.5, 84, "1000")["type"], "sell")


if __name__ == "__main__":
    unittest.main()
