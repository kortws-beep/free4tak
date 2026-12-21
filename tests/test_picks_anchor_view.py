"""미국 닻(⚓) 카드 시인성 개선 검증 — 큰 움직임 순 정렬·실시간 등락 칩·통계 배지·SMR 표시."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_B, "interface"))
import picks_view as PV  # noqa: E402


class AnchorCardViewTest(unittest.TestCase):
    def test_anchor_card_enhancements(self):
        h = PV.HTML
        # 어젯밤 큰 움직임 순 정렬
        self.assertIn("Math.abs(+x.raw)", h)
        self.assertIn("어젯밤 큰 움직임 순", h)
        # 한국 종목 옆 실시간/프리장 등락 칩 + 통계 배지
        self.assertIn('class="an-chip', h)
        self.assertIn('class="lv" data-c=', h)
        self.assertIn('class="an-stat"', h)
        self.assertIn("api/anchor_live", h)
        # 방향 일치 강조 클래스
        self.assertIn("hit-up", h)
        self.assertIn("hit-dn", h)
        # 뉴스케일(SMR) 강조 + 다음 06:00 안내
        self.assertIn("신규 SMR", h)
        self.assertIn("뉴스케일(SMR)", h)

    def test_existing_sections_intact(self):
        h = PV.HTML
        for el in ("rb", "sm", "ct", "an", "lp", "mk", "sh"):
            self.assertIn(f'id="{el}"', h)


if __name__ == "__main__":
    unittest.main()
