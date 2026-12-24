"""★ 12-25 💰 저PBR2(intelligence/lowpbr2.py) — 중소형 저PBR × 영업이익 70%↑, 저기저·증권사·부채·적자·정지 거름. 가짜 네이버·임시 DB."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
import lowpbr2 as L  # noqa: E402


def fin(keys, rows):
    """keys=[(키, 추정?)], rows={항목: [값...]} → 네이버 재무 모양."""
    return {"financeInfo": {"trTitleList": [{"key": k, "isConsensus": "Y" if c else "N"} for k, c in keys],
                            "rowList": [{"title": t, "columns": {k: {"value": str(v)} for (k, _), v in zip(keys, vs) if v is not None}}
                                        for t, vs in rows.items()]}}


A = [("202312", False), ("202412", False), ("202512", False), ("202612", True)]
Q = [("202509", False), ("202606", False), ("202609", False)]


class T(unittest.TestCase):
    def test_growth_and_jumps(self):
        g = L.growth(fin(A, {"영업이익": [50, 100, 250, 300], "매출액": [1, 2, 3, 4], "부채비율": [80, 70, 60, None]}),
                     fin(Q, {"영업이익": [40, 50, 100], "매출액": [10, 12, 20]}))
        self.assertAlmostEqual(g["op_y"], 150); self.assertAlmostEqual(g["op_q"], 150); self.assertAlmostEqual(g["op_e"], 20)
        self.assertEqual((g["debt"], g["q_label"]), (60, "26.09"))
        self.assertEqual(L.jumps(g), ["연간", "분기"])
        low = L.growth(fin(A, {"영업이익": [5, 10, 200, None]}), fin(Q, {"영업이익": [1, 2, 3]}))
        self.assertEqual(L.jumps(low), [])                                    # 직전 30억 미만 = 저기저 → 안 셈

    def test_passes(self):
        p, g = {"pbr": 0.5, "mcap": 2000}, {"op_y": 120, "q_op": 10, "debt": 80}
        self.assertTrue(L.passes("가", p, g))
        self.assertFalse(L.passes("가증권", p, g))
        self.assertFalse(L.passes("가", dict(p, mcap=6000), g))
        self.assertFalse(L.passes("가", p, dict(g, debt=250)))
        self.assertFalse(L.passes("가", p, dict(g, q_op=-1)))

    def test_rebuild_current(self):
        d = tempfile.mkdtemp()
        daily, db = os.path.join(d, "d.db"), os.path.join(d, "w.db")
        c = sqlite3.connect(daily)
        c.execute("CREATE TABLE kr_stock_master (code TEXT, name TEXT)")
        c.execute("CREATE TABLE kr_stock_daily_data (date TEXT, stock_name TEXT, volume INT)")
        for code, name in (("1", "가"), ("2", "나"), ("3", "정지"), ("4", "큰")):
            c.execute("INSERT INTO kr_stock_master VALUES (?,?)", (code, name))
            if name != "정지":
                c.execute("INSERT INTO kr_stock_daily_data VALUES ('2026-12-24', ?, 100)", (name,))
        c.commit(); c.close()
        prof = {"1": {"pbr": 0.7, "mcap": 2000}, "2": {"pbr": 0.4, "mcap": 3000}, "3": {"pbr": 0.5, "mcap": 2000},
                "4": {"pbr": 0.5, "mcap": 9000}}
        gs = {"1": {"op_y": 100, "op_q": 90, "q_op": 5}, "2": {"op_e": 80, "q_op": 5}, "3": {"op_y": 100, "q_op": 5}}
        n = L.rebuild("2026-12-28", profile=prof.get, fin=gs.get, db=db, daily_db=daily)
        self.assertEqual(n, 2)                                                # 정지·시총 초과 빠짐
        cur = L.current(db)
        self.assertEqual([r["name"] for r in cur["good"]], ["가", "나"])       # 점프 2개(가) 먼저
        self.assertEqual(cur["good"][0]["jumps"], ["연간", "분기"])


if __name__ == "__main__":
    unittest.main()
