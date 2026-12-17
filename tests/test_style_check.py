"""★ 12-17 대장 '새로 산 종목 성향 판정' — ⚡ 단타 성향 / 🟢 들고 갈 근거 / 🟡 애매 (추천만, 대장 판단 우선)."""
import os
import sys
import unittest

_B = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for d in ("intelligence", "core"):
    sys.path.insert(0, os.path.join(_B, d))
import style_check as S  # noqa: E402


class T(unittest.TestCase):
    def test_danta(self):                       # 카카오페이·미코 같은 경우
        r = S.classify("X", "2026-12-17", fv={"grade": "🔴 고평가", "rel_op": -56, "rel_srim": -39, "op_yoy": -20, "price": 100},
                       bv={"n": 0}, flow={"n": 30, "frgn_streak": -2, "inst_streak": -1, "frgn20": -5, "inst20": -3},
                       chg=18.0, hot="12-17 흡수합병 추진 소식에 급등")
        self.assertEqual(r["emoji"], "⚡")
        self.assertIn("오늘 이미 +18%(추격)", r["danta"])
        self.assertIn("증권사 커버 없음", r["danta"])
        self.assertIn("단타 성향", S.message("미코", "059090", r))

    def test_hold(self):                        # 대우건설 같은 경우
        r = S.classify("Y", "2026-12-17", fv={"grade": "🟢 저평가", "rel_op": 33, "rel_srim": 20, "op_yoy": 5, "price": 100},
                       bv={"n": 19, "avg": 164, "op_this_e": 100, "op_next_e": 130},
                       flow={"n": 60, "frgn_streak": 1, "inst_streak": 1, "frgn20": 47, "inst20": 30}, chg=1.0, hot="")
        self.assertEqual(r["emoji"], "🟢")
        self.assertIn("증권사 19곳 목표 +64%", r["hold"])
        self.assertIn("내년 이익 +30%(증권사)", r["hold"])

    def test_mixed(self):                       # 코나아이 같은 경우 — 대장 판단
        r = S.classify("Z", "2026-12-17", fv={"grade": "🟡 확인", "price": 100}, bv={"n": 0},
                       flow={"n": 60, "frgn_streak": -1, "inst_streak": 3, "frgn20": -6, "inst20": 4}, chg=2.0, hot="")
        self.assertEqual(r["emoji"], "🟡")


if __name__ == "__main__":
    unittest.main()
