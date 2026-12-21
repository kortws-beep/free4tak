"""미국 닻(⚓) 카드 시인성 개선 & 대장/손님 공용(anchor_card.py) 검증."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "interface"))
import anchor_card as AC  # noqa: E402
import guest_view as GV  # noqa: E402
import picks_view as PV  # noqa: E402


class AnchorCardViewTest(unittest.TestCase):
    def test_anchor_card_enhancements_both_views(self):
        for name, h in (("picks_view", PV.HTML), ("guest_view", GV.HTML)):
            with self.subTest(view=name):
                self.assertIn("Math.abs(+x.raw)", h)
                self.assertIn("어젯밤 큰 움직임 순", h)
                self.assertIn('class="an-chip', h)
                self.assertIn('class="lv" data-c=', h)
                self.assertIn('class="an-stat"', h)
                self.assertIn("api/anchor_live", h)
                self.assertIn("hit-up", h)
                self.assertIn("hit-dn", h)
                self.assertIn("신규 SMR", h)
                self.assertIn("뉴스케일(SMR)", h)
                self.assertNotIn("/*ANCHOR_CSS*/", h)
                self.assertNotIn("/*ANCHOR_JS*/", h)

    def test_guest_excludes_internal_words_and_theme(self):
        g = GV.HTML
        for word in ("내 보유", "리나", "sbot", "daybot", "대장", "QQQ"):
            self.assertNotIn(word, g, word)
        self.assertNotIn("a.theme", AC.js(guest=True))
        self.assertIn("a.theme", AC.js(guest=False))

    def test_existing_sections_intact(self):
        for h in (PV.HTML, GV.HTML):
            for el in ("rb", "sm", "ct", "an", "lp", "mk", "sh"):
                self.assertIn(f'id="{el}"', h)


if __name__ == "__main__":
    unittest.main()
