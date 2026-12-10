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
        m = K.save_remind_text(now, d)
        self.assertIn("미국 12/11 장", m); self.assertIn("20261211마감.odt", m)
        open(os.path.join(d, "20261211마감.odt"), "w").close()
        self.assertIsNone(K.save_remind_text(now, d))


if __name__ == "__main__":
    unittest.main()
