"""12-01 키움 -10% 안 미등록 종목 자동 등록 고르기 — 등록된 것·깊은 이무기·ETF·제외 목록 빼고, 이익 종목은 포함."""
import unittest

from _helpers import use_temp_cwd

_td = use_temp_cwd()
import kiwoom_auto_register as K  # noqa: E402


class Pick(unittest.TestCase):
    def test_pick(self):
        H = {"A": {"qty": 10, "avg": 100, "name": "가"}, "B": {"qty": 5, "avg": 100, "name": "*나"},
             "C": {"qty": 3, "avg": 100, "name": "다"}, "D": {"qty": 1, "avg": 100, "name": "KODEX 레버리지"},
             "E": {"qty": 0, "avg": 100, "name": "마"}, "F": {"qty": 2, "avg": 100, "name": "바"}}
        px = {"A": 95, "B": 89, "C": 120, "D": 99, "E": 99, "F": 99}.get
        got = K.pick(H, registered={"F"}, price=px, exclude=set())
        self.assertEqual([(g[0], g[1]) for g in got], [("C", "다"), ("A", "가")])   # 이익 먼저, B(-11%)·D(ETF)·E(0주)·F(등록됨) 빠짐
        self.assertEqual([g[0] for g in K.pick(H, registered=set(), price=px, exclude={"C"})], ["F", "A"])


if __name__ == "__main__":
    unittest.main()
