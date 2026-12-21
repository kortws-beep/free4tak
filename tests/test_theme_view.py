"""test_theme_view.py — 🧭 오늘의 테마 탭(/theme · /api/theme_today) 테스트."""
import os
import sys
import unittest
from unittest.mock import patch

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "interface"))

import theme_view as TV  # noqa: E402


class TestThemeView(unittest.TestCase):
    def test_theme_page_and_api_no_pin(self):
        import dashboard
        c = dashboard.app.test_client()
        home = c.get("/").get_data(as_text=True)
        self.assertIn("오늘의 테마", home)
        self.assertIn('href="theme"', home)

        page = c.get("/theme").get_data(as_text=True)
        self.assertIn("오늘의 테마", page)
        self.assertIn("api/theme_today", page)

        sample = {
            "ok": True, "date": "2026-12-21", "total_feat": 10,
            "rows": [{"canon": "자동차 대표주", "kiwoom": "자동차_차량용 반도체",
                      "flu_rt": 7.69, "rising": "2/2", "amt_b": 4771, "feat_cnt": 1, "reason": "CES 기대"}],
            "kiwoom_src": "kiwoom_theme_member(ka90002)",
            "mapped_same": 82, "mapped_near": 50, "mapped_none": 7,
        }
        with patch.object(TV, "get_theme_today", return_value=sample):
            r = c.get("/api/theme_today").get_json()
            self.assertTrue(r["ok"])
            self.assertEqual(r["rows"][0]["canon"], "자동차 대표주")

    def test_not_in_guest_dashboard(self):
        gd_path = os.path.join(_ROOT, "interface", "guest_dashboard.py")
        with open(gd_path, encoding="utf-8") as f:
            src = f.read()
        self.assertNotIn("theme_today", src)
        self.assertNotIn("/theme", src)


if __name__ == "__main__":
    unittest.main()
