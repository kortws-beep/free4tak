"""시드 → 종목당 금액(12-25 매수 터널: 시드 ÷ 칸 수 내림, 양방향) · 목표 넘으면 출금 알림."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import seed_ladder as S  # noqa: E402


class API:
    def __init__(self, pos, prices, cash):
        self.pos, self.prices, self.cash = pos, prices, cash
    def get_current_positions(self, force=False): return self.pos
    def get_market_data(self, code): return {"stck_prpr": str(self.prices.get(code, 0))}
    def get_psbl_order_cash(self, code, price=0): return self.cash


class T(unittest.TestCase):
    def test_amounts(self):
        """★ 12-25 대장 매수 터널 — 시드 ÷ 칸 수, 단위 내림, 양방향."""
        self.assertEqual(S.slot_amount("daybot", 4_000_000), 800_000)
        self.assertEqual(S.slot_amount("daybot", 4_300_000), 850_000)
        self.assertEqual(S.slot_amount("daybot", 3_950_000), 750_000)       # 내려갈 때도 바로
        self.assertEqual(S.slot_amount("sbot", 6_000_000), 1_000_000)
        self.assertEqual(S.slot_amount("sbot", 6_600_000), 1_100_000)
        self.assertEqual(S.slot_amount("sbot", 5_900_000), 900_000)
        self.assertEqual(S.slot_amount("sbot", 0), 1_000_000)               # 모르면 기본

    def test_level_is_total(self):
        self.assertEqual(S.next_level("daybot", 4_300_000, 5_000_000), 4_300_000)   # 이제 내려감
        self.assertEqual(S.next_level("sbot", None, 6_280_000), 6_280_000)

    def test_daily_check(self):
        api = API({"A": {"qty": 10}}, {"A": 300_000}, 2_100_000)            # 300만 + 210만 = 510만
        st = {"seed_level": 4_000_000}
        r = S.daily_check("daybot", api, st, "2026-12-08", "0900")
        self.assertTrue(r["raised"]); self.assertEqual(r["amount"], 1_000_000); self.assertEqual(r["over"], 100_000)   # 510만 ÷ 5
        st.update(r["updates"])
        self.assertIsNone(S.daily_check("daybot", api, st, "2026-12-08", "1000"))   # 하루 한 번
        self.assertIsNone(S.daily_check("daybot", api, {}, "2026-12-09", "0800"))   # 08:30 전
        self.assertIn("출금 10만", S.status_line("daybot", st))

    def test_price_fail_no_change(self):
        r = S.daily_check("sbot", API({"A": {"qty": 1}}, {}, 1_000_000), {"seed_level": 7_000_000}, "2026-12-08", "0900")
        self.assertIsNone(r["total"]); self.assertEqual(r["updates"], {}); self.assertEqual(r["level"], 7_000_000)


if __name__ == "__main__":
    unittest.main()
