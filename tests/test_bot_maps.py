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
        self.assertEqual(h.count('class="mermaid"') + h.count("class='mermaid'"), 2 * len(M.MAPS) + len(M.PARTS))
        for k, P in M.PARTS.items():
            for key in ("programs", "dataflow", "stores", "external", "consumers", "runs"):
                self.assertIn(key, P)
        self.assertIn("구성 프로그램", h); self.assertIn("장부(DB)", h); self.assertIn("용어 풀이", h)
        for k in M.PARTS:
            self.assertIn(k, M.STORY)
        self.assertIn("flowchart TD", h)
        for m in M.MAPS:
            for k in ("id", "name", "checked", "summary", "timetable", "buy", "sell", "safety", "settings", "notes"):
                self.assertIn(k, m)


if __name__ == "__main__":
    unittest.main()
