"""daybot 날씨 해제 뒤 1시간 스윙 매수 창 (2026-12-08 대장)."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("core", "bots", "intelligence", ""):
    sys.path.insert(0, os.path.join(_B, d))


class T(unittest.TestCase):
    def test_window(self):
        try:
            import daybot
        except Exception as e:
            self.skipTest(str(e))
        today = daybot.today_str()
        st = {"weather": {"date": today, "state": "보통", "override": True, "override_at": "1119"}}
        W = daybot.DayBot._release_window if hasattr(daybot, "DayBot") else None
        if W is None:
            W = [getattr(v, "_release_window") for v in vars(daybot).values() if hasattr(v, "_release_window")][0]
        self.assertFalse(W("1118", st))
        self.assertTrue(W("1119", st))
        self.assertTrue(W("1218", st))
        self.assertFalse(W("1219", st))                                    # 60분 끝
        self.assertFalse(W("1520", {"weather": dict(st["weather"], override_at="1450")}))   # 15:20 이후 안 엶
        self.assertFalse(W("1130", {"weather": dict(st["weather"], override=False)}))       # 해제 아님
        self.assertFalse(W("1130", {"weather": dict(st["weather"], date="2000-01-01")}))    # 다른 날


if __name__ == "__main__":
    unittest.main()
