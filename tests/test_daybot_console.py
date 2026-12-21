"""★ 12-21 대장 "콘솔 디스플레이를 sbot 기준으로" — daybot 1분마다 보유 현황 한 묶음(시세 API 안 부름)."""
import contextlib
import io
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("core", "bots", "intelligence", ""):
    sys.path.insert(0, os.path.join(_B, d))


class T(unittest.TestCase):
    def test_view(self):
        try:
            import daybot as D
        except Exception as e:
            self.skipTest(str(e))
        b = D.DayBot.__new__(D.DayBot)
        b.positions = {"329180": {"entry_price": 272500, "qty": 4, "buy_tag": D.swing_pick.TAG, "swing_src": "counter"},
                       "215200": {"entry_price": 42900, "qty": 23, "buy_tag": D.buyback_signal.TAG, "peak_price": 44000}}
        b.code_name_map = {"329180": "HD현대중공업", "215200": "메가스터디교육"}
        b._regime = ("2026-12-21", 68.6)
        b._bear_turn_today = lambda: False
        D._read_state = lambda: {}
        f = io.StringIO()
        with contextlib.redirect_stdout(f):
            b._print_holdings_view({"329180": (280000, 2.75), "215200": (43500, 1.4)})
            b._print_holdings_view({"329180": (280000, 2.75)})          # 1분 안엔 다시 안 찍음
        out = f.getvalue()
        self.assertEqual(out.count("📦 [DAYBOT] 보유종목 2/"), 1)
        self.assertIn("💼 HD현대중공업(스윙-반작용) +2.75% | 현재:280,000 | 손절:231,625 추적:280,675", out)
        self.assertIn("💼 메가스터디교육(자사주) +1.40% | 현재:43,500 | 손절:38,610 고점:44,000", out)
        self.assertIn("📈 총손익: 43,800원", out)


if __name__ == "__main__":
    unittest.main()
