"""🎯 오늘의 후보 💰 저PBR 카드 — 오른 순·지주사 표시·평균 (2026-12-08)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "interface"))


class T(unittest.TestCase):
    def test_rows(self):
        try:
            import dashboard as D
        except Exception as e:                      # 대시보드 의존성(flask 등) 없으면 건너뜀
            self.skipTest(str(e))
        rows = [("1", "한화", 0.55, 50000), ("2", "고려제강", 0.25, 3000), ("3", "풍산홀딩스", 0.38, 4000), ("4", "시세없음", 0.3, 100)]
        q = {"1": {"price": 1, "chg": 9.9}, "2": {"price": 1, "chg": 6.7}, "3": {"price": 1, "chg": -1.0}}
        r = D.lowpbr_rows(rows, q)
        self.assertEqual([x["name"] for x in r["top"]], ["한화", "고려제강", "풍산홀딩스"])
        self.assertEqual((r["n"], r["total"], r["up"]), (3, 4, 2))
        self.assertTrue(r["top"][0]["hold"] and r["top"][2]["hold"] and not r["top"][1]["hold"])
        self.assertAlmostEqual(r["hold_avg"], 4.45)
        # ★ 김태성 기준 — 고점 -40% & 이익 증가 → 통과(👀), 이익 감소는 빠짐
        q2 = {"1": {"price": 60, "chg": 1.0}, "2": {"price": 40, "chg": 1.0}}
        r2 = D.lowpbr_rows(rows, q2, hi={"1": 100, "2": 100}, fin={"1": {"op_diff": 10, "op_this": 50}, "2": {"op_diff": -5, "op_this": 5}})
        self.assertEqual([x["name"] for x in r2["kim"]], ["한화"])
        self.assertEqual(r2["kim"][0]["bucket"], "👀")
        self.assertTrue(r2["kim_ready"])
        # ★ 12-08 아라 — 추정치 없으면 '모름'(None), 시세 없는 종목은 전일 종가로 김태성 목록에
        r3 = D.lowpbr_rows(rows, {"1": {"price": 60, "chg": 1.0}}, hi={"1": 100, "4": 100},
                           fin={"1": {"op_diff": None, "q_yoy": 30}, "4": {"op_diff": 3, "op_this": 9}}, prev={"4": 50})
        self.assertIsNone(r3["top"][0]["grow"]); self.assertEqual(r3["nocons"], 1)
        self.assertEqual([x["name"] for x in r3["kim"]], ["시세없음"])
        # ★ 12-08 추정치 없어도 실적(최근 4분기 합 > 작년 연간 & 최근 분기 전년비 증가)이면 📊 통과
        f_ok = {"op_diff": None, "op_last": 100, "op_ttm": 130, "ttm_diff": 30, "q_op": 40, "q_prev": 30}
        f_one = dict(f_ok, q_op=20)                              # 최근 분기는 줄었으면(일회성 의심) 탈락
        r4 = D.lowpbr_rows(rows, {"1": {"price": 60, "chg": 1}, "2": {"price": 60, "chg": 1}}, hi={"1": 100, "2": 100},
                           fin={"1": f_ok, "2": f_one})
        self.assertEqual([(x["name"], x["grow_src"]) for x in r4["kim"]], [("한화", "실적")])
        # ★ 12-08 5일 등락(🔥 기준) — 5거래일 전 종가 대비
        r5 = D.lowpbr_rows(rows, {"1": {"price": 122, "chg": 1}}, c5={"한화": 100})
        self.assertAlmostEqual(r5["top"][0]["r5"], 22.0)


if __name__ == "__main__":
    unittest.main()
