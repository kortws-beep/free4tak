"""★ 12-09 아라 기타 지도 메모 2 — 24시간 라이브 재추천이 다른 날에도 저장되게(UNIQUE 날짜·영상·종목) + MTN 녹화 정리."""
import datetime
import os
import sqlite3
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("intelligence", "core", ""):
    sys.path.insert(0, os.path.join(_B, d))


class T(unittest.TestCase):
    def test_migrate_and_save(self):
        try:
            import youtube_stock_monitor as Y
        except Exception as e:
            self.skipTest(str(e))
        db = os.path.join(tempfile.mkdtemp(), "y.db")
        c = sqlite3.connect(db)
        c.execute("""CREATE TABLE youtube_picks (id INTEGER PRIMARY KEY AUTOINCREMENT, pick_date TEXT NOT NULL, stock_name TEXT NOT NULL,
                     channel TEXT DEFAULT '', video_id TEXT DEFAULT '', video_title TEXT DEFAULT '',
                     created_at TEXT DEFAULT (datetime('now','localtime')), UNIQUE(video_id, stock_name))""")
        c.execute("INSERT INTO youtube_picks (pick_date, stock_name, video_id) VALUES ('2026-12-08', 'GS', 'LIVE')")
        c.commit(); c.close()
        old = Y.DB_PATH
        Y.DB_PATH = db
        try:
            Y.init_db()
            self.assertTrue(Y.save_pick("2026-12-09", "GS", "매경", "LIVE", "라이브"))      # 다른 날 같은 라이브 → 저장
            self.assertFalse(Y.save_pick("2026-12-09", "GS", "매경", "LIVE", "라이브"))     # 같은 날 다시 → 무시
            Y.init_db()                                                                      # 두 번 돌려도 그대로
        finally:
            Y.DB_PATH = old
        c = sqlite3.connect(db)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM youtube_picks").fetchone()[0], 2)
        cols = [r[1] for r in c.execute("PRAGMA table_info(youtube_picks)")]
        acols = [r[1] for r in c.execute("PRAGMA table_info(youtube_picks_archive)")]
        self.assertEqual(cols[:7], ["id", "pick_date", "stock_name", "channel", "video_id", "video_title", "created_at"])
        if acols:
            self.assertEqual(len(cols), len(acols))                                         # 보관표 SELECT * 옮기기 안 깨짐

    def test_mtn_cleanup(self):
        import mtn_video_capture as M
        d = tempfile.mkdtemp()
        for n in ("20261201.mp4", "20261201.json", "20261208.mp4", "20261201s_haiku.json"):
            open(os.path.join(d, n), "w").close()
        for n in ("20261201", "20261201s", "20261208"):
            os.makedirs(os.path.join(d, n))
        gone = sorted(M.cleanup(datetime.date(2026, 12, 9), root=d))
        self.assertEqual(gone, ["20261201", "20261201.mp4", "20261201s"])
        self.assertTrue(os.path.exists(os.path.join(d, "20261201.json")))


if __name__ == "__main__":
    unittest.main()
