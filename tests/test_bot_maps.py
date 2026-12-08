"""🧭 봇 지도 페이지 — 카드·Mermaid·표가 다 들어가는지 (2026-12-08)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))
import bot_maps as M  # noqa: E402


class T(unittest.TestCase):
    def test_page(self):
        h = M.page()
        self.assertIn('id="daybot"', h)
        self.assertEqual(h.count('class="mermaid"'), 2 * len(M.MAPS))
        self.assertIn("flowchart TD", h)
        for m in M.MAPS:
            for k in ("id", "name", "checked", "summary", "timetable", "buy", "sell", "safety", "settings", "notes"):
                self.assertIn(k, m)


if __name__ == "__main__":
    unittest.main()
