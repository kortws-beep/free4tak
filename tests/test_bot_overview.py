"""봇 기능 지도 — 최근 7일 🆕 표시, 한글 변경 이력 읽기(최신 위·대상 색), 화면 이동 탭."""
import os
import sys
import tempfile
import datetime
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))
import bot_overview as B  # noqa: E402


class Overview(unittest.TestCase):
    def test_new_flag(self):
        inv = B.inventory(datetime.date(2026, 12, 8))
        sbot = next(b for b in inv if b["id"] == "sbot")
        items = {i["text"]: i for g in sbot["groups"] for i in g["items"]}
        self.assertTrue(any(i["new"] for i in items.values()))
        self.assertFalse(items["S7: 대형주 8종목이 10일 고점 -10%면 급락 매수"]["new"])     # 날짜 없는 항목은 🆕 아님
        self.assertFalse(B._is_new("2026-10-12", datetime.date(2026, 10, 22)))

    def test_changelog(self):
        p = os.path.join(tempfile.mkdtemp(), "c.md")
        with open(p, "w", encoding="utf-8") as f:
            f.write("# 제목\n- 2026-10-20 | sbot | 옛것\n잡문\n- 2026-10-22 | 리나 | 새것 | 파이프 포함\n")
        c = B.changelog(p)
        self.assertEqual([x["text"] for x in c], ["새것 | 파이프 포함", "옛것"])
        self.assertEqual(c[1]["color"], B.TARGETS["sbot"][0])

    def test_real_changelog_parses(self):
        c = B.changelog()
        self.assertTrue(c and all(x["target"] in B.TARGETS for x in c))          # 대상 이름 오타 방지

    def test_nav_links(self):
        for p in ("care", "feed", "bots", "engines"):          # ★ 12-17 리나 → KIWOOM CARE
            self.assertIn(f'href="{p}"', B.NAV)
        h = B.engines_html()
        self.assertIn("tab(3);", h); self.assertIn("🏁 엔진 대항전</h1>", h)
        self.assertNotIn("__MAP", h)
        self.assertIn('<div class="tabs" style="display:none">', h)

    def test_merged_page(self):
        """★ 12-09 대장: 기능 자리에 지도, 옆에 변경 이력, 대항전 탭은 뺌(/engines 따로)."""
        h = B.page()
        self.assertNotIn("__MAP", h)
        self.assertIn("🧭 지도</button>", h); self.assertIn("📜 변경 이력</button>", h)
        self.assertNotIn("🗺️ 기능", h)
        self.assertIn('id="t3" style="display:none"', h)
        self.assertIn("renderMaps", h); self.assertIn("text/markdown", h)
        # 12-31: 칩 = 지도 하나씩 전환 버튼(data-map), 첫 칩은 📖 읽는 법
        self.assertIn("data-map='daybot' onclick=\"showMap('daybot')\">⚡ daybot</button>", h)
        self.assertIn("data-map='sbot' onclick=\"showMap('sbot')\">🤖 sbot</button>", h)
        self.assertIn("data-map='glossary'", h); self.assertIn("<div id='maps'>", h)
        self.assertIn("id='lina'", h)                    # 지도 아직 없는 봇은 예전 기능 목록(지도 준비 중)
        self.assertNotIn("id='cbot'", h)                 # 접은 봇은 안 띄움
        self.assertNotIn('href="botmap"', B.NAV)         # 메뉴는 하나로


if __name__ == "__main__":
    unittest.main()
