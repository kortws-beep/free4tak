"""장중 미국·아시아 흐름 관찰 — 기준·확인·멈춘 시세·하루 한 번 알림 (2026-12-06)."""
import datetime
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import us_intraday_watch as U  # noqa: E402


class T(unittest.TestCase):
    def test_judge(self):
        self.assertEqual(U.judge({"QQQ": -1.2, "NQ=F": -1.0}, True)[0], "방어")
        self.assertEqual(U.judge({"QQQ": -2.3, "NQ=F": -2.0}, True)[0], "쉼")
        self.assertEqual(U.judge({"QQQ": -1.5, "NQ=F": -0.1}, True)[0], "")        # 선물이 확인 안 해 줌(얇은 야간 튐)
        self.assertEqual(U.judge({"QQQ": -0.5, "NQ=F": -1.2}, False)[0], "방어")    # QQQ 멈춤 → 선물로
        self.assertEqual(U.judge({}, True)[0], "")

    def test_fresh(self):
        now = datetime.datetime(2026, 12, 7, 10, 0)
        self.assertTrue(U.fresh("2026-12-07 09:55", now))
        self.assertFalse(U.fresh("2026-12-07 09:30", now))

    def test_tick_once_per_level(self):
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        px = {"QQQ": 100.0, "NQ=F": 100.0}

        def us():
            return {s: (p, self.now.strftime("%Y-%m-%d %H:%M")) for s, p in px.items()}
        w = U.Watch(db, fetch_us=us, fetch_k=lambda: {"069500": (10000.0, "")})
        self.now = datetime.datetime(2026, 12, 7, 9, 0)
        self.assertEqual(w.tick(self.now), [])                               # 기준점
        px.update(QQQ=98.8, **{"NQ=F": 98.9})
        self.now = datetime.datetime(2026, 12, 7, 10, 0)
        m = w.tick(self.now)
        self.assertTrue(any("수신" in x for x in m) and any("'방어'" in x for x in m))
        self.now = datetime.datetime(2026, 12, 7, 10, 1)
        self.assertEqual(w.tick(self.now), [])                               # 같은 레벨 두 번 안 보냄
        px.update(QQQ=97.5, **{"NQ=F": 97.8})
        self.now = datetime.datetime(2026, 12, 7, 10, 2)
        self.assertTrue(any("'쉼'" in x for x in w.tick(self.now)))
        self.assertIn("쉼", U.report("2026-12-07", db))
        self.assertEqual(w.tick(datetime.datetime(2026, 12, 7, 15, 40)), [])  # 장 끝

    def test_stale_baseline(self):
        db = os.path.join(tempfile.mkdtemp(), "u.db")
        c = U._conn(db)
        c.execute("INSERT INTO ticks VALUES ('2026-12-07 09:00','QQQ',647.0,'2026-12-05 09:59')")   # 멈춘 금요일 값
        c.execute("INSERT INTO ticks VALUES ('2026-12-07 10:01','QQQ',650.0,'2026-12-07 10:01')")
        self.assertAlmostEqual(U.ret_from_open(c, "QQQ", "2026-12-07", 643.5), -1.0)


if __name__ == "__main__":
    unittest.main()
