"""★ 12-25 sbot 저PBR 칸 '김태성표'(core/lowpbr_pick.py) — 이익 증가·5일 수급·20일선 위 거름, 6개월 고점 대비 순서. 임시 DB."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "core"))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import lowpbr_pick as L  # noqa: E402


class T(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.p = {k: os.path.join(d, f"{k}.db") for k in ("lowpbr", "flow", "daily")}
        c = sqlite3.connect(self.p["lowpbr"])
        c.execute("CREATE TABLE picks (week TEXT, code TEXT, name TEXT, pbr REAL, mcap_eok REAL, op TEXT)")
        for code, name in (("A", "가"), ("B", "나"), ("C", "다"), ("D", "라"), ("E", "마"), ("F", "바")):
            c.execute("INSERT INTO picks VALUES ('2026-12-21', ?, ?, 0.5, 3000, '{}')", (code, name))
        c.commit(); c.close()
        c = sqlite3.connect(self.p["flow"]); c.execute("CREATE TABLE flow (date TEXT, code TEXT, inst INT, frgn INT)")
        for code, inst, frgn in (("A", 10, 0), ("B", 0, 5), ("C", -1, -1), ("D", 3, 3), ("E", 1, 1), ("F", 9, 9)):
            for i in range(5):
                c.execute("INSERT INTO flow VALUES (?,?,?,?)", (f"2026-12-1{i}", code, inst, frgn))
        c.commit(); c.close()
        c = sqlite3.connect(self.p["daily"])
        c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, close_price REAL, volume INT)")
        for name, last in (("가", 120), ("나", 110), ("다", 120), ("라", 90), ("마", 115), ("바", 130)):   # 앞 19일 100, 마지막 날 last
            for i in range(19):
                c.execute("INSERT INTO kr_stock_daily_data VALUES (?,?,100,1000)", (f"2026-11-{i + 1:02d}", name))
            if name != "바":                                                      # 바 = 거래정지(마지막 거래일이 옛날)
                c.execute("INSERT INTO kr_stock_daily_data VALUES ('2026-12-24',?,?,1000)", (name, last))
        c.commit(); c.close()
        up = {"op_diff": 10, "op_this": 100}
        self.fin = {"A": up, "B": up, "C": up, "D": up, "E": {"op_diff": -5, "op_this": 50}, "F": up}
        self.hi = {"A": 200, "B": 150}

    def test_filters_and_order(self):
        r = L.candidates("2026-12-25", paths=self.p, hi=self.hi, fin=self.fin)
        self.assertEqual([x["code"] for x in r], ["A", "B"])          # C 수급 -, D 20일선 아래, E 이익 감소 → 빠짐 · A(-40%)가 B(-27%)보다 먼저
        self.assertEqual(r[0]["grade"], "lowpbr"); self.assertIn("이익↑(추정)", r[0]["ai_reason"])
        self.assertFalse(r[0]["is_new"])                               # 아라 #31① — sbot 루프가 읽는 칸
        # F(바)는 거래정지(마지막 거래일 옛날)라 빠짐 — 아라 #31⑤

    def test_no_consensus_uses_actual(self):
        fin = dict(self.fin, A={"ttm_diff": 5, "op_ttm": 100, "q_op": 30, "q_prev": 20})
        r = L.candidates("2026-12-25", paths=self.p, hi=self.hi, fin=fin)
        self.assertIn("이익↑(실적)", r[0]["ai_reason"])

    def test_empty_universe(self):
        self.assertEqual(L.candidates("2026-12-25", paths=dict(self.p, lowpbr=os.path.join(tempfile.mkdtemp(), "x.db")),
                                      hi={}, fin={}), [])


if __name__ == "__main__":
    unittest.main()
