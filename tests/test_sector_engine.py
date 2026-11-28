"""11-29 섹터 엔진 뼈대 — 관심그룹 이름 → 섹터/위치, 자리 정하기(자동 출처 이름 금지), 들어온 종목 → 미분류 대기열."""
import os
import unittest

from _helpers import use_temp_cwd

_td = use_temp_cwd()
import sector_engine as S  # noqa: E402

DB = os.path.join(_td.name, "se.db")


class Engine(unittest.TestCase):
    def test_group_place(self):
        self.assertEqual(S._group_place("반도체_전공정장비"), ("반도체", "전공정장비"))
        self.assertEqual(S._group_place("방패_통신담배"), ("방어주", "통신담배"))
        self.assertEqual(S._group_place("화장품"), ("화장품", ""))
        self.assertIsNone(S._group_place("new"))

    def test_place_and_queue(self):
        self.assertFalse(S.place("000001", "가", "로봇", "감속기", source="한투관심그룹", db=DB))   # 자동 출처 이름은 못 씀
        self.assertFalse(S.place("000001", "가", "로봇", "감속기", source="", db=DB))
        S.note_seen([("000001", "가", "sbot 후보"), ("000002", "나", "리나 등록"), ("000002", "나", "리나 등록")], db=DB)
        self.assertEqual({r[0] for r in S.unplaced(db=DB)}, {"000001", "000002"})
        self.assertEqual([r[2] for r in S.unplaced(db=DB) if r[0] == "000002"], [1])             # 같은 날은 한 번만 셈
        self.assertTrue(S.place("000001", "가", "로봇", "감속기", source="대장 11-29", db=DB))
        self.assertEqual([r[0] for r in S.unplaced(db=DB)], ["000002"])


if __name__ == "__main__":
    unittest.main()
