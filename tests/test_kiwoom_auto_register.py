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
        self.assertEqual([(g[0], g[1]) for g in got], [("C", "다"), ("A", "가"), ("B", "나")])   # ★ 12-17 깊어도(B -11%) 등록 · D(ETF)·E(0주)·F(등록됨) 빠짐
        self.assertEqual([g[0] for g in K.pick(H, registered=set(), price=px, exclude={"C"})], ["F", "A", "B"])



class SoldReviews(unittest.TestCase):                 # ★ 12-18 대장 "해제와 동시에 정리도"
    def test_two_misses(self):
        m = {}
        held = {"A": {"qty": 10}, "B": {"qty": 0}}
        self.assertEqual(K.sold_reviews({"A", "B", "C"}, held, m), [])              # 1번째 없음 — 아직
        self.assertEqual(K.sold_reviews({"A", "B", "C"}, held, m), ["B", "C"])      # 2번 연속 → 정리(0주도 빠진 것)
        self.assertEqual(m, {})

    def test_reappear_resets(self):
        m = {}
        K.sold_reviews({"A"}, {}, m)
        self.assertEqual(K.sold_reviews({"A"}, {"A": {"qty": 1}}, m), [])            # 잔고 한 번 덜 온 것 — 다시 보이면 초기화
        self.assertEqual(K.sold_reviews({"A"}, {}, m), [])

if __name__ == "__main__":
    unittest.main()


class Every5(unittest.TestCase):
    def test_due(self):                    # ★ 12-17 대장 "5분에 1번씩 둘러보고 빠진 거 등록" — 08:00~20:00
        self.assertTrue(K.due("0800", "", 480, 0))          # 그날 처음
        self.assertFalse(K.due("0803", "x", 483, 480))      # 3분 뒤 — 아직
        self.assertTrue(K.due("0805", "x", 485, 480))       # 5분 뒤
        self.assertFalse(K.due("0759", "", 479, 0))         # 창 밖(장 전)
        self.assertFalse(K.due("2000", "", 1200, 0))        # 창 밖(애프터 끝)
        self.assertTrue(K.due("1955", "x", 1195, 1190))     # 애프터장 안

    def test_skip_today(self):             # 손수 해제한 종목은 exclude로 넘겨 빠짐
        h = {"111111": {"qty": 10, "avg": 1000, "name": "가"}, "222222": {"qty": 5, "avg": 1000, "name": "나"}}
        got = K.pick(h, set(), price=lambda c: 1000.0, exclude={"111111"})
        self.assertEqual([x[0] for x in got], ["222222"])
