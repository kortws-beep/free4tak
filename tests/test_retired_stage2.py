"""12-13 은퇴 2단계 — cbot·sbo2 기록은 보관 폴더(core/retired.hist), 살아 있는 화면은 은퇴 봇을 안 읽음, 날씨판 공포탐욕 직접."""
import os
import sys
import tempfile
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("core", "interface", "intelligence"):
    sys.path.insert(0, os.path.join(_B, d))
import retired  # noqa: E402


def src(p):
    return open(os.path.join(_B, p), encoding="utf-8").read()


class T(unittest.TestCase):
    def test_hist_prefers_archive(self):
        old = retired.ARCHIVE
        try:
            retired.ARCHIVE = tempfile.mkdtemp()
            self.assertEqual(retired.hist("lina_bot/sbo2_trades.db"), os.path.join(_B, "lina_bot", "sbo2_trades.db"))
            open(os.path.join(retired.ARCHIVE, "sbo2_trades.db"), "w").close()
            self.assertEqual(retired.hist("lina_bot/sbo2_trades.db"), os.path.join(retired.ARCHIVE, "sbo2_trades.db"))
        finally:
            retired.ARCHIVE = old

    def test_live_code_skips_retired(self):
        for p in ("interface/kiki_data.py", "interface/kiki.py", "interface/kiki_briefing.py"):
            s = src(p)
            self.assertNotIn('"cbot": "cbot_state.json"', s, p)
            self.assertNotIn('"sbo2_state.json"', s.replace("sbo2_state.json 파일", ""), p)
        self.assertNotIn("def dip_status", src("intelligence/evening_report.py"))
        self.assertNotIn('"cbot": ("cbot_state.json"', src("core/master_db.py"))

    def test_fear_greed(self):
        import weather_board as W
        self.assertEqual(W.fear_greed(lambda: {"data": [{"value": "61"}]}), 61)
        self.assertIsNone(W.fear_greed(lambda: 1 / 0))
        self.assertNotIn("CBOT_STATE", src("intelligence/weather_board.py"))


if __name__ == "__main__":
    unittest.main()
