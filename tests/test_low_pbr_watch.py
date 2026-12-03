"""저PBR 추적(low_pbr_watch) — 고르는 기준·시총 글자 읽기·환원 공시 거르기 (2026-12-03)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "intelligence"))
import low_pbr_watch as W  # noqa: E402


class T(unittest.TestCase):
    def test_mcap(self):
        self.assertEqual(W._mcap_eok("1조 8,845억"), 18845)
        self.assertEqual(W._mcap_eok("3,200억"), 3200)
        self.assertIsNone(W._mcap_eok(""))

    def test_qualifies(self):
        ok = {"pbr": 0.6, "mcap": 5000, "op": {"2023": 10, "2024": 20, "2025": 5}}
        self.assertTrue(W.qualifies(ok))
        self.assertFalse(W.qualifies({**ok, "pbr": 0.85}))                               # 법 대상 밖
        self.assertFalse(W.qualifies({**ok, "mcap": 2000}))                              # 작음
        self.assertFalse(W.qualifies({**ok, "op": {"2023": -1, "2024": 20, "2025": 5}}))  # 3년 연속 흑자 아님
        self.assertFalse(W.qualifies({**ok, "op": {"2025": 5}}))                          # 3년치 없음

    def test_return_filter(self):
        yes = ["자기주식 취득 결정", "주식소각 결정", "현금ㆍ현물 배당 결정", "기업가치 제고 계획(자율공시)"]
        no = ["자기주식취득 신탁계약 해지", "자기주식 처분 결정", "현금ㆍ현물 배당 결정(자회사의 주요경영사항)"]
        self.assertTrue(all(W.RETURN_PAT.search(t) and not W.NOT_RETURN.search(t) for t in yes))
        self.assertTrue(all(not (W.RETURN_PAT.search(t) and not W.NOT_RETURN.search(t)) for t in no))


if __name__ == "__main__":
    unittest.main()
