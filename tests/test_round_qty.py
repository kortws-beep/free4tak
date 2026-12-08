"""고가주 반올림 매수 — 목표 금액에 가장 가까운 주 수, 초과 30%까지·현금 안에서 (2026-12-08 대장 SK스퀘어)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
import kis_api as K  # noqa: E402


class T(unittest.TestCase):
    def test_round(self):
        self.assertEqual(K.round_qty(1_200_000, 756_000, 1, 2_000_000, 0.3), 2)    # 1.59주 → 2주(151만, +26%)
        self.assertEqual(K.round_qty(1_200_000, 857_000, 1, 2_000_000, 0.3), 1)    # 1.40주 → 1주(반올림 아래)
        self.assertEqual(K.round_qty(1_200_000, 650_000, 1, 2_000_000, 0.3), 2)    # 1.85주 → 2주(130만, +8%)
        self.assertEqual(K.round_qty(1_200_000, 756_000, 1, 1_300_000, 0.3), 1)    # 현금 모자라면 그대로
        self.assertEqual(K.round_qty(1_150_000, 29_050, 39, 2_000_000, 0.3), 40)   # 39.59 → 40주
        self.assertEqual(K.round_qty(1_200_000, 980_000, 1, 5_000_000, 0.3), 1)    # 1.22 → 1주

    def test_over_limit(self):
        self.assertEqual(K.round_qty(100_000, 60_000, 1, 9_000_000, 0.3), 2)        # 1.67 → 2주(12만, +20% ≤ 30%)
        self.assertEqual(K.round_qty(100_000, 75_000, 1, 9_000_000, 0.1), 1)        # 2주=15만, 초과 50% > 10% → 그대로


if __name__ == "__main__":
    unittest.main()
