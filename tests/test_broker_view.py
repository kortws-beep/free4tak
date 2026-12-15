"""★ 12-15 대장 '얹혀가기' — 한투 증권사별 의견(중복 안 쌓임·과거 구간 나눠 받기)·추정실적(올해·내년 영업이익) 쌓기."""
import os
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import broker_view as B  # noqa: E402

OPS = [{"stck_bsop_date": "20261214", "mbcr_name": "키움", "invt_opnn": "BUY", "rgbf_invt_opnn": "BUY", "hts_goal_prc": "270000", "stck_prdy_clpr": "175900"},
       {"stck_bsop_date": "20261029", "mbcr_name": "유안타", "invt_opnn": "BUY", "rgbf_invt_opnn": "BUY", "hts_goal_prc": "690000", "stck_prdy_clpr": "200000"}]
EST = {"rt_cd": "0", "output1": {"estdate": "20261118"},
       "output2": [{"data1": "1", "data2": "2", "data3": "3", "data4": "4", "data5": "5"}, {}, {"data1": "65670.0", "data2": "327260.0",
                   "data3": "436011.0", "data4": "3770192.0", "data5": "6300433.0"}],
       "output3": [], "output4": [{"dt": "2023.12"}, {"dt": "2024.12"}, {"dt": "2025.12"}, {"dt": "2026.12E"}, {"dt": "2027.12E"}]}


class T(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def get(path, tr, params):
            self.calls.append((tr, params.get("FID_INPUT_DATE_1")))
            if tr == "FHKST663300C0":
                return {"rt_cd": "0", "output": OPS if params["FID_INPUT_ISCD"] == "005930" else []}
            return EST if params["SHT_CD"] == "005930" else {"rt_cd": "1"}
        self.kis = B.Kis(get)
        self.db = os.path.join(tempfile.mkdtemp(), "b.db")

    def test_parse_estimate(self):
        e = B.parse_estimate(EST)
        self.assertEqual((e["op_this_e"], e["this_label"], e["op_next_e"], e["next_label"]), (3770192.0, "2026.12E", 6300433.0, "2027.12E"))
        self.assertEqual(B.parse_estimate({}).get("op_this_e"), None)

    def test_daily_and_dedupe(self):
        r = B.run_daily(["005930", "071090"], "2026-12-15", kis=self.kis, db=self.db, pause=0)
        self.assertEqual(r, {"opinions": 2, "estimates": 1})
        self.assertEqual(B.run_daily(["005930"], "2026-12-15", kis=self.kis, db=self.db, pause=0)["opinions"], 0)   # 같은 의견 다시 안 쌓임
        c = sqlite3.connect(self.db)
        self.assertEqual(c.execute("SELECT date, broker, target FROM opinion ORDER BY date").fetchall(),
                         [("2026-10-29", "유안타", 690000), ("2026-12-14", "키움", 270000)])
        self.assertEqual(c.execute("SELECT op_next_e FROM estimate WHERE code='005930'").fetchone()[0], 6300433.0)

    def test_backfill_windows(self):
        B.backfill(["005930"], months=12, until="2026-12-15", kis=self.kis, db=self.db, pause=0)
        starts = [d for tr, d in self.calls if tr == "FHKST663300C0"]
        self.assertEqual(len(starts), 4)                                       # 3개월씩 4구간
        self.assertEqual(starts[0], "20260915"); self.assertLess(starts[-1], "20260101")


if __name__ == "__main__":
    unittest.main()
