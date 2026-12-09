"""★ 12-10 AI 날씨 검토 — 지금 시각 전 일정은 '지난 일', 같은 일정 합치기, 연준 의장 워시."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
import weather_ai as W  # noqa: E402


class T(unittest.TestCase):
    def test_events_text(self):
        ev = [("2026-12-10", "04:00", "통화정책", "美 12월 FOMC", "", "", ""),
              ("2026-12-10", "04:00", "FOMC", "FOMC 금리결정 발표일", "", "", ""),
              ("2026-12-10", "", "통화정책", "12월 FOMC 결과 발표", "", "", ""),
              ("2026-12-10", "22:30", "경제지표", "美 11월 CPI", "", "", ""),
              ("2026-12-11", "06:15", "실적", "코스트코", "", "", "")]
        t = W.events_text(ev, "2026-12-10", "07:10")
        self.assertEqual(t.count("FOMC"), 1)
        self.assertIn("FOMC [지난 일", t)
        self.assertIn("22:30 경제지표 美 11월 CPI", t); self.assertNotIn("CPI [지난 일", t)
        self.assertNotIn("코스트코 [지난 일", t)
        self.assertEqual(W.FED_CHAIR, "케빈 워시")
        self.assertEqual(W.events_text([], "2026-12-10", "07:10"), "없음")


if __name__ == "__main__":
    unittest.main()
