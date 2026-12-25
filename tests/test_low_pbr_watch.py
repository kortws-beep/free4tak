"""저PBR 추적(low_pbr_watch) — 고르는 기준·시총 글자 읽기·환원 공시 거르기 (2026-12-03)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import low_pbr_watch as W  # noqa: E402


class T(unittest.TestCase):
    def test_daily_base_is_this_week(self):
        """★ 12-08 아라 3-3 — PBR 근사 기준 종가는 이번 주 목록 이후 첫 기록(예전 첫 기록 아님)."""
        import tempfile
        db = os.path.join(tempfile.mkdtemp(), "w.db")
        c = W._conn(db)
        c.execute("INSERT INTO picks (week, code, name, pbr, mcap_eok, op) VALUES ('2026-12-07','1','가',0.5,5000,'[]')")
        c.executemany("INSERT INTO daily VALUES (?,?,?,?)", [("2026-11-30", "1", 100, 0.4), ("2026-12-07", "1", 120, 0.5)])
        c.commit(); c.close()
        import types
        fake = types.SimpleNamespace(read=lambda: b'{"datas":[{"closePrice":"132"}]}')
        import urllib.request as UR
        old = UR.urlopen
        UR.urlopen = lambda *a, **k: fake
        try:
            W.daily("2026-12-08", db=db)
        finally:
            UR.urlopen = old
        c = W._conn(db)
        pb = c.execute("SELECT pbr FROM daily WHERE date='2026-12-08'").fetchone()[0]
        self.assertAlmostEqual(pb, 0.55, places=3)           # 0.5 × 132/120 (예전엔 0.5 × 132/100 = 0.66)
        self.assertEqual(W.last_close(db)["1"], 132)

    def test_mcap_table(self):                # ★ 12-25 전 종목 시총 저장 → 키움 수급 대상(1,000억↑)
        import tempfile
        db = os.path.join(tempfile.mkdtemp(), "w.db")
        self.assertEqual(W.save_mcaps([("1", "가", 500), ("2", "나", 3000), ("3", "다", 1200)], "2026-12-21", db), 3)
        W.save_mcaps([("1", "가", 1500)], "2026-12-28", db)                   # 최근 주만 봄
        self.assertEqual(W.mcap_codes(1000, db), ["1"])
        self.assertEqual(W.mcap_codes(1000, os.path.join(tempfile.mkdtemp(), "x.db")), [])

    def test_mcap(self):
        self.assertEqual(W._mcap_eok("1조 8,845억"), 18845)
        self.assertEqual(W._mcap_eok("3,200억"), 3200)
        self.assertIsNone(W._mcap_eok(""))

    def test_qualifies(self):
        ok = {"pbr": 0.6, "mcap": 5000, "op": {"2023": 10, "2024": 20, "2025": 5}}
        self.assertTrue(W.qualifies(ok))
        self.assertFalse(W.qualifies({**ok, "pbr": 0.85}))                               # 법 대상 밖
        self.assertFalse(W.qualifies({**ok, "mcap": 2000}))                              # 작음
        self.assertFalse(W.qualifies({**ok, "op": {"2023": -1, "2024": 20, "2025": 5}}))  # 3년 연속 흑자 아님
        self.assertFalse(W.qualifies({**ok, "op": {"2025": 5}}))                          # 3년치 없음

    def test_return_filter(self):
        yes = ["자기주식 취득 결정", "주식소각 결정", "현금ㆍ현물 배당 결정", "기업가치 제고 계획(자율공시)"]
        no = ["자기주식취득 신탁계약 해지", "자기주식 처분 결정", "현금ㆍ현물 배당 결정(자회사의 주요경영사항)"]
        self.assertTrue(all(W.RETURN_PAT.search(t) and not W.NOT_RETURN.search(t) for t in yes))
        self.assertTrue(all(not (W.RETURN_PAT.search(t) and not W.NOT_RETURN.search(t)) for t in no))


if __name__ == "__main__":
    unittest.main()
