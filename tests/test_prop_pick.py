"""★ 12-25 🏔️ 버팀목(intelligence/prop_pick.py) — 고점 -10% 이내·이익↑·5일 수급·대금 30억, 쌍끌이 먼저, 나란히 쌓기. 임시 DB."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import prop_pick as P  # noqa: E402

UP = {"op_diff": 10, "op_this": 100}


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.flow, self.daily, self.watch = (os.path.join(d, f"{k}.db") for k in ("f", "d", "w"))
        c = sqlite3.connect(self.flow)
        c.execute("CREATE TABLE flow (date TEXT, code TEXT, inst INT, frgn INT)")
        for code, inst, frgn in (("A", 5, 5), ("B", 0, 3), ("C", -1, -1)):
            for i in range(5):
                c.execute("INSERT INTO flow VALUES (?,?,?,?)", (f"2026-12-1{i}", code, inst, frgn))
        c.commit(); c.close()
        c = sqlite3.connect(self.daily)
        c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, trade_value REAL, foreign_net_buy INT, "
                  "institution_net_buy INT)")
        for name, tv, fr in (("가", 5e9, 0), ("나", 5e9, 0), ("다", 5e9, 0), ("라", 1e9, 9), ("마", 5e9, 9)):
            for i in range(20):
                c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,?,?,0)", (f"2026-12-{i + 1:02d}", name, tv, fr))
        c.commit(); c.close()

    def test_filters_and_order(self):
        rows = [{"code": "B", "name": "나", "dd": -2.0, **UP}, {"code": "A", "name": "가", "dd": -8.0, **UP},
                {"code": "C", "name": "다", "dd": -1.0, **UP},                   # 수급 -
                {"code": "D", "name": "라", "dd": -1.0, **UP},                   # 대금 10억
                {"code": "E", "name": "마", "dd": -3.0, "op_diff": -5},          # 이익 감소
                {"code": "F", "name": "마", "dd": -20.0, **UP}]                  # 고점 -20%
        r = P.pick(rows, self.flow, self.daily)
        self.assertEqual([x["code"] for x in r], ["A", "B"])                     # 쌍끌이(A) 먼저
        self.assertTrue(r[0]["both"]); self.assertEqual(r[1]["flow"], "외인+")

    def test_krx_fallback(self):
        rows = [{"code": "Z", "name": "마", "dd": -1.0, **UP}]                    # 키움 수급 없음 → 일봉 외인
        r = P.pick(rows, self.flow, self.daily)
        self.assertEqual((r[0]["flow_src"], r[0]["flow"]), ("KRX", "외인+"))

    def test_universe_and_record(self):
        u = P.universe({"반도체_장비": [("A", "가")], "isee5": [("B", "나")], "new": [("A", "가")]})
        self.assertEqual(list(u), [("A", "가")]); self.assertEqual(len(u[("A", "가")]), 2)
        self.assertEqual(P.record("2026-12-28", [{"code": "A", "name": "가", "dd": -1, "flow": "외인+"}],
                                  [("K", "김", -55.0, "semi")], self.watch), 2)
        self.assertEqual(P.record("2026-12-28", [], [("K", "김", -55.0, "semi")], self.watch), 1)   # 같은 날 덮어씀
        c = sqlite3.connect(self.watch)
        self.assertEqual(c.execute("SELECT side, code FROM picks").fetchall(), [("김태성", "K")])


if __name__ == "__main__":
    unittest.main()
