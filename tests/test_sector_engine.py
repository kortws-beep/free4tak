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


    def test_suggest(self):
        import datetime
        S._THEME_CACHE.update(day=datetime.date.today().isoformat(),
                              by_t={"반도체 후공정": {"가", "다", "라"}, "LCD 장비": {"가"}},
                              by_n={"가": {"반도체 후공정", "LCD 장비"}, "다": {"반도체 후공정"}, "라": {"반도체 후공정"}})
        S.place("000003", "다", "반도체", "후공정", source="대장 11-29", db=DB)
        S.place("000004", "라", "반도체", "후공정", source="대장 11-29", db=DB)
        sg = S.suggest("000001", "가", db=DB)
        self.assertEqual(sg[0][0], "반도체")
        self.assertIn("반도체 후공정", sg[0][3])
        self.assertEqual(S.suggest("000009", "없는종목", db=DB), [])


    def test_import_review(self):
        path = os.path.join(_td.name, "rev.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("# 머리말\n성호전자(043260) = 통신 / 광통신   # 8회\n?루닛(328130) = 미용·의료기기 /\n"
                    "엘리스(0158S0) = 소프트웨어·AI /\n모름(000000) = ? /\n이상한 줄\n")
        r = S.import_review(path, source="대장 일괄 11-29", db=DB)
        self.assertEqual(r, {"ok": 2, "skip": 3})


    def test_import_xlsx(self):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["종목", "코드", "섹터(고치기)", "위치(고치기)", "회사 소개", "인포스탁 테마(키움 0659)"])
        ws.append(["삼성E&A", "028050", "건설", "플랜트", "플랜트 EPC", "플랜트, 탄소포집"])
        ws.append(["루닛", "328130", "?", "", "", ""])
        ws.append(["엘리스", "158S0", "소프트웨어·AI", "", "", ""])      # 엑셀이 앞 0을 먹은 경우 → zfill
        p = os.path.join(_td.name, "rev.xlsx")
        wb.save(p)
        self.assertEqual(S.import_review(p, source="대장 일괄 11-30", db=DB), {"ok": 2, "skip": 1})
        d = S.locate("028050", db=DB)
        self.assertTrue(any(x["tags"] == "인포스탁: 플랜트, 탄소포집" for x in d["places"]))


    def test_infostock_themes_of(self):
        import infostock_themes as I
        c = S._conn(DB)
        c.execute("CREATE TABLE IF NOT EXISTS infostock_theme (code TEXT PRIMARY KEY, name TEXT, updated_at TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS infostock_member (theme_code TEXT, stk_cd TEXT, updated_at TEXT, PRIMARY KEY(theme_code, stk_cd))")
        c.executemany("INSERT OR REPLACE INTO infostock_theme VALUES (?,?,?)", [("1", "클라우드 컴퓨팅", ""), ("2", "보안주(정보)", "")])
        c.executemany("INSERT OR REPLACE INTO infostock_member VALUES (?,?,?)", [("1", "443670", ""), ("2", "443670", "")])
        c.commit(); c.close()
        self.assertEqual(I.themes_of("443670", db=DB), ["보안주(정보)", "클라우드 컴퓨팅"])


    def test_funds_excluded(self):
        self.assertTrue(S._is_fund("KODEX 200선물인버스2"))
        self.assertTrue(S._is_fund("TIGER 화장품"))
        self.assertFalse(S._is_fund("SOLUM"))
        self.assertFalse(S._is_fund("ACE테크"))
        S.note_seen([("252670", "KODEX 200선물인버스2", "daybot 후보")], db=DB)
        self.assertNotIn("252670", [r[0] for r in S.unplaced(db=DB)])


if __name__ == "__main__":
    unittest.main()
