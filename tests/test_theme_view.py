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
        self.assertIn("이유 있는 테마 전부", page)
        self.assertIn("하락 상위 5", page)
        self.assertIn("api/theme_today", page)

        sample = {
            "ok": True, "date": "2026-12-21", "total_feat": 10,
            "rows": [{"canon": "자동차 대표주", "kiwoom": "자동차_차량용 반도체",
                      "flu_rt": 7.69, "rising": "2/2", "amt_b": 4771, "feat_cnt": 1, "reason": "CES 기대"}],
            "issues": [
                {"session": "오전장", "theme": "보안주", "direction": "상승", "head": "해킹 우려"},
                {"session": "오전장", "theme": "알래스카 LNG", "direction": "하락", "head": "불확실성"},
            ],
            "bottom": [{"canon": "LNG", "kiwoom": "LNG", "flu_rt": -3.12, "rising": "1/8", "amt_b": 120.5}],
            "kiwoom_src": "kiwoom_theme_member(ka90002)",
            "mapped_same": 82, "mapped_near": 50, "mapped_none": 7,
        }
        with patch.object(TV, "get_theme_today", return_value=sample):
            r = c.get("/api/theme_today").get_json()
            self.assertTrue(r["ok"])
            self.assertEqual(r["rows"][0]["canon"], "자동차 대표주")
            self.assertEqual(len(r["issues"]), 2)
            self.assertEqual(r["bottom"][0]["flu_rt"], -3.12)

    def test_in_guest_dashboard(self):              # ★ 12-22 대장 "오늘의 테마도 손님 화면에 — 민감 정보 없음"
        import re
        sys.path.insert(0, os.path.join(_ROOT, "interface"))
        import guest_dashboard as G
        g = G.app.test_client()
        ok = {"REMOTE_ADDR": "100.100.1.1"}
        self.assertIn('href="theme"', g.get("/", environ_base=ok).get_data(as_text=True))   # 손님 홈에 바로 가기
        page = g.get("/theme", environ_base=ok)
        self.assertEqual(page.status_code, 200)
        text = re.sub(r"<script.*?</script>", "", page.get_data(as_text=True), flags=re.S)
        for w in ("대장", "보유", "리나", "sbot", "daybot", "데이봇"):
            self.assertNotIn(w, text)
        with patch.object(TV, "get_theme_today", return_value={"ok": True, "rows": [{"name": "원자력발전"}]}):
            self.assertEqual(g.get("/api/theme_today", environ_base=ok).get_json()["rows"][0]["name"], "원자력발전")

if __name__ == "__main__":
    unittest.main()
