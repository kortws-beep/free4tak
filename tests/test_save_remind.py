"""★ 12-10 08:48 세이브 마감 리포트 챙기기 — 없으면 알림, 있으면 조용."""
import datetime
import os
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("interface", "intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
try:
    import kiki_system as K
except Exception:
    K = None


@unittest.skipIf(K is None, "kiki_system 못 불러옴")
class T(unittest.TestCase):
    def test_text(self):
        d = tempfile.mkdtemp()
        now = datetime.datetime(2026, 12, 14, 8, 48)                  # 월요일 → 금요일(12-11) 마감
        m = K.save_remind_text(now, d, os.path.join(d, "없는.db"))   # 진짜 날씨판 DB 안 읽음(예전 셈법)
        self.assertIn("미국 12/11 장", m); self.assertIn("20261211마감.odt", m)
        open(os.path.join(d, "20261211마감.odt"), "w").close()
        self.assertIsNone(K.save_remind_text(now, d, os.path.join(d, "없는.db")))

    def test_holiday_gap(self):                                       # ★ 12-31 연휴 뒤 — 쉰 사이 미국 장마다
        import sqlite3
        d = tempfile.mkdtemp()
        db = os.path.join(d, "mw.db")
        c = sqlite3.connect(db); c.execute("CREATE TABLE global_daily (date TEXT, symbol TEXT, close REAL)")
        c.execute("INSERT INTO global_daily VALUES ('2026-12-30', '^KS11', 1)"); c.commit(); c.close()
        now = datetime.datetime(2027, 1, 4, 8, 48)
        open(os.path.join(d, "20261230마감.odt"), "w").close()
        m = K.save_remind_text(now, d, db)
        self.assertIn("12/31", m); self.assertNotIn("12/30", m); self.assertIn("20261231마감.odt", m)
        self.assertNotIn("1/1", m)                                    # 미국도 휴장(신정)
        open(os.path.join(d, "20261231마감.odt"), "w").close()
        self.assertIsNone(K.save_remind_text(now, d, db))


if __name__ == "__main__":
    unittest.main()
