"""🧭 봇 지도 페이지 — 아라 완전 해부본(md)이 있으면 그걸, 없으면 누리 정리본(MAPS·PARTS) (2026-12-08)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))
import bot_maps as M  # noqa: E402


class T(unittest.TestCase):
    def test_page(self):
        h = M.page()
        self.assertIn("용어 풀이", h)
        for m in M.MAPS:
            self.assertTrue(f"id='{m['id']}'" in h or f'id="{m["id"]}"' in h, m["id"])
        if os.path.exists(os.path.join(M.MD_DIR, "daybot.md")):
            self.assertIn("text/markdown", h)
            self.assertIn("marked", h)
        for k, P in M.PARTS.items():
            for key in ("programs", "dataflow", "stores", "external", "consumers", "runs"):
                self.assertIn(key, P)
            self.assertIn(k, M.STORY)

    def test_js_regex_one_line(self):
        """★ 12-08 정규식 안 \\n이 진짜 줄바꿈으로 들어가 화면 스크립트가 통째로 죽고 daybot 지도가 사라졌음."""
        line = next(l for l in M.page().splitlines() if ".replace(/" in l)
        self.assertIn("/g,'<b>$1</b>')", line)

    def test_md_escape(self):
        self.assertNotIn("</script>x", M._md_card("없는봇") + "")


if __name__ == "__main__":
    unittest.main()
