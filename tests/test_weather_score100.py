"""★ 12-27 날씨판 100점제(기록만) — 예전 찬반 경계와 이어지는지(+1 = 75↑, -1 = 25↓), 소급·저장. 임시 DB."""
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "intelligence"))
sys.path.insert(0, os.path.join(_B, "core"))
import weather_board as W  # noqa: E402


class T(unittest.TestCase):
    def test_pts_boundaries(self):
        self.assertEqual(W.pts(-3, -3, 3), 25.0); self.assertEqual(W.pts(3, -3, 3), 75.0); self.assertEqual(W.pts(0, -3, 3), 50.0)
        self.assertEqual(W.pts(-99, -3, 3), 0.0); self.assertEqual(W.pts(99, -3, 3), 100.0)
        self.assertEqual(W.pts(16, 22, 16), 75.0)                           # 거꾸로 가는 지표(VIX)
        self.assertEqual(W.pts(None, 1, 2), 50.0)

    def _db(self):
        d = tempfile.mkdtemp(); p = os.path.join(d, "mw.db")
        c = sqlite3.connect(p)
        c.execute("CREATE TABLE global_daily (date TEXT, symbol TEXT, close REAL)")
        rows = []
        for i in range(8):
            day = f"2026-12-{10 + i:02d}"
            rows += [(day, "^SOX", 100 + i * 2), (day, "^IXIC", 100 + i), (day, "^VIX", 15.0), (day, "^TNX", 4.0),
                     (day, "DX-Y.NYB", 100.0), (day, "BTC-USD", 100.0), (day, "^KS11", 2500.0)]
        c.executemany("INSERT INTO global_daily VALUES (?,?,?)", rows)
        c.commit()
        return c, p

    def test_votes_and_points_agree(self):
        c, _ = self._db()
        pts = []
        g, items = W.layer_global("2026-12-18", c, points=pts)
        P = dict(pts)
        for name, vote, _why in items:
            if vote > 0:
                self.assertGreaterEqual(P[name], 75, name)
            elif vote < 0:
                self.assertLessEqual(P[name], 25, name)
        self.assertEqual(W.layer_global("2026-12-18", c)[0], g)            # points 안 줘도 예전과 같은 결과

    def test_backfill_and_fmt(self):
        c, p = self._db(); c.close()
        old, W.LEADER_DB = W.LEADER_DB, os.path.join(os.path.dirname(p), "none.db")   # 한국 층 자료 없음 → None
        try:
            n = W.backfill_score100("2026-12-15", db=p)
        finally:
            W.LEADER_DB = old
        self.assertEqual(n, 3)
        row = sqlite3.connect(p).execute("SELECT total, kr FROM board_score100 WHERE date='2026-12-17'").fetchone()
        self.assertIsNotNone(row[0]); self.assertIsNone(row[1])
        self.assertIn("100점제", W._fmt100({"total": 61.2, "global": 63.0, "kr": None}))
        self.assertEqual(W._fmt100(None), "")


if __name__ == "__main__":
    unittest.main()
