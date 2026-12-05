"""호가 단위 — 2023 개정 KRX 표 + 경계 넘는 칸 이동 (2026-12-06 아라 검토 1-6)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core"))
from kis_api import KisAPI as K  # noqa: E402


class T(unittest.TestCase):
    def test_table(self):
        self.assertEqual([K._hoga_tick(p) for p in (1500, 4000, 15000, 30000, 150000, 300000, 600000)],
                         [1, 5, 10, 50, 100, 500, 1000])

    def test_shift(self):
        self.assertEqual(K.shift_ticks(19990, 2), 20050)
        self.assertEqual(K.shift_ticks(20000, -1), 19990)
        self.assertEqual(K.shift_ticks(199900, 1), 200000)
        self.assertEqual(K.shift_ticks(15013, 1), 15020)      # 칸에 안 맞는 값은 먼저 아래 칸으로
        self.assertEqual(K.shift_ticks(500000, -1), 499500)


if __name__ == "__main__":
    unittest.main()
