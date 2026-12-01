"""!반작용(counter_pick) — AI 안 묻은 분야만 고르는지 + 수정주가 고점 파싱 (2026-12-01)."""
import os
import sys
import unittest

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", d) for d in ("core", "intelligence")]
import counter_pick as C  # noqa: E402
import semi_pick as S  # noqa: E402


class T(unittest.TestCase):
    def test_universe_excludes_ai_and_mixed(self):
        groups = {"반도체_소재부품": [("1", "반도")], "전력_변압기": [("2", "전력겸조선")],
                  "조선": [("2", "전력겸조선"), ("3", "조선만")], "new": [("4", "새거")],
                  "방패_식음료": [("5", "식품"), ("005930", "삼성전자")]}
        u = C.universe(groups)
        self.assertEqual(sorted(n for _, n in u), ["식품", "조선만"])   # AI 겹침·섞인 그룹·S7 제외

    def test_candidates_use_semi_rules(self):
        groups = {"조선": [("3", "조선만")], "로봇_주관심": [("7", "로봇")]}
        rows = C.candidates(groups=groups, quotes={"3": {"price": 40.0}, "7": {"price": 10.0}},
                            fin={"3": {"op_this": 10, "op_last": 5, "op_diff": 5}}, hi={"조선만": 100.0, "로봇": 100.0})
        self.assertEqual([r["name"] for r in rows], ["조선만"])
        self.assertIn("반작용", S.format_rows(rows, title=C.TITLE))

    def test_parse_sise_high(self):
        t = "[['날짜','시가','고가','저가','종가'],\n[\"20260615\", 700000, 720000, 690000, 714000, 1, 0.1],\n[\"20261201\", 250000, 262000, 249000, 259000, 1, 0.1]]"
        self.assertEqual(S.parse_sise_high(t), 714000.0)
        self.assertIsNone(S.parse_sise_high("[]"))


if __name__ == "__main__":
    unittest.main()
